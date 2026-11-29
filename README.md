# LokSetu

An agentic grievance redressal system for **HackFusion 4**. LokSetu turns a submit-and-wait district grievance portal into a multi-agent system. It takes complaints in Marathi, Hindi and English (by voice or text), consults similar past cases, enforces the Category Master policy, groups duplicates, predicts SLA breaches, and acts on its own: it routes cases, fires webhooks and notifies citizens. A human stays in charge of every sensitive case.

- Product requirements: [docs/PRD.md](docs/PRD.md)
- Data pack (synthetic): [data/README.md](data/README.md)

## Status

| Milestone | State |
|---|---|
| **M1 Foundations**: mock CMS, DB schema, CSV seed, embeddings + vector search, audit log, safety guards, Langfuse wiring | ✅ done |
| M2 Agent core (LangGraph intake → RAG → classify → policy → action) | next |
| M3 Dedup, priority, SLA prediction, scheduler | planned |
| M4 Citizen chat + officer console (Next.js) | planned |
| M5 Polish, deployment, demo | planned |

## Architecture (M1)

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
  api/              REST routers
```

### Safety guards (enforced in the backend, covered by tests)
- The AI can **never close a sensitive case**, never close a case whose category forbids auto-resolution, and never close a case the citizen hasn't confirmed.
- The AI can **never reject** a grievance. A human officer can, and must give a reason.
- Sensitive and identity-hiding categories always go to `HUMAN_REVIEW` on assignment.
- Citizen identity is masked for identity-hiding categories unless the caller has a privileged role (`X-Role: supervisor | admin | authorised_officer`; JWT auth arrives in M4).
- A citizen dispute automatically reopens the case, escalates it and notifies the District Grievance Coordination Cell (D020) by webhook.
- Every AI action is logged as `{actor: "AI_SYSTEM", model, confidence, timestamp, reasoning, policy_rule, trace_id}`. Requests without these fields are refused.

### Status flow
`SUBMITTED → ROUTED | HUMAN_REVIEW → IN_PROGRESS → RESOLVED_PENDING_CONFIRMATION → CLOSED`, with `REOPENED` (after a dispute) and `REJECTED` (human only).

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
Set `GEMINI_API_KEY` in `.env` for multilingual retrieval, so a Marathi or Hindi query can find English precedents. Existing hash embeddings are replaced on the next start. Set `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` to trace every action. Each grievance then stores its `trace_id` and returns a `trace_url`.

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
| POST | `/grievances` | Create a ticket from a citizen-confirmed draft |
| GET | `/grievances`, `/grievances/{ref_no or id}` | List / track |
| POST | `/grievances/{ref}/assign` | Route to the master department; work-order webhook |
| POST | `/grievances/{ref}/status` | Guarded status change |
| POST | `/grievances/{ref}/escalate` | Raise an alert and send escalation webhooks |
| POST | `/grievances/{ref}/confirm` \| `/dispute` | Citizen verification loop |
| POST | `/grievances/{ref}/notify` | Simulated email / WhatsApp (outbox only) |
| GET | `/incidents`, `/alerts`, `/audit`, `/notifications`, `/webhooks/events` | Ops views |
| POST | `/webhooks/mock/{mock_webhook_id}` | Mock department callback (e.g. `WORK_DONE`) |

Every action endpoint takes a `ctx` that says who is acting:

```json
{ "actor": "AI_SYSTEM", "model": "gemini-2.5-flash", "confidence": 0.94,
  "reasoning": "4/5 similar cases routed to D001; rule P7 AUTO_ROUTE", "policy_rule": "P7" }
```

## Data disclaimer
All data is synthetic, provided by the HackFusion organisers for prototyping only. The contacts and webhook IDs are non-operational placeholders, and LokSetu never sends real notifications to them.
