import pytest

from yvi_mcp.errors import ErrorCode, YviError

EXPECTED_CODES = {
    "INVALID_INPUT",
    "NOT_FOUND",
    "UNAVAILABLE",
    "AUTH_REQUIRED",
    "INSUFFICIENT_SCOPE",
    "CHANNEL_REQUIRED",
    "QUOTA_BUDGET_INSUFFICIENT",
    "QUOTA_EXCEEDED",
    "RATE_LIMITED",
    "CONFIRMATION_REQUIRED",
    "CONSTRAINTS_UNSATISFIABLE",
    "UPSTREAM_ERROR",
}


@pytest.mark.req("IR-4", "IR-9")
def test_all_twelve_codes_exist_with_matching_values():
    assert {c.value for c in ErrorCode} == EXPECTED_CODES
    assert all(c.name == c.value for c in ErrorCode)


@pytest.mark.req("IR-4")
def test_str_without_hint():
    err = YviError(ErrorCode.NOT_FOUND, "Video not found")
    assert str(err) == "NOT_FOUND: Video not found"


@pytest.mark.req("IR-4")
def test_str_appends_hint_as_next_step():
    err = YviError(
        ErrorCode.INVALID_INPUT, "ref is not a YouTube URL", hint="Paste a YouTube video URL or ID"
    )
    assert str(err) == "INVALID_INPUT: ref is not a YouTube URL Next step: Paste a YouTube video URL or ID"


@pytest.mark.req("IR-4", "IR-12")
def test_fields_are_kept():
    err = YviError(
        ErrorCode.QUOTA_EXCEEDED,
        "Daily search quota exhausted",
        hint="Wait for the reset",
        details={"bucket": "search"},
        api_reason="quotaExceeded",
    )
    assert err.code is ErrorCode.QUOTA_EXCEEDED
    assert err.message == "Daily search quota exhausted"
    assert err.hint == "Wait for the reset"
    assert err.details == {"bucket": "search"}
    assert err.api_reason == "quotaExceeded"
    assert isinstance(err, Exception)


@pytest.mark.req("IR-4")
def test_code_accepts_string_value_and_details_default_to_empty():
    err = YviError("RATE_LIMITED", "Too many requests", hint="Retry in a minute")
    assert err.code is ErrorCode.RATE_LIMITED
    assert err.details == {}
    assert err.api_reason is None


@pytest.mark.req("IR-9")
def test_can_be_raised_and_caught():
    with pytest.raises(YviError) as info:
        raise YviError(ErrorCode.AUTH_REQUIRED, "Not signed in", hint="Run: uv run yvi-mcp auth login")
    assert str(info.value).startswith("AUTH_REQUIRED: ")
