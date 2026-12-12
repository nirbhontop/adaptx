"""Persistent domain model for PARADOX."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, LargeBinary, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    authors: Mapped[list[str]] = mapped_column(JSON, default=list)
    year: Mapped[int | None] = mapped_column(Integer)
    venue: Mapped[str | None] = mapped_column(String(256))
    doi: Mapped[str | None] = mapped_column(String(256), index=True)
    url: Mapped[str | None] = mapped_column(String(1024))
    abstract: Mapped[str] = mapped_column(Text, default="")
    source_type: Mapped[str] = mapped_column(String(48), default="journal_article")
    license: Mapped[str | None] = mapped_column(String(256))
    access_url: Mapped[str | None] = mapped_column(String(1024))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    ingestion_status: Mapped[str] = mapped_column(String(32), default="ready")
    file_path: Mapped[str | None] = mapped_column(String(1024))
    page_count: Mapped[int | None] = mapped_column(Integer)
    document_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="Chunk.chunk_index"
    )
    relationships: Mapped[list["Relationship"]] = relationship(back_populates="document")


class Chunk(Base):
    __tablename__ = "chunks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    page: Mapped[str | None] = mapped_column(String(64))
    paragraph: Mapped[int | None] = mapped_column(Integer)
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary)
    embedding_model: Mapped[str] = mapped_column(String(256), default="hash-384")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    document: Mapped[Document] = relationship(back_populates="chunks")


class Node(Base):
    __tablename__ = "nodes"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    label: Mapped[str] = mapped_column(String(256), nullable=False)
    node_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list)
    geo_scope: Mapped[str] = mapped_column(String(256), default="global")
    is_adverse: Mapped[bool] = mapped_column(Boolean, default=False)
    node_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Relationship(Base):
    __tablename__ = "relationships"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_node_id: Mapped[str] = mapped_column(ForeignKey("nodes.id"), index=True)
    target_node_id: Mapped[str] = mapped_column(ForeignKey("nodes.id"), index=True)
    relation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    polarity: Mapped[int] = mapped_column(Integer, default=1)
    description: Mapped[str] = mapped_column(Text, default="")
    evidence_class: Mapped[str] = mapped_column(String(48), default="association")
    evidence_strength: Mapped[str] = mapped_column(String(32), default="limited")
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    document_id: Mapped[str | None] = mapped_column(
        ForeignKey("documents.id"), nullable=True, index=True
    )
    chunk_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    page_ref: Mapped[str | None] = mapped_column(String(128))
    excerpt: Mapped[str] = mapped_column(Text, default="")
    conditions: Mapped[list[str]] = mapped_column(JSON, default=list)
    geo_scope: Mapped[str] = mapped_column(String(256), default="global")
    temporal_scope: Mapped[str] = mapped_column(String(256), default="unspecified")
    time_lag_years: Mapped[float | None] = mapped_column(Float)
    contradicting_evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    is_inferred: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    relationship_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    document: Mapped[Document | None] = relationship(back_populates="relationships")
    source_node: Mapped[Node] = relationship(foreign_keys=[source_node_id])
    target_node: Mapped[Node] = relationship(foreign_keys=[target_node_id])


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    intervention_text: Mapped[str] = mapped_column(Text, nullable=False)
    intervention_type: Mapped[str] = mapped_column(String(64), default="unclassified")
    matched_intervention_node_id: Mapped[str | None] = mapped_column(String(128))
    location: Mapped[str] = mapped_column(String(256), default="Nepal")
    country: Mapped[str] = mapped_column(String(128), default="Nepal")
    geo_scope: Mapped[str] = mapped_column(String(256), default="Nepal")
    intended_benefits: Mapped[list[str]] = mapped_column(JSON, default=list)
    ecosystems: Mapped[list[str]] = mapped_column(JSON, default=list)
    environmental_variables: Mapped[list[str]] = mapped_column(JSON, default=list)
    affected_populations: Mapped[list[str]] = mapped_column(JSON, default=list)
    time_horizon_years: Mapped[int] = mapped_column(Integer, default=20)
    estimated_budget_npr: Mapped[float | None] = mapped_column(Float)
    implementation_duration_years: Mapped[int | None] = mapped_column(Integer)
    target_population: Mapped[int | None] = mapped_column(Integer)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    assumptions: Mapped[list[str]] = mapped_column(JSON, default=list)
    extraction_mode: Mapped[str] = mapped_column(String(48), default="deterministic-local")
    extraction_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    research_run_id: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    pathways: Mapped[list["Pathway"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan"
    )
    scenario_runs: Mapped[list["ScenarioRun"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan"
    )


class Pathway(Base):
    __tablename__ = "pathways"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    analysis_id: Mapped[str] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    node_sequence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    edge_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    hops: Mapped[int] = mapped_column(Integer, default=0)
    score: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    classification: Mapped[str] = mapped_column(String(64), default="insufficient_evidence")
    factor_scores: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    explanation: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    counterevidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    unsupported_edges: Mapped[list[str]] = mapped_column(JSON, default=list)
    review_status: Mapped[str] = mapped_column(String(32), default="unreviewed")
    reviewer_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    analysis: Mapped[Analysis] = relationship(back_populates="pathways")


class ScenarioRun(Base):
    __tablename__ = "scenario_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    analysis_id: Mapped[str] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(256), default="Scenario")
    kind: Mapped[str] = mapped_column(String(48), default="intervention")
    inputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    results: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    uncertainty: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    assumptions: Mapped[list[str]] = mapped_column(JSON, default=list)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    analysis: Mapped[Analysis] = relationship(back_populates="scenario_runs")


class ComparisonRun(Base):
    __tablename__ = "comparison_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    analysis_id: Mapped[str] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), index=True
    )
    results: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    assumptions: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="")
    entity_id: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ValidationReview(Base):
    __tablename__ = "validation_reviews"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    analysis_id: Mapped[str] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), index=True
    )
    pathway_id: Mapped[str] = mapped_column(
        ForeignKey("pathways.id", ondelete="CASCADE"), index=True
    )
    reviewer: Mapped[str] = mapped_column(String(160), nullable=False)
    affiliation: Mapped[str] = mapped_column(String(256), default="")
    decision: Mapped[str] = mapped_column(String(24), default="uncertain")
    confidence: Mapped[int] = mapped_column(Integer, default=3)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ResearchRun(Base):
    """One live evidence retrieval and analysis pass for a proposed assessment."""

    __tablename__ = "research_runs"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    analysis_id: Mapped[str | None] = mapped_column(String(48), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    stage: Mapped[str] = mapped_column(String(64), default="queued")
    stages: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    request: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    draft: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    relationships: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    climate: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    simulation_inputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    missing: Mapped[list[str]] = mapped_column(JSON, default=list)
    notes: Mapped[list[str]] = mapped_column(JSON, default=list)
    failures: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    cache_hits: Mapped[int] = mapped_column(Integer, default=0)
    llm_mode: Mapped[str] = mapped_column(String(48), default="deterministic-local")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ResearchCache(Base):
    """TTL cache for external retrieval responses and derived research payloads."""

    __tablename__ = "research_cache"

    key: Mapped[str] = mapped_column(String(256), primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
