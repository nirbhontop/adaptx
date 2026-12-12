"""PARADOX FastAPI application entrypoint."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.orm import Session

from .api import analyses, dashboard, documents, graph, rag, simulations
from .config import settings
from .database import SessionLocal, get_db, init_db
from .models import Analysis, Document, Pathway, Relationship
from .schemas import HealthResponse, SystemStatus
from .services.seed import seed_demo_data

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


def _seed_if_enabled() -> None:
    if not settings.demo_data_enabled:
        logger.info("Demo seeding disabled (PARADOX_SEED_DEMO=false).")
        return
    db = SessionLocal()
    try:
        counts = seed_demo_data(db)
        logger.info("Workspace ready: %s", counts)
    except Exception:
        logger.exception("Demo seeding failed; the API will start with the existing database.")
        db.rollback()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    _seed_if_enabled()
    logger.info(
        "PARADOX v%s starting | extraction=%s | embeddings=%s | db=%s",
        settings.version,
        settings.llm_mode,
        settings.embedding_mode,
        "sqlite" if settings.is_sqlite else "postgresql",
    )
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description=(
        "Climate intervention research platform: evidence graph, unknown pathway discovery, "
        "Monte Carlo scenario lab and Pareto alternative comparison. "
        "Outputs are hypotheses, not verified discoveries."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents.router)
app.include_router(graph.router)
app.include_router(analyses.router)
app.include_router(rag.router)
app.include_router(simulations.router)
app.include_router(dashboard.router)


@app.get("/api/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    database = "sqlite" if settings.is_sqlite else "postgresql"
    try:
        from sqlalchemy import text

        from .database import engine

        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        status = "ok"
    except Exception:
        status = "degraded"
    return HealthResponse(status=status, database=database, version=settings.version)


@app.get("/api/system/status", response_model=SystemStatus, tags=["system"])
def system_status(db: Session = Depends(get_db)) -> SystemStatus:
    return SystemStatus(
        name=settings.app_name,
        version=settings.version,
        environment=settings.environment,
        llm_mode=settings.llm_mode,
        llm_model=settings.llm_model or None,
        embedding_mode=settings.embedding_mode,
        embedding_model=settings.embedding_model
        if settings.embedding_mode.startswith("sentence")
        else f"hash-{settings.embedding_dimensions}",
        database="sqlite" if settings.is_sqlite else "postgresql",
        demo_data_enabled=settings.demo_data_enabled,
        document_count=db.query(func.count(Document.id)).scalar() or 0,
        relationship_count=db.query(func.count(Relationship.id)).scalar() or 0,
        pathway_count=db.query(func.count(Pathway.id)).scalar() or 0,
        inferred_edge_count=(
            db.query(func.count(Relationship.id))
            .filter(Relationship.is_inferred.is_(True))
            .scalar()
            or 0
        ),
        disclaimer=(
            "PARADOX produces evidence-linked hypotheses for expert review. "
            "It does not establish proven causal discoveries."
        ),
    )


@app.get("/api/system/modes", tags=["system"])
def system_modes() -> dict[str, str | bool | int]:
    return {
        "llm_mode": settings.llm_mode,
        "llm_configured": settings.llm_configured,
        "embedding_mode": settings.embedding_mode,
        "demo_data_enabled": settings.demo_data_enabled,
        "max_pathway_hops": settings.max_pathway_hops,
        "max_candidate_paths": settings.max_candidate_paths,
    }


if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        candidate = (FRONTEND_DIST / full_path).resolve()
        if (
            full_path
            and candidate.is_file()
            and FRONTEND_DIST in candidate.parents
        ):
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
else:

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {
            "name": settings.app_name,
            "version": settings.version,
            "api": "/api/health",
            "docs": "/docs",
            "frontend": "not built — run `npm run build` in frontend/",
        }
