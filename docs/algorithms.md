# Ranking, engagement and playlist algorithms

The examples use the bundled [synthetic corpus](../src/yvi_mcp/data/corpus.json) and the default
[weights](../src/yvi_mcp/data/weights.toml). Each tool example uses fixture mode with a fresh data
directory. The recommendation example uses the default fixture user and a clock set to 2026-11-29
at 12:00 UTC. [Architecture](architecture.md) · [Tool reference](tool-reference.md)

## Tokenization and TF-IDF

Normalize text to Unicode NFKC and lowercase, remove URLs and chapter timestamps, then split at
punctuation and whitespace. Letters, digits, underscores and combining marks remain together, so
Devanagari words keep their vowel marks. Drop one-character tokens, all-digit tokens and
stopwords. Strip a trailing `s` from words longer than four characters, with exceptions for
`ss` and `matrices`. [Tokenizer](../src/yvi_mcp/services/text.py)

| Document | Term counts |
| --- | --- |
| Video | Title ×3, tags ×2, first 1,000 characters of the description ×1 and parsed chapter titles ×1 |
| Channel | Title ×3, keywords ×2, description ×1 and each profiled upload's title and tags ×1 |

For a set of `N` documents, `df(t)` counts documents containing term `t`. A raw coordinate is
`count(t, d) × (ln((1 + N) / (1 + df(t))) + 1)`. Divide the vector by its Euclidean norm.
Cosine similarity is the dot product of two such normalized sparse vectors. An empty vector has
zero similarity. Top terms are ordered by weight, with alphabetical ties.

Using just the titles of `LA000000001`, `LA000000002` and `PC000000001`, the first title
yields `linear, algebra, rank, dimension`. The term `linear` appears in two documents, so its
IDF is `ln(4/3) + 1 = 1.2877`. The term `rank` appears in one, so its IDF is
`ln(4/2) + 1 = 1.6931`. In the first title's normalized vector, their coordinates are
0.4280 and 0.5628 respectively. The tools use the weighted documents above when ranking.

## Similar videos (FR-1)

Build up to three queries from the seed's top terms and title. The search limits are 50, 50 and
40. Add up to 10 uploads from the seed channel when allowed, for a maximum of 150 candidates.
Remove duplicate IDs and the seed. Check public visibility, embeddability, broadcast status and
the requested duration, language, date and channel filters. Fit TF-IDF over the seed and the
eligible videos. [Candidate and ranking pipeline](../src/yvi_mcp/services/similar_videos.py)

| Feature | Calculation | Weight |
| --- | --- | ---: |
| Text | Cosine of the seed and candidate TF-IDF vectors | 0.75 |
| Category | 1 when the known category IDs match, otherwise 0 | 0.05 |
| Topics | Jaccard overlap, `size(intersection) / size(union)`, or 0 for an empty union | 0.05 |
| Duration | `max(0, 1 − abs(ln(candidate / seed)) / ln(10))` for positive known durations, otherwise 0 | 0.05 |
| Language | 1 for matching known languages, 0 for different languages, 0.5 when either is missing | 0.10 |

Sum the weighted features, round to four decimal places, and sort by descending score then
ascending video ID. Show up to three reasons from the strongest positive contributions. The
returned ranking includes at most three videos per channel. [Scoring and reasons](../src/yvi_mcp/services/similarity.py)

For seed `LA000000001` (265 s), the top result is `LA000000003` (1,153 s).
The weighted terms are approximately `0.27128 + 0.05 + 0.05 + 0.01807 + 0.10 = 0.48940`.
Its reasons include the shared terms `dimension, linear, algebra`, English, and the Education category.

## Similar channels (FR-2)

Use up to three searches for the seed's terms. A legacy custom-URL lookup that needs a search
leaves two for candidate retrieval. Shortlist up to 20 channels by weighted text and topic
similarity on channel metadata. Build full profiles from up to 25 recent uploads per channel.
The category mix divides each category count by the number of uploads with a category. The
duration profile is the median of positive known upload durations.
[Profile and shortlist](../src/yvi_mcp/services/similar_channels.py)

The score is `0.45 × text cosine + 0.20 × topic Jaccard + 0.25 × category-mix cosine
+ 0.10 × duration similarity`. Apply the video duration formula to the two medians. The
category cosine divides the mix dot product by both mix norms, with a zero contribution for
an empty mix. A profile without uploads still uses channel text and topics. Order by score,
then ascending channel ID, and explain positive
contributions. [Channel scoring](../src/yvi_mcp/services/similarity.py)

For `@la_channel1`, Linear algebra Lab 3 ranks first. Both upload mixes are entirely Education
and their medians are 451.5 s and 913 s. The weighted terms are approximately
`0.39359 + 0.20 + 0.25 + 0.06942 = 0.91301`, giving a reported score of 0.9130.

## Personalized recommendations (FR-3)

| Signal | Default maximum | Weight per observation |
| --- | --- | --- |
| Liked videos | 200 | `1.0 × 0.5^(position / 100)`, with position zero first |
| Subscriptions | 200 | `0.4 × 0.5^(age_days / 180)` |
| Saved playlist items | 50 per playlist, up to 20 playlists | `0.7 × 0.5^(age_days / 180)` |

Use video metadata for likes and title plus description for subscriptions and saved items. Fit
TF-IDF over the profile observations and eligible candidates, sum each normalized observation
vector multiplied by its signal weight, then normalize that sum. Category affinity is the
decayed weight of likes in a category divided by the total weight of likes with known
categories. Score a candidate with `0.80 × cosine(interest, candidate) + 0.20 × category_affinity`.
Explanation text can point to a similar liked or saved item, a subscription or a category match.

Retrieve candidates from up to three searches for profile terms and up to ten uploads from
each of five recent subscriptions. Exclude videos already liked or saved in enabled sources.
Sort by score and video ID, cap at two results per channel, and try an alternate category when
the selected items share one known category and an alternative scores at least half the top
score within the channel cap. With fewer than five profile observations, return cold-start
guidance. [Recommendation pipeline](../src/yvi_mcp/services/recommendations.py)

The default fixture has 40 likes, 8 subscriptions and 36 saved items. Its first recommendation,
`PY000000017`, has cosine 0.29075 and Science & Technology affinity 0.52324.
The score is approximately `0.80 × 0.29075 + 0.20 × 0.52324 = 0.33725`.

## Engagement metrics (FR-4)

With the same source caps as recommendations, request metadata for up to 1,000 distinct video
IDs. Count observations, so one video can contribute as both a like and a saved item.
Subscriptions contribute to activity volume but have no associated video duration.
[Sampling and aggregation](../src/yvi_mcp/services/engagement.py)

| Metric | Calculation |
| --- | --- |
| Top channels | Channel observations divided by video observations with a known channel |
| Category share | `100 × category observations / observations with a known category` |
| Topic counts | One count per unique topic per video observation |
| Trends | Counts per source by UTC week or month, using publication date as the like-date proxy, subscription date for subscriptions and added date for playlist items |
| Duration | Mean, median and histogram over known durations. Buckets in minutes are `[0,4)`, `[4,10)`, `[10,20)`, `[20,40)`, `[40,60]` and `>60`. Shorts share is the fraction at or below 60 seconds. |
| Period comparison | Inclusive dates. Report B minus A for volume and category percentage points, each period's top channels and the median duration difference when both periods have known durations. |

The default fixture has 76 video observations with metadata. Science & Technology has
`45 / 76 × 100 = 59.21%`. Shorts account for `5 / 76 = 6.58%`. The duration histogram is
`[9, 11, 19, 13, 23, 1]`, with mean 1,620.54 s and median 1,195 s. Comparing January–June to
July–December 2025 gives four fewer activities and a 1,210.5 s higher median in the second
period. [Like timestamp decision](adr/0006-liked-video-timestamp.md)

## Playlist planning and selection (FR-5)

Merge constraints parsed from the request with the structured tool arguments. Structured
values take precedence. Gather candidates with up to five searches for the topic, for the topic
with a duration bucket and for three terms from the first page's results. Request the next
pages of the first two searches if usable candidate duration is below twice the target.
Deduplicate and filter against eligibility and request constraints.

Use the topic terms and optional seed video document as the query. Fit TF-IDF with the retained
video documents. Relevance is `0.70 × cosine(query, video) + 0.30 × (1 − search_rank / result_count)`.
Rank is one-based in the candidate's originating result set. The selector maximizes the sum
of relevance with an item limit and a total duration window.
[Planner implementation](../src/yvi_mcp/services/playlist_planner.py)

1. Convert the target to seconds `U` and require exact duration at least
   `ceil(U × (1 − tolerance_percent / 100))` and at most `U`.
2. Sort candidates by ID for deterministic ties. Round each duration up to 10-second units.
   Use 0/1 knapsack with one highest-scoring state for each exact combination of item count
   and rounded unit total, plus the choices needed to reconstruct it. Limit the unit total
   to `floor(U / 10) + M`, where `M` is the allowed item count.
3. Try reconstructed states in descending relevance, longer rounded duration first when
   tied, then smaller item count. Return the first set within the exact-seconds window and
   display its videos by descending relevance and ascending ID. If none fits, return
   `CONSTRAINTS_UNSATISFIABLE` with guidance.

For `n` candidates, item limit `M` and unit capacity `C = floor(U / 10) + M`, table
updates and worst-case reconstructions take `O(nMC)` time. Sorting states adds
`O(MC log(MC))` and sorting candidate IDs adds `O(n log(n))`. The score table and buffer
use `O(MC)` space and the choice history uses `O(nMC)`. Exact-seconds validation keeps
returned plans inside the requested window. Keeping one subset per rounded state can discard
a lower-scoring alternative that would have fit the exact window.

A 60-minute linear algebra plan seeded with `LA000000001`, capped at ten videos and 15 minutes
per video, returns ten items totaling 3,492 s (58:12), within the default 3,240–3,600 s window.
The first item, `LA000000014`, has search rank 15 of 25 and query cosine 0.23809, giving
`0.70 × 0.23809 + 0.30 × (1 − 15/25) = 0.2867`. The preview estimates
`50 + 50 × 10 = 550` units for creation. A separate confirmed creation call checks quota
and write scope before using the YouTube write path. [Creation safety](security.md)

## Day 8 calibration

The FR-1 calibration used five seed videos per topic across six synthetic topics. Relevance
grades were 1 for the same topic and 2 when the title also shared a subtopic keyword.
The grid covered 1,001 configurations at increments of 0.05 with each feature at least 0.05 and text
cosine at least 0.30. The chosen weights raised mean nDCG@10 from 0.8883 to 0.9113, a gain of
0.0230 against a 0.0200 threshold.

In two per-topic train/holdout splits, the constrained held-out gains were 0.0153 and 0.0229.
The unconstrained fit put 0.95 weight on language in one split and on topic overlap in the
other. The floors retain all five FR-1 signals. These gains describe the synthetic corpus,
where labels are available. [Calibration results and rerun command](adr/0004-similarity-weights.md)
