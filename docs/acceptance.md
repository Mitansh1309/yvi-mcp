# Day 11 acceptance checklist

This checklist records fixture evidence for `035f215` and security sign-off evidence from PR #55 using the full IDs from the [SRS list](srs/requirements.txt) for Appendix D6.
Of **164 SRS IDs**, **156** have passing or verified evidence and **8** have partial evidence.
The nine design decisions from Appendix D6 have their own checklist. The [traceability matrix](traceability.md) lists the full test sets and inspection records.

## Traceability verification

The generator was run and the resulting matrix passed its check.

```text
gen_traceability: OK (164 requirements covered)
Outstanding inspection evidence (8): CON-10 (Partial), SK-7 (Partial), NFR-PERF-2 (Partial), NFR-SEC-6 (Partial), NFR-QUAL-6 (Partial), NFR-BR-3 (Partial), TQ-7 (Partial), SB-2 (Partial)
```

## Appendix D6 requirements

### Constraints

- [x] **CON-1** — [Verified CON-1 inspection](verification-by-inspection.md).
- [x] **CON-2** — [Verified CON-2 inspection](verification-by-inspection.md).
- [x] **CON-3** — [`test_both_quota_models_load`](../tests/unit/test_config.py#L102).
- [x] **CON-4** — [`test_channel_document_weights_metadata_and_recent_uploads`](../tests/unit/test_text.py#L97).
- [x] **CON-5** — [`test_fixture_expired_mentions_7_days`](../tests/unit/test_token_manager.py#L293).
- [x] **CON-6** — [`test_no_channel_leaves_the_plan_valid`](../tests/integration/test_playlist_creator.py#L275).
- [x] **CON-7** — [`test_chapters_from_corpus_description`](../tests/integration/test_lookup_fixtures.py#L52).
- [x] **CON-8** — [`test_chain_order_and_live_base`](../tests/integration/test_build_context.py#L55).
- [x] **CON-9** — [Storage limits and cache expiry](security.md) and [verified inspection](verification-by-inspection.md).
- [ ] **CON-10** — [Process inspection](verification-by-inspection.md) records a direct push to main.

### Assumptions and dependencies

- [x] **AS-1** — [Verified AS-1 inspection](verification-by-inspection.md).
- [x] **AS-2** — [Verified AS-2 inspection](verification-by-inspection.md).
- [x] **AS-3** — [Configured quota costs](../src/yvi_mcp/data/quota.toml) and [quota budget tests](../tests/integration/test_quota_budgets.py).
- [x] **AS-4** — [Sparse-seed test](../tests/integration/test_similar_videos.py#L125) and [untrusted-metadata tests](../tests/security/test_prompt_injection.py).
- [x] **AS-5** — [`test_comparison_uses_inclusive_ranges_and_each_sources_timestamp`](../tests/integration/test_engagement.py#L133).
- [x] **AS-6** — [`test_day_boundary_across_dst_change`](../tests/unit/test_ledger.py#L81).
- [x] **DEP-1** — [Verified DEP-1 inspection](verification-by-inspection.md).
- [x] **DEP-2** — [Verified DEP-2 inspection](verification-by-inspection.md).

### Interfaces

- [x] **IR-1** — [`test_five_tools_listed_with_schemas_and_annotations`](../tests/e2e/test_lookup_tools.py#L17).
- [x] **IR-2** — [`test_from_a_created_playlist`](../tests/e2e/test_analyse_playlist_tool.py#L45).
- [x] **IR-3** — [`test_plan_then_create_with_token`](../tests/e2e/test_playlist_tools.py#L48).
- [x] **IR-4** — [`test_exactly_one_input`](../tests/e2e/test_analyse_playlist_tool.py#L63).
- [x] **IR-5** — [`test_fixture_mode_status_without_mocks`](../tests/unit/test_auth_cli.py#L120).
- [x] **IR-6** — [`test_tool_matches_the_service`](../tests/e2e/test_engagement_tool.py#L23).
- [x] **IR-7** — [`test_empty_profile_gives_empty_lists`](../tests/e2e/test_me_resources.py#L47).
- [x] **IR-8** — [`test_read_only_scope_and_local_annotation`](../tests/e2e/test_auth_status_tool.py#L38).
- [x] **IR-9** — [`test_error_paths`](../tests/e2e/test_lookup_tools.py#L98).
- [x] **IR-10** — [`test_fixture_mode_builds_and_charges`](../tests/integration/test_build_context.py#L84).
- [x] **IR-11** — [`test_120_ids_are_batched_into_3_calls_in_input_order`](../tests/unit/test_api_provider.py#L57).
- [x] **IR-12** — [`test_backend_error_four_times_gives_upstream_error`](../tests/integration/test_negative_platform.py#L163).
- [x] **IR-13** — [`test_consent_uses_pkce_loopback_and_never_more_than_two_scopes`](../tests/security/test_scopes.py#L123).
- [x] **IR-14** — [`test_consent_uses_pkce_loopback_and_never_more_than_two_scopes`](../tests/security/test_scopes.py#L123).
- [x] **IR-15** — [`test_corrupt_or_rekeyed_file_reads_as_signed_out`](../tests/unit/test_token_store.py#L75).
- [x] **IR-16** — [`test_serve_over_stdio_initialises_cleanly`](../tests/e2e/test_server_boot.py#L83).
- [x] **IR-17** — [`test_ok_adds_key_only_for_public_calls`](../tests/unit/test_live_transport.py#L48).
- [x] **IR-18** — [`test_backend_error_four_times_gives_upstream_error`](../tests/integration/test_negative_platform.py#L163).
- [x] **IR-19** — [`test_serve_over_stdio_initialises_cleanly`](../tests/e2e/test_server_boot.py#L83).

### FR-1 Similar videos

- [x] **FR-1.1** — [`test_bad_ref_is_an_error`](../tests/e2e/test_similar_videos_tool.py#L47).
- [x] **FR-1.2** — [`test_explicit_two_letter_language_is_passed_to_provider`](../tests/integration/test_similar_videos.py#L88).
- [x] **FR-1.3** — [`test_published_weights_keep_all_five_ranking_signals`](../tests/unit/test_calibration.py#L43).
- [x] **FR-1.4** — [`test_valid_excluded_channel_is_left_out`](../tests/e2e/test_similar_videos_tool.py#L79).
- [x] **FR-1.5** — [`test_excluding_seed_channel_and_other_channels`](../tests/integration/test_similar_videos.py#L61).
- [x] **FR-1.6** — [`test_explain_similarity_renders`](../tests/e2e/test_prompts.py#L34).
- [x] **FR-1.7** — [`test_equal_scores_are_ordered_by_video_id`](../tests/integration/test_similar_videos.py#L213).
- [x] **FR-1.8** — [`test_limited_metadata_warning_line`](../tests/e2e/test_similar_videos_tool.py#L37).
- [x] **FR-1.9** — [`test_seed_with_no_matching_vocabulary_returns_an_empty_result`](../tests/integration/test_negative_intelligence.py#L62).

### FR-2 Similar channels

- [x] **FR-2.1** — [`test_bad_channel_ref_is_an_error`](../tests/e2e/test_similar_channels_tool.py#L28).
- [x] **FR-2.2** — [`test_a_seed_reporting_no_videos_is_not_asked_for_uploads`](../tests/integration/test_similar_channels.py#L232).
- [x] **FR-2.3** — [`test_empty_metadata_and_no_uploads_returns_no_candidates_without_search`](../tests/integration/test_similar_channels.py#L194).
- [x] **FR-2.4** — [`test_linear_algebra_seed_returns_two_related_channels_with_reasons`](../tests/integration/test_similar_channels.py#L42).
- [x] **FR-2.5** — [`test_subscriber_counts_do_not_affect_ranking_and_hidden_counts_are_omitted`](../tests/integration/test_similar_channels.py#L80).
- [x] **FR-2.6** — [`test_tool_matches_the_service_with_a_why_column`](../tests/e2e/test_similar_channels_tool.py#L11).

### FR-3 Recommendations

- [x] **FR-3.1** — [`test_empty_profile_gives_empty_lists`](../tests/e2e/test_me_resources.py#L47).
- [x] **FR-3.2** — [`test_configurable_caps_count_items_without_counting_playlists_twice`](../tests/integration/test_recommendations.py#L105).
- [x] **FR-3.3** — [`test_default_profile_is_explained_and_stays_within_quota`](../tests/integration/test_recommendations.py#L40).
- [x] **FR-3.4** — [`test_category_diversity_replaces_the_tail_and_preserves_channel_limit`](../tests/integration/test_recommendations.py#L203).
- [x] **FR-3.5** — [`test_tool_matches_the_service_with_reasons`](../tests/e2e/test_recommend_tool.py#L20).
- [x] **FR-3.6** — [`test_category_diversity_replaces_the_tail_and_preserves_channel_limit`](../tests/integration/test_recommendations.py#L203).
- [x] **FR-3.7** — [`test_cold_start_suggests_search`](../tests/e2e/test_recommend_tool.py#L47).
- [x] **FR-3.8** — [`test_no_sources_is_a_cold_start`](../tests/e2e/test_recommend_tool.py#L37).

### FR-4 Engagement

- [x] **FR-4.1** — [`test_bad_input_is_invalid`](../tests/e2e/test_engagement_tool.py#L78).
- [x] **FR-4.2** — [`test_tool_matches_the_service`](../tests/e2e/test_engagement_tool.py#L23).
- [x] **FR-4.3** — [`test_comparison_and_timestamp_basis`](../tests/e2e/test_engagement_tool.py#L42).
- [x] **FR-4.4** — [`test_tool_matches_the_service`](../tests/e2e/test_engagement_tool.py#L23).
- [x] **FR-4.5** — [`test_comparison_and_timestamp_basis`](../tests/e2e/test_engagement_tool.py#L42).
- [x] **FR-4.6** — [`test_default_aggregates_match_independent_fixture_counts`](../tests/integration/test_engagement.py#L40).
- [x] **FR-4.7** — [`test_no_sources_gives_empty_stats`](../tests/e2e/test_engagement_tool.py#L57).

### FR-5 Playlists

- [x] **FR-5.1** — [`test_plan_then_create_with_token`](../tests/e2e/test_playlist_tools.py#L48).
- [x] **FR-5.2** — [`test_equal_max_and_min_is_allowed`](../tests/integration/test_negative_curation.py#L67).
- [x] **FR-5.3** — [`test_two_hours_of_linear_algebra_in_english`](../tests/integration/test_planner.py#L44).
- [x] **FR-5.4** — [`test_search_with_filters_gives_ranked_table`](../tests/e2e/test_lookup_tools.py#L72).
- [x] **FR-5.5** — [`test_max_videos_1`](../tests/integration/test_negative_curation.py#L95).
- [x] **FR-5.6** — [`test_guitar_chords_in_hindi_is_bound_by_language`](../tests/integration/test_planner.py#L119).
- [x] **FR-5.7** — [`test_elicitation_accept_creates_without_token`](../tests/e2e/test_playlist_tools.py#L86).
- [x] **FR-5.8** — [`test_create_without_valid_token_is_refused`](../tests/e2e/test_playlist_tools.py#L74).
- [x] **FR-5.9** — [`test_elicitation_accept_creates_without_token`](../tests/e2e/test_playlist_tools.py#L86).
- [x] **FR-5.10** — [`test_replay_of_a_finished_plan_needs_no_quota`](../tests/e2e/test_playlist_tools.py#L201).
- [x] **FR-5.11** — [`test_success_private_ordered_and_described`](../tests/integration/test_playlist_creator.py#L75).
- [x] **FR-5.12** — [`test_replay_of_a_finished_plan_needs_no_quota`](../tests/e2e/test_playlist_tools.py#L201).
- [x] **FR-5.13** — [`test_create_without_a_youtube_channel_is_channel_required`](../tests/integration/test_negative_platform.py#L199).
- [x] **FR-5.14** — [`test_annotations_and_descriptions`](../tests/e2e/test_playlist_tools.py#L172).

### FR-6 Authorization

- [x] **FR-6.1** — [`test_login_asks_only_for_read`](../tests/security/test_scopes.py#L89).
- [x] **FR-6.2** — [`test_login_write_adds_only_the_youtube_scope`](../tests/security/test_scopes.py#L99).
- [x] **FR-6.3** — [`test_signed_out_gives_auth_required`](../tests/e2e/test_me_resources.py#L37).
- [x] **FR-6.4** — [`test_not_signed_in`](../tests/e2e/test_auth_status_tool.py#L28).
- [x] **FR-6.5** — [`test_logout_purges_personal_cache_and_deletes_the_token`](../tests/security/test_logout_purge.py#L54).

### FR-7 Quota and cache

- [x] **FR-7.1** — [`test_status_after_two_calls`](../tests/e2e/test_quota_tool.py#L13).
- [x] **FR-7.2** — [`test_estimator_table`](../tests/unit/test_guard.py#L141).
- [x] **FR-7.3** — [`test_zero_search_budget_refuses_before_any_call`](../tests/e2e/test_quota_tool.py#L31).
- [x] **FR-7.4** — [`test_budget_above_limit_rejected`](../tests/unit/test_config.py#L81).
- [x] **FR-7.5** — [`test_cache_hits_are_served_even_when_quota_is_exhausted`](../tests/integration/test_caching_transport.py#L108).
- [x] **FR-7.6** — [`test_local_time_conversion`](../tests/e2e/test_quota_tool.py#L41).
- [x] **FR-7.7** — [`test_entry_expires_after_its_ttl`](../tests/unit/test_cache_store.py#L43).
- [x] **FR-7.8** — [`test_a_failed_write_keeps_the_cache`](../tests/integration/test_caching_transport.py#L147).

### FR-8 Input and metadata

- [x] **FR-8.1** — [`test_search_with_filters_gives_ranked_table`](../tests/e2e/test_lookup_tools.py#L72).
- [x] **FR-8.2** — [`test_handle_resolves_and_channel_details`](../tests/e2e/test_lookup_tools.py#L56).
- [x] **FR-8.3** — [`test_error_paths`](../tests/e2e/test_lookup_tools.py#L98).
- [x] **FR-8.4** — [`test_search_with_filters_gives_ranked_table`](../tests/e2e/test_lookup_tools.py#L72).
- [x] **FR-8.5** — [`test_gate_case_one_video_two_errors`](../tests/e2e/test_lookup_tools.py#L47).

### Skills

- [x] **SK-1** — [`test_exactly_one_input`](../tests/e2e/test_analyse_playlist_tool.py#L63).
- [x] **SK-1.1** — [Verified SK-1.1 inspection](verification-by-inspection.md).
- [x] **SK-1.2** — [Verified SK-1.2 inspection](verification-by-inspection.md).
- [x] **SK-1.3** — [`test_exactly_one_input`](../tests/e2e/test_analyse_playlist_tool.py#L63).
- [x] **SK-1.4** — [Verified SK-1.4 inspection](verification-by-inspection.md).
- [x] **SK-1.5** — [`test_full_skill_flow_respects_search_read_and_creation_budgets`](../tests/integration/test_quota_budgets.py#L61).
- [x] **SK-2** — [`test_a_failing_step_stops_the_later_ones`](../tests/unit/test_local_check.py#L80).
- [x] **SK-3** — [Verified SK-3 inspection](verification-by-inspection.md).
- [x] **SK-4** — [Verified SK-4 inspection](verification-by-inspection.md).
- [x] **SK-5** — [Verified SK-5 inspection](verification-by-inspection.md).
- [x] **SK-6** — [`test_fails_on_bad_samples_with_expected_message`](../tests/unit/test_validators.py#L77).
- [ ] **SK-7** — [Skill inspection](verification-by-inspection.md) records the remaining local-check evaluation set.

### Performance

- [x] **NFR-PERF-1** — [`test_cached_reads_answer_within_one_second`](../tests/integration/test_caching_transport.py#L48).
- [ ] **NFR-PERF-2** — [Live performance report](test-report-live.md#1-live-performance-nfr-perf-2-nfr-perf-3) records misses for two tools. [Parallel reads and re-measurement](https://github.com/Mitansh1309/yvi-mcp/issues/52).
- [x] **NFR-PERF-3** — [`test_big_profile_selected_by_env_supplies_1000_video_observations`](../tests/integration/test_engagement.py#L288).
- [x] **NFR-PERF-4** — [`test_playlist_selection_over_200_candidates`](../tests/perf/test_perf_local.py#L84).
- [x] **NFR-PERF-5** — [`test_stdio_startup_and_server_resident_memory`](../tests/perf/test_perf_local.py#L99).
- [x] **NFR-PERF-6** — [`test_big_profile_selected_by_env_supplies_1000_video_observations`](../tests/integration/test_engagement.py#L288).

### Safety

- [x] **NFR-SAFE-1** — [`test_no_token_or_wrong_token_is_refused`](../tests/integration/test_playlist_creator.py#L192) · [Security sign-off](security-review.md#requirement-checklist).
- [x] **NFR-SAFE-2** — [`test_create_without_valid_token_is_refused`](../tests/e2e/test_playlist_tools.py#L74) · [Security sign-off](security-review.md#requirement-checklist).
- [x] **NFR-SAFE-3** — [`test_success_private_ordered_and_described`](../tests/integration/test_playlist_creator.py#L75) · [Security sign-off](security-review.md#requirement-checklist).
- [x] **NFR-SAFE-4** — [`test_every_search_uses_moderate_by_default`](../tests/integration/test_safe_search.py#L34) · [Security sign-off](security-review.md#requirement-checklist).
- [x] **NFR-SAFE-5** — [`test_read_only_default_in_fixture_mode_creates_nothing`](../tests/e2e/test_playlist_tools.py#L155) · [Security sign-off](security-review.md#requirement-checklist).

### Security

- [x] **NFR-SEC-1** — [`test_not_signed_in`](../tests/e2e/test_auth_status_tool.py#L28) · [Security sign-off](security-review.md#requirement-checklist).
- [x] **NFR-SEC-2** — [`test_gitleaks_allowlist_covers_only_test_values`](../tests/security/test_secrets.py#L175) · [Security sign-off](security-review.md#requirement-checklist).
- [x] **NFR-SEC-3** — [`test_bad_enum_names_the_field`](../tests/e2e/test_server_boot.py#L70) · [Security sign-off](security-review.md#requirement-checklist).
- [x] **NFR-SEC-4** — [`test_create_without_a_real_confirmation_is_refused`](../tests/security/test_prompt_injection.py#L59) · [Security sign-off](security-review.md#requirement-checklist).
- [x] **NFR-SEC-5** — [`test_fixture_write_does_not_mutate_the_supplied_corpus_or_package`](../tests/integration/test_fixture_transport.py#L335) · [Security sign-off](security-review.md#requirement-checklist).
- [ ] **NFR-SEC-6** — [Security sign-off](security-review.md#requirement-checklist) covers transport errors. [Inspection](verification-by-inspection.md) records a remaining purge gap when the tool detects revocation before the transport.
- [x] **NFR-SEC-7** — [`test_every_job_installs_from_the_lockfile`](../tests/security/test_supply_chain.py#L22) · [Security sign-off](security-review.md#requirement-checklist).
- [x] **NFR-SEC-8** — [`test_every_tool_talks_only_to_google`](../tests/security/test_no_telemetry.py#L75) · [Security sign-off](security-review.md#requirement-checklist).

### Quality

- [x] **NFR-QUAL-1** — [Verified NFR-QUAL-1 inspection](verification-by-inspection.md).
- [x] **NFR-QUAL-2** — [`test_a_missing_critical_module_fails`](../tests/unit/test_check_coverage.py#L64).
- [x] **NFR-QUAL-3** — [`test_category_failure_is_not_cached`](../tests/integration/test_build_context.py#L74).
- [x] **NFR-QUAL-4** — [Verified NFR-QUAL-4 inspection](verification-by-inspection.md).
- [x] **NFR-QUAL-5** — [`test_server_info_reports_the_yvi_mcp_version`](../tests/e2e/test_server_boot.py#L97).
- [ ] **NFR-QUAL-6** — [macOS fixture measurements](test-report.md#macos-fixture-setup-measurements) cover the dependency install and MCP Python client lookup. [Claude Desktop timing evidence](test-report-live.md#5-setup-time-test-nfr-qual-6) remains open.
- [x] **NFR-QUAL-7** — [`test_a_failed_call_logs_its_error_code`](../tests/integration/test_observability.py#L109).
- [x] **NFR-QUAL-8** — [`test_default_profile_is_explained_and_stays_within_quota`](../tests/integration/test_recommendations.py#L40).

### Business rules

- [x] **NFR-BR-1** — [Verified NFR-BR-1 inspection](verification-by-inspection.md).
- [x] **NFR-BR-2** — [`test_perf_defaults_to_the_day_10_budget_and_your_data_dir`](../tests/unit/test_live_smoke_script.py#L59).
- [ ] **NFR-BR-3** — [Process inspection](verification-by-inspection.md) records eight PRs without a recorded approval and one direct push.
- [x] **NFR-BR-4** — [Verified NFR-BR-4 inspection](verification-by-inspection.md).

### Testing

- [x] **TQ-1** — [Verified TQ-1 inspection](verification-by-inspection.md).
- [x] **TQ-2** — [Verified TQ-2 inspection](verification-by-inspection.md).
- [x] **TQ-3** — [Verified TQ-3 inspection](verification-by-inspection.md).
- [x] **TQ-4** — [`test_allow_unknown_language_includes_unknown_language_videos`](../tests/integration/test_negative_curation.py#L105).
- [x] **TQ-5** — [Fixture and live workflow history](test-report.md#live-workflow-history) and [Day 10 live verification](test-report-live.md).
- [x] **TQ-6** — [`test_invalid_input_spends_no_quota`](../tests/e2e/test_lookup_tools.py#L106).
- [x] **TQ-SEC** — [Verified TQ-SEC inspection](verification-by-inspection.md).
- [ ] **TQ-7** — [Test report](test-report.md#skill-evaluation-results) records four skill evaluations. The local-check evaluation set remains open.
- [x] **TQ-8** — [`test_exhausted_bucket_is_quota_exceeded_not_a_budget_problem`](../tests/unit/test_guard.py#L167).

### Second brain

- [x] **SB-1** — [`test_brain_notes_apply_to_sub_ids_and_templates_are_skipped`](../tests/unit/test_gen_traceability.py#L180).
- [ ] **SB-2** — [Stage 3 review](../brain/reviews/stage-3-review.md) exists. [Inspection](verification-by-inspection.md) records the missing Stage 1 and 2 notes.
- [x] **SB-3** — [`test_fails_on_bad_samples_with_expected_message`](../tests/unit/test_validators.py#L77).
- [x] **SB-4** — [Verified SB-4 inspection](verification-by-inspection.md).
- [x] **SB-5** — [Verified SB-5 inspection](verification-by-inspection.md).
- [x] **SB-6** — [Verified SB-6 inspection](verification-by-inspection.md).

### Engineering

- [x] **SE-1** — [Verified SE-1 inspection](verification-by-inspection.md).
- [x] **SE-2** — [Verified SE-2 inspection](verification-by-inspection.md).
- [x] **SE-3** — [`test_fails_on_bad_samples_with_expected_message`](../tests/unit/test_validators.py#L77).
- [x] **SE-4** — [`test_day_gate_passes_its_day`](../tests/unit/test_check_coverage.py#L85).
- [x] **SE-5** — [`test_a_range_follows_the_requirements_order`](../tests/unit/test_gen_traceability.py#L149).
- [x] **SE-6** — [Verified SE-6 inspection](verification-by-inspection.md).
- [x] **SE-7** — [Tool reference](tool-reference.md), [user guide](user-guide.md), and [skills guide](skills.md).

### Open design decisions

- [x] **TBD-1** — [Python and the MCP SDK](adr/0001-language-and-sdk.md).
- [x] **TBD-2** — [Token storage](adr/0002-token-storage.md).
- [x] **TBD-3** — [SQLite cache and ledger](adr/0003-sqlite-store.md).
- [x] **TBD-4** — [Ranking weights](adr/0004-similarity-weights.md).
- [x] **TBD-5** — [Stdio transport](adr/0005-stdio-only.md).
- [x] **TBD-6** — [Like timestamp proxy](adr/0006-liked-video-timestamp.md).
- [x] **TBD-7** — [Protocol revision and confirmation](adr/0007-mcp-revision-and-confirmation.md).
- [x] **TBD-8** — [Interop clients](adr/0008-interop-clients.md).
- [x] **TBD-9** — [Quota model](adr/0009-quota-model.md).

## Appendix D5 fixture rehearsal

The feature and safety steps used an MCP Python client with a fresh fixture store and a fixed clock. The local-check rehearsal used stdio. The repository walkthroughs were checked against the files and recorded evaluations. Client screenshots and the timed team rehearsal are separate release evidence.

| Demo segment | Result and evidence |
| --- | --- |
| Repository, architecture and tool tour | Reviewed [README](../README.md), [architecture](architecture.md) and [CI](../.github/workflows/ci.yml). The fixture server listed 13 tools. |
| FR-1 and FR-2 similarity | `find_similar_videos` for `LA000000001` returned 5 videos. `find_similar_channels` for `@la_channel1` returned 2 channels. All displayed results had ranking reasons. |
| FR-3 and FR-4 recommendations and engagement | 5 recommendations had reasons. Engagement compared calendar years 2025 and 2026 and returned 76 video observations. |
| SK-1 and FR-5 playlist flow | Read `LA000000001` metadata, found similar videos, and previewed a 30-minute playlist with each video at most 10 minutes. Accepted the confirmation form, created a private fixture playlist and read back 7 videos totaling 29:36 at the estimated cost of 400 units. The [recorded skill evaluation](../skills/video-to-playlist/evals/results-D08.md) covers the client conversation. |
| Decline, quota, cache and prompt injection | Declining left the fixture playlist list unchanged. `get_quota_status` returned quota details. The repeat lookup had 1 cache hit and cost 0 units. The [prompt-injection tests](../tests/security/test_prompt_injection.py) passed in the fixture suite. |
| Local-check | Build, test, stdio start, `get_video_details` fetch and clean shutdown passed. The fixture suite recorded 1,141 passes. |
| Brain-query and FR-5.9 trace | The [confirmation note](../brain/projects/confirmation-ux.md) explains that elicitation gives capable clients a confirmation form, while a single-use token bound to the preview supports clients without elicitation. Follow [FR-5.9](srs/requirements.txt), [ADR-0007](adr/0007-mcp-revision-and-confirmation.md), [tool implementation](../src/yvi_mcp/server/tools.py), [confirmation tests](../tests/e2e/test_playlist_tools.py) and [PR #32](https://github.com/Mitansh1309/yvi-mcp/pull/32). See the [recorded brain-query evaluation](../skills/brain-query/evals/results-D09.md) for the client demonstration. |
| CI, security and questions | Reviewed the [checks across three operating systems](../.github/workflows/ci.yml), [live workflow](../.github/workflows/live.yml), [security suite](../tests/security/) and [traceability matrix](traceability.md). Team rehearsal questions belong in the rehearsal debrief. |

## Release evidence

Record the release tag, tagged CI result and published release here after Mitansh publishes v1.0.0. Parth's security sign-off and the timed team rehearsal are separate Day 11 gate items.
