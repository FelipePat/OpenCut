# OpenCut — agent guide

Local-first Python/React pipeline for YouTube Shorts (9:16) and long cuts (16:9). Python core + Typer CLI + FastAPI + React/Vite SPA.

## First rules

- Inspect `git status` and `git diff --cached` before editing. The tree may contain staged work; never revert unrelated changes.
- Never read `.env` or secrets. Use `.env.example` for config keys. Do not read whole lockfiles; use `Select-String` only to confirm a specific package/version.
- Do not open binary assets or runtime media unless the task requires visual inspection; then read only the specific asset.
- Do not scan `.venv/`, `frontend/node_modules/`, `frontend/dist/`, `.mypy_cache/`, `.pytest_cache/`, `.ruff_cache/`, `workspaces/`, or `**/__pycache__/`. Use `git ls-files` or scoped `glob`/`grep`.
- `workspaces/<id>/project.json` is the source of truth. Media/analysis artifacts are large; open only the specific JSON/SRT needed.
- Never edit generated `frontend/src/routeTree.gen.ts`; let the router plugin regenerate it.

## Map

- `src/cli/app.py`: Typer commands.
- `src/core/domain/`: dataclasses, enums, and contracts.
- `src/core/services/`: pipeline steps (`ingest`, `transcribe`, `curate`, `render`, `compliance`, ...).
- `src/core/adapters/`: external I/O (`media`, `ai`, `vision`, `scoring`, `subtitles`, `asr`).
- `src/web/api.py`: JSON `/api`; `app.py`: FastAPI + SPA; `jobs.py`: jobs/SSE.
- `frontend/src/features/workspace/`: main SPA; `api.ts`/`queries.ts` are the only engine boundary.
- `templates/`: prompts and ASS subtitle templates.
- `tests/unit/`: fast tests; `tests/integration/`: end-to-end/API/SPA (slower).
- `frontend/AGENTS.md`: frontend architecture rules.

## Architecture invariants

- `src/core` must not import `src/cli` or `src/web`. Keep external I/O in adapters.
- Preserve CLI/API behavior and `project.json` schemas unless the task explicitly changes them.
- The frontend reads projects/jobs/candidates/renders only from `/api`; only UI preferences may be local.
- Keep Vite base `/app/`, router basepath `/app`, and the `/api` proxy aligned.
- No cloud dependency for runtime media; no upload/scheduling features.

## Commands

Run Python from the repo root; run frontend commands from `frontend/`.

Targeted Python:

```powershell
uv run pytest tests/unit/services/test_curate_service.py -q --tb=short
uv run pytest tests/unit/services/test_curate_service.py::test_name -q --tb=short
uv run ruff check src/core/services/curate_service.py --output-format concise
uv run ruff format --check src/core/services/curate_service.py
uv run mypy src/core/services/curate_service.py
```

Full Python gate before finishing:

```powershell
uv run ruff format src tests
uv run ruff check src tests
uv run mypy
uv run pytest -q --tb=short
```

Targeted frontend:

```powershell
npm test -- src/features/workspace/model.test.ts
npm test -- src/features/workspace/model.test.ts -t "test name"
npx tsc --noEmit
```

Full frontend gate:

```powershell
npm test
npx tsc --noEmit
npm run build
```

Setup: `uv sync --extra dev`; `Copy-Item .env.example .env`; FFmpeg/ffprobe must be on `PATH`.

## Reading and editing

- Start with `rg -n "symbol" src tests frontend/src`; then `read` only 80–150 lines around matches.
- Files over 300 lines (`src/cli/app.py`, `render_service.py`, `web/api.py`, `curate_service.py`, `ffmpeg_renderer.py`, `editor.tsx`, `rendering.tsx`, `styles.css`): do not read whole; use symbols/anchors and targeted `edit`.
- Run one failing test/file first; add `-x` to stop at the first failure. Use `--tb=short`; avoid `-vv` unless needed.
- If output is large, filter with `Select-String`, `rg`, or redirect to a temp file and read the tail.
- Do not run the full suite/build after docs-only changes.
