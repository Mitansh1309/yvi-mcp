from datetime import UTC, datetime, timedelta, timezone

import pytest

from yvi_mcp.providers.base import ApiCall, Clock, FixedClock, SystemClock, Transport

START = datetime(2026, 11, 20, 6, 0, tzinfo=UTC)


@pytest.mark.req("CON-8")
def test_fixed_clock_returns_aware_utc():
    clock = FixedClock(START)
    assert clock.now() == START
    assert clock.now().tzinfo is UTC


@pytest.mark.req("CON-8")
def test_fixed_clock_converts_other_timezones_to_utc():
    ist = timezone(timedelta(hours=5, minutes=30))
    clock = FixedClock(datetime(2026, 11, 20, 11, 30, tzinfo=ist))
    assert clock.now() == START
    assert clock.now().utcoffset() == timedelta(0)


@pytest.mark.req("CON-8")
def test_fixed_clock_advance_and_set():
    clock = FixedClock(START)
    assert clock.advance(timedelta(minutes=16)) == START + timedelta(minutes=16)
    assert clock.now() == START + timedelta(minutes=16)
    clock.set(START)
    assert clock.now() == START


@pytest.mark.req("CON-8")
def test_fixed_clock_rejects_naive_datetimes():
    with pytest.raises(ValueError):
        FixedClock(datetime(2026, 11, 20, 6, 0))
    clock = FixedClock(START)
    with pytest.raises(ValueError):
        clock.set(datetime(2026, 11, 20, 6, 0))


@pytest.mark.req("CON-8")
def test_system_clock_is_aware_utc():
    now = SystemClock().now()
    assert now.tzinfo is not None and now.utcoffset() == timedelta(0)


@pytest.mark.req("CON-8", "IR-10")
def test_protocols_are_structural():
    assert isinstance(SystemClock(), Clock)
    assert isinstance(FixedClock(START), Clock)

    class EchoTransport:
        def send(self, call: ApiCall) -> dict:
            return {"method": call.api_method}

    assert isinstance(EchoTransport(), Transport)


@pytest.mark.req("IR-10")
def test_api_call_is_frozen_with_defaults():
    call = ApiCall(api_method="videos.list", http_method="GET", path="/videos", params={"id": "LA000000001"})
    assert call.body is None and call.user_scoped is False
    with pytest.raises(AttributeError):
        call.path = "/other"  # type: ignore[misc]
