# Diagrams

Pictures of Webex Assist for reports and demos. The text versions: [architecture.md](architecture.md) (how it's built), [USE_CASES.md](USE_CASES.md) (what it's for, with the use-case map), [rule-precedence.md](rule-precedence.md) (how rules decide).
The diagrams are written in Mermaid: GitHub and the app's Docs tab draw them; to change one, edit the text below.

**Colors used throughout:** 🟢 green = local, no AI · 🟡 yellow = the AI sees only the user's words · 🔴 red = matching messages go to the AI.

## 1. The big picture

Everything except Webex and the AI service runs on the user's computer. The desktop app starts a local server; messages are stored in a local SQLite file. (Optional: the same chat in a private "Webex Assistant" space, usable from Webex on a phone while the laptop runs; it goes through Webex.)

```mermaid
flowchart TB
    subgraph PC["💻 The user's computer"]
        direction TB
        WIN["🪟 Desktop window (Electron)<br/>Chat · Summaries · Rules · Docs"]
        TRAY["Tray icon +<br/>🔔 desktop notifications"]
        subgraph SRV["Local server (Python, FastAPI)"]
            direction TB
            POLL["Poller<br/>new messages every 2 s"]
            PIPE["Pipeline<br/>rules → notify / mute → auto-reply"]
            AGENT["Assistant<br/>quick commands + AI tool loop"]
            TOOLS["Tools<br/>summary · search · history · rules · privacy"]
        end
        DB[("SQLite on disk<br/>messages 7 days · fetched 24 h<br/>rules · chats · summaries")]
    end
    subgraph NET["☁️ Internet"]
        direction LR
        WEBEX["Webex<br/>(REST API, as the user)"]
        LLM["LLM service<br/>(OpenAI or a compatible gateway)"]
    end

    WIN <-->|"local only, token-locked"| SRV
    SRV --> TRAY
    POLL -->|"GET new messages"| WEBEX
    TOOLS -->|"GET older messages on demand"| WEBEX
    PIPE -->|"POST auto-replies (🤖)"| WEBEX
    POLL --> PIPE --> DB
    AGENT --> TOOLS <--> DB
    AGENT -->|"🟡 your words · 🔴 matching messages, redacted"| LLM

    classDef cloud fill:#eef2ff,stroke:#6366f1,color:#1e1b4b
    classDef local fill:#f0fdf4,stroke:#16a34a,color:#14532d
    class WEBEX,LLM cloud
    class DB,WIN,TRAY local
```

## 2. What goes to the AI

The privacy story in one picture: most features never call the AI; only summaries and written answers send messages, and only after the privacy filter.

```mermaid
flowchart LR
    U(["👤 User"])
    subgraph G["🟢 Local: no AI"]
        direction TB
        G1["Rules, notifications,<br/>auto-replies"]
        G2["/search · /pending · /status<br/>all quick commands"]
        G3["History fetch from Webex"]
    end
    subgraph Y["🟡 AI sees only the user's words"]
        direction TB
        Y1["Pick search words<br/>'tax app, taxation, release'"]
        Y2["Write a rule from a sentence<br/>'mute Monitor Bot'"]
        Y3["Profile → suggested rules"]
    end
    subgraph R["🔴 Matching messages go to the AI"]
        direction TB
        R1["Summaries"]
        R2["Written answers"]
    end
    F{{"Privacy filter<br/>drop excluded spaces · hide emails,<br/>phones, long numbers · max 200<br/>· 20 requests/hour"}}
    AI["☁️ LLM"]

    U --> G
    U --> Y --> AI
    U --> R --> F --> AI
    AI -->|"answer + 'Sent to the AI: N messages from …'"| U

    classDef green fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef yellow fill:#fef9c3,stroke:#ca8a04,color:#713f12
    classDef red fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    class G1,G2,G3 green
    class Y1,Y2,Y3 yellow
    class R1,R2 red
```

## 3. What happens to an incoming message

Every new message takes the same path. No AI is involved unless profile live triage is turned on (off by default).

```mermaid
flowchart TD
    M["📨 New message found by the poller"] --> OWN{"Posted by the app itself?<br/>(app_posts)"}
    OWN -->|yes| SKIP["Skip (no loops)"]
    OWN -->|no| ASP{"In the 'Webex Assistant' space?"}
    ASP -->|"yes, from me"| CHAT["Assistant answers it<br/>(same as the Chat tab)"]
    ASP -->|no| MINE{"Sent by me?"}
    MINE -->|yes| SELF["Store as 'self'<br/>(context for summaries)"]
    MINE -->|no| RULES{"Matching rules?"}
    RULES -->|yes| TOP["Most specific wins:<br/>person > space > keyword > @mention<br/>same level: Mute wins"]
    RULES -->|no| MENTION{"@mentions me?"}
    MENTION -->|yes| N
    MENTION -->|no| AIT{"Profile live triage on?<br/>(default off)"}
    AIT -->|"yes 🔴"| AID["AI decides from the profile"] --> N & Q
    AIT -->|no| Q
    TOP -->|Notify| N["🔔 Notify now<br/>desktop notification"]
    TOP -->|Mute| Q["🔕 Store quietly"]
    N --> AR{"Active auto-reply matches?<br/>(1:1 or @me · not 🤖 · cooldown · before end time)"}
    Q --> AR
    AR -->|yes| SEND["🤖 Reply as me in that space"]
    AR -->|no| DONE["Stored · UI updates live"]
    SEND --> DONE

    classDef notify fill:#ffedd5,stroke:#ea580c,color:#7c2d12
    classDef quiet fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e
    class N notify
    class Q quiet
```

## 4. A question in the chat

"Who talked about the tax app progress?" and then "so what's the status?": the AI picks words, the search runs locally, older history is fetched if needed, and only for the written answer do messages go to the AI.

```mermaid
sequenceDiagram
    autonumber
    actor U as 👤 User
    participant W as 🪟 Chat window
    participant A as Assistant (local)
    participant L as ☁️ LLM
    participant S as Search + DB (local)
    participant X as ☁️ Webex

    U->>W: who talked about the tax app progress?
    W->>A: question (new topic or follow-up?)
    A->>L: 🟡 question + tool list (no messages)
    L-->>A: search_messages(words="tax app, taxation, progress, release")
    A->>S: full-text index (FTS5), last 7 days
    opt the period starts before the app did
        S->>X: GET older messages (max 5 spaces × 5 pages)
        X-->>S: messages (kept 24 h, never notify)
    end
    S-->>A: matches, best first
    A-->>W: list of messages · "nothing was sent to the AI"
    U->>W: so what's the status?
    W->>A: follow-up (same topic)
    A->>S: same search
    S-->>A: matches → privacy filter (excluded spaces, redaction)
    A->>L: 🔴 question + matching messages only
    L-->>A: answer + which messages it used
    A-->>W: answer · "Based on: …" · "Sent to the AI: 6 messages from Tax App"
```

## 5. A day with Webex Assist

The demo story ([DEMO.md](DEMO.md)) as a timeline.

```mermaid
timeline
    title A day with Webex Assist
    9 am, workshop : rules keep it quiet, only Erin and real outages notify
                   : Monitor Bot says outage again, muted (person beats keyword)
    Noon, back at the desk : "what happened in the last 3 hours?"
                           : "who talked about the tax app progress?"
                           : "so what's the status?"
    1 pm, client visit : "visiting a client until 6pm, tell people I'll reply tonight"
                       : one-to-one chats and @mentions get a 🤖 auto-reply, once each
    6 pm : the auto-reply ends by itself
         : "/pending" shows who is still waiting
    Before meeting Bob : Summaries tab, last 7 days, person Bob, download as Word
```

## 6. Where the code lives

```mermaid
flowchart LR
    subgraph desktop["desktop/ (Electron)"]
        MAINJS["main.js<br/>starts the server, window, tray,<br/>APP_TOKEN lock, native alerts"]
    end
    subgraph ui["ui/ (React)"]
        TABS["Chat · Summaries · Rules · Docs"]
    end
    subgraph listener["listener/"]
        LMAIN["main.py · api.py · events.py"]
        LPIPE["poller.py · pipeline.py · assistant.py · scheduler.py"]
    end
    subgraph shared["shared/"]
        CORE["rules.py · auto_reply.py · notifier.py"]
        ASK["agent.py · tools.py · llm.py · topics.py"]
        DATA["summary.py · search.py · history.py · privacy.py"]
        BASE["db.py · webex_client.py · templates.py"]
    end
    TPL["templates/<br/>all wording + AI prompts"]
    MCP["mcp_server/<br/>same tools for Claude Code / Copilot"]

    MAINJS --> LMAIN
    TABS <--> LMAIN
    LMAIN --> ASK
    LPIPE --> CORE
    ASK --> DATA --> BASE
    CORE --> BASE
    MCP --> ASK
    ASK -.-> TPL
    CORE -.-> TPL
```
