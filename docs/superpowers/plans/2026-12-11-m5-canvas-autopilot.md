# M5 Canvas + Autopilot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement your task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** People start a project by answering "What do you want your AI to do?". They then see an n8n-style canvas of friendly steps (Your training data → Choose a brain → Teach → GPU & budget → Check quality → Save), with every choice set to Auto. Autopilot fills in the model, method and settings and explains each choice on its step. A cost bar shows the price and time, and one **Start training ($0.80)** button starts it.

**Architecture:**
- `autopilot.decide()` is a deterministic rules engine. It is used by the estimate, by run start, and by the canvas check, so the price people see matches what runs.
- A project is a `workflows` row holding a graph. The server turns the graph into `RunChoices` (the same shape the M3 form sends), checks it, prices it, and starts it through the existing run path.
- Autopilot's decision is stored per run (`run_settings`), and the run's whole lifecycle uses that stored decision.
- The canvas is `@xyflow/react`, already added to `apps/web`.

**Tech Stack:** FastAPI, SQLAlchemy 2, pydantic v2 · Next.js 15, React 19, Tailwind v4, @xyflow/react · Bun.

**Spec:** `docs/superpowers/specs/2026-12-09-tuneflow-design.md`, sections "Non-technical UX principles", "Node catalog", "Autopilot" and "Budget-friendly mechanics".

## Global Constraints
- **The contracts are fixed** (on `main`):
  - API: `autopilot/__init__.py` (types plus the reference `decide`), `runs/schemas.py` (`RunChoices`, `EstimateRequest`, `Estimate.decision`, `NewRun`), `workflows/schemas.py`, `workflows/registry.py` (node types and templates), and the models `Workflow`, `WorkflowRun`, `RunSettings`.
  - Web: `lib/workflow-types.ts`, `lib/runs-types.ts`, `components/canvas/workflow-editor.tsx` (its props), `tests/fixtures/workflows.ts` and `workflow-registry.json`.
  - Translation files: `lib/i18n/km-canvas.ts`, `km-projects.ts` and `km-autopilot.ts`.
  - Report any change you need as a Ruling, or as a blocker if it breaks the contract.
- **No ML jargon on the simple surface.** "LoRA", "epochs", "learning rate", "tokens", "quant", "SFT" and "DPO" may appear only under "Advanced settings" and "Show technical details". `test_registry_is_complete_and_plain` guards the registry.
- **Autopilot is deterministic:** the same input and the same `fits` answers give the same Decision. Every Auto choice gets exactly one plain sentence. The chosen `model_id` is always a catalog id, never `"auto"`.
- **Price first:**
  - Nothing rents a GPU until the person presses a button that shows the dollar amount.
  - Start sends `seen_usd_high`. If the price has risen more than 5% since then, the server answers 409 with a plain message.
  - The cap is the compute step's max spend, or the team limit when Auto, and it is never above the team limit or the monthly budget left.
- **M3 compatibility:** the simple form at `/runs/new` and `POST /api/runs` with the old body shape keep working (the new fields all have defaults). Every existing test must stay green.
- **No new dependencies** beyond `@xyflow/react`. New tables only (no new columns on old tables); there are no Alembic migrations yet.
- **UI:** follow the khmer-ui skill and use `components/kit.tsx`; light mode only; English mode shows no Khmer (use `<KmSub>`); translate every new string in your own km-*.ts file; money is always in dollars.
- **Commits:** Conventional Commits, branches named `<type>/<plain-words>`, no AI co-author lines. Use Bun for the web app; never npm.

## API
| Method & path | Body → response | Owner |
|---|---|---|
| `GET /api/node-types` | → `NodeType[]` (`registry.NODE_TYPES`) | Task 3 |
| `GET /api/templates` | → `Template[]` | Task 3 |
| `POST /api/workflows` | `NewWorkflow` → `WorkflowOut`; the graph is a copy of the template's graph | Task 3 |
| `GET /api/workflows` | → `WorkflowSummary[]`, newest first; members see their own, admins see all | Task 3 |
| `GET /api/workflows/{id}` | → `WorkflowOut` | Task 3 |
| `PUT /api/workflows/{id}` | `WorkflowUpdate` → `WorkflowOut`; the graph is validated against the registry (unknown type or config key → 422 with a plain message) | Task 3 |
| `DELETE /api/workflows/{id}` | → 204; its runs are kept | Task 3 |
| `POST /api/workflows/{id}/check` | `CheckRequest` → `CheckResult` | Task 3 |
| `POST /api/workflows/{id}/start` | `StartRequest` → `RunSummary`; stores a `WorkflowRun` snapshot | Task 3 |
| `POST /api/runs/estimate` (existing) | `EstimateRequest`, which now also accepts `model_id="auto"`, style, speed, advanced and `max_spend_usd` → `Estimate` with `decision` | Task 2 |
| `POST /api/runs` (existing) | `NewRun`, extended the same way; stores `RunSettings` | Task 2 |

## Review Focus
1. **The price shown is the price run.** The canvas check, the estimate and the run start all call `decide()` with the same inputs, and the lifecycle uses the stored decision, not a new one. Offer prices can change between check and start, and the 409 re-confirm covers that. Test (Task 2): `test_run_uses_stored_decision_not_a_new_one`. Test (Task 3): `test_start_refuses_when_price_rose`.
2. **Budget step-down never loops and never exceeds the cap.**
   - Autopilot steps down in this order: smaller model, then shorter sequence length, then fewer passes. It stops at the first fit.
   - If nothing fits, it returns the cheapest decision and the check reports `over_budget` with a fix.
   - A model the person picked themselves is never swapped silently. It is offered as a fix instead.

   Test (Task 2): `test_step_down_order_and_respects_user_choice`.
3. **A graph from the client is untrusted.** Check unknown node types, extra config keys, wrong value types, 1,000 nodes, a dataset id that belongs to another person, an HF repo when no HF token is saved, and a `max_spend_usd` above the team limit. Each must give a plain problem or a 422, never a 500, and never start a run. Tests (Task 3): `test_graph_validation_rejects_untrusted_input`, `test_cannot_use_another_members_dataset`.
4. **Starting twice** (a double-click, or two tabs) must not rent two GPUs for one confirmation. Make the start idempotent per graph version for about 10 seconds, or refuse while a run from this project is still starting. Test (Task 3): `test_double_start_creates_one_run`.
5. **The canvas stays usable when the check fails** (network error or 500): editing and saving still work, and the cost bar says "Couldn't check the price right now" with a retry. Unsaved edits are never lost on navigation (debounced autosave plus a flush on leave). Tests: Task 5, `check failure keeps editing and shows retry`; Task 4, `editing works without a check result`.

---

### Task 1: Contracts (coordinator) — done on `main`

### Task 2: Autopilot rules + using them everywhere (worker A, `feat/autopilot-picks-settings`)
**Files:**
- `autopilot/__init__.py`: replace the body of `decide()` and add helpers in `autopilot/rules.py`. Keep the types.
- `autopilot/stats.py`: `dataset_stats(path, format) -> DataStats`, which computes the p95 example length and the non-Latin share. Cache it on the dataset if you need to, using a new table if it must persist.
- Wire `decide()` into `estimator/__init__.py`, `estimator/estimate.py`, `estimator/service.py` (`estimate_for`) (`training_plan`, `required_vram_gb`, `rank_offers` and `offer_query` take the Decision: method, sequence length, epochs and speed), `runs/create.py` (`create_run_for`: resolve "auto", store `RunSettings`), `runs/lifecycle.py` and `runs/jobspec_compiler.py` (method type, lr, rank, epochs, objective, `gguf_quant`, compare on/off).
- `apps/web/lib/i18n/km-autopilot.ts`: Khmer for every explanation template. Extend the existing server-strings mechanism (`tests/test_server_strings.py` and the fixture) so every Autopilot sentence template is listed and has Khmer.
- Tests: `tests/test_autopilot_*.py`.

**Rules (golden-test each):**
- **Model (Auto):**
  - Fewer than 2,000 examples, or a budget under $3 → the 3B model ("Small & cheap").
  - A non-Latin share of 20% or more → the multilingual 7B model (Qwen).
  - 14B only when the template or effort calls for it ("thorough" with 5,000 or more examples) and the budget fits.
  - Explain each choice in a sentence.
- **Method:** `qlora` by default. Use `lora` only when the person chose it in advanced settings, or when the model is 3B or smaller with "thorough" effort and the budget fits. Explain the choice.
- **Settings:**
  - Epochs: Quick 1, Standard 3 when there are fewer than 2,000 examples and 1 otherwise, Thorough 3.
  - `max_seq_len`: p95 example tokens rounded up to 512, 1024, 2048, 4096 or 8192, at least 1024; 2048 when unknown.
  - `lora_r`: Quick 8, Standard 16, Thorough 32.
  - `lr`: 2e-4 for QLoRA, 1e-4 for LoRA.
  - `batch_size × grad_accum` gives an effective batch of 8; `batch_size` 1 when `seq ≥ 4096`.
- **Objective:** "preference" style or preference data → `dpo`. Preference style with non-preference data → keep `sft` and add a plain sentence; the canvas check shows a problem for it (Task 3).
- **Overrides:** every non-null advanced value is used as given, gets no explanation, and is never stepped down.
- **Budget fit:** when `fits` is given and the first decision doesn't fit, step down in the order smaller model (only when the model is Auto), then shorter sequence (not below the p95), then fewer epochs (not below 1). Add one `stepped_down` sentence per change. Never step down an overridden value.
- **Speed:**
  - The ranking key for offers is total cost for "cheapest", hours for "fastest", and cost × hours^0.5 for "balanced".
  - It belongs in `rank_offers`.
  - Explain the chosen GPU in the estimate.

**Named tests:**
- `test_golden_decisions` (at least 8 cases across data size, budget, goal, language and effort)
- `test_overrides_are_kept_without_explanation`
- `test_step_down_order_and_respects_user_choice`
- `test_preference_style_without_pairs_explains`
- `test_estimate_auto_returns_decision`
- `test_run_uses_stored_decision_not_a_new_one`
- `test_jobspec_uses_decision_settings`
- `test_old_newrun_shape_still_works`
- `test_every_autopilot_sentence_has_khmer`

### Task 3: Projects API — registry, templates, saving, checking, starting (worker B, `feat/save-check-and-start-projects`)
**Files:**
- `routers/workflows.py` (registered in `main.py`; also add its routes to `SIGNED_IN` in `tests/test_review_fixes.py`)
- `workflows/{validate.py,compile.py,check.py}`
- `tests/test_workflows_*.py`

**Interfaces:**
- **Consumes** the contracts. It prices a graph with `estimator/service.py: estimate_for(db, user, settings, vast, body: EstimateRequest) -> Estimate` (raises `EstimateRefused(message)`), which is already on `main`.
- **Start** calls `runs/create.py: create_run_for(db, user, settings, enqueue, body: NewRun) -> Run` (raises `RunRefused(status, message)`), the same function `POST /api/runs` uses. Task 2 changes what happens inside these two functions (Autopilot, `RunSettings`); Task 3 only calls them.

**Behaviour:**
- **compile:** `compile_graph(graph) -> tuple[RunChoices | None, list[Problem]]`.
  - Find exactly one node of each required type: a missing one gives `missing_step` with an `add_node` fix; a duplicate gives `duplicate_step`.
  - Any node with no edge to the rest gives `not_connected`, with a plain message and no fix.
  - Config is validated against `NodeField`: options, min/max, types. A null or missing value means Auto.
  - The `data` node with no `dataset_id` gives `needs_value`.
  - `save_hf` → `hf_repo` must match `owner/name`; with no HF token in Settings it gives `not_ready` ("Ask your admin to add a Hugging Face token in Settings").
  - `save_gguf` → `gguf_quant`; `check` → `compare`.
- **check:**
  - Without blocking problems, it prices the graph (estimate with `decision`) and fills `nodes[node_id]` with a summary and the Autopilot explanations for that step (brain, teach, compute).
  - A price above the cap gives `over_budget` with a fix (a smaller brain or quicker effort, as `set_config`).
  - No Vast key gives `not_ready` "Connect Vast.ai in Settings to see prices", and no estimate.
- **start:**
  - Recheck the graph, and refuse with 409 if it has problems.
  - Refuse with 409 if `usd_high` > `seen_usd_high × 1.05` ("The price went up to $X. Check it and press Start again.").
  - Then `create_run_for`, store a `WorkflowRun`, and return a `RunSummary`.
  - A double start within 10 s returns the same run (Review Focus 4).

**Named tests:**
- Review Focus 3 and 4
- `test_start_refuses_when_price_rose`
- `test_templates_compile_to_valid_choices` (each template, once a dataset is filled in)
- `test_check_reports_missing_step_with_add_fix`
- `test_check_over_budget_offers_fix`
- `test_check_without_vast_says_not_ready`
- `test_put_rejects_unknown_node_type`
- `test_member_sees_only_own_projects`
- `test_delete_project_keeps_runs`

### Task 4: Canvas editor (worker C, `feat/draw-projects-on-a-canvas`)
**Files:**
- `apps/web/components/canvas/*`: replace the stub body of `workflow-editor.tsx` and keep its props; add `step-node.tsx`, `inspector.tsx`, `field-input.tsx`, `palette.tsx` and `problem-list.tsx`.
- `lib/i18n/km-canvas.ts`
- Tests: `tests/unit/canvas-*.test.tsx`, plus a test-only page if you need one for e2e (`app/(app)/dev/canvas/page.tsx` is NOT allowed; use Vitest + RTL with an xyflow test setup such as a ResizeObserver mock instead of Playwright).

**Behaviour:**
- **Canvas:** an `@xyflow/react` canvas, light mode only, in the blueprint style: a dot grid, brand edges, and the Romduol palette.
- **Each step** is a card: icon, label, the check's summary chip ("Auto: Small & cheap"), and a small badge for each problem. Steps can be dragged, connected and deleted (Delete key or a menu).
- **Palette** ("Add a step"): grouped by category, from `nodeTypes`. Types already at `max_count` are disabled, with a plain reason. A new step is placed after the last step and connected to it.
- **Inspector** (right panel, on the selected step):
  - The simple fields first, rendered by `kind`:
    - `slider`: options as stops.
    - `select`: cards or a dropdown.
    - `toggle`.
    - `money`: a $ input.
    - `model`: "Auto" plus model cards (`GET /api/models`, or passed in).
    - `dataset`: a picker from `GET /api/datasets`, with an "Upload a file" link to the existing dataset upload and "Make one from my documents" → `/data/new`.
  - Then a collapsed "Advanced settings" panel.
  - Every field that allows Auto has an "Auto" choice that stores null, and shows the Autopilot explanation as "Auto chose: …".
- **Problems:** shown on the step and in a list. "Fix it for me" applies `fix.set_config` (merged into that node's config) or `fix.add_node`, then calls `onChange`.
- **Keyboard and accessibility:** the canvas is keyboard reachable, steps are focusable, and the inspector has labelled inputs.
- **Narrow screens** (under 768 px): switch to a vertical list of step cards that is still editable through the inspector.

**Named tests:**
- `steps show summary chip and problem badge`
- `inspector shows simple fields and hides advanced until opened`
- `auto choice stores null and shows explanation`
- `fix it for me merges config`
- `add step from palette connects after last`
- `editing works without a check result`
- `no jargon outside advanced` (render every node type's simple fields and assert that the jargon regex does not match)

### Task 5: Projects pages — goal picker, project page, cost bar, Start (worker D, `feat/start-a-project-from-a-goal`)
**Files:**
- `apps/web/app/(app)/projects/page.tsx` (the list)
- `apps/web/app/(app)/projects/new/page.tsx`
- `apps/web/app/(app)/projects/[id]/page.tsx`
- `components/projects/*` (`goal-picker.tsx`, `cost-bar.tsx`, `start-dialog.tsx`, `project-header.tsx`)
- A "Projects" sidebar item (`components/app-sidebar.tsx`); make the home hero's main button "Start a new project" → `/projects/new`, and keep a smaller link to the simple form.
- `lib/i18n/km-projects.ts`
- Tests: `tests/unit/projects-*.test.tsx`, `tests/e2e/projects.spec.ts` (route mocks using `tests/fixtures/workflows.ts`)

**Behaviour:**
- **New project:**
  - The heading is "What do you want your AI to do?".
  - It shows the five template cards from `GET /api/templates`, with icon, label and hint, plus a name field prefilled from the card's label.
  - Create → `POST /api/workflows` → `/projects/<id>`.
- **Project page:**
  - **Header:** an editable name and a "Saved" or "Saving…" indicator.
  - **Body:** the `<WorkflowEditor>` (the stub until Task 4 merges; render it, don't reimplement it).
  - **Autosave:** each `onChange` schedules a debounced save (`PUT`, 800 ms) and a debounced check (`POST check` with the unsaved graph, 600 ms). Ignore results from stale requests. Flush the save on `beforeunload` and on route change.
- **Cost bar** (sticky top or bottom):
  - "Estimated cost: **$0.80** · about **45 min** · Your remaining budget: **$18.20**". Use `estimate.usd`, `estimate.hours` and `estimate.remaining_budget_usd`.
  - "Show details" lists the explanations and `stepped_down`.
  - While a check is pending, show a calm "Working out the price…".
  - When there are problems, show "Fix N things before starting" and jump to the first one.
  - When the check fails, show "Couldn't check the price right now" and Retry.
- **Start button:** **Start training ($X)**, where X is `usd_high` and shown as "at most". It is disabled unless `can_start`.
  - A confirm dialog repeats the price, the time and where the result is saved.
  - On confirm, `POST start` with `seen_usd_high`, then go to `/runs/<id>`.
  - A 409 price-rose answer shows the server's sentence and re-checks.
- **Projects list:** cards with the name, goal icon, number of trainings, a link to the last training, a delete action with a confirm step, and an empty state that points to New project.

**Named tests:**
- `goal picker shows five plain cards`
- `cost bar shows dollars time and budget`
- `start button shows at-most price and is disabled with problems`
- `check failure keeps editing and shows retry`
- `stale check results are ignored`
- e2e `pick a goal, see the canvas, see the price, start, land on the run page`

---

## Execution: parallel git worktrees
- **Wave 1:** Tasks 2–5 in parallel. The contracts already moved the run-creation and pricing route bodies into `runs/create.py` and `estimator/service.py`; Task 2 edits them and Task 3 only calls them.
- **Integration (Task 6):** wire the real editor into the project page and check the whole path. Also:
  - the run page shows "Started from project X" and the decision under "Show technical details";
  - the M3 `/runs/new` form gains "Auto" in its brain picker.

  Then run a no-mock demo e2e: new project from a goal, pick the demo dataset, see the price, start, run done.
- **Then:** a fresh review and one fix pass.

## Done when
- `cd apps/api && uv run pytest -q` and `uv run ruff check src tests` pass.
- `cd apps/web && bun run test`, `bun run typecheck`, `bun run build` and `bunx playwright test` pass.
- In demo mode, a person can go from "What do you want your AI to do?" to a finished training without touching a technical setting.
