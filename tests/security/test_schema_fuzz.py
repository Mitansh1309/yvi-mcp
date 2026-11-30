"""Arbitrary input never crashes the server (NFR-SEC-3).

For each tool, hypothesis draws 50 argument sets mixing junk (wrong types, empty, huge, nested) with
plausible values (real fixture IDs, handles, URLs, dates), so both argument validation and the services are
exercised. Every response must be a result that matches the tool's output schema, or ``isError`` text that
starts with a B4 error code. A protocol error or an ``UPSTREAM_ERROR`` (an unexpected exception) fails the
test.
"""

# Owner: PK, Day 8

import anyio.from_thread
import jsonschema
import pytest
import security_support as sec
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from mcp.shared.memory import create_connected_server_and_client_session

from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode
from yvi_mcp.server.app import create_app

EXAMPLES = 50
# A valid call per tool, which the fuzzer then mutates.
BASELINE = {
    **sec.EVERY_TOOL,
    "analyse_playlist": {"playlist_ref": "https://www.youtube.com/playlist?list=PLSYNTH000001"},
    "create_playlist": {"plan_id": "not-a-plan", "confirmation_token": "not-a-token"},
}
B4_CODES = tuple(f"{code.value}: " for code in ErrorCode if code is not ErrorCode.UPSTREAM_ERROR)
PLAUSIBLE = st.sampled_from(
    [
        "LA000000001",
        "PRIVATE0001",
        "INJECT00001",
        "LONGVID0001",
        "@la_channel1",
        "@doesnotexist",
        f"UCLA{1:020d}",
        "https://www.youtube.com/watch?v=LA000000001",
        "https://youtu.be/LA000000001?t=30",
        "https://www.youtube.com/playlist?list=PLnotreal000",
        "https://www.youtube.com/c/somecustom",
        "linear algebra",
        "1 hour of pasta, max 15 minutes per video",
        "2025-01-01",
        "2026-13-45",
        "month",
        "week",
        "private",
        "likes",
        "",
        " ",
        "x" * 600,
    ]
)
JUNK = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-(10**12), max_value=10**12),
    st.floats(allow_nan=False, allow_infinity=False),
    st.text(max_size=80),
    st.lists(st.one_of(st.text(max_size=20), PLAUSIBLE, st.integers()), max_size=6),
    st.dictionaries(st.text(max_size=8), st.integers(), max_size=3),
)
VALUE = st.one_of(PLAUSIBLE, JUNK, st.integers(min_value=-2, max_value=60), st.lists(PLAUSIBLE, max_size=4))


def _typed(schema: dict):
    """A value of the right JSON type for ``schema``, at or just past its declared limits."""
    options = []
    for sub in schema.get("anyOf", [schema]):
        kind = sub.get("type")
        if "enum" in sub:
            options.append(st.one_of(st.sampled_from(sub["enum"]), st.text(max_size=12)))
        elif kind == "string":
            options.append(st.one_of(PLAUSIBLE, st.text(max_size=80)))
        elif kind == "integer":
            lo, hi = sub.get("minimum", 0), sub.get("maximum", 100)
            edges = st.sampled_from([lo - 1, lo, hi, hi + 1])
            options.append(st.one_of(st.integers(min_value=lo, max_value=hi), edges))
        elif kind == "number":
            lo, hi = sub.get("minimum", sub.get("exclusiveMinimum", 0)), sub.get("maximum", 1000)
            edges = st.sampled_from([lo - 1, lo, hi, hi + 1])
            options.append(st.one_of(st.floats(min_value=lo, max_value=hi, allow_nan=False), edges))
        elif kind == "boolean":
            options.append(st.booleans())
        elif kind == "array":
            options.append(st.lists(_typed(sub.get("items", {})), max_size=sub.get("maxItems", 5) + 1))
        elif kind == "null":
            options.append(st.none())
    return st.one_of(*options) if options else JUNK


def _value(schema: dict):
    typed = _typed(schema)
    return st.one_of(typed, typed, typed, JUNK)  # mostly well-typed, so the services run too


def _arguments(input_schema: dict, baseline: dict):
    """A valid call with 0-2 fields replaced (mostly), plus unknown keys and fully random argument sets."""
    props = input_schema.get("properties") or {}
    names = sorted(props)
    changes = st.lists(st.sampled_from(names), max_size=2, unique=True).flatmap(
        lambda keys: st.fixed_dictionaries({key: _value(props[key]) for key in keys})
    )
    mutated = st.builds(lambda change: {**baseline, **change}, changes) if names else st.just(dict(baseline))
    unknown = st.dictionaries(st.text(min_size=1, max_size=8), JUNK, max_size=2)
    with_unknown = st.builds(lambda known, extra: {**extra, **known}, mutated, unknown)
    random_args = st.fixed_dictionaries({}, optional={name: _value(props[name]) for name in names})
    return st.one_of(mutated, mutated, mutated, with_unknown, random_args)


def _check(tool, result) -> None:
    if result.isError:
        text = result.content[0].text if result.content else ""
        assert text.startswith(B4_CODES), f"{tool.name}: {text[:200]}"
    else:
        jsonschema.validate(result.structuredContent, tool.outputSchema)


@pytest.mark.req("NFR-SEC-3")
@pytest.mark.parametrize("tool_name", list(sec.EVERY_TOOL))
def test_tool_survives_arbitrary_input(tool_name, tmp_path, isolated_env):
    app = create_app(Settings(_env_file=None, mode="fixture", data_dir=tmp_path, read_only=False))
    with anyio.from_thread.start_blocking_portal() as portal:
        session = create_connected_server_and_client_session(app._mcp_server)
        with portal.wrap_async_context_manager(session) as client:
            tools = {t.name: t for t in portal.call(client.list_tools).tools}
            tool = tools[tool_name]

            @settings(
                max_examples=EXAMPLES,
                deadline=None,
                derandomize=True,
                database=None,
                suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
            )
            @given(args=_arguments(tool.inputSchema, BASELINE[tool_name]))
            def fuzz(args):
                result = portal.call(client.call_tool, tool_name, args)
                _check(tool, result)

            fuzz()
    app.yvi_context.ledger.conn.close()


@pytest.mark.req("NFR-SEC-3")
def test_every_tool_is_fuzzed(tmp_path, isolated_env):
    async def names():
        app = create_app(Settings(_env_file=None, mode="fixture", data_dir=tmp_path))
        async with create_connected_server_and_client_session(app._mcp_server) as client:
            return {t.name for t in (await client.list_tools()).tools}

    assert anyio.run(names) == set(sec.EVERY_TOOL)


def _string_limits(schema: dict, path: str):
    """``(path, maxLength)`` for every free-text string in a parameter schema, including list items."""
    for sub in schema.get("anyOf", [schema]):
        if sub.get("type") == "string" and "enum" not in sub:
            yield path, sub.get("maxLength")
        if sub.get("type") == "array":
            yield f"{path} (list size)", sub.get("maxItems")
            yield from _string_limits(sub.get("items", {}), f"{path}[]")


@pytest.mark.req("NFR-SEC-3")
def test_every_free_text_input_is_bounded(tmp_path, isolated_env):
    async def unbounded():
        app = create_app(Settings(_env_file=None, mode="fixture", data_dir=tmp_path))
        async with create_connected_server_and_client_session(app._mcp_server) as client:
            tools = (await client.list_tools()).tools
        problems = []
        for tool in tools:
            for name, schema in (tool.inputSchema.get("properties") or {}).items():
                for path, limit in _string_limits(schema, name):
                    if limit is None or ("list size" not in path and limit > 500):
                        problems.append(f"{tool.name}.{path}: {limit}")
        return problems

    assert anyio.run(unbounded) == []
