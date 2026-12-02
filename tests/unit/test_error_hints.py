"""Every ``YviError`` the server builds carries a non-empty next-step hint (IR-4, docs/contracts.md B4).

An AST scan of ``src/`` finds each ``YviError(...)`` construction and resolves its hint (the third positional
argument or ``hint=``):

- a string literal or f-string must have text;
- a name or ``module.NAME`` must be a non-empty module-level string;
- a parameter of the enclosing function is followed to every call of that function in the same file
  (the pass-through helpers are private to their module);
- anything else must be listed in ``DYNAMIC`` and is checked at run time by a test below.
"""

# Owner: PK, Day 9

from __future__ import annotations

import ast
import importlib
from dataclasses import dataclass
from pathlib import Path

import pytest

import yvi_mcp
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers import errors as provider_errors
from yvi_mcp.quota.guard import _budget_hint
from yvi_mcp.services import playlist_planner

SRC = Path(yvi_mcp.__file__).resolve().parent

# Hints computed at run time: (file under src/yvi_mcp, hint expression) -> the test that checks it.
DYNAMIC = {
    ("providers/errors.py", "hint"): "test_every_mapped_api_error_has_a_hint",
    ("quota/guard.py", "_budget_hint(self.settings.mode)"): "test_budget_hint_is_set_in_every_mode",
    ("services/playlist_planner.py", "_HINTS[binding]"): "test_every_binding_constraint_has_a_hint",
}


@dataclass(frozen=True)
class Site:
    file: str  # path under src/yvi_mcp, with forward slashes
    line: int
    expr: ast.expr | None
    functions: tuple[ast.FunctionDef | ast.AsyncFunctionDef, ...]  # enclosing, outermost first

    def where(self) -> str:
        return f"{self.file}:{self.line}"


def _module_name(file: str) -> str:
    return "yvi_mcp." + file.removesuffix(".py").replace("/", ".").removesuffix(".__init__")


def _sources() -> dict[str, ast.Module]:
    return {
        path.relative_to(SRC).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
        for path in sorted(SRC.rglob("*.py"))
    }


def _calls(tree: ast.Module):
    """``(call, enclosing functions)`` for every call in the module."""

    def visit(node: ast.AST, functions: tuple):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions = (*functions, node)
        if isinstance(node, ast.Call):
            yield node, functions
        for child in ast.iter_child_nodes(node):
            yield from visit(child, functions)

    yield from visit(tree, ())


def _callee(call: ast.Call) -> str | None:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return None


def _argument(call: ast.Call, position: int, keyword: str) -> ast.expr | None:
    for kw in call.keywords:
        if kw.arg == keyword:
            return kw.value
    return call.args[position] if len(call.args) > position else None


def _params(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    names = [a.arg for a in (*function.args.posonlyargs, *function.args.args)]
    return names[1:] if names[:1] in (["self"], ["cls"]) else names


def _sites(sources: dict[str, ast.Module]) -> list[Site]:
    return [
        Site(file, call.lineno, _argument(call, 2, "hint"), functions)
        for file, tree in sources.items()
        for call, functions in _calls(tree)
        if _callee(call) == "YviError"
    ]


def _check(site: Site, sources: dict[str, ast.Module], seen: set) -> list[str]:
    """Problems with this hint; an empty list means it is a non-empty string on every path."""
    expr = site.expr
    if expr is None:
        return [f"{site.where()}: YviError without a hint"]
    if isinstance(expr, ast.Constant):
        ok = isinstance(expr.value, str) and expr.value.strip()
        return [] if ok else [f"{site.where()}: empty hint"]
    if isinstance(expr, ast.JoinedStr):
        text = "".join(v.value for v in expr.values if isinstance(v, ast.Constant))
        return [] if text.strip() else [f"{site.where()}: f-string hint with no text"]

    source = ast.unparse(expr)
    if isinstance(expr, ast.Name):
        for function in reversed(site.functions):  # a parameter: check every caller
            if expr.id in _params(function):
                return _check_callers(site.file, function, expr.id, sources, seen)
    if isinstance(expr, (ast.Name, ast.Attribute)):
        value: object = importlib.import_module(_module_name(site.file))
        try:
            for part in source.split("."):
                value = getattr(value, part)
        except AttributeError:
            value = None
        if isinstance(value, str):
            return [] if value.strip() else [f"{site.where()}: {source} is empty"]
    if (site.file, source) in DYNAMIC:
        return []
    return [f"{site.where()}: hint `{source}` cannot be checked; add it to DYNAMIC with a test"]


def _check_callers(file: str, function, param: str, sources: dict[str, ast.Module], seen: set) -> list[str]:
    if (file, function.name, param) in seen:
        return []
    seen.add((file, function.name, param))
    position = _params(function).index(param)
    problems = []
    for call, functions in _calls(sources[file]):
        if _callee(call) == function.name:
            site = Site(file, call.lineno, _argument(call, position, param), functions)
            problems += _check(site, sources, seen)
    return problems


# ---- the audit


@pytest.mark.req("IR-4")
def test_every_yvierror_has_a_non_empty_hint():
    sources = _sources()
    sites = _sites(sources)
    assert len(sites) > 40  # the scan really found the server's errors
    problems = [p for site in sites for p in _check(site, sources, set())]
    assert problems == []


@pytest.mark.req("IR-4")
def test_every_dynamic_hint_is_still_in_the_code_and_tested():
    sources = _sources()
    found = {(s.file, ast.unparse(s.expr)) for s in _sites(sources) if s.expr is not None}
    assert set(DYNAMIC) <= found, "remove entries that no longer exist"
    assert all(test in globals() for test in DYNAMIC.values())


@pytest.mark.req("IR-4")
@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ('def f():\n    raise YviError(ErrorCode.NOT_FOUND, "gone")\n', "without a hint"),
        ('def f():\n    raise YviError(ErrorCode.NOT_FOUND, "gone", "")\n', "empty hint"),
        ('def f():\n    raise YviError(ErrorCode.NOT_FOUND, "gone", hint="  ")\n', "empty hint"),
        (
            'def f(x):\n    raise YviError(ErrorCode.NOT_FOUND, "gone", hint=compute(x))\n',
            "cannot be checked",
        ),
        ('def g(h):\n    raise YviError(ErrorCode.NOT_FOUND, "gone", h)\n\ng("")\n', "empty hint"),
        ('def f():\n    raise YviError(ErrorCode.NOT_FOUND, "gone", hint="Run: x")\n', None),
        ('def g(h):\n    raise YviError(ErrorCode.NOT_FOUND, "gone", h)\n\ng("Run: x")\n', None),
    ],
)
def test_the_audit_catches_missing_hints(code, expected):
    sources = {"fake.py": ast.parse(code)}
    problems = [p for site in _sites(sources) for p in _check(site, sources, set())]
    if expected is None:
        assert problems == []
    else:
        assert len(problems) == 1 and expected in problems[0]


# ---- run-time checks for the DYNAMIC hints


@pytest.mark.req("IR-4", "IR-12")
@pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 429, 500, 503])
def test_every_mapped_api_error_has_a_hint(status):
    reasons = [*provider_errors._BY_REASON, "somethingNew", None]
    for reason in reasons:
        body = {"error": {"code": status, "errors": [{"reason": reason}]}} if reason else None
        err = provider_errors.map_api_error(status, body)
        assert err.hint.strip(), (status, reason)
        assert str(err).startswith(f"{err.code.value}: ") and " Next step: " in str(err)
    assert all(hint.strip() for _code, _message, hint in provider_errors._BY_REASON.values())
    assert provider_errors._UPSTREAM[2].strip()


@pytest.mark.req("IR-4", "FR-7.3")
@pytest.mark.parametrize("mode", ["live", "fixture"])
def test_budget_hint_is_set_in_every_mode(mode):
    assert _budget_hint(mode).strip()


@pytest.mark.req("IR-4", "FR-5.6")
def test_every_binding_constraint_has_a_hint():
    tree = ast.parse(Path(playlist_planner.__file__).read_text(encoding="utf-8"))
    function = next(
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "binding_constraint"
    )
    names = {
        node.elts[0].value
        for node in ast.walk(function)
        if isinstance(node, ast.Tuple) and node.elts and isinstance(node.elts[0], ast.Constant)
    } | {
        node.value.value
        for node in ast.walk(function)
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant)
    }
    assert names == set(playlist_planner._HINTS)
    assert all(hint.strip() for hint in playlist_planner._HINTS.values())


@pytest.mark.req("IR-4")
def test_the_user_sees_the_hint_as_the_next_step():
    err = YviError(ErrorCode.RATE_LIMITED, "YouTube is rate-limiting requests.", hint="Wait a minute.")
    assert str(err) == "RATE_LIMITED: YouTube is rate-limiting requests. Next step: Wait a minute."
