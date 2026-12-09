# Contributing to TuneFlow

Thank you for your interest in TuneFlow! This guide explains how to set up the project, the rules every change follows, and how to get a pull request merged.

## Ways to contribute

- **Report a bug.** Open an issue with steps to reproduce, the expected and actual behaviour, and your OS, browser and TuneFlow version or commit.
- **Suggest a feature.** Open an issue that describes the problem you want solved before proposing a solution.
- **Improve translations.** Khmer strings live in `apps/web/lib/i18n/km.ts`. Native-speaker review is very welcome.
- **Write code or docs.** Look for issues labelled `good first issue` or `help wanted`, and comment before starting large work so efforts don't overlap.

Security issues must **not** be reported in public issues. See [SECURITY.md](SECURITY.md).

## Development setup

Requirements: Python 3.12+ with [uv](https://docs.astral.sh/uv/), and [Bun](https://bun.sh/) 1.2+.

```bash
git clone <your fork URL> tuneflow && cd tuneflow

# API
cd apps/api && uv sync
TUNEFLOW_DATA_DIR=./data TUNEFLOW_DATABASE_URL=sqlite:///./data/dev.db \
  uv run uvicorn tuneflow_api.main:app --reload

# Web (in another terminal)
cd apps/web && bun install && bun run dev
```

Open http://localhost:3000.

## Project principles

Every change is reviewed against these principles. Please keep them in mind.

1. **No `.env` files.** User-facing configuration lives in the database and is edited in the UI. Environment variables are allowed only as optional development overrides of the fixed defaults in `apps/api/src/tuneflow_api/core/config.py`.
2. **Secrets never leave the API.** Secret settings serialize as `{"is_set": true|false}` and are stored only as encrypted ciphertext.
3. **Built for non-technical users.** Default UI text avoids ML jargon. Error messages are plain sentences that tell the user what to do next. Money is shown in dollars before anything spends it.
4. **Cost safety.** Code that rents GPUs must guarantee teardown and respect spend caps. Tests must never rent real GPUs or call paid APIs: mock them (for example with `respx`).
5. **Design system.** The UI is light mode only and follows the Khmer-inspired design system in `.claude/skills/khmer-ui/SKILL.md`. Reuse the components in `apps/web/components/kit.tsx`. Primary labels are English with a Khmer sub-label.
6. **Generated code is not edited by hand.** Change `packages/jobspec/jobspec.schema.json`, then run `bash scripts/gen-jobspec.sh`.

## Making a change

1. Fork the repository and create a branch from `main` named `<type>/<what-it-does-in-plain-words>`, using the same types as commit messages, such as `feat/dataset-review-screen`, `fix/login-error-message` or `docs/improve-setup-guide`.
2. **Write a failing test first**, then make it pass:
   - API: `pytest` (+ `respx` for HTTP mocks) in `apps/api/tests/`
   - Web: Vitest (`apps/web/tests/unit/`) and Playwright (`apps/web/tests/e2e/`)
3. Run the full checks locally:
   ```bash
   cd apps/api && uv run pytest -q && uv run ruff check src tests
   cd apps/web && bun run test && bun run typecheck && bun run build
   bash scripts/gen-jobspec.sh --check
   ```
4. Commit using Conventional Commits (below) and open a pull request.

## Commit messages

We follow [Conventional Commits 1.0](https://www.conventionalcommits.org/):

```
<type>(<scope>): <summary>

<body: what changed and why, wrapped at 72 columns>

<footers, e.g. Refs: #123 or BREAKING CHANGE: ...>
```

- **Types:** `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert`
- **Scopes:** `api`, `web`, `runner`, `jobspec`, `docker`, `docs`, `deps` (omit when a change spans many)
- Summaries are imperative, lower case, without a trailing period, and at most 72 characters: `feat(web): add setup wizard`.
- Make one logical change per commit. Mark breaking changes with `!` (`feat(api)!: ...`) and a `BREAKING CHANGE:` footer.

## Pull requests

- Keep PRs focused, and link the issue they resolve (`Closes #123`).
- Describe **what** changed, **why**, and **how you tested it**. Include screenshots for UI changes.
- Make sure CI is green and the checklist below is satisfied.

**PR checklist**

- [ ] Tests added or updated, and the full test suite passes
- [ ] No `.env` files, secrets, personal paths or credentials committed
- [ ] User-facing text is plain language; new strings have Khmer translations or are flagged for translation
- [ ] UI changes follow the design system (light mode, kit components)
- [ ] Docs updated if behaviour or setup changed

## Code style

- **Python:** formatted and linted with `ruff`, with type hints on public functions.
- **TypeScript:** `strict` mode. Prefer small, focused components and files.
- Comments should explain *why*, not *what*.

## License

By contributing, you agree that your contributions are licensed under the [Apache License 2.0](LICENSE), the same license that covers the project.
