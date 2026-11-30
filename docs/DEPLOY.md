# Deploying LokSetu

The API runs in Docker with Postgres + pgvector; the web app is a Next.js app. A free setup that works for judges: **API and database on Render, web app on Vercel.** You do these steps yourself, since they need your accounts and keys.

Keep every secret in the host's environment settings. Never commit them.

## 1. API and database (Render)

1. Push the repo to GitHub (done: `galaxy-hivemind/LokSetu`).
2. In Render choose **New, Blueprint**, pick the repo. It reads [`render.yaml`](../render.yaml) and creates `loksetu-api` and `loksetu-db`.
3. Fill in the variables Render asks for:
   - `DEMO_PASSWORD`: a password you choose. The demo accounts (`admin`, `supervisor`, `officer.d001` and so on) share it. They are not created at all while it is the default.
   - `CORS_ORIGINS`: your web app's address, for example `https://loksetu.vercel.app`. Several can be separated by commas.
   - `GEMINI_API_KEY`, `SARVAM_API_KEY`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`.
4. `JWT_SECRET` is generated for you. The app refuses to start in production without one.
5. First start loads the CSVs and then embeds the 800 history cases in the background. With the Gemini free tier this takes about 9 minutes; `/health` shows `history_embedded`. Until then similar-case search falls back to the offline rules, so wait for it before a demo.
6. Open `https://<your-api>.onrender.com/health`. Gemini, voice and Langfuse should read as enabled.

Render's free web service sleeps when idle and takes about a minute to wake: open it before presenting. The free Postgres plan expires after a time limit, so plan to upgrade or re-create it for a longer run.

`DATABASE_URL` from Render starts with `postgresql://`; the app rewrites it to use the psycopg driver, and creates the `vector` extension itself.

## 2. Web app (Vercel)

1. **Add New, Project**, import the repo, and set **Root Directory** to `frontend`.
2. Add the environment variable `NEXT_PUBLIC_API_URL` = the API address from step 1 (no trailing slash).
3. Deploy. Then put the Vercel address into the API's `CORS_ORIGINS` and redeploy the API.

`NEXT_PUBLIC_API_URL` is baked in at build time, so change it by redeploying.

## 3. After deploying

- Sign in as `supervisor` with your `DEMO_PASSWORD`, and file one complaint as a citizen in each language.
- To record the three scenarios on the hosted app, set `DEMO_MODE=true` temporarily, run the seed from the Render shell (`python -m app.demo seed`), then set it back to `false`. `app.demo reset` refuses to run in production.
- Set `LANGFUSE_ENVIRONMENT=production` so judges can tell hosted traces from your local ones.

## Checks before sharing the link

| Check | Expected |
|---|---|
| `/health` | `status: ok`, database `postgresql` |
| Citizen page on mobile | Chat, microphone and the language buttons work |
| A sensitive complaint | Goes to human review; another department's officer cannot open it |
| Browser console | No CORS errors |
