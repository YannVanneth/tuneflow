# TuneFlow (working name — final name TBD)

No-code, n8n-style platform for **non-technical people** to fine-tune LLMs on rented Vast.ai GPUs,
then compare/chat with the result and save weights to Google Drive / Hugging Face / S3 / GGUF.

- Design spec (source of truth): `docs/superpowers/specs/2026-12-09-tuneflow-design.md`
- Current implementation plan: `docs/superpowers/plans/2026-12-09-m1-foundation.md` (M1 Foundation; M2–M7 get their own plans)

## Layout
- `apps/api/` — FastAPI control plane (Python 3.12, uv, SQLAlchemy 2, src layout `src/tuneflow_api/`)
- `apps/web/` — Next.js + TypeScript + Tailwind v4 UI (proxies `/api/*` to the API, same origin)
- `runner/` — `tuneflow-runner` package that runs on the rented GPU (M2)
- `packages/jobspec/` — JSON Schema contract API ↔ runner; Python + TS types are generated (`scripts/gen-jobspec.sh`), never hand-edited
- `docker/`, `docker-compose.yml` — stack: db, redis, api, worker, web, tunnel (cloudflared)

## Commands
- API tests: `cd apps/api && uv run pytest -q` · lint: `uv run ruff check src tests`
- API dev server: `cd apps/api && TUNEFLOW_DATA_DIR=./data TUNEFLOW_DATABASE_URL=sqlite:///./data/dev.db uv run uvicorn tuneflow_api.main:app --reload`
- Web (Bun is the package manager; never use npm/yarn/pnpm or commit their lockfiles): `cd apps/web && bun install` · `bun run dev` · `bun run test` (Vitest; NOT `bun test`, which is Bun's own runner) · `bun run typecheck` · `bun run build` · `bunx playwright test`
- Full stack: `docker compose up --build` → http://localhost:3000 (first run opens `/setup`)

## Hard rules
1. **No `.env` file, ever.** Every user-facing setting lives in the DB (`app_settings`) and is edited in the UI
   (setup wizard / Admin → Settings). Env vars are allowed only as optional dev/test overrides of fixed defaults in
   `apps/api/src/tuneflow_api/core/config.py` (and `API_INTERNAL_URL` in `apps/web/next.config.ts`).
   docker-compose must have no `env_file:` and no `${VAR}` interpolation.
2. **Secrets never leave the API.** Secret fields serialize as `{"is_set": bool}`; blank secret on save = keep current;
   stored only as Fernet ciphertext keyed by `/data/instance.key` (auto-generated, mode 0600).
3. **Audience is non-technical.** Default UI text has no ML jargon (no "LoRA", "epochs", "learning rate" — those live
   under "Advanced settings"). Errors are plain, fixable sentences. Money is shown in dollars before anything spends it.
4. **UI = Khmer vibe, light mode only.** Follow the `khmer-ui` skill (`.claude/skills/khmer-ui/SKILL.md`). No `dark:` classes.
   The app toggles en/ខ្មែរ. English mode shows no Khmer text (except the ខ្មែរ toggle itself); Khmer sub-labels
   use `<KmSub>` (`components/kit.tsx`), which renders only in Khmer mode.
5. **Product name is a placeholder.** Use `PRODUCT_NAME` (`apps/api/src/tuneflow_api/core/brand.py`, `apps/web/lib/brand.ts`)
   instead of hard-coding "TuneFlow" in UI copy.
6. **Cost safety.** Any code that rents GPUs must guarantee teardown (finally + heartbeat timeout + orphan sweep) and
   respect per-run and per-user spend caps. Never rent real GPUs in tests — mock Vast.ai (respx / fake server).

## Conventions
- TDD: write the failing test first, watch it fail, then implement (pytest + respx for the API; Vitest + Playwright for web).
- Connection "Test" buttons return `{"ok": bool, "message": str}`; the message is shown to users verbatim — write it for a non-technical reader.
- Roles: `admin` | `member`. Admin-only routes use `Depends(require_admin)`.
- Branch names: `<type>/<what-it-does-in-plain-words>` in kebab-case, never work directly on `main`. Types match commit types: `feat/`, `fix/`, `docs/`, `refactor/`, `perf/`, `test/`, `build/`, `ci/`, `chore/`. Examples: `feat/setup-wizard-and-admin-pages`, `fix/login-error-message`, `chore/update-dependencies`.

## Commit messages (open-source project — always follow)
Use [Conventional Commits 1.0](https://www.conventionalcommits.org/):
```
<type>(<scope>): <summary in imperative mood, lower case, no period, ≤ 72 chars>

<optional body: what and why, wrapped at 72 cols>

<optional footers, e.g. BREAKING CHANGE: ..., Refs: #12, Co-Authored-By: ...>
```
- types: `feat` `fix` `docs` `style` `refactor` `perf` `test` `build` `ci` `chore` `revert`
- scopes: `api` `web` `runner` `jobspec` `docker` `docs` `deps` (omit when it spans many)
- one logical change per commit; breaking changes use `!` after the scope and a `BREAKING CHANGE:` footer
- English only; no personal paths, emails, secrets or internal notes in messages or committed files
