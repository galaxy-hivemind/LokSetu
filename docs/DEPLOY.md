# Deploying LokSetu

The API runs in Docker with Postgres + pgvector; the web app is a Next.js app. A free setup that needs no card: **database on Neon, API on a Hugging Face Space, web app on Vercel.** You do these steps yourself, since they need your accounts and keys.

Keep every secret in the host's environment settings. Never commit them.

## 1. Database (Neon, free, no card)

1. Sign up at https://neon.tech and create a project (any region near you).
2. Copy the **direct** connection string (turn "Pooled connection" off). It looks like `postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require`.
3. That is all: the app creates the `vector` extension and its tables itself, and rewrites `postgresql://` to use the psycopg driver.

## 2. API (Hugging Face Space, free, no card)

A Space runs the API as a normal always-on Docker container, so the scheduler and background embedding keep working.

1. Sign up at https://huggingface.co and create a **write** token (Settings, Access Tokens).
2. Publish from this repo (it creates the Space for you):

```bash
HF_TOKEN=hf_xxx HF_USER=your-username ./deploy/huggingface/publish.sh
```

3. In the Space, open **Settings, Variables and secrets** and add these as **Secrets**:

| Name | Value |
|---|---|
| `DATABASE_URL` | the Neon string from step 1 |
| `JWT_SECRET` | any long random string (`python3 -c "import secrets;print(secrets.token_urlsafe(48))"`) |
| `DEMO_PASSWORD` | a password you choose; demo accounts are not created while it is the default |
| `CORS_ORIGINS` | your Vercel address (add it after step 3 below) |
| `GEMINI_API_KEY`, `SARVAM_API_KEY` | your keys |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | your keys |
| `LANGFUSE_BASE_URL` | `https://us.cloud.langfuse.com` |
| `LANGFUSE_ENVIRONMENT` | `production` |

4. The Space rebuilds. When it says Running, open `https://<user>-loksetu-api.hf.space/health` (the script prints the exact address).
5. First start loads the CSVs and embeds the 800 history cases in the background (about 9 minutes on the Gemini free tier; `/health` shows `history_embedded`). Wait for it before a demo. It is stored in Neon, so a restart does not repeat it.

A free Space goes to sleep after a couple of days idle and wakes on the next visit (about a minute): open it before presenting. Re-run the publish command to deploy a new version.

(`render.yaml` is kept as an alternative if you later use Render, which asks for a card.)

## 3. Web app (Vercel)

1. **Add New, Project**, import the repo, and set **Root Directory** to `frontend`.
2. Add the environment variable `NEXT_PUBLIC_API_URL` = the API address from step 2 (no trailing slash).
3. Deploy. Then put the Vercel address into the Space's `CORS_ORIGINS` secret (the Space restarts).

`NEXT_PUBLIC_API_URL` is baked in at build time, so change it by redeploying.

## 4. After deploying

- Sign in as `supervisor` with your `DEMO_PASSWORD`, and file one complaint as a citizen in each language.
- To record the three scenarios on the hosted app, set `DEMO_MODE=true` temporarily, run the seed once against the hosted database from your own machine (`DATABASE_URL=<neon string> uv run python -m app.demo seed` in `backend/`), then set it back to `false`. `app.demo reset` refuses to run in production.
- Set `LANGFUSE_ENVIRONMENT=production` so judges can tell hosted traces from your local ones.

## Checks before sharing the link

| Check | Expected |
|---|---|
| `/health` | `status: ok`, database `postgresql` |
| Citizen page on mobile | Chat, microphone and the language buttons work |
| A sensitive complaint | Goes to human review; another department's officer cannot open it |
| Browser console | No CORS errors |
