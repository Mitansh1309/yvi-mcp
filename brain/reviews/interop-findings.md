---
title: Interoperability findings (Day 10)
type: review
date: 2026-12-04
author: MS
tags: [review, interop, mcp, clients]
requirements: [NFR-QUAL-5, IR-1, IR-7, FR-5]
sources: ["docs/interop-report.md", "docs/adr/0008-interop-clients.md"]
---

## Summary

The server ran live in Claude Desktop, MCP Inspector and Claude Code, and every functional requirement is
demonstrated from at least two of them. The Inspector and Claude Code negotiated MCP protocol version 2025-11-25.
Twelve of the 13 tools ran in both; confirmed creation needs a client that can keep one session and either show a
confirmation dialog or pass the token. TBD-8 is closed in ADR-0008.

## What we learned

- **A client can support a feature in the protocol and still not offer it to the user.** The Claude Desktop build
  we tested lists no MCP resources or prompts in its UI. Anything a user must reach should be a tool, with
  resources and prompts as extras. Quota, video and channel data have tools; the user's own likes, subscriptions
  and playlists (`youtube://me/*`) do not, so in such a client they are only reachable through
  `recommend_videos` and `analyse_engagement`.
- **Elicitation without a screen is a decline.** Headless Claude Code advertises form elicitation, so the server
  asks, and the missing answer counts as a no: the plan is cancelled and nothing is written. That is the safe
  outcome (NFR-SAFE), and it shows why the confirmation token fallback (ADR-0007) matters.
- **Plans live in the server process.** Clients that start a new server per command (Inspector CLI mode,
  `claude -p`) cannot confirm a plan from an earlier command. Interactive sessions keep one server.
- **Look at the handshake.** `serverInfo.version` said 1.30.0, the MCP SDK's version, because FastMCP takes no
  version. It is fixed in `create_app` and checked by a stdio test.
- **Live data shows ranking problems fixture data cannot.** Re-uploads of a music video, a channel's own language
  versions and Shorts-heavy durations all appeared only against real YouTube results. They are listed with owners
  in the report.
- **Windows shells differ.** Git Bash rewrote `/mcp__…` into a path; PowerShell does not.

## Related

- [[mcp-basics]]: tools, resources and prompts, and how clients use them
- [[confirmation-ux]]: why creation needs an explicit yes, and the two ways to give it
- [[live-test-policy]]: the live budget and account rules these runs followed
