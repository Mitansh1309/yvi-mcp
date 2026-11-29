"""Metric and label checks for the offline similarity calibration."""

import json
import math
import runpy
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from yvi_mcp.config import load_weights

ROOT = Path(__file__).resolve().parents[2]
calibration = runpy.run_path(str(ROOT / "scripts" / "calibrate_weights.py"))


@pytest.mark.req("TBD-4")
def test_ndcg_discounts_rank_and_normalizes_by_ideal_gain():
    grades = {"best": 2, "relevant": 1}
    ndcg = calibration["ndcg_at_10"]
    ideal = 3 + 1 / math.log2(3)
    assert ndcg(["best", "relevant", "unrelated"], grades) == pytest.approx(1.0)
    assert ndcg(["relevant", "unrelated", "best"], grades) == pytest.approx((1 + 3 / 2) / ideal)
    assert ndcg(["unrelated"] * 10 + ["best"], grades) == 0
    assert ndcg(["best"], {}) == 0


@pytest.mark.req("TBD-4")
def test_weight_grid_covers_all_non_negative_combinations_in_005_steps():
    baseline = load_weights()["video"]
    grid = calibration["_grid"](baseline)
    assert tuple(grid[0]) == tuple(baseline.values())
    choices = grid[1:]
    assert len(choices) == math.comb(24, 4) == len(set(map(tuple, choices)))
    assert np.all(choices >= 0)
    assert np.allclose(choices.sum(axis=1), 1)
    assert np.allclose(choices * 20, np.round(choices * 20))


@pytest.mark.req("TBD-4", "NFR-SEC-5")
def test_labelled_pairs_cover_five_seeds_in_each_of_six_topics():
    labels = json.loads(calibration["LABELS_PATH"].read_text(encoding="utf-8"))
    assert Counter(seed[:2] for seed in labels) == dict.fromkeys(("LA", "PY", "ML", "PC", "GC", "IH"), 5)
    for seed, grades in labels.items():
        assert seed not in grades
        assert len(grades) == 29
        assert all(candidate.startswith(seed[:2]) for candidate in grades)
        assert set(grades.values()) <= {1, 2}
