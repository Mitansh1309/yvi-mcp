"""The ONLY module allowed to call insert methods (NFR-SAFE-1).

``create`` turns a confirmed plan into a YouTube playlist (FR-5.8, FR-5.10 to FR-5.13):

1. Take the plan's exclusive section, so only one call at a time can write it, then validate the
   confirmation (token, or in-client elicitation), or replay a stored result for a used token.
2. Quota pre-check for ``50 + 50·n`` units before anything is written; on failure the plan stays valid.
3. Make sure the sign-in has the write scope.
4. Mark the token used, insert a playlist (private by default) and its items in plan order. An item that fails
   is reported in ``failed`` and the loop continues.
5. Store the result for idempotent replay. If a run stopped half-way (``playlist_id`` set, no result), the
   next call lists the playlist (bypassing the cache) and inserts only the missing videos.
"""

# Owner: SH, Day 6

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Literal

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.quota.estimator import Estimate
from yvi_mcp.runtime import CallInfo, current_call
from yvi_mcp.server.schemas import CreateResult, ItemError
from yvi_mcp.services.plan_store import tokens_match

if TYPE_CHECKING:
    from yvi_mcp.server.context import AppContext
    from yvi_mcp.services.plan_store import Plan

type Privacy = Literal["private", "unlisted", "public"]

TITLE_LIMIT = 150
DESCRIPTION_LIMIT = 5000
# Errors that stop the run: later inserts would fail the same way. The plan keeps its playlist_id, so the next
# call resumes. Any other item error is recorded in ``failed`` and the loop continues.
_STOP_CODES = {
    ErrorCode.AUTH_REQUIRED,
    ErrorCode.INSUFFICIENT_SCOPE,
    ErrorCode.QUOTA_EXCEEDED,
    ErrorCode.QUOTA_BUDGET_INSUFFICIENT,
    ErrorCode.RATE_LIMITED,
}


def playlist_url(playlist_id: str) -> str:
    return f"https://www.youtube.com/playlist?list={playlist_id}"


def default_title(plan: Plan) -> str:
    """``"<Topic> – <H>h<MM>m (YVI)"`` for the plan's target duration, cut to 150 characters."""
    c = plan.constraints
    topic = c.topic.strip()
    topic = topic[:1].upper() + topic[1:]
    hours, minutes = divmod(int(round(c.total_duration_minutes)), 60)
    return f"{topic} – {hours}h{minutes:02d}m (YVI)"[:TITLE_LIMIT]


def _constraint_text(plan: Plan) -> str:
    c = plan.constraints
    parts = [
        f"topic {c.topic}",
        f"total {c.total_duration_minutes:g} min (tolerance {c.tolerance_percent:g}%)",
    ]
    if c.max_video_minutes is not None:
        parts.append(f"max {c.max_video_minutes:g} min per video")
    if c.min_video_minutes is not None:
        parts.append(f"min {c.min_video_minutes:g} min per video")
    if c.language is not None:
        parts.append(f"language {c.language}")
    parts.append(f"at most {c.max_videos} videos")
    return ", ".join(parts)


def description_for(ctx: AppContext, plan: Plan) -> str:
    """``"Created by YVI-MCP on <date>. Constraints: <...>. Selected from YouTube metadata."``"""
    text = (
        f"Created by YVI-MCP on {ctx.clock.now():%Y-%m-%d}. Constraints: {_constraint_text(plan)}. "
        "Selected from YouTube metadata."
    )
    return text[:DESCRIPTION_LIMIT]


def current_video_ids(ctx: AppContext, playlist_id: str, max_items: int) -> set[str]:
    """The videos in the playlist now. Skips cache reads: a stale list would insert duplicates on resume."""
    info = current_call.get()
    fresh = replace(info, fresh=True) if info else CallInfo(tool_name="create_playlist", fresh=True)
    reset = current_call.set(fresh)
    try:
        return {item.video_id for item in ctx.provider.playlist_items(playlist_id, max_items)}
    finally:
        current_call.reset(reset)


def _replay(result: CreateResult) -> CreateResult:
    return result.model_copy(update={"idempotent_replay": True})


def _check_confirmation(
    ctx: AppContext, plan_id: str, token: str | None, elicitation_confirmed: bool
) -> tuple[Plan, CreateResult | None]:
    """The plan to write, or a stored result to replay. Raises ``CONFIRMATION_REQUIRED`` (FR-5.8)."""
    store = ctx.plan_store
    plan = store.get(plan_id)
    token_matches = plan is not None and bool(token) and tokens_match(token, plan.token)
    if token_matches and (stored := store.result_for(token)) is not None:
        return plan, _replay(stored)  # FR-5.12: same token again, nothing new is written
    if (
        plan is not None
        and plan.playlist_id
        and plan.result is None
        and (token_matches or elicitation_confirmed)
    ):
        return plan, None  # a run stopped half-way: resume it
    if elicitation_confirmed:
        # The user confirmed in the client; the plan itself must still be live and unchanged.
        return store.validate(plan_id, plan.token if plan else None), None
    return store.validate(plan_id, token), None


def _insert_missing(ctx: AppContext, plan: Plan, present: set[str]) -> tuple[int, list[ItemError]]:
    """Insert the plan's videos that are not in the playlist yet, keeping plan order."""
    failed: list[ItemError] = []
    for video_id in plan.video_ids:
        if video_id in present:
            continue
        position = sum(1 for vid in plan.video_ids[: plan.video_ids.index(video_id)] if vid in present)
        try:
            ctx.provider.insert_playlist_item(plan.playlist_id, video_id, position)
        except YviError as err:
            if err.code in _STOP_CODES:
                raise
            failed.append(ItemError(ref=video_id, code=err.code.value, message=err.message))
            continue
        present.add(video_id)
    inserted = sum(1 for vid in plan.video_ids if vid in present)
    return inserted, failed


def create(
    ctx: AppContext,
    plan_id: str,
    *,
    confirmation_token: str | None,
    elicitation_confirmed: bool,
    privacy_status: Privacy = "private",
    title: str | None = None,
) -> CreateResult:
    """Create the playlist for a confirmed plan. See the module docstring for the steps."""
    with ctx.plan_store.exclusive(plan_id):  # FR-5.12: overlapping calls cannot both write
        plan, replay = _check_confirmation(ctx, plan_id, confirmation_token, elicitation_confirmed)
        if replay is not None:
            return replay
        return _write(ctx, plan, privacy_status=privacy_status, title=title)


def _write(ctx: AppContext, plan: Plan, *, privacy_status: Privacy, title: str | None) -> CreateResult:
    store = ctx.plan_store
    resuming = plan.playlist_id is not None

    n = len(plan.items)
    ctx.guard.require(Estimate(units=(0 if resuming else 50) + 50 * n, search=0))  # FR-5.10
    ctx.token_manager.ensure_write_scope()

    final_title = (title or plan.title or default_title(plan))[:TITLE_LIMIT]
    if resuming:
        present = current_video_ids(ctx, plan.playlist_id, max_items=n + 50)
    else:
        store.mark_used(plan.id)
        store.set_state(plan.id, "creating")
        try:
            playlist = ctx.provider.insert_playlist(final_title, description_for(ctx, plan), privacy_status)
        except YviError as err:
            if err.code is ErrorCode.CHANNEL_REQUIRED:  # FR-5.13: nothing written, the plan stays valid
                store.set_state(plan.id, "planned")
                store.unmark_used(plan.id)
            else:
                store.set_state(plan.id, "failed")
            raise
        plan.playlist_id = playlist.id
        present = set()

    inserted, failed = _insert_missing(ctx, plan, present)
    status: Literal["created", "partially_created"] = "partially_created" if failed else "created"
    result = CreateResult(
        playlist_id=plan.playlist_id,
        url=playlist_url(plan.playlist_id),
        title=final_title,
        privacy_status=privacy_status,
        inserted=inserted,
        failed=failed,
        status=status,
        warnings=[f"{len(failed)} of {n} videos could not be added"] if failed else [],
    )
    store.set_state(plan.id, status)
    store.mark_used(plan.id)
    store.store_result(plan.token, result)
    return result
