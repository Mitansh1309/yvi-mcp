# ADR-0006: Liked-video timestamp

## Status

Accepted, 2026-11-19. Resolves TBD-6. To be updated after the Day 6 live check.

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
- On Day 6, PK checks the list order live with the test account and records the result here.

## Consequences

- Likes trends show when the liked videos were published, which is a weaker signal than when they were liked; the
  label makes this visible in every result.
- Comparisons between periods for likes compare publish dates, and the summary says so.
- If the Day 6 check shows a reliable order, a later ADR can add an order-based estimate without changing the label
  for the existing proxy.

## Brain sources

[[youtube-api-methods]]
