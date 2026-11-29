"""scripts/live_smoke.py: percentiles, budget and data-dir choice, no key (TQ-5)."""

# Owner: PK, Day 7

import argparse
import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("live_smoke", ROOT / "scripts" / "live_smoke.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["live_smoke"] = module
    spec.loader.exec_module(module)
    return module


live_smoke = _load()


@pytest.fixture
def clean_env(monkeypatch, tmp_path):
    for name in list(os.environ):
        if name.startswith("YVI_"):
            monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)  # no .env here


@pytest.mark.req("TQ-5")
def test_percentile_nearest_rank():
    assert live_smoke.percentile([30.0, 10.0, 20.0], 50) == 20.0
    assert live_smoke.percentile([30.0, 10.0, 20.0], 95) == 30.0
    assert live_smoke.percentile([5.0], 95) == 5.0


@pytest.mark.req("TQ-5", "NFR-BR-2")
def test_settings_use_the_run_budget_and_a_temp_dir(clean_env, monkeypatch, tmp_path):
    monkeypatch.setenv("YVI_API_KEY", "test-key")
    args = argparse.Namespace(oauth=False, perf=False, budget_search=5, budget_units=500)
    settings = live_smoke.build_settings(args)
    assert settings.mode == "live" and settings.read_only is True
    assert (settings.budget_search, settings.budget_units) == (5, 500)
    assert settings.data_dir.name.startswith("yvi-live-")


@pytest.mark.req("TQ-5")
def test_no_key_stops_before_any_call(clean_env):
    with pytest.raises(SystemExit, match="YVI_API_KEY is not set"):
        live_smoke.main([])
