---
title: YouTube Data API methods used by YVI-MCP
type: research
date: 2026-11-18
author: SS
tags: [youtube, provider, quota]
requirements: [IR-10, IR-11, FR-7.2, FR-8.2, FR-5.10]
sources: ["https://developers.google.com/youtube/data/determine_quota_cost", "https://developers.google.com/youtube/data/getting-started"]
---

## Summary

- Use `videos.list` and `channels.list` to enrich candidate results. The YVI-MCP provider batches up to 50 IDs per request.
- Resolve handles with `channels.list` and `forHandle`, and legacy usernames with `forUsername`. The lookup service can use a search for a `/c/` reference and report the search cost.
- `search.list` generates candidates and has a separate daily quota in the default model. Each page is a new API call.
- Request only the `part` and `fields` each caller needs. Reducing the response size does not change the listed per-call quota cost.
- Playlist creation is budgeted at 50 units for the playlist plus 50 units for each inserted item.

## Key facts

| API method | YVI-MCP use | Cost per call |
| --- | --- | --- |
| `videos.list` | Video metadata by ID and the signed-in user's liked videos via `myRating=like` | 1 unit |
| `channels.list` | Channel metadata, reference resolution, and the signed-in user's channel | 1 unit |
| `playlistItems.list` | Channel uploads and playlist items | 1 unit |
| `playlists.list` | The signed-in user's playlists | 1 unit |
| `subscriptions.list` | The signed-in user's subscriptions | 1 unit |
| `videoCategories.list` | Category names for a region | 1 unit |
| `search.list` | Video or channel candidates and the `/c/` lookup fallback | 1 call from the 100-call daily search bucket, or 100 units in the course brief's quota model |
| `playlists.insert` | Create a playlist from a confirmed plan | 50 units |
| `playlistItems.insert` | Add one video to the newly created playlist | 50 units |

Provider methods, request parts, and quota models are documented in the [provider contract](../../docs/contracts.md#b6-provider-and-transports) and [quota contract](../../docs/contracts.md#b7-quota-and-cache).

## Related

[[youtube-quota-model]] [[0009-quota-model]]
