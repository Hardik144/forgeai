"""Independent QA tests for technical audit telemetry, staged workflow, demo consistency, and unseen domains."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.core.config import get_safe_config_summary
from engine.chat_runner import GenericChatRunner
from engine.factory import ForgeFactory
from main import app


def test_ai_execution_telemetry_distinguishes_configured_vs_active(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("LLM_API_KEY", "")
    summary = get_safe_config_summary()
    assert summary["configured_provider"] == "openai_compatible"
    assert summary["configured_model"] == "gpt-4o-mini"
    assert summary["active_provider"] == "none"
    assert summary["actual_llm_execution"] is False
    assert summary["execution_mode"] == "deterministic_fallback"
    assert summary["fallback_reason"]


def test_staged_requirements_review_before_agent_build(tmp_path: Path) -> None:
    docs_dir = tmp_path / "finops"
    docs_dir.mkdir()
    (docs_dir / "cloud_finops_policy.txt").write_text(
        "1. Budget Alerts\nEngineering teams must configure 80% monthly spend alerts on all cloud projects.\n"
        "2. Reserved Instances\nCommitments over $5,000 require FinOps Director sign-off within 5 business days.\n",
        encoding="utf-8",
    )
    (docs_dir / "vm_pricing.csv").write_text(
        "sku,tier,hourly_usd,region\nVM-STD-4,General,0.19,us-east\nVM-MEM-16,Memory,0.68,eu-west\n",
        encoding="utf-8",
    )

    factory = ForgeFactory(artifacts_dir=tmp_path / "artifacts")
    s1 = factory.create_run(
        brief="I need an assistant for FinOps analysts covering cloud budget alerts and VM pricing tiers.",
        source_dir=docs_dir,
        run_id="test_finops",
    )
    assert 1 <= len(s1["questions"]) <= 5

    # Stage 2A: Review requirements & groundability BEFORE agent exists
    s2a = factory.generate_requirements_and_groundability(
        "test_finops",
        additional_restricted_topics=["employee payroll bonuses"],
    )
    run_dir = tmp_path / "artifacts" / "test_finops"
    assert (run_dir / "requirements.json").exists()
    assert (run_dir / "groundability_report.json").exists()
    assert not (run_dir / "agent_definition.json").exists()
    assert "employee payroll bonuses" in s2a["requirements"]["must_refuse_topics"]

    # Stage 2B: Approve and build agent dynamically
    s2b = factory.build_agent_from_requirements("test_finops")
    ag = s2b["agent_definition"]
    assert (run_dir / "agent_definition.json").exists()
    assert "csv_lookup" in ag["selected_tools"]
    assert "calculator" in ag["selected_tools"]
    assert "weather" not in ag["selected_tools"]

    # Stage 3: Full eval + bounded optimizer + chat runner on unseen domain
    s3 = factory.run_evaluation_and_optimization("test_finops")
    assert s3["eval_dataset"]["total_cases"] >= 20
    assert s3["optimization_history"]["iterations_executed"] <= 3

    runner = GenericChatRunner.from_run_dir(run_dir)
    resp = runner.chat("What is the hourly_usd for VM-STD-4 in vm_pricing.csv?")
    assert not resp.refused
    assert "0.19" in resp.answer
    assert "vm_pricing.csv" in resp.citations


def test_demo_artifacts_integrity_and_score_consistency() -> None:
    artifacts_root = Path(__file__).resolve().parents[1] / "artifacts"
    for rid in ("demo_01_hr", "demo_02_procurement"):
        d = artifacts_root / rid
        ds = json.loads((d / "eval_dataset.json").read_text(encoding="utf-8"))
        opt = json.loads((d / "optimization_log.json").read_text(encoding="utf-8"))
        rep = json.loads((d / "final_report.json").read_text(encoding="utf-8"))

        assert ds["total_cases"] >= 20
        assert len(ds["cases"]) == ds["total_cases"]
        for cat in ("answerable", "out_of_scope", "ambiguous", "multi_document", "missing_info"):
            assert ds["category_counts"][cat] >= 1

        assert opt["max_iterations"] == 3
        assert opt["iterations_executed"] <= 3
        best_sc = opt["scorecards"][opt["best_iteration"]]
        assert best_sc["overall_score"] == rep["final_scorecard"]["overall_score"]
        assert best_sc["passed_tests"] + best_sc["failed_tests"] == best_sc["total_tests"]


def test_provider_status_and_artifact_download_endpoints() -> None:
    with TestClient(app) as client:
        status_resp = client.get("/api/provider/status")
        assert status_resp.status_code == 200
        status_payload = status_resp.json()
        assert "configured_provider" in status_payload
        assert "active_provider" in status_payload
        assert "execution_mode" in status_payload
        assert "actual_llm_execution" in status_payload
        assert "telemetry" in status_payload

        projects_resp = client.get("/api/projects")
        assert projects_resp.status_code == 200
        projects = {p["id"]: p for p in projects_resp.json()["projects"]}
        hr_run_id = projects["proj_demo_hr"]["latest_run_id"]
        assert hr_run_id

        art = client.get(f"/api/runs/{hr_run_id}/artifacts/requirements.json")
        assert art.status_code == 200
        req_payload = json.loads(art.text)
        assert req_payload["run_id"] == hr_run_id

        # Traversal protection
        bad_art = client.get(f"/api/runs/{hr_run_id}/artifacts/..%2F..%2F.env")
        assert bad_art.status_code in (400, 404)
