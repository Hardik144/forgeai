"""Integration tests for core FastAPI platform endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from main import app


def test_health_tools_and_seeded_projects() -> None:
    with TestClient(app) as client:
        r_health = client.get("/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        r_api_health = client.get("/api/health")
        assert r_api_health.status_code == 200
        assert r_api_health.json()["status"] == "ok"

        r_tools = client.get("/api/tools")
        assert r_tools.status_code == 200
        names = {t["name"] for t in r_tools.json()["tools"]}
        assert {"csv_lookup", "calculator", "weather", "current_date"}.issubset(names)

        r_projects = client.get("/api/projects")
        assert r_projects.status_code == 200
        projects = {p["id"]: p for p in r_projects.json()["projects"]}
        assert {"proj_demo_hr", "proj_demo_procurement", "proj_validation_warranty"}.issubset(
            projects.keys()
        )

        # Verify persisted run and live chat against procurement project run
        proc_run_id = projects["proj_demo_procurement"]["latest_run_id"]
        assert proc_run_id
        r_chat = client.post(
            f"/api/runs/{proc_run_id}/chat",
            json={"message": "What are the specifications for SP-103?"},
        )
        assert r_chat.status_code == 200
        body = r_chat.json()
        assert "8900" in body["answer"] or "ABB TPL77-B" in body["answer"]

        hr_run_id = projects["proj_demo_hr"]["latest_run_id"]
        assert hr_run_id
        r_rep = client.get(f"/api/runs/{hr_run_id}/artifacts/final_report.md")
        assert r_rep.status_code == 200
        assert "ForgeAI Quality & Evaluation Report" in r_rep.text
