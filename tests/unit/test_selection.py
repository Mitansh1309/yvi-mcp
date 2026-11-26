"""Knapsack playlist selection (FR-5.5, NFR-PERF-4)."""

import itertools
import random
import time

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from yvi_mcp.services.playlist_planner import MAX_UPPER_S, select


def brute_force(durations, relevance, lower, upper, max_items):
    """Best Σ relevance over every subset with total in [lower, upper] and at most max_items items."""
    best = None
    for size in range(1, min(max_items, len(durations)) + 1):
        for combo in itertools.combinations(range(len(durations)), size):
            total = sum(durations[i] for i in combo)
            if lower <= total <= upper:
                value = sum(relevance[i] for i in combo)
                best = value if best is None else max(best, value)
    return best


@st.composite
def problems(draw):
    n = draw(st.integers(min_value=1, max_value=12))
    # Multiples of 10 s, so the 10-second units are exact and brute force is the true optimum.
    durations = [10 * draw(st.integers(min_value=1, max_value=180)) for _ in range(n)]
    relevance = [draw(st.floats(min_value=0, max_value=1, allow_nan=False)) for _ in range(n)]
    upper = 10 * draw(st.integers(min_value=1, max_value=sum(durations) // 10 + 30))
    lower = upper - 10 * draw(st.integers(min_value=0, max_value=upper // 10))
    return durations, relevance, lower, upper


@pytest.mark.req("FR-5.5")
@settings(max_examples=200, deadline=None)
@given(problems())
def test_select_matches_brute_force_optimum(problem):
    durations, relevance, lower, upper = problem
    ids = [f"V{i:010d}" for i in range(len(durations))]
    chosen = select(durations, relevance, ids, lower, upper, max_items=len(durations))
    optimum = brute_force(durations, relevance, lower, upper, len(durations))
    if optimum is None:
        assert chosen == []
    else:
        assert chosen
        assert lower <= sum(durations[i] for i in chosen) <= upper
        assert sum(relevance[i] for i in chosen) == pytest.approx(optimum, abs=1e-9)


@pytest.mark.req("FR-5.5")
@settings(max_examples=200, deadline=None)
@given(
    st.lists(st.integers(min_value=1, max_value=3600), min_size=1, max_size=12),
    st.integers(min_value=60, max_value=7200),
    st.integers(min_value=0, max_value=50),
)
def test_any_choice_respects_the_exact_window(durations, upper, tolerance):
    lower = upper * (100 - tolerance) // 100
    ids = [f"V{i:010d}" for i in range(len(durations))]
    chosen = select(durations, [0.5] * len(durations), ids, lower, upper, max_items=len(durations))
    if chosen:
        assert lower <= sum(durations[i] for i in chosen) <= upper


@pytest.mark.req("FR-5.5")
@pytest.mark.parametrize(
    ("durations", "lower", "upper"),
    [([600, 700], 1400, 1500), ([2000], 100, 1000), ([], 0, 600), ([600], 700, 600)],
)
def test_empty_when_infeasible(durations, lower, upper):
    ids = [f"V{i:010d}" for i in range(len(durations))]
    assert select(durations, [1.0] * len(durations), ids, lower, upper, max_items=10) == []


@pytest.mark.req("FR-5.5")
def test_max_items_respected():
    durations = [300] * 10
    relevance = [0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.05]
    ids = [f"V{i:010d}" for i in range(10)]
    chosen = select(durations, relevance, ids, 900, 3000, max_items=3)
    assert len(chosen) <= 3
    assert sum(durations[i] for i in chosen) >= 900
    assert chosen == [0, 1, 2]


@pytest.mark.req("FR-5.5")
def test_max_items_infeasible_returns_empty():
    assert select([300] * 4, [1.0] * 4, ["A", "B", "C", "D"], 1200, 1200, max_items=2) == []


@pytest.mark.req("FR-5.5")
def test_exact_total_not_lost_to_unit_rounding():
    # 299 s and 301 s round up to 30 + 31 units, but their exact total is 600 s.
    assert select([299, 301], [0.7, 0.8], ["A", "B"], 600, 600, max_items=2) == [0, 1]


@pytest.mark.req("FR-5.5")
def test_item_limit_keeps_a_single_video_that_fits():
    # The best pair is over max_items; the 540 s video alone still fits [540, 600].
    assert select([540, 60], [0.4, 0.9], ["A", "B"], 540, 600, max_items=1) == [0]


@pytest.mark.req("FR-5.5")
@settings(max_examples=200, deadline=None)
@given(problems(), st.integers(min_value=1, max_value=4))
def test_select_matches_brute_force_with_item_limit(problem, max_items):
    durations, relevance, lower, upper = problem
    ids = [f"V{i:010d}" for i in range(len(durations))]
    chosen = select(durations, relevance, ids, lower, upper, max_items=max_items)
    optimum = brute_force(durations, relevance, lower, upper, max_items)
    if optimum is None:
        assert chosen == []
    else:
        assert 0 < len(chosen) <= max_items
        assert lower <= sum(durations[i] for i in chosen) <= upper
        assert sum(relevance[i] for i in chosen) == pytest.approx(optimum, abs=1e-9)


@pytest.mark.req("FR-5.5")
def test_deterministic_for_equal_relevance():
    durations = [300, 300, 300, 300]
    ids = ["VIDEO000004", "VIDEO000002", "VIDEO000003", "VIDEO000001"]
    first = select(durations, [0.5] * 4, ids, 600, 600, max_items=4)
    shuffled = [3, 1, 2, 0]
    second = select(
        [durations[i] for i in shuffled], [0.5] * 4, [ids[i] for i in shuffled], 600, 600, max_items=4
    )
    assert sorted(ids[i] for i in first) == sorted(ids[shuffled[i]] for i in second)
    assert len(first) == 2


@pytest.mark.req("FR-5.5")
def test_rejects_upper_over_600_minutes_and_mismatched_lists():
    with pytest.raises(ValueError, match="600 minutes"):
        select([60], [1.0], ["A"], 0, MAX_UPPER_S + 1, max_items=1)
    with pytest.raises(ValueError, match="same length"):
        select([60, 60], [1.0], ["A"], 0, 600, max_items=1)


@pytest.mark.req("FR-5.5")
def test_zero_max_items_or_bad_window_is_empty():
    assert select([60], [1.0], ["A"], 0, 600, max_items=0) == []
    assert select([60], [1.0], ["A"], 0, 0, max_items=1) == []


@pytest.mark.req("NFR-PERF-4")
def test_600_minutes_with_200_items_under_500_ms():
    rng = random.Random(42)  # noqa: S311 - test data, not security
    durations = [rng.randint(240, 1200) for _ in range(200)]
    relevance = [rng.random() for _ in range(200)]
    ids = [f"V{i:010d}" for i in range(200)]
    start = time.perf_counter()
    chosen = select(durations, relevance, ids, 32_400, 36_000, max_items=50)
    elapsed = time.perf_counter() - start
    assert chosen
    assert 32_400 <= sum(durations[i] for i in chosen) <= 36_000
    assert len(chosen) <= 50
    assert elapsed < 0.5
