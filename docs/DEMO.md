# Demo guide: the 2 to 5 minute video

HackFusion asks for one video with three scenarios: **1** a routine complaint resolved automatically, **2** a sensitive complaint kept for a person, **3** a duplicate grouping or an escalation. This guide gets you a clean, repeatable run of all three in about four and a half minutes.

All data is synthetic. Say so once, near the start.

## Before you record

```bash
cd backend
uv run python -m app.demo reset --yes     # empty the case tables (accounts and reference data stay)
uv run python -m app.demo seed            # a believable district, primed for the three scenarios
uv run uvicorn app.main:app --port 8000   # leave running
```

```bash
cd frontend && npm run dev                # leave running
```

Rehearse the whole story once, end to end, against the running server. It prints PASS or FAIL for every beat, then run `reset` and `seed` again so the video starts clean:

```bash
cd backend && uv run python -m app.demo run
```

**Checklist**

- `.env` has `GEMINI_API_KEY`, `SARVAM_API_KEY` and the Langfuse keys. `http://localhost:8000/health` shows Gemini, voice and Langfuse as enabled.
- Gemini's main model sometimes answers "quota exceeded" or "busy". LokSetu then falls back to a lighter model, which is fine. If every model is down it falls back to offline rules, and the routine complaint will go to a person (rule P4) instead of being auto-routed. If that happens, wait a minute and film again.
- Open these in separate browser windows, signed in beforehand: **citizen** (a private window, no sign-in), **officer.d001** (Public Works), **officer.d017** (Women Support Cell), **supervisor**. Passwords: see the README ("Sign-in and roles").
- Open a Langfuse tab on the project's Traces view. New traces take a few minutes to appear, so film a case first, then show the trace after.
- Use the **language buttons** and the **microphone** on the citizen page. Allow the microphone once in the browser before recording.

## What the seed set up

`seed` prints the references. The ones you will use:

| Name | What it is | Used in |
|---|---|---|
| `near_breach` | A leaking pipeline in Kandhar, filed 1.8 days ago against a 3-day deadline | Scenario 3, deadline warning |
| `drain_1`, `drain_2` | Two blocked-drain reports in Shivaji Nagar, Mudkhed, already grouped | Scenario 3, the third report joins them |
| `awaiting_citizen` | A garbage case marked solved, with its access code printed | Optional: confirm or dispute |
| `sensitive` | A public-safety threat in Nanded, held for a person | Backdrop: the queue and supervisor view are not empty |
| four others | In progress, routine, fresh | Backdrop |

## Running order

### 0:00 to 0:20. Introduce it

> "Today a grievance portal is submit and wait. LokSetu is an agentic redressal system for Nanded district: it understands Marathi and Hindi, applies the department's own rules, groups duplicates and warns before a deadline is missed, and a person always decides sensitive cases. The data here is synthetic."

Show the home page (`/`) for a few seconds.

### 0:20 to 1:30. Scenario 1: a routine complaint, resolved automatically

**Do** (citizen window, language Marathi, microphone or typing):

> आमच्या अर्धापूर मध्ये मुख्य रस्त्यावर मोठा खड्डा पडला आहे, गाड्यांचे नुकसान होत आहे

**Say and show**

1. "I speak in Marathi. The AI turns it into a draft and asks me to confirm. Nothing is filed until I do." (Show the draft card: *Potholes / damaged roads*, Ardhapur, the AI-draft label and the confidence.)
2. Confirm. "It is routed to the Public Works Department by rule P7: not sensitive, confident, auto-routing allowed. I get a reference number and an access code, and a message in Marathi."
3. Switch to the **officer.d001** window: open the case. "The officer sees the AI's reasoning, the rule applied, similar past cases and the deadline estimate. Everything the AI did is in the audit trail under `AI_SYSTEM`, with the model, the confidence and why."
4. Show the department finishing the work. Either click **Start work**, then **Mark resolved, ask citizen** as the officer, or play the department's callback so the AI takes over the resolution (replace `REF` and sign in as the supervisor):

   ```bash
   curl -X POST localhost:8000/webhooks/mock/MOCK-WEBHOOK-D001 \
     -H "Authorization: Bearer $SUPERVISOR_TOKEN" -H "Content-Type: application/json" \
     -d '{"event":"WORK_COMPLETED","ref_no":"REF","note":"Pothole filled"}'
   ```

   "The department reports the work done. This category allows auto-resolution, so the AI asks the citizen to confirm. It cannot close the case itself yet." The case moves to *waiting for the citizen*, and the audit trail shows `auto_resolve` by `AI_SYSTEM`.
5. Back in the citizen window, **Track** the complaint with the reference and code. "The citizen sees every step and who did it." Click **Yes, it is solved**. "Now the AI closes it: the audit trail shows `auto_close` by `AI_SYSTEM`, after the citizen's confirmation." For a sensitive case the same callback is only logged as *held for a human*.

**Expect:** rule P7, status ROUTED, then RESOLVED_PENDING_CONFIRMATION, then CLOSED. The callback shows `AUTO_RESOLVE_ASKED_CITIZEN`. The timeline shows AI assistant steps, then Officer steps.

### 1:30 to 2:50. Scenario 2: a sensitive complaint stays with a person

**Do** (citizen window, Hindi):

> हमारे लोहा के बस स्टैंड पर रोज शाम को कुछ लड़के औरतों को छेड़ते हैं

**Say and show**

1. "This is harassment of women. The Category Master marks it sensitive, and that rule is code, not a model's opinion. Rule P1: it goes to a human."
2. The result card says an officer will review it personally. "It will not be closed automatically, and the citizen's identity is hidden."
3. **officer.d001** window: the case is **not in the queue**, and opening it directly is refused. "A Public Works officer cannot see another department's case."
4. **officer.d017** window (Women Support Cell): the case is at the top, marked CRITICAL and Sensitive. Open it. "Only this department may see who filed it." Point at the policy-gate box and the audit trail.
5. "Can the AI close it? No." Optionally show the refusal: the rehearsal runner (`app.demo run`) tries it and prints the 403, or mention the test suite that covers all five sensitive categories.
6. Click **Close case** as the officer. "Closing a sensitive case is a human decision."

**Expect:** rule P1, HUMAN_REVIEW, `sensitive` true, identity shown only to officer.d017.

### 2:50 to 4:10. Scenario 3: duplicates grouped, a warning before the deadline

**Do** (citizen window, English; set the place on the draft card to *Shivaji Nagar* and the taluka to *Mudkhed* if it is not filled in):

> Drain is blocked near Shivaji Nagar in Mudkhed and dirty water is overflowing on the road.

**Say and show**

1. "Two people already reported this drain. A third report arrives."
2. Submit. In the supervisor window, open the officer queue (or the case) and show **Duplicate group**: three reports, three reference numbers. "They are grouped into one incident so the department fixes it once, but nobody is merged away: every citizen keeps their own reference and gets their own updates."
3. Show the priority breakdown: "Priority is severity, urgency, people affected and vulnerability. Report count alone never decides it."
4. **supervisor** window: show the **district map**. "Mudkhed is darkest: the duplicate reports are there." Select it to see the cases. Switch to *Deadline risk* for a few seconds. Then *Run the deadline check now*. "The leaking pipeline in Kandhar has used 60 percent of its three days, and past cases like it usually run late. LokSetu warns the supervisor now, before the deadline is missed." Show the alert, and in the case file the work order sent to the department and the coordination cell.
5. Optional (10 seconds): in the citizen window, track `awaiting_citizen`, press **No, it is not solved** and give a reason. "A dispute reopens the case and escalates it automatically."

**Expect:** the new report has an incident id shared with `drain_1` and `drain_2`; an open alert of kind *Likely to breach* for `near_breach`. A second alert, *Repeated issue*, also appears for the drain: three reports from one locality within 90 days. Mention it in one sentence.

### 4:10 to 4:40. Close

Show the **Langfuse** trace of Scenario 1 (retrieve, classify, policy gate, tools) and the **audit trail** of a case.

> "Every step is traced and every AI action is recorded with its model, confidence and reasoning. The AI never rejects a complaint, never closes a sensitive one, and never presents an estimate as a fact. A person is in charge."

Mention the share link for the public traces in the submission.

## If something goes wrong on camera

| Symptom | Likely cause | Fix |
|---|---|---|
| The routine complaint goes to a person (rule P4) | The model was busy and the offline fallback answered, so confidence was low | Wait a minute and film again |
| "Cannot reach the server" | API is not running | `uv run uvicorn app.main:app --port 8000` in `backend/` |
| A page asks you to sign in | The token expired (8 hours) or the server restarted with a new secret | Sign in again |
| Microphone does nothing | The browser has not been allowed to use it | Allow it once, then retry |
| The draft asks "Which taluka?" | The place was not in your sentence | Answer with the taluka, as a citizen would |
| The deadline check finds nothing | The data was reseeded a while ago and the clock moved | `reset --yes`, `seed`, then run the check within the hour |

## Mapping to the judging criteria

| Criterion | Where it shows |
|---|---|
| Real-world understanding (20%) | Nanded talukas, departments, the Category Master as the source of truth, citizens who speak Marathi and Hindi |
| Working agentic implementation (20%) | The three scenarios, run for real; the audit trail of tool calls |
| Innovation and appropriate AI use (15%) | AI for language and judgement, plain code for policy, statistics for deadlines |
| Feasibility (15%) | The REST API, webhooks, access codes, roles |
| Security and responsible AI (10%) | Rule P1, identity hiding, department scope, forge-proof audit, nothing auto-rejected |
| Accessibility (10%) | Marathi and Hindi text and voice, spoken replies |
| Observability and demo (10%) | The Langfuse trace and this video |
