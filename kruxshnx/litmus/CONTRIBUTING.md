# Contributing to Litmus

Thanks for your interest! Litmus is built **one phase at a time**, complete and verified, with no placeholders or fabricated outputs. Please keep that discipline.

## Ground rules

1. **Tests are real.** The three engines drive a real Playwright browser against a real URL. Never fabricate scores or video.
2. **Secrets are server-only.** The Supabase service-role key and any tokens must never reach the client, logs, or responses, and must never be prefixed `NEXT_PUBLIC_`.
3. **RLS is mandatory** on every user-owned table.
4. **TypeScript strict**, no `any` unless justified with a comment.
5. **Carry over the TestForge design system** — no generic AI styling, no gradients-for-decoration.
6. **Anonymous testing must never block** behind auth or the database.
7. Be **honest in the UI** about non-determinism and about checks that have no meaningful video moment.

## Local setup

```bash
npm install
cp .env.example .env.local
npm run dev
```

## Before opening a PR

```bash
npm run lint
npm run typecheck
npm test
npm run build
```

A pre-commit hook runs `eslint --fix` and `prettier --write` on staged files via `lint-staged`.

## Commit style

Conventional, imperative commits (e.g. `feat(performance): add LCP check`). Keep each PR scoped to a single concern.
