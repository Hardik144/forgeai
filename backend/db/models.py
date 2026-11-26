"""SQLAlchemy ORM models for ForgeAI projects, documents, runs, evaluations, optimization, and events."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    business_brief: Mapped[str] = mapped_column(Text, nullable=False, default="")
    domain: Mapped[str] = mapped_column(String(120), nullable=False, default="Unclassified")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    documents: Mapped[list["Document"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    runs: Mapped[list["FactoryRun"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    requirements_records: Mapped[list["RequirementsRecord"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    safe_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    extension: Mapped[str] = mapped_column(String(20), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="processed")
    indexing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    project: Mapped["Project"] = relationship(back_populates="documents")


class FactoryRun(Base):
    __tablename__ = "factory_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    current_stage: Mapped[str] = mapped_column(String(64), nullable=False, default="queued")
    execution_mode: Mapped[str] = mapped_column(String(40), nullable=False, default="deterministic_fallback")
    configured_provider: Mapped[str] = mapped_column(String(64), nullable=False, default="openai_compatible")
    active_provider: Mapped[str] = mapped_column(String(64), nullable=False, default="none")
    initial_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    best_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    best_iteration: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    iterations_executed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    eval_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    eval_passed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    eval_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    readiness_status: Mapped[str] = mapped_column(String(100), nullable=False, default="Pending")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    artifact_dir: Mapped[str] = mapped_column(Text, nullable=False, default="")
    index_dir: Mapped[str] = mapped_column(Text, nullable=False, default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    project: Mapped["Project"] = relationship(back_populates="runs")
    agent_definitions: Mapped[list["AgentDefinitionRecord"]] = relationship(back_populates="run", cascade="all, delete-orphan")
    evaluation_cases: Mapped[list["EvaluationCaseRecord"]] = relationship(back_populates="run", cascade="all, delete-orphan")
    evaluation_results: Mapped[list["EvaluationResultRecord"]] = relationship(back_populates="run", cascade="all, delete-orphan")
    optimization_iterations: Mapped[list["OptimizationIterationRecord"]] = relationship(back_populates="run", cascade="all, delete-orphan")
    events: Mapped[list["RunEvent"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class RequirementsRecord(Base):
    __tablename__ = "requirements"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    run_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    clarification_questions_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    clarification_answers_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    requirements_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    groundability_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    project: Mapped["Project"] = relationship(back_populates="requirements_records")


class AgentDefinitionRecord(Base):
    __tablename__ = "agent_definitions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("factory_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    agent_name: Mapped[str] = mapped_column(String(200), nullable=False)
    definition_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    run: Mapped["FactoryRun"] = relationship(back_populates="agent_definitions")


class EvaluationCaseRecord(Base):
    __tablename__ = "evaluation_cases"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("factory_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    test_id: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    expected_behavior: Mapped[str] = mapped_column(Text, nullable=False)
    expected_facts_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    expected_sources_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    evaluation_criteria: Mapped[str] = mapped_column(Text, nullable=False, default="")

    run: Mapped["FactoryRun"] = relationship(back_populates="evaluation_cases")


class EvaluationResultRecord(Base):
    __tablename__ = "evaluation_results"

    id: Mapped[str] = mapped_column(String(96), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("factory_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    iteration: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    test_id: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    composite_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    answer_correctness: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    grounding_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    citation_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    refusal_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    retrieval_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    agent_answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    retrieved_sources_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    cited_sources_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    tools_used_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    refused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    failure_category: Mapped[str | None] = mapped_column(String(40), nullable=True)
    failure_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    judge_mode: Mapped[str] = mapped_column(String(48), nullable=False, default="deterministic_hybrid")

    run: Mapped["FactoryRun"] = relationship(back_populates="evaluation_results")


class OptimizationIterationRecord(Base):
    __tablename__ = "optimization_iterations"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("factory_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    iteration: Mapped[int] = mapped_column(Integer, nullable=False)
    failure_category: Mapped[str] = mapped_column(String(40), nullable=False)
    root_cause: Mapped[str] = mapped_column(Text, nullable=False)
    failed_test_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    config_before_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    config_after_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    change_made: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    previous_score: Mapped[float] = mapped_column(Float, nullable=False)
    new_score: Mapped[float] = mapped_column(Float, nullable=False)
    score_delta: Mapped[float] = mapped_column(Float, nullable=False)
    kept_change: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    run: Mapped["FactoryRun"] = relationship(back_populates="optimization_iterations")


class RunEvent(Base):
    __tablename__ = "run_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), ForeignKey("factory_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    run: Mapped["FactoryRun"] = relationship(back_populates="events")
