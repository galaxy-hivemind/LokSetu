# LokSetu

An agentic grievance redressal system for **HackFusion 4**. LokSetu turns a submit-and-wait district grievance portal into a multi-agent system. It takes complaints in Marathi, Hindi and English (by voice or text), consults similar past cases, enforces the Category Master policy, groups duplicates, predicts SLA breaches, and acts on its own: it routes cases, fires webhooks and notifies citizens. A human stays in charge of every sensitive case.

- Product requirements: [docs/PRD.md](docs/PRD.md)
- Data pack (synthetic): [data/README.md](data/README.md)

## Status

| Milestone | State |
|---|---|
| **M1 Foundations**: mock CMS, DB schema, CSV seed, embeddings + vector search, audit log, safety guards, Langfuse wiring | ✅ done |
| **M2 Agent core**: LangGraph intake → RAG → classify → policy gate → route → notify, voice intake | ✅ done (LLM and voice paths untested against live services) |
| **M3 Proactive layer**: duplicate grouping, holistic priority, SLA breach prediction, scheduler, bottleneck insights | ✅ done |
| M4 Citizen chat + officer console (Next.js) | next |
| M5 Polish, deployment, demo | planned |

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
- Voice needs `SARVAM_API_KEY`. Without it `/agent/voice` returns 503 and text intake still works.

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
- Citizen identity is masked for identity-hiding categories unless the caller has a privileged role (`X-Role: supervisor | admin | authorised_officer`; JWT auth arrives in M4).
- A citizen dispute automatically reopens the case, escalates it and notifies the District Grievance Coordination Cell (D020) by webhook.
- Every AI action is logged as `{actor: "AI_SYSTEM", model, confidence, timestamp, reasoning, policy_rule, trace_id}`. Requests without these fields are refused.

### Status flow
`SUBMITTED → ROUTED | HUMAN_REVIEW → IN_PROGRESS → RESOLVED_PENDING_CONFIRMATION → CLOSED`, with `REOPENED` (after a dispute) and `REJECTED` (human only).

> There are no database migrations yet (tables are created on start). After pulling a change that adds columns, delete `backend/loksetu.db`, or recreate the Postgres volume, so the tables are rebuilt.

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

## API overview

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | DB, seed, embedding and tracing status |
| GET | `/categories[?sensitive=]`, `/categories/{id}` | Category Master (policy source of truth) |
| GET | `/departments[?taluka=]`, `/departments/{id}` | Department Directory |
| GET | `/history` | Browse the mock history |
| POST | `/history/search` | Top-k similar past cases (RAG evidence) |
| POST | `/agent/intake` \| `/agent/voice` \| `/agent/submit` | Agent entry points (draft, voice, confirmed submit) |
| POST | `/grievances` | Create a ticket from a citizen-confirmed draft (low-level) |
| GET | `/grievances`, `/grievances/{ref_no or id}` | List / track |
| POST | `/grievances/{ref}/assign` | Route to the master department; work-order webhook |
| POST | `/grievances/{ref}/status` | Guarded status change |
| POST | `/grievances/{ref}/escalate` | Raise an alert and send escalation webhooks |
| POST | `/grievances/{ref}/confirm` \| `/dispute` | Citizen verification loop |
| POST | `/grievances/{ref}/notify` | Simulated email / WhatsApp (outbox only) |
| GET | `/incidents`, `/alerts`, `/audit`, `/notifications`, `/webhooks/events` | Ops views |
| GET | `/insights/bottlenecks`, `/insights/sla-risk` | Supervisor insights |
| POST | `/alerts/scan` | Run the proactive scan now |
| POST | `/demo/age/{ref}` | Demo mode only: age a case |
| POST | `/webhooks/mock/{mock_webhook_id}` | Mock department callback (e.g. `WORK_DONE`) |

Every action endpoint takes a `ctx` that says who is acting:

```json
{ "actor": "AI_SYSTEM", "model": "gemini-2.5-flash", "confidence": 0.94,
  "reasoning": "4/5 similar cases routed to D001; rule P7 AUTO_ROUTE", "policy_rule": "P7" }
```

## Observability (Langfuse)

Tracing follows Langfuse's best-practices guide and the [`langfuse` agent skill](https://github.com/langfuse/skills) (MIT licence), which is installed for Claude Code in `.claude/skills/langfuse`. Code lives in [backend/app/observability.py](backend/app/observability.py).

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
