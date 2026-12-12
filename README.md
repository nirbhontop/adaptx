# ADAPT-X — climate adaptation stress tester for Nepal

ADAPT-X is a decision-support workbench for climate adaptation proposals in Nepal. It links a
plain-language intervention to a curated causal graph, enumerates bounded adverse-consequence
pathways with citations, screens the proposal for consequence risk, stress-tests design
alternatives with seeded Monte Carlo scenarios, and assembles a traceable report.

Everything shown in the interface comes from the local database and the deterministic science
engine. There are no invented statistics, fake AI activity feeds or decorative charts.

> **Demo honesty:** bibliographic metadata and abstracts for demo records are real published
> sources, including a subset imported from OpenAlex/Crossref. Graph relationships are curated at
> abstract level and are **not expert-validated**; inferred bridges are labelled everywhere they
> appear. Simulation parameter ranges are demo estimates, not site calibration. Scores are ranking
> indices, not probabilities. See [docs/EVALUATION.md](docs/EVALUATION.md).

---

## What works

- **Dashboard** — real counts from SQLite: assessments, candidate pathways, evidence records,
  graph relationships, scenario runs; assessed Nepal sites plotted on a real district map.
- **Intervention intake** — plain-language description with AI-assisted or deterministic local
  extraction, mandatory review/edit step, Nepal map coordinate picking, validation and persistence.
  Classification is by **primary objective**, not isolated keywords: supporting activities such as
  drainage or wastewater works inside a land-remediation project are recorded but never promoted
  to the category. Every draft carries a confidence score, basis and ambiguity flags; low-confidence
  or competing-primary classifications are flagged for manual review and block pathway discovery
  until confirmed. The original description is preserved unchanged and manual category correction
  is always available.
- **Live evidence research** — before an assessment is created, a research stage resolves the
  location, retrieves NASA POWER reanalysis climatology, searches OpenAlex with Crossref fallback,
  validates and deduplicates sources, extracts evidence statements, and shows a review screen with
  retrieval dates, geographic relevance, source quality, candidate relationships and missing
  evidence. Queries are composed from the confirmed category, intended benefits and location. When a
  provider is configured it may propose extra search strings only; every returned source still goes
  through the same retrieval and provenance path. Nothing is created until the user approves the run.
- **Assessment workspace** — seven tabs: Overview, Causal pathways (review + evidence), Risk
  assessment, Scenarios, Alternatives, Evidence & sources, Report. A pathway-diagnostics panel
  above the tabs shows the original intervention, its decomposed mechanisms, matched graph nodes,
  matching method/confidence/provenance, supported and rejected outgoing edges, missing evidence,
  unresolved links, relevant start nodes, graph filters, candidate/evidence-supported/inferred/
  rejected relationship counts, rejection reasons, related-but-disconnected graph nodes, and the
  named reason no pathway was generated. Pathways that enter through a mechanism mapping show the
  mechanism and mapping provenance. Zero pathways is reported as an evidence gap with explicit
  research needs — never filled with invented edges or confidence. Mechanism mappings themselves
  are labelled interpretations: they never create a relationship or raise evidence coverage.
- **Causal graph explorer** — server-side filters over 239 nodes and 188 relationships, interactive
  canvas, node inspector with cited edges, and graph-gap candidates.
- **Scenario laboratory** — seeded Monte Carlo over category-aware parameter ranges with
  p05/median/p95 indicators, sensitivity, histograms and reproducible seeds. Correlated draws use a
  Gaussian copula with a positive-semidefinite projected matrix; independent draws remain available
  as a comparison mode and the realised Spearman correlation is shown for every declared pair.
- **Counterfactual framing** — no intervention vs proposed design vs selected alternatives under
  current, wet-extreme and dry-extreme climate frames, with the no-intervention stress offset shown
  separately and labelled as a demo screening value.
- **Geographic transferability** — every evidence edge is classified as Nepal, South Asia/HKH,
  global, other region or unstated and weighted before scoring. Foreign evidence is down-weighted,
  never treated as automatically applicable, and each pathway carries a transferability summary.
- **Independent validation** — blinded CSV export, reviewer import with upsert, expert consensus,
  precision, recall, F1, false-positive rate, Cohen's and Fleiss' kappa, per-reviewer agreement.
  Nothing is seeded: an assessment with no uploaded reviews shows an explicit empty state.
- **Alternative comparison** — 2–8 design alternatives scored on shared objectives with a Pareto
  set, trade-off summary and stored comparison history.
- **Evidence explorer** — searchable/filterable library, record detail with abstract, cited graph
  edges and extracted chunks; PDF/TXT/Markdown/CSV ingestion with duplicate-hash detection.
- **Reports** — report list plus a print-ready report view assembled live from persisted results.
  PDF export uses the browser print dialog; no server-side rendering dependency.
- **Methods** — documented pipeline, scoring factors, scenario engine, known limits and live
  runtime status.
- **Role-based access** — optional environment-gated authentication with signed HttpOnly session
  cookies and viewer / analyst / admin permissions enforced by request method.

### Nepal-first demo cases

Five seeded assessments with real coordinates and category-aware simulation profiles:

| Case | Family | Location |
| --- | --- | --- |
| Community forest restoration | Forest & watershed | Middle Hills, Kavre |
| Karnali run-of-river hydropower | Hydropower | Karnali Basin |
| Terai flood embankment reinforcement | Flood & embankment | Terai floodplain |
| Kathmandu Valley drainage upgrade | Urban drainage & cooling | Kathmandu Valley |
| Himalayan road corridor | Roads & slope stability | Karnali Province |

Terai flood adaptation, Kathmandu Valley drainage and Himalayan road development all produce
pathways. Drainage and road cases deliberately rely on labelled inferred bridges where the curated
literature is thin; they are honest about weak evidence rather than padded with fake citations.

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

First start creates `backend/data/paradox.db`, seeds the demo workspace and runs pathway discovery
for the seeded assessments. API docs: http://127.0.0.1:8000/docs

For a reproducible clean install or CI seeding:

```powershell
python scripts/seed_workspace.py --reset --benchmark
```

The script drops and rebuilds the workspace, reports record counts and runs the curation benchmark.

```powershell
# 2. Frontend (separate terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` to port 8000. The app works fully
local: deterministic hash embeddings, rule-based extraction and the Monte Carlo engine run without
any provider.

### Production-style single process

```powershell
cd frontend; npm run build
cd ..\backend; python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The backend serves `frontend/dist` when it exists. Open http://127.0.0.1:8000.

### Docker

```powershell
docker compose up --build
# http://127.0.0.1:8000
```

The SQLite database persists in the `paradox_data` volume. The root `.env` is excluded from the
image context and repository; secrets belong in the process environment or an untracked `.env`.

### Production deployment

Setting `PARADOX_ENV=production` makes the backend **fail closed**. The process refuses to start
unless all three conditions hold:

1. `PARADOX_AUTH_ENABLED=true` — every non-public API route requires a signed session.
2. `PARADOX_SESSION_SECRET` is at least 32 characters — generate one with
   `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
3. `PARADOX_COOKIE_SECURE=true` — sessions are only sent over HTTPS.

Docker Compose already sets `PARADOX_ENV=production` and requires `PARADOX_AUTH_USERS` plus
`PARADOX_SESSION_SECRET` before it will start:

```powershell
# In .env (untracked) or the shell environment:
# PARADOX_AUTH_USERS=[{"username":"admin","password":"change-me","role":"admin"}]
# PARADOX_SESSION_SECRET=<32+ random characters>
docker compose up --build
```

Terminate TLS at a reverse proxy (Caddy, nginx, or a cloud load balancer) in front of the
container. The app never stores passwords in the database; users live only in
`PARADOX_AUTH_USERS`, and rotating that variable invalidates sessions on the next request.

Production checklist:

- [ ] `PARADOX_ENV=production`
- [ ] `PARADOX_AUTH_ENABLED=true` with real `PARADOX_AUTH_USERS`
- [ ] `PARADOX_SESSION_SECRET` set to 32+ random characters, not the template value
- [ ] HTTPS in front of the app, `PARADOX_COOKIE_SECURE=true`
- [ ] `.env` untracked (`git check-ignore .env` prints a match)
- [ ] Database volume backed up; `backend/data/*.db` never committed

---

## Routes

| Route | Page |
| --- | --- |
| `/` | Redirects to `/dashboard` |
| `/dashboard` | Workspace overview, real metrics, Nepal site map |
| `/assessments` | Proposal register with search and filters |
| `/assessments/new` | Guided intervention intake and extraction review |
| `/assessments/:id` | Assessment workspace (`?tab=overview\|pathways\|risk\|scenarios\|alternatives\|evidence\|report`) |
| `/graph` | Causal graph explorer and gap analysis |
| `/scenario-lab` | Standalone scenario laboratory (`?assessment=<id>`) |
| `/validation` | Independent expert validation (`?assessment=<id>`) |
| `/evidence` | Evidence explorer (`?doc=<id>`) |
| `/reports` | Report register |
| `/reports/:id` | Print-ready report |
| `/methods` | Methods, scoring and limitations |

The graph explorer, scenario lab and report view are lazy-loaded routes.

---

## Configuration

Copy `.env.example` to `.env` at the repository root (or `backend/.env`). All settings are optional.

| Variable | Default | Purpose |
| --- | --- | --- |
| `PARADOX_ENV` | `development` | `production` enables fail-closed startup checks |
| `PARADOX_DATABASE_URL` | SQLite at `backend/data/paradox.db` | SQLAlchemy URL; PostgreSQL supported |
| `PARADOX_SEED_DEMO` | `true` | Seed the curated demo workspace idempotently |
| `PARADOX_RESEARCH_ENABLED` | `true` | Live evidence retrieval for new assessments |
| `PARADOX_RESEARCH_TIMEOUT_SECONDS` | `12` | Per-request timeout for each free retrieval adapter |
| `PARADOX_RESEARCH_CACHE_TTL_HOURS` | `168` | How long raw retrieval responses stay cached in SQLite |
| `PARADOX_RESEARCH_MAX_PAPERS` | `8` | Literature records kept per research run |
| `PARADOX_RESEARCH_CONTACT_EMAIL` | empty | Optional contact string in retrieval user agents |
| `PARADOX_LLM_BASE_URL` | empty | OpenAI-compatible base URL (e.g. `http://localhost:11434/v1`) |
| `PARADOX_LLM_API_KEY` | empty | Provider key; local Ollama accepts any non-empty value |
| `PARADOX_LLM_MODEL` | empty | Model name; all three LLM variables must be set to activate |
| `PARADOX_LLM_TIMEOUT_SECONDS` | `30` | Provider request timeout before local fallback |
| `PARADOX_LLM_MAX_TOKENS` | `4096` | Response budget; raise for thinking models |
| `PARADOX_LLM_EXTRACTION_CHUNKS` | `8` | Upload chunks sent to the provider; remainder stays unextracted and is reported |
| `PARADOX_LLM_EXTRACTION_BUDGET_SECONDS` | `60` | Wall-clock ceiling for one upload's provider extraction pass |
| `PARADOX_EMBEDDING_BACKEND` | `hash` | `hash` (offline) or `sentence-transformers` (optional extra) |
| `PARADOX_MAX_PATHWAY_HOPS` | `5` | Maximum simple-path length |
| `PARADOX_MAX_CANDIDATE_PATHS` | `40` | Enumeration and storage cap |
| `PARADOX_AUTH_ENABLED` | `false` | Enable session authentication and role checks |
| `PARADOX_AUTH_USERS` | empty | JSON array or object of `username` / `password` / `role` / `display_name` |
| `PARADOX_SESSION_SECRET` | ephemeral | HMAC key for session cookies; required for durable sessions |
| `PARADOX_SESSION_TTL_HOURS` | `12` | Session lifetime |
| `PARADOX_COOKIE_SECURE` | env-based | Send cookies only over HTTPS; set `false` for local HTTP |

Environment prefix remains `PARADOX_*` for compatibility with existing deployments.

**Authentication:** disabled by default for local demonstration. When enabled, `/api/health` and
`/api/auth/*` stay public; every other API route requires a signed session. `GET` requires the
viewer role, writes (POST/PATCH/PUT) require analyst, and `DELETE` requires admin. Users exist only
in the environment — there is no user table, registration endpoint or password reset flow. Removing
a user or changing a role invalidates existing sessions on the next request.

**AI role:** extraction is the only stage that may call a language model. Providers must be
OpenAI-compatible and are configured exclusively through environment variables. The model never
performs pathway scoring, simulation arithmetic, risk aggregation, comparison or report assembly —
those are deterministic Python services. One optional, bounded LLM call during research may propose
relationships, but a proposal is accepted only when its supporting sentence exists verbatim in the
retrieved material; every accepted item is marked for expert review. If no provider is configured,
deterministic local extraction runs and every page remains functional.

**Live research sources:** OpenStreetMap Nominatim (geocoding), NASA POWER (MERRA-2 reanalysis
climatology) and OpenAlex with Crossref fallback (literature metadata and abstracts). All are free
and keyless; no paid service is required. Research failures are recorded per stage and never block
assessment creation. A run with insufficient evidence is labelled `complete_limited` and lists its
gaps. The suggested rainfall factor is a transparent heuristic,
`clamp(annual_precipitation_mm / 1200, 0.5, 1.5)`, applied only when the scenario request leaves the
factor at its default `1.0`; the effective value is written into simulation provenance.

---

## Architecture

```text
backend/
  app/
    api/          analyses, dashboard, documents, graph, reports, research, simulations, rag,
                  validation, auth
    services/     extraction, ingestion, upd, simulation, optimization, risk, validation,
                  auth, seed, llm, research/{adapters,pipeline}
    models.py     SQLAlchemy models (analyses, paths, documents, chunks, runs, reviews,
                  research runs and retrieval cache)
    schemas.py    Pydantic API contracts and validation
    database.py   engine, session, idempotent migrations
  tests/          83 tests covering API, simulation, uncertainty, counterfactuals,
                  transferability, validation, auth, UPD, graph, demo data and live
                  research retrieval, degradation and provenance
frontend/
  src/
    pages/        Dashboard, Assessments, NewAssessment, Login, Validation,
                  workspace/*, GraphExplorer, ScenarioLab, EvidenceExplorer,
                  Reports, ReportView, Methods
    components/   Layout, GraphCanvas, NepalMap, ScenarioWorkbench, charts, ui, Icons
    lib/          typed API client, types, auth context, formatters, hooks
    assets/       simplified Nepal district GeoJSON
```

Pipeline: intake → live research (understand → locate → climate → literature → validate → extract) →
review and approval → bounded pathway discovery (2–5 hops, capped) → evidence-linked scoring and
classification → risk screening → seeded scenario stress test → Pareto comparison → report assembly.
Every stage persists its inputs and outputs, and the graph version is stored so demo data can be
re-seeded without duplicating records. Research-derived graph edges are scoped to the assessment they
were retrieved for and never leak into unrelated analyses.

---

## Testing

```powershell
cd backend
python -m pytest -q

cd ..\frontend
npm run build
```

Backend tests assert category-aware indicators, pathway requirements for all seeded analyses, graph
size and inferred-edge counts, dashboard metrics and demo-data idempotency. New suites cover
correlated versus independent uncertainty, climate counterfactual frames, geographic transfer
weights, blinded validation CSV round-trips and kappa math, and session/token/role enforcement. Live
research tests cover total retrieval failure, rate limits, invalid URLs, duplicate DOIs, missing and
stale dates, geographic mismatch, conflicting claims, rejected provider proposals, malformed provider
responses, disabled research, cache expiry, graph scoping and verification that retrieved climate
values change simulation inputs. The frontend build runs TypeScript checks before Vite bundling. CI
runs all three jobs on every push.

---

## Known limitations

- Graph relationships are curated from abstracts, not expert-validated for any site.
- Inferred bridges are explicit placeholders requiring local verification.
- Absence of an adverse pathway is not evidence of safety; search is bounded and the graph is
  incomplete.
- Scenario ranges are demo estimates; indicators are simple deterministic formulas, not calibrated
  hydrological, ecosystem or geotechnical models.
- Research retrieval covers free public sources only. Eligibility, local applicability and source
  quality still require expert judgement; retrieval is not independent replication.
- NASA POWER values are gridded reanalysis climatology, not live gauge measurements. Observation
  latency and grid-cell mismatch apply.
- Budget, duration and target population are proposal metadata and never enter scoring.
- Scores are ranking indices, not probabilities, expected loss or investment risk.
- ADAPT-X supports screening; it does not replace environmental impact assessment, engineering
  design or expert review.
