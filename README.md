# PARADOX — climate intervention consequence workbench

PARADOX is a working research prototype for **Unknown Pathway Discovery (UPD)**: it combines a
provenance-preserving evidence library, a labelled causal graph, bounded pathway enumeration, an
explainable ranking/classification layer, a Monte Carlo scenario lab and a Pareto alternative
comparison — with a Nepal-focused demo workspace.

It is built to make uncertainty visible. A pathway is a **candidate hypothesis with receipts**, not a
proven discovery, and the composite score is a **ranking index, not a probability**.

---

## What works

- **Evidence library** — 31 real OpenAlex/Crossref metadata records with DOIs and abstracts.
  Upload PDF/TXT/Markdown/CSV; text is chunked with page anchors, embedded locally, and searched.
  Uploads run provider extraction when an LLM is configured (deterministic rules otherwise), and
  every extracted edge records its `extraction_method`.
- **Evidence graph** — 93 nodes, 79 relationships, 15 explicitly labelled inferred bridges.
  Filter by node type, evidence class, confidence and inference status; inspect citations per edge.
- **Unknown Pathway Discovery** — bounded simple-path search (default 5 hops, capped candidate set)
  from an intervention to adverse outcomes, with seven inspectable scoring factors, six
  classifications, contradiction handling and hard-constraint surfacing.
- **Scenario lab** — seeded Monte Carlo over six indicators with p05–p95 bands, parameter sensitivity
  and explicit demo-data limitations.
- **Alternative comparison** — five-objective Pareto frontier across four/five restoration
  alternatives, with a deterministic trade-off summary.
- **Evidence assistant** — hybrid embedding + token retrieval. Local mode is extractive and quotes
  retrieved passages; an optional OpenAI-compatible provider can synthesize a citation-checked answer.
- **Nepal research mode** — Kavre/Middle Hills forest-water, Karnali hydropower, Terai floodplain,
  Kathmandu urban heat and Gandaki watershed reference sites.
- **Persistence** — SQLite by default; PostgreSQL supported through `PARADOX_DATABASE_URL`.
- **Tests, benchmark, Docker, docs** — 28 backend tests, a 48-relationship curation benchmark and a
  single-image deployment path.

Two surfaces share one design system:

- **Public site** at `/` — the editorial introduction: live consequence receipt, honesty counters,
  instruments, Nepal reference sites, quickstart and a “prove it’s live” provider check.
- **Workbench** at `/dashboard` — analyses, scenario lab, evidence library, graph explorer,
  assistant and methods. Both surfaces default to Field mode (light) and expose a Lab mode (dark)
  toggle persisted in `localStorage` under `paradox-theme`.

> **Demo honesty:** bibliographic metadata and abstracts are real. Graph relationships were curated
> from abstracts and are **not expert-validated**; inferred edges are explicitly flagged. Records
> without abstracts are metadata-only. No synthetic DOI, citation or numeric finding is presented as
> real. Simulation parameter ranges are demo estimates, not site calibration. See
> [docs/EVALUATION.md](docs/EVALUATION.md).

---

## Quickstart (local, no API keys)

Requirements: Python 3.11+, Node 20+.

```powershell
# 1. Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

First start creates `backend/data/paradox.db`, loads the demo workspace and runs pathway discovery
for three Nepal analyses. Open http://127.0.0.1:8000/docs for the API.

```powershell
# 2. Frontend (separate terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The public site is served at `/`; the workbench starts at `/dashboard`.
The Vite dev server proxies `/api` to port 8000.

### Production-style single process

```powershell
cd frontend; npm run build
cd ..\backend; python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The backend serves `frontend/dist` when it exists.

### Docker

```powershell
docker compose up --build
# http://127.0.0.1:8000
```

The SQLite database persists in the `paradox_data` volume.

---

## Configuration

Copy `.env.example` to `.env` at the repository root (or `backend/.env`). All settings are optional.

| Variable | Default | Purpose |
| --- | --- | --- |
| `PARADOX_DATABASE_URL` | SQLite at `backend/data/paradox.db` (absolute path built at startup) | SQLAlchemy URL; use PostgreSQL in production |
| `PARADOX_SEED_DEMO` | `true` | Seed the curated demo workspace on first startup |
| `PARADOX_LLM_BASE_URL` | empty | OpenAI-compatible base URL (e.g. `http://localhost:11434/v1`) |
| `PARADOX_LLM_API_KEY` | empty | Provider key; local Ollama accepts any non-empty value |
| `PARADOX_LLM_MODEL` | empty | Model name; all three LLM variables must be set to activate |
| `PARADOX_EMBEDDING_BACKEND` | `hash` | `hash` (offline) or `sentence-transformers` (optional extra) |
| `PARADOX_MAX_PATHWAY_HOPS` | `5` | Maximum simple-path length |
| `PARADOX_MAX_CANDIDATE_PATHS` | `40` | Enumeration and storage cap |

With no provider configured the app runs fully local: deterministic hash embeddings, rule-based
draft extraction, extractive retrieval and the Monte Carlo engine.

### Free OpenAI-compatible providers

The provider client speaks the OpenAI chat-completions protocol, so any compatible endpoint works.
These offer free tiers:

| Provider | Base URL | Notes |
| --- | --- | --- |
| Google AI Studio (Gemini) | `https://generativelanguage.googleapis.com/v1beta/openai/` | Free-tier access depends on the key; verified models include `gemini-3.5-flash`, `gemini-3.1-flash-lite`, `gemini-2.5-flash`; per-project RPM/RPD limits; free-tier content may be used to improve Google products |
| Groq | `https://api.groq.com/openai/v1` | Fast free tier; check the console for current model IDs |
| Cerebras | `https://api.cerebras.ai/v1` | Free developer tier; check the console for current model IDs |
| OpenRouter | `https://openrouter.ai/api/v1` | Models with a `:free` suffix; catalog changes often |
| Ollama (local) | `http://localhost:11434/v1` | No key needed; use any non-empty value, model must be pulled first |

Google AI Studio example (PowerShell):

```powershell
$env:PARADOX_LLM_BASE_URL="https://generativelanguage.googleapis.com/v1beta/openai/"
$env:PARADOX_LLM_API_KEY="your-google-ai-studio-key"
$env:PARADOX_LLM_MODEL="gemini-3.5-flash"
$env:PARADOX_LLM_MAX_TOKENS="4096"   # Gemini 4 always thinks; keep headroom
python -m uvicorn app.main:app --reload --port 8000
```

Or put the same lines in `.env`. Verify without opening the UI:

```powershell
python scripts\check_llm.py
```

The script prints the model, elapsed time and a validated JSON object, and exits non-zero on a
transport or shape failure. If a provider rejects JSON mode, the client retries once without
`response_format` and parses the reply defensively. Throttling responses (429/5xx) get one retry.
Provider answers still require a citation identifier or the app falls back to extractive mode.

---

## Repository layout

```
backend/
  app/
    api/              FastAPI routers (documents, graph, analyses, rag, simulations, dashboard)
    services/         extraction, ingestion, embeddings, retrieval, llm, upd, simulation,
                      optimization, seed
    data/             demo sources/nodes/relationships + 48-edge benchmark
    models.py         SQLAlchemy schema
    schemas.py        Pydantic API contracts
    main.py           app factory, lifespan seeding, static frontend
  tests/              28 tests: ingestion, extraction, upload extraction, UPD, simulation, API
frontend/
  src/pages/          Landing, Dashboard, Analyses, NewAnalysis, AnalysisDetail, Evidence, Graph,
                      Assistant, Methods
  src/components/     layout, panels, badges, canvas force graph
scripts/
  build_demo_data.py        regenerate demo graph/source pack
  evaluate_benchmark.py     run the curation benchmark
  check_llm.py              verify a configured provider end to end
docs/
  ARCHITECTURE.md, METHODOLOGY.md, API.md, EVALUATION.md
```

---

## Benchmark and tests

```powershell
cd backend
python -m pytest tests -q

cd ..
python scripts\evaluate_benchmark.py --json reports\benchmark.json
```

Latest run: **28 tests passed**; benchmark **48/48** documented relationships found with matching
direction, DOI and verbatim abstract quote; **15/15** inference-class edges labelled as inferred;
all six pathway invariants passed. This is a curation regression benchmark, not a claim of scientific
truth. Details: [docs/EVALUATION.md](docs/EVALUATION.md).

---

## Scientific position

PARADOX is designed for expert-in-the-loop research. It:

- distinguishes documented, inferred, contradicted and metadata-only evidence;
- never presents a hypothesis as a proven discovery;
- surfaces conditions, counterevidence and transferability limits per pathway;
- reports simulation uncertainty and labels demo parameter ranges;
- provides no policy recommendation from Pareto efficiency alone.

It is **not** a calibrated hydrological, ecological or economic model, and it should not be used for
investment, permitting or safety-critical decisions without local measurement and domain review.

## License

MIT for the code. Source metadata remains subject to the original publishers' licenses; check each
record's `license` field / DOI landing page before redistribution.
