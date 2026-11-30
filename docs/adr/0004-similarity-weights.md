# ADR-0004: Default similarity weights

## Status

Accepted – calibrated on 2026-11-29. Closes TBD-4.

## Context

FR-1, FR-2, and FR-3 need deterministic rankings that the server can explain using metadata. TBD-4 requires configurable defaults and evaluates them later against labelled examples. Subscriber counts must stay out of channel ranking under FR-2.5.

## Decision

Use the defaults in `src/yvi_mcp/data/weights.toml`.

| Feature | Scoring defaults | Rationale |
| --- | --- | --- |
| FR-1 Similar videos | Text cosine 0.75, category match 0.05, topic Jaccard 0.05, duration similarity 0.05, language match 0.10 | Best mean nDCG@10 under the calibration constraints. Text has the largest share because YouTube topic categories can be broad. |
| FR-2 Similar channels | Text cosine 0.45, topic Jaccard 0.20, category mix cosine 0.25, median duration similarity 0.10 | Recent upload categories help distinguish what a channel publishes from what its branding says. Text and topics describe subject matter. Median duration adds a signal for typical format. |
| FR-3 Recommendations | Interest profile cosine 0.80, category affinity 0.20 | Similarity to the user's profile drives recommendations, with category affinity reinforcing recurring interests. |

FR-3 gives likes, playlist items, and subscriptions source weights of 1.0, 0.7, and 0.4. These reflect the strength of an individual action. The default decay is a 180-day half-life for dated activity and a 100-position half-life for likes.

Use weighted feature contributions to explain scores. Resolve score ties by ascending resource ID.

The calibration used the fixture search and upload candidates, score rounding, and the three-per-channel cap from FR-1.
The grid tested 1,001 weight combinations at 0.05 increments. Each weight was at least 0.05, and text cosine
was at least 0.30. Each of the six topics supplied five seeds. A candidate in the same topic received grade 1,
or grade 2 if the titles shared a subtopic keyword.

| Topic | Initial nDCG@10 | Calibrated nDCG@10 | Gain |
| --- | ---: | ---: | ---: |
| Guitar chords | 0.8740 | 0.8795 | +0.0055 |
| Indian history | 0.9097 | 0.9403 | +0.0306 |
| Linear algebra | 0.8944 | 0.8881 | -0.0063 |
| Machine learning | 0.8738 | 0.9440 | +0.0702 |
| Pasta cooking | 0.8785 | 0.8839 | +0.0054 |
| Python basics | 0.8997 | 0.9321 | +0.0324 |
| **Overall** | **0.8883** | **0.9113** | **+0.0230** |

### Held-out check

Within each topic, sort the seeds by video ID. Fit the weights using the first three seeds and evaluate on the
last two, then reverse the split. Gains below are relative to the initial B9 weights on the same held-out seeds.

| Training per topic | Held out per topic | Unconstrained selection | Unconstrained gain | Constrained gain |
| --- | --- | --- | ---: | ---: |
| First three | Last two | Language 0.95, text 0.05 | +0.0149 | +0.0153 |
| Last two | First three | Topic 0.95, text 0.05 | +0.0281 | +0.0229 |

The unconstrained all-seed gain was +0.0251, with 0.95 on topic overlap. Its dominant signal changed with the
training split. The floors keep all five ranking signals active and limit the dependence on any one category signal.

## Consequences

- Adjust weights in configuration and rerun ranking and quota tests after changes.
- Missing upload data contributes zero to category mix and duration in FR-2. Channels with sparse metadata can still match on text or topics.
- The constrained all-seed gain exceeded the 0.02 threshold for applying new weights. Held-out gains varied by
  split. The evaluation measures relevance on synthetic labels and leaves FR-2 and FR-3 defaults in place.
- Run `uv run python scripts/calibrate_weights.py --dry-run` to reproduce the constrained comparison and both
  constrained held-out results.

## Brain sources

[[tfidf-cosine]] [[fr1-similarity]] [[fr2-channel-similarity]] [[calibration-results]]
