"""Secrets never leave the process, and none are committed (NFR-SEC-1, NFR-SEC-2, NFR-SEC-5).

Every tool runs once in live mode (simulated Google, see security_support.py) with a fake API key and the
fixture access token, at DEBUG log level, plus calls on which Google returns errors. No tool result, log
line, stdout or stderr may contain either secret. A second check scans the files we ship and keep for
real-looking credentials.
"""

# Owner: PK, Day 8

import io
import json
import logging
import re
from pathlib import Path

import pytest
import security_support as sec

from yvi_mcp.logging_setup import LOGGER_NAME, configure_logging

pytestmark = pytest.mark.anyio

ROOT = Path(__file__).resolve().parents[2]
SCAN_DIRS = [ROOT / "tests", ROOT / "src" / "yvi_mcp" / "data", ROOT / "brain"]
SCAN_SUFFIXES = {".py", ".json", ".md", ".toml", ".txt", ".yml", ".yaml", ".cfg", ".ini"}
# Written so this file does not match itself.
CREDENTIALS = {
    "Google API key": re.compile(r"AIza[\w-]{35}"),
    "OAuth access token": re.compile(r"ya29\.[\w-]{10,}"),
    "OAuth refresh token": re.compile(r"1/{2}0[\w-]{10,}"),
    "private key": re.compile(r"-{5}BEGIN [A-Z ]*PRIVATE KEY-{5}"),
}
EMAIL = re.compile(r"(?<![\w/@.:-])[\w.+-]+@([\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,})")
TEST_DOMAINS = re.compile(r"(^|\.)(example\.(com|org|net|invalid)|invalid|test|localhost)$")


@pytest.fixture
def root_log():
    """Everything any library logs, as a server's root handler sees it (the MCP SDK logs root to stderr)."""
    buffer = io.StringIO()
    handler = logging.StreamHandler(buffer)
    handler.setLevel(logging.DEBUG)
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    yield buffer
    root.removeHandler(handler)
    root.setLevel(old_level)


@pytest.fixture
def restore_logger():
    yield
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    logger.propagate = True
    logger.setLevel(logging.NOTSET)


def _dump(result) -> str:
    return json.dumps(result.model_dump(mode="json"), ensure_ascii=False)


@pytest.mark.req("NFR-SEC-1", "NFR-SEC-5")
async def test_no_secret_in_results_logs_or_output(
    tmp_path, isolated_env, monkeypatch, capfd, restore_logger, root_log
):
    monkeypatch.setenv("YVI_API_KEY", sec.FAKE_API_KEY)
    log_file = tmp_path / "logs" / "yvi.jsonl"
    settings = sec.live_settings(tmp_path / "ok", log_file=log_file, log_level="DEBUG")
    configure_logging(settings)
    seen = []
    texts = []
    async with sec.live_over_fixture(settings, seen) as (client, _):
        results = await sec.call_every_tool(client)
        texts += [_dump(r) for r in results.values()]
    assert all(not r.isError for r in results.values()), {
        n: r.content for n, r in results.items() if r.isError
    }

    failing = sec.live_settings(tmp_path / "fail", log_file=log_file, log_level="DEBUG")
    faults = {"videos.list": "backendError", "search.list": "quotaExceeded", "channels.list": "forbidden"}
    async with sec.live_over_fixture(failing, seen, fail=faults) as (client, _):
        for name, args in [
            ("get_video_details", {"refs": [sec.VIDEO]}),
            ("search_videos", {"query": "linear algebra"}),
            ("get_channel_details", {"ref": sec.CHANNEL}),
        ]:
            result = await client.call_tool(name, args)
            assert result.isError is True, name
            texts.append(_dump(result))

    # The secrets really were used, so their absence below means something.
    assert any(r.url.params.get("key") == sec.FAKE_API_KEY for r in seen)
    assert any(r.headers.get("authorization") == f"Bearer {sec.FIXTURE_TOKEN}" for r in seen)

    out, err = capfd.readouterr()
    logged = log_file.read_text(encoding="utf-8")
    assert logged.count('"tool_call"') == len(sec.EVERY_TOOL) + 3
    library_logs = root_log.getvalue()
    assert "HTTP Request" in library_logs  # httpx's request lines were captured, so they are checked
    for where, text in [
        ("results", "\n".join(texts)),
        ("log file", logged),
        ("stdout", out),
        ("stderr", err),
        ("library logs (root logger)", library_logs),
    ]:
        for secret in sec.SECRETS:
            assert secret not in text, f"{secret[:9]}... found in {where}"
        assert "AIzaFAKE" not in text, where


def _scanned_files() -> list[Path]:
    return [
        path
        for folder in SCAN_DIRS
        for path in sorted(folder.rglob("*"))
        if path.is_file() and path.suffix in SCAN_SUFFIXES and "__pycache__" not in path.parts
    ]


def credential_findings(text: str) -> list[str]:
    """Real-looking credentials in ``text``. A value with ``TEST`` in or right before it is a known fake."""
    found = []
    for label, pattern in CREDENTIALS.items():
        for match in pattern.finditer(text):
            context = text[max(0, match.start() - 5) : match.end()]
            if "TEST" not in context:
                found.append(f"{label}: {match.group()[:12]}...")
    return found


def email_findings(text: str) -> list[str]:
    """E-mail addresses outside reserved test domains. ``@handle`` and URL user info do not match."""
    return [m.group() for m in EMAIL.finditer(text) if not TEST_DOMAINS.search(m.group(1).lower())]


@pytest.mark.req("NFR-SEC-2")
def test_no_credentials_or_emails_in_tests_data_or_brain():
    files = _scanned_files()
    assert len(files) > 50
    problems = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(ROOT).as_posix()
        problems += [f"{rel}: {f}" for f in credential_findings(text) + email_findings(text)]
    assert problems == []


@pytest.mark.req("NFR-SEC-2")
@pytest.mark.parametrize(
    ("text", "flagged"),
    [
        ("key = 'AIza" + "x" * 35 + "'", True),
        ("token ya29." + "a0Ab" * 4, True),
        ("refresh 1/" + "/0g" + "Abc" * 4, True),
        ("-" * 5 + "BEGIN RSA PRIVATE KEY" + "-" * 5, True),
        ("mail someone@" + "gmail.com today", True),
        ("TEST-AIza" + "x" * 35, False),
        ("ya29.a0AfH6SMBx-TEST_token.value", False),
        ("channel @la_channel1 and https://user@youtube.com/watch", False),
        ("reviewer@example.com", False),
    ],
)
def test_the_scanner_flags_real_looking_values_only(text, flagged):
    assert bool(credential_findings(text) + email_findings(text)) is flagged


@pytest.mark.req("NFR-SEC-2")
def test_gitleaks_allowlist_covers_only_test_values():
    import tomllib

    config = tomllib.loads((ROOT / ".gitleaks.toml").read_text(encoding="utf-8"))
    allow = config["allowlist"]
    assert set(allow) <= {"description", "regexes"}  # no allow-listed paths, commits or stop words
    assert allow["regexes"] == ["TEST-[A-Za-z0-9-]+"]
    pattern = re.compile(allow["regexes"][0])
    assert pattern.fullmatch(sec.FAKE_API_KEY) and pattern.fullmatch(sec.FIXTURE_TOKEN)
    assert not pattern.search("AIza" + "x" * 35) and not pattern.search("ya29.a0Abcdef")


@pytest.mark.req("NFR-SEC-1", "NFR-SEC-5")
@pytest.mark.parametrize(
    "logger_name",
    [
        "httpx",
        "httpcore.http11",
        "urllib3.connectionpool",
        "google.auth.transport.requests",
        "any.other.library",
    ],
)
def test_secrets_are_redacted_in_every_loggers_emitted_output(logger_name, root_log):
    """Child loggers propagate past their parents' filters, so redaction must not depend on the logger tree.

    ``root_log`` is a handler added after the app is imported, like the MCP SDK's stderr handler.
    """
    import yvi_mcp.transports.live  # noqa: F401 - importing live mode installs the redaction

    logger = logging.getLogger(logger_name)
    # Make the record reach root_log even where a library cut propagation (google-auth sets
    # logging.getLogger("google").propagate = False after first use), so redaction itself is tested.
    chain = [
        logging.getLogger(".".join(logger_name.split(".")[:i])) for i in range(1, logger_name.count(".") + 2)
    ]
    saved = [(lg, lg.propagate, lg.disabled) for lg in chain]
    for lg in chain:
        lg.propagate, lg.disabled = True, False
    old_level = logger.level
    logger.setLevel(logging.DEBUG)
    try:
        logger.debug(
            'HTTP Request: GET https://www.googleapis.com/youtube/v3/videos?id=x&key=%s "200"',
            sec.FAKE_API_KEY,
        )
        logger.info("send_request_headers request=%s", {"Authorization": f"Bearer {sec.FIXTURE_TOKEN}"})
        logger.warning("refresh failed for ya29.%s", "a0TESTaccess-token-value")
    finally:
        logger.setLevel(old_level)
        for lg, propagate, disabled in saved:
            lg.propagate, lg.disabled = propagate, disabled
    out = root_log.getvalue()
    assert out.count("[REDACTED]") >= 3, out
    for secret in (*sec.SECRETS, "ya29.a0TEST"):
        assert secret not in out, f"{secret[:9]}... emitted by {logger_name}"
