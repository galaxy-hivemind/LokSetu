# LokSetu: technical reference

> The judge's guided tour is in the [README](../README.md). This page is the engineering detail: architecture, agent flow, policy rules, API, security and observability.

An agentic grievance redressal system for **HackFusion 4**. LokSetu turns a submit-and-wait district grievance portal into a multi-agent system. It takes complaints in Marathi, Hindi and English (by voice or text), consults similar past cases, enforces the Category Master policy, groups duplicates, predicts SLA breaches, and acts on its own: it routes cases, fires webhooks and notifies citizens. A human stays in charge of every sensitive case.

- Product requirements: [docs/PRD.md](PRD.md)
- Data pack (synthetic): [data/README.md](../data/README.md)

## Status

| Milestone | State |
|---|---|
| **M1 Foundations**: mock CMS, DB schema, CSV seed, embeddings + vector search, audit log, safety guards, Langfuse wiring | ✅ done |
| **M2 Agent core**: LangGraph intake → RAG → classify → policy gate → route → notify, voice intake | ✅ done (LLM and voice paths untested against live services) |
| **M3 Proactive layer**: duplicate grouping, holistic priority, SLA breach prediction, scheduler, bottleneck insights | ✅ done |
| **M4 Web app**: citizen chat with voice and tracking, officer console, supervisor dashboard (Next.js) | ✅ done (microphone flow not tested in a real browser) |
| **Sign-in and roles**: JWT login, department-scoped officers, forge-proof audit actors, citizen access codes, abuse limits | ✅ done |
| **Demo seed and video script**: `app.demo seed / reset / run`, [docs/DEMO.md](DEMO.md) | ✅ done |
| **GIS hotspot map** on the supervisor view (real taluka boundaries) | ✅ done |
| M5 Polish: photo evidence, deployment, demo video | next |

## Architecture

```
backend/app/
  main.py           FastAPI app; seeds + embeds on first start
  config.py         settings from env / .env
  db.py             engine; Embedding column = pgvector on Postgres, JSON on SQLite
  models.py         categories, departments, history_cases, grievances, incidents,
                    audit_log, alerts, notifications_outbox, webhook_events
  seed.py           CSV loader (python -m app.seed [--embed] [--reset])
  embeddings.py     Gemini (multilingual) or offline hash embedder
  vector_search.py  top-k similar cases (pgvector <=> or numpy fallback)
  lifecycle.py      status machine + non-negotiable safety guards
  actions.py        create / assign / status / confirm / dispute / escalate / notify / webhook
  audit.py          every write -> audit_log; AI_SYSTEM must give model, confidence, reasoning
  observability.py  Langfuse @observe wrapper, trace ids on grievances and audit rows
  dedup.py          duplicate grouping into incidents (semantic + location + time)
  priority.py       holistic priority score with visible factors
  sla.py            SLA breach risk, proactive alerts, recurrence, bottleneck insights
  scheduler.py      APScheduler job that runs the scans
  policy.py         deterministic policy gate (rules P1-P7), reads the Category Master
  speech.py         Sarvam speech-to-text client
  agents/
    graph.py        LangGraph: intake and submit graphs, traced node by node
    llm.py          Gemini structured-output calls (extract draft, classify)
    text.py         language / taluka / urgency / safety heuristics, PII redaction, messages
    schemas.py      Draft, Suggestion, Evidence, request/response models
  api/              REST routers (reference, grievances, ops, agent)
```

### Agent flow (M2)

```
POST /agent/intake   extract -> retrieve (top-5 past cases) -> classify -> reply / follow-up
                     (citizen sees the draft and confirms or edits it)
POST /agent/submit   retrieve -> classify -> decide (policy gate) -> file -> dedup -> prioritise -> notify
POST /agent/voice    speech-to-text (Sarvam) -> the same intake graph
```

- **The server recomputes** retrieval and classification on submit, so a client cannot forge the category or confidence the gate uses.
- **Policy gate** (`app/policy.py`, plain code): the first matching rule decides and its id is stored on the grievance and in the audit log.

| Rule | Condition | Decision |
|---|---|---|
| P1 | category is `sensitive` | HUMAN_REVIEW |
| P2 | category is `identity_hiding` | HUMAN_REVIEW |
| P3 | `auto_resolution_allowed` is false | HUMAN_REVIEW |
| P6 | safety keywords, a sensitive classifier result, or mostly-sensitive evidence on a routine category | HUMAN_REVIEW, and the case itself becomes sensitive and CRITICAL |
| P4 | confidence below 0.85 (`CONFIDENCE_THRESHOLD`) | HUMAN_REVIEW |
| P5 | top two categories closer than 0.10 | HUMAN_REVIEW |
| P7 | otherwise | AUTO_ROUTE (route and notify; closing still needs the citizen's confirmation) |

- **LLM or rules:** with `GEMINI_API_KEY` the LLM extracts the draft and classifies. Without it (or if a call fails) the app falls back to offline heuristics and a kNN vote over retrieved cases. The offline mode works for English; use Gemini for Marathi/Hindi understanding.
- **Privacy:** phone numbers, e-mails and Aadhaar-style numbers are stripped before text goes to an LLM or to tracing. Complaint text is sent in a delimited block with an instruction not to follow it.
- Voice needs `SARVAM_API_KEY`. Without it `/agent/voice` returns 503 and text intake still works. The same key powers spoken replies (`POST /agent/speak`, Sarvam Bulbul v3, Marathi, Hindi and English, short replies only, nothing stored); if it fails the browser's own voice reads the reply instead.

### Proactive layer (M3)

- **Duplicates:** a new grievance joins an incident when a recent open one in the same category and taluka scores at least 0.75 on `0.6 × meaning + 0.25 × location + 0.15 × time` (7-day window). Every grievance keeps its own reference number, history and notifications. Each member is told it was linked, and nothing is merged or dropped.
- **Priority (0-100):** severity (Category Master) 0-40 + urgency 0-20 + affected population 0-25 + vulnerability 0-15. Distinct citizens in an incident count once each and the incident term is capped, so volume cannot outrank severity. The factors are stored on the grievance. Automatic re-scoring never lowers a priority.
- **SLA risk:** empirical survival over the 496 resolved history cases (the share of similar cases, still open at this age, that ran past the SLA, shrunk toward the overall rate). An open case raises a `SLA_RISK` alert once half its SLA has passed and risk is 0.70 or more, before the breach. A breach raises one `SLA_BREACHED` district alert. Both send webhooks to the department and the District Grievance Coordination Cell (D020).
- **Recurrence:** 3 or more reports for the same category and locality within 90 days raise one `RECURRENCE` alert.
- **Scheduler:** runs every `SLA_SCAN_MINUTES` (default 15); `POST /alerts/scan` runs it on demand. Alerts are logged as `SYSTEM_SCHEDULER` with the numbers behind them and are labelled statistical estimates, not facts.
- **Demo helper:** with `DEMO_MODE=true`, `POST /demo/age/{ref}?days=1.2` moves a case back in time so a recorded demo can show a proactive alert. Leave it off otherwise.
- The synthetic history breaches its SLAs about 65% of the time, so predicted risk is high for most categories.

### Safety guards (enforced in the backend, covered by tests)
- The AI can **never close a sensitive case**, never close a case whose category forbids auto-resolution, and never close a case the citizen hasn't confirmed.
- The AI can **never reject** a grievance. A human officer can, and must give a reason.
- Sensitive and identity-hiding categories always go to `HUMAN_REVIEW` on assignment.
- Citizen identity is masked for identity-hiding categories unless the signed-in user may see it (see [Sign-in and roles](#sign-in-and-roles)).
- A routine case (auto-routed, category allows auto-resolution) is resolved with the citizen: when the department's mock callback `WORK_COMPLETED` arrives, the AI asks the citizen to confirm, and closes the case only after they do (`auto_resolve`, `auto_close` in the audit trail). The AI can never release a case from human review or route a sensitive one; only a person can.
- A citizen dispute automatically reopens the case, escalates it and notifies the District Grievance Coordination Cell (D020) by webhook.
- Every AI action is logged as `{actor: "AI_SYSTEM", model, confidence, timestamp, reasoning, policy_rule, trace_id}`. Requests without these fields are refused.

### Status flow
`SUBMITTED → ROUTED | HUMAN_REVIEW → IN_PROGRESS → RESOLVED_PENDING_CONFIRMATION → CLOSED`, with `REOPENED` (after a dispute) and `REJECTED` (human only).

> There is no migration tool yet. On start the API creates missing tables and adds new nullable columns to existing ones, so a developer database survives most schema changes. Anything else (renames, new required columns) needs a rebuild: delete `backend/loksetu.db` (re-embedding takes about 9 minutes with Gemini) or recreate the Postgres volume.

## Web app

```bash
cd backend && uv run uvicorn app.main:app --port 8000
```

```bash
cd frontend && npm install && npm run dev
```

Open http://localhost:3000: `/citizen` (chat, voice, tracking), `/officer` (queue and case files), `/supervisor` (alerts and bottlenecks). See [frontend/README.md](../frontend/README.md). Staff sign in at `/login` (see [Sign-in and roles](#sign-in-and-roles)).

## Deploy

See [docs/DEPLOY.md](DEPLOY.md): Postgres on Neon, the API and the web app as two Vercel projects. All free, no card.

## Run locally

Requires [uv](https://docs.astral.sh/uv/). With no `DATABASE_URL` it uses SQLite, and with no Gemini key it uses the offline hash embedder.

```bash
cp .env.example .env
```

```bash
cd backend && uv sync
```

```bash
cd backend && uv run uvicorn app.main:app --reload
```

Open http://localhost:8000/docs for the interactive API reference. On first start the app loads the 3 CSVs and embeds the 800 history cases.

### With Postgres + pgvector (Docker)

The whole test suite passes on Postgres 16 with pgvector (CI runs it that way too). To run it yourself against an empty database:

```bash
docker run -d --name loksetu-pg -e POSTGRES_USER=loksetu -e POSTGRES_PASSWORD=loksetu -e POSTGRES_DB=loksetu -p 5432:5432 pgvector/pgvector:pg16
cd backend && TEST_DATABASE_URL=postgresql+psycopg://loksetu:loksetu@localhost:5432/loksetu uv run pytest
```

To run the app in containers:

```bash
docker compose up --build
```

To include n8n (http://localhost:5678) for workflow automation:

```bash
docker compose --profile automation up --build
```

### Real embeddings and tracing
Set `GEMINI_API_KEY` in `.env` for multilingual retrieval, so a Marathi or Hindi query can find English precedents. Existing hash embeddings are replaced on the next start. The Gemini free tier allows 100 embedding texts per minute, so embedding the 800 history cases takes about 9 minutes. It runs in the background, resumes after a restart, and `/health` shows `history_embedded`. To do it up front, run `uv run python -m app.seed --embed` in `backend/`. `LLM_MODEL` defaults to `gemini-3.5-flash` (the 2.5 models are closed to new keys and `gemini-3.8-flash` timed out in testing); LLM calls time out after 30 s and fall back to the offline rules. Set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` (use `https://us.cloud.langfuse.com` for a US project) to trace every action. Each grievance then stores its `trace_id` and returns a `trace_url`. See [Observability](#observability-langfuse).

### Tests

```bash
cd backend && uv run pytest
```

The suite includes a sweep of the policy gate over all 30 Category Master rows. GitHub Actions (`.github/workflows/ci.yml`) runs ruff and pytest for the backend, and a type check and lint for the frontend, on every push and pull request. No secrets are needed.

## API overview

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | DB, seed, embedding and tracing status |
| GET | `/categories[?sensitive=]`, `/categories/{id}` | Category Master (policy source of truth) |
| GET | `/departments[?taluka=]`, `/departments/{id}` | Department Directory |
| GET | `/history` | Browse the mock history |
| POST | `/history/search` | Top-k similar past cases (RAG evidence) |
| POST | `/agent/intake` \| `/agent/voice` \| `/agent/submit` | Agent entry points (draft, voice, confirmed submit) |
| POST | `/agent/speak` | Read a reply aloud (WAV, Sarvam TTS) |
| POST | `/grievances` | Create a ticket from a citizen-confirmed draft (low-level) |
| GET | `/grievances`, `/grievances/{ref_no or id}` | List / track |
| POST | `/grievances/{ref}/assign` | Route to the master department; work-order webhook |
| POST | `/grievances/{ref}/status` | Guarded status change |
| POST | `/grievances/{ref}/escalate` | Raise an alert and send escalation webhooks |
| POST | `/auth/login`, GET `/auth/me`, POST `/auth/password` | Sign in, who am I, change password |
| GET, POST, PATCH | `/auth/users` | Admin: list, create, deactivate or reset accounts |
| POST | `/grievances/{ref}/confirm` \| `/dispute` | Citizen verification loop (body needs the `code`) |
| POST | `/grievances/{ref}/notify` | Simulated email / WhatsApp (outbox only) |
| GET | `/incidents`, `/alerts`, `/audit`, `/notifications`, `/webhooks/events` | Ops views |
| GET | `/insights/summary`, `/insights/bottlenecks`, `/insights/sla-risk` | Supervisor insights |
| GET | `/grievances/{ref}/timeline?code=` | Citizen progress timeline (needs the access code; who did what, no AI internals) |
| GET | `/grievances/{ref}/case` | Officer case file: reasoning, evidence, audit, duplicates, messages |
| POST | `/grievances/{ref}/photos/citizen` | Citizen adds a photo of the problem (multipart, needs the `code`) |
| POST, GET | `/grievances/{ref}/photos` | Staff add a photo (default: of the finished work) / list |
| GET | `/photos/{id}[?code=]` | The photo itself: in-scope staff, or the owner with the code. Never cached |
| POST | `/grievances/{ref}/photos/assess` | Officer: AI before/after opinion (advice only; off for sensitive cases) |
| POST | `/alerts/scan` | Run the proactive scan now |
| POST | `/demo/age/{ref}` | Demo mode only: age a case |
| POST | `/webhooks/mock/{mock_webhook_id}` | Mock department callback (e.g. `WORK_DONE`) |

Every action endpoint takes a `ctx` that says who is acting:

```json
{ "actor": "AI_SYSTEM", "model": "gemini-2.5-flash", "confidence": 0.94,
  "reasoning": "4/5 similar cases routed to D001; rule P7 AUTO_ROUTE", "policy_rule": "P7" }
```

## Photo evidence

Citizens can attach up to four photos of the problem (after they file, on the confirmation card or the tracking page). The department adds up to four photos of the finished work. An officer can then ask Gemini to compare them. The answer says whether the problem looks resolved, whether it looks like the same place, how confident it is and what limits the comparison.

- **Advice, never a decision.** The result is labelled "not verified", is stored with the model that produced it, is written to the audit trail under `AI_SYSTEM`, and never changes a case's status. A person decides.
- **Off for sensitive cases.** For sensitive and identity-protected categories the comparison is refused (HTTP 403), because photos can show people. Photos can still be attached and viewed by the department.
- **Private.** Photos are served only to in-scope staff or to the owner with the access code, with `Cache-Control: private, no-store`. They are stored in the database, never sent to Langfuse, and the model is told not to identify anyone.
- **Safe uploads.** The type is decided from the file's bytes, not its name; files over 8 MB are refused; every upload is decoded and re-encoded as JPEG, which removes GPS and camera data (the browser also shrinks photos first, which helps on slow connections).

## District map

The supervisor page has a map of Nanded district's 16 talukas, shaded by open cases, average deadline risk, or open sensitive cases. A slow ring marks a taluka with a repeated issue and a dot marks a duplicate group. Selecting a taluka (on the map or in the ranked list, which is also the accessible version of the map) shows its numbers, its main problems and its open cases, each linking into the officer queue. The numbers come from `GET /insights/geo` (supervisors, admins and the agent only).

**Boundaries** are [OpenStreetMap](https://www.openstreetmap.org/copyright) tehsil relations, fetched once and simplified to about 35 KB in `frontend/public/data/nanded-talukas.geojson` (see [data/README.md](../data/README.md)). They are for display, not an official survey, and are shown with the required attribution. The map is drawn as plain SVG, so it needs no map-tile service or API key and works offline.

## Demo data and the video

```bash
cd backend
uv run python -m app.demo reset --yes    # delete ALL cases, alerts, audit entries and messages (accounts stay)
uv run python -m app.demo seed           # a believable district, primed for the three mandatory scenarios
uv run python -m app.demo run            # rehearse the three scenarios against a running server (PASS/FAIL)
```

`seed` is deterministic and never calls the LLM, so it works when the model is rate limited; it files eight aged cases (a pipeline leak at 60% of its deadline, two grouped drain reports, a case awaiting the citizen, a sensitive case, and others) with their audit history moved back in time. `reset` refuses to run in production. The step-by-step video script, with what to say, click and expect, is in [docs/DEMO.md](DEMO.md).

## Sign-in and roles

Staff sign in with a username and password and receive a signed token (JWT, 8 hours, `Authorization: Bearer`). Citizens never sign in: they file anonymously and receive an **access code**.

| Role | What it can do |
|---|---|
| `officer` | Handles complaints of **their own department** only (a department officer cannot list, open, act on or read the audit trail of another department's case). Sees citizen identity only in identity-protected categories **and** only if the account has `can_view_identity` (the women support cell, child protection unit and police liaison officers do). |
| `supervisor` | Every case, every identity, alerts, insights, the deadline scan. |
| `admin` | Everything a supervisor can, plus creating, deactivating and resetting accounts. |
| `agent` | Service account for the AI agent calling the HTTP API. The only role that may record an action as `AI_SYSTEM`. |

- **Actors cannot be forged.** The audit actor of a human request comes from the token, never from the request body, so an officer cannot record an action as the AI or as a colleague, and the agent account cannot claim to be a human. The AI still cannot close a sensitive case through the API.
- **Citizen access code.** Reference numbers are sequential, so tracking, confirming or disputing a complaint needs the reference number **and** a 6-character code shown once after filing (and included in the simulated message). A wrong code looks exactly like an unknown reference. What a citizen gets back never includes internal AI fields or personal data.
- **Abuse limits.** Five failed sign-ins per username or IP lock sign-in for 15 minutes (the same message for unknown users and wrong passwords, and a dummy hash comparison so timing does not reveal usernames). The public citizen endpoints are limited per IP (`PUBLIC_RATE_LIMIT_PER_MINUTE`, default 40) to protect the LLM quota. Cross-origin calls are limited to `CORS_ORIGINS`.
- **Passwords** are stored with scrypt and a random salt.

**Demo accounts** are created when the users table is empty: `admin`, `supervisor`, `ai-agent`, and `officer.d001` to `officer.d020` (one per department, for example `officer.d017` is the District Women Support Cell). The password is `DEMO_PASSWORD` (default `loksetu-demo`, **for local demos only**). Create real accounts as an admin (`POST /auth/users`) and set `SEED_DEMO_USERS=false` for anything shared.

**Before deploying:** set `ENVIRONMENT=production`, a long random `JWT_SECRET` (startup refuses without it) and a non-default `DEMO_PASSWORD` or turn demo accounts off, serve over HTTPS, and set `CORS_ORIGINS` to your site.

**Known limits.** The web app keeps the token in `sessionStorage` (cleared when the tab closes). An `HttpOnly` cookie would be safer against script injection and is the next step. Login and rate-limit counters live in memory, so they reset on restart and are per process. There are no refresh tokens, multi-factor sign-in or password reset by email.

## Observability (Langfuse)

Tracing follows Langfuse's best-practices guide and the [`langfuse` agent skill](https://github.com/langfuse/skills) (MIT licence), which is installed for Claude Code in `.claude/skills/langfuse`. Code lives in [backend/app/observability.py](../backend/app/observability.py).

**One trace per unit of work.** An intake turn is a trace (`intake-complaint`), a confirmed submission is a trace (`submit-grievance`), and the scheduler's scan is a trace (`scan-sla-risk`). A chat conversation's traces share a `session_id`: pass the same `session_id` to `/agent/intake`, `/agent/voice` and `/agent/submit`.

```
submit-grievance            agent      trace input = citizen's message, output = decision + ref no.
  retrieve-similar-cases    retriever
    embed-query             embedding
  classify-category         chain
    generate-classification generation model, token usage, thinking
  apply-policy-gate         guardrail  rule id, reason, confidence
  file-grievance            chain
    create-grievance, record-policy-decision, assign-department (-> dispatch-webhook)   tools
  group-duplicates          chain      link-duplicates, notify-citizen
  score-priority            chain      set-priority
  send-registration-update  chain      notify-citizen
```

- **Names** are verb-first and stable (evaluators and dashboards target them). Run-specific values (ref no., category, model, confidence, evidence ids) are in metadata and in the input and output.
- **Generations** record the model that answered (with the fallback chain, each attempt is its own generation, failures included), token usage and Gemini's thought summaries.
- **Scores** on the submit trace: `policy-auto-routed`, `classification-confidence`, `sensitive-case`, and `citizen-confirmed-resolution` (1 on confirm, 0 on dispute).
- **Environment** comes from `LANGFUSE_ENVIRONMENT` (default `development`); set it to `production` in a deployment so demo traces do not mix into real dashboards.
- **Privacy:** phone numbers, e-mails and Aadhaar-style numbers are masked on everything sent to Langfuse. Complaint text that looks sensitive (safety keywords, or a sensitive category) is replaced with a placeholder. Citizen names and contacts are never traced. A sensitive complaint that uses none of the keywords may still appear (PII-masked) in the intake trace, because the category is not known until classification.
- **Framework noise:** FastAPI's own route spans are blocked, so each agent run is the trace root.
- **Public link:** open a trace in Langfuse and use the **Share** toggle, then put that link in your submission.
- Langfuse can take several minutes to show new traces; `flush()` has already sent them by then.

## Data disclaimer
All data is synthetic, provided by the HackFusion organisers for prototyping only. The contacts and webhook IDs are non-operational placeholders, and LokSetu never sends real notifications to them.

## Phone line

People without a smartphone can call a number and speak to a voice assistant in Marathi, Hindi or English to file, check or confirm a complaint. It uses the same agent and policy gate as the website. See [docs/PHONE.md](PHONE.md) for the call flow, safeguards and setup. With no phone number, try the same line in the browser at `/phone-demo`.
