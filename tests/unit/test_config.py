import pytest
from pydantic import ValidationError

from yvi_mcp.config import Settings, load_quota_config, load_weights


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Isolate every test from the developer's real YVI_* variables."""
    import os

    for name in list(os.environ):
        if name.startswith("YVI_"):
            monkeypatch.delenv(name)


def make(**kwargs) -> Settings:
    return Settings(_env_file=None, **kwargs)


@pytest.mark.req("AS-3")
def test_defaults():
    s = make()
    assert s.mode == "live"
    assert s.read_only is False
    assert s.safe_search == "moderate"
    assert s.region == "IN"
    assert s.plan_ttl_minutes == 15
    assert s.fixture_user == "default"
    assert s.fixture_auth == "ok"
    assert s.live_video_id == "dQw4w9WgXcQ"
    assert s.api_key is None
    assert s.data_dir.name == "yvi-mcp"


@pytest.mark.req("AS-3")
def test_env_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("YVI_MODE", "fixture")
    monkeypatch.setenv("YVI_REGION", "US")
    monkeypatch.setenv("YVI_SAFE_SEARCH", "strict")
    monkeypatch.setenv("YVI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("YVI_API_KEY", "TEST-api-key")
    monkeypatch.setenv("YVI_PLAN_TTL_MINUTES", "5")
    s = make()
    assert (s.mode, s.region, s.safe_search, s.plan_ttl_minutes) == ("fixture", "US", "strict", 5)
    assert s.data_dir == tmp_path
    assert s.api_key.get_secret_value() == "TEST-api-key"
    assert "TEST-api-key" not in repr(s)


@pytest.mark.req("NFR-SAFE-5")
def test_fixture_mode_makes_read_only_true_by_default():
    assert make(mode="fixture").read_only is True
    assert make(mode="live").read_only is False


@pytest.mark.req("NFR-SAFE-5")
def test_explicit_read_only_wins(monkeypatch):
    assert make(mode="fixture", read_only=False).read_only is False
    monkeypatch.setenv("YVI_MODE", "fixture")
    monkeypatch.setenv("YVI_READ_ONLY", "false")
    assert make().read_only is False


@pytest.mark.req("AS-3")
def test_empty_env_values_use_defaults(monkeypatch):
    monkeypatch.setenv("YVI_MODE", "")
    monkeypatch.setenv("YVI_SAFE_SEARCH", "")
    s = make()
    assert s.mode == "live"
    assert s.safe_search == "moderate"


@pytest.mark.req("AS-3")
def test_invalid_mode_rejected():
    with pytest.raises(ValidationError):
        make(mode="staging")


@pytest.mark.req("FR-7.4", "CON-3")
def test_budget_above_limit_rejected():
    with pytest.raises(ValidationError, match="exceeds the daily limit"):
        make(budget_units=10001)
    with pytest.raises(ValidationError, match="exceeds the daily limit"):
        make(budget_search=101)


@pytest.mark.req("FR-7.4")
def test_budget_within_limit_and_budgets_helper():
    s = make(budget_units=500, budget_search=5)
    assert s.budgets() == {"units": 500, "search": 5}
    assert make().budgets() == {"units": 10000, "search": 100}


@pytest.mark.req("FR-7.4", "CON-3")
def test_units_model_has_no_search_bucket():
    s = make(quota_model="units", budget_search=500)  # search budget is irrelevant in the units model
    assert s.budgets() == {"units": 10000}


@pytest.mark.req("CON-3")
def test_both_quota_models_load():
    buckets = load_quota_config()
    assert buckets.model == "buckets"
    assert buckets.limits == {"units": 10000, "search": 100}
    assert buckets.buckets == ["units", "search"]
    assert buckets.reserve_percent == 10
    assert buckets.timezone == "America/Los_Angeles"
    assert buckets.costs["search.list"] == 100
    assert buckets.costs["playlistItems.insert"] == 50

    units = load_quota_config("units")
    assert units.model == "units"
    assert units.limits == {"units": 10000}
    assert units.buckets == ["units"]


@pytest.mark.req("CON-3")
def test_unknown_quota_model_rejected():
    with pytest.raises(ValueError):
        load_quota_config("credits")  # type: ignore[arg-type]


@pytest.mark.req("AS-3")
def test_weights_load_and_sum_to_one():
    w = load_weights()
    assert set(w) >= {"video", "channel", "recommend", "planner"}
    assert sum(w["video"].values()) == pytest.approx(1.0)
    assert sum(w["channel"].values()) == pytest.approx(1.0)
    assert w["recommend"]["profile_cos"] + w["recommend"]["category_affinity"] == pytest.approx(1.0)
    assert w["planner"]["relevance_cos"] + w["planner"]["search_rank"] == pytest.approx(1.0)
