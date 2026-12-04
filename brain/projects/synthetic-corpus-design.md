---
title: Synthetic corpus design
type: research
date: 2026-11-19
author: SS
tags: [fixtures, corpus, testing]
requirements: [CON-9, NFR-SEC-5, CON-4]
sources: ["../../docs/contracts.md", "https://developers.google.com/youtube/data/reference/rest"]
---

## Summary

- The corpus is generated from synthetic topic vocabularies and fixed ID patterns. It carries no personal account data or credentials.
- Six core topics supply 30 videos each. A mixed group adds 20 ordinary videos and a set of edge cases for lookup, ranking, and playlist tests.
- Each topic has at least 15 videos between 4 and 20 minutes and at least six hours of material, so fixture playlist tests have enough candidates.
- Metadata covers Hindi and English, missing languages and tags, chapter descriptions, and several duration boundaries.
- The default, empty, and no-channel profiles exercise signed-in workflows with different amounts of data.
- The generator uses seed 42 and fixed dates. Run `uv run python scripts/make_corpus.py --check` to compare it with the tracked JSON.

## Key facts

`videos`, `channels`, `categories`, and `playlists` are keyed by resource ID. `playlist_items` maps each playlist ID to ordered YouTube `playlistItem` resources. This includes both upload playlists and the three saved playlists in the default profile. Dates when videos were added are stored in the item's `snippet.publishedAt`.

Each `me` entry uses `channel_id`, `liked_video_ids`, `subscriptions`, and `playlist_ids`. Likes and playlist IDs reference the resource maps. Subscriptions are stored directly as YouTube resources. The default fixture channel is `UCMEDEFAULT0000000000000`, which matches the 24-character channel ID format.

The corpus includes a private resource to exercise transport-side filtering and leaves the deleted ID absent to exercise a missing lookup. The adversarial description is static test data for checking that metadata cannot authorize writes.

## Related

[[tfidf-cosine]] [[youtube-api-methods]] [[0010-synthetic-fixtures]]
