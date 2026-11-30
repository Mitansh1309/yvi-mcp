"""Calibrate FR-1 video weights on the labelled fixture pairs (B9, TBD-4)."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from itertools import combinations, pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

import numpy as np

from yvi_mcp.config import Settings, load_weights
from yvi_mcp.server.context import build_context
from yvi_mcp.services.similar_videos import _PER_CHANNEL, _candidate_ids, _document
from yvi_mcp.services.similarity import score_video
from yvi_mcp.services.text import TfidfIndex
from yvi_mcp.transports.fixture import FixtureTransport

if TYPE_CHECKING:
    from yvi_mcp.models import Video
    from yvi_mcp.server.context import AppContext

ROOT = Path(__file__).resolve().parents[1]
LABELS_PATH = ROOT / "tests" / "data" / "labelled_pairs.json"
WEIGHTS_PATH = ROOT / "src" / "yvi_mcp" / "data" / "weights.toml"
MIN_GAIN = 0.02
TOP_K = 10
_DISCOUNTS = tuple(1 / math.log2(rank + 1) for rank in range(1, TOP_K + 1))
# Keep the initial B9 weights as the reference so the recorded comparison can be reproduced.
_B9_BASELINE = {
    "text_cos": 0.55,
    "category_match": 0.15,
    "topic_jaccard": 0.15,
    "duration_sim": 0.10,
    "language_match": 0.05,
}


def _discounted_gain(grades: Iterable[int]) -> float:
    return sum((2**grade - 1) * discount for grade, discount in zip(grades, _DISCOUNTS, strict=False))


def ndcg_at_10(ranked: Iterable[str], grades: Mapping[str, int]) -> float:
    """Discount graded relevance by rank and normalize against an ideal ranking."""
    ideal = _discounted_gain(sorted(grades.values(), reverse=True))
    return _discounted_gain(grades.get(identifier, 0) for identifier in ranked) / ideal if ideal else 0.0


def _grid(baseline: Mapping[str, float]) -> np.ndarray:
    """Enumerate normalized weights in 0.05 steps while retaining all five signals."""
    steps = 20
    minimum = [6 if feature == "text_cos" else 1 for feature in baseline]
    separators = steps - sum(minimum) + len(minimum) - 1
    grid = [
        [
            (right - left - 1 + floor) / steps
            for (left, right), floor in zip(pairwise((-1, *row, separators)), minimum, strict=True)
        ]
        for row in combinations(range(separators), len(minimum) - 1)
    ]
    return np.array([list(baseline.values()), *grid])


def _features(ctx: AppContext, seed_id: str, keys: Sequence[str]) -> tuple[list[Video], np.ndarray]:
    (seed,) = ctx.provider.videos([seed_id])
    seed_doc = _document(seed)
    ids = _candidate_ids(ctx, seed, seed_doc, set(), None, None)
    candidates = sorted(
        (
            video
            for video in ctx.provider.videos(ids)
            if video.privacy_status == "public"
            and video.embeddable
            and video.live_broadcast_content == "none"
        ),
        key=lambda video: video.id,
    )
    docs = [_document(video) for video in candidates]
    index = TfidfIndex.fit([seed_doc, *docs])
    seed_vec = index.vector(seed_doc)
    unit_weights = dict.fromkeys(keys, 1.0)
    features = []
    for video, doc in zip(candidates, docs, strict=True):
        _, contributions = score_video(seed_vec, index.vector(doc), seed, video, unit_weights)
        features.append([contributions[key] for key in keys])
    return candidates, np.array(features).reshape(len(candidates), len(keys))


def _ranked_ids(candidates: list[Video], order: Iterable[int]) -> Iterable[str]:
    channels: Counter[str] = Counter()
    for index in order:
        video = candidates[index]
        if channels[video.channel_id] < _PER_CHANNEL:
            channels[video.channel_id] += 1
            yield video.id


def _scores(
    ctx: AppContext, labels: dict[str, dict[str, int]], baseline: dict[str, float], grid: np.ndarray
) -> np.ndarray:
    rows = []
    for seed, grades in labels.items():
        candidates, features = _features(ctx, seed, tuple(baseline))
        # Match the service's score rounding and use the candidate ID order to break ties.
        scores = np.round(grid @ features.T, decimals=4)
        rows.append(
            [
                ndcg_at_10(_ranked_ids(candidates, order), grades)
                for order in np.argsort(-scores, kind="stable")
            ]
        )
    return np.array(rows)


def _update_weights(weights: dict[str, float]) -> None:
    lines = WEIGHTS_PATH.read_text(encoding="utf-8").splitlines()
    in_video = False
    for index, line in enumerate(lines):
        if line.startswith("["):
            in_video = line == "[video]"
        key = line.partition("=")[0].strip()
        if in_video and key in weights:
            lines[index] = f"{key} = {weights[key]:.2f}"
    WEIGHTS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _report_held_out(scores: np.ndarray, groups: Mapping[str, list[int]]) -> None:
    """Tune on one part of each topic and score the selected weights on the other part."""
    first_three = [index for group in groups.values() for index in group[:3]]
    last_two = [index for group in groups.values() for index in group[3:]]
    print("\n| Training seeds | Held-out seeds | B9 baseline nDCG@10 | Selected nDCG@10 | Gain |")
    print("|---:|---:|---:|---:|---:|")
    for training, held_out in ((first_three, last_two), (last_two, first_three)):
        selected = int(scores[training].mean(axis=0).argmax())
        baseline = scores[held_out, 0].mean()
        calibrated = scores[held_out, selected].mean()
        print(
            f"| {len(training)} | {len(held_out)} | "
            f"{baseline:.4f} | {calibrated:.4f} | {calibrated - baseline:+.4f} |"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run", action="store_true", help="print the evaluation without updating weights"
    )
    args = parser.parse_args(argv)
    labels = dict(sorted(json.loads(LABELS_PATH.read_text(encoding="utf-8")).items()))
    baseline = _B9_BASELINE
    grid = _grid(baseline)
    with TemporaryDirectory(prefix="yvi-calibrate-") as tmp:
        settings = Settings(_env_file=None, mode="fixture", data_dir=Path(tmp), safe_search="moderate")
        ctx = build_context(settings, base_transport=FixtureTransport(profile="default", fail={}))
        try:
            scores = _scores(ctx, labels, baseline, grid)
        finally:
            ctx.ledger.close()

    averages = scores.mean(axis=0)
    best = int(averages.argmax())
    gain = float(averages[best] - averages[0])
    winning_weights = dict(zip(baseline, map(float, grid[best]), strict=True))
    topics = sorted({seed[:2] for seed in labels})
    groups = {topic: [i for i, seed in enumerate(labels) if seed.startswith(topic)] for topic in topics}
    print("| Topic | B9 baseline nDCG@10 | Best nDCG@10 | Gain |")
    print("|---|---:|---:|---:|")
    for topic, group in groups.items():
        topic_scores = scores[group].mean(axis=0)
        topic_gain = topic_scores[best] - topic_scores[0]
        print(f"| {topic} | {topic_scores[0]:.4f} | {topic_scores[best]:.4f} | {topic_gain:+.4f} |")
    print(f"| Overall | {averages[0]:.4f} | {averages[best]:.4f} | {gain:+.4f} |")
    print(
        "Best video weights: " + ", ".join(f"{name}={value:.2f}" for name, value in winning_weights.items())
    )
    _report_held_out(scores, groups)
    if gain >= MIN_GAIN and not args.dry_run:
        if load_weights()["video"] != winning_weights:
            _update_weights(winning_weights)
            print("Updated the video weights.")
        else:
            print("The best video weights are already configured.")
    elif gain >= MIN_GAIN:
        print("Dry run. The gain meets the 0.02 threshold.")
    else:
        print("Kept the configured weights. The gain is below 0.02.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
