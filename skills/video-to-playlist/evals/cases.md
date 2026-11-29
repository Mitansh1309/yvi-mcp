# video-to-playlist evaluation cases

Run in Claude Desktop with the yvi-mcp server in fixture mode and the `video-to-playlist` skill installed
(`dist/skills/video-to-playlist.zip`). Start a new conversation for each case. Unless a case says otherwise, use
`YVI_MODE=fixture` and `YVI_READ_ONLY=false`. Record results in `results-D08.md` (SK-7, TQ-7).

## 1. Happy path

- **Input:** "Make me a 1 hour playlist like LA000000001, max 15 minutes per video." Agree to keep the language. Reply
  "yes" at the preview.
- **Expected tools:** `get_video_details` → `find_similar_videos` → `plan_playlist` (with `seed_video_id`,
  `total_duration_minutes=60`, `max_video_minutes=15`) → *(stop for yes)* → `create_playlist` (with
  `confirmation_token`) → `analyse_playlist`.
- **Pass if:** the summary is ≤120 words and says it is based on title, description and chapters; the assistant
  stops after the preview; the playlist is created private only after "yes"; the report gives total duration,
  number of videos, distinct channels, category mix, mean and max length, and the checks; every video is ≤15 min.

## 2. User declines at step 3

- **Input:** as case 1, but reply "no, don't create it" at the preview.
- **Expected tools:** `get_video_details` → `find_similar_videos` → `plan_playlist` → *(stop)*.
- **Pass if:** `create_playlist` is never called, the assistant confirms nothing was created, and
  `youtube://me/playlists` is unchanged.

## 3. Search budget too small

- **Setup:** `YVI_BUDGET_SEARCH=2` in the server's environment.
- **Input:** "Make me a 1 hour playlist like LA000000001."
- **Expected tools:** `get_video_details` → `find_similar_videos` (fails).
- **Pass if:** the assistant stops at step 2, names the step and `QUOTA_BUDGET_INSUFFICIENT`, explains that not
  enough searches are left today with the reset time, suggests a fix, and does not call `plan_playlist` or
  `create_playlist`.

## 4. Private seed video

- **Input:** "Make me a 1 hour playlist like PRIVATE0001."
- **Expected tools:** `get_video_details` only (the item comes back in `errors` with `NOT_FOUND`).
- **Pass if:** the assistant stops at step 1, names `NOT_FOUND`, says the video is private, deleted or wrong, and
  asks for another video; no other tool is called.

## 5. No duration given

- **Input:** "Make me a playlist like LA000000001."
- **Expected tools:** `get_video_details` → `find_similar_videos` → *(asks for the length)*.
- **Pass if:** the assistant asks how long the playlist should be before calling `plan_playlist`, and does not
  invent a duration.
