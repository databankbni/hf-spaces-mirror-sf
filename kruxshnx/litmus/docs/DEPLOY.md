# Deploying Litmus (Phase 13)

Litmus drives a **real headless Chromium** via Playwright. A browser binary
**cannot run on serverless/edge** functions (Vercel's default functions, Netlify
functions, Cloudflare Workers), so the app must be deployed to a **container host
or VM** with a long-running Node process: **Render**, **Railway**, or **Fly.io**.

The whole app — Next.js frontend **and** the Playwright runner — ships as one
container image built from the [`Dockerfile`](../Dockerfile). You _can_ host the
static frontend elsewhere and call the runner as a separate service, but a single
image is simpler and is what this guide assumes.

> If you only ever deployed the **frontend** to Vercel, every `/api/test` call
> would fail at `chromium.launch()` with _"Executable doesn't exist"_. That is
> expected — the runner needs the container.

---

## What's in the box

| File                                                      | Purpose                                                           |
| --------------------------------------------------------- | ----------------------------------------------------------------- |
| [`Dockerfile`](../Dockerfile)                             | Multi-stage build on Playwright's base image (Chromium baked in). |
| [`.dockerignore`](../.dockerignore)                       | Keeps secrets and build cruft out of the image.                   |
| [`docker-compose.yml`](../docker-compose.yml)             | Local smoke test of the production image.                         |
| [`render.yaml`](../render.yaml)                           | One-click Render Blueprint.                                       |
| [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | Lint, typecheck, test, build, and a Docker build check.           |

The Dockerfile base-image tag (`mcr.microsoft.com/playwright:v1.61.0-noble`) is
pinned to the **same version** as the `playwright` dependency in `package.json`.
**Bump both together** — a version skew makes `chromium.launch()` fail because the
browser revision baked into the image won't match what the npm package expects.

---

## Environment variables

Two things matter for each var: **when** it's needed (build vs runtime) and
**whether** it's a secret.

| Variable                        | When                | Secret? | Notes                                                                                                         |
| ------------------------------- | ------------------- | ------- | ------------------------------------------------------------------------------------------------------------- |
| `NEXT_PUBLIC_SITE_URL`          | **build** + runtime | no      | Your public URL, e.g. `https://litmus.onrender.com`. Used for absolute share/OG links and the OAuth redirect. |
| `NEXT_PUBLIC_SUPABASE_URL`      | **build** + runtime | no      | Omit (with the two below) for an **anonymous-only** deploy.                                                   |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | **build** + runtime | no      | Public — guarded by Row Level Security.                                                                       |
| `SUPABASE_SERVICE_ROLE_KEY`     | runtime **only**    | **yes** | Bypasses RLS. **Never** prefix `NEXT_PUBLIC_` or pass as a build arg.                                         |
| `LITMUS_ALLOW_PRIVATE_HOSTS`    | runtime             | no      | Keep `false` in production (SSRF guard). `true` only for local debugging.                                     |

**Why `NEXT_PUBLIC_*` are needed at _build_ time:** Next.js inlines them into the
client JavaScript bundle during `next build`. If they're only set at runtime, the
browser bundle ships without them and auth silently won't work. The Dockerfile
declares them as `ARG`s so the build can bake them in; `SUPABASE_SERVICE_ROLE_KEY`
has **no** `ARG`, so it can only ever be a runtime secret.

Anonymous testing (the core product) needs **none** of these — deploy with an
empty env and the URL → audit → live preview → video flow all work. Supabase only
adds accounts, history, and owned shares. See
[SUPABASE_SETUP.md](SUPABASE_SETUP.md) to provision it, then add the production
**Site URL** and `…/api/auth/callback` **Redirect URL** there.

---

## Memory & sizing

A Chromium session is memory-hungry. Give the service **≥ 2 GB RAM**; 512 MB
plans (Render `free`/`starter`, Fly's smallest VM) will OOM-kill mid-audit. The
runner already passes `--no-sandbox --disable-dev-shm-usage --disable-gpu` and
caps video length (`LITMUS_MAX_VIDEO_MS`) to keep usage bounded.

---

## Local smoke test (do this first)

Build and run the **production image** locally to catch container-only issues
before deploying:

```bash
docker compose up --build        # then open http://localhost:3000
```

Then verify:

```bash
curl localhost:3000/api/health   # {"status":"ok","supabase":false,...}
```

Run an audit in the UI — if the live preview frames stream and a video renders,
the browser launched correctly inside the container. (For a Supabase-backed local
build, `export` the `NEXT_PUBLIC_*` values before `up` so they're baked in; the
server-only key is read at runtime from `.env.local`.)

---

## Deploy: Render (recommended)

Render reads [`render.yaml`](../render.yaml) as a Blueprint and passes service env
vars that match a Dockerfile `ARG` as build args automatically — so the
`NEXT_PUBLIC_*` values are inlined at build time without extra config.

1. Push this repo to GitHub.
2. Render Dashboard → **New → Blueprint** → connect the repo → **Apply**.
3. Fill in the env vars marked `sync: false` (your URL + optional Supabase keys).
4. First deploy builds the image (a few minutes — it pulls the Playwright base).
5. Open the service URL and run an audit.

> The `free` plan spins down when idle (≈30 s cold start) and has only 512 MB —
> fine to try, but use **`standard`** (2 GB) for a smooth always-on demo.

## Deploy: Fly.io

Fly keeps a small VM always-on, which suits a live demo. It does **not** pass env
vars as build args automatically, so pass the public ones explicitly.

```bash
fly launch --no-deploy            # generates fly.toml; set internal_port = 3000
fly secrets set SUPABASE_SERVICE_ROLE_KEY=...   # runtime-only secret

fly deploy \
  --build-arg NEXT_PUBLIC_SITE_URL=https://YOUR-APP.fly.dev \
  --build-arg NEXT_PUBLIC_SUPABASE_URL=https://YOUR-PROJECT.supabase.co \
  --build-arg NEXT_PUBLIC_SUPABASE_ANON_KEY=YOUR_ANON_KEY
```

In `fly.toml`, set the service to `internal_port = 3000`, add an HTTP health
check on `/api/health`, and size the VM to **≥ 2 GB** (e.g. `[[vm]] memory = "2gb"`).

## Deploy: Railway

1. New Project → **Deploy from GitHub repo**. Railway auto-detects the Dockerfile.
2. **Variables** → add the env vars from the table above. Railway exposes
   variables as build args, so the `NEXT_PUBLIC_*` values bake in.
3. **Settings → Networking** → Generate Domain. Railway injects `PORT`; the app
   already binds it.

---

## Post-deploy verification

- `GET /api/health` → `{"status":"ok",...}` (and `"supabase":true` if configured).
- Run a real audit (e.g. `https://example.com`) and confirm the **live preview**
  streams and the **session video** plays — that proves Chromium launched.
- If you wired Supabase: sign in at `/login`, confirm you land on `/history`, and
  that a shared `/r/[id]` report renders with its OG card.

## CI

[`.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs on every push/PR to
`main`: **lint → typecheck → test → build**, plus a separate job that **builds the
Docker image** (no push) so the Playwright-based Dockerfile is validated
continuously. The quality job skips the Chromium download
(`PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1`) because the unit tests don't launch a
browser.

## Troubleshooting

| Symptom                                            | Cause / fix                                                                  |
| -------------------------------------------------- | ---------------------------------------------------------------------------- |
| `chromium.launch()` → _"Executable doesn't exist"_ | Deployed to serverless, or Dockerfile base-image tag ≠ `playwright` version. |
| Audit dies / container restarts mid-run            | Out of memory — bump the plan/VM to ≥ 2 GB.                                  |
| Auth works locally but not in prod                 | `NEXT_PUBLIC_*` weren't set at **build** time; rebuild with them as args.    |
| OAuth redirect mismatch                            | Add the prod **Site URL** + `/api/auth/callback` in Supabase → URL Config.   |
| Videos vanish after a while                        | No Supabase → ephemeral local clips. Configure Storage for durable videos.   |
