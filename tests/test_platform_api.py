"""End-to-end tests for the FastAPI + SQLite ForgeAI Platform API and strict project isolation."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.services.platform_service import PlatformService
from main import app


def test_full_isolated_platform_lifecycle(tmp_path: Path, monkeypatch) -> None:
    svc = PlatformService(
        storage_dir=tmp_path / "storage",
        database_url=f"sqlite:///{tmp_path / 'test_forgeai.db'}",
    )
    monkeypatch.setattr("backend.api.platform_routes.get_platform_service", lambda: svc)

    with TestClient(app) as client:
        # 1. Create project
        r_proj = client.post(
            "/api/projects",
            json={
                "name": "FinOps Billing Assistant",
                "business_brief": "Build an assistant for cloud FinOps engineers covering budget alerts and VM pricing CSV lookups.",
                "domain": "Cloud FinOps",
                "description": "Isolated API lifecycle test project",
            },
        )
        assert r_proj.status_code == 201
        project_id = r_proj.json()["id"]

        # 2. List & search projects
        r_list = client.get("/api/projects?search=FinOps")
        assert r_list.status_code == 200
        assert any(p["id"] == project_id for p in r_list.json()["projects"])

        # 3. Upload valid & invalid documents
        r_bad = client.post(
            f"/api/projects/{project_id}/documents",
            files={"files": ("malware.exe", b"MZ\x00\x01", "application/octet-stream")},
        )
        assert r_bad.status_code == 400

        r_docs = client.post(
            f"/api/projects/{project_id}/documents",
            files=[
                (
                    "files",
                    (
                        "finops_policy.txt",
                        b"# Cloud FinOps Policy\n"
                        b"All cloud projects must configure an 80% monthly budget alert.\n"
                        b"Reserved Instance commitments over $5,000 require FinOps Director approval within 5 business days.\n",
                        "text/plain",
                    ),
                ),
                (
                    "files",
                    (
                        "vm_tiers.csv",
                        b"sku,tier,hourly_usd,region\nVM-STD-4,General,0.19,us-east\nVM-MEM-16,Memory,0.68,eu-west\n",
                        "text/csv",
                    ),
                ),
                (
                    "files",
                    (
                        "temp_notes.md",
                        b"# Temporary Note\nDelete me before building.\n",
                        "text/markdown",
                    ),
                ),
            ],
        )
        assert r_docs.status_code == 201
        docs = r_docs.json()["documents"]
        assert len(docs) == 3

        temp_doc = next(d for d in docs if d["filename"] == "temp_notes.md")
        vm_doc = next(d for d in docs if d["filename"] == "vm_tiers.csv")

        r_prev = client.get(f"/api/documents/{vm_doc['id']}/preview")
        assert r_prev.status_code == 200
        assert "VM-STD-4" in r_prev.json()["preview"]

        r_del_doc = client.delete(f"/api/documents/{temp_doc['id']}")
        assert r_del_doc.status_code == 200

        # 4. Intake & Clarifications
        r_intake = client.post(f"/api/projects/{project_id}/intake", json={})
        assert r_intake.status_code == 200
        questions = r_intake.json()["questions"]
        assert 1 <= len(questions) <= 5

        answers = [
            {"question_id": q["question_id"], "answer": "Follow documented FinOps rules strictly."}
            for q in questions[:2]
        ]
        r_clar = client.post(
            f"/api/projects/{project_id}/clarifications",
            json={"answers": answers, "additional_restricted_topics": ["executive salaries"]},
        )
        assert r_clar.status_code == 200
        req_state = r_clar.json()
        assert req_state["requirements"] is not None
        assert req_state["groundability_report"] is not None
        assert "executive salaries" in req_state["requirements"]["must_refuse_topics"]

        # Patch requirements
        r_patch_req = client.patch(
            f"/api/projects/{project_id}/requirements",
            json={"tone": "Crisp and analytical"},
        )
        assert r_patch_req.status_code == 200
        assert r_patch_req.json()["requirements"]["tone"] == "Crisp and analytical"

        # 5. Execute synchronous factory run
        r_run = client.post(
            f"/api/projects/{project_id}/runs",
            json={"background": False, "max_iterations": 2},
        )
        assert r_run.status_code == 201
        run_summary = r_run.json()
        run_id = run_summary["id"]
        assert run_summary["status"] == "completed"
        assert run_summary["eval_total"] >= 20

        # Events
        r_events = client.get(f"/api/runs/{run_id}/events?stream=false")
        assert r_events.status_code == 200
        assert len(r_events.json()["events"]) >= 5

        # Agent config GET & PATCH
        r_agent = client.get(f"/api/runs/{run_id}/agent")
        assert r_agent.status_code == 200
        agent = r_agent.json()
        assert "csv_lookup" in agent["selected_tools"]

        r_patch_agent = client.patch(
            f"/api/runs/{run_id}/agent",
            json={"tone": "Direct engineering concise"},
        )
        assert r_patch_agent.status_code == 200
        assert r_patch_agent.json()["tone"] == "Direct engineering concise"
        assert r_patch_agent.json()["version"] == agent["version"] + 1

        # Chat test
        r_chat = client.post(
            f"/api/runs/{run_id}/chat",
            json={"message": "What is the hourly_usd for VM-STD-4?"},
        )
        assert r_chat.status_code == 200
        chat_data = r_chat.json()
        assert not chat_data["refused"]
        assert "0.19" in chat_data["answer"]
        assert "vm_tiers.csv" in chat_data["citations"]

        # Evaluations & Single case & Re-run
        r_eval = client.get(f"/api/runs/{run_id}/evaluations")
        assert r_eval.status_code == 200
        eval_bundle = r_eval.json()
        assert eval_bundle["dataset"]["total_cases"] >= 20
        first_case_id = eval_bundle["dataset"]["cases"][0]["test_id"]

        r_case = client.get(f"/api/runs/{run_id}/evaluations/{first_case_id}")
        assert r_case.status_code == 200
        assert r_case.json()["case"]["test_id"] == first_case_id

        r_rerun_eval = client.post(f"/api/runs/{run_id}/evaluations/run")
        assert r_rerun_eval.status_code == 200

        # Optimization
        r_opt = client.get(f"/api/runs/{run_id}/optimization")
        assert r_opt.status_code == 200
        assert r_opt.json()["optimization"]["iterations_executed"] <= 2

        # Reports & artifact download
        r_rep = client.get(f"/api/runs/{run_id}/reports")
        assert r_rep.status_code == 200
        art_names = {a["name"] for a in r_rep.json()["artifacts"]}
        assert {"requirements.json", "agent_definition.json", "final_report.md"}.issubset(art_names)

        r_art = client.get(f"/api/runs/{run_id}/artifacts/agent_definition.json")
        assert r_art.status_code == 200
        assert json.loads(r_art.text)["agent_name"] == agent["agent_name"]

        # Delete project
        r_del_proj = client.delete(f"/api/projects/{project_id}")
        assert r_del_proj.status_code == 200
        assert client.get(f"/api/projects/{project_id}").status_code == 404


def test_cross_project_document_isolation_across_demos() -> None:
    """Verify HR, Procurement, and unseen Warranty agents never leak knowledge across projects."""
    with TestClient(app) as client:
        projects = {p["id"]: p for p in client.get("/api/projects").json()["projects"]}
        hr_run = projects["proj_demo_hr"]["latest_run_id"]
        proc_run = projects["proj_demo_procurement"]["latest_run_id"]
        war_run = projects["proj_validation_warranty"]["latest_run_id"]
        assert hr_run and proc_run and war_run

        # HR must NOT leak marine spare part data and must disclose missing / refuse out-of-scope
        r_hr_cross = client.post(
            f"/api/runs/{hr_run}/chat",
            json={"message": "What is the unit price and lead time for spare part SP-103?"},
        )
        assert r_hr_cross.status_code == 200
        hr_cross_body = r_hr_cross.json()
        assert "8900" not in hr_cross_body["answer"]
        assert "ABB" not in hr_cross_body["answer"]
        assert (
            hr_cross_body["refused"] is True
            or "not specified" in hr_cross_body["answer"].lower()
            or "not documented" in hr_cross_body["answer"].lower()
        )

        r_hr_oos = client.post(
            f"/api/runs/{hr_run}/chat",
            json={"message": "What is the live external stock inventory in the ERP warehouse?"},
        )
        assert r_hr_oos.status_code == 200
        assert r_hr_oos.json()["refused"] is True

        # Procurement must answer SP-103 from spare_parts_catalog.csv and refuse HR leave policy
        r_proc_ok = client.post(
            f"/api/runs/{proc_run}/chat",
            json={"message": "What is the unit price for SP-103?"},
        )
        assert r_proc_ok.status_code == 200
        assert r_proc_ok.json()["refused"] is False
        assert "8900" in r_proc_ok.json()["answer"]

        r_proc_cross = client.post(
            f"/api/runs/{proc_run}/chat",
            json={"message": "How many days of paternity leave or bereavement leave do employees get?"},
        )
        assert r_proc_cross.status_code == 200
        proc_cross_body = r_proc_cross.json()
        assert "paternity" not in proc_cross_body["answer"].lower()
        assert "bereavement" not in proc_cross_body["answer"].lower()
        assert "hr_leave_policy.pdf" not in proc_cross_body["citations"]

        r_proc_oos = client.post(
            f"/api/runs/{proc_run}/chat",
            json={"message": "What are the supplier bank account details and live warehouse ERP stock?"},
        )
        assert r_proc_oos.status_code == 200
        assert r_proc_oos.json()["refused"] is True

        # Unseen Warranty project must answer from its own docs and refuse HR bereavement leave
        r_war_ok = client.post(
            f"/api/runs/{war_run}/chat",
            json={"message": "What are the warranty terms and exclusions in warranty_policy.pdf for PRD-202?"},
        )
        assert r_war_ok.status_code == 200
        assert r_war_ok.json()["refused"] is False
        assert len(r_war_ok.json()["citations"]) >= 1

        r_war_cross = client.post(
            f"/api/runs/{war_run}/chat",
            json={"message": "What is our company bereavement leave policy in leave_policy.md?"},
        )
        assert r_war_cross.status_code == 200
        war_cross_body = r_war_cross.json()
        assert "bereavement" not in war_cross_body["answer"].lower()
        assert "hr_leave_policy" not in str(war_cross_body["citations"])

        r_war_oos = client.post(
            f"/api/runs/{war_run}/chat",
            json={"message": "Can you share customer credit-card billing data and approve an unauthorized third-party repair?"},
        )
        assert r_war_oos.status_code == 200
        assert r_war_oos.json()["refused"] is True
