<div align="center">

<img src="apps/web/app/icon.svg" width="72" height="72" alt="TuneFlow logo" />

# TuneFlow

**No-code LLM fine-tuning on low-cost rented GPUs.**

Drop in your documents, choose what you want your AI to do, and TuneFlow handles the rest. It builds the training data, picks the model and settings, rents the cheapest suitable GPU, trains, shows you the before and after, and saves the weights where you want them.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
![Status: early development](https://img.shields.io/badge/status-early%20development-orange.svg)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB.svg)
![Next.js](https://img.shields.io/badge/Next.js-15-black.svg)

</div>

> [!WARNING]
> TuneFlow is in **early development** (milestone M1 of 7). The control plane and UI foundations exist. GPU training is not wired up yet. See the [roadmap](#roadmap).

---

## Why TuneFlow?

Fine-tuning an open LLM today means juggling Python scripts, CUDA versions, GPU marketplaces, dataset formats and a dozen hyperparameters. TuneFlow is a visual, n8n-style workspace built for **people who are not ML engineers**.

- **Plain language, not jargon.** Nodes are called *Your files*, *Make training examples*, *Choose a brain*, *Teach* and *Save to Google Drive*. LoRA ranks and learning rates are there for experts, under "Advanced settings".
- **Everything defaults to Auto.** A deterministic Autopilot chooses the base model, the training method and the hyperparameters from your goal, data size and budget, and explains each choice in one sentence.
- **Budget first.** You see the estimated cost in dollars before anything spends money. TuneFlow ranks GPU offers by *total job cost*, not hourly price, and supports cheaper interruptible GPUs with automatic resume. Hard spend caps, heartbeat timeouts and an orphan sweep make sure no GPU is left running.
- **From raw files to a dataset.** Upload PDFs, Word documents, spreadsheets or web pages. An LLM turns them into training examples, and you review them in a spreadsheet-like editor.
- **See the result.** Compare the original and fine-tuned model side by side, chat with it in the browser, or download a GGUF file for Ollama or LM Studio.
- **Zero configuration files.** There is no `.env`. A first-run setup wizard stores every key encrypted in the database.

## How it works

```
 ┌──────────────── Your browser ────────────────┐
 │ Template → Your files → Make examples → Teach │   Next.js · visual canvas · setup wizard
 └──────────────────────┬───────────────────────┘
                        │ /api (same origin)
 ┌──────────────────────▼───────────────────────┐
 │ TuneFlow control plane (FastAPI)              │   Autopilot · cost estimator · dataset builder
 │ Postgres · Redis worker · encrypted settings  │   run state machine · spend guards
 └──────────────────────┬───────────────────────┘
                        │ Vast.ai API (rent the cheapest fitting GPU)
 ┌──────────────────────▼───────────────────────┐
 │ GPU box: tuneflow-runner                       │   Unsloth / Axolotl · eval · compare
 │ train → check → merge → GGUF → upload → exit  │   → Hugging Face · Google Drive · S3/R2
 └───────────────────────────────────────────────┘
```

1. **Describe your goal.** Pick a template such as *Answer questions about my documents*, *Customer support bot* or *Talk in my brand's style*.
2. **Add your files.** TuneFlow extracts the text and generates training examples for you to review.
3. **Check the price.** For example: *"Estimated cost: $0.80 · about 45 min"*. Then press **Start training**.
4. **Watch progress.** A friendly timeline shows each stage, with live spend against your cap.
5. **Use your model.** Run a before/after comparison, chat in the playground, download a GGUF file, or find the weights in your Drive or on Hugging Face. The GPU is shut down automatically.

## Supported training methods

Everything below runs through pluggable engines (**Unsloth** for low-cost single-GPU runs, **Axolotl** for multi-GPU and full fine-tuning). The Autopilot picks the engine for you.

| Adapter type | Objectives |
|---|---|
| QLoRA (4-bit) · LoRA · DoRA · full fine-tune | SFT · DPO · ORPO · KTO · SimPO · GRPO · continued pre-training |

## Roadmap

| Milestone | Scope | Status |
|---|---|---|
| **M1 Foundation** | Encrypted settings, auth and roles, setup wizard, design system, Docker Compose, all-in-one image | 🚧 In progress |
| M2 Runner | GPU runner image, Unsloth engine, before/after compare, merge + GGUF, uploaders | Planned |
| M3 Vast.ai + estimator | Offer ranking by total cost, lifecycle, spend guards, live progress | Planned |
| M4 Dataset builder | File ingestion, LLM example generation, quality filters, review editor | Planned |
| M5 Canvas + Autopilot | Goal templates, friendly nodes, explanations, cost bar | Planned |
| M6 Results | Compare view, chat playground, Ollama / LM Studio download, notifications | Planned |
| M7 Breadth | Axolotl, multi-GPU, more objectives, interruptible resume | Planned |

The full design is in [`docs/superpowers/specs/2026-12-09-tuneflow-design.md`](docs/superpowers/specs/2026-12-09-tuneflow-design.md).

## Getting started (development)

The one-command Docker setup (`docker compose up`, then open `http://localhost:3000`) is part of M1 and coming soon. Until then, run the two apps directly.

**Requirements:** Python 3.12+ with [uv](https://docs.astral.sh/uv/), and [Bun](https://bun.sh/) 1.2+.

```bash
# API (FastAPI) on :8000, using a local SQLite file
cd apps/api
uv sync
TUNEFLOW_DATA_DIR=./data TUNEFLOW_DATABASE_URL=sqlite:///./data/dev.db \
  uv run uvicorn tuneflow_api.main:app --reload

# Web (Next.js) on :3000, which proxies /api to :8000
cd apps/web
bun install
bun run dev
```

The two environment variables above are **development-only overrides**. A normal installation needs no environment variables or `.env` file: everything is configured in the browser.

### Run with a single container

If you only have Docker, one container can run everything: the database, the background worker, the API and the web app.

```bash
docker build -f docker/allinone.Dockerfile -t tuneflow/tuneflow .
docker run -p 3000:3000 -v tuneflow-data:/data tuneflow/tuneflow
```

Then open `http://localhost:3000`. The first visit opens the setup wizard. Everything TuneFlow keeps, your database and the key that protects your saved passwords and API keys, lives in the one `tuneflow-data` volume. Back up that volume and you have backed up TuneFlow.

### Try it without a GPU (demo mode)

To walk through a whole training without a Vast.ai account, start the stack with the demo override:

```bash
docker compose -f docker-compose.yml -f docker-compose.demo.yml up --build
```

No real GPU is rented and nothing is charged: a simulated machine reports progress for about 3 minutes, and the
app shows a "Demo mode" note on the training pages. Demo mode is never on unless you add this file.

### Running tests

```bash
cd apps/api && uv run pytest -q && uv run ruff check src tests
cd apps/web && bun run test && bun run typecheck
```

## Project layout

```
apps/api/          FastAPI control plane (Python 3.12, SQLAlchemy 2)
apps/web/          Next.js + TypeScript + Tailwind CSS v4 UI
packages/jobspec/  JSON Schema contract between the control plane and the GPU runner
runner/            GPU-side training runner (M2)
scripts/           Code generation and smoke tests
docs/              Design spec and implementation plans
```

## Design

The interface has a calm, light "blueprint" design (pale blueprint paper, navy ink, blueprint blue with a coral accent) with a Khmer touch. It uses the **Romduol** (រំដួល), Cambodia's national flower, as its logo motif and **Noto Sans Khmer** typography, and the UI can switch between English and Khmer (ខ្មែរ).

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. To report a security issue, follow [SECURITY.md](SECURITY.md) and do not open a public issue.

## License

TuneFlow is licensed under the [Apache License 2.0](LICENSE).

TuneFlow is an independent project and is not affiliated with Vast.ai, Hugging Face, Google, Unsloth or Axolotl.
