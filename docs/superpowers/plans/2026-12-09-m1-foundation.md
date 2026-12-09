# M1 Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A self-hosted stack that starts with `docker compose up` and no `.env` file. A first-run wizard in a Khmer-styled light UI creates the admin, stores every key encrypted in the database, and tests each connection. Admins manage team members and budgets.

**Architecture:**
- Backend: FastAPI with SQLAlchemy 2. Settings live in an `app_settings` table, and secrets are encrypted with a per-install Fernet key that is generated into `/data/instance.key` on first boot.
- Frontend: Next.js (App Router, Tailwind v4) proxies `/api/*` to FastAPI on the same origin, so the browser needs no URL config.
- Docker Compose wires postgres, redis, api, worker, web and a cloudflared quick tunnel, with every infrastructure value inline.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, psycopg 3, cryptography (Fernet), argon2-cffi, itsdangerous, httpx, arq, pytest + respx · Next.js 15, React 19, TypeScript, Tailwind CSS v4, motion, @tabler/icons-react, clsx + tailwind-merge, Vitest, Playwright · Docker, cloudflared.

**Spec:** `docs/superpowers/specs/2026-12-09-tuneflow-design.md` (the approved design). UI reference: the design language of `/home/yannvanneth/orca/khmer-dubber-tauri/frontend`.

**Later plans (one per milestone, written when M1 ships):** M2 runner · M3 Vast + estimator · M4 dataset builder · M5 canvas + autopilot · M6 results/playground · M7 breadth.

## Global Constraints
- **No `.env` file, ever.**
  - Every user-facing setting is stored in the DB and edited in the UI.
  - Env vars may only be *optional dev/test overrides* of fixed defaults, all of them in `apps/api/src/tuneflow_api/core/config.py`: `TUNEFLOW_DATA_DIR` (default `/data`), `TUNEFLOW_DATABASE_URL` (default `postgresql+psycopg://tuneflow:tuneflow@db:5432/tuneflow`), `TUNEFLOW_REDIS_URL` (default `redis://redis:6379/0`), `TUNEFLOW_TUNNEL_METRICS_URL` (default `http://tunnel:2000`).
  - On the web side, the only optional override is `API_INTERNAL_URL` (default `http://api:8000`).
- **Product name is a placeholder.** "TuneFlow" appears in exactly one constant per app: `apps/api/src/tuneflow_api/core/brand.py: PRODUCT_NAME` and `apps/web/lib/brand.ts: PRODUCT_NAME`. A rename touches only those two constants plus package and image names.
- **The API never returns a secret value.** Secret fields serialize as `{"is_set": bool}`. A blank secret on save means "keep the current value".
- **Light mode only.**
  - No `dark:` classes and no theme toggle.
  - Body `bg-neutral-50 text-neutral-900`; cards and inputs `bg-white`; borders `border-neutral-200`.
  - Focus `outline-sky-500`; inputs `focus:ring-4 focus:ring-sky-500/15`.
  - Status colours: running `sky-500`, review `amber-500`, done `emerald-500`, error `red-500`.
- **Khmer brand tokens** (verbatim from the Dubber `app/globals.css`):
  - `--color-brand-50:#fff1f1; --color-brand-100:#ffe0df; --color-brand-300:#fda4a0; --color-brand-400:#f9716a; --color-brand-500:#ef4b42; --color-brand-600:#d42f26; --color-brand-700:#b3261e; --color-brand-900:#6b1712`.
  - Font is Noto Sans Khmer, bundled locally from `public/fonts/` and limited to Khmer Unicode ranges.
  - `html{font-size:15px}`.
  - `html[lang="km"]` puts Khmer first in the font stack with `line-height:1.6`.
- **Khmer motifs:**
  - Logo: "Romduol Flow": a brand-gradient tile with a white mark of three Romduol petals whose tips are dots joined into a small workflow graph (`components/logo.tsx`). Never the letter ក.
  - The Romduol flower appears in welcome, empty-state and wizard-finish screens. Cards stay calm, with no ornaments.
  - Every primary label is English with a Khmer sub-label (`font-khmer text-[11px] text-neutral-500`).
  - The UI language toggles between en and km, and Khmer numerals are shown when km is on.
- **Plain-language copy.**
  - No jargon in default UI text; errors read as fixable sentences.
  - Connection testers return `{"ok": bool, "message": str}`, and the message is shown verbatim.
- **Roles:** `admin` and `member`. Default member monthly budget comes from `defaults.user_monthly_budget_usd` (20).
- **Commits:** only when the user asks (session rule). The commit steps below are prepared commands, held until the user approves.

## Review Focus
1. **Instance key lost but DB kept.** In compose the `/data` volume and the postgres volume are separate. If `instance.key` is regenerated, old ciphertexts can't be decrypted. Expected: no 500 error. Those secrets read as unset (`is_set: false`, `get` → `None`), `status` shows the group unconfigured, and the banner asks the admin to re-enter keys. Test: Task 2 `test_undecryptable_secret_reads_as_unset`.
2. **Member probing admin endpoints.** A member calling `/api/users`, `/api/settings`, `/api/admin/backup-key` or `/api/settings/{g}/test` must get 403, and the web app must redirect members away from `/admin/*`. Tests: Task 3 `test_member_forbidden_admin_endpoints`, Task 7 Playwright `member is redirected from admin`.
3. **Built-in tunnel not ready yet.** Pressing Test before cloudflared has a hostname, or when the metrics endpoint is down, must return the friendly "not running yet" message and never raise. Test: Task 3 `test_public_url_tunnel_not_ready`.
4. **Wizard reloaded midway.** A reload resumes at the first unfinished step (status comes from `/api/setup/status`), never re-creates the admin, and an anonymous visitor after setup is sent to `/login`, not `/setup`. Test: Task 6 Playwright `wizard resumes after reload`.
5. **Khmer missing translation.** A key without a km string falls back to the English text, never to an empty string or the raw key. Test: Task 5 `t() falls back to English`.

---

### Task 1: Repo scaffold + API project ✅ (done, uncommitted)

**Files:**
- Created: `.gitignore`, `apps/api/pyproject.toml` (deps as listed in Tech Stack; `[tool.pytest.ini_options] testpaths=["tests"]`), `apps/api/src/tuneflow_api/__init__.py`

- [x] **Step 1:** `uv sync` in `apps/api` succeeds.
- [ ] **Step 2: Commit** (held): `git add .gitignore apps/api/pyproject.toml apps/api/uv.lock apps/api/src/tuneflow_api/__init__.py && git commit -m "chore: scaffold monorepo and API project"`

### Task 2: Instance keys + encrypted settings store ✅ (done except Review Focus #1)

**Files:**
- Exist: `apps/api/src/tuneflow_api/core/config.py`, `core/instance_key.py`, `db.py`, `models.py`, `settings_service.py`, `main.py`; `apps/api/tests/conftest.py`, `tests/test_instance_key.py`, `tests/test_settings_service.py`
- Create: `apps/api/src/tuneflow_api/core/brand.py`

**Interfaces:**
- Produces:
  - `load_or_create_instance_keys(data_dir: Path) -> InstanceKeys` (`.fernet`, `.session_secret`, `.hmac_key`; file mode 0600)
  - `make_session_factory(url) -> sessionmaker`
  - models `User(id, email, name, password_hash, role, monthly_budget_usd, language)` and `AppSetting(key, value, ciphertext, is_secret)`
  - `SettingsService(db, keys)` with `.get(key)`, `.get_group(name)`, `.set_group(name, values)`, `.status() -> dict[str,bool]`, `.is_configured(name)`, `.setup_completed`, `.mark_setup_completed()`
  - `GROUPS` keys: `public_url, vast, llm, google, huggingface, defaults`
  - `create_app(data_dir=None, database_url=None) -> FastAPI` with `app.state.keys/.session_factory/.data_dir`
  - Test fixtures `app`, `client`, `db`, `data_dir`

- [ ] **Step 1: Write the failing test** in `tests/test_settings_service.py`:
```python
def test_undecryptable_secret_reads_as_unset(svc, db):
    db.add(AppSetting(key="vast.api_key", is_secret=True, ciphertext="gAAAAAB-not-ours"))
    db.commit()
    assert svc.get("vast.api_key") is None
    assert svc.get_group("vast") == {"api_key": {"is_set": False}}
    assert svc.status()["vast"] is False
```
- [ ] **Step 2:** `cd apps/api && uv run pytest tests/test_settings_service.py -q`. Expected: FAIL with `InvalidToken`.
- [ ] **Step 3:** In `SettingsService`, catch `cryptography.fernet.InvalidToken` in one helper, `_decrypt(row) -> str | None`. Use it in both `get` and `get_group`, so `is_set` means "decrypts with this install's key". Add `core/brand.py: PRODUCT_NAME = "TuneFlow"` and use it as the FastAPI title.
- [ ] **Step 4:** `uv run pytest -q`. Expected: all pass (8).
- [ ] **Step 5: Commit** (held): `git commit -m "feat(api): instance keys and encrypted settings store"`

### Task 3: Auth, setup, settings, users & admin API 🟡 (tests written and failing; routers missing)

**Files:**
- Exist: `apps/api/src/tuneflow_api/auth.py`, `schemas.py`, `connection_tests.py`; `tests/test_auth_setup.py`, `tests/test_connection_tests.py`, `tests/__init__.py`
- Create: `apps/api/src/tuneflow_api/routers/{setup.py,auth.py,settings.py,users.py,admin.py}`
- Modify: `apps/api/src/tuneflow_api/main.py`, which includes the routers

**Interfaces:**
- Consumes: Task 2 `SettingsService`, `create_app`, `User`
- Produces the following routes (all JSON; the session is cookie `tf_session`, httponly, SameSite=Lax, 30 days):
  - `GET /api/setup/status` (public) → `{needs_admin: bool, completed: bool, status: {group: bool}}`
  - `POST /api/setup/admin` `UserCreate` → 201 `UserOut`, sets the cookie; 409 if any user exists
  - `POST /api/setup/complete` (admin) → `{completed: true}`
  - `POST /api/auth/login` `LoginIn` → 200 `UserOut` + cookie | 401 · `POST /api/auth/logout` → 204 · `GET /api/auth/me` → `UserOut` | 401
  - `GET /api/settings` (admin) → `{groups: {name: get_group(name)}, status}` · `PUT /api/settings/{group}` (admin) → same shape; unknown group 404, unknown field 400
  - `POST /api/settings/{group}/test` (admin). The body holds candidate values merged over stored ones, and a blank secret uses the stored value. Returns `TestResult`. A group with no tester (`defaults`) returns 404.
  - `GET /api/settings/status` (any signed-in user) → `{group: bool}` (for the banner)
  - `GET /api/users` · `POST /api/users` (201; the budget defaults to `defaults.user_monthly_budget_usd`; a duplicate email is 409) · `PATCH /api/users/{id}` · `DELETE /api/users/{id}` (204; an admin cannot delete themself, which is 400). All are admin only.
  - `GET /api/admin/backup-key` (admin) → the raw bytes of `instance.key`, served as an attachment named `tuneflow-instance.key`
  - `GET /api/public-url` (admin) → `{url: str | null}`, using `connection_tests.resolve_public_url`

- [ ] **Step 1: Add the Review Focus tests.** Add to `tests/test_auth_setup.py`:
```python
def test_member_forbidden_admin_endpoints(client):
    create_admin(client)
    client.post("/api/users", json={"email": "m@example.com", "name": "M", "password": "member pass 1"})
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "m@example.com", "password": "member pass 1"})
    for method, path in [("get", "/api/users"), ("get", "/api/settings"),
                         ("get", "/api/admin/backup-key"), ("post", "/api/settings/vast/test")]:
        assert getattr(client, method)(path).status_code == 403, path

def test_admin_cannot_delete_self(client):
    me = create_admin(client).json()
    assert client.delete(f"/api/users/{me['id']}").status_code == 400
```
Add to `tests/test_connection_tests.py`:
```python
@respx.mock
def test_public_url_tunnel_not_ready(client):
    create_admin(client)
    respx.get("http://tunnel:2000/quicktunnel").mock(side_effect=httpx.ConnectError("down"))
    r = client.post("/api/settings/public_url/test", json={"mode": "tunnel"}).json()
    assert r == {"ok": False, "message": "The built-in tunnel is not running yet. Wait a few seconds and try again."}
```
- [ ] **Step 2:** `cd apps/api && uv run pytest -q`. Expected: the 17 tests in these two files FAIL (404/AttributeError); the Task 2 tests pass.
- [ ] **Step 3:** Implement the routers per the Interfaces block, using `auth.get_db`, `auth.current_user`, `auth.require_admin`, `auth.issue_session` and `connection_tests.TESTERS`. Raise `UnknownSettingError` as 400 (unknown field) or 404 (unknown group). Settle the test-endpoint merge with `{**stored_plain_values, **{k: v for k, v in body.items() if v not in ("", None)}}`, where stored secrets come decrypted from `SettingsService.get`.
- [ ] **Step 4:** `uv run pytest -q`. Expected: all pass (≈26).
- [ ] **Step 5:** `uv run ruff check src tests`. Expected: no errors.
- [ ] **Step 6: Commit** (held): `git commit -m "feat(api): auth, setup wizard, settings and users endpoints"`

### Task 4: JobSpec schema + codegen

**Files:**
- Create: `packages/jobspec/jobspec.schema.json`, `packages/jobspec/examples/qlora-sft.json`, `scripts/gen-jobspec.sh`
- Generated (checked in): `apps/api/src/tuneflow_api/jobspec.py`, `apps/web/lib/jobspec.ts`
- Test: `apps/api/tests/test_jobspec.py`

**Interfaces:**
- Produces the Pydantic model `JobSpec` with sub-models matching spec section "JobSpec":
  - `engine: Literal["unsloth","axolotl"]`
  - `model {base, chat_template, load_in_4bit, max_seq_len}`
  - `data {url, format, eval_split}`
  - `method {type: full|lora|qlora|dora, objective: sft|dpo|orpo|kto|simpo|grpo|cpt, lora {r, alpha, dropout, target_modules}}`
  - `train {epochs, lr, batch_size, grad_accum, packing, scheduler, warmup_ratio, seed, save_every_steps}`
  - `post {eval, compare_questions_url, merge, gguf: list[str]}`
  - `outputs: list[{type: hf_hub|gdrive|s3, ...}]`
  - `checkpoint_target`, `callback {url, token_env}`, `run_id`, `spec_version: Literal[1]`
- It also produces the TS type `JobSpec`, which M2 and M3 consume.

- [ ] **Step 1: Write the failing test** `tests/test_jobspec.py`:
```python
def test_example_validates():
    spec = JobSpec.model_validate_json(Path(EXAMPLES / "qlora-sft.json").read_text())
    assert spec.method.type == "qlora" and spec.method.objective == "sft"

def test_rejects_unknown_method():
    data = json.loads((EXAMPLES / "qlora-sft.json").read_text()); data["method"]["type"] = "magic"
    with pytest.raises(ValidationError): JobSpec.model_validate(data)

def test_generated_code_is_fresh():
    assert subprocess.run(["bash", str(ROOT / "scripts/gen-jobspec.sh"), "--check"]).returncode == 0
```
- [ ] **Step 2:** `uv run pytest tests/test_jobspec.py -q`. Expected: FAIL (ImportError).
- [ ] **Step 3:** Write the schema (JSON Schema draft 2020-12, `additionalProperties: false` on every object) and the example. In `gen-jobspec.sh`, run `uvx datamodel-code-generator --input-file-type jsonschema --output-model-type pydantic_v2.BaseModel` → `jobspec.py`, and `npx json-schema-to-typescript` → `jobspec.ts`. With `--check`, it generates to a temp directory and `diff`s against the checked-in files.
- [ ] **Step 4:** Run `bash scripts/gen-jobspec.sh && uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit** (held): `git commit -m "feat: JobSpec contract with Python and TS codegen"`

### Task 5: Web scaffold + Khmer light design system

**Files:**
- Create: `apps/web/` with Next.js 15 (App Router, TS, `src`-less) and Tailwind v4 via `@tailwindcss/postcss`
- `apps/web/next.config.ts`: `output: "standalone"`; rewrite `/api/:path*` → `${process.env.API_INTERNAL_URL ?? "http://api:8000"}/api/:path*`
- `apps/web/app/globals.css`: copy the Dubber `@import`, `@font-face`, `@theme` (fonts, brand tokens, `shimmer` and `slide` keyframes) and base layer. **Remove every `dark:` variant.** Keep the hidden scrollbars, `accent-color` and `html[lang="km"]` rules.
- `apps/web/public/fonts/NotoSansKhmer-{Regular,Bold}.ttf` and `OFL.txt`, copied from Dubber
- `apps/web/components/romduol.tsx`: copied verbatim (`Romduol`, `RomduolSprig`, `RomduolCorner`)
- `apps/web/components/kit.tsx`: adapted from Dubber `kit.tsx`. Keep `Button` (primary/secondary/ghost/danger; sm/md/lg), `IconButton`, `Input`, `Select`, `Card` (with the GlowingEffect wrapper), `Badge`, `Switch`, `Progress`, `Toast`, `EmptyState`, `Field` (English label + optional Khmer `km` sub-label + hint + error). Strip `dark:` classes and Dubber-only imports.
- `apps/web/components/ui/glowing-effect.tsx` and `ui/sidebar.tsx`: copied from Dubber, with `dark:` removed
- `apps/web/lib/cn.ts`, `lib/brand.ts` (`PRODUCT_NAME`, `PRODUCT_NAME_KM = "បង្វឹក AI"`), `lib/i18n.tsx`, `lib/api.ts`
- Tests: `apps/web/tests/unit/i18n.test.tsx`, `kit.test.tsx` (Vitest + @testing-library/react, jsdom)

**Interfaces:**
- Produces:
  - `I18nProvider`, `useI18n() -> { lang: "en"|"km", setLang, t(en: string): string, num(n: number|string): string }`. Translations are keyed by the English string, in `lib/i18n/km.ts`, and `setLang` writes `document.documentElement.lang`.
  - `api<T>(path, init?) -> Promise<T>`, which throws `ApiError {status, message}` and uses the response's `detail` as the message.
  - All kit components listed above.

- [ ] **Step 1: Write failing tests:**
```tsx
// i18n.test.tsx
it("t() falls back to English", () => { /* render inside provider lang="km"; expect t("Untranslated thing") === "Untranslated thing" */ });
it("t() translates known keys", () => { /* t("Settings") === "ការកំណត់" */ });
it("num() uses Khmer digits in km", () => { /* num(2026) === "២០២៦"; in en === "2026" */ });
// kit.test.tsx
it("Field shows English label and Khmer sub-label", () => { /* render <Field label="API key" km="សោ API">; both texts present */ });
it("Button primary uses brand-600", () => { /* className contains "bg-brand-600" */ });
```
- [ ] **Step 2:** `cd apps/web && npm test`. Expected: FAIL (modules missing).
- [ ] **Step 3:** Implement the files listed above. Add the scripts `"test": "vitest run"`, `"dev": "API_INTERNAL_URL=http://localhost:8000 next dev"`, `"build"` and `"typecheck"`.
- [ ] **Step 4:** Run `npm test && npm run typecheck && npm run build`. Expected: all pass, and `grep -r "dark:" apps/web/app apps/web/components` finds nothing.
- [ ] **Step 5: Commit** (held): `git commit -m "feat(web): Next.js scaffold with Khmer light design system"`

### Task 6: Login + first-run Setup Wizard

**Files:**
- Create: `apps/web/middleware.ts`, `app/login/page.tsx`, `app/setup/page.tsx`, `app/setup/steps/{admin,public-url,vast,llm,google,huggingface,defaults,done}.tsx`, `components/test-button.tsx`, `lib/i18n/km.ts` (wizard strings)
- Test: `apps/web/tests/e2e/setup.spec.ts` (Playwright; `webServer` starts `uv run uvicorn tuneflow_api.main:app --port 8000` with `TUNEFLOW_DATA_DIR`/`TUNEFLOW_DATABASE_URL` pointing at a temp SQLite file, plus `npm run dev`). External calls (Vast, LLM) are intercepted with `page.route` on `/api/settings/*/test`.

**Interfaces:**
- Consumes: the Task 3 routes; the Task 5 kit and `useI18n`, `api`
- Wizard behaviour:
  - The left rail lists the 7 steps with bilingual names, the Romduol Flow logo at the top and the current step highlighted.
  - The step order is admin → public address → Vast.ai → AI provider → Google Drive (skippable) → Hugging Face (skippable) → defaults → done.
  - Each step has its fields, a **Test** button (`TestButton` shows a spinner, then a green or red message from `TestResult.message`), a **Save & continue** button, and **Skip** on optional steps.
  - The Google step shows the redirect URI `${location.origin}/api/integrations/google/callback` with a Copy button and a 5-step numbered guide.
  - The done step shows `RomduolSprig`, "Your team space is ready" with the Khmer "រួចរាល់ហើយ!", and calls `POST /api/setup/complete`.
  - Routing on load:
    - `needs_admin` → the admin step
    - not completed → the first step whose group is false in `status` (or defaults)
    - completed → `/`
- `middleware.ts` has no auth logic. Pages call `/api/auth/me` and `/api/setup/status` client-side and redirect.

- [ ] **Step 1: Write failing Playwright tests:** `fresh install walks wizard to done` (fills admin, chooses custom URL, pastes keys, mocks the test responses ok, skips Google/HF, finishes, and lands on `/` with the admin's name visible) · `wizard resumes after reload` (reload after the Vast step and expect the AI provider step heading; `POST /api/setup/admin` is not called twice) · `after setup anonymous user goes to /login` · `login with wrong password shows friendly error`.
- [ ] **Step 2:** `npx playwright test tests/e2e/setup.spec.ts`. Expected: FAIL.
- [ ] **Step 3:** Implement the pages per the Interfaces block, using kit components only, light mode, and every label bilingual.
- [ ] **Step 4:** Run `npx playwright test tests/e2e/setup.spec.ts && npm test && npm run typecheck`. Expected: all pass.
- [ ] **Step 5: Commit** (held): `git commit -m "feat(web): login and first-run setup wizard"`

### Task 7: App shell, Admin Settings, Team, missing-settings banner

**Files:**
- Create:
  - `apps/web/app/(app)/layout.tsx`: the Dubber-style sidebar with the Romduol Flow logo (`<Logo/>`), `PRODUCT_NAME` + Khmer sub-label, nav (Projects · Runs · Admin → Settings, Team for admins only), the en/ខ្មែរ toggle, and the user menu with Sign out
  - `app/(app)/page.tsx`: home placeholder with `EmptyState` + Romduol, "Your first AI project starts here", to be wired up in M5
  - `app/(app)/admin/settings/page.tsx`: one Card per group, reusing the wizard step components in "edit" mode; "Download backup key" with a warning
  - `app/(app)/admin/team/page.tsx`: member table (name, email, role, monthly budget) with Add member, Edit budget/role and Remove
  - `components/settings-banner.tsx`
- Test: `apps/web/tests/e2e/admin.spec.ts`

**Interfaces:**
- Consumes the Task 3 routes. The banner reads `GET /api/settings/status` and shows an amber notice when `vast` or `llm` is false: "Connect Vast.ai to start training" / "Connect an AI provider to create training examples". Admins get a link to Settings; members see "Ask your admin".

- [ ] **Step 1: Write failing Playwright tests:**
  - `admin adds member with default budget 20`
  - `member is redirected from admin` (a member visiting `/admin/settings` lands on `/` and does not see the Admin nav)
  - `banner shows when Vast key missing and disappears after saving`
  - `switching to ខ្មែរ shows Khmer nav labels and html lang=km`
- [ ] **Step 2:** `npx playwright test tests/e2e/admin.spec.ts`. Expected: FAIL.
- [ ] **Step 3:** Implement per the Files and Interfaces blocks.
- [ ] **Step 4:** Run `npx playwright test && npm test && npm run typecheck && npm run build`. Expected: all pass.
- [ ] **Step 5: Commit** (held): `git commit -m "feat(web): app shell, admin settings, team and setup banner"`

### Task 8: Docker images + compose with zero env config

**Files:**
- Create:
  - `docker/api.Dockerfile`: python:3.12-slim + uv; runs `uvicorn tuneflow_api.main:app --host 0.0.0.0 --port 8000`; `VOLUME /data`
  - `docker/web.Dockerfile`: node 22 multi-stage, Next standalone, port 3000
  - `apps/api/src/tuneflow_api/worker.py`: arq `WorkerSettings` with a `heartbeat` cron task that logs, and `redis_settings` from `config.DEFAULT_REDIS_URL`
  - `docker-compose.yml`, with these services:
    - `db`: postgres:17, user/password/db `tuneflow`, volume `pgdata`, healthcheck
    - `redis`: redis:7
    - `api`: depends on a healthy db; volume `tfdata:/data`
    - `worker`: same image, `arq tuneflow_api.worker.WorkerSettings`
    - `web`: port `3000:3000`
    - `tunnel`: `cloudflare/cloudflared:latest`, `tunnel --no-autoupdate --metrics 0.0.0.0:2000 --url http://api:8000`

    No `env_file:` and no `${VAR}` interpolation anywhere.
  - `scripts/smoke-compose.sh`
- Test: `scripts/smoke-compose.sh`

**Interfaces:**
- Consumes: Task 2 defaults (DB URL and `/data` match the compose service names); Task 5 `next.config.ts` rewrite to `api:8000`

- [ ] **Step 1: Write the failing smoke script.** It runs `docker compose up -d --build` and waits up to 120 s for `curl -fsS localhost:3000/api/setup/status` to return `"needs_admin":true`. It then asserts these are empty: `docker compose config | grep -E 'env_file|\$\{'` and `ls -a | grep -x .env`. It then checks that `curl -fsS localhost:3000/api/setup/status` is still OK after `docker compose restart api`, and runs `docker compose down` on exit (volumes kept).
- [ ] **Step 2:** `bash scripts/smoke-compose.sh`. Expected: FAIL (no compose file).
- [ ] **Step 3:** Write the Dockerfiles, compose file and worker per the Files block.
- [ ] **Step 4:** `bash scripts/smoke-compose.sh`. Expected: it prints `SMOKE OK` and exits 0.
- [ ] **Step 5:** Manual check: open http://localhost:3000. The wizard appears. Finish it, restart the stack, and confirm the settings persist. On the public-address step, Test with "built-in tunnel" reports a `trycloudflare.com` URL as reachable.
- [ ] **Step 6: Commit** (held): `git commit -m "feat: docker compose stack with no env file"`

### Task 9: All-in-one image

**Files:**
- Create: `docker/allinone.Dockerfile` (based on python:3.12-slim). It contains postgres 17, redis, node 22, cloudflared, the api and web build outputs, and s6-overlay v3 services `postgres`, `redis`, `api`, `worker`, `web` and `tunnel`. Postgres data lives in `/data/pg`, so the single `/data` volume holds the DB and `instance.key` together, which also removes Review Focus #1 for this mode. Also create `docker/s6/*/run` and `scripts/smoke-allinone.sh`.
- Test: `scripts/smoke-allinone.sh`

**Interfaces:**
- Consumes: the same images and code as Task 8. Inside this container the hostnames `db`, `redis`, `api` and `tunnel` resolve to `127.0.0.1` through `/etc/hosts` entries added at startup (s6 `cont-init`). No config overrides are needed.

- [ ] **Step 1: Write the failing smoke script.** It runs `docker build -f docker/allinone.Dockerfile -t tuneflow:dev .` then `docker run -d --name tf-smoke -p 3300:3000 -v tf-smoke-data:/data tuneflow:dev`. It waits up to 180 s for `localhost:3300/api/setup/status` to return `needs_admin:true`, creates an admin through `POST /api/setup/admin`, restarts the container, and asserts that `needs_admin` is now `false`. It cleans up the container and volume on exit.
- [ ] **Step 2:** `bash scripts/smoke-allinone.sh`. Expected: FAIL.
- [ ] **Step 3:** Implement per the Files and Interfaces blocks.
- [ ] **Step 4:** `bash scripts/smoke-allinone.sh`. Expected: `SMOKE OK`.
- [ ] **Step 5: Commit** (held): `git commit -m "feat: all-in-one single-container image"`

---

## Done when
- `cd apps/api && uv run pytest -q`: all green.
- `cd apps/web && npm test && npm run typecheck && npx playwright test`: all green.
- `bash scripts/smoke-compose.sh` and `bash scripts/smoke-allinone.sh` print `SMOKE OK`.
- `grep -rn "dark:" apps/web/app apps/web/components` and `find . -name ".env*" -not -path "*/node_modules/*"` are both empty.
