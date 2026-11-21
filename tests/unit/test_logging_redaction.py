import json
import logging

import pytest

from yvi_mcp.config import Settings
from yvi_mcp.logging_setup import LOGGER_NAME, configure_logging, hash_id, log_event, redact

SECRETS = {
    "access token": "ya29.a0AfH6SMBx-TEST_token.value",
    "api key": "AIza" + "B" * 35,
    "refresh token": "1//0gTEST-refresh_token",
    "bearer header": "Authorization: Bearer TEST-opaque-token-123",
    "key param": "https://www.googleapis.com/youtube/v3/videos?id=x&key=TEST-key-value&part=snippet",
}


@pytest.fixture
def logger(tmp_path):
    settings = Settings(
        _env_file=None, mode="fixture", data_dir=tmp_path, log_file=tmp_path / "logs" / "yvi.log"
    )
    yield configure_logging(settings)
    for handler in list(logging.getLogger(LOGGER_NAME).handlers):
        handler.close()
        logging.getLogger(LOGGER_NAME).removeHandler(handler)


@pytest.mark.req("NFR-SEC-1", "NFR-SEC-5", "NFR-QUAL-7")
@pytest.mark.parametrize("name", list(SECRETS))
def test_secret_patterns_masked(logger, capsys, tmp_path, name):
    logger.warning("leaked: %s", SECRETS[name])
    err = capsys.readouterr().err
    line = json.loads(err.strip().splitlines()[-1])
    assert "[REDACTED]" in line["event"]
    secret_core = SECRETS[name].split("Bearer ")[-1].split("key=")[-1].split("&")[0]
    assert secret_core not in err
    assert secret_core not in (tmp_path / "logs" / "yvi.log").read_text(encoding="utf-8")


@pytest.mark.req("NFR-SEC-1")
def test_redact_keeps_harmless_text():
    assert redact("search for linear algebra, key points") == "search for linear algebra, key points"
    assert redact("key=abc&part=x") == "key=[REDACTED]&part=x"


@pytest.mark.req("IR-19", "NFR-QUAL-7")
def test_structured_event_is_json_on_stderr_only(logger, capsys):
    log_event(
        logger,
        "tool_call",
        tool="search_videos",
        call_id="abc",
        duration_ms=12.5,
        cache_hit=False,
        quota_units=2,
        quota_search=1,
        error_code=None,
    )
    out, err = capsys.readouterr()
    assert out == ""  # IR-19: nothing on stdout
    line = json.loads(err.strip())
    assert line["event"] == "tool_call" and line["level"] == "INFO"
    for field in (
        "ts",
        "tool",
        "call_id",
        "duration_ms",
        "cache_hit",
        "quota_units",
        "quota_search",
        "error_code",
    ):
        assert field in line
    assert line["quota_units"] == 2 and line["error_code"] is None


@pytest.mark.req("NFR-SEC-1")
def test_exception_text_is_redacted(logger, capsys):
    try:
        raise RuntimeError("boom ya29.TESTsecret")
    except RuntimeError as exc:
        logger.error("failed", exc_info=exc)
    err = capsys.readouterr().err
    assert "ya29.TESTsecret" not in err and "RuntimeError" in err


@pytest.mark.req("NFR-QUAL-7")
def test_configure_is_idempotent_and_level(tmp_path, capsys):
    settings = Settings(_env_file=None, mode="fixture", data_dir=tmp_path, log_level="WARNING")
    configure_logging(settings)
    log = configure_logging(settings)
    assert len(log.handlers) == 1 and log.level == logging.WARNING and log.propagate is False
    log.info("hidden")
    assert capsys.readouterr().err == ""


@pytest.mark.req("NFR-SEC-5")
def test_hash_id():
    h = hash_id("UCMEDEFAULT0000000000000")
    assert len(h) == 12 and h == hash_id("UCMEDEFAULT0000000000000") and "UCME" not in h
