# ADR-0006: Liked-video timestamp

## Status

Accepted, 2026-11-19. Resolves TBD-6. Updated 2026-11-27 with the Day 6 live check (TBD-6 closed).

## Context

The engagement analysis (FR-4) draws trends over time from three sources: subscriptions, playlist items and liked
videos. Subscriptions carry `subscribed_at` and playlist items carry `added_at`, but the YouTube Data API does not say
when the user liked a video. `videos.list` with `myRating=like` returns the liked videos themselves, so the only
dates available are the video's own fields, such as `publishedAt`. The list may come back most recently liked first,
but that order is not documented, so it cannot be relied on without checking.

## Decision

- Use the liked video's `publishedAt` as the time proxy for likes.
- Label every likes series with `timestamp_basis="video_published_at"`, so the user can see it is the video's
  publish date and not the date of the like. Subscriptions use `subscribed_at` and playlist items use `added_at`.
- Do not infer like dates from list order in v1.0.
- On Day 6, PK checks the list order live with the test account and records the result here (see Live check).

## Live check (Day 6, 2026-11-27)

- **Method:** with the test account, newly liked videos were added one after another, then
  `videos.list?myRating=like&maxResults=5` was called with the cache bypassed. Two calls in total, 2 units (one
  earlier call ran before all likes were in place).
- **Result:** the list came back **most recently liked first**. The video liked last (`dMH0bHeiRNg`) was first, the one
  liked before it (`9bZkp7q19f0`) second, and all videos liked on earlier days followed. A third video chosen for the
  check (`_OBlgSz8sSM`) was not returned, most likely because it is no longer available on YouTube, so it never
  became a like.
- **Caveats:** liking an already-liked video removes the like, so the check used only videos not liked before. The
  order is observed, not documented by Google, and the response carries no like time.
- **Outcome:** the decision above stands. Likes keep `publishedAt` as the time proxy with
  `timestamp_basis="video_published_at"`; list order is reliable enough for "most recent likes" (the first N items),
  but not for dating individual likes.

## Consequences

- Likes trends show when the liked videos were published, which is a weaker signal than when they were liked; the
  label makes this visible in every result.
- Comparisons between periods for likes compare publish dates, and the summary says so.
- If the Day 6 check shows a reliable order, a later ADR can add an order-based estimate without changing the label
  for the existing proxy.

## Brain sources

[[youtube-api-methods]]
