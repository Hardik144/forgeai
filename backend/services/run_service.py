"""Service layer connecting FastAPI and Streamlit to the ForgeFactory engine."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.core.config import get_safe_config_summary, get_settings
from backend.models.schemas import ChatResponse, ClarificationAnswer
from engine.chat_runner import GenericChatRunner
from engine.factory import ForgeFactory
from tools.registry import get_tool_registry


class RunService:
    """Thread-safe facade over ForgeFactory and GenericChatRunner."""

    def __init__(self, artifacts_dir: Path | None = None) -> None:
        self.factory = ForgeFactory(artifacts_dir=artifacts_dir)

    def get_dashboard_metrics(self) -> dict[str, Any]:
        runs = self.factory.list_runs()
        total_runs = len(runs)
        generated_agents = sum(1 for r in runs if r.get("has_agent"))
        processed_docs = sum(int(r.get("document_count", 0)) for r in runs)
        total_eval_cases = sum(int(r.get("total_tests", 0)) for r in runs)
        scored_runs = [float(r["best_score"]) for r in runs if "best_score" in r]
        avg_score = round(sum(scored_runs) / len(scored_runs), 4) if scored_runs else 0.0
        total_opt_iters = sum(int(r.get("iterations_executed", 0)) for r in runs)
        return {
            "total_runs": total_runs,
            "generated_agents": generated_agents,
            "processed_documents": processed_docs,
            "total_eval_cases": total_eval_cases,
            "average_eval_score": avg_score,
            "optimization_iterations": total_opt_iters,
            "runs": runs,
            "recent_activity": self.get_recent_activity(limit=12),
            "runtime_config": get_safe_config_summary(),
        }

    def get_recent_activity(self, limit: int = 12) -> list[dict[str, Any]]:
        """Build chronological activity events strictly from real persisted run artifacts."""
        events: list[dict[str, Any]] = []
        if not self.factory.artifacts_dir.exists():
            return events

        for run_dir in sorted(self.factory.artifacts_dir.iterdir()):
            if not run_dir.is_dir() or run_dir.name.startswith("."):
                continue
            rid = run_dir.name
            for fname, stage_label in [
                ("clarification_questions.json", "Intake & Document Ingestion"),
                ("requirements.json", "Requirements & Groundability"),
                ("agent_definition.json", "Agent Definition & Index Build"),
                ("eval_dataset.json", "Evaluation Dataset Generated"),
                ("optimization_log.json", "Critic-Optimizer Loop Completed"),
                ("final_report.json", "Honest Quality Report Exported"),
            ]:
                fp = run_dir / fname
                if not fp.exists():
                    continue
                ts = datetime.fromtimestamp(fp.stat().st_mtime, tz=timezone.utc).isoformat()
                detail = fname
                try:
                    data = json.loads(fp.read_text(encoding="utf-8"))
                    if fname == "requirements.json":
                        ts = data.get("created_at", ts)
                        detail = f"Domain: {data.get('domain', '—')}"
                    elif fname == "agent_definition.json":
                        ts = data.get("created_at", ts)
                        tools = ", ".join(data.get("selected_tools") or []) or "Retrieval only"
                        detail = f"{data.get('agent_name', rid)} | Tools: {tools}"
                    elif fname == "eval_dataset.json":
                        ts = data.get("created_at", ts)
                        detail = f"{data.get('total_cases', 0)} cases ({data.get('generation_method', '')})"
                    elif fname == "optimization_log.json":
                        detail = (
                            f"Initial {data.get('initial_score', 0):.1%} -> Best {data.get('best_score', 0):.1%} "
                            f"({data.get('iterations_executed', 0)}/{data.get('max_iterations', 3)} iters)"
                        )
                    elif fname == "final_report.json":
                        ts = data.get("generated_at", ts)
                        detail = f"Verdict: {data.get('readiness_status', '—')}"
                except Exception:
                    pass
                events.append({
                    "timestamp": ts,
                    "run_id": rid,
                    "stage": stage_label,
                    "detail": detail,
                })
        events.sort(key=lambda e: e["timestamp"], reverse=True)
        return events[:limit]

    def list_runs(self) -> list[dict[str, Any]]:
        return self.factory.list_runs()

    def load_run(self, run_id: str) -> dict[str, Any]:
        return self.factory.load_run(run_id)

    def create_run(self, brief: str, files: list[tuple[str, bytes]], run_id: str | None = None) -> dict[str, Any]:
        return self.factory.create_run(brief=brief, uploaded_files=files, run_id=run_id)

    def generate_requirements_and_groundability(
        self,
        run_id: str,
        answers: list[dict[str, str]],
        additional_restricted_topics: list[str] | None = None,
    ) -> dict[str, Any]:
        parsed = [ClarificationAnswer(question_id=a["question_id"], answer=a["answer"]) for a in answers]
        return self.factory.generate_requirements_and_groundability(
            run_id=run_id,
            answers=parsed,
            additional_restricted_topics=additional_restricted_topics,
        )

    def build_agent_from_requirements(
        self,
        run_id: str,
        additional_restricted_topics: list[str] | None = None,
    ) -> dict[str, Any]:
        return self.factory.build_agent_from_requirements(
            run_id=run_id,
            additional_restricted_topics=additional_restricted_topics,
        )

    def clarify_and_build(self, run_id: str, answers: list[dict[str, str]]) -> dict[str, Any]:
        parsed = [ClarificationAnswer(question_id=a["question_id"], answer=a["answer"]) for a in answers]
        return self.factory.submit_clarifications_and_build(run_id=run_id, answers=parsed)

    def get_artifact_content(self, run_id: str, filename: str) -> str:
        safe_name = Path(filename).name
        fp = self.factory.artifacts_dir / run_id / safe_name
        if not fp.exists() or not fp.is_file():
            raise FileNotFoundError(f"Artifact '{safe_name}' not found for run '{run_id}'.")
        return fp.read_text(encoding="utf-8")

    def list_eval_result_files(self, run_id: str) -> list[str]:
        run_dir = self.factory.artifacts_dir / run_id
        if not run_dir.exists():
            return []
        return sorted(p.name for p in run_dir.iterdir() if p.is_file() and p.name.startswith("eval_results_iter_") and p.name.endswith(".json"))

    def evaluate_and_optimize(
        self,
        run_id: str,
        max_iterations: int | None = None,
        acceptance_threshold: float | None = None,
    ) -> dict[str, Any]:
        return self.factory.run_evaluation_and_optimization(
            run_id=run_id,
            max_iterations=max_iterations,
            acceptance_threshold=acceptance_threshold,
        )

    def chat(self, run_id: str, message: str) -> ChatResponse:
        run_dir = self.factory.artifacts_dir / run_id
        runner = GenericChatRunner.from_run_dir(run_dir)
        return runner.chat(message)

    def get_report(self, run_id: str, fmt: str = "json") -> str:
        run_dir = self.factory.artifacts_dir / run_id
        filename = "final_report.md" if fmt.lower() == "md" else "final_report.json"
        fp = run_dir / filename
        if not fp.exists():
            raise FileNotFoundError(f"Report {filename} not found for run {run_id}.")
        return fp.read_text(encoding="utf-8")

    @staticmethod
    def list_tools() -> list[dict[str, Any]]:
        return get_tool_registry().list_tools()


def get_run_service() -> RunService:
    return RunService(artifacts_dir=get_settings().artifacts_dir)
