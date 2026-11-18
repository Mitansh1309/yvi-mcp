# YVI-MCP — YouTube Video Intelligence MCP Server

YVI-MCP is a Model Context Protocol (MCP) server that lets an AI client such as Claude Desktop discover,
analyse and curate YouTube videos for an authorised user, using only the official YouTube Data API v3.
It finds similar videos and channels, recommends videos from the user's own likes, subscriptions and
playlists, analyses engagement over time, and builds constraint-satisfying playlists ("two hours of linear
algebra, no video over 20 minutes") that are created in the user's account only after explicit confirmation.
Ranking uses objective, explainable metadata rather than engagement signals.

Requirements are in [`docs/srs/`](docs/srs/), contracts in [`docs/contracts.md`](docs/contracts.md) and the
schedule in [`docs/development-plan.md`](docs/development-plan.md).

**Setup instructions are coming on Day 10.** Until then, see `AGENTS.md` and the development plan.

Team: Mitansh Shringi · Parth Kapoor · Shaurya Singh · Shrivathsan (IIIT Bangalore).
