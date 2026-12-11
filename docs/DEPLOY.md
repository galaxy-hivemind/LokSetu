# Deploying LokSetu (free, no card)

**Database on Neon, API and web app on Vercel.** Two Vercel projects come from this one repo: `backend` (the API, as a Python function) and `frontend` (the web app). You do these steps yourself, since they need your accounts and keys. Enter keys only in the hosts' settings pages or your own terminal, never in a chat. If a key was ever pasted into a chat or a terminal log, revoke it and make a new one.

## How the hosted version differs

Vercel runs the API as short-lived functions, not an always-on server, so three things work differently from local:

| Local | On Vercel |
|---|---|
| The deadline scan runs every 15 minutes in a background thread | Vercel Cron runs it once a day (the free plan's limit), and supervisors can press "Run the deadline check now" any time |
| Demo data, accounts and embeddings are created on first start | You load them once from your own machine (step 2) |
| Rate limits and the sign-in lockout are counted in memory | Counted per function instance, so they are looser. Fine for a demo; for real use put them in a shared store |

## 1. Database (Neon)

1. Create a project at https://neon.tech.
2. Copy the connection string (the pooled one is fine). It looks like `postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require`. The app rewrites it to use the psycopg driver and creates the `vector` extension and tables itself.

## 2. Load the data once (from your machine)

This loads the Category Master, departments and the 800 history cases, embeds them with Gemini (about 9 minutes on the free tier), and creates the demo staff accounts.

```bash
cd backend
DATABASE_URL='<neon string>' DEMO_PASSWORD='<a password you choose>' uv run python -m app.seed --embed --users
```

It needs `GEMINI_API_KEY` in your `.env`. The accounts are `admin`, `supervisor`, `ai-agent` and `officer.d001` to `officer.d020`, all with that password. To also load the three demo scenarios, add `DEMO_MODE=true` and run `uv run python -m app.demo seed` against the same database.

### A full district for judging (optional)

`DATABASE_URL='<neon string>' uv run python -m app.demo_bulk` adds 240 clearly marked demo cases across all departments and talukas. Open cases age past their deadlines, so on the day run it with `--remove` and then again without.

## 3. API (Vercel project 1)

1. At https://vercel.com choose **Add New, Project**, import `galaxy-hivemind/LokSetu`, and set **Root Directory** to `backend`. Framework preset: Other.
2. Add these environment variables:

| Name | Value |
|---|---|
| `DATABASE_URL` | the Neon string |
| `ENVIRONMENT` | `production` |
| `JWT_SECRET` | a long random string: `python3 -c "import secrets;print(secrets.token_urlsafe(48))"` |
| `AUTO_SEED` | `false` |
| `SLA_SCAN_MINUTES` | `0` |
| `CRON_SECRET` | another long random string (Vercel sends it to the daily scan automatically) |
| `CORS_ORIGINS` | your web app's address, added after step 4 |
| `GEMINI_API_KEY`, `SARVAM_API_KEY` | your keys |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | your keys |
| `LANGFUSE_BASE_URL` | `https://us.cloud.langfuse.com` |
| `LANGFUSE_ENVIRONMENT` | `production` |

3. Deploy, then open `https://<api>.vercel.app/health`. It should show `database: postgresql`, `history_embedded: 800`, and Gemini, voice and Langfuse enabled.

## 4. Web app (Vercel project 2)

1. **Add New, Project**, import the same repo, and set **Root Directory** to `frontend`.
2. Add `NEXT_PUBLIC_API_URL` = the API address from step 3 (no trailing slash). It is baked in at build time, so change it by redeploying.
3. Deploy.
4. Put the web app's address into the API project's `CORS_ORIGINS` and redeploy the API.

## 5. Check it

| Check | Expected |
|---|---|
| `/health` on the API | `status: ok`, database `postgresql` |
| Sign in as `supervisor` with your password | Reaches the supervisor page |
| Citizen page, one complaint in each language | A draft card, then a reference number and access code |
| A sensitive complaint | Goes to human review; another department's officer cannot open it |
| Browser console | No CORS errors |
| A function that takes long | Calls are allowed up to 60 seconds; if Gemini is slow the app falls back to lighter models or offline rules |

## Known limits

- The first request after a quiet period is slower (cold start, a few seconds).
- Uploaded photos are stored in Neon and a request body on Vercel is limited to about 4.5 MB. The web app shrinks photos before sending, so this is not normally hit.
- `app.demo reset` refuses to run in production, so keep a separate Neon branch for rehearsals.

## Portals and sign-in

LokSetu has three separate portals, each with its own sign-in and its own session:

| Portal | URL | Sign-in |
|---|---|---|
| Citizen | `/citizen` | Google |
| Officer | `/officer` (sign-in at `/officer/login`) | username and password |
| Supervisor / admin | `/supervisor` (sign-in at `/supervisor/login`) | username and password |

A password that is right for the wrong portal is refused, and a citizen's token never opens a staff route.

### Setting up Google sign-in for citizens

1. In Google Cloud Console, open **APIs & Services > OAuth consent screen** and set it up (External; add test users while in testing mode).
2. **Credentials > Create credentials > OAuth client ID > Web application**. Under **Authorised JavaScript origins** add your web URL (for example `https://loksetu-lime.vercel.app`) and `http://localhost:3001` for local work. No redirect URI is needed.
3. Copy the **Client ID** (it ends in `.apps.googleusercontent.com`). It is public.
4. Set it on both Vercel projects, then redeploy both:
   - API project: `GOOGLE_CLIENT_ID`
   - Web project: `NEXT_PUBLIC_GOOGLE_CLIENT_ID` (read at build time, so the web project must be rebuilt)

## One-click demo sign-in

The officer and supervisor sign-in pages list every demo officer (one per department), the district supervisor and the administrator, and the citizen page offers a demo citizen, Rajhans Magar. None of them asks for a password: the API issues the session itself (`/auth/demo/*`), so no password is ever shipped in the web app. The AI service account is never offered.

It is on in development. On the hosted API it is off until you set `DEMO_SIGN_IN=true` on the API project and redeploy. While it is on, anyone who opens the site can act as those accounts (every action is still audited under the account used), so switch it off (`DEMO_SIGN_IN=false`) after judging.

## Changing the demo staff passwords

The accounts created at first start (admin, supervisor, ai-agent and one officer per department) share one password. Before sharing the link, set a strong one on the live database. Run this from `backend/` with the production `DATABASE_URL` in your shell (never commit it), and choose a password of at least 12 characters:

```bash
read -s "NEW_STAFF_PASSWORD?New staff password: "; export NEW_STAFF_PASSWORD
uv run python -m app.accounts reset-passwords
```

Also set `DEMO_PASSWORD` on the API project to the same value, so a database that is ever rebuilt does not fall back to the default.
