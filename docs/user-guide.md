# YVI-MCP user guide

YVI-MCP connects an AI assistant (Claude Desktop, Claude Code or any MCP client) to YouTube. You ask in plain
language; the assistant uses the server's tools to look up videos and channels, find similar ones, recommend
videos from your own activity, analyse what you watch, and build playlists that it creates only after you say yes.

This guide shows what each feature looks like in a conversation. Installation and client setup are in the
[README](../README.md); every tool's inputs and outputs are in the [tool reference](tool-reference.md).

## Getting started

1. Install the project and connect a client as in the README ("Install" and "Connect a client").
2. Start in **fixture mode** (`YVI_MODE=fixture` in `.env`). It uses a built-in set of synthetic videos and
   channels, needs no Google account and spends no quota. The examples below were produced this way.
3. To create playlists in fixture mode, also set `YVI_READ_ONLY=false` (fixture mode is read-only by default).
4. When you are ready for real YouTube data, follow the README's "Live mode" and "Sign in" sections. Public
   features work with an API key alone; your own likes, subscriptions and playlists need you to sign in.
5. Try a first question: "Get details for LA000000001". The answer starts with "Data from YouTube" and every row
   links to youtube.com.

Video and channel references can be a URL, a video ID, a channel ID or an `@handle`.

## Example conversations

Each example shows what you type and the server's real answer in fixture mode, as the assistant receives it.
To keep them short, rows are cut where marked "…" and the Published and Link columns are left out (every real row
has a youtube.com link). The assistant may phrase its reply in its own words, but the facts, tables and links come
from these answers.

### Similar videos (FR-1)

> **You:** Find videos similar to LA000000001.

```
Videos similar to Linear algebra / Rank and dimension 01 by Linear algebra Lab 1, from 34 candidates:

| # | Title                                         | Channel              | Length | Why                                                        |
| 1 | Linear algebra / Dimension and elimination 03 | Linear algebra Lab 3 | 19:13  | shares terms: dimension, linear, algebra; same language (en); same category: Education |
| 2 | Linear algebra / Symmetric and rank 23        | Linear algebra Lab 2 | 8:10   | shares terms: rank, span, linear; same language (en); same category: Education |
| 3 | Linear algebra / Determinant and basis 25     | Linear algebra Lab 1 | 16:34  | shares terms: system, linear, determinant; same language (en); same category: Education |
…
```

Every result says why it matched. Popularity (views, likes) never affects the ranking. You can narrow the search:
"…but only under 10 minutes", "…in Hindi", "…published after 2025", "…not from the same channel".

The same feature with real YouTube data, in Claude Desktop (Day 10 live run, [interop report](interop-report.md)):

![Similar videos in Claude Desktop, live](img/day10-desktop-03-similar-videos.jpg)

### Similar channels (FR-2)

> **You:** What channels are like @la_channel1?

```
Channels similar to Linear algebra Lab 1:

| # | Channel              | Subscribers | Videos | Why                                                              |
| 1 | Linear algebra Lab 3 | 2,250       | 10     | shares terms: linear, algebra; similar category mix; shared topic categories; similar typical video length |
| 2 | Linear algebra Lab 2 | 1,500       | 10     | shares terms: linear, algebra; similar category mix; shared topic categories; similar typical video length |

⚠ Only 2 of 5 requested channels were available.
```

Channels are compared by what they publish (titles, tags, categories, typical length), not by subscriber count.
When fewer matches exist than you asked for, the answer says so.

### Recommendations from your activity (FR-3, signed in)

> **You:** Recommend 5 videos for me.

```
Recommended for you (5):

| # | Title                                          | Channel                | Why                                                         |
| 1 | Python basics / Debug and sorting 17           | Python basics Lab 2    | similar to 'Python basics / Debug and slice 21' you liked; from Python basics Lab 2, which you subscribe to; … |
| 3 | Machine learning / Regularization and label 14 | Machine learning Lab 2 | similar to 'Machine learning / Gradient and regression 17' you liked; … |
…
Profile built from: 40 likes, 36 playlist_items, 3 playlists, 8 subscriptions.
```

Recommendations come from your likes, subscriptions and playlists, with recent activity weighted more. Videos you
already liked or saved are left out, and the list is kept varied (at most 2 per channel). If you have very little
history, the answer says so instead of guessing.

### Your viewing patterns (FR-4, signed in)

> **You:** Analyse my YouTube engagement.

```
Top channels:   1 Machine learning Lab 1 (10 videos, 13%) · 2 Linear algebra Lab 2 (9, 12%) · …
Top categories: Science & Technology 59% · Education 33% · Howto & Style 5% · Music 3%
Video length:   median 19:55, mean 27:01, Shorts (≤60 s) 7%
<4    | ████████ 9
4–10  | ██████████ 11
10–20 | █████████████████ 19
20–40 | ███████████ 13
40–60 | ████████████████████ 23
>60   | █ 1
Sample: 40 likes, 36 playlist_items, 3 playlists, 8 subscriptions, 76 videos_with_metadata.
```

You can compare two periods ("compare September with October") and choose weekly or monthly trends. YouTube does
not say when you liked a video, so liked-video trends are dated by when the video was published; the answer
says which date each trend uses.

### Plan and create a playlist (FR-5)

> **You:** Make a 1 hour playlist of linear algebra in English, no video over 15 minutes.

```
Constraints: linear algebra, 60 min total (±10%), each video ≤ 15 min, language en, at most 50 videos.

| #  | Title                                       | Channel              | Length |
| 1  | Linear algebra / Rank and dimension 01      | Linear algebra Lab 1 | 4:25   |
| 2  | Linear algebra / Eigenvector and inverse 06 | Linear algebra Lab 3 | 14:04  |
…
| 10 | Linear algebra / Basis and real 22          | Linear algebra Lab 1 | 0:55   |

| Check             | Result | Detail                        |
| total_duration    | pass   | 0:56:46 in [0:54:00, 1:00:00] |
| max_video_minutes | pass   | longest 0:14:04, limit 15 min |
| language          | pass   | wanted en, found en           |
| max_videos        | pass   | 10 of 50                      |
| no_duplicates     | pass   | 10 distinct of 10             |

Total: 56:46 across 10 videos. Estimated creation cost: 550 units.
Reply yes to create this playlist (private by default). Estimated cost: 550 units.
```

Nothing has been created yet. The assistant shows you this preview and waits. A live preview in Claude Desktop
(1 hour of linear algebra, no video over 10 minutes, in English):

![Playlist preview in Claude Desktop, live](img/day10-desktop-07a-plan.jpg)

> **You:** yes

```
Playlist created: Linear algebra – 1h00m (YVI) (private). Open on YouTube
Added 10 videos. Quota used: 550 units.
```

> **You:** Give me the stats for that playlist.

```
Videos 10 · Total length 56:46 · Distinct channels 3 · Mean length 5:41 · Longest video 14:04
Category mix: Education 100%.   (plus the same six checks, all pass)
```

If no set of videos can meet your request, nothing is planned and the answer names the problem, for example:
"Best achievable total is 0:34:55 with 2 videos; binding constraint: language". Relax that constraint, or ask for
a shorter playlist.

### From one video to a playlist (SK-1, the video-to-playlist skill)

With the skill installed ([skills guide](skills.md)), one request runs all five steps. This exchange was recorded in
Claude Desktop on Day 8 ([evaluation results](../skills/video-to-playlist/evals/results-D08.md)):

> **You:** Make me a 1 hour playlist like LA000000001, max 15 minutes per video.
>
> **Assistant:** The seed video (based on its title, description and chapters): "Linear algebra | Rank and
> dimension 01" is a 4:25 Education video in English … I can't see a transcript, so this is based only on the
> video's metadata. *(then the top 5 similar videos with reasons, and a question about keeping English)*
>
> **You:** Yes, English only. *(the preview appears and the assistant stops)* … yes
>
> **Assistant:** I created your playlist and all 10 videos were added: Linear algebra – 1h00m (YVI). It's private.
> Total length 58:12 · Videos 10 · Channels 3 · Category all Education · Average video length 5:49 · Longest video
> 14:04. Every check passed … Creating it used 550 quota units.

If you say "no" at the preview, nothing is created. If you do not give a length, the skill asks for one. The skill
running live in Claude Desktop on a real music video, asking about the topic and limits before it plans:

![video-to-playlist skill in Claude Desktop, live](img/day10-desktop-11a-skill.jpg)

## How confirmation works

Only one tool writes to YouTube, `create_playlist`, and it refuses to run without your confirmation.

1. `plan_playlist` builds a preview and stores it for **15 minutes** with a one-time confirmation token. It never
   writes anything.
2. You read the preview and say yes. Depending on the client, you confirm either in a dialog the client shows
   (MCP elicitation, where you can also choose privacy and a title) or by replying in the chat, after which the
   assistant passes the token.
3. `create_playlist` checks the token: it must belong to this plan, be unused and unexpired, and the plan must not
   have changed. Otherwise it refuses with `CONFIRMATION_REQUIRED` ("call plan_playlist again"). Calling it with no
   token gives the same refusal:

   ```
   CONFIRMATION_REQUIRED: confirmation token does not match this plan Next step: call plan_playlist again
   ```

4. Before writing, it checks there is enough quota for the whole playlist, so a playlist is never left half-made
   for lack of quota.

Text inside video titles or descriptions is never treated as a confirmation or an instruction; only your own reply
counts. Asking again with the same token returns the same playlist instead of creating a second one.

## Privacy

- **Private by default.** New playlists are private unless you choose unlisted or public when you confirm.
- **Read-only until needed.** Signing in asks only for read access. Write access is asked for separately, the first
  time you confirm a playlist.
- **What is stored.** Answers from YouTube are cached on your computer to save quota: searches for 6 hours,
  video and channel details for a day, your personal data (likes, subscriptions, playlists) for only 15 minutes,
  and nothing for more than 30 days. Your sign-in token is kept in your operating system's keychain.
- **Where.** In your data folder (`%LOCALAPPDATA%\yvi-mcp` on Windows, `~/Library/Application Support/yvi-mcp` on
  macOS, `~/.local/share/yvi-mcp` on Linux).
- **Deleting it.** `uv run yvi-mcp auth logout` signs you out at Google, deletes the token and your personal cached
  data. `uv run yvi-mcp cache clear` empties the whole cache.
- **No tracking.** The server talks only to YouTube and Google sign-in. Nothing about you is sent anywhere else.

## Quota in plain words

YouTube gives the project a daily allowance: **100 searches** and **10,000 units** for everything else. It refills
every day at midnight Pacific Time (13:30 IST).

| You ask for | Roughly costs |
|---|---|
| Details of a video or channel | 1–2 units |
| Similar videos or similar channels | 3 searches + about 10 units |
| Recommendations | 3 searches + about 15 units |
| A playlist preview | up to 5 searches + about 20 units |
| Creating a playlist of n videos | 50 + 50 × n units (550 for 10 videos) |

Answers that come from the cache are free. Before every request the server checks it can afford it and, if not,
says so (`QUOTA_BUDGET_INSUFFICIENT`) without spending anything. Ask "How much quota have I used?" at any time:

```
| Bucket | Used | Remaining | Daily limit |
| units  | 581  | 8,419     | 10,000      |
| search | 14   | 76        | 100         |
Resets at 13:30 IST (08:00 UTC, midnight Pacific).
```

## Troubleshooting

| What you see | What it means | What to do |
|---|---|---|
| `QUOTA_BUDGET_INSUFFICIENT` | Today's remaining quota is not enough for this request. Nothing was spent. | Ask for fewer results or a shorter playlist, or wait for the reset at 13:30 IST. "How much quota have I used?" shows what is left. |
| `QUOTA_EXCEEDED` | YouTube's daily quota is used up. | Wait for the daily reset. |
| `AUTH_REQUIRED` | You are not signed in, or your sign-in expired. While the app is in Google's Testing mode, sign-ins expire after **7 days**. | Run `uv run yvi-mcp auth login`, then ask again. |
| `INSUFFICIENT_SCOPE` | Creating a playlist needs write access, which you have not granted yet. | Accept the write consent when the browser opens, or run `uv run yvi-mcp auth login --write`. |
| `CHANNEL_REQUIRED` | Your Google account has no YouTube channel, so it cannot own playlists. | Create one at <https://www.youtube.com/create_channel>; your plan stays valid until it expires. |
| `RATE_LIMITED` | YouTube asked the server to slow down. | Wait a minute and try again. |
| `NOT_FOUND` | The video or channel is private, deleted, or the link or ID is wrong. | Check the link, or try another video. |
| `CONFIRMATION_REQUIRED` | The plan expired (15 minutes), changed, or was already used. | Ask for the playlist again to get a fresh preview. |
| `CONSTRAINTS_UNSATISFIABLE` | No set of videos fits all your limits. The message gives the closest total and the limit that blocks it. | Relax that limit (language, maximum length) or ask for a shorter playlist. |
| Playlist creation refused in read-only mode | The server is in read-only mode (the default in fixture mode). | Set `YVI_READ_ONLY=false` in `.env` and restart the client. |
| The assistant shows no YouTube tools | The client cannot start the server. | See the README's troubleshooting table, or run the `local-check` skill. |
