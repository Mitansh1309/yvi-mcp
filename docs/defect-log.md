# Defect log

Every defect found since Day 1, with the PR that fixed it and the test that keeps it fixed (TQ-8). A defect is a
behaviour that broke a requirement after the code was written: in review, by CI, by an evaluation or by a test
suite. Add a row in the same PR as the fix. "Found by" uses the member codes (MS, PK, SS, SH); where nobody
recorded who noticed a defect, it is the member who fixed it.

Test paths are under `tests/` unless a row gives a full path. Rows 1–15 were collected from the `fix(...)` commits on
`main` on Day 9; rows 16–20 were found by the Day 9 negative tests and skill evaluations.

| # | Date | Found by | Req | Description | Fix PR | Regression test |
|---|---|---|---|---|---|---|
| 1 | 2026-11-21 | SH | FR-5.4, FR-5.5 | Planner lost exact totals to unit rounding, ignored the item limit for a single video that fits, and let unknown-language videos in when no language was asked for | #16 | `unit/test_selection.py::test_exact_total_not_lost_to_unit_rounding`, `::test_item_limit_keeps_a_single_video_that_fits`; `integration/test_planner_candidates.py::test_unknown_language_excluded_when_no_language_is_requested` |
| 2 | 2026-11-26 | SH | FR-5.7 | A confirmation token with non-ASCII characters raised instead of being refused | #21 | `unit/test_plan_store.py::test_non_ascii_token_is_rejected_and_the_valid_token_still_works` |
| 3 | 2026-11-26 | PK | FR-2.5, FR-7.8 | After the cache merge, the similar-channels subscriber test read cached data from another test and failed on `main` | #26 | `integration/test_similar_channels.py::test_subscriber_counts_do_not_affect_ranking_and_hidden_counts_are_omitted` |
| 4 | 2026-11-27 | PK | FR-3.1 | The user's own playlists were read without sign-in, so private playlist items were missing from the profile | #29 | `integration/test_user_data_caps.py::test_own_playlists_items_are_read_signed_in_and_others_publicly` |
| 5 | 2026-11-27 | PK | FR-7.8, NFR-SEC-6 | Cached personal data was kept after a successful write, so `me` resources showed the old playlists | #29 | `integration/test_caching_transport.py::test_a_successful_write_clears_cached_personal_data`, `::test_a_failed_write_keeps_the_cache` |
| 6 | 2026-11-29 | MS | FR-5.12 | Two overlapping `create_playlist` calls with the same token could both create a playlist, and a replay of a finished plan was charged quota | #32 | `integration/test_playlist_creator.py::test_overlapping_calls_with_the_same_token_create_one_playlist`; `e2e/test_playlist_tools.py::test_replay_of_a_finished_plan_needs_no_quota` |
| 7 | 2026-11-29 | SS | FR-3.7, FR-3.8, FR-4.7 | `include_sources=[]` was rejected instead of giving a cold start / empty statistics | #36 | `e2e/test_recommend_tool.py::test_no_sources_is_a_cold_start`; `e2e/test_engagement_tool.py::test_no_sources_gives_empty_stats` |
| 8 | 2026-11-29 | PK | NFR-SEC-1 | httpx logged request URLs with `key=` at INFO; clients save the server's stderr, so the API key reached log files | #39 | `security/test_secrets.py::test_no_secret_in_results_logs_or_output` |
| 9 | 2026-11-29 | PK | NFR-SEC-3 | `get_video_details.refs[]` and `exclude_channel_ids[]` items had no length limit and `plan_playlist.request` allowed 1,000 characters | #39 | `security/test_schema_fuzz.py::test_every_free_text_input_is_bounded` |
| 10 | 2026-11-29 | MS | NFR-QUAL-7 | `create_playlist` refusals (read-only, unknown plan, declined) wrote no `tool_call` log line | #42 | `integration/test_observability.py::test_create_playlist_refusals_are_logged` |
| 11 | 2026-11-29 | SS | FR-1.3 | Weight calibration could set ranking signals to zero, so similar-video ranking ignored length and language | #38 | `unit/test_calibration.py::test_published_weights_keep_all_five_ranking_signals`, `::test_weight_grid_keeps_all_signals_and_a_text_floor` |
| 12 | 2026-11-29 | SH | SK-1.4 | The video-to-playlist skill kept calling tools after step 1 failed (private seed) | #40 | Eval case 4 in `skills/video-to-playlist/evals/cases.md` (results in `results-D08.md`) |
| 13 | 2026-11-30 | SS | NFR-SEC-1 | Redaction filters on the `httpx`/`urllib3` loggers did not cover their child loggers (`httpcore.http11`, `urllib3.connectionpool`) | #39 | `security/test_secrets.py::test_secrets_are_redacted_in_every_loggers_emitted_output` |
| 14 | 2026-11-30 | SS | NFR-SEC-3 | Malformed `exclude_channel_ids` were accepted and silently excluded nothing | #39 | `e2e/test_similar_videos_tool.py::test_malformed_excluded_channel_id_is_invalid_input` |
| 15 | 2026-11-30 | SH | FR-7.3, IR-4 | The `QUOTA_BUDGET_INSUFFICIENT` hint told a fixture-mode user to "use fixture mode" | #39 | `unit/test_guard.py::test_hint_suggests_fixture_mode_only_outside_it` |
| 16 | 2026-11-30 | PK | FR-7.5, IR-4 | After YouTube answered `quotaExceeded`, the next search tool got `QUOTA_BUDGET_INSUFFICIENT` with the hint "raise YVI_BUDGET_*", which cannot help; it now gets `QUOTA_EXCEEDED` with the reset time | #44 | `unit/test_guard.py::test_exhausted_bucket_is_quota_exceeded_not_a_budget_problem`; `integration/test_negative_platform.py::test_quota_exceeded_mid_tool_marks_the_bucket_and_later_searches_fail_fast` |
| 17 | 2026-11-30 | SH | FR-5.2 | A request with `max_video_minutes` below `min_video_minutes` was not rejected; it now gets `INVALID_INPUT` naming both fields | #45 | `integration/test_negative_curation.py::test_max_below_min_is_invalid` |
| 18 | 2026-11-30 | SH | FR-5.2, IR-4 | An unknown language name was rejected with a hint that did not say which languages are supported; the hint now lists them | #45 | `integration/test_negative_curation.py::test_unknown_language_lists_the_supported_names` |
| 19 | 2026-11-30 | SH | FR-5.7 | `analyse_playlist` analysed the plan of an expired `plan_id`; it now refuses with `CONFIRMATION_REQUIRED` | #45 | `integration/test_negative_curation.py::test_expired_plan_for_analyse_playlist` |
| 20 | 2026-11-30 | SH | SK-4 | brain-refine logged a renamed note as a `[[link]]`, re-breaking the link it had just repaired (found by its evaluation); log rows now name removed or renamed notes in backticks | #45 | Eval case 2 in `skills/brain-refine/evals/cases.md` (results in `results-D09.md`) |
