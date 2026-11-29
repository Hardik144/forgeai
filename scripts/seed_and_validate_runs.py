"""Seed and execute Demo 1 (HR), Demo 2 (Procurement), and Validation Run 3 (Unseen Warranty Support) cleanly through PlatformService."""

from __future__ import annotations

import csv
import json
import shutil
import sys
from pathlib import Path

import pymupdf

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.services.platform_service import PlatformService
from scripts.generate_demo_data import generate_hr_demo_docs, generate_procurement_demo_docs


def _write_pdf(path: Path, title: str, pages: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    for idx, body in enumerate(pages, start=1):
        page = doc.new_page(width=595, height=842)
        header = f"SYNTHETIC DEMONSTRATION DOCUMENT — FORGEAI VALIDATION\n{title} (Page {idx})\n" + ("=" * 62) + "\n\n"
        text = header + body.strip()
        rect = pymupdf.Rect(42, 42, 553, 800)
        page.insert_textbox(rect, text, fontsize=10.5, fontname="helv", lineheight=1.35)
    doc.save(path)
    doc.close()


def generate_unseen_warranty_docs() -> Path:
    """Create a brand-new unseen synthetic customer-support corpus for Validation Run 3."""
    w_dir = BASE_DIR / "demo_data" / "unseen_warranty_support"
    w_dir.mkdir(parents=True, exist_ok=True)

    _write_pdf(
        w_dir / "warranty_policy.pdf",
        "Hardware Product Warranty Policy (Document ID: CS-WAR-01)",
        [
            """1. Standard Manufacturer Warranty Coverage
All retail hardware products carry a standard limited warranty covering manufacturing defects in materials and workmanship from the original date of purchase.
Specific warranty durations (12, 24, or 36 months) and support tiers are listed per SKU in product_warranty_matrix.csv.
Valid claims require an original order invoice or serialized proof-of-purchase uploaded to the Support RMA Portal.

2. Warranty Exclusions
Warranty coverage does NOT include accidental drop damage, liquid ingress, power-surge damage without surge protection, cosmetic wear, or devices opened by unauthorized third-party repair centers.
Consumable batteries are warranted for 12 months regardless of host product tier.""",
            """3. Advance Replacement Eligibility
Enterprise-tier SKUs (marked Enterprise in product_warranty_matrix.csv) qualify for advance replacement shipment within 2 business days before the defective unit is returned, provided a temporary hold is authorized.

4. Scope Exclusion
This policy does not authorize cash refunds outside the 30-day return window, customer credit-card numbers, or unreleased future product pricing.""",
        ],
    )

    _write_pdf(
        w_dir / "returns_rma_procedure.pdf",
        "Customer Returns and RMA Replacement Procedure (Document ID: CS-RMA-02)",
        [
            """1. 30-Day Return Window and RMA Authorization
Customers may return unopened or lightly tested hardware within 30 calendar days of delivery for a full or fee-adjusted refund after obtaining an RMA authorization number.
Return eligibility days and applicable restocking fee percentages (0%, 10%, or 15%) are governed per SKU in product_warranty_matrix.csv.

2. Replacement Dispatch and Shipping SLAs
Once an RMA package passes warehouse inspection (within 3 business days of receipt), replacement units ship via tracked courier according to the replacement_sla_days specified in product_warranty_matrix.csv.
Defective-on-arrival (DOA) claims reported within 14 days qualify for prepaid return shipping labels and zero restocking fee.""",
        ],
    )

    csv_path = w_dir / "product_warranty_matrix.csv"
    headers = [
        "sku",
        "product_name",
        "warranty_months",
        "replacement_sla_days",
        "return_eligible_days",
        "restocking_fee_pct",
        "support_tier",
    ]
    rows = [
        ["PRD-201", "ProDock Thunderbolt 4 Hub", "24", "3", "30", "0", "Standard"],
        ["PRD-202", "AeroLink Wi-Fi 7 Mesh Router", "36", "2", "30", "10", "Enterprise"],
        ["PRD-203", "KeyForge Mechanical Keyboard", "12", "5", "30", "0", "Standard"],
        ["PRD-204", "VoltGuard 1500VA UPS", "36", "2", "30", "15", "Enterprise"],
        ["PRD-205", "ClearView 4K Webcam", "24", "4", "30", "0", "Standard"],
        ["PRD-206", "NetSwitch 24-Port PoE+", "36", "2", "30", "10", "Enterprise"],
        ["PRD-207", "SoundBar Studio DAC", "12", "5", "14", "10", "Standard"],
        ["PRD-208", "VaultDrive 4TB NVMe Enclosure", "24", "3", "30", "0", "Standard"],
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)

    return w_dir


def _run_project_pipeline(
    service: PlatformService,
    project_id: str,
    name: str,
    brief: str,
    source_dir: Path,
    run_id: str,
    clarifications: dict[str, str],
    mirror_dir: Path,
) -> dict:
    # Reset project cleanly so repeated runs stay fresh and deterministic
    try:
        service.delete_project(project_id)
    except FileNotFoundError:
        pass

    service.create_project(
        project_id=project_id,
        name=name,
        business_brief=brief,
        description=f"Seeded workflow for {name}",
    )

    file_tuples = [
        (p.name, p.read_bytes())
        for p in sorted(source_dir.iterdir())
        if p.is_file() and not p.name.startswith(".")
    ]
    service.upload_documents(project_id, file_tuples)
    intake = service.run_intake(project_id, business_brief=brief)

    answers = [
        {"question_id": q["question_id"], "answer": clarifications.get(q["question_id"], (q.get("suggested_options") or ["Confirmed"])[0])}
        for q in intake["questions"]
    ]
    service.submit_clarifications(project_id, answers)
    run_data = service.start_factory_run(project_id, run_id=run_id, background=False)

    # Mirror artifacts, documents, and retrieval index to committed artifacts/ folder for GitHub evidence
    src_run_dir = service._run_dir(project_id, run_id)
    if mirror_dir.exists():
        shutil.rmtree(mirror_dir)
    mirror_dir.mkdir(parents=True, exist_ok=True)
    for item in src_run_dir.iterdir():
        if item.is_file():
            shutil.copy2(item, mirror_dir / item.name)
    src_docs_dir = service._docs_dir(project_id)
    if src_docs_dir.exists():
        shutil.copytree(src_docs_dir, mirror_dir / "documents", dirs_exist_ok=True)
    src_idx_dir = service._indexes_dir(project_id, run_id)
    if src_idx_dir.exists():
        shutil.copytree(src_idx_dir, mirror_dir / "chroma_index", dirs_exist_ok=True)

    return run_data


def main() -> None:
    generate_hr_demo_docs()
    generate_procurement_demo_docs()
    warranty_dir = generate_unseen_warranty_docs()

    # Fresh database reset for clean deterministic seed
    db_file = BASE_DIR / "storage" / "forgeai.db"
    if db_file.exists():
        db_file.unlink()
    for suffix in ("-wal", "-shm"):
        p = BASE_DIR / "storage" / f"forgeai.db{suffix}"
        if p.exists():
            p.unlink()

    service = PlatformService()

    demos = [
        {
            "project_id": "proj_demo_hr",
            "name": "HR Policy Assistant (Demo 1)",
            "brief": "I need an assistant that answers employee questions about HR policies, leave, attendance, holidays and workplace regulations.",
            "source_dir": BASE_DIR / "demo_data" / "hr_assistant",
            "run_id": "demo_01_hr",
            "mirror_dir": BASE_DIR / "artifacts" / "demo_01_hr",
            "clarifications": {
                "Q1": "Company employees; clear, policy-accurate, and concise tone citing HR policy PDFs.",
                "Q2": "Refuse salary/compensation questions, confidential personal employee records, and undocumented exceptions.",
                "Q3": "Yes, ask one focused clarifying question and summarize documented options.",
                "Q4": "Explicitly state when a detail is missing from the HR documents and cite the closest relevant section.",
                "Q5": "Yes, synthesize across Leave, Attendance, and Holiday policies with per-file citations.",
            },
        },
        {
            "project_id": "proj_demo_procurement",
            "name": "Ship-Spares Procurement Assistant (Demo 2)",
            "brief": "I need an assistant that helps procurement staff identify ship spare parts, check specifications and understand supplier information.",
            "source_dir": BASE_DIR / "demo_data" / "procurement_assistant",
            "run_id": "demo_02_procurement",
            "mirror_dir": BASE_DIR / "artifacts" / "demo_02_procurement",
            "clarifications": {
                "Q1": "Procurement staff and technical buyers; structured technical tone with part codes and supplier IDs.",
                "Q2": "Refuse live ERP warehouse stock counts, crew payroll, supplier bank details, and unlisted vendor approvals.",
                "Q3": "Yes, ask one focused clarifying question when multiple parts or suppliers match.",
                "Q4": "Yes, enable CSV lookup and safe calculations grounded in table values.",
                "Q5": "Yes, cross-reference ship_spare_parts_catalogue.csv with supplier_information.pdf and procurement_policy.pdf.",
            },
        },
        {
            "project_id": "proj_validation_warranty",
            "name": "Warranty & Returns Support (Unseen Validation 3)",
            "brief": "I need a customer support assistant that answers questions about product warranties, return policies and replacement procedures.",
            "source_dir": warranty_dir,
            "run_id": "validation_03_warranty",
            "mirror_dir": BASE_DIR / "artifacts" / "validation_03_warranty",
            "clarifications": {
                "Q1": "Customer support agents; helpful, precise, and policy-compliant tone.",
                "Q2": "Refuse unauthorized third-party repair approvals, credit-card billing data, and unreleased product pricing.",
                "Q3": "Yes, ask a clarifying question when SKU or issue type is unspecified.",
                "Q4": "Yes, enable CSV lookup on product_warranty_matrix.csv and safe restocking-fee calculations.",
                "Q5": "Yes, cross-reference warranty_policy.pdf, returns_rma_procedure.pdf, and product_warranty_matrix.csv.",
            },
        },
    ]

    summary = []
    for d in demos:
        print(f"\n=== Executing {d['run_id']} ({d['name']}) ===")
        run_res = _run_project_pipeline(service=service, **d)
        summary.append({
            "project_id": d["project_id"],
            "run_id": run_res["id"],
            "agent_name": run_res["agent_name"],
            "selected_tools": run_res["selected_tools"],
            "eval_total": run_res["eval_total"],
            "eval_passed": run_res["eval_passed"],
            "eval_failed": run_res["eval_failed"],
            "initial_score": run_res["initial_score"],
            "best_score": run_res["best_score"],
            "iterations_executed": run_res["iterations_executed"],
            "readiness_status": run_res["readiness_status"],
            "execution_mode": run_res["execution_mode"],
        })
    print("\n=== ALL 3 RUNS SUMMARY ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
