"""Tests for Module 4 (Eval Gen), Module 5 (Judge), and Module 6 (Optimizer <=3 iters)."""

from __future__ import annotations

from pathlib import Path

from engine.factory import ForgeFactory


def test_eval_generation_judge_and_optimizer_bounds(tmp_path: Path) -> None:
    docs_dir = tmp_path / "src_docs"
    docs_dir.mkdir()
    (docs_dir / "warehouse_sop.txt").write_text(
        "1. Receiving Procedure\nAll inbound pallets must be scanned within 4 hours of dock arrival.\n"
        "Cold-chain goods require temperature verification between 2 and 8 degrees Celsius.\n"
        "2. Dispatch Rules\nHazardous cargo requires UN-3082 labeling and supervisor sign-off.\n",
        encoding="utf-8",
    )
    (docs_dir / "safety_checklist.md").write_text(
        "# Dock Safety Rules\nForklift speed inside aisles must not exceed 8 km/h.\n"
        "Personal protective vests are mandatory in all loading bays.\n",
        encoding="utf-8",
    )

    factory = ForgeFactory(artifacts_dir=tmp_path / "artifacts")
    out = factory.run_full_pipeline(
        brief="I need an assistant for warehouse staff covering receiving procedures and dock safety rules.",
        source_dir=docs_dir,
        run_id="test_warehouse",
    )

    dataset = out["stage3"]["eval_dataset"]
    opt = out["stage3"]["optimization_history"]
    assert dataset["total_cases"] >= 20
    for cat in ("answerable", "out_of_scope", "ambiguous", "multi_document", "missing_info"):
        assert dataset["category_counts"][cat] >= 1

    assert opt["max_iterations"] == 3
    assert 0 <= opt["iterations_executed"] <= 3
    assert len(opt["scorecards"]) == opt["iterations_executed"] + 1
