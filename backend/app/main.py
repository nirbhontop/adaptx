"""ADAPT-X FastAPI application entrypoint."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.orm import Session

from .api import (
    analyses,
    auth,
    dashboard,
    documents,
    graph,
    rag,
    reports,
    research,
    simulations,
    validation,
)
from .config import Settings, settings
from .database import SessionLocal, get_db, init_db
from .models import Analysis, Document, Pathway, Relationship
from .schemas import HealthResponse, SystemStatus
from .services.auth import (
    COOKIE_NAME,
    PUBLIC_API_PATHS,
    decode_token,
    parse_users,
    required_role,
    role_allows,
)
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


def _production_config_errors(config: Settings) -> list[str]:
    """Fail closed when a production process would be exposed without access control."""
    if config.environment.strip().lower() != "production":
        return []
    errors: list[str] = []
    if not config.auth_enabled:
        errors.append(
            "PARADOX_AUTH_ENABLED must be true in production; the API exposes write "
            "operations and document uploads."
        )
    if len(config.session_secret.strip()) < 32:
        errors.append(
            "PARADOX_SESSION_SECRET must contain at least 32 characters in production."
        )
    if not config.cookie_secure:
        errors.append(
            "PARADOX_COOKIE_SECURE must be true in production (serve the app over HTTPS)."
        )
    return errors


@asynccontextmanager
async def lifespan(_app: FastAPI):
    production_errors = _production_config_errors(settings)
    if production_errors:
        raise RuntimeError(
            "Unsafe production configuration:\n- " + "\n- ".join(production_errors)
        )
    init_db()
    _seed_if_enabled()
    if settings.auth_enabled and not parse_users():
        logger.error(
            "Authentication is enabled but PARADOX_AUTH_USERS has no valid users. "
            "All protected requests will be rejected."
        )
    logger.info(
        "ADAPT-X v%s starting | extraction=%s | embeddings=%s | db=%s | auth=%s",
        settings.version,
        settings.llm_mode,
        settings.embedding_mode,
        "sqlite" if settings.is_sqlite else "postgresql",
        "enabled" if settings.auth_enabled else "disabled",
    )
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description=(
        "AI-powered climate adaptation stress tester: intervention intake, evidence graph, "
        "causal pathway discovery, risk screening, Monte Carlo scenario lab, alternative "
        "comparison and decision-support reports. Outputs are hypotheses, not verified discoveries."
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


@app.middleware("http")
async def auth_guard(request: Request, call_next):
    """Environment-gated session check with method-based role enforcement."""
    path = request.url.path
    if (
        not settings.auth_enabled
        or not path.startswith("/api/")
        or request.method == "OPTIONS"
        or path in PUBLIC_API_PATHS
    ):
        return await call_next(request)
    user = decode_token(request.cookies.get(COOKIE_NAME))
    if user is None:
        return JSONResponse(
            status_code=401,
            content={"detail": "Authentication required. Sign in to continue."},
        )
    required = required_role(request.method)
    if not role_allows(user.role, required):
        return JSONResponse(
            status_code=403,
            content={
                "detail": (
                    f"This action requires the {required} role; "
                    f"your session has the {user.role} role."
                )
            },
        )
    request.state.user = user
    return await call_next(request)


app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(graph.router)
app.include_router(analyses.router)
app.include_router(rag.router)
app.include_router(simulations.router)
app.include_router(dashboard.router)
app.include_router(reports.router)
app.include_router(validation.router)
app.include_router(research.router)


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
            "ADAPT-X produces evidence-linked hypotheses for expert review. "
            "It does not establish proven causal discoveries, and demo simulation "
            "ranges are not local measurements."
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
            "frontend": "not built - run `npm run build` in frontend/",
        }
