"""Unified ForgeFactory pipeline orchestrating all 9 mandatory ForgeAI modules."""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.core.config import get_settings
from backend.core.logging_config import get_logger
from backend.core.security import validate_uploaded_file
from backend.models.schemas import (
    AgentDefinition,
    ClarificationAnswer,
    ClarificationQuestion,
    EvalDataset,
    FinalReport,
    GroundabilityReport,
    OptimizationHistory,
    ProcessedDocument,
    RequirementsSpec,
)
from engine.agent_generator import generate_agent_definition
from engine.document_processor import chunk_documents, process_documents_dir
from engine.eval_generator import generate_eval_dataset
from engine.groundability import evaluate_groundability
from engine.intake import build_requirements, generate_clarification_questions
from engine.optimizer import CriticOptimizer
from engine.reporter import generate_honest_report
from engine.retrieval import HybridRetriever

logger = get_logger("forgeai.factory")


class ForgeFactory:
    """End-to-end generic agent factory."""

    def __init__(self, artifacts_dir: Path | None = None) -> None:
        settings = get_settings()
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir else settings.artifacts_dir
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)

    def create_run(
        self,
        brief: str,
        uploaded_files: list[tuple[str, bytes]] | None = None,
        source_dir: Path | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        """Stage 1: Create run workspace, validate & ingest documents, generate <=5 intake questions."""
        if not brief or len(brief.strip()) < 10:
            raise ValueError("Business brief must be at least 10 characters.")

        rid = run_id or f"run_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        run_dir = self.artifacts_dir / rid
        docs_dir = run_dir / "documents"
        docs_dir.mkdir(parents=True, exist_ok=True)

        if uploaded_files:
            for fname, data in uploaded_files:
                val = validate_uploaded_file(fname, data)
                (docs_dir / val.safe_filename).write_bytes(data)

        if source_dir:
            src = Path(source_dir)
            if not src.exists():
                raise FileNotFoundError(f"Source directory not found: {src}")
            for p in sorted(src.iterdir()):
                if p.is_file() and not p.name.startswith("."):
                    data = p.read_bytes()
                    val = validate_uploaded_file(p.name, data)
                    (docs_dir / val.safe_filename).write_bytes(data)

        docs = process_documents_dir(docs_dir)
        if not docs:
            raise ValueError("At least one valid document must be provided.")

        (run_dir / "brief.txt").write_text(brief.strip(), encoding="utf-8")
        (run_dir / "processed_documents.json").write_text(
            json.dumps([d.model_dump() for d in docs], indent=2),
            encoding="utf-8",
        )

        questions, exec_mode, fallback_reason = generate_clarification_questions(brief.strip(), docs, max_questions=5)
        (run_dir / "clarification_questions.json").write_text(
            json.dumps(
                {
                    "run_id": rid,
                    "execution_mode": exec_mode,
                    "fallback_reason": fallback_reason,
                    "questions": [q.model_dump() for q in questions],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        logger.info("Created run %s with %d documents and %d clarification questions.", rid, len(docs), len(questions))
        return {
            "run_id": rid,
            "run_dir": str(run_dir),
            "documents": [d.metadata.model_dump() for d in docs],
            "questions": [q.model_dump() for q in questions],
            "execution_mode": exec_mode,
            "fallback_reason": fallback_reason,
        }

    def generate_requirements_and_groundability(
        self,
        run_id: str,
        answers: list[ClarificationAnswer] | None = None,
        additional_restricted_topics: list[str] | None = None,
    ) -> dict[str, Any]:
        """Stage 2A: Build requirements.json and groundability_report.json for user review prior to agent build."""
        run_dir = self.artifacts_dir / run_id
        if not run_dir.exists():
            raise FileNotFoundError(f"Run directory not found: {run_id}")

        brief = (run_dir / "brief.txt").read_text(encoding="utf-8")
        docs = self._load_processed_docs(run_dir)

        q_payload = json.loads((run_dir / "clarification_questions.json").read_text(encoding="utf-8"))
        questions = [ClarificationQuestion.model_validate(q) for q in q_payload.get("questions", [])]
        ans_list = answers or []

        requirements = build_requirements(run_id, brief, docs, questions, ans_list)
        if additional_restricted_topics:
            merged = list(
                dict.fromkeys([
                    *requirements.must_refuse_topics,
                    *[t.strip() for t in additional_restricted_topics if t.strip()],
                ])
            )
            requirements.must_refuse_topics = merged
        (run_dir / "requirements.json").write_text(requirements.model_dump_json(indent=2), encoding="utf-8")

        initial_chunks = chunk_documents(docs, chunk_size=520, chunk_overlap=90)
        groundability = evaluate_groundability(run_id, requirements, docs, initial_chunks)
        (run_dir / "groundability_report.json").write_text(groundability.model_dump_json(indent=2), encoding="utf-8")

        logger.info("Generated requirements and groundability report for run %s.", run_id)
        return {
            "run_id": run_id,
            "requirements": requirements.model_dump(),
            "groundability_report": groundability.model_dump(),
        }

    def build_agent_from_requirements(
        self,
        run_id: str,
        additional_restricted_topics: list[str] | None = None,
    ) -> dict[str, Any]:
        """Stage 2B: Generate AgentDefinition from reviewed requirements + groundability and build ChromaDB index."""
        run_dir = self.artifacts_dir / run_id
        if not (run_dir / "requirements.json").exists() or not (run_dir / "groundability_report.json").exists():
            raise FileNotFoundError(f"Requirements and groundability report must exist for run '{run_id}' before building agent.")

        docs = self._load_processed_docs(run_dir)
        requirements = RequirementsSpec.model_validate_json((run_dir / "requirements.json").read_text(encoding="utf-8"))
        if additional_restricted_topics:
            requirements.must_refuse_topics = list(
                dict.fromkeys([
                    *requirements.must_refuse_topics,
                    *[t.strip() for t in additional_restricted_topics if t.strip()],
                ])
            )
            (run_dir / "requirements.json").write_text(requirements.model_dump_json(indent=2), encoding="utf-8")

        groundability = GroundabilityReport.model_validate_json((run_dir / "groundability_report.json").read_text(encoding="utf-8"))
        agent_def = generate_agent_definition(run_id, requirements, groundability, docs)
        (run_dir / "agent_definition.json").write_text(agent_def.model_dump_json(indent=2), encoding="utf-8")

        final_chunks = chunk_documents(
            docs,
            chunk_size=agent_def.retrieval_config.chunk_size,
            chunk_overlap=agent_def.retrieval_config.chunk_overlap,
        )
        (run_dir / "processed_documents.json").write_text(
            json.dumps([d.model_dump() for d in docs], indent=2),
            encoding="utf-8",
        )
        retriever = HybridRetriever(index_dir=run_dir / "chroma_index", chunks=final_chunks)
        retriever.rebuild_index(final_chunks)

        logger.info("Built agent '%s' for run %s (%d chunks indexed).", agent_def.agent_name, run_id, len(final_chunks))
        return {
            "run_id": run_id,
            "requirements": requirements.model_dump(),
            "groundability_report": groundability.model_dump(),
            "agent_definition": agent_def.model_dump(),
            "indexed_chunks": len(final_chunks),
        }

    def submit_clarifications_and_build(
        self,
        run_id: str,
        answers: list[ClarificationAnswer] | None = None,
    ) -> dict[str, Any]:
        """Stage 2 combined: Build requirements.json, run Groundability Guard, generate AgentDefinition, and build ChromaDB index."""
        self.generate_requirements_and_groundability(run_id=run_id, answers=answers)
        return self.build_agent_from_requirements(run_id=run_id)

    def run_evaluation_and_optimization(
        self,
        run_id: str,
        max_iterations: int | None = None,
        acceptance_threshold: float | None = None,
    ) -> dict[str, Any]:
        """Stage 3: Generate >=20 eval cases, run Judge + Critic-Optimizer (<=3 iters), and export honest reports."""
        run_dir = self.artifacts_dir / run_id
        requirements = RequirementsSpec.model_validate_json((run_dir / "requirements.json").read_text(encoding="utf-8"))
        groundability = GroundabilityReport.model_validate_json((run_dir / "groundability_report.json").read_text(encoding="utf-8"))
        agent_def = AgentDefinition.model_validate_json((run_dir / "agent_definition.json").read_text(encoding="utf-8"))
        docs = self._load_processed_docs(run_dir)
        retriever = HybridRetriever(index_dir=run_dir / "chroma_index")

        dataset = generate_eval_dataset(run_id, requirements, groundability, agent_def, docs, min_cases=22)
        (run_dir / "eval_dataset.json").write_text(dataset.model_dump_json(indent=2), encoding="utf-8")

        optimizer = CriticOptimizer(max_iterations=max_iterations, acceptance_threshold=acceptance_threshold)
        best_agent, history = optimizer.optimize(run_dir, agent_def, dataset, docs, retriever)

        report = generate_honest_report(run_dir, requirements, groundability, best_agent, history)
        logger.info(
            "Completed evaluation & optimization for %s: initial=%.4f, best=%.4f (%d iterations).",
            run_id,
            history.initial_score,
            history.best_score,
            history.iterations_executed,
        )
        return {
            "run_id": run_id,
            "eval_dataset": dataset.model_dump(),
            "optimization_history": history.model_dump(),
            "final_report": report.model_dump(),
        }

    def run_full_pipeline(
        self,
        brief: str,
        source_dir: Path | None = None,
        uploaded_files: list[tuple[str, bytes]] | None = None,
        clarification_answers: dict[str, str] | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        """Execute Intake -> Groundability -> Agent Gen -> Eval Gen -> Judge/Optimizer -> Reporting."""
        if run_id and (self.artifacts_dir / run_id).exists():
            shutil.rmtree(self.artifacts_dir / run_id)

        stage1 = self.create_run(
            brief=brief,
            uploaded_files=uploaded_files,
            source_dir=source_dir,
            run_id=run_id,
        )
        rid = stage1["run_id"]
        answers_list: list[ClarificationAnswer] = []
        if clarification_answers:
            for q in stage1["questions"]:
                qid = q["question_id"]
                if qid in clarification_answers:
                    answers_list.append(ClarificationAnswer(question_id=qid, answer=clarification_answers[qid]))

        stage2 = self.submit_clarifications_and_build(rid, answers_list)
        stage3 = self.run_evaluation_and_optimization(rid)
        return {
            "run_id": rid,
            "stage1": stage1,
            "stage2": stage2,
            "stage3": stage3,
        }

    def list_runs(self) -> list[dict[str, Any]]:
        """List all persisted runs and their actual summary metrics."""
        if not self.artifacts_dir.exists():
            return []
        runs: list[dict[str, Any]] = []
        for path in sorted(self.artifacts_dir.iterdir()):
            if not path.is_dir() or path.name.startswith("."):
                continue
            rid = path.name
            summary: dict[str, Any] = {
                "run_id": rid,
                "has_requirements": (path / "requirements.json").exists(),
                "has_groundability": (path / "groundability_report.json").exists(),
                "has_agent": (path / "agent_definition.json").exists(),
                "has_eval": (path / "eval_dataset.json").exists(),
                "has_report": (path / "final_report.json").exists(),
                "document_count": len([f for f in (path / "documents").iterdir() if f.is_file()]) if (path / "documents").exists() else 0,
                "updated_at": datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(),
            }
            if summary["has_requirements"]:
                req = RequirementsSpec.model_validate_json((path / "requirements.json").read_text(encoding="utf-8"))
                summary["domain"] = req.domain
                summary["created_at"] = req.created_at
            if summary["has_groundability"]:
                gr = GroundabilityReport.model_validate_json((path / "groundability_report.json").read_text(encoding="utf-8"))
                summary["groundability_score"] = gr.overall_groundability_score
            if summary["has_agent"]:
                ag = AgentDefinition.model_validate_json((path / "agent_definition.json").read_text(encoding="utf-8"))
                summary["agent_name"] = ag.agent_name
                summary["agent_version"] = ag.version
                summary["domain"] = ag.domain
                summary["selected_tools"] = ag.selected_tools
                summary["execution_mode"] = ag.execution_mode
                summary["agent_created_at"] = ag.created_at
            if summary["has_eval"]:
                ds = EvalDataset.model_validate_json((path / "eval_dataset.json").read_text(encoding="utf-8"))
                summary["total_tests"] = ds.total_cases
            if (path / "optimization_log.json").exists():
                opt = OptimizationHistory.model_validate_json((path / "optimization_log.json").read_text(encoding="utf-8"))
                summary["initial_score"] = opt.initial_score
                summary["best_score"] = opt.best_score
                summary["best_iteration"] = opt.best_iteration
                summary["iterations_executed"] = opt.iterations_executed
                best_sc = opt.scorecards[min(opt.best_iteration, len(opt.scorecards) - 1)]
                summary["total_tests"] = best_sc.total_tests
                summary["passed_tests"] = best_sc.passed_tests
                summary["failed_tests"] = best_sc.failed_tests
            if summary["has_report"]:
                rep = FinalReport.model_validate_json((path / "final_report.json").read_text(encoding="utf-8"))
                summary["readiness_status"] = rep.readiness_status
                summary["updated_at"] = rep.generated_at
            runs.append(summary)
        return runs

    def load_run(self, run_id: str) -> dict[str, Any]:
        run_dir = self.artifacts_dir / run_id
        if not run_dir.exists():
            raise FileNotFoundError(f"Run '{run_id}' does not exist.")
        bundle: dict[str, Any] = {"run_id": run_id}
        for key, filename in [
            ("brief", "brief.txt"),
            ("processed_documents", "processed_documents.json"),
            ("clarification_questions", "clarification_questions.json"),
            ("requirements", "requirements.json"),
            ("groundability_report", "groundability_report.json"),
            ("agent_definition", "agent_definition.json"),
            ("eval_dataset", "eval_dataset.json"),
            ("optimization_history", "optimization_log.json"),
            ("final_report", "final_report.json"),
            ("final_report_md", "final_report.md"),
        ]:
            fp = run_dir / filename
            if fp.exists():
                txt = fp.read_text(encoding="utf-8")
                bundle[key] = json.loads(txt) if filename.endswith(".json") else txt
        return bundle

    @staticmethod
    def _load_processed_docs(run_dir: Path) -> list[ProcessedDocument]:
        fp = run_dir / "processed_documents.json"
        if fp.exists():
            raw = json.loads(fp.read_text(encoding="utf-8"))
            return [ProcessedDocument.model_validate(item) for item in raw]
        return process_documents_dir(run_dir / "documents")
