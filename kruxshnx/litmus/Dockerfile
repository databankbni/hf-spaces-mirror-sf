# ─────────────────────────────────────────────────────────────────────────────
# Litmus production image
#
# Built on Playwright's official base image so the exact Chromium that the npm
# `playwright` package drives — plus every OS library it needs — is already
# present at /ms-playwright. The image tag is pinned to the SAME version as the
# `playwright` dependency in package.json; a mismatch makes chromium.launch()
# fail with "Executable doesn't exist". Bump both together.
#
# Serverless/edge functions can't run a real browser binary, so Litmus must be
# deployed to a container host (Render / Railway / Fly.io). See docs/DEPLOY.md.
# ─────────────────────────────────────────────────────────────────────────────

ARG PLAYWRIGHT_VERSION=1.61.0

# ── deps: install ALL dependencies (incl. dev) needed to build ───────────────
FROM mcr.microsoft.com/playwright:v${PLAYWRIGHT_VERSION}-noble AS deps
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
# Browsers are already baked into the base image at /ms-playwright; pointing
# Playwright's postinstall there makes it find them and skip a re-download.
COPY package.json package-lock.json ./
RUN npm install --ignore-scripts --no-audit --no-fund

# ── build: compile the Next.js production bundle ─────────────────────────────
FROM mcr.microsoft.com/playwright:v${PLAYWRIGHT_VERSION}-noble AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
COPY --from=deps /app/node_modules ./node_modules
COPY . .

# NEXT_PUBLIC_* values are inlined into the CLIENT bundle at build time, so they
# must be present now (not just at runtime). Pass them as build args for a
# Supabase-backed deploy; omit for an anonymous-only deploy. They are PUBLIC
# (the anon key is guarded by Row Level Security) — NEVER pass the service-role
# key here, or it would be baked into the shipped JavaScript.
ARG NEXT_PUBLIC_SITE_URL
ARG NEXT_PUBLIC_SUPABASE_URL
ARG NEXT_PUBLIC_SUPABASE_ANON_KEY
ENV NEXT_PUBLIC_SITE_URL=$NEXT_PUBLIC_SITE_URL \
    NEXT_PUBLIC_SUPABASE_URL=$NEXT_PUBLIC_SUPABASE_URL \
    NEXT_PUBLIC_SUPABASE_ANON_KEY=$NEXT_PUBLIC_SUPABASE_ANON_KEY
RUN npm run build

# ── runtime: production-only deps + the built app ────────────────────────────
FROM mcr.microsoft.com/playwright:v${PLAYWRIGHT_VERSION}-noble AS runtime
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    PORT=3000 \
    HOSTNAME=0.0.0.0

# Install ONLY production dependencies (drops eslint/typescript/vitest/etc.).
# Playwright is a production dep; its postinstall no-ops because the browsers
# are already at /ms-playwright.
COPY package.json package-lock.json ./
RUN npm install --omit=dev --ignore-scripts --no-audit --no-fund && npm cache clean --force

# Built Next output (chowned so `next start` can write .next/cache as pwuser),
# the runtime config, and the OG font (read from ./assets at request time).
COPY --chown=pwuser:pwuser --from=build /app/.next ./.next
COPY --from=build /app/next.config.mjs ./next.config.mjs
COPY --from=build /app/assets ./assets

# The Playwright image ships a non-root `pwuser`. Run as it (least privilege);
# the runner writes only to the OS temp dir, which pwuser can write.
USER pwuser

EXPOSE 3000

# Container-level liveness probe (Node 20+ in the base image has global fetch).
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:'+(process.env.PORT||3000)+'/api/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

# `next start` honours $PORT and binds 0.0.0.0 inside a container. Exec the
# binary directly (not via `npm run`) so it runs as PID 1 and receives SIGTERM
# for a clean shutdown.
CMD ["node_modules/.bin/next", "start"]
