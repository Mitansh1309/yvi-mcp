---
title: Fixture transport and failure scenarios
type: research
date: 2026-11-21
author: SS
tags: [fixtures, transport, testing]
requirements: [IR-10, CON-8, TQ-5, NFR-SEC-5]
sources: ["../../docs/contracts.md", "https://developers.google.com/youtube/data/reference/rest/v3/search/list"]
---

## Summary

- The fixture transport reads the packaged synthetic corpus and returns YouTube-shaped JSON to the same provider used in live mode.
- Choose `default`, `empty`, or `nochannel` through `YVI_FIXTURE_USER` to exercise different signed-in scenarios.
- Video ID lookups skip private and missing videos. A live resource remains available by ID, and duration filters use videos with a known positive duration.
- Playlist changes are kept in memory per instance. Fixture tests can check item positions, counts, and pagination with writes enabled on their test settings.
- Fault rules can fail every matching call or a fixed number of calls, and can match query parameters or fields nested in a JSON body.

## Add a scenario

Add shared synthetic resources to `scripts/make_corpus.py`, regenerate `corpus.json`, and run the generator with `--check`. For a case that belongs to one test, construct `FixtureTransport(corpus=...)` with just the required resource maps. Channel usernames resolve through the synthetic `snippet.customUrl` slug. A normal traversal emits `P2`, `P3`, and so on. When page sizes overlap on the same query, the fixture includes an offset in the alternate token so both traversals can continue independently.

Set `YVI_FAIL` in the command environment to a comma-separated list of `method=reason[:times][@field=value]` rules. For example, `videos.list=backendError:2` fails the first two video requests, and `playlistItems.insert=videoNotFound@videoId=LA000000004` only fails inserts for that ID. An explicit `fail` mapping takes precedence over `YVI_FAIL`. The fixture raises the mapped error before any state changes.

## Related

[[synthetic-corpus-design]] [[youtube-api-methods]] [[0010-synthetic-fixtures]] [[0011-transport-chain]]
