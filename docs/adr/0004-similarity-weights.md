# ADR-0004: Default similarity weights

## Status

Accepted – calibration on Day 8.

## Context

FR-1, FR-2, and FR-3 need deterministic rankings that the server can explain using metadata. TBD-4 requires configurable defaults and evaluates them later against labelled examples. Subscriber counts must stay out of channel ranking under FR-2.5.

## Decision

Use the defaults in `src/yvi_mcp/data/weights.toml`.

| Feature | Scoring defaults | Rationale |
| --- | --- | --- |
| FR-1 Similar videos | Text cosine 0.55, category match 0.15, topic Jaccard 0.15, duration similarity 0.10, language match 0.05 | Text captures specific concepts. Category and topic matches support relevance when descriptions are sparse. Duration and language refine the order. |
| FR-2 Similar channels | Text cosine 0.45, topic Jaccard 0.20, category mix cosine 0.25, median duration similarity 0.10 | Recent upload categories help distinguish what a channel publishes from what its branding says. Text and topics describe subject matter. Median duration adds a signal for typical format. |
| FR-3 Recommendations | Interest profile cosine 0.80, category affinity 0.20 | Similarity to the user's profile drives recommendations, with category affinity reinforcing recurring interests. |

FR-3 gives likes, playlist items, and subscriptions source weights of 1.0, 0.7, and 0.4. These reflect the strength of an individual action. The default decay is a 180-day half-life for dated activity and a 100-position half-life for likes.

Use weighted feature contributions to explain scores. Resolve score ties by ascending resource ID.

## Consequences

- Adjust weights in configuration and rerun ranking and quota tests after changes.
- Missing upload data contributes zero to category mix and duration in FR-2. Channels with sparse metadata can still match on text or topics.
- Day 8 compares the defaults with candidate weights on labelled fixture pairs using nDCG@10. Keep the defaults unless the gain is at least 0.02.

## Brain sources

[[tfidf-cosine]] [[fr1-similarity]] [[fr2-channel-similarity]]
