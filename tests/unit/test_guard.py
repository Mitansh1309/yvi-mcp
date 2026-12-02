from datetime import UTC, datetime, timedelta, timezone

import pytest

from yvi_mcp.config import Settings, load_quota_config
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import ApiCall, FixedClock
from yvi_mcp.providers.errors import QUOTA_HINT
from yvi_mcp.quota.estimator import Estimate, estimate
from yvi_mcp.quota.guard import QuotaGuard, format_local, tz_abbreviation
from yvi_mcp.quota.ledger import Ledger
from yvi_mcp.transports.quota import QuotaTrackingTransport

IST = timezone(timedelta(hours=5, minutes=30), "IST")
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


class SpyTransport:
    def __init__(self):
        self.calls = []

    def send(self, call):
        self.calls.append(call)
        return {"items": []}


def setup(tmp_path, model=None, **kw):
    settings = Settings(_env_file=None, mode="fixture", data_dir=tmp_path, quota_model=model, **kw)
    ledger = Ledger(settings, clock=FixedClock(NOW))
    return ledger, QuotaGuard(ledger, local_tz=IST)


@pytest.mark.req("FR-7.3", "TQ-6")
def test_estimate_over_remaining_raises_with_numbers(tmp_path):
    ledger, guard = setup(tmp_path)
    for _ in range(89):
        ledger.record("search.list", 1, "search", "ok")
    ledger.record("videos.list", 130, "units", "ok")
    with pytest.raises(YviError) as info:
        guard.require(Estimate(units=10, search=3))
    err = info.value
    assert err.code is ErrorCode.QUOTA_BUDGET_INSUFFICIENT
    assert err.message == (
        "Estimated cost: 3 searches + 10 units. Remaining today: 1 search, 8,870 units. Resets 13:30 IST."
    )
    assert err.hint and err.details["short_buckets"] == ["search"]
    assert str(err).startswith("QUOTA_BUDGET_INSUFFICIENT: Estimated cost:")


@pytest.mark.req("FR-7.3")
def test_estimate_within_budget_passes(tmp_path):
    _, guard = setup(tmp_path)
    guard.require(Estimate(units=10, search=3))
    guard.require(Estimate(units=9000, search=90))  # exactly at the reserve line


@pytest.mark.req("FR-7.3")
def test_reserve_is_respected(tmp_path):
    _, guard = setup(tmp_path)
    with pytest.raises(YviError):
        guard.require(Estimate(search=91))  # 100 budget - 10 reserve = 90


@pytest.mark.req("TQ-6", "FR-7.3")
def test_guarded_call_makes_zero_transport_calls(tmp_path):
    """TQ-6: an over-budget workflow is rejected before any provider/transport call."""
    ledger, guard = setup(tmp_path, budget_search=0)
    spy = SpyTransport()
    transport = QuotaTrackingTransport(spy, ledger)

    def tool_call():
        guard.require(estimate("search_videos", {"query": "x"}))
        return transport.send(ApiCall("search.list", "GET", "/search", {"q": "x"}))

    with pytest.raises(YviError) as info:
        tool_call()
    assert info.value.code is ErrorCode.QUOTA_BUDGET_INSUFFICIENT
    assert spy.calls == []
    assert ledger.usage() == {"units": 0, "search": 0}


@pytest.mark.req("TQ-6")
def test_exhausted_bucket_blocks_guard(tmp_path):
    ledger, guard = setup(tmp_path)
    ledger.mark_exhausted("search")
    with pytest.raises(YviError):
        guard.require(Estimate(search=1))
    guard.require(Estimate(units=5))  # units still fine


@pytest.mark.req("CON-3", "FR-7.3")
def test_units_model_message(tmp_path):
    ledger, guard = setup(tmp_path, model="units", budget_units=500)
    est = estimate("find_similar_videos", {}, load_quota_config("units"))
    assert est == Estimate(units=310, search=0)
    ledger.record("videos.list", 200, "units", "ok")
    with pytest.raises(YviError) as info:
        guard.require(est)
    assert info.value.message.startswith("Estimated cost: 310 units. Remaining today: 250 units.")


@pytest.mark.req("FR-7.3")
def test_search_estimate_without_search_bucket_is_refused(tmp_path):
    _, guard = setup(tmp_path, model="units")
    with pytest.raises(YviError):
        guard.require(Estimate(search=1))


@pytest.mark.req("FR-7.6")
def test_time_formatting_helpers():
    assert format_local(datetime(2026, 11, 21, 8, 0, tzinfo=UTC), IST) == "13:30 IST"
    windows_style = timezone(timedelta(hours=5, minutes=30), "India Standard Time")
    assert tz_abbreviation(datetime(2026, 1, 1, tzinfo=windows_style)) == "IST"
    assert format_local(datetime(2026, 11, 21, 8, 0, tzinfo=UTC))  # machine local zone, any value


@pytest.mark.req("FR-7.2", "NFR-PERF-6")
@pytest.mark.parametrize(
    ("tool", "params", "expected"),
    [
        ("resolve_input", {"ref": "https://youtube.com/c/somename"}, Estimate(units=1, search=1)),
        ("resolve_input", {"ref": "@la_channel1"}, Estimate(units=1, search=0)),
        ("get_video_details", {"refs": ["a"] * 51}, Estimate(units=3)),
        ("get_video_details", {"refs": ["a"]}, Estimate(units=2)),
        ("get_channel_details", {"ref": "x"}, Estimate(units=4)),
        ("get_channel_details", {"ref": "x", "recent_uploads": 0}, Estimate(units=3)),
        ("search_videos", {}, Estimate(units=2, search=1)),
        ("find_similar_videos", {}, Estimate(units=10, search=3)),
        ("find_similar_channels", {}, Estimate(units=60, search=3)),
        ("recommend_videos", {}, Estimate(units=40, search=3)),
        ("analyse_engagement", {}, Estimate(units=50)),
        ("plan_playlist", {}, Estimate(units=20, search=5)),
        ("create_playlist", {"items": 10}, Estimate(units=550)),
        ("create_playlist", {"items": ["a", "b"]}, Estimate(units=150)),
        ("create_playlist", {}, Estimate(units=50)),
        ("analyse_playlist", {}, Estimate(units=3)),
        ("get_quota_status", {}, Estimate()),
        ("auth_status", None, Estimate()),
    ],
)
def test_estimator_table(tool, params, expected):
    assert estimate(tool, params) == expected


@pytest.mark.req("FR-7.2")
def test_estimator_unknown_tool():
    with pytest.raises(ValueError):
        estimate("delete_everything", {})


@pytest.mark.req("FR-7.3", "IR-4")
@pytest.mark.parametrize(("mode", "suggests_fixture"), [("fixture", False), ("live", True)])
def test_hint_suggests_fixture_mode_only_outside_it(tmp_path, mode, suggests_fixture):
    """Flagged in SK-1 eval case 3: telling a fixture-mode user to "use fixture mode" is no help."""
    settings = Settings(_env_file=None, mode=mode, data_dir=tmp_path, budget_search=0)
    guard = QuotaGuard(Ledger(settings, clock=FixedClock(NOW)), local_tz=IST)
    with pytest.raises(YviError) as info:
        guard.require(Estimate(units=1, search=1))
    hint = info.value.hint
    assert ("YVI_MODE=fixture" in hint) is suggests_fixture
    assert hint.startswith("Wait for the daily reset")
    if not suggests_fixture:
        assert "YVI_BUDGET_SEARCH" in hint


@pytest.mark.req("FR-7.5", "IR-4", "TQ-8")
def test_exhausted_bucket_is_quota_exceeded_not_a_budget_problem(tmp_path):
    # Regression (defect-log #16): after YouTube said quotaExceeded, the guard answered
    # QUOTA_BUDGET_INSUFFICIENT and told the user to raise YVI_BUDGET_*, which cannot help.
    ledger, guard = setup(tmp_path)
    ledger.mark_exhausted("search")
    with pytest.raises(YviError) as err:
        guard.require(Estimate(units=2, search=1))
    assert err.value.code is ErrorCode.QUOTA_EXCEEDED
    assert err.value.hint == QUOTA_HINT
    assert "YVI_BUDGET" not in str(err.value)
    assert "Resets 13:30 IST" in err.value.message
    assert err.value.details["bucket"] == "search"
    assert err.value.details["sent"] is False
    guard.require(Estimate(units=5))  # the units bucket is not exhausted, so it still works
