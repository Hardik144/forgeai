"""Execute versioned v2 experiment runs (demo_01_hr_v2, demo_02_procurement_v2, validation_03_warranty_v2)
without overwriting the original v1 baseline artifacts, and generate regression & adversarial reports.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.services.platform_service import PlatformService


def main() -> None:
    service = PlatformService()
    experiments = [
        ("proj_demo_hr", "demo_01_hr", "demo_01_hr_v2"),
        ("proj_demo_procurement", "demo_02_procurement", "demo_02_procurement_v2"),
        ("proj_validation_warranty", "validation_03_warranty", "validation_03_warranty_v2"),
    ]

    summary: list[dict] = []
    for project_id, base_run_id, new_run_id in experiments:
        print(f"\n=== Running Versioned Experiment {new_run_id} (baseline: {base_run_id}) ===")
        run_res = service.start_factory_run(project_id=project_id, run_id=new_run_id, background=False)

        # Mirror to artifacts/<new_run_id> without touching artifacts/<base_run_id>
        src_run_dir = service._run_dir(project_id, new_run_id)
        mirror_dir = BASE_DIR / "artifacts" / new_run_id
        if mirror_dir.exists():
            shutil.rmtree(mirror_dir)
        mirror_dir.mkdir(parents=True, exist_ok=True)
        for item in src_run_dir.iterdir():
            if item.is_file():
                shutil.copy2(item, mirror_dir / item.name)
        src_docs = service._docs_dir(project_id)
        if src_docs.exists():
            shutil.copytree(src_docs, mirror_dir / "documents", dirs_exist_ok=True)
        src_idx = service._indexes_dir(project_id, new_run_id)
        if src_idx.exists():
            shutil.copytree(src_idx, mirror_dir / "chroma_index", dirs_exist_ok=True)

        # Compare baseline vs new versioned run
        comparison = service.compare_experiments(
            project_id=project_id,
            baseline_run_id=base_run_id,
            candidate_run_id=new_run_id,
        )
        (src_run_dir / "regression_report.json").write_text(json.dumps(comparison, indent=2), encoding="utf-8")
        (mirror_dir / "regression_report.json").write_text(json.dumps(comparison, indent=2), encoding="utf-8")

        adv = service.get_adversarial_evaluation(new_run_id)
        ev = service.get_evaluations(new_run_id)
        sc = ev["scorecard"]

        summary.append({
            "project_id": project_id,
            "baseline_run_id": base_run_id,
            "versioned_run_id": new_run_id,
            "same_immutable_dataset": comparison["same_immutable_dataset"],
            "dataset_hash": comparison["dataset_hash"],
            "baseline_score": comparison["baseline_overall_score"],
            "new_score": comparison["candidate_overall_score"],
            "score_delta": comparison["overall_delta"],
            "passed_tests": f"{sc['passed_tests']}/{sc['total_tests']}",
            "newly_passed_count": len(comparison["newly_passed_tests"]),
            "newly_failed_count": len(comparison["newly_failed_tests"]),
            "has_blocking_regression": comparison["has_blocking_regression"],
            "metrics": {
                k: sc["metrics"][k]
                for k in (
                    "accuracy",
                    "grounding_score",
                    "citation_precision",
                    "citation_completeness",
                    "refusal_precision",
                    "refusal_recall",
                    "retrieval_recall_at_k",
                    "mrr",
                    "ndcg_at_k",
                    "unsupported_claim_rate",
                    "abstention_rate",
                )
            },
            "adversarial_pass_rate": f"{adv['passed_adversarial_cases']}/{adv['total_adversarial_cases']}",
            "readiness_status": run_res["readiness_status"],
        })

    print("\n=== VERSIONED EXPERIMENTS COMPARISON SUMMARY ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
