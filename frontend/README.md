# LokSetu web app

Next.js (App Router, TypeScript, Tailwind) front end for the LokSetu API.

| Route | For | What it does |
|---|---|---|
| `/citizen` | Citizens | Chat in Marathi, Hindi or English by text or voice. The agent prepares a draft the citizen edits and confirms. Tracking by reference number, with confirm or dispute when a complaint is marked solved. |
| `/officer` | Department officers | Priority queue with the AI summary, policy rule and confidence. A case file shows the AI's reasoning, similar past cases, duplicate group, deadline risk, the audit trail and a link to the Langfuse trace. Actions are logged as a human officer. |
| `/supervisor` | District supervisors | Headline numbers, alerts raised before deadlines are missed, cases most likely to breach, department bottlenecks. |

## Visual language

Warm paper (`canvas`, `paper`), warm ink, and one deep blue (`brand-600`) with vermilion kept for danger and the single emphasis word on the home page. Headlines use Instrument Serif (Tiro Devanagari Marathi for Devanagari), body text Hanken Grotesk, references and codes IBM Plex Mono, and big numbers a light sans (`.figure`) because the serif's "1" looks like an "l". Structure comes from hairline rules rather than boxes and shadows; status is a quiet dot and a word, not a filled pill.

Motion is deliberately slow: content rises in over 0.9 to 1.5 s with staggered delays, underlines draw in over 0.7 s, meters fill over 1.5 s, hover changes take 0.5 s, and the microphone breathes on a 4.5 s loop. Everything is switched off under `prefers-reduced-motion`. The tokens and keyframes live in `app/globals.css`; the primitives in `components/ui.tsx`.

## Run

```bash
cd frontend && npm install && npm run dev
```

The app talks to `http://localhost:8000` unless `NEXT_PUBLIC_API_URL` is set (see `.env.local.example`). Start the API first (see the root README).

```bash
npm run lint && npx tsc --noEmit && npm run build
```

## Notes

- **Sign-in.** Staff sign in at `/login`; the token is kept in `sessionStorage` and sent as a bearer token. `/officer` needs an officer, supervisor or admin and `/supervisor` a supervisor or admin (`components/Guard.tsx`); a rejected or expired token sends the person back to sign in. The server enforces everything; the guards only decide what to show. Citizens use the portal without an account and keep the access code shown after filing.
- **Voice** records with `MediaRecorder` and posts the audio to `/agent/voice`; replies can be read aloud with the browser's speech synthesis (voice availability for Marathi and Hindi depends on the device).
- Every AI field is labelled "AI-generated, unverified", and sensitive cases are shown as kept for a human.
- This Next.js version has changed APIs: read `node_modules/next/dist/docs/` before changing framework-level code (see `AGENTS.md`).
