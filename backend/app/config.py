"""Runtime configuration for ADAPT-X.

The PARADOX_* environment prefix is retained for compatibility with existing
deployments. All secrets and provider choices come from environment variables.
The app is fully functional in local mode with no external model provider.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


def _load_dotenv(path: Path) -> None:
    """Small dependency-free .env reader (does not overwrite real env vars)."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BASE_DIR.parent / ".env")
_load_dotenv(BASE_DIR / ".env")


def _csv(name: str, default: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    app_name: str = "ADAPT-X"
    version: str = "1.0.0"
    environment: str = os.getenv("PARADOX_ENV", "development")
    database_url: str = os.getenv(
        "PARADOX_DATABASE_URL", f"sqlite:///{(DATA_DIR / 'paradox.db').as_posix()}"
    )
    data_dir: Path = DATA_DIR
    upload_dir: Path = DATA_DIR / "uploads"
    cors_origins: list[str] = field(
        default_factory=lambda: _csv(
            "PARADOX_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080",
        )
    )

    # Optional OpenAI-compatible LLM provider. Leaving these blank keeps the
    # deterministic local scientific pipeline active and visible in the UI.
    llm_base_url: str = os.getenv("PARADOX_LLM_BASE_URL", "").rstrip("/")
    llm_api_key: str = os.getenv("PARADOX_LLM_API_KEY", "")
    llm_model: str = os.getenv("PARADOX_LLM_MODEL", "")
    llm_timeout_seconds: float = float(os.getenv("PARADOX_LLM_TIMEOUT_SECONDS", "30"))
    llm_max_tokens: int = int(os.getenv("PARADOX_LLM_MAX_TOKENS", "4096"))
    # Bound provider extraction per upload so one document cannot hold a request
    # for many minutes. Remaining chunks stay unextracted and are reported.
    llm_extraction_chunks: int = int(os.getenv("PARADOX_LLM_EXTRACTION_CHUNKS", "8"))
    llm_extraction_budget_seconds: float = float(
        os.getenv("PARADOX_LLM_EXTRACTION_BUDGET_SECONDS", "60")
    )

    # Embeddings: "hash" is deterministic and offline; "sentence-transformers"
    # is optional and activates only when the package/model is installed.
    embedding_backend: str = os.getenv("PARADOX_EMBEDDING_BACKEND", "hash")
    embedding_model: str = os.getenv(
        "PARADOX_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
    )
    embedding_dimensions: int = int(os.getenv("PARADOX_EMBEDDING_DIMENSIONS", "384"))

    chunk_chars: int = int(os.getenv("PARADOX_CHUNK_CHARS", "1100"))
    chunk_overlap: int = int(os.getenv("PARADOX_CHUNK_OVERLAP", "150"))
    max_pathway_hops: int = int(os.getenv("PARADOX_MAX_PATHWAY_HOPS", "5"))
    max_candidate_paths: int = int(os.getenv("PARADOX_MAX_CANDIDATE_PATHS", "40"))

    demo_data_enabled: bool = os.getenv("PARADOX_SEED_DEMO", "true").lower() == "true"

    # Live evidence research. Retrieval is free and keyless; every adapter can
    # fail independently without blocking assessment creation.
    research_enabled: bool = os.getenv("PARADOX_RESEARCH_ENABLED", "true").lower() == "true"
    research_timeout_seconds: float = float(os.getenv("PARADOX_RESEARCH_TIMEOUT_SECONDS", "12"))
    research_cache_ttl_hours: int = int(os.getenv("PARADOX_RESEARCH_CACHE_TTL_HOURS", "168"))
    research_max_papers: int = int(os.getenv("PARADOX_RESEARCH_MAX_PAPERS", "8"))
    research_contact_email: str = os.getenv("PARADOX_RESEARCH_CONTACT_EMAIL", "")

    # Optional authentication. Off by default for local demonstration; switch on
    # with PARADOX_AUTH_ENABLED=true and provide users as JSON in
    # PARADOX_AUTH_USERS=[{"username":"...","password":"...","role":"admin",
    # "display_name":"..."}]. Passwords live only in the environment.
    auth_enabled: bool = os.getenv("PARADOX_AUTH_ENABLED", "false").lower() == "true"
    auth_users_json: str = os.getenv("PARADOX_AUTH_USERS", "")
    session_secret: str = os.getenv("PARADOX_SESSION_SECRET", "")
    session_ttl_hours: int = int(os.getenv("PARADOX_SESSION_TTL_HOURS", "12"))
    cookie_secure: bool = os.getenv(
        "PARADOX_COOKIE_SECURE",
        "true" if os.getenv("PARADOX_ENV", "development") == "production" else "false",
    ).lower() == "true"

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_base_url and self.llm_model and self.llm_api_key)

    @property
    def llm_mode(self) -> str:
        return "provider" if self.llm_configured else "deterministic-local"

    @property
    def embedding_mode(self) -> str:
        return self.embedding_backend

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


settings = Settings()

settings.upload_dir.mkdir(parents=True, exist_ok=True)
