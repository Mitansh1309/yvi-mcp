"""Only services/playlist_creator.py may write to YouTube (NFR-SAFE-1, NFR-SAFE-2).

Every ``.py`` under ``src/`` is parsed with ``ast``. A call to ``insert_playlist`` or
``insert_playlist_item`` (as a method, a plain function, or through ``getattr(obj, "insert_...")``)
anywhere else fails the test. The provider and the fixture simulator may *define* those methods and name
the write API methods; nothing else may.
"""

# Owner: PK, Day 8

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "yvi_mcp"
WRITE_CALLS = {"insert_playlist", "insert_playlist_item"}
WRITE_API_METHODS = {"playlists.insert", "playlistItems.insert"}
CREATOR = "services/playlist_creator.py"
# Files that implement the write requests themselves (the provider) or simulate them (fixture mode).
WRITE_API_ALLOWED = {"providers/api_provider.py", "transports/fixture.py"}


def _called_name(node: ast.Call) -> str | None:
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        if func.id == "getattr" and len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
            return str(node.args[1].value)
        return func.id
    return None


def write_calls(source: str, filename: str = "<src>") -> list[tuple[int, str]]:
    """``(line, name)`` for every call of a YouTube write method in ``source``."""
    tree = ast.parse(source, filename=filename)
    return [
        (node.lineno, name)
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and (name := _called_name(node)) in WRITE_CALLS
    ]


def _sources() -> list[tuple[str, str]]:
    files = sorted(SRC.rglob("*.py"))
    assert len(files) > 40, "src tree not found"
    return [(path.relative_to(SRC).as_posix(), path.read_text(encoding="utf-8")) for path in files]


@pytest.mark.req("NFR-SAFE-1", "NFR-SAFE-2")
def test_only_the_creator_calls_write_methods():
    offenders = [
        f"{rel}:{line} calls {name}"
        for rel, text in _sources()
        if rel != CREATOR
        for line, name in write_calls(text, rel)
    ]
    assert offenders == []


@pytest.mark.req("NFR-SAFE-1")
def test_the_creator_does_call_them():
    """Guards the audit itself: if the creator stopped matching, the audit above would prove nothing."""
    text = (SRC / CREATOR).read_text(encoding="utf-8")
    assert {name for _, name in write_calls(text)} == WRITE_CALLS


def write_api_names(source: str) -> list[int]:
    """Lines where a string constant is exactly a write API method (how code passes ``api_method``)."""
    return [
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and node.value in WRITE_API_METHODS
    ]


@pytest.mark.req("NFR-SAFE-1")
def test_write_api_methods_are_used_only_by_the_provider_and_simulator():
    offenders = [
        f"{rel}:{line}"
        for rel, text in _sources()
        if rel not in WRITE_API_ALLOWED
        for line in write_api_names(text)
    ]
    assert offenders == []


@pytest.mark.req("NFR-SAFE-1")
@pytest.mark.parametrize(
    "snippet",
    [
        "ctx.provider.insert_playlist('t', 'd', 'private')",
        "provider.insert_playlist_item(pid, vid, 0)",
        "getattr(ctx.provider, 'insert_playlist')('t', 'd', 'private')",
        "from x import insert_playlist_item\ninsert_playlist_item(1, 2, 3)",
    ],
)
def test_the_audit_catches_a_write_call(snippet):
    assert write_calls(snippet) != []


@pytest.mark.req("NFR-SAFE-1")
def test_definitions_are_not_calls():
    assert write_calls("class P:\n    def insert_playlist(self):\n        return self._send('x')\n") == []
