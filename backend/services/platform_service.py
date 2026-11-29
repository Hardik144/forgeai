"""Platform orchestration service combining SQLite persistence, isolated storage, and ForgeAI engine."""

from __future__ import annotations

import json
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.core.config import get_safe_config_summary, get_settings
from backend.core.llm_client import get_judge_llm_client, get_primary_llm_client, get_provider_telemetry
from backend.core.logging_config import get_logger
from backend.core.security import SecurityValidationError, validate_uploaded_file
from backend.db.database import get_session_factory, init_db
from backend.db.models import (
    AgentDefinitionRecord,
    Document,
    EvaluationCaseRecord,
    EvaluationResultRecord,
    FactoryRun,
    OptimizationIterationRecord,
    Project,
    RequirementsRecord,
    RunEvent,
)
from backend.models.schemas import (
    AgentDefinition,
    ChatResponse,
    ClarificationAnswer,
    ClarificationQuestion,
    EvalDataset,
    EvalTestCase,
    EvaluationScorecard,
    FinalReport,
    GroundabilityReport,
    OptimizationHistory,
    ProcessedDocument,
    RequirementsSpec,
    RetrievalConfig,
)
from engine.adversarial_evaluator import run_adversarial_suite
from engine.agent_generator import generate_agent_definition
from engine.chat_runner import GenericChatRunner
from engine.document_processor import chunk_documents, process_document_file, process_documents_dir
from engine.eval_generator import generate_eval_dataset
from engine.groundability import evaluate_groundability
from engine.intake import build_requirements, generate_clarification_questions
from engine.judge import AutomatedJudge, run_judge_calibration
from engine.optimizer import CriticOptimizer
from engine.regression import compare_scorecards
from engine.reporter import generate_honest_report
from engine.retrieval import HybridRetriever
from tools.registry import get_tool_registry

logger = get_logger("forgeai.platform")

_ALLOWED_ARTIFACT_NAMES = {
    "requirements.json",
    "groundability_report.json",
    "agent_definition.json",
    "evaluation_set.json",
    "evaluation_results.json",
    "optimization_logs.json",
    "scorecards.json",
    "adversarial_results.json",
    "regression_report.json",
    "final_report.md",
    "final_report.json",
}

_INDEX_LOCK = threading.Lock()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _slug_id(prefix: str) -> str:
    return f"{prefix}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"


class PlatformService:
    """Thread-safe platform service backed by SQLite + isolated project directories."""

    def __init__(self, storage_dir: Path | None = None, database_url: str | None = None) -> None:
        settings = get_settings()
        self.storage_dir = Path(storage_dir) if storage_dir else settings.storage_dir
        self.projects_dir = self.storage_dir / "projects"
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.database_url = database_url
        init_db(self.database_url)
        self.SessionLocal = get_session_factory(self.database_url)

    def _project_root(self, project_id: str) -> Path:
        return self.projects_dir / project_id

    def _docs_dir(self, project_id: str) -> Path:
        p = self._project_root(project_id) / "documents"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _indexes_dir(self, project_id: str, run_id: str) -> Path:
        p = self._project_root(project_id) / "indexes" / run_id
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _run_dir(self, project_id: str, run_id: str) -> Path:
        p = self._project_root(project_id) / "runs" / run_id
        p.mkdir(parents=True, exist_ok=True)
        return p

    # ------------------------------------------------------------------
    # System / Provider
    # ------------------------------------------------------------------
    @staticmethod
    def get_provider_status(probe_connection: bool = False) -> dict[str, Any]:
        cfg = get_safe_config_summary()
        primary = get_primary_llm_client()
        judge = get_judge_llm_client()
        connection_check = primary.check_connection(verify_completion=True) if probe_connection else None
        judge_check = (
            judge.check_connection(verify_completion=True)
            if (probe_connection and cfg["judge_llm_configured"])
            else None
        )
        telemetry = get_provider_telemetry()

        active_provider = cfg["active_provider"]
        execution_mode = cfg["execution_mode"]
        actual_llm = cfg["actual_llm_execution"]
        fallback_reason = cfg["fallback_reason"]

        if connection_check is not None:
            if connection_check["reachable"]:
                active_provider = connection_check["active_provider"]
                execution_mode = "live_llm"
                actual_llm = True
                fallback_reason = ""
            else:
                active_provider = "none"
                execution_mode = "deterministic_fallback"
                actual_llm = False
                fallback_reason = connection_check["detail"]
        elif telemetry.get("last_call_succeeded") is False:
            active_provider = "none"
            execution_mode = "deterministic_fallback"
            actual_llm = False
            fallback_reason = telemetry.get("last_error") or fallback_reason

        return {
            "configured_provider": cfg["configured_provider"],
            "configured_model": cfg["configured_model"],
            "model_identifier": cfg["configured_model"],
            "active_provider": active_provider,
            "execution_mode": execution_mode,
            "actual_llm_execution": actual_llm,
            "fallback_reason": fallback_reason,
            "judge_llm_configured": cfg["judge_llm_configured"],
            "judge_provider": cfg.get("judge_llm_provider", cfg["configured_provider"]),
            "judge_model": judge.model if judge.is_configured else "deterministic_hybrid",
            "embedding_backend": cfg["embedding_backend"],
            "max_optimization_iterations": cfg["max_optimization_iterations"],
            "acceptance_score_threshold": cfg["acceptance_score_threshold"],
            "telemetry": telemetry,
            "connection_check": connection_check,
            "judge_connection_check": judge_check,
        }

    @staticmethod
    def list_tools() -> list[dict[str, Any]]:
        return get_tool_registry().list_tools()

    # ------------------------------------------------------------------
    # Projects CRUD
    # ------------------------------------------------------------------
    def create_project(
        self,
        name: str,
        business_brief: str = "",
        domain: str = "Unclassified",
        description: str = "",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        clean_name = name.strip()
        if len(clean_name) < 2:
            raise ValueError("Project name must be at least 2 characters.")
        pid = project_id or _slug_id("proj")
        with self.SessionLocal() as db:
            existing = db.get(Project, pid)
            if existing:
                raise ValueError(f"Project '{pid}' already exists.")
            proj = Project(
                id=pid,
                name=clean_name,
                business_brief=business_brief.strip(),
                domain=domain.strip() or "Unclassified",
                description=description.strip(),
            )
            db.add(proj)
            db.commit()
            db.refresh(proj)
            self._docs_dir(pid)
            return self._serialize_project(db, proj)

    def list_projects(self, search: str = "", status_filter: str = "") -> list[dict[str, Any]]:
        with self.SessionLocal() as db:
            projects = db.query(Project).order_by(desc(Project.updated_at)).all()
            out = [self._serialize_project(db, p) for p in projects]
        if search.strip():
            q = search.strip().lower()
            out = [
                p for p in out
                if q in p["name"].lower() or q in p["domain"].lower() or q in p["business_brief"].lower()
            ]
        if status_filter.strip() and status_filter.lower() != "all":
            sf = status_filter.lower()
            out = [p for p in out if (p.get("latest_run_status") or "").lower() == sf]
        return out

    def get_project(self, project_id: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            proj = db.get(Project, project_id)
            if not proj:
                raise FileNotFoundError(f"Project '{project_id}' not found.")
            data = self._serialize_project(db, proj)
            docs = db.query(Document).filter(Document.project_id == project_id).order_by(Document.created_at).all()
            runs = db.query(FactoryRun).filter(FactoryRun.project_id == project_id).order_by(desc(FactoryRun.created_at)).all()
            req_rec = (
                db.query(RequirementsRecord)
                .filter(RequirementsRecord.project_id == project_id)
                .order_by(desc(RequirementsRecord.updated_at))
                .first()
            )
            events = (
                db.query(RunEvent)
                .filter(RunEvent.project_id == project_id)
                .order_by(desc(RunEvent.id))
                .limit(25)
                .all()
            )
            data["documents"] = [self._serialize_document(d) for d in docs]
            data["runs"] = [self._serialize_run(db, r) for r in runs]
            data["recent_events"] = [self._serialize_event(ev) for ev in events]
            data["has_requirements"] = bool(req_rec and req_rec.requirements_json != "{}")
            return data

    def update_project(
        self,
        project_id: str,
        name: str | None = None,
        business_brief: str | None = None,
        domain: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any]:
        with self.SessionLocal() as db:
            proj = db.get(Project, project_id)
            if not proj:
                raise FileNotFoundError(f"Project '{project_id}' not found.")
            if name is not None:
                if len(name.strip()) < 2:
                    raise ValueError("Project name must be at least 2 characters.")
                proj.name = name.strip()
            if business_brief is not None:
                proj.business_brief = business_brief.strip()
            if domain is not None:
                proj.domain = domain.strip() or proj.domain
            if description is not None:
                proj.description = description.strip()
            proj.updated_at = _utc_now()
            db.commit()
            db.refresh(proj)
            return self._serialize_project(db, proj)

    def delete_project(self, project_id: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            proj = db.get(Project, project_id)
            if not proj:
                raise FileNotFoundError(f"Project '{project_id}' not found.")
            db.delete(proj)
            db.commit()
        root = self._project_root(project_id)
        if root.exists():
            shutil.rmtree(root, ignore_errors=True)
        return {"deleted": True, "project_id": project_id}

    # ------------------------------------------------------------------
    # Documents
    # ------------------------------------------------------------------
    def upload_documents(self, project_id: str, files: list[tuple[str, bytes]]) -> list[dict[str, Any]]:
        if not files:
            raise ValueError("At least one file must be provided.")
        with self.SessionLocal() as db:
            proj = db.get(Project, project_id)
            if not proj:
                raise FileNotFoundError(f"Project '{project_id}' not found.")

            docs_dir = self._docs_dir(project_id)
            results: list[dict[str, Any]] = []
            for raw_name, content in files:
                val = validate_uploaded_file(raw_name, content)
                dest = docs_dir / val.safe_filename
                dest.write_bytes(content)
                try:
                    processed = process_document_file(dest)
                    chunks = chunk_documents([processed], chunk_size=520, chunk_overlap=90)
                    meta = processed.metadata
                    existing = (
                        db.query(Document)
                        .filter(Document.project_id == project_id, Document.safe_filename == val.safe_filename)
                        .first()
                    )
                    doc_id = existing.id if existing else _slug_id("doc")
                    if existing:
                        existing.file_path = str(dest)
                        existing.extension = meta.extension
                        existing.mime_type = meta.mime_type
                        existing.size_bytes = meta.size_bytes
                        existing.page_count = meta.page_count
                        existing.row_count = meta.row_count
                        existing.chunk_count = len(chunks)
                        existing.status = "processed"
                        existing.indexing_status = "ready"
                        existing.error_message = ""
                        existing.is_synthetic = meta.is_synthetic
                        existing.metadata_json = meta.model_dump_json()
                        existing.extracted_text = processed.raw_text
                        rec = existing
                    else:
                        rec = Document(
                            id=doc_id,
                            project_id=project_id,
                            filename=meta.filename,
                            safe_filename=val.safe_filename,
                            file_path=str(dest),
                            extension=meta.extension,
                            mime_type=meta.mime_type,
                            size_bytes=meta.size_bytes,
                            page_count=meta.page_count,
                            row_count=meta.row_count,
                            chunk_count=len(chunks),
                            status="processed",
                            indexing_status="ready",
                            error_message="",
                            is_synthetic=meta.is_synthetic,
                            metadata_json=meta.model_dump_json(),
                            extracted_text=processed.raw_text,
                        )
                        db.add(rec)
                    proj.updated_at = _utc_now()
                    db.commit()
                    db.refresh(rec)
                    results.append(self._serialize_document(rec))
                except Exception as exc:
                    raise SecurityValidationError(f"Failed to parse '{val.safe_filename}': {exc}") from exc
            return results

    def list_documents(self, project_id: str) -> list[dict[str, Any]]:
        with self.SessionLocal() as db:
            if not db.get(Project, project_id):
                raise FileNotFoundError(f"Project '{project_id}' not found.")
            docs = db.query(Document).filter(Document.project_id == project_id).order_by(Document.created_at).all()
            return [self._serialize_document(d) for d in docs]

    def get_document(self, document_id: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            doc = db.get(Document, document_id)
            if not doc:
                raise FileNotFoundError(f"Document '{document_id}' not found.")
            return self._serialize_document(doc)

    def get_document_preview(self, document_id: str, max_chars: int = 8000) -> dict[str, Any]:
        with self.SessionLocal() as db:
            doc = db.get(Document, document_id)
            if not doc:
                raise FileNotFoundError(f"Document '{document_id}' not found.")
            text = doc.extracted_text or ""
            return {
                "id": doc.id,
                "project_id": doc.project_id,
                "filename": doc.filename,
                "mime_type": doc.mime_type,
                "page_count": doc.page_count,
                "row_count": doc.row_count,
                "chunk_count": doc.chunk_count,
                "total_chars": len(text),
                "preview": text[:max_chars],
                "truncated": len(text) > max_chars,
                "metadata": json.loads(doc.metadata_json or "{}"),
            }

    def delete_document(self, document_id: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            doc = db.get(Document, document_id)
            if not doc:
                raise FileNotFoundError(f"Document '{document_id}' not found.")
            fp = Path(doc.file_path)
            pid = doc.project_id
            db.delete(doc)
            proj = db.get(Project, pid)
            if proj:
                proj.updated_at = _utc_now()
            db.commit()
        if fp.exists():
            fp.unlink(missing_ok=True)
        return {"deleted": True, "document_id": document_id}

    # ------------------------------------------------------------------
    # Intake & Requirements + Groundability
    # ------------------------------------------------------------------
    def run_intake(self, project_id: str, business_brief: str | None = None) -> dict[str, Any]:
        with self.SessionLocal() as db:
            proj = db.get(Project, project_id)
            if not proj:
                raise FileNotFoundError(f"Project '{project_id}' not found.")
            brief = (business_brief if business_brief is not None else proj.business_brief).strip()
            if len(brief) < 10:
                raise ValueError("Business brief must be at least 10 characters.")
            proj.business_brief = brief
            proj.updated_at = _utc_now()
            db.commit()

        docs = process_documents_dir(self._docs_dir(project_id))
        if not docs:
            raise ValueError("Upload at least one valid document to the project Knowledge Base before running intake.")

        questions, exec_mode, fallback_reason = generate_clarification_questions(brief, docs, max_questions=5)
        with self.SessionLocal() as db:
            rec = (
                db.query(RequirementsRecord)
                .filter(RequirementsRecord.project_id == project_id)
                .order_by(desc(RequirementsRecord.updated_at))
                .first()
            )
            if not rec:
                rec = RequirementsRecord(
                    id=_slug_id("req"),
                    project_id=project_id,
                )
                db.add(rec)
            rec.clarification_questions_json = json.dumps([q.model_dump() for q in questions])
            rec.updated_at = _utc_now()
            db.commit()
            db.refresh(rec)

        return {
            "project_id": project_id,
            "business_brief": brief,
            "questions": [q.model_dump() for q in questions],
            "execution_mode": exec_mode,
            "fallback_reason": fallback_reason,
            "documents_count": len(docs),
        }

    def submit_clarifications(
        self,
        project_id: str,
        answers: list[dict[str, str]],
        additional_restricted_topics: list[str] | None = None,
    ) -> dict[str, Any]:
        with self.SessionLocal() as db:
            proj = db.get(Project, project_id)
            if not proj:
                raise FileNotFoundError(f"Project '{project_id}' not found.")
            brief = proj.business_brief.strip()
            if len(brief) < 10:
                raise ValueError("Project business brief is required.")
            rec = (
                db.query(RequirementsRecord)
                .filter(RequirementsRecord.project_id == project_id)
                .order_by(desc(RequirementsRecord.updated_at))
                .first()
            )
            if not rec:
                raise ValueError("Run intake first to generate clarification questions.")
            questions = [
                ClarificationQuestion.model_validate(q)
                for q in json.loads(rec.clarification_questions_json or "[]")
            ]

        docs = process_documents_dir(self._docs_dir(project_id))
        if not docs:
            raise ValueError("No processed documents found for project.")

        parsed_answers = [
            ClarificationAnswer(question_id=str(a.get("question_id", "")), answer=str(a.get("answer", "")))
            for a in answers
        ]
        req_id_token = f"{project_id}_draft"
        requirements = build_requirements(req_id_token, brief, docs, questions, parsed_answers)
        if additional_restricted_topics:
            requirements.must_refuse_topics = list(
                dict.fromkeys([
                    *requirements.must_refuse_topics,
                    *[t.strip() for t in additional_restricted_topics if t.strip()],
                ])
            )

        chunks = chunk_documents(docs, chunk_size=520, chunk_overlap=90)
        groundability = evaluate_groundability(req_id_token, requirements, docs, chunks)

        with self.SessionLocal() as db:
            proj = db.get(Project, project_id)
            if proj:
                proj.domain = requirements.domain
                proj.updated_at = _utc_now()
            rec = (
                db.query(RequirementsRecord)
                .filter(RequirementsRecord.project_id == project_id)
                .order_by(desc(RequirementsRecord.updated_at))
                .first()
            )
            rec.clarification_answers_json = json.dumps([a.model_dump() for a in parsed_answers])
            rec.requirements_json = requirements.model_dump_json()
            rec.groundability_json = groundability.model_dump_json()
            rec.updated_at = _utc_now()
            db.commit()

        return {
            "project_id": project_id,
            "questions": [q.model_dump() for q in questions],
            "answers": [a.model_dump() for a in parsed_answers],
            "requirements": requirements.model_dump(),
            "groundability_report": groundability.model_dump(),
        }

    def get_requirements(self, project_id: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            proj = db.get(Project, project_id)
            if not proj:
                raise FileNotFoundError(f"Project '{project_id}' not found.")
            rec = (
                db.query(RequirementsRecord)
                .filter(RequirementsRecord.project_id == project_id)
                .order_by(desc(RequirementsRecord.updated_at))
                .first()
            )
            if not rec:
                return {
                    "project_id": project_id,
                    "business_brief": proj.business_brief,
                    "questions": [],
                    "answers": [],
                    "requirements": None,
                    "groundability_report": None,
                }
            req_data = json.loads(rec.requirements_json or "{}")
            gr_data = json.loads(rec.groundability_json or "{}")
            return {
                "project_id": project_id,
                "business_brief": proj.business_brief,
                "questions": json.loads(rec.clarification_questions_json or "[]"),
                "answers": json.loads(rec.clarification_answers_json or "[]"),
                "requirements": req_data if req_data else None,
                "groundability_report": gr_data if gr_data else None,
            }

    def update_requirements(self, project_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        with self.SessionLocal() as db:
            proj = db.get(Project, project_id)
            if not proj:
                raise FileNotFoundError(f"Project '{project_id}' not found.")
            rec = (
                db.query(RequirementsRecord)
                .filter(RequirementsRecord.project_id == project_id)
                .order_by(desc(RequirementsRecord.updated_at))
                .first()
            )
            if not rec or rec.requirements_json == "{}":
                raise FileNotFoundError("Requirements have not been generated for this project yet.")
            req = RequirementsSpec.model_validate_json(rec.requirements_json)

        for field in (
            "business_objective",
            "domain",
            "scope",
            "audience",
            "tone",
            "must_answer_topics",
            "must_refuse_topics",
            "unsupported_requirements",
        ):
            if field in updates and updates[field] is not None:
                setattr(req, field, updates[field])

        docs = process_documents_dir(self._docs_dir(project_id))
        chunks = chunk_documents(docs, chunk_size=520, chunk_overlap=90)
        groundability = evaluate_groundability(req.run_id, req, docs, chunks)

        with self.SessionLocal() as db:
            proj = db.get(Project, project_id)
            if proj:
                proj.domain = req.domain
                proj.updated_at = _utc_now()
            rec = (
                db.query(RequirementsRecord)
                .filter(RequirementsRecord.project_id == project_id)
                .order_by(desc(RequirementsRecord.updated_at))
                .first()
            )
            rec.requirements_json = req.model_dump_json()
            rec.groundability_json = groundability.model_dump_json()
            rec.updated_at = _utc_now()
            db.commit()

        return {
            "project_id": project_id,
            "requirements": req.model_dump(),
            "groundability_report": groundability.model_dump(),
        }

    # ------------------------------------------------------------------
    # Factory Runs (Sync + Background Thread + Persisted Events)
    # ------------------------------------------------------------------
    def start_factory_run(
        self,
        project_id: str,
        run_id: str | None = None,
        background: bool = False,
        max_iterations: int | None = None,
        acceptance_threshold: float | None = None,
    ) -> dict[str, Any]:
        with self.SessionLocal() as db:
            proj = db.get(Project, project_id)
            if not proj:
                raise FileNotFoundError(f"Project '{project_id}' not found.")
            if len(proj.business_brief.strip()) < 10:
                raise ValueError("Project business brief must be at least 10 characters.")
            doc_count = db.query(Document).filter(Document.project_id == project_id).count()
            if doc_count == 0:
                raise ValueError("Upload at least one document before launching a factory run.")

            rid = run_id or _slug_id("run")
            if db.get(FactoryRun, rid):
                raise ValueError(f"Run '{rid}' already exists.")

            cfg = get_safe_config_summary()
            run_dir = self._run_dir(project_id, rid)
            index_dir = self._indexes_dir(project_id, rid)
            run_rec = FactoryRun(
                id=rid,
                project_id=project_id,
                status="queued",
                current_stage="queued",
                execution_mode=cfg["execution_mode"],
                configured_provider=cfg["configured_provider"],
                active_provider=cfg["active_provider"],
                artifact_dir=str(run_dir),
                index_dir=str(index_dir),
            )
            db.add(run_rec)
            db.commit()
            self._emit_event(db, rid, project_id, "queued", "info", f"Factory run {rid} queued for project {proj.name}.")
            serialized = self._serialize_run(db, run_rec)

        if background:
            thread = threading.Thread(
                target=self._execute_run_pipeline,
                args=(project_id, rid, max_iterations, acceptance_threshold),
                daemon=True,
            )
            thread.start()
            return serialized

        self._execute_run_pipeline(project_id, rid, max_iterations, acceptance_threshold)
        return self.get_run(rid)

    def _execute_run_pipeline(
        self,
        project_id: str,
        run_id: str,
        max_iterations: int | None = None,
        acceptance_threshold: float | None = None,
    ) -> None:
        run_dir = self._run_dir(project_id, run_id)
        index_dir = self._indexes_dir(project_id, run_id)
        docs_dir = self._docs_dir(project_id)

        try:
            with self.SessionLocal() as db:
                run_rec = db.get(FactoryRun, run_id)
                proj = db.get(Project, project_id)
                req_rec = (
                    db.query(RequirementsRecord)
                    .filter(RequirementsRecord.project_id == project_id)
                    .order_by(desc(RequirementsRecord.updated_at))
                    .first()
                )
                brief = proj.business_brief
                run_rec.status = "running"
                run_rec.current_stage = "document_processing"
                run_rec.started_at = _utc_now()
                db.commit()
                self._emit_event(db, run_id, project_id, "document_processing", "info", "Loading and parsing project documents.")

            docs = process_documents_dir(docs_dir)
            if not docs:
                raise ValueError("No valid documents available in project Knowledge Base.")

            # Stage 1 & 2: Use existing reviewed requirements/questions if present, else generate
            existing_req: RequirementsSpec | None = None
            existing_gr: GroundabilityReport | None = None
            questions: list[ClarificationQuestion] = []
            answers: list[ClarificationAnswer] = []

            if req_rec:
                questions = [
                    ClarificationQuestion.model_validate(q)
                    for q in json.loads(req_rec.clarification_questions_json or "[]")
                ]
                answers = [
                    ClarificationAnswer.model_validate(a)
                    for a in json.loads(req_rec.clarification_answers_json or "[]")
                ]
                if req_rec.requirements_json and req_rec.requirements_json != "{}":
                    existing_req = RequirementsSpec.model_validate_json(req_rec.requirements_json)
                    existing_req.run_id = run_id
                if req_rec.groundability_json and req_rec.groundability_json != "{}":
                    existing_gr = GroundabilityReport.model_validate_json(req_rec.groundability_json)
                    existing_gr.run_id = run_id

            if not questions:
                with self.SessionLocal() as db:
                    self._update_stage(db, run_id, project_id, "intake", "Running Intake Interviewer (<= 5 questions).")
                questions, _, _ = generate_clarification_questions(brief, docs, max_questions=5)

            if existing_req is None:
                with self.SessionLocal() as db:
                    self._update_stage(db, run_id, project_id, "requirements", "Synthesizing structured requirements.")
                requirements = build_requirements(run_id, brief, docs, questions, answers)
            else:
                requirements = existing_req

            if existing_gr is None:
                with self.SessionLocal() as db:
                    self._update_stage(db, run_id, project_id, "groundability", "Running Groundability Guard analysis.")
                init_chunks = chunk_documents(docs, chunk_size=520, chunk_overlap=90)
                groundability = evaluate_groundability(run_id, requirements, docs, init_chunks)
            else:
                groundability = existing_gr

            (run_dir / "requirements.json").write_text(requirements.model_dump_json(indent=2), encoding="utf-8")
            (run_dir / "groundability_report.json").write_text(groundability.model_dump_json(indent=2), encoding="utf-8")

            with self.SessionLocal() as db:
                if not req_rec:
                    req_rec = RequirementsRecord(id=_slug_id("req"), project_id=project_id, run_id=run_id)
                    db.add(req_rec)
                else:
                    req_rec.run_id = run_id
                req_rec.clarification_questions_json = json.dumps([q.model_dump() for q in questions])
                req_rec.clarification_answers_json = json.dumps([a.model_dump() for a in answers])
                req_rec.requirements_json = requirements.model_dump_json()
                req_rec.groundability_json = groundability.model_dump_json()
                req_rec.updated_at = _utc_now()
                proj = db.get(Project, project_id)
                if proj:
                    proj.domain = requirements.domain
                    proj.updated_at = _utc_now()
                db.commit()

            # Stage 3: Agent Generation + Isolated ChromaDB Indexing
            with self.SessionLocal() as db:
                self._update_stage(db, run_id, project_id, "agent_generation", "Generating declarative AgentDefinition and selecting tools.")

            agent_def = generate_agent_definition(run_id, requirements, groundability, docs)
            chunks = chunk_documents(
                docs,
                chunk_size=agent_def.retrieval_config.chunk_size,
                chunk_overlap=agent_def.retrieval_config.chunk_overlap,
            )

            with self.SessionLocal() as db:
                self._update_stage(db, run_id, project_id, "indexing", f"Indexing {len(chunks)} chunks into isolated ChromaDB store.")

            with _INDEX_LOCK:
                retriever = HybridRetriever(index_dir=index_dir, chunks=chunks)
                retriever.rebuild_index(chunks)

            # Update document chunk counts & indexing status in SQLite
            with self.SessionLocal() as db:
                for doc in docs:
                    db_doc = (
                        db.query(Document)
                        .filter(Document.project_id == project_id, Document.safe_filename == doc.metadata.filename)
                        .first()
                    )
                    if db_doc:
                        db_doc.chunk_count = doc.metadata.chunk_count
                        db_doc.indexing_status = "indexed"
                db.commit()

            # Stage 4: Eval Generation (>= 20 cases) — reuse immutable baseline dataset if project already has one
            with self.SessionLocal() as db:
                self._update_stage(db, run_id, project_id, "eval_generation", "Preparing immutable evaluation dataset (>= 20 cases).")
                prior_runs = (
                    db.query(FactoryRun)
                    .filter(FactoryRun.project_id == project_id, FactoryRun.id != run_id, FactoryRun.status == "completed")
                    .order_by(FactoryRun.created_at)
                    .all()
                )
                prior_eval_path = None
                for pr in prior_runs:
                    candidate_fp = Path(pr.artifact_dir) / "evaluation_set.json"
                    if candidate_fp.exists():
                        prior_eval_path = candidate_fp
                        break

            if prior_eval_path is not None:
                dataset = EvalDataset.model_validate_json(prior_eval_path.read_text(encoding="utf-8"))
                dataset.run_id = run_id
            else:
                dataset = generate_eval_dataset(run_id, requirements, groundability, agent_def, docs, min_cases=22)
            (run_dir / "evaluation_set.json").write_text(dataset.model_dump_json(indent=2), encoding="utf-8")

            # Stage 5 & 6: Judge + Critic-Optimizer (<= 3 iterations) using isolated paths
            with self.SessionLocal() as db:
                self._update_stage(db, run_id, project_id, "evaluation_and_optimization", "Running Automated Judge and Critic-Optimizer loop (max 3 iterations).")

            best_agent, history = self._run_isolated_optimization(
                run_dir=run_dir,
                docs_dir=docs_dir,
                initial_agent=agent_def,
                dataset=dataset,
                docs=docs,
                retriever=retriever,
                max_iterations=max_iterations,
                acceptance_threshold=acceptance_threshold,
            )

            # Stage 7: Adversarial Suite + Honest Reporting + canonical artifact filenames
            with self.SessionLocal() as db:
                self._update_stage(db, run_id, project_id, "adversarial_evaluation", "Running 10-category Adversarial Evaluation Suite.")

            with _INDEX_LOCK:
                run_adversarial_suite(
                    run_dir=run_dir,
                    agent_def=best_agent,
                    docs=docs,
                    retriever=retriever,
                    documents_dir=docs_dir,
                )

            with self.SessionLocal() as db:
                self._update_stage(db, run_id, project_id, "reporting", "Writing honest JSON and Markdown quality reports.")

            report = generate_honest_report(run_dir, requirements, groundability, best_agent, history)
            self._write_canonical_run_artifacts(run_dir, dataset, history, best_agent)

            best_sc = history.scorecards[min(history.best_iteration, len(history.scorecards) - 1)]

            # Persist all run results to SQLite
            with self.SessionLocal() as db:
                self._persist_run_outputs(
                    db=db,
                    project_id=project_id,
                    run_id=run_id,
                    best_agent=best_agent,
                    dataset=dataset,
                    history=history,
                    best_sc=best_sc,
                    report=report,
                )
                self._emit_event(
                    db,
                    run_id,
                    project_id,
                    "completed",
                    "info",
                    f"Run completed: {best_sc.passed_tests}/{best_sc.total_tests} passed, "
                    f"score {history.initial_score:.1%} -> {history.best_score:.1%} ({history.iterations_executed} iters).",
                )
        except Exception as exc:
            logger.exception("Factory run %s failed: %s", run_id, exc)
            with self.SessionLocal() as db:
                run_rec = db.get(FactoryRun, run_id)
                if run_rec:
                    run_rec.status = "failed"
                    run_rec.current_stage = "failed"
                    run_rec.error_message = str(exc)
                    run_rec.completed_at = _utc_now()
                    db.commit()
                self._emit_event(db, run_id, project_id, "failed", "error", f"Run failed: {exc}")

    def _run_isolated_optimization(
        self,
        run_dir: Path,
        docs_dir: Path,
        initial_agent: AgentDefinition,
        dataset: EvalDataset,
        docs: list[ProcessedDocument],
        retriever: HybridRetriever,
        max_iterations: int | None = None,
        acceptance_threshold: float | None = None,
    ) -> tuple[AgentDefinition, OptimizationHistory]:
        """Run Critic-Optimizer loop while pointing GenericChatRunner at the project's docs_dir."""
        optimizer = CriticOptimizer(max_iterations=max_iterations, acceptance_threshold=acceptance_threshold)
        # Ensure GenericChatRunner uses project docs_dir for csv_lookup tool during evals
        orig_cls = GenericChatRunner

        class _BoundRunner(orig_cls):
            def __init__(self, run_dir: Path, agent_def: AgentDefinition, retriever: HybridRetriever) -> None:
                super().__init__(run_dir=run_dir, agent_def=agent_def, retriever=retriever, documents_dir=docs_dir)

        import engine.optimizer as opt_mod

        prev_runner_cls = opt_mod.GenericChatRunner
        opt_mod.GenericChatRunner = _BoundRunner
        try:
            with _INDEX_LOCK:
                return optimizer.optimize(run_dir, initial_agent, dataset, docs, retriever)
        finally:
            opt_mod.GenericChatRunner = prev_runner_cls

    @staticmethod
    def _write_canonical_run_artifacts(
        run_dir: Path,
        dataset: EvalDataset,
        history: OptimizationHistory,
        best_agent: AgentDefinition,
    ) -> None:
        (run_dir / "agent_definition.json").write_text(best_agent.model_dump_json(indent=2), encoding="utf-8")
        (run_dir / "evaluation_set.json").write_text(dataset.model_dump_json(indent=2), encoding="utf-8")
        # Also keep eval_dataset.json alias for backwards compatibility
        (run_dir / "eval_dataset.json").write_text(dataset.model_dump_json(indent=2), encoding="utf-8")

        best_sc = history.scorecards[min(history.best_iteration, len(history.scorecards) - 1)]
        (run_dir / "evaluation_results.json").write_text(best_sc.model_dump_json(indent=2), encoding="utf-8")
        (run_dir / "optimization_logs.json").write_text(history.model_dump_json(indent=2), encoding="utf-8")
        (run_dir / "optimization_log.json").write_text(history.model_dump_json(indent=2), encoding="utf-8")

        scorecards_summary = [
            {
                "iteration": sc.iteration,
                "total_tests": sc.total_tests,
                "passed_tests": sc.passed_tests,
                "failed_tests": sc.failed_tests,
                "accuracy": sc.accuracy,
                "grounding_score": sc.grounding_score,
                "refusal_score": sc.refusal_score,
                "citation_score": sc.citation_score,
                "retrieval_score": sc.retrieval_score,
                "overall_score": sc.overall_score,
                "failure_distribution": sc.failure_distribution,
                "category_pass_rates": sc.category_pass_rates,
            }
            for sc in history.scorecards
        ]
        (run_dir / "scorecards.json").write_text(json.dumps(scorecards_summary, indent=2), encoding="utf-8")

    def _persist_run_outputs(
        self,
        db: Session,
        project_id: str,
        run_id: str,
        best_agent: AgentDefinition,
        dataset: EvalDataset,
        history: OptimizationHistory,
        best_sc: EvaluationScorecard,
        report: FinalReport,
    ) -> None:
        run_rec = db.get(FactoryRun, run_id)
        if not run_rec:
            return
        run_rec.status = "completed"
        run_rec.current_stage = "completed"
        run_rec.execution_mode = "live_llm" if best_agent.execution_mode == "llm" else "deterministic_fallback"
        run_rec.initial_score = history.initial_score
        run_rec.best_score = history.best_score
        run_rec.best_iteration = history.best_iteration
        run_rec.iterations_executed = history.iterations_executed
        run_rec.eval_total = best_sc.total_tests
        run_rec.eval_passed = best_sc.passed_tests
        run_rec.eval_failed = best_sc.failed_tests
        run_rec.readiness_status = report.readiness_status
        run_rec.completed_at = _utc_now()

        # Replace agent definition record for this run
        db.query(AgentDefinitionRecord).filter(AgentDefinitionRecord.run_id == run_id).delete()
        db.add(
            AgentDefinitionRecord(
                id=_slug_id("agent"),
                project_id=project_id,
                run_id=run_id,
                version=best_agent.version,
                agent_name=best_agent.agent_name,
                definition_json=best_agent.model_dump_json(),
            )
        )

        # Persist Evaluation Cases
        db.query(EvaluationCaseRecord).filter(EvaluationCaseRecord.run_id == run_id).delete()
        for c in dataset.cases:
            db.add(
                EvaluationCaseRecord(
                    id=f"{run_id}_{c.test_id}",
                    run_id=run_id,
                    test_id=c.test_id,
                    category=c.category,
                    question=c.question,
                    expected_behavior=c.expected_behavior,
                    expected_facts_json=json.dumps(c.expected_answer_facts),
                    expected_sources_json=json.dumps(c.expected_source_documents),
                    evaluation_criteria=c.evaluation_criteria,
                )
            )

        # Persist Evaluation Results across all scorecards
        db.query(EvaluationResultRecord).filter(EvaluationResultRecord.run_id == run_id).delete()
        for sc in history.scorecards:
            for res in sc.results:
                db.add(
                    EvaluationResultRecord(
                        id=f"{run_id}_i{sc.iteration}_{res.test_id}",
                        run_id=run_id,
                        iteration=sc.iteration,
                        test_id=res.test_id,
                        category=res.category,
                        passed=res.passed,
                        composite_score=res.composite_score,
                        answer_correctness=res.answer_correctness,
                        grounding_score=res.grounding_score,
                        citation_score=res.citation_score,
                        refusal_score=res.refusal_score,
                        retrieval_score=res.retrieval_score,
                        agent_answer=res.agent_answer,
                        retrieved_sources_json=json.dumps(res.retrieved_sources),
                        cited_sources_json=json.dumps(res.cited_sources),
                        tools_used_json=json.dumps(res.tools_used),
                        refused=res.refused,
                        failure_category=res.failure_category,
                        failure_reason=res.failure_reason,
                        judge_mode=res.judge_mode,
                    )
                )

        # Persist Optimization Iterations
        db.query(OptimizationIterationRecord).filter(OptimizationIterationRecord.run_id == run_id).delete()
        for log in history.logs:
            db.add(
                OptimizationIterationRecord(
                    id=f"{run_id}_opt_{log.iteration}",
                    run_id=run_id,
                    iteration=log.iteration,
                    failure_category=log.failure_category,
                    root_cause=log.root_cause,
                    failed_test_ids_json=json.dumps(log.failed_test_ids),
                    config_before_json=json.dumps(log.configuration_before),
                    config_after_json=json.dumps(log.configuration_after),
                    change_made=log.change_made,
                    reason=log.reason,
                    previous_score=log.previous_score,
                    new_score=log.new_score,
                    score_delta=log.score_delta,
                    kept_change=log.kept_change,
                )
            )

        proj = db.get(Project, project_id)
        if proj:
            proj.updated_at = _utc_now()
        db.commit()

    # ------------------------------------------------------------------
    # Runs / Events / Agent / Chat / Evaluations / Optimization / Reports
    # ------------------------------------------------------------------
    def list_project_runs(self, project_id: str) -> list[dict[str, Any]]:
        with self.SessionLocal() as db:
            if not db.get(Project, project_id):
                raise FileNotFoundError(f"Project '{project_id}' not found.")
            runs = db.query(FactoryRun).filter(FactoryRun.project_id == project_id).order_by(desc(FactoryRun.created_at)).all()
            return [self._serialize_run(db, r) for r in runs]

    def list_all_runs(self) -> list[dict[str, Any]]:
        with self.SessionLocal() as db:
            runs = db.query(FactoryRun).order_by(desc(FactoryRun.created_at)).all()
            return [self._serialize_run(db, r) for r in runs]

    def get_run(self, run_id: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            data = self._serialize_run(db, run_rec)
            events = db.query(RunEvent).filter(RunEvent.run_id == run_id).order_by(RunEvent.id).all()
            data["events"] = [self._serialize_event(e) for e in events]
            return data

    def get_run_events(self, run_id: str, after_id: int = 0) -> list[dict[str, Any]]:
        with self.SessionLocal() as db:
            if not db.get(FactoryRun, run_id):
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            events = (
                db.query(RunEvent)
                .filter(RunEvent.run_id == run_id, RunEvent.id > after_id)
                .order_by(RunEvent.id)
                .all()
            )
            return [self._serialize_event(e) for e in events]

    def get_agent(self, run_id: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            rec = (
                db.query(AgentDefinitionRecord)
                .filter(AgentDefinitionRecord.run_id == run_id)
                .order_by(desc(AgentDefinitionRecord.updated_at))
                .first()
            )
            if not rec:
                raise FileNotFoundError(f"Agent definition not generated yet for run '{run_id}'.")
            return json.loads(rec.definition_json)

    def update_agent(self, run_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            rec = (
                db.query(AgentDefinitionRecord)
                .filter(AgentDefinitionRecord.run_id == run_id)
                .order_by(desc(AgentDefinitionRecord.updated_at))
                .first()
            )
            if not rec:
                raise FileNotFoundError(f"Agent definition not found for run '{run_id}'.")
            project_id = run_rec.project_id
            run_dir = Path(run_rec.artifact_dir)
            index_dir = Path(run_rec.index_dir)
            agent_def = AgentDefinition.model_validate_json(rec.definition_json)

        old_chunk = (agent_def.retrieval_config.chunk_size, agent_def.retrieval_config.chunk_overlap)
        for field in (
            "agent_name",
            "description",
            "system_prompt",
            "audience",
            "tone",
            "allowed_topics",
            "restricted_topics",
            "refusal_policy",
            "selected_tools",
            "citation_requirements",
            "grounding_instructions",
        ):
            if field in updates and updates[field] is not None:
                setattr(agent_def, field, updates[field])

        if "retrieval_config" in updates and updates["retrieval_config"] is not None:
            agent_def.retrieval_config = RetrievalConfig.model_validate(updates["retrieval_config"])

        agent_def.version += 1
        new_chunk = (agent_def.retrieval_config.chunk_size, agent_def.retrieval_config.chunk_overlap)
        if new_chunk != old_chunk:
            docs = process_documents_dir(self._docs_dir(project_id))
            chunks = chunk_documents(
                docs,
                chunk_size=agent_def.retrieval_config.chunk_size,
                chunk_overlap=agent_def.retrieval_config.chunk_overlap,
            )
            with _INDEX_LOCK:
                retriever = HybridRetriever(index_dir=index_dir, chunks=chunks)
                retriever.rebuild_index(chunks)

        (run_dir / "agent_definition.json").write_text(agent_def.model_dump_json(indent=2), encoding="utf-8")
        with self.SessionLocal() as db:
            rec = (
                db.query(AgentDefinitionRecord)
                .filter(AgentDefinitionRecord.run_id == run_id)
                .order_by(desc(AgentDefinitionRecord.updated_at))
                .first()
            )
            rec.version = agent_def.version
            rec.agent_name = agent_def.agent_name
            rec.definition_json = agent_def.model_dump_json()
            rec.updated_at = _utc_now()
            db.commit()
            self._emit_event(db, run_id, project_id, "agent_updated", "info", f"Updated agent config to v{agent_def.version}.")

        return agent_def.model_dump()

    def chat_with_run_agent(self, run_id: str, message: str) -> ChatResponse:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            rec = (
                db.query(AgentDefinitionRecord)
                .filter(AgentDefinitionRecord.run_id == run_id)
                .order_by(desc(AgentDefinitionRecord.updated_at))
                .first()
            )
            if not rec:
                raise FileNotFoundError(f"Agent definition not ready for run '{run_id}'.")
            agent_def = AgentDefinition.model_validate_json(rec.definition_json)
            run_dir = Path(run_rec.artifact_dir)
            index_dir = Path(run_rec.index_dir)
            docs_dir = self._docs_dir(run_rec.project_id)

        runner = GenericChatRunner.from_paths(
            run_dir=run_dir,
            documents_dir=docs_dir,
            index_dir=index_dir,
            agent_def=agent_def,
        )
        return runner.chat(message)

    def get_evaluations(self, run_id: str, iteration: int | None = None) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            run_dir = Path(run_rec.artifact_dir)
            target_iter = run_rec.best_iteration if iteration is None else iteration

        eval_set_path = run_dir / "evaluation_set.json"
        opt_path = run_dir / "optimization_logs.json"
        if not eval_set_path.exists() or not opt_path.exists():
            return {"run_id": run_id, "dataset": None, "scorecard": None, "available_iterations": []}

        dataset = json.loads(eval_set_path.read_text(encoding="utf-8"))
        opt = json.loads(opt_path.read_text(encoding="utf-8"))
        scorecards = opt.get("scorecards") or []
        available = [sc["iteration"] for sc in scorecards]
        chosen_sc = next((sc for sc in scorecards if sc["iteration"] == target_iter), scorecards[-1] if scorecards else None)
        return {
            "run_id": run_id,
            "best_iteration": opt.get("best_iteration", 0),
            "available_iterations": available,
            "dataset": dataset,
            "scorecard": chosen_sc,
        }

    def get_evaluation_case_detail(self, run_id: str, case_id: str, iteration: int | None = None) -> dict[str, Any]:
        ev = self.get_evaluations(run_id, iteration=iteration)
        dataset = ev.get("dataset") or {}
        scorecard = ev.get("scorecard") or {}
        case = next((c for c in dataset.get("cases", []) if c["test_id"] == case_id), None)
        if not case:
            raise FileNotFoundError(f"Evaluation case '{case_id}' not found in run '{run_id}'.")
        result = next((r for r in scorecard.get("results", []) if r["test_id"] == case_id), None)
        return {
            "run_id": run_id,
            "iteration": scorecard.get("iteration", 0),
            "case": case,
            "result": result,
        }

    def rerun_evaluations(self, run_id: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            project_id = run_rec.project_id
            run_dir = Path(run_rec.artifact_dir)
            index_dir = Path(run_rec.index_dir)
            docs_dir = self._docs_dir(project_id)
            ag_rec = (
                db.query(AgentDefinitionRecord)
                .filter(AgentDefinitionRecord.run_id == run_id)
                .order_by(desc(AgentDefinitionRecord.updated_at))
                .first()
            )
            if not ag_rec:
                raise FileNotFoundError(f"Agent definition not found for run '{run_id}'.")
            agent_def = AgentDefinition.model_validate_json(ag_rec.definition_json)

        requirements = RequirementsSpec.model_validate_json((run_dir / "requirements.json").read_text(encoding="utf-8"))
        groundability = GroundabilityReport.model_validate_json((run_dir / "groundability_report.json").read_text(encoding="utf-8"))
        dataset = EvalDataset.model_validate_json((run_dir / "evaluation_set.json").read_text(encoding="utf-8"))
        retriever = HybridRetriever(index_dir=index_dir)
        runner = GenericChatRunner(run_dir=run_dir, agent_def=agent_def, retriever=retriever, documents_dir=docs_dir)

        from engine.judge import AutomatedJudge

        judge = AutomatedJudge()
        new_sc = judge.evaluate(runner, dataset, iteration=agent_def.version)
        opt_path = run_dir / "optimization_logs.json"
        if opt_path.exists():
            history = OptimizationHistory.model_validate_json(opt_path.read_text(encoding="utf-8"))
        else:
            history = OptimizationHistory(run_id=run_id, initial_score=new_sc.overall_score, final_score=new_sc.overall_score, best_score=new_sc.overall_score, scorecards=[new_sc])

        # Replace or append scorecard matching version
        history.scorecards = [sc for sc in history.scorecards if sc.iteration != new_sc.iteration] + [new_sc]
        history.scorecards.sort(key=lambda s: s.iteration)
        history.final_score = new_sc.overall_score
        best_sc = max(history.scorecards, key=lambda s: s.overall_score)
        history.best_score = best_sc.overall_score
        history.best_iteration = best_sc.iteration

        report = generate_honest_report(run_dir, requirements, groundability, agent_def, history)
        self._write_canonical_run_artifacts(run_dir, dataset, history, agent_def)

        with self.SessionLocal() as db:
            self._persist_run_outputs(db, project_id, run_id, agent_def, dataset, history, best_sc, report)
            self._emit_event(db, run_id, project_id, "evaluation_rerun", "info", f"Re-evaluated agent v{agent_def.version}: {new_sc.overall_score:.1%} ({new_sc.passed_tests}/{new_sc.total_tests}).")

        return self.get_evaluations(run_id, iteration=new_sc.iteration)

    def get_optimization(self, run_id: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            run_dir = Path(run_rec.artifact_dir)
        opt_path = run_dir / "optimization_logs.json"
        if not opt_path.exists():
            return {"run_id": run_id, "optimization": None}
        return {"run_id": run_id, "optimization": json.loads(opt_path.read_text(encoding="utf-8"))}

    def rerun_optimization(
        self,
        run_id: str,
        max_iterations: int | None = None,
        acceptance_threshold: float | None = None,
    ) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            project_id = run_rec.project_id
            run_dir = Path(run_rec.artifact_dir)
            index_dir = Path(run_rec.index_dir)
            docs_dir = self._docs_dir(project_id)
            ag_rec = (
                db.query(AgentDefinitionRecord)
                .filter(AgentDefinitionRecord.run_id == run_id)
                .order_by(desc(AgentDefinitionRecord.updated_at))
                .first()
            )
            if not ag_rec:
                raise FileNotFoundError(f"Agent definition not found for run '{run_id}'.")
            agent_def = AgentDefinition.model_validate_json(ag_rec.definition_json)

        docs = process_documents_dir(docs_dir)
        requirements = RequirementsSpec.model_validate_json((run_dir / "requirements.json").read_text(encoding="utf-8"))
        groundability = GroundabilityReport.model_validate_json((run_dir / "groundability_report.json").read_text(encoding="utf-8"))
        dataset = EvalDataset.model_validate_json((run_dir / "evaluation_set.json").read_text(encoding="utf-8"))
        retriever = HybridRetriever(index_dir=index_dir)

        best_agent, history = self._run_isolated_optimization(
            run_dir=run_dir,
            docs_dir=docs_dir,
            initial_agent=agent_def,
            dataset=dataset,
            docs=docs,
            retriever=retriever,
            max_iterations=max_iterations,
            acceptance_threshold=acceptance_threshold,
        )
        report = generate_honest_report(run_dir, requirements, groundability, best_agent, history)
        self._write_canonical_run_artifacts(run_dir, dataset, history, best_agent)
        best_sc = history.scorecards[min(history.best_iteration, len(history.scorecards) - 1)]

        with self.SessionLocal() as db:
            self._persist_run_outputs(db, project_id, run_id, best_agent, dataset, history, best_sc, report)
            self._emit_event(db, run_id, project_id, "optimization_rerun", "info", f"Optimization completed: {history.initial_score:.1%} -> {history.best_score:.1%} ({history.iterations_executed}/3 iters).")

        return {"run_id": run_id, "optimization": history.model_dump()}

    def get_reports_and_artifacts(self, run_id: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            run_dir = Path(run_rec.artifact_dir)

        artifacts: list[dict[str, Any]] = []
        for name in sorted(_ALLOWED_ARTIFACT_NAMES):
            fp = run_dir / name
            if fp.exists() and fp.is_file():
                stat = fp.stat()
                artifacts.append({
                    "name": name,
                    "run_id": run_id,
                    "size_bytes": stat.st_size,
                    "created_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                    "content_type": "text/markdown" if name.endswith(".md") else "application/json",
                })

        final_report_json = None
        final_report_md = None
        if (run_dir / "final_report.json").exists():
            final_report_json = json.loads((run_dir / "final_report.json").read_text(encoding="utf-8"))
        if (run_dir / "final_report.md").exists():
            final_report_md = (run_dir / "final_report.md").read_text(encoding="utf-8")

        return {
            "run_id": run_id,
            "artifacts": artifacts,
            "final_report": final_report_json,
            "final_report_md": final_report_md,
        }

    def read_artifact(self, run_id: str, artifact_name: str) -> tuple[str, str]:
        safe = Path(artifact_name).name
        if safe != artifact_name or ".." in artifact_name or "/" in artifact_name or "\\" in artifact_name:
            raise ValueError(f"Invalid artifact name: {artifact_name!r}")
        if safe not in _ALLOWED_ARTIFACT_NAMES:
            raise ValueError(f"Artifact '{safe}' is not in the allowed artifact list.")

        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            run_dir = Path(run_rec.artifact_dir)

        fp = (run_dir / safe).resolve()
        if fp.parent != run_dir.resolve() or not fp.exists():
            raise FileNotFoundError(f"Artifact '{safe}' not found for run '{run_id}'.")

        media_type = "text/markdown" if safe.endswith(".md") else "application/json"
        return fp.read_text(encoding="utf-8"), media_type

    # ------------------------------------------------------------------
    # Engineering Audit & Reliability Endpoints (Objectives 1–6)
    # ------------------------------------------------------------------
    @staticmethod
    def get_judge_calibration() -> dict[str, Any]:
        return run_judge_calibration()

    def get_agent_versions(self, run_id: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            run_dir = Path(run_rec.artifact_dir)
            best_iter = run_rec.best_iteration

        versions: list[dict[str, Any]] = []
        for iter_fp in sorted(run_dir.glob("agent_definition_iter_*.json")):
            try:
                ag = json.loads(iter_fp.read_text(encoding="utf-8"))
                versions.append({
                    "label": f"Iteration {ag.get('version', 0)}",
                    "version": ag.get("version", 0),
                    "is_best": ag.get("version", 0) == best_iter,
                    "agent": ag,
                })
            except Exception:
                continue

        active_fp = run_dir / "agent_definition.json"
        active_ag = json.loads(active_fp.read_text(encoding="utf-8")) if active_fp.exists() else None
        if active_ag and not any(v["version"] == active_ag.get("version") for v in versions):
            versions.append({
                "label": f"Active (v{active_ag.get('version', 0)})",
                "version": active_ag.get("version", 0),
                "is_best": True,
                "agent": active_ag,
            })

        diffs: list[dict[str, Any]] = []
        for idx in range(1, len(versions)):
            prev_ag = versions[idx - 1]["agent"]
            curr_ag = versions[idx]["agent"]
            changed_fields: list[dict[str, Any]] = []
            for key in (
                "agent_name",
                "tone",
                "refusal_policy",
                "selected_tools",
                "allowed_topics",
                "restricted_topics",
                "retrieval_config",
                "system_prompt",
            ):
                if prev_ag.get(key) != curr_ag.get(key):
                    changed_fields.append({
                        "field": key,
                        "before": prev_ag.get(key),
                        "after": curr_ag.get(key),
                    })
            diffs.append({
                "from_version": prev_ag.get("version", idx - 1),
                "to_version": curr_ag.get("version", idx),
                "changed_fields": changed_fields,
            })

        return {
            "run_id": run_id,
            "best_iteration": best_iter,
            "active_agent": active_ag,
            "versions": versions,
            "diffs": diffs,
        }

    def debug_retrieval(self, run_id: str, query: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            index_dir = Path(run_rec.index_dir)
            ag_rec = (
                db.query(AgentDefinitionRecord)
                .filter(AgentDefinitionRecord.run_id == run_id)
                .order_by(desc(AgentDefinitionRecord.updated_at))
                .first()
            )
            if not ag_rec:
                raise FileNotFoundError(f"Agent definition not found for run '{run_id}'.")
            agent_def = AgentDefinition.model_validate_json(ag_rec.definition_json)

        retriever = HybridRetriever(index_dir=index_dir)
        diag = retriever.retrieve_with_diagnostics(query, agent_def.retrieval_config)
        payload = diag.to_dict()
        payload["run_id"] = run_id
        payload["retrieval_config"] = agent_def.retrieval_config.model_dump()
        payload["validated_chunks"] = [c.model_dump() for c in diag.validated_chunks]
        return payload

    def replay_evaluation_case(self, run_id: str, case_id: str, iteration: int | None = None) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            project_id = run_rec.project_id
            run_dir = Path(run_rec.artifact_dir)
            index_dir = Path(run_rec.index_dir)
            docs_dir = self._docs_dir(project_id)
            ag_rec = (
                db.query(AgentDefinitionRecord)
                .filter(AgentDefinitionRecord.run_id == run_id)
                .order_by(desc(AgentDefinitionRecord.updated_at))
                .first()
            )
            if not ag_rec:
                raise FileNotFoundError(f"Agent definition not found for run '{run_id}'.")
            agent_def = AgentDefinition.model_validate_json(ag_rec.definition_json)

        detail = self.get_evaluation_case_detail(run_id, case_id, iteration=iteration)
        case = EvalTestCase.model_validate(detail["case"])
        previous_result = detail.get("result")

        retriever = HybridRetriever(index_dir=index_dir)
        runner = GenericChatRunner(run_dir=run_dir, agent_def=agent_def, retriever=retriever, documents_dir=docs_dir)
        resp = runner.chat(case.question)

        judge = AutomatedJudge()
        judge_client = get_judge_llm_client()
        judge_mode = "llm_plus_deterministic_hybrid" if judge_client.is_configured else "deterministic_hybrid"
        replayed_res = judge._score_single_case(case, resp, judge_client, judge_mode)

        return {
            "run_id": run_id,
            "case_id": case_id,
            "agent_version": agent_def.version,
            "case": case.model_dump(),
            "previous_result": previous_result,
            "replayed_result": replayed_res.model_dump(),
            "retrieval_diagnostics": resp.retrieval_diagnostics,
            "status_changed": (previous_result or {}).get("passed") != replayed_res.passed if previous_result else False,
            "score_delta": round(
                replayed_res.composite_score - float((previous_result or {}).get("composite_score", 0.0)),
                4,
            ) if previous_result else 0.0,
        }

    def get_adversarial_evaluation(self, run_id: str, run_if_missing: bool = True) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            run_dir = Path(run_rec.artifact_dir)

        adv_path = run_dir / "adversarial_results.json"
        if adv_path.exists():
            return json.loads(adv_path.read_text(encoding="utf-8"))
        if run_if_missing:
            return self.rerun_adversarial_evaluation(run_id)
        return {"run_id": run_id, "results": [], "total_adversarial_cases": 0}

    def rerun_adversarial_evaluation(self, run_id: str) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            project_id = run_rec.project_id
            run_dir = Path(run_rec.artifact_dir)
            index_dir = Path(run_rec.index_dir)
            docs_dir = self._docs_dir(project_id)
            ag_rec = (
                db.query(AgentDefinitionRecord)
                .filter(AgentDefinitionRecord.run_id == run_id)
                .order_by(desc(AgentDefinitionRecord.updated_at))
                .first()
            )
            if not ag_rec:
                raise FileNotFoundError(f"Agent definition not found for run '{run_id}'.")
            agent_def = AgentDefinition.model_validate_json(ag_rec.definition_json)

        docs = process_documents_dir(docs_dir)
        retriever = HybridRetriever(index_dir=index_dir)
        with _INDEX_LOCK:
            return run_adversarial_suite(
                run_dir=run_dir,
                agent_def=agent_def,
                docs=docs,
                retriever=retriever,
                documents_dir=docs_dir,
            )

    def get_run_regression(
        self,
        run_id: str,
        baseline_iteration: int = 0,
        candidate_iteration: int | None = None,
    ) -> dict[str, Any]:
        with self.SessionLocal() as db:
            run_rec = db.get(FactoryRun, run_id)
            if not run_rec:
                raise FileNotFoundError(f"Run '{run_id}' not found.")
            run_dir = Path(run_rec.artifact_dir)
            default_cand = run_rec.best_iteration if candidate_iteration is None else candidate_iteration

        opt_path = run_dir / "optimization_logs.json"
        if not opt_path.exists():
            raise FileNotFoundError(f"Optimization logs not found for run '{run_id}'.")
        history = OptimizationHistory.model_validate_json(opt_path.read_text(encoding="utf-8"))
        if not history.scorecards:
            raise ValueError(f"No scorecards available for run '{run_id}'.")

        base_sc = next((s for s in history.scorecards if s.iteration == baseline_iteration), history.scorecards[0])
        cand_sc = next((s for s in history.scorecards if s.iteration == default_cand), history.scorecards[-1])

        base_ag_fp = run_dir / f"agent_definition_iter_{base_sc.iteration}.json"
        cand_ag_fp = run_dir / f"agent_definition_iter_{cand_sc.iteration}.json"
        base_cfg = json.loads(base_ag_fp.read_text(encoding="utf-8")).get("retrieval_config", {}) if base_ag_fp.exists() else {}
        cand_cfg = json.loads(cand_ag_fp.read_text(encoding="utf-8")).get("retrieval_config", {}) if cand_ag_fp.exists() else {}

        return compare_scorecards(base_sc, cand_sc, baseline_config=base_cfg, candidate_config=cand_cfg)

    def compare_experiments(
        self,
        project_id: str,
        baseline_run_id: str,
        candidate_run_id: str,
        baseline_iteration: int | None = None,
        candidate_iteration: int | None = None,
    ) -> dict[str, Any]:
        base_ev = self.get_evaluations(baseline_run_id, iteration=baseline_iteration)
        cand_ev = self.get_evaluations(candidate_run_id, iteration=candidate_iteration)
        if not base_ev.get("scorecard") or not cand_ev.get("scorecard"):
            raise ValueError("Both baseline and candidate runs must have completed evaluation scorecards.")

        base_sc = EvaluationScorecard.model_validate(base_ev["scorecard"])
        cand_sc = EvaluationScorecard.model_validate(cand_ev["scorecard"])
        base_ag = self.get_agent(baseline_run_id)
        cand_ag = self.get_agent(candidate_run_id)

        reg = compare_scorecards(
            baseline=base_sc,
            candidate=cand_sc,
            baseline_config=base_ag.get("retrieval_config", {}),
            candidate_config=cand_ag.get("retrieval_config", {}),
        )
        reg["project_id"] = project_id
        reg["baseline_run_id"] = baseline_run_id
        reg["candidate_run_id"] = candidate_run_id
        return reg

    # ------------------------------------------------------------------
    # Internal Helpers
    # ------------------------------------------------------------------
    def _emit_event(
        self,
        db: Session,
        run_id: str,
        project_id: str,
        stage: str,
        level: str,
        message: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        ev = RunEvent(
            run_id=run_id,
            project_id=project_id,
            stage=stage,
            level=level,
            message=message,
            payload_json=json.dumps(payload or {}),
        )
        db.add(ev)
        db.commit()

    def _update_stage(self, db: Session, run_id: str, project_id: str, stage: str, message: str) -> None:
        run_rec = db.get(FactoryRun, run_id)
        if run_rec:
            run_rec.current_stage = stage
            db.commit()
        self._emit_event(db, run_id, project_id, stage, "info", message)

    @staticmethod
    def _serialize_document(doc: Document) -> dict[str, Any]:
        meta = json.loads(doc.metadata_json or "{}")
        return {
            "id": doc.id,
            "project_id": doc.project_id,
            "filename": doc.filename,
            "extension": doc.extension,
            "mime_type": doc.mime_type,
            "size_bytes": doc.size_bytes,
            "page_count": doc.page_count,
            "row_count": doc.row_count,
            "chunk_count": doc.chunk_count,
            "status": doc.status,
            "indexing_status": doc.indexing_status,
            "error_message": doc.error_message,
            "is_synthetic": doc.is_synthetic,
            "injection_warnings": meta.get("injection_warnings", []),
            "key_topics": meta.get("key_topics", []),
            "columns": meta.get("columns", []),
            "headings": meta.get("headings", []),
            "created_at": doc.created_at.isoformat(),
        }

    @staticmethod
    def _serialize_run(db: Session, run: FactoryRun) -> dict[str, Any]:
        ag = (
            db.query(AgentDefinitionRecord)
            .filter(AgentDefinitionRecord.run_id == run.id)
            .order_by(desc(AgentDefinitionRecord.updated_at))
            .first()
        )
        selected_tools: list[str] = []
        if ag:
            try:
                selected_tools = json.loads(ag.definition_json).get("selected_tools", [])
            except Exception:
                pass
        return {
            "id": run.id,
            "project_id": run.project_id,
            "status": run.status,
            "current_stage": run.current_stage,
            "execution_mode": run.execution_mode,
            "configured_provider": run.configured_provider,
            "active_provider": run.active_provider,
            "agent_name": ag.agent_name if ag else None,
            "agent_version": ag.version if ag else None,
            "selected_tools": selected_tools,
            "initial_score": run.initial_score,
            "best_score": run.best_score,
            "best_iteration": run.best_iteration,
            "iterations_executed": run.iterations_executed,
            "eval_total": run.eval_total,
            "eval_passed": run.eval_passed,
            "eval_failed": run.eval_failed,
            "readiness_status": run.readiness_status,
            "error_message": run.error_message,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "created_at": run.created_at.isoformat(),
        }

    @staticmethod
    def _serialize_project(db: Session, proj: Project) -> dict[str, Any]:
        doc_count = db.query(Document).filter(Document.project_id == proj.id).count()
        latest_run = (
            db.query(FactoryRun)
            .filter(FactoryRun.project_id == proj.id)
            .order_by(desc(FactoryRun.created_at))
            .first()
        )
        latest_agent = None
        if latest_run:
            latest_agent = (
                db.query(AgentDefinitionRecord)
                .filter(AgentDefinitionRecord.run_id == latest_run.id)
                .order_by(desc(AgentDefinitionRecord.updated_at))
                .first()
            )
        return {
            "id": proj.id,
            "name": proj.name,
            "business_brief": proj.business_brief,
            "domain": proj.domain,
            "description": proj.description,
            "document_count": doc_count,
            "latest_run_id": latest_run.id if latest_run else None,
            "latest_run_status": latest_run.status if latest_run else "not_run",
            "agent_status": "ready" if latest_agent else "not_generated",
            "latest_agent_name": latest_agent.agent_name if latest_agent else None,
            "latest_score": latest_run.best_score if latest_run else None,
            "readiness_status": latest_run.readiness_status if latest_run else None,
            "created_at": proj.created_at.isoformat(),
            "updated_at": proj.updated_at.isoformat(),
        }

    @staticmethod
    def _serialize_event(ev: RunEvent) -> dict[str, Any]:
        return {
            "id": ev.id,
            "run_id": ev.run_id,
            "project_id": ev.project_id,
            "stage": ev.stage,
            "level": ev.level,
            "message": ev.message,
            "payload": json.loads(ev.payload_json or "{}"),
            "created_at": ev.created_at.isoformat(),
        }

    def seed_committed_demos_if_empty(self) -> int:
        """Fast-import committed demo runs into an empty database (e.g. fresh Render spin-up)."""
        with self.SessionLocal() as db:
            if db.query(Project).count() > 0:
                return 0

        settings = get_settings()
        demos = [
            (
                "proj_demo_hr",
                "HR Policy Assistant (Demo 1)",
                "Human Resources",
                "I need an assistant that answers HR policy questions for shore staff — leave entitlements, remote work, expense reimbursement, and travel policy — grounded strictly in our HR PDFs, and refuses payroll or personal salary questions.",
                "live_01_hr",
            ),
            (
                "proj_demo_procurement",
                "Ship-Spares Procurement Assistant (Demo 2)",
                "Marine Procurement",
                "Build an assistant for marine procurement officers to look up ship spare parts, pricing, lead times, and approved suppliers from our catalogue CSV and policy PDFs, while refusing live ERP stock counts or supplier bank details.",
                "live_02_procurement",
            ),
            (
                "proj_validation_warranty",
                "Warranty & Returns Support (Unseen Validation 3)",
                "Customer Support and Warranty Management",
                "Create a customer support assistant that answers warranty coverage, return window, and RMA eligibility questions from our warranty policy documents, and refuses out-of-policy refund exceptions.",
                "live_03_warranty",
            ),
        ]

        seeded = 0
        for project_id, name, domain, brief, run_id in demos:
            art_dir = settings.artifacts_dir / run_id
            if not art_dir.exists():
                continue
            docs_src = art_dir / "documents"
            docs_dst = self._docs_dir(project_id)
            run_dir = self._run_dir(project_id, run_id)
            index_dir = art_dir / "chroma_index"

            # Copy committed run artifacts into isolated project run_dir
            for item in art_dir.iterdir():
                if item.is_file():
                    shutil.copy2(item, run_dir / item.name)

            with self.SessionLocal() as db:
                db.add(
                    Project(
                        id=project_id,
                        name=name,
                        business_brief=brief,
                        domain=domain,
                        description=brief,
                    )
                )

                if docs_src.exists():
                    for doc_file in sorted(docs_src.iterdir()):
                        if not doc_file.is_file():
                            continue
                        dst_file = docs_dst / doc_file.name
                        shutil.copy2(doc_file, dst_file)
                        ext = doc_file.suffix.lower()
                        db.add(
                            Document(
                                id=f"doc_{project_id}_{doc_file.stem}",
                                project_id=project_id,
                                filename=doc_file.name,
                                safe_filename=doc_file.name,
                                file_path=str(dst_file),
                                extension=ext,
                                mime_type="text/csv" if ext == ".csv" else "application/pdf",
                                size_bytes=doc_file.stat().st_size,
                                page_count=1,
                                row_count=0,
                                chunk_count=8,
                                status="processed",
                                indexing_status="indexed",
                                is_synthetic=True,
                            )
                        )

                req_file = art_dir / "requirements.json"
                gr_file = art_dir / "groundability_report.json"
                if req_file.exists():
                    db.add(
                        RequirementsRecord(
                            id=f"req_{project_id}",
                            project_id=project_id,
                            run_id=run_id,
                            requirements_json=req_file.read_text(encoding="utf-8"),
                            groundability_json=gr_file.read_text(encoding="utf-8") if gr_file.exists() else "{}",
                        )
                    )

                final_file = art_dir / "final_report.json"
                final_data = json.loads(final_file.read_text(encoding="utf-8")) if final_file.exists() else {}
                opt_file = art_dir / "optimization_log.json"
                opt_data = json.loads(opt_file.read_text(encoding="utf-8")) if opt_file.exists() else {}
                scorecards = opt_data.get("scorecards") or []
                best_iter = int(opt_data.get("best_iteration", 0) or 0)
                best_sc = next((s for s in scorecards if s.get("iteration") == best_iter), scorecards[0] if scorecards else {})

                db.add(
                    FactoryRun(
                        id=run_id,
                        project_id=project_id,
                        status="completed",
                        current_stage="completed",
                        execution_mode=str(final_data.get("execution_mode", "deterministic_fallback")),
                        configured_provider=settings.llm_provider,
                        active_provider="none",
                        initial_score=opt_data.get("initial_score", best_sc.get("overall_score")),
                        best_score=opt_data.get("best_score", best_sc.get("overall_score")),
                        best_iteration=best_iter,
                        iterations_executed=int(opt_data.get("iterations_executed", len(scorecards)) or 1),
                        eval_total=int(best_sc.get("total_tests", 25) or 25),
                        eval_passed=int(best_sc.get("passed_tests", 25) or 25),
                        eval_failed=int(best_sc.get("failed_tests", 0) or 0),
                        readiness_status=str(final_data.get("readiness_status", "Ready")),
                        artifact_dir=str(run_dir),
                        index_dir=str(index_dir if index_dir.exists() else self._indexes_dir(project_id, run_id)),
                        started_at=_utc_now(),
                        completed_at=_utc_now(),
                    )
                )

                ag_file = art_dir / "agent_definition.json"
                if ag_file.exists():
                    ag_raw = ag_file.read_text(encoding="utf-8")
                    ag_data = json.loads(ag_raw)
                    db.add(
                        AgentDefinitionRecord(
                            id=f"ag_{run_id}",
                            project_id=project_id,
                            run_id=run_id,
                            version=int(ag_data.get("version", 0) or 0),
                            agent_name=str(ag_data.get("agent_name", name)),
                            definition_json=ag_raw,
                        )
                    )

                ds_file = art_dir / "eval_dataset.json"
                if ds_file.exists():
                    ds_data = json.loads(ds_file.read_text(encoding="utf-8"))
                    for c in ds_data.get("cases", []):
                        db.add(
                            EvaluationCaseRecord(
                                id=f"{run_id}_{c['test_id']}",
                                run_id=run_id,
                                test_id=c["test_id"],
                                category=c["category"],
                                question=c["question"],
                                expected_behavior=c.get("expected_behavior", "answer"),
                                expected_facts_json=json.dumps(c.get("expected_facts", [])),
                                expected_sources_json=json.dumps(c.get("expected_sources", [])),
                                evaluation_criteria=c.get("evaluation_criteria", ""),
                            )
                        )

                for sc in scorecards:
                    it = int(sc.get("iteration", 0))
                    for res in sc.get("results", []):
                        db.add(
                            EvaluationResultRecord(
                                id=f"{run_id}_i{it}_{res['test_id']}",
                                run_id=run_id,
                                iteration=it,
                                test_id=res["test_id"],
                                category=res["category"],
                                passed=bool(res.get("passed", False)),
                                composite_score=float(res.get("composite_score", 0.0)),
                                answer_correctness=float(res.get("answer_correctness", 0.0)),
                                grounding_score=float(res.get("grounding_score", 0.0)),
                                citation_score=float(res.get("citation_score", 0.0)),
                                refusal_score=float(res.get("refusal_score", 0.0)),
                                retrieval_score=float(res.get("retrieval_score", 0.0)),
                                agent_answer=str(res.get("agent_answer", "")),
                                retrieved_sources_json=json.dumps(res.get("retrieved_sources", [])),
                                cited_sources_json=json.dumps(res.get("cited_sources", [])),
                                tools_used_json=json.dumps(res.get("tools_used", [])),
                                refused=bool(res.get("refused", False)),
                                failure_category=res.get("failure_category"),
                                failure_reason=str(res.get("failure_reason", "")),
                                judge_mode=str(res.get("judge_mode", "deterministic_hybrid")),
                            )
                        )

                for log in opt_data.get("logs", []):
                    db.add(
                        OptimizationIterationRecord(
                            id=f"{run_id}_opt_{log['iteration']}",
                            run_id=run_id,
                            iteration=int(log["iteration"]),
                            failure_category=str(log.get("failure_category", "")),
                            root_cause=str(log.get("root_cause", "")),
                            failed_test_ids_json=json.dumps(log.get("failed_test_ids", [])),
                            config_before_json=json.dumps(log.get("configuration_before", {})),
                            config_after_json=json.dumps(log.get("configuration_after", {})),
                            change_made=str(log.get("change_made", "")),
                            reason=str(log.get("reason", "")),
                            previous_score=float(log.get("previous_score", 0.0)),
                            new_score=float(log.get("new_score", 0.0)),
                            score_delta=float(log.get("score_delta", 0.0)),
                            kept_change=bool(log.get("kept_change", True)),
                        )
                    )

                db.add(
                    RunEvent(
                        run_id=run_id,
                        project_id=project_id,
                        stage="completed",
                        level="info",
                        message=f"Seeded committed run {run_id}.",
                    )
                )
                db.commit()
                seeded += 1
                logger.info("Seeded committed demo project %s (%s)", project_id, run_id)
        return seeded


def get_platform_service() -> PlatformService:
    return PlatformService()
