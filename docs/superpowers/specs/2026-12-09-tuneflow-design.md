# TuneFlow — no-code LLM fine-tuning on rented Vast.ai GPUs

## Context
The repo (`/home/yannvanneth/orca/projects/model-fine-tuning`) is empty. The goal is an n8n-style platform where **non-technical people** fine-tune an LLM without touching code, API keys or ML jargon. A user describes what they want and drops in their own files (PDFs, docs, FAQs, spreadsheets). Then the platform:
1. builds a training dataset,
2. picks the model, method and settings,
3. rents the cheapest suitable GPU on Vast.ai,
4. trains,
5. lets them chat with the result and compare it to the original model,
6. saves the weights to Google Drive or Hugging Face (and a GGUF file for Ollama/LM Studio),
7. shuts the GPU down.

Low cost is a core requirement.

**Decisions so far**
- Users: self-hosted for one team. An admin sets up the Vast.ai key and budgets once. Users connect Google Drive and Hugging Face with "Sign in" buttons (OAuth).
- Stack: FastAPI (Python) backend, Next.js + TypeScript frontend.
- UI: **an n8n-style node canvas with smart defaults** (plain-language nodes, everything set to "Auto", a pre-built template on open).
- Training engines: pluggable Unsloth + Axolotl, hidden behind "Auto".
- Raw files → dataset: an **LLM API** generates the training examples, and the user reviews them.
- Outputs: HF Hub, Google Drive, S3/R2/B2, GGUF.
- Checking the model: chat playground, before/after comparison, one-click download for Ollama/LM Studio.

## Non-technical UX principles (apply everywhere)
1. **Plain language.** No "LoRA", "epochs" or "learning rate" on the default surface. Nodes are named for what they do: *"Your files"*, *"Make training examples"*, *"Choose a brain"* (base model), *"Teach"* (train), *"Check quality"*, *"Save to Google Drive"*. Technical names appear only under an "Advanced settings" expander on each node.
2. **Everything defaults to Auto.** Every node works with zero configuration. The **Autopilot** (below) fills in model, method and hyperparameters from the user's goal, data size and budget, and explains each choice in one sentence ("Using a small 3B model because your data is small and your budget is $2").
3. **Start from a template, not a blank canvas.** The "New project" screen asks one question, *"What do you want your AI to do?"*, with cards such as *Answer questions about my documents*, *Talk in my brand's style*, *Customer support bot*, *Summarize / extract from my files*, *Classify text* and *Custom*. The chosen card opens a pre-wired canvas.
4. **Money in plain dollars, always visible.** A top bar shows *"Estimated cost: $0.80 · about 45 min · Your remaining budget: $18.20"*. Nothing that spends money starts without one clear **Start training ($0.80)** button.
5. **Errors are human and fixable.** Instead of "CUDA OOM", the user sees *"The GPU ran out of memory. We'll retry automatically on a bigger one (+$0.20). [OK] [Cancel]"*. Validation shows on the node as a friendly sentence with a **Fix it for me** button where possible.
6. **The user never handles keys.** Admin settings hold the Vast key and the LLM API key. Users click "Connect Google Drive" or "Connect Hugging Face" (OAuth).

## Architecture
```
Next.js (canvas, templates, data review, run view, playground)  ──REST/SSE──►  FastAPI
                                                                       │ Postgres, Redis + arq worker
                                                                       │ Autopilot · Estimator · Dataset Builder (LLM API)
                                                                       ▼
                                                                 Vast.ai REST API
                                                                       ▼
                                          GPU box: tuneflow-runner (train → eval → compare → merge/GGUF → upload)
                                          ──HTTPS callbacks──► FastAPI     (+ short-lived playground server)
```

## Repo layout (monorepo)
```
apps/web/              Next.js 15 + TS, @xyflow/react, shadcn/ui, TanStack Query, zod
  app/(user)/          projects, canvas, data review, runs, playground, compare
  app/(admin)/         team, budgets, Vast/LLM keys, usage
apps/api/              FastAPI, SQLAlchemy 2 + Alembic, Pydantic v2, arq worker
  tuneflow_api/
    nodes/             node registry: friendly label, help text, simple fields, advanced fields
    templates/         goal templates (JSON graphs) + their default settings
    autopilot/         rules engine: goal + data stats + budget → model/method/hyperparameters + explanations
    datasets/          file ingestion (pdf/docx/txt/md/csv/xlsx/html), chunking, LLM example generation, quality filter
    llm/               provider-agnostic client (Claude/OpenAI/OpenAI-compatible local), cost tracking
    compiler/          DAG → JobSpec
    estimator/         VRAM, tokens, runtime, $ estimation
    providers/vast/    offers, ranking, lifecycle, watchdog, orphan sweep
    runs/              state machine, callbacks, SSE, friendly error mapping
    playground/        on-demand inference sessions (GPU via vLLM, or CPU llama.cpp for GGUF)
    integrations/      Google Drive OAuth + upload, Hugging Face OAuth + upload, S3-compatible
    auth/              users, roles (admin/member), per-user budgets
runner/                pip package `tuneflow-runner`: engines/{unsloth,axolotl}, exporters, uploaders, reporter, compare
docker/runner.Dockerfile   CUDA 12.x + torch + unsloth + axolotl + vllm + llama.cpp
packages/jobspec/      JSON Schema → Pydantic + TS types
docker-compose.yml     postgres, redis, api, worker, web, (optional) cloudflared tunnel
```

## Node catalog (friendly names; technical name in brackets)
| Category | Nodes (all default to Auto) |
|---|---|
| Your data | **Your files** (upload PDF/DOCX/TXT/MD/CSV/XLSX, Google Drive picker, website URL) · **Example conversations** (paste or upload chat logs) · **Ready dataset** (CSV/JSONL/HF, for power users) |
| Prepare | **Make training examples** [LLM synthetic Q&A/chat] · **Review examples** [human-in-the-loop editor] · **Clean up** [dedupe, PII scrub, length filter] |
| Brain | **Choose a brain** [base model]: *Auto*, or curated cards: "Small & cheap (1–3B)", "Balanced (7–8B)", "Smart (14B+)", "Multilingual", each showing a cost hint |
| Teach | **Teach** [train]: style option *Learn facts & answers* (SFT) / *Prefer better answers* (DPO/ORPO, from thumbs-up/down data) / *Reason step-by-step* (GRPO), plus an effort slider *Quick / Standard / Thorough* |
| Compute | **GPU & budget** [GPU selector]: *Max spend $*, *Cheapest / Fastest / Balanced*, *Allow cheaper interruptible GPUs* |
| Check | **Check quality** [eval + held-out questions] · **Compare before/after** |
| Save | **Save to Google Drive** · **Save to Hugging Face** · **Save to S3/R2** · **Make it run on my computer** [GGUF] |
| Notify | **Tell me when done** (email/Discord/Telegram/webhook) |

Every node type has a schema with `simple` and `advanced` field groups. `GET /node-types` serves them, so the inspector renders the simple fields first and hides the rest under "Advanced settings".

## Autopilot (`autopilot/`)
This is a deterministic rules engine, not an LLM, so its choices are explainable and testable.
- **Inputs:** goal template, dataset stats (number of examples, token count, average length, language detection), budget cap, speed preference.
- **Model choice:** a curated, versioned table in `autopilot/models.yaml` (license-checked, chat-tuned, Unsloth-supported). Example rule: under 2k examples or a budget under $3 → a 3B model; multilingual text detected → a multilingual model family; a "Smart" card → 14B only if the budget allows.
- **Method choice:** QLoRA by default (cheapest). LoRA bf16 when a 24 GB+ GPU is already cheap. Full FT only when explicitly asked in Advanced. The objective (SFT/DPO/ORPO/GRPO) comes from the "Teach" style.
- **Hyperparameters:** presets per effort level and dataset size: epochs (3 for small data, 1 for large), LoRA rank, LR, sequence length from the token-length percentile, and packing.
- **Engine choice:** Unsloth on a single GPU when supported, else Axolotl.
- **Output:** the resolved config plus `explanations[]`, shown as chips on each node ("Auto: Llama-3.2-3B — small data, low budget").
- **Budget fit:** if the estimate exceeds the cap, Autopilot steps down (smaller model → shorter sequences → fewer epochs) and tells the user what it changed.

## Dataset Builder (`datasets/`) — raw files to training examples
1. **Ingest:** extract text with `pypdf`/`pdfplumber`, `python-docx`, `openpyxl`, `trafilatura` (URLs) and `markdown`. OCR fallback (`ocrmypdf`/tesseract) for scanned PDFs.
2. **Chunk** by headings and paragraphs, about 1–2k tokens each with overlap.
3. **Generate**, with a prompt set per goal template:
   - *Answer questions*: 3–8 Q&A pairs per chunk, grounded in the chunk only.
   - *Brand style*: rewrites and dialogues in the source voice.
   - *Support bot*: multi-turn customer/agent conversations.
   - *Classify/extract*: labelled examples.

   Runs through the LLM provider client with batching and caching, and records the cost so it shows in the run total.
4. **Quality filter:** dedupe (minhash), drop answers not grounded in the source (a cheap LLM judge or embedding similarity), length limits, optional PII scrub (`presidio`).
5. **Review screen:** a spreadsheet-like table of examples with edit, delete, 👍/👎 and "generate more like this". Thumbs data can feed DPO automatically.
6. Hold out about 20 examples as **test questions** for the before/after comparison.

The cost preview appears before generating, for example *"Creating ~600 examples from 42 pages ≈ $0.35"*.

## Budget-friendly mechanics
- **Estimator:** VRAM from parameters × bytes per method, plus activations and a 1.2× margin. Runtime from tokens × epochs ÷ benchmark tokens/sec per GPU (self-calibrating from past runs). The **total $** includes LLM data generation, GPU time, storage and playground time.
- **Offer ranking:** query Vast `bundles/` with filters (VRAM, reliability ≥ 0.98, inet ≥ 200 Mbps, CUDA ≥ 12.1, disk). Rank by estimated *total* cost, not $/hr.
- **Interruptible GPUs** (opt-in toggle): checkpoints sync to storage every N steps, and a preempted run automatically resumes on a new offer.
- **Hard guards:** per-run cap, per-user monthly budget (admin-set), heartbeat timeout → destroy, teardown in `finally`, and an orphan sweep for any `tuneflow-*` instance that no live run owns.
- **Cheap playground:** the default playground runs the GGUF with llama.cpp on the control-plane CPU for small models (≤ 3B). For bigger models, an optional "Fast chat (GPU)" session rents a cheap GPU with a 15-min auto-stop and a visible countdown and cost.

## Run lifecycle
`draft → preparing data → estimating → provisioning → booting → training → checking → exporting → saving → ready | failed | cancelled` (plus `preempted → provisioning`).

The run page shows a friendly timeline ("Renting a GPU… Teaching your AI (step 340/900) … Checking quality … Saving to your Drive"), a simple progress bar with ETA, live $ spent vs. cap, and a "Show technical details" toggle that reveals logs and loss charts. Raw errors map to human messages plus auto-remedies (`runs/errors.py`): OOM → retry on a bigger GPU or a shorter sequence; download 401 → "Model needs access approval"; instance lost → resume.

## Seeing the result (Playground / Compare / Download)
- **Before/after compare:** the runner answers the held-out test questions with the base model and the fine-tuned model in the same GPU session, at no extra rent. The UI shows the two answers side by side with a "Which is better?" vote, and the votes are stored for future DPO.
- **Chat playground:** chat in the browser with the new model (CPU GGUF, or a short GPU session as above).
- **Download:** a "Run it on my computer" card with a GGUF download and copy-paste steps for **Ollama** (a generated `Modelfile`) and **LM Studio**.
- **Saved to:** links to the Google Drive folder and the HF repo.

## Zero-config: no `.env` file, everything set in the UI
**Rule:** the project starts with `docker compose up` (or one `docker run` of an all-in-one image) and **no `.env` file or environment variables**. All configuration lives in the database and is edited in the UI.
- **Infrastructure values** (Postgres user/password/db, Redis URL) are fixed inline in `docker-compose.yml`. They are internal-network-only and not secrets, so nothing needs editing. An **all-in-one image** (`tuneflow/tuneflow:latest`: API + worker + web + embedded Postgres/Redis via s6-overlay) is also published, so setup can be a single `docker run -p 3000:3000 -v tuneflow-data:/data tuneflow/tuneflow`.
- **Generated secrets:** on first boot the API creates `/data/instance.key` in the persistent volume. It holds the Fernet master key, the session signing key and the HMAC key for runner tokens. Nothing is typed by anyone. The admin page offers "Download backup key" with a warning.
- **Same origin:** Next.js proxies `/api/*` to FastAPI (rewrites in `next.config.ts` to the fixed internal hostname `api:8000`). The browser never needs an API URL, so there are no `NEXT_PUBLIC_*` variables.
- **First-run Setup Wizard** (`/setup`, shown until it is completed):
  1. **Create admin account.**
  2. **Public address for the GPU to report back.** Option A (default): **"Use built-in tunnel"**, which starts a `cloudflared` quick tunnel inside the stack and needs no account. Option B: paste your own domain. A **Test** button checks reachability from outside.
  3. **Vast.ai key**, with a Test button that shows the account balance.
  4. **AI provider for making training examples:** Claude / OpenAI / OpenAI-compatible URL + key + model picker, with a Test button.
  5. **Google Drive sign-in:** the screen shows the exact redirect URI to copy, a 5-step guide with screenshots for creating the OAuth client, and fields for client ID/secret plus a Test button. It can be skipped.
  6. **Hugging Face sign-in:** the same pattern, with OAuth app details or a fallback "paste a write token". It can be skipped.
  7. **Defaults:** default monthly budget per user, default max spend per run, runner image (prefilled), and the GGUF quant level.
- Every value is editable later under **Admin → Settings**. The settings live in an `app_settings` table, and secret values are encrypted with the instance key and are never shown again (only "replace").
- The API reads settings from the database on each use, with a short cache, so changes apply without a restart.
- **Startup check:** if a required setting is missing, the UI shows a banner such as "Connect Vast.ai to start training → Settings" instead of failing.

## Accounts & credentials
- **Admin settings:** Vast.ai API key, LLM provider key (Claude/OpenAI/local endpoint), the Google OAuth client and HF OAuth app (registered once by the admin, with a step-by-step guide in the docs), team members and monthly budgets.
- **Users:** "Connect Google Drive" (OAuth scope `drive.file`, so the app only sees files it created) and "Connect Hugging Face" (OAuth, write scope).
- **Storage:** refresh tokens are encrypted with Fernet. A run gets **short-lived access tokens** only for its own destinations. These are injected into the Vast instance as env vars and expire after about an hour (the uploader refreshes through an API proxy endpoint when needed).

## JobSpec (API ↔ runner contract, unchanged in principle)
These fields are produced by Autopilot and the compiler; users never see them:
- `engine`, `model`, `data` (signed URL to the prepared JSONL), `method {type: full|lora|qlora|dora, objective: sft|dpo|orpo|kto|simpo|grpo|cpt}`, `train`
- `post {eval, compare_questions_url, merge, gguf: [q4_k_m]}`, `outputs[]`, `checkpoint_target`, `callback`

## Data model (Postgres, key tables)
- `users(role, monthly_budget_usd)`, `projects(name, goal_template)`, `workflows(project_id, graph_json)`, `workflow_versions`
- `datasets(project_id, status, source_files[], examples_count, gen_cost_usd)`, `dataset_examples(dataset_id, messages_json, rating, is_test)`
- `runs(workflow_version_id, status, jobspec_json, autopilot_explanations, estimate_json, cost_cap, spent_usd, friendly_error)`, `instances`, `run_events`, `artifacts`
- `connections(user_id, provider[gdrive|hf|s3], enc_refresh_token)`, `admin_secrets(kind, ciphertext)`, `gpu_benchmarks`, `compare_votes`, `playground_sessions`

## Milestones
1. **M1 Foundation:** monorepo, docker-compose with no `.env` + all-in-one image, auto-generated instance key, `/setup` wizard, `app_settings` store, auth (admin/member + budgets), JobSpec codegen.
2. **M2 Runner:** Unsloth engine (SFT/DPO, QLoRA/LoRA), before/after compare, merge + GGUF, Drive/HF/S3 uploaders, Docker image. Testable locally with a tiny model.
3. **M3 Vast + estimator:** offer ranking, lifecycle, guards, callbacks, SSE, friendly errors.
4. **M4 Dataset Builder:** ingestion, LLM generation, quality filter, review screen.
5. **M5 Canvas + Autopilot:** goal templates, friendly nodes, simple/advanced inspector, Autopilot explanations, the cost bar and the Start button.
6. **M6 Results:** compare view, CPU playground, download/Ollama card, notifications.
7. **M7 Breadth:** Axolotl engine + multi-GPU/full FT, ORPO/KTO/SimPO/GRPO/DoRA, interruptible + resume, GPU playground.

## Verification
- **Unit:** Autopilot rules (golden cases: data size × budget × goal → expected config + explanations), estimator, offer ranking (fixture bundles), compiler golden JobSpecs, error mapping, dataset chunking/filters.
- **Dataset Builder:** a sample 10-page PDF with a recorded LLM-mock response produces the expected example count and passes the filters. One real run with a cheap LLM model.
- **Runner local:** SmolLM2-135M, 200 examples, QLoRA, 20 steps. Check: adapter, GGUF, compare JSON, upload to a test Drive folder and a private HF repo.
- **Vast (mocked):** a fake Vast server covers create → callbacks → done → destroy, plus preemption → resume and heartbeat-loss → destroy.
- **E2E real (~$0.20):** as a *non-admin* user, run the full journey: pick the "Answer questions about my documents" template → upload a PDF → review examples → Start ($ shown) → watch progress → compare view → chat in the playground → files in Drive → `vastai show instances` empty → spent ≈ estimate.
- **Zero-config check:** on a clean machine with no `.env` and no env vars, run `git clone && docker compose up` (and separately the single `docker run`). Expected: `/setup` opens. After finishing the wizard purely in the UI, a training run works. `grep -r "os.environ\|process.env" apps/` finds only fixed internal defaults. Restarting keeps all settings (volume), and deleting the volume returns to `/setup`.
- **Usability check:** give the app to one non-technical person with no instructions. They should go from upload to chatting with their model without help. Note every place they get stuck.
- **Web:** Playwright smoke test of the template → upload → estimate → start flow (Vast mocked).
