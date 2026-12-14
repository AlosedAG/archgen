# Deploying on Vercel + Supabase

Two Vercel projects (team AAG) built from this repository, and one Supabase
project for the database.

| What | Where | Root Directory |
| --- | --- | --- |
| Web app (Next.js) | Vercel `archscope-web`: https://archscope-web.vercel.app | `apps/web` |
| API (FastAPI) | Vercel `archscope-api`: https://archscope-api.vercel.app | `deploy/vercel-api` |
| Database (Postgres 17) | Supabase `archscope` (us-east-1), ref `iwvccmixurkjsctfdffi` | — |

The browser only talks to the web app; it proxies `/api/*` to the API
(`API_URL`, see `apps/web/next.config.ts`), so the session cookie stays
first-party. Both run in Vercel's `iad1` region, next to the database.

## Settings (Vercel → project → Settings → Environment Variables)

**archscope-api**

- `ARCHSCOPE_ENVIRONMENT` = `production`
- `ARCHSCOPE_DATABASE_URL`: Supabase's *transaction* pooler, port **6543**:
  `postgresql+psycopg://postgres.<ref>:<password>@aws-2-us-east-1.pooler.supabase.com:6543/postgres?sslmode=require`
- `ARCHSCOPE_SECRET_KEY`: encrypts stored HubSpot / AI keys. Keep a copy:
  changing it makes the stored keys unreadable.
- `ARCHSCOPE_BLOB_STORE` = `database` (functions have no lasting disk)
- `ARCHSCOPE_SIGNUP_ALLOWED_DOMAINS` = `sonamation.com`
- `ARCHSCOPE_WEB_URL` = `https://archscope-web.vercel.app`
- `ARCHSCOPE_USER_ADMINS` = `aylin.altamiranog@gmail.com,aylin@sonamation.com` (who may open the Users page and add people)
- Optional: `ARCHSCOPE_SMTP_*` / `ARCHSCOPE_MAIL_FROM` (sign-up and password
  reset emails; both are off without them), `GEMINI_API_KEY` /
  `ANTHROPIC_API_KEY` (or add them on the app's Setup page).

**archscope-web**

- `API_URL` = `https://archscope-api.vercel.app` (read at build time:
  redeploy the web app after changing it)

## Database migrations

Vercel doesn't run them. Before deploying an API change that adds a
migration, run it against Supabase's *session* pooler (port **5432**):

```bash
ARCHSCOPE_DATABASE_URL='postgresql+psycopg://postgres.<ref>:<password>@aws-2-us-east-1.pooler.supabase.com:5432/postgres?sslmode=require' \
  uv run python -m archscope_api.cli migrate
```

The migration `b2f7c4e1a905` keeps Supabase's public REST API (its `anon` /
`authenticated` roles) out of every table. The app doesn't use that API.

Users: `uv run python -m archscope_api.cli create-user --email … --workspace "The Hub Zone" --role owner`
with the same `ARCHSCOPE_DATABASE_URL`.

## Deploying

From a clean export of a commit (so nothing untracked, like `.env` or
`var/`, is uploaded):

```bash
git archive HEAD | tar -x -C /tmp/archscope-export && cd /tmp/archscope-export
vercel link --yes --project archscope-api --scope aag-6523 && vercel deploy --prod --yes
vercel link --yes --project archscope-web --scope aag-6523 && vercel deploy --prod --yes
```

Or connect both projects to the GitHub repository (Settings → Git) so every
push to the production branch deploys.

## Limits to know

- A request or response through a Vercel function is capped at 4.5 MB:
  library uploads and generated documents larger than that fail.
- A request may run for up to 300 s (`deploy/vercel-api/vercel.json`).
- The API's dependencies are pinned in `deploy/vercel-api/pyproject.toml`;
  refresh them from `uv.lock` after a dependency change (see the file's header).
