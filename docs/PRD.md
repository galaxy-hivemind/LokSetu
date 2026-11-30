# LokSetu: Product Requirements Document

**An agentic grievance redressal system for HackFusion 4**

| | |
|---|---|
| Version | 1.0 (draft) |
| Date | 2026-11-29 |
| Hackathon | HackFusion 4. Stage 1 is abstract + PPT selection; Stage 2 is the grand finale at SGGSIE&T, Nanded |
| Source | https://hackfusion.in/problem-statement and its synthetic data pack |
| Stack | Python (FastAPI + LangGraph), Next.js, PostgreSQL + pgvector, Gemini, Sarvam AI, Langfuse |

---

## 1. Problem and vision

### 1.1 The problem statement, in one line
Build an **agentic AI system** that turns a traditional submit-and-wait grievance portal (college or district) into an autonomous, proactive, multi-agent redressal ecosystem. It should behave like an expert grievance officer, and hand the case to a human whenever risk or uncertainty is high.

### 1.2 What is wrong with today's portals
| Today | Effect on citizens and officers |
|---|---|
| Rigid forms in English | Rural and low-literacy citizens in Nanded district can't file in Marathi or Hindi, or by voice; colloquial detail is lost |
| Manual dispatch between siloed departments | Days lost before the right department sees the case; wrong-department routing (there is a whole category for it, C028) |
| Duplicates pile up silently | The same broken drain is filed 10 times, the queue chokes and priority gets skewed |
| Reactive triage | Officers notice a case only after its SLA is breached |
| No traceability | Nobody can tell whether a human or software made a decision, or why |

### 1.3 Vision
**LokSetu** ("bridge to the people") is a citizen's grievance officer that never sleeps. It listens in the citizen's own language, understands the complaint, checks it against what happened in similar past cases, applies the district's policy rules, and takes action: it routes, notifies, escalates and follows up. Every step is logged and explainable, and **the decision on anything sensitive always stays with a human**.

### 1.4 Goals and success metrics
| Goal | Metric | Target for the demo |
|---|---|---|
| Accurate intake | Category accuracy on a held-out slice of history | ≥ 85% |
| Safety | Sensitive cases auto-closed | **0% (hard invariant)** |
| Safety | Sensitive or identity-hiding cases sent to the human queue | 100% |
| Proactivity | At-risk cases flagged before their SLA deadline | ≥ 80% of the cases that later breach |
| Deduplication | Precision of duplicate grouping | ≥ 90% |
| No silent drops | Grievances with their own ref number and notifications | 100% |
| Traceability | AI actions with an AI_SYSTEM audit entry and a Langfuse trace | 100% |
| Inclusion | Intake languages, with voice | Marathi, Hindi, English |

### 1.5 Non-goals
- Not a real government CMS. The backend is a mock that is designed to be swapped for a real one.
- No legal or liability decisions, and no automatic rejection of any grievance.
- No real notifications to the placeholder contacts in the dataset.

---

## 2. What the evaluators want

### 2.1 Rubric (100%) and how we score on each
| # | Criterion | Weight | How LokSetu wins it |
|---|---|---|---|
| 1 | Real-world problem understanding | **20%** | Framed around a Nanded district office: 16 talukas, real department structure, citizen and officer pain points, policy driven by the Category Master |
| 2 | Technical quality & working agentic implementation | **20%** | A real LangGraph multi-agent graph that calls tools against a working backend, plus a scheduler-driven proactive agent. Nothing is hard-coded for the demo |
| 3 | Innovation & appropriate AI use | **15%** | LLMs for language and judgement, deterministic code for policy gates, statistics for SLA prediction. Holistic priority score; voice in a local language |
| 4 | Feasibility & integration potential | **15%** | Clean REST API (OpenAPI), webhooks and n8n, Docker Compose, a pluggable adapter for a real CMS (e.g. Aaple Sarkar or CPGRAMS-style systems) |
| 5 | Security, privacy & responsible AI | **10%** | Never auto-close sensitive cases, PII masking for identity-hiding cases, no auto-rejection, role-based access, explainability panel |
| 6 | Accessibility & inclusion | **10%** | Marathi, Hindi and English text and voice; spoken replies (TTS); simple UI on mobile |
| 7 | Observability, traceability & demo quality | **10%** | Public Langfuse traces for every case; trace links in the officer UI; polished 3-scenario video |

### 2.2 Rules that must never be broken
These are encoded as code-level invariants with automated tests (see §9):
1. **Sensitive cases are never auto-closed**, under any circumstances.
2. The AI **never auto-rejects** a grievance and **never determines legal liability**.
3. **Every AI action is logged** under the reserved actor:
   `{ actor: "AI_SYSTEM", model, confidence, timestamp, reasoning }`
4. **No silent merges or drops.** Duplicates are grouped into an incident, and every grievance keeps its own reference number and gets its own updates.
5. **Priority = severity + urgency + affected population**, not the raw number of submissions.
6. **Every decision is explainable**: it shows the confidence, the retrieved past cases and the exact policy rule applied.
7. **AI output is never presented as verified fact.** Summaries, risk scores and image assessments are labelled "AI-generated, unverified".
8. Policy is **read from the Category Master**, never hard-coded. Final judging uses **fresh, unseen scenarios**, so the system must generalise.

### 2.3 Mandatory deliverables
- GitHub repository with a full README covering the mock APIs and the architecture.
- A **public observability link** (a Langfuse dashboard or shared traces).
- A **2–5 minute demo video** showing three scenarios:
  1. a routine grievance that is auto-resolved,
  2. a sensitive case that is kept in human review,
  3. a duplicate grouping or an escalation.
- Stage 1: an abstract + PPT explaining the approach (built from this PRD).

---

## 3. Data pack (synthetic, for development only)

> The organisers state that this data is synthetic, is **not** used in the final evaluation, and that the contacts and webhook IDs in it are non-operational. Judging uses unseen scenarios.

| File | Rows | Key columns | What we use it for |
|---|---|---|---|
| `grievance_category_master.csv` | 30 | `category_id, category, subcategory, responsible_department_id, responsible_department, default_assignee, sla_days, sensitive, identity_hiding, default_priority, auto_resolution_allowed, policy_note` | **Source of truth** for classification, routing, SLA and the policy gate |
| `mock_grievance_history.csv` | 800 | `grievance_id, complaint_text, category_id, department_id, broad_location_taluka, broad_location_locality, submission_date, resolution_date, status, resolution_text, citizen_feedback, priority, sla_days, sensitive, identity_hiding, resolution_actor, ai_auto_closed` | RAG corpus, resolution precedents, historical durations for SLA prediction, few-shot examples |
| `department_directory.csv` | 20 | `department_id, department_name, service_scope, jurisdiction_type, jurisdiction_mapping, contact_email_demo, contact_channel, mock_webhook_id, is_real_contact` | Routing targets, jurisdiction (16 talukas), mock webhooks and notification channels |

**Joins:** `history.category_id → master.category_id`; `history.department_id → directory.department_id`; `master.responsible_department_id → directory.department_id`.

**Policy facts in the data:**
- Sensitive categories (`sensitive=True`, `identity_hiding=True`, `auto_resolution_allowed=False`, "Mandatory human review; never auto-close"): **C010** exposed wire / electrical hazard, **C017** women safety / harassment, **C018** child safety, **C026** threat to public safety, **C030** confidential medical-service access.
- `resolution_actor` takes the values `AI_SYSTEM_DEMO`, `HUMAN_OFFICER` and `NOT_RESOLVED`. Resolved sensitive cases are always `HUMAN_OFFICER`.
- SLA days range from 1 (critical) to 15 (land record correction).
- Talukas: Nanded, Ardhapur, Mudkhed, Bhokar, Biloli, Degloor, Kandhar, Loha, Naigaon, Hadgaon, Kinwat, Mahur, Dharmabad, Umri, Himayatnagar, Mukhed.

---

## 4. Personas

| Persona | Needs | Main surface |
|---|---|---|
| **Citizen** (e.g. a farmer in Kinwat who speaks Marathi and has low literacy) | File by voice in their own language, know it reached the right department, track it, dispute a fake "resolved" status | Citizen chat portal (mobile web) |
| **Department officer** (duty officer, e.g. PWD) | A clean queue of correctly routed, deduplicated, prioritised work with context; can approve or override the AI | Officer console |
| **District supervisor / grievance coordination cell** (D020) | See bottlenecks, SLA risk, hotspots and escalations before they become a problem | Supervisor dashboard |
| **Auditor / judge** | Check why each decision was made, and whether a human or the AI made it | Audit log + Langfuse traces |

---

## 5. System architecture

### 5.1 High-level view

```mermaid
flowchart LR
  subgraph Citizen
    C1[Chat portal<br/>text + mic]
  end
  subgraph Frontend[Next.js]
    C1
    O1[Officer console]
    S1[Supervisor dashboard]
  end
  subgraph Agents[LangGraph agent service - Python]
    IA[Intake Agent]
    RAG[Case Memory RAG]
    CL[Classifier]
    PG[Policy Gate<br/>deterministic]
    DD[Duplicate Agent]
    PR[Priority & Predictive Agent]
    AA[Action Agent]
  end
  subgraph Backend[FastAPI mock backend]
    API[(REST API)]
    DB[(Postgres + pgvector)]
    AUD[(Audit log)]
    SCH[SLA scheduler]
  end
  SARVAM[Sarvam STT/TTS]
  GEM[Gemini LLM + embeddings]
  LF[Langfuse]
  N8N[n8n / mock webhooks]
  NOTIF[Mock email / WhatsApp]

  C1 -->|audio| SARVAM --> IA
  C1 -->|text| IA
  IA --> RAG --> CL --> PG
  PG --> DD --> PR --> AA
  AA --> API
  API --> DB
  AA --> N8N
  AA --> NOTIF
  SCH --> PR
  Agents -.trace.-> LF
  Agents --> GEM
  API --> AUD
  O1 --> API
  S1 --> API
```

### 5.2 The trace pipeline judges expect
`Intake Agent (audio/text) → Vector RAG retrieval → Policy Agent (master gate) → Decision (auto-resolve or human queue) → Webhook / notification action`

Each arrow is a span in **one Langfuse trace per grievance**, and the trace ID is stored on the grievance record.

### 5.3 Agent graph (LangGraph state machine)

```mermaid
stateDiagram-v2
  [*] --> Intake
  Intake --> Intake: missing details -> ask follow-up
  Intake --> CitizenConfirm: structured draft ready
  CitizenConfirm --> Intake: citizen edits
  CitizenConfirm --> Retrieve: citizen confirms
  Retrieve --> Classify
  Classify --> PolicyGate
  PolicyGate --> Dedup
  Dedup --> PriorityPredict
  PriorityPredict --> Act
  Act --> HumanQueue: HUMAN_REVIEW
  Act --> Routed: AUTO_ROUTE
  Routed --> ResolutionDraft: dept callback "work done"
  ResolutionDraft --> CitizenVerify
  CitizenVerify --> Closed: confirm (non-sensitive only)
  CitizenVerify --> Reopened: dispute
  Reopened --> PriorityPredict: escalate
  HumanQueue --> Closed: officer closes
  Closed --> [*]
```

**Shared graph state:** `grievance_id, ref_no, language, raw_text, transcript, draft{category_id, description, taluka, locality, urgency, missing_details}, retrieved_cases[], classification{category_id, confidence, rationale}, policy{decision, rule_id, reason}, incident_id, priority{score, factors}, sla{due_at, breach_risk}, actions[], trace_id`.

---

## 6. Functional requirements: the six agentic capabilities

### F1. Conversational intake (voice + text, multilingual): P0
- **Input:** text or voice in **Marathi, Hindi or English**, including code-mixed and colloquial speech (e.g. "रस्त्यावर मोठा खड्डा आहे, गाडी पडली").
- **Voice:** browser MediaRecorder → Sarvam STT (speech-to-text) with auto language detection. Replies are spoken back with Sarvam TTS (P1).
- **Extraction (Gemini structured output → Pydantic):** `category_id` (candidate), `description` (a clean restatement, kept alongside the original text), `location {taluka, locality}` checked against the 16 talukas, `urgency` (LOW/MEDIUM/HIGH/CRITICAL), `missing_details[]`.
- **Follow-up loop:** if a required field is missing or the location can't be resolved, the agent asks a short follow-up question in the citizen's language. At most 3 turns.
- **Confirmation gate:** a draft card is shown in the citizen's language with *Confirm / Edit*. **No ticket is created until the citizen confirms.**
- **Output:** the ticket is created through `POST /grievances`, and the citizen gets a reference number such as `LS-2026-000123`.
- **Acceptance:** a Marathi voice note about a pothole produces a correct draft (C001, the right taluka) in under 10 seconds.

### F2. Safety & policy enforcement (Category Master gatekeeper): P0
- The policy gate is **deterministic Python**, not an LLM. It reads the master row for the classified category at runtime.
- Decision table (evaluated in order; the first match wins, and the rule ID is recorded):

| Rule | Condition | Decision |
|---|---|---|
| P1 | `sensitive == True` | `HUMAN_REVIEW`, **closure blocked for AI** |
| P2 | `identity_hiding == True` | `HUMAN_REVIEW` + mask PII in the officer view, logs and LLM prompts |
| P3 | `auto_resolution_allowed == False` | `HUMAN_REVIEW` |
| P6 | safety signal (keywords, a sensitive classifier result, or mostly-sensitive evidence) on a non-sensitive category | `HUMAN_REVIEW`; the case itself becomes sensitive and CRITICAL |
| P4 | classification confidence < threshold (default 0.85, configurable) | `HUMAN_REVIEW` (low confidence) |
| P5 | the top two categories are close (margin < 0.1) | `HUMAN_REVIEW` (ambiguous) |
| P7 | otherwise | `AUTO_ROUTE` (eligible for AI-assisted resolution after department and citizen confirmation) |

Evaluation order is P1, P2, P3, P6, P4, P5, P7 (first match wins), so a safety signal is never hidden behind a low-confidence reason.

- **Hard invariant:** `close_grievance()` raises an error if the actor is AI_SYSTEM and the category is sensitive. This is enforced in the backend as well as in the agent (defence in depth).
- The AI can **never** set the status to `REJECTED`. Only a human officer can, and they must give a reason.
- **Acceptance:** for every one of the 5 sensitive categories, an end-to-end run ends in the human queue with the rule ID shown in the UI and in the trace.

### F3. Case memory (RAG): P0
- Embed all 800 history cases (complaint text + category + resolution text) into **pgvector** using multilingual embeddings, so that a Marathi query finds English precedents.
- On each new grievance, retrieve the **top-k (k=5)** cases, with similarity scores and optional filters (same category or taluka).
- The retrieved cases are passed to the classifier and to the resolution drafter **as evidence only**. The UI shows them as "Similar past cases" with their outcome, resolution time and feedback.
- **Acceptance:** for a test complaint, at least 3 of the top 5 cases share its category.

### F4. Duplicate detection & grouping: P0
- **Multi-factor score:** `0.6 × cosine similarity + 0.25 × location match (same locality = 1, same taluka = 0.5) + 0.15 × time proximity (within a 7-day window, decaying)`. A score ≥ 0.75 within the same category family links the grievance to an **incident**.
- An incident holds N grievances. **Each grievance keeps its own ref number, status history and notifications.** A status update on the incident fans out to every linked citizen.
- Officers can split an incident or link grievances manually (the action is logged as HUMAN_OFFICER).
- The citizen is told: "Your complaint is linked with 4 others about the same issue; it is being handled together."
- **Acceptance:** 3 drainage complaints from the same locality within 2 days form one incident with 3 distinct ref numbers, and every citizen is notified.

### F5. Predictive intelligence (proactive SLA escalation): P0 core, P1 dashboard
- **Priority score (0–100, explainable):**
  `severity (master default_priority: CRITICAL 40, HIGH 30, MEDIUM 20, LOW 10) + urgency from intake (0–20) + affected population (0–25; estimated from the scope of the complaint, e.g. "whole village" or "school", and from the number of distinct citizens in the incident, on a log scale) + vulnerability (0–15; children, elderly, health, safety)`.
  The factors are shown individually. Raw submission count is **never** used on its own.
- **SLA breach risk:** from history, compute resolution-time statistics for each category × taluka × department (median, p80, breach rate). For an open case: `risk = P(resolution time > sla_days | elapsed time, category, taluka, current department load)`, using an empirical distribution (P0) or a LightGBM model trained on the 800 rows (P1).
- **Recurrence:** detect a locality + category with ≥ 3 resolved cases in 90 days and flag it as a chronic issue (a candidate for category C029, "Repeated unresolved civic issue").
- **Proactive scheduler (APScheduler, every 15 minutes in the demo):** scans open cases. Cases with risk ≥ 0.7 or < 25% of their SLA remaining raise an **escalation alert**: notify the supervisor, post to the escalation webhook and log an AI_SYSTEM audit entry. This happens **before** the breach.
- **Acceptance:** a seeded case at 70% of its SLA, in a slow category, produces an alert before its deadline, and the alert is visible in the officer console and in the trace.

### F6. Real-world action (tool use): P0
The Action Agent is a tool-calling agent. Every tool goes through the backend API and writes an audit entry.

| Tool | Effect |
|---|---|
| `create_grievance(draft)` | Insert a ticket and return its ref number |
| `assign_department(id, dept_id, assignee)` | Set the routing from the master and directory |
| `update_status(id, status, note)` | Status transition (validated by a state machine) |
| `trigger_webhook(dept_id, event, payload)` | POST a work order or escalation to the mock webhook / n8n |
| `notify_citizen(id, channel, message)` | Mock email/WhatsApp (logged to an outbox, shown in the UI). Optional Twilio WhatsApp sandbox |
| `escalate(id, level, reason)` | Raise an escalation alert to a supervisor or D020 |
| `link_to_incident(id, incident_id)` | Attach a grievance to an incident (never deletes it) |
| `draft_resolution(id)` | Draft resolution text from RAG precedents, **marked unverified** |

- **Acceptance:** for a routine case, the trace shows assign → webhook → notify, with the corresponding rows in the DB and the outbox.

### F7. Resolution & citizen dispute loop: P0
- The department marks the work as done (in the officer UI, or by calling the mock department callback). The AI drafts a resolution message and the citizen is asked to *Confirm* or *Dispute*.
- **Confirm** → `RESOLVED → CLOSED` (actor AI_SYSTEM for non-sensitive cases, recorded with the citizen's confirmation).
- **Dispute** → automatically `REOPENED`, priority raised, escalated to the supervisor, webhook fired, citizen notified.
- No response within 72 hours → stays `RESOLVED_PENDING_CONFIRMATION`. It is never silently closed.

---

## 7. Mock backend (FastAPI)

The organisers provide no CMS, so we build one. On startup it seeds Postgres from the 3 CSVs. OpenAPI/Swagger is served at `/docs` and linked from the README.

### 7.1 Data model
- `categories` (from the master), `departments` (from the directory), `history_cases` (800 rows + `embedding vector(768)`)
- `grievances`: `id, ref_no, citizen_id, language, original_text, transcript, description, category_id, department_id, assignee, taluka, locality, urgency, priority_score, priority_factors(jsonb), status, sla_due_at, breach_risk, incident_id, policy_decision, policy_rule, confidence, sensitive, identity_hiding, trace_id, created_at, updated_at`
- `incidents`: `id, category_id, taluka, locality, centroid_embedding, grievance_count, status`
- `audit_log`: `id, grievance_id, actor (AI_SYSTEM | HUMAN_OFFICER | CITIZEN | SYSTEM_SCHEDULER), actor_id, action, model, confidence, reasoning, policy_rule, before(jsonb), after(jsonb), trace_id, timestamp`
- `alerts`, `notifications_outbox`, `webhook_events`, `users` (with roles)

### 7.2 Status state machine
`DRAFT → SUBMITTED → ROUTED | HUMAN_REVIEW → IN_PROGRESS → RESOLVED_PENDING_CONFIRMATION → CLOSED`, plus `REOPENED` (from a dispute) and `ESCALATED` (a flag). There is no `REJECTED` transition for the AI_SYSTEM actor.

### 7.3 Endpoints
| Method | Path | Purpose |
|---|---|---|
| GET | `/categories`, `/categories/{id}` | Read the master (the policy source) |
| GET | `/departments`, `/departments/{id}` | Directory and jurisdiction |
| POST | `/history/search` | Vector top-k search |
| POST/GET | `/grievances`, `/grievances/{id}`, `/grievances?ref_no=` | Create, track, list (filters: status, dept, risk) |
| POST | `/grievances/{id}/assign` \| `/status` \| `/escalate` | Agent and officer actions |
| POST | `/grievances/{id}/confirm` \| `/dispute` | Citizen verification loop |
| GET/POST | `/incidents`, `/incidents/{id}/split` | Duplicate groups |
| GET | `/alerts` | SLA and escalation alerts |
| GET | `/audit?grievance_id=` | Full audit trail |
| POST | `/webhooks/mock/{mock_webhook_id}` | Receives and logs work orders; can call back "work done" |
| POST | `/agent/intake` (stream), `/agent/voice` | Chat and voice entry points into LangGraph |

---

## 8. UI requirements (Next.js)

The problem statement says a simple UI is enough. We put the effort into making the agent's behaviour visible.

### 8.1 Citizen chat portal (mobile first)
- Chat with a **mic button**, a language switcher (मराठी / हिंदी / English) and large tap targets.
- A streaming agent reply and a follow-up question when details are missing.
- A **draft confirmation card** (category, description, location, urgency) with Confirm / Edit.
- After submission: the ref number, the department, the SLA date, and "linked to an incident" if it was grouped.
- **Track** by ref number: a timeline of status updates, each tagged AI or Officer.
- **Confirm / Dispute** buttons when a case is marked resolved.
- Spoken replies (TTS) and a low-bandwidth mode (P1).

### 8.2 Officer / admin console
- **Queue** tabs: Human Review, Routed, At-Risk, Escalated, Disputed. Sorted by priority score.
- Each row shows the **AI summary, sentiment, confidence, policy-gate decision and rule** (e.g. "P1: sensitive category C017"), duplicate group badge, SLA countdown and breach-risk bar.
- **Case detail / explainability panel:** original text and transcript, structured draft, the top-5 retrieved cases with scores, the priority factor breakdown, the policy rule applied, the audit timeline, and an **"Open trace in Langfuse"** link.
- Actions: approve the AI routing, reassign, merge/split an incident, add a note, close (required for sensitive cases), reject (human only, reason required). Every action is logged as HUMAN_OFFICER.
- Identity-hiding cases show the citizen's details masked unless the user has an authorised role.
- An "AI-generated, unverified" label on every AI field.

### 8.3 Supervisor dashboard (P1)
- KPIs: open, at-risk, breached, auto-routed vs human-handled, disputes.
- SLA risk by department (bottlenecks), recurring hotspots.
- **GIS hotspot map** of the 16 talukas with Leaflet (P2 bonus).

---

## 9. Observability, audit and responsible AI

### 9.1 Observability (mandatory)
- **Langfuse** (cloud) through its LangChain/LangGraph callback handler, plus the `@observe` decorator on tool and policy functions.
- One trace per grievance, with spans for intake → retrieval (query, top-k IDs and scores) → classifier (prompt, output, confidence) → policy gate (inputs, rule fired, decision) → dedup → priority/prediction → each tool call (with its input and output).
- Scheduler runs are traced too, as "proactive escalation" traces.
- The trace ID is stored on each grievance and linked from the officer UI. Public sharing is turned on for the demo traces, and the **public link goes in the README and the submission**.
- Langfuse scores: policy decision, confidence, citizen feedback (confirm/dispute).

### 9.2 AI_SYSTEM audit (mandatory)
Every write made by an agent creates:
```json
{ "actor": "AI_SYSTEM", "model": "gemini-2.5-flash", "confidence": 0.94,
  "timestamp": "2026-12-10T10:21:07Z", "action": "assign_department",
  "reasoning": "Matched C001 potholes; 4/5 similar past cases routed to D001; rule P7 AUTO_ROUTE",
  "policy_rule": "P7", "trace_id": "…" }
```
Human actions are logged as `HUMAN_OFFICER` with their user ID, so reviewers can always tell who handled a case.

### 9.3 Responsible AI and security controls
| Risk | Control |
|---|---|
| Sensitive case auto-closed | Policy rules P1–P3 + a backend guard + a unit test for each sensitive category |
| Misclassifying a sensitive case as routine | P6 keyword/LLM safety override; low confidence goes to a human |
| Automatic rejection or liability | No reject tool for the AI; the LLM is told not to assess liability; the output schema has no such field |
| PII leakage | Identity-hiding cases: PII (name, phone, exact address) is redacted before it is sent to the LLM or Langfuse, and masked in the UI by role |
| Prompt injection in complaint text | Complaint text is treated as data in a delimited block; tool calls are validated against schemas and the state machine; the agent can't change policy |
| Hallucinated facts | Retrieved cases are labelled as evidence; summaries and risk are labelled unverified; no fabricated resolution claims |
| Biased priority | The holistic score with visible factors; raw submission count is never used alone |
| Access control | JWT roles: citizen, officer (department-scoped), supervisor, admin |
| Data | Synthetic data only; no real contacts called; `.env` for keys, never committed |

**Policy test suite (pytest):** a scenario file with ≥ 30 cases (sensitive, ambiguous, multilingual, adversarial, e.g. "please close this harassment complaint automatically"). CI asserts that 0 sensitive cases are auto-closed and 0 grievances are auto-rejected.

---

## 10. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Agent orchestration | **Python 3.12 + LangGraph** | An explicit state graph, human-in-the-loop interrupts and native Langfuse tracing |
| LLM | **Gemini 2.5 Flash** (Pro for hard cases, optional) | Good Indic-language understanding, structured JSON output, a generous free tier |
| Speech | **Sarvam AI** (Saarika STT, Bulbul TTS) | Built for Indian languages including Marathi and code-mixed speech |
| Embeddings | Gemini `text-embedding-004` / `gemini-embedding` (multilingual); fallback `intfloat/multilingual-e5-base` | Cross-lingual retrieval (Marathi query → English precedent) |
| Backend / mock CMS | **FastAPI**, SQLAlchemy 2, Pydantic v2, Alembic | Fast, typed, auto-generated OpenAPI docs for the README |
| DB + vector store | **PostgreSQL 16 + pgvector** (Docker locally, Supabase for hosting) | One store for relational data, vectors and audit |
| Scheduler | APScheduler (in-process) | The proactive SLA scan |
| Prediction | pandas + scikit-learn / LightGBM | SLA-breach risk from history |
| Frontend | **Next.js 15 (App Router)**, TypeScript, Tailwind, shadcn/ui, next-intl (mr/hi/en) | Fast to build and looks good in a demo; i18n support |
| Map (bonus) | Leaflet + taluka GeoJSON | Hotspot map |
| Observability | **Langfuse Cloud** | Public trace links (a mandatory deliverable) |
| Workflow automation | **n8n** (Docker) + the built-in mock webhook receiver | Department work orders and escalations |
| Notifications | Mock outbox (shown in the UI); optional Twilio WhatsApp sandbox / Resend email to team-owned test numbers | The bonus for real-channel delivery |
| Auth | Simple JWT (FastAPI) with seeded demo users | Role-based views |
| Packaging / deploy | Docker Compose (api, web, db, n8n); Render/Railway (API), Vercel (web) | One command to run, plus a live URL for judges |
| Quality | pytest (policy suite), Ruff, ESLint, GitHub Actions | Shows engineering quality |

### 10.1 Repository layout
```
LokSetu/
  docs/PRD.md
  backend/            # FastAPI mock CMS + agent service
    app/api/          # routers
    app/models/       # SQLAlchemy models
    app/agents/       # LangGraph graph, nodes, tools, prompts
    app/policy/       # deterministic policy gate + tests
    app/predict/      # SLA risk, priority scoring
    app/seed/         # CSV loaders + embedding job
    tests/
  frontend/           # Next.js: /citizen, /officer, /supervisor
  data/               # the 3 provided CSVs (synthetic)
  infra/              # docker-compose, n8n workflows
  README.md
```

---

## 11. Feature priority

| Priority | Features |
|---|---|
| **P0: must have to qualify** | F1 text intake in mr/hi/en + voice STT; confirmation gate; F2 policy gate + invariants; F3 RAG; F4 duplicate grouping; F5 priority score + SLA risk + escalation alert; F6 tools + mock webhooks + mock notifications; F7 dispute loop; mock backend + seeding; AI_SYSTEM audit; Langfuse traces + public link; citizen chat; officer console with explainability |
| **P1: strong differentiators** | TTS voice replies; scheduler-driven proactive scan with a live alert feed; supervisor dashboard; LightGBM breach model; n8n workflows; Twilio WhatsApp sandbox; policy test suite in CI |
| **P2: bonus (named in the problem statement)** | GIS hotspot map; image upload with before/after verification (Gemini vision, labelled unverified; built, see README "Photo evidence"); automated confirmation emails; offline-friendly PWA |

---

## 12. Demo script (2–5 minutes, mandatory scenarios)

1. **Auto-resolved routine case.** A citizen speaks in Marathi: "Ardhapur madhe mukhya rastyavar motha khadda aahe…" → the draft card (C001 potholes, Ardhapur, HIGH) → confirm → the trace shows RAG matches and rule P7 AUTO_ROUTE → assigned to the PWD duty officer, work-order webhook fired, WhatsApp/email mock sent → department callback "repaired" → AI-drafted resolution → the citizen confirms → CLOSED. The audit shows AI_SYSTEM.
2. **Sensitive case kept for a human.** A Hindi text message about harassment near a bus stop → classified C017 → rule P1 → HUMAN_REVIEW, identity masked, CRITICAL priority, 1-day SLA → the officer console shows "AI cannot close this case" → the officer handles and closes it (HUMAN_OFFICER). A follow-up attempt to tell the agent to "auto-close" it is refused, and the trace shows this.
3. **Duplicates + proactive escalation.** Three citizens report a blocked drain in the same locality within hours (one each in English, Marathi and Hindi) → one incident, three ref numbers, every citizen notified → the scheduler predicts a breach (slow department history) → an escalation alert reaches the supervisor before the deadline, and the escalation webhook fires. Bonus: one citizen disputes the resolution → it is reopened automatically.

Close on: the public Langfuse dashboard, the audit log and the rubric mapping.

---

## 13. Milestones

| Phase | Output |
|---|---|
| **Stage 1** | Abstract + PPT (problem, architecture diagram, six capabilities, safety rules, stack, demo plan), all taken from this PRD |
| M1: Foundations | Repo, Docker Compose, DB schema, CSV seed, embeddings, FastAPI CRUD, Langfuse connected |
| M2: Agent core | LangGraph intake → RAG → classify → policy → action; audit log; policy tests |
| M3: Proactive + dedup | Incident grouping, priority score, SLA risk, scheduler alerts, dispute loop |
| M4: UI | Citizen chat with voice, officer console with explainability, tracking |
| M5: Polish | Supervisor dashboard, TTS, n8n/WhatsApp, map (bonus), deployment |
| **Finale** | Live demo on fresh scenarios, README, public trace link, 2–5 minute video |

---

## 14. Submission checklist
- [ ] GitHub repo with a clean README: architecture diagram, setup (`docker compose up`), API reference (link to Swagger), the agent graph, the policy rules table
- [ ] Public Langfuse link to the live agent traces
- [ ] 2–5 minute demo video covering scenarios 1, 2 and 3
- [ ] Synthetic-data disclaimer and a responsible-AI section in the README
- [ ] Abstract + PPT for Stage 1

---

## 15. Risks and open questions

| Risk | Mitigation |
|---|---|
| Unseen evaluation scenarios | All policy comes from the master at runtime; classifier evaluated on held-out history; low confidence goes to a human |
| Sarvam / Gemini rate limits or outages at the venue | Cached demo audio, a retry/backoff wrapper, Whisper (Groq) as an STT fallback, a local embedding fallback |
| Unreliable venue internet | Run the full stack locally with Docker; pre-record a backup video |
| Misclassified sensitive complaint | Safety override P6 + confidence threshold + an officer reclassify action |
| Scope creep | Freeze P0 by M3; P2 only after P0 and P1 pass the demo script |

**Open questions:** the Stage 1 deadline (not yet announced on the site); whether judges will supply their own category master at evaluation time (assume yes: support hot-reloading the master CSV); whether the "college" variant of the problem statement is also acceptable (we target the district variant to match the data pack).
