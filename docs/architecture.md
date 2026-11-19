# Architecture (SE-2)

YVI-MCP is a single-user MCP server that runs as a local process, launched by an AI client over stdio. It reads
YouTube through the official Data API v3 and writes to YouTube only to create a playlist the user has confirmed.
Requirements are in [`srs/`](srs/), fixed interfaces in [`contracts.md`](contracts.md) and the reasoning behind
each choice in [`adr/`](adr/). This document shows the structure; [`design.md`](design.md) explains the behaviour.

Diagrams are Mermaid, rendered by GitHub.

## 1. System context

The server sits between the user's AI client and Google. It keeps three kinds of local state: OAuth tokens, a
response cache and a quota ledger (SRS 2.1, Figure 1).

```mermaid
flowchart LR
    user(["End user"])
    client["AI client / MCP host<br/>(Claude Desktop, Claude Code, MCP Inspector)"]
    server["YVI-MCP server<br/>(local process)"]
    yt[("YouTube Data API v3<br/>www.googleapis.com")]
    oauth[("Google OAuth 2.0<br/>oauth2.googleapis.com")]
    browser["Web browser<br/>(consent screen)"]
    store[("Local state<br/>token store, cache, quota ledger")]
    corpus[("Synthetic corpus<br/>fixture mode")]

    user -- "natural language" --> client
    client -- "MCP JSON-RPC over stdio" --> server
    server -- "HTTPS + API key / bearer token" --> yt
    server -- "PKCE, loopback redirect" --> oauth
    oauth -.-|consent| browser
    user -.-|approves scopes| browser
    server --- store
    server -.-|fixture mode| corpus
```

## 2. Layers and components

Each layer only calls the one below it. YouTube is reached only through the provider interface (SE-6, CON-8),
which is why tests can swap in the fake provider or the fixture transport.

```mermaid
flowchart TB
    subgraph mcp["MCP layer (server/, MS)"]
        app["app.py<br/>YviFastMCP, create_app"]
        tools["tools.py · resources.py · prompts.py"]
        runner["runner.py<br/>run_tool: estimate, guard, log, errors"]
        fmt["formatting.py<br/>markdown summaries"]
        schemas["schemas.py<br/>output models"]
    end
    subgraph services["Services (services/)"]
        lookup["lookup (FR-8)"]
        sim["similar_videos (FR-1)<br/>similar_channels (FR-2)"]
        rec["recommendations (FR-3)<br/>engagement (FR-4)"]
        plan["playlist_planner · plan_store<br/>playlist_creator (FR-5)<br/>playlist_analysis"]
        text["text · similarity"]
        status["quota_status · me"]
    end
    subgraph platform["Platform"]
        provider["providers/<br/>ApiYouTubeProvider · FakeYouTubeProvider"]
        chain["transports/<br/>Caching → QuotaTracking → Live | Fixture"]
        auth["auth/<br/>OAuth, token store, manager"]
        quota["quota/<br/>costs, ledger, estimator, guard"]
        cache["cache/<br/>SQLite cache"]
        parsing["parsing/<br/>urls, durations, constraints, chapters"]
    end
    ext[("YouTube API / corpus")]

    app --> tools --> runner --> services
    tools --> fmt
    tools --> schemas
    services --> provider --> chain --> ext
    services --> parsing
    services --> text
    runner --> quota
    chain --> quota
    chain --> cache
    chain --> auth
```

## 3. Provider, transports and runtime context

```mermaid
classDiagram
    class YouTubeProvider {
        <<Protocol>>
        +videos(ids) list~Video~
        +liked_videos(max_items) list~Video~
        +channels(ids) list~Channel~
        +channel_by_handle(handle) Channel
        +my_channel() Channel
        +playlist_items(playlist_id, max_items) list~PlaylistItem~
        +my_playlists(max_items) list~Playlist~
        +my_subscriptions(max_items) list~Subscription~
        +video_categories(region) list~Category~
        +search(query, kind, max_results) list~SearchHit~
        +insert_playlist(title, description, privacy) Playlist
        +insert_playlist_item(playlist_id, video_id, position) PlaylistItem
    }
    class Transport {
        <<Protocol>>
        +send(call: ApiCall) dict
    }
    class ApiCall {
        +api_method: str
        +http_method: str
        +path: str
        +params: dict
        +body: dict
        +user_scoped: bool
    }
    class ApiYouTubeProvider {
        -transport: Transport
        -settings: Settings
    }
    class FakeYouTubeProvider {
        +calls: list
        +fail: dict
    }
    class CachingTransport {
        -inner: Transport
        -store: CacheStore
    }
    class QuotaTrackingTransport {
        -inner: Transport
        -ledger: Ledger
    }
    class LiveTransport {
        -settings: Settings
        -credentials: TokenManager
    }
    class FixtureTransport {
        -corpus: dict
        -fail: dict
    }
    class AppContext {
        +settings: Settings
        +clock: Clock
        +provider: YouTubeProvider
        +ledger
        +guard
        +estimator
        +cache
        +token_manager
        +plan_store
        +weights: dict
        +categories: dict
    }

    YouTubeProvider <|.. ApiYouTubeProvider
    YouTubeProvider <|.. FakeYouTubeProvider
    Transport <|.. CachingTransport
    Transport <|.. QuotaTrackingTransport
    Transport <|.. LiveTransport
    Transport <|.. FixtureTransport
    ApiYouTubeProvider --> Transport : sends ApiCall
    CachingTransport --> QuotaTrackingTransport : inner
    QuotaTrackingTransport --> LiveTransport : inner (live mode)
    QuotaTrackingTransport --> FixtureTransport : inner (fixture mode)
    AppContext --> YouTubeProvider
    Transport ..> ApiCall
```

## 4. FR-1: `find_similar_videos`

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as AI client
    participant T as tools.find_similar_videos
    participant R as runner.run_tool
    participant S as services.similar_videos
    participant P as ApiYouTubeProvider
    participant X as Caching → Quota → Live/Fixture

    U->>C: "Find videos like youtu.be/LA000000001"
    C->>T: tools/call find_similar_videos(video_ref)
    T->>R: run_tool(ctx, name, params, fn)
    R->>R: estimate (3 searches, 10 units), guard.require
    alt budget insufficient
        R-->>C: isError QUOTA_BUDGET_INSUFFICIENT (no API call)
    end
    R->>S: fn()
    S->>S: parse_ref (INVALID_INPUT before any call)
    S->>P: videos([seed])
    P->>X: videos.list
    S->>P: search(q1), search(q2), search(q3)
    P->>X: 3 × search.list (maxResults=50)
    S->>P: playlist_items(UU…, 10)
    S->>P: videos(candidates) in batches of 50
    S->>S: exclude, TF-IDF + score, channel cap, order, reasons
    S-->>R: SimilarVideosResult
    R->>R: fill quota from ledger, log one tool_call event
    R-->>T: result
    T-->>C: structured content + markdown table with Why column
    C-->>U: ranked list with links and reasons
```

## 5. FR-5: plan, confirm, create

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant C as AI client
    participant T as tools
    participant PL as playlist_planner
    participant PS as plan_store
    participant CR as playlist_creator
    participant TM as token_manager
    participant P as provider

    U->>C: "2 hours of linear algebra, no video over 20 min"
    C->>T: plan_playlist(request)
    T->>PL: plan_playlist(ctx, request)
    PL->>P: ≤5 search.list + videos.list
    PL->>PL: filter, relevance, knapsack select
    PL->>PS: create(plan) → plan_id, token (15 min)
    T-->>C: preview table, checks, cost, "Reply yes to create"
    C-->>U: preview
    U->>C: "yes"
    C->>T: create_playlist(plan_id, token?)
    alt client supports elicitation
        T->>C: elicit(plan summary, ConfirmForm)
        C->>U: confirmation dialog
        U-->>C: accept, confirm=true
        C-->>T: ConfirmForm
    else no elicitation
        T->>PS: validate(plan_id, token)
    end
    T->>CR: create(plan_id, …)
    CR->>CR: guard.require(50 + 50·n) before any write
    CR->>TM: ensure_write_scope() (incremental consent)
    CR->>P: insert_playlist (private by default)
    loop each item in plan order
        CR->>P: insert_playlist_item
    end
    CR->>PS: store result for token (idempotent replay)
    T-->>C: playlist URL, inserted / failed, quota used
```

## 6. Plan life cycle (SRS Figure 2)

Only the `confirmed → creating` transition may write to YouTube, and it is guarded by the confirmation and the
quota pre-check.

```mermaid
stateDiagram-v2
    [*] --> planned : plan_playlist
    planned --> confirmed : valid token or elicitation accept
    planned --> cancelled : user declines
    planned --> expired : 15 min pass
    confirmed --> planned : quota pre-check fails / CHANNEL_REQUIRED (token stays valid)
    confirmed --> creating : token marked used
    creating --> created : all items inserted
    creating --> partially_created : some items failed
    creating --> failed : playlist insert failed
    partially_created --> creating : retry with same token (insert missing only)
    created --> [*]
    cancelled --> [*]
    expired --> [*]
    failed --> [*]
```

## 7. Local storage (SQLite, `YVI_DATA_DIR/yvi.sqlite3`)

```mermaid
erDiagram
    LEDGER {
        INTEGER id PK
        TEXT ts
        TEXT quota_day "America/Los_Angeles date"
        TEXT api_method
        TEXT bucket "units | search"
        INTEGER cost
        TEXT tool_name
        TEXT call_id "groups rows per tool call"
        TEXT outcome
        INTEGER cache_hit
    }
    BUCKET_STATE {
        TEXT quota_day PK
        TEXT bucket PK
        INTEGER exhausted
    }
    CACHE {
        TEXT key PK "sha256(method, params, scope)"
        TEXT api_method
        INTEGER user_scoped
        TEXT body
        TEXT created_at
        TEXT expires_at "TTL, max 30 days"
    }
    BUCKET_STATE ||--o{ LEDGER : "same quota_day and bucket"
    CACHE ||--o{ LEDGER : "hits recorded with cost 0"
```

Tokens are not in this database: they live in the OS keyring or in the encrypted `token.enc` file (ADR-0002).
