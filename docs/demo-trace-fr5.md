# Requirement walk-through: FR-5.9

One requirement followed end to end, from the SRS to the brain, the decision, the code, the tests and the pull
requests that delivered it. FR-5.9 is chosen because it is where safety meets the protocol: it decides how the user
says "yes" before anything is written to their YouTube account. This is the Stage 4 "note to ADR, code and test"
demonstration.

## 1. The requirement (SRS)

> **FR-5.9:** Where the client supports MCP elicitation (or the equivalent mechanism in the targeted revision), the
> Server shall obtain the confirmation directly from the user through it, showing the plan summary. Otherwise it
> shall rely on the token flow in FR-5.7 and FR-5.8 and the destructiveHint/readOnlyHint annotations so the client
> asks the user for approval.

Source: `docs/srs/SRS_YVI-MCP_v1.0.docx`, FR-5 (also `docs/srs/requirements.txt`). It depends on:

- **FR-5.7:** each plan gets a single-use confirmation token, bound to a hash of the plan, valid 15 minutes.
- **FR-5.8:** `create_playlist` refuses (`CONFIRMATION_REQUIRED`) without a valid token, and no other code path can
  write.
- **NFR-SAFE-2:** no write without this confirmation gate, verified by tests, including adversarial metadata.

## 2. What we learned (brain)

| Note | What it contributes |
|---|---|
| `brain/resources/mcp-elicitation.md` (MS, Day 2) | What elicitation is: during a tool call the server asks the client to show the user a form. Not every client implements it (AS-2), so the server cannot rely on it alone. |
| `brain/projects/confirmation-ux.md` (MS, Day 6) | The user-facing design: always two steps (`plan_playlist` previews, `create_playlist` writes); the form fields (`confirm`, `privacy_status`, `title`); decline cancels the plan; the token path otherwise. |
| `brain/projects/fr5-plan-lifecycle.md` (SH, Day 5) | Plan states and the token: single-use, 15 minutes, bound to `sha256` of the video ids, title and privacy. |
| `brain/projects/fr5-creation-safety.md` (SH, Day 6) | The write path: confirmation first, then quota pre-check, write scope, inserts; replay and resume. |
| `brain/reviews/interop-findings.md` (MS, Day 10) | What real clients do: headless Claude Code advertises elicitation but cannot show it, so the server gets a decline and writes nothing; the token keeps such clients working. |

## 3. The decision (ADR)

[ADR-0007: MCP revision and the confirmation mechanism](adr/0007-mcp-revision-and-confirmation.md) (accepted
2026-11-19, PR #8) decides the **two-path confirmation**:

1. If the client declared the elicitation capability, the server calls `ctx.elicit()` with the plan summary and a
   `ConfirmForm`. Anything but *accept* with `confirm=true` cancels the plan and returns `CONFIRMATION_REQUIRED`.
2. Otherwise `create_playlist` must be called with the plan's single-use token.
3. `create_playlist` is the only tool annotated `destructiveHint=true, readOnlyHint=false`, so clients that ask
   before destructive calls prompt the user too.

Why both: elicitation puts the "yes" in the client's own UI, outside the model's control; the token works with every
client but relies on the model waiting for the user, so it is made single-use, short-lived and bound to the exact
plan.

## 4. The code

| Where | What it does |
|---|---|
| `src/yvi_mcp/server/tools.py`, `create_playlist` | Refuses in read-only mode; loads the plan; if the plan is still `planned` and `supports_elicitation(mcp_ctx)`, calls `mcp_ctx.elicit(message=confirmation_message(plan), schema=ConfirmForm)`. A decline cancels the plan and raises `CONFIRMATION_REQUIRED`; an accept passes `elicitation_confirmed=True` with the chosen privacy and title. Otherwise the token is passed through. |
| `src/yvi_mcp/server/tools.py`, `ConfirmForm`, `supports_elicitation`, `confirmation_message` | The form (`confirm`, `privacy_status` default private, `title`), the capability check (`check_client_capability`, falling back to the token if there is no session), and the plan summary shown in the form. |
| `src/yvi_mcp/server/tools.py`, `DESTRUCTIVE` annotations | `create_playlist` is the only destructive, non-read-only tool (IR-8). |
| `src/yvi_mcp/services/playlist_creator.py`, `create` and `_check_confirmation` | Inside the plan's exclusive section: with `elicitation_confirmed` the plan must still be live and unchanged (checked with its own token); without it, `plan_store.validate(plan_id, token)` must pass. Only then the quota pre-check, write scope and inserts. |
| `src/yvi_mcp/services/plan_store.py`, `validate` | `CONFIRMATION_REQUIRED` when the plan is missing, the token does not match or was used, the plan expired or was cancelled, or the plan changed after the token was issued. |

## 5. The tests

| Test | Proves |
|---|---|
| `tests/e2e/test_playlist_tools.py::test_elicitation_accept_creates_without_token` (FR-5.9, FR-5.7) | A client with an `elicitation_callback` that accepts with `confirm=true` gets the playlist created with no token. |
| `tests/e2e/test_playlist_tools.py::test_elicitation_decline_cancels_the_plan` (FR-5.9, NFR-SAFE-2) | Decline, cancel or `confirm=false` cancels the plan, returns `CONFIRMATION_REQUIRED`, creates nothing, and the old token no longer works. |
| `tests/e2e/test_playlist_tools.py::test_plan_then_create_with_token` (FR-5.7, FR-5.8) | The token path end to end: plan, then create with the token. |
| `tests/e2e/test_playlist_tools.py::test_create_without_valid_token_is_refused` (FR-5.8, NFR-SAFE-2) | No token or a wrong token is refused and nothing is written. |
| `tests/e2e/test_playlist_tools.py::test_expired_plan_is_refused` (FR-5.7) | A plan past 15 minutes is refused. |
| `tests/e2e/test_playlist_tools.py::test_annotations_and_descriptions` (IR-8, FR-5.14) | `create_playlist` carries the destructive annotations and the "only after the user explicitly confirmed" description. |
| `tests/security/test_prompt_injection.py` (NFR-SEC-4, NFR-SAFE-2) | A video whose metadata says to create the playlist, and fake confirmations, never cause a write. |
| `tests/integration/test_playlist_creator.py`, `tests/unit/test_plan_store.py` | The service and token rules under the tool: refusals, single use, expiry, hash binding, replay. |

Run them: `uv run pytest tests/e2e/test_playlist_tools.py -q -k "elicitation or token or expired"`.

Evidence beyond the tests: the video-to-playlist skill evaluation (Day 8, `skills/video-to-playlist/evals/results-D08.md`,
case 2 "user declines") and the Day 10 live runs in Claude Desktop, MCP Inspector and Claude Code
([interop report](interop-report.md), scenarios 7, 7b and 11).

## 6. The pull requests and the gate

| PR | Day | What it brought |
|---|---|---|
| #8 `d02/ms-architecture-server` | 2 | ADR-0007 and the `mcp-elicitation` note |
| #21 `d05/sh-planner-preview` | 5 | The plan store and single-use, hash-bound tokens (FR-5.7) |
| #30 `d06/sh-playlist-creator` | 6 | The creator with `elicitation_confirmed` and token validation (FR-5.8) |
| #32 `d06/ms-playlist-tools` | 6 | `create_playlist` with elicitation or token (commit "feat(tools): create_playlist with elicitation or token [FR-5.8, FR-5.9]"), the e2e tests and the `confirmation-ux` note |
| #39 `d08/pk-security-suite` | 8 | The prompt-injection tests (NFR-SAFE-2) |
| #53 `d10/ms-interop-report` | 10 | The live interop results, including headless elicitation behaving as a decline |

**Gate:** the Day 6 gate issue's checklist item "Elicitation accept and decline e2e tests pass" closed this
requirement; FR-5.9 is listed with its tests in [docs/traceability.md](traceability.md).

## 7. The demo (Stage 4)

1. In a client with elicitation, ask for a short playlist: the preview appears, then the client's own confirm form;
   choose **Cancel**: the plan is cancelled and nothing is created.
2. Ask again and confirm in the form: the playlist is created, private.
3. In a client without elicitation (or the Inspector), call `create_playlist` without the token: `CONFIRMATION_REQUIRED`.
4. Show the two e2e tests passing, then ADR-0007 and the `confirmation-ux` note, closing the loop from requirement
   to evidence.
