from datetime import UTC, datetime

import pytest

from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import ApiCall, FixedClock
from yvi_mcp.providers.errors import map_api_error, network_error
from yvi_mcp.quota.ledger import Ledger
from yvi_mcp.runtime import CallInfo, current_call
from yvi_mcp.transports.quota import QuotaTrackingTransport

SEARCH = ApiCall("search.list", "GET", "/search", {"q": "x"})
VIDEOS = ApiCall("videos.list", "GET", "/videos", {"id": "LA000000001"})


class Inner:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def send(self, call):
        self.calls.append(call)
        outcome = self.outcomes.pop(0) if self.outcomes else {"items": []}
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def setup(tmp_path, *outcomes):
    settings = Settings(_env_file=None, mode="fixture", data_dir=tmp_path)
    ledger = Ledger(settings, clock=FixedClock(datetime(2026, 11, 20, 12, tzinfo=UTC)))
    inner = Inner(*outcomes)
    return QuotaTrackingTransport(inner, ledger), inner, ledger


def rows(ledger):
    return ledger.conn.execute("SELECT api_method, bucket, cost, outcome, call_id FROM ledger").fetchall()


@pytest.mark.req("FR-7.1")
def test_success_is_charged_with_call_id(tmp_path):
    transport, inner, ledger = setup(tmp_path, {"items": [1]})
    token = current_call.set(CallInfo("search_videos", call_id="abc"))
    try:
        assert transport.send(SEARCH) == {"items": [1]}
    finally:
        current_call.reset(token)
    assert rows(ledger) == [("search.list", "search", 1, "ok", "abc")]
    assert len(inner.calls) == 1


@pytest.mark.req("FR-7.1")
def test_failure_that_reached_youtube_is_still_charged(tmp_path):
    transport, _, ledger = setup(
        tmp_path, map_api_error(404, {"error": {"errors": [{"reason": "videoNotFound"}]}})
    )
    with pytest.raises(YviError):
        transport.send(VIDEOS)
    assert rows(ledger) == [("videos.list", "units", 1, "NOT_FOUND", None)]


@pytest.mark.req("FR-7.1")
def test_failure_before_reaching_youtube_costs_nothing(tmp_path):
    transport, _, ledger = setup(tmp_path, network_error("timeout"))
    with pytest.raises(YviError):
        transport.send(VIDEOS)
    assert rows(ledger) == [("videos.list", "units", 0, "UPSTREAM_ERROR", None)]


@pytest.mark.req("FR-7.5")
def test_quota_exceeded_marks_bucket_and_next_call_fails_fast(tmp_path):
    quota = map_api_error(403, {"error": {"errors": [{"reason": "quotaExceeded"}]}})
    transport, inner, ledger = setup(tmp_path, quota)
    with pytest.raises(YviError):
        transport.send(SEARCH)
    assert ledger.is_exhausted("search")

    with pytest.raises(YviError) as info:
        transport.send(SEARCH)
    assert info.value.code is ErrorCode.QUOTA_EXCEEDED
    assert info.value.details == {"bucket": "search", "sent": False}
    assert "13:30 IST" in info.value.hint
    assert len(inner.calls) == 1  # second call never reached the inner transport

    assert transport.send(VIDEOS) == {"items": []}  # other bucket unaffected
