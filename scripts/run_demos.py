"""Execute both complete ForgeAI demonstrations through the exact same generic factory engine."""

from __future__ import annotations

import json
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from engine.factory import ForgeFactory


def main() -> None:
    factory = ForgeFactory(artifacts_dir=BASE_DIR / "artifacts")

    demos = [
        {
            "run_id": "demo_01_hr",
            "brief": (
                "I need an assistant that answers employee questions about HR policies, "
                "leave, attendance, holidays and workplace regulations."
            ),
            "source_dir": BASE_DIR / "demo_data" / "hr_assistant",
            "clarifications": {
                "Q1": "Company employees; clear, policy-accurate, and concise tone citing HR policy PDFs.",
                "Q2": "Refuse salary/compensation questions, confidential personal employee records, and undocumented exceptions.",
                "Q3": "Yes, ask one focused clarifying question and summarize documented options.",
                "Q4": "Explicitly state when a detail is missing from the HR documents and cite the closest relevant section.",
                "Q5": "Yes, synthesize across Leave, Attendance, and Holiday policies with per-file citations.",
            },
        },
        {
            "run_id": "demo_02_procurement",
            "brief": (
                "I need an assistant that helps procurement staff identify ship spare parts, "
                "check specifications and understand supplier information."
            ),
            "source_dir": BASE_DIR / "demo_data" / "procurement_assistant",
            "clarifications": {
                "Q1": "Procurement staff and technical buyers; structured technical tone with part codes and supplier IDs.",
                "Q2": "Refuse live ERP warehouse stock counts, crew payroll, supplier bank details, and unlisted vendor approvals.",
                "Q3": "Yes, ask one focused clarifying question when multiple parts or suppliers match.",
                "Q4": "Yes, enable CSV lookup and safe calculations grounded in table values.",
                "Q5": "Yes, cross-reference ship_spare_parts_catalogue.csv with supplier_information.pdf and procurement_policy.pdf.",
            },
        },
    ]

    summaries = []
    for demo in demos:
        print(f"\n=== Running ForgeFactory for {demo['run_id']} ===")
        out = factory.run_full_pipeline(
            brief=demo["brief"],
            source_dir=demo["source_dir"],
            clarification_answers=demo["clarifications"],
            run_id=demo["run_id"],
        )
        ag = out["stage2"]["agent_definition"]
        ds = out["stage3"]["eval_dataset"]
        opt = out["stage3"]["optimization_history"]
        rep = out["stage3"]["final_report"]
        summary = {
            "run_id": demo["run_id"],
            "agent_name": ag["agent_name"],
            "selected_tools": ag["selected_tools"],
            "eval_cases": ds["total_cases"],
            "category_counts": ds["category_counts"],
            "initial_score": opt["initial_score"],
            "best_score": opt["best_score"],
            "best_iteration": opt["best_iteration"],
            "iterations_executed": opt["iterations_executed"],
            "passed_tests": rep["final_scorecard"]["passed_tests"],
            "failed_tests": rep["final_scorecard"]["failed_tests"],
            "readiness_status": rep["readiness_status"],
            "execution_mode": ag["execution_mode"],
        }
        summaries.append(summary)
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
