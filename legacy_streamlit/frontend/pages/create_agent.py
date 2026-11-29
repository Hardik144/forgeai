"""Page 2: Create New Agent (Primary End-to-End Factory Workflow)."""

from __future__ import annotations

import html
import streamlit as st

from backend.core.security import SecurityValidationError
from backend.services.run_service import RunService
from frontend.components.styles import (
    render_callout,
    render_html_table,
    render_kpi_row,
    render_page_header,
    render_pipeline_stepper,
    status_badge,
)


def render(service: RunService, active_run_id: str | None) -> None:
    render_page_header(
        "Create New Agent",
        "Primary factory workflow: brief intake, document validation, clarification Q&A, groundability review, dynamic agent generation, and bounded optimization.",
        badge_text="Primary Workflow",
        badge_tone="purple",
    )

    wizard_run_id = st.session_state.get("wizard_run_id")
    bundle = {}
    if wizard_run_id:
        try:
            bundle = service.load_run(wizard_run_id)
        except FileNotFoundError:
            wizard_run_id = None
            st.session_state.pop("wizard_run_id", None)

    has_docs = bool(bundle.get("processed_documents"))
    has_qs = bool((bundle.get("clarification_questions") or {}).get("questions"))
    has_req = bool(bundle.get("requirements")) and bool(bundle.get("groundability_report"))
    has_agent = bool(bundle.get("agent_definition"))
    has_opt = bool(bundle.get("optimization_history"))

    render_pipeline_stepper([
        ("1. Brief & Upload", "done" if has_docs else "active"),
        ("2. Doc Processing", "done" if has_docs else "pending"),
        ("3. Clarification Q&A", "done" if has_req else ("active" if has_qs else "pending")),
        ("4. Groundability Review", "done" if has_agent else ("active" if has_req else "pending")),
        ("5. Agent Generation", "done" if has_agent else "pending"),
        ("6. Eval & Optimize (<=3)", "done" if has_opt else ("active" if has_agent else "pending")),
    ])

    st.markdown("### Step 1 — Business Brief & Document Upload")
    with st.container():
        brief = st.text_area(
            "Business Requirement Brief",
            placeholder="Describe the assistant's goal, audience, and topics (e.g., I need an assistant for support agents covering warranty claims, return policies, and SLA tiers).",
            height=105,
        )
        uploaded = st.file_uploader(
            "Upload Reference Documents (PDF, CSV, TXT, MD, JSON — max 15 MB per file)",
            type=["pdf", "csv", "txt", "md", "json"],
            accept_multiple_files=True,
        )
        col_id, col_btn = st.columns([1.6, 1.4])
        with col_id:
            custom_run_id = st.text_input("Optional Run ID (auto-generated if blank)", value="")
        with col_btn:
            st.write("")
            st.write("")
            start_btn = st.button("1. Ingest Docs & Start Intake", type="primary", use_container_width=True)

        if start_btn:
            if not brief.strip() or not uploaded:
                st.error("Please provide both a business brief (>= 10 chars) and at least one document.")
            else:
                files_payload = [(f.name, f.getvalue()) for f in uploaded]
                with st.status("Running security checks, parsing documents, and generating <=5 clarification questions...", expanded=True) as status:
                    try:
                        stage1 = service.create_run(
                            brief=brief.strip(),
                            files=files_payload,
                            run_id=custom_run_id.strip() or None,
                        )
                        st.session_state["wizard_run_id"] = stage1["run_id"]
                        st.session_state["active_run_id"] = stage1["run_id"]
                        status.update(
                            label=f"Ingested {len(stage1['documents'])} document(s) and created run `{stage1['run_id']}`.",
                            state="complete",
                        )
                        st.rerun()
                    except (SecurityValidationError, ValueError) as exc:
                        status.update(label=f"Validation blocked upload: {exc}", state="error")
                    except Exception as exc:
                        status.update(label=f"Intake failed: {exc}", state="error")

    if not wizard_run_id:
        render_callout(
            "Ready to Start",
            "Submit a business brief and upload documents above to start a new factory run, or inspect an existing run from the sidebar.",
            tone="info",
        )
        return

    # Step 2: Document Inventory & Processing Status
    docs = bundle.get("processed_documents") or []
    if docs:
        st.divider()
        st.markdown(f"### Step 2 — Document Inventory & Processing Status (`{wizard_run_id}`)")
        doc_rows = []
        for d in docs:
            m = d["metadata"]
            inj = m.get("injection_warnings") or []
            status_html = status_badge("Processed", "green") if not inj else status_badge(f"Sanitized ({len(inj)} flag)", "amber")
            doc_rows.append([
                html.escape(m["filename"]),
                html.escape(m["mime_type"]),
                f"{round(m['size_bytes'] / 1024, 2)} KB",
                f"{m.get('page_count', 1)} pg / {m.get('row_count', 0)} rows",
                ", ".join(m.get("key_topics", [])[:4]) or "—",
                status_html,
            ])
        render_html_table(
            headers=["Filename", "MIME Type", "Size", "Structure", "Extracted Topics", "Processing Status"],
            rows=doc_rows,
            raw_html_cols={5},
        )

    # Step 3: Clarification Q&A
    questions = (bundle.get("clarification_questions") or {}).get("questions") or []
    if questions:
        st.divider()
        st.markdown("### Step 3 — Clarification Interview (<= 5 Targeted Questions)")
        answers_payload: list[dict[str, str]] = []
        for q in questions[:5]:
            qid = q["question_id"]
            st.markdown(f"**{qid}. {q['question']}**")
            st.caption(f"Rationale: {q.get('rationale', '')}")
            opts = q.get("suggested_options") or []
            ans = st.text_input(
                f"Answer ({qid})",
                value=opts[0] if opts else "",
                key=f"wiz_ans_{wizard_run_id}_{qid}",
            )
            answers_payload.append({"question_id": qid, "answer": ans})

        extra_restrictions_raw = st.text_input(
            "Optional Additional Scope Restrictions (comma-separated topics to strictly refuse)",
            placeholder="e.g., confidential pricing discounts, unreleased roadmaps",
            key=f"wiz_restrict_{wizard_run_id}",
        )
        extra_restrictions = [x.strip() for x in extra_restrictions_raw.split(",") if x.strip()]

        if st.button("2. Generate Requirements & Groundability Analysis", type="primary"):
            with st.status("Synthesizing requirements.json and auditing corpus groundability...", expanded=True) as status:
                try:
                    service.generate_requirements_and_groundability(
                        wizard_run_id,
                        answers_payload,
                        additional_restricted_topics=extra_restrictions or None,
                    )
                    status.update(label="Requirements & Groundability Guard report ready for review.", state="complete")
                    st.rerun()
                except Exception as exc:
                    status.update(label=f"Requirements generation failed: {exc}", state="error")

    # Step 4 & 5: Pre-Generation Groundability Review -> Agent Generation
    req = bundle.get("requirements")
    gr = bundle.get("groundability_report")
    if req and gr:
        st.divider()
        st.markdown("### Step 4 — Groundability Review & Scope Approval")
        render_kpi_row([
            ("Groundability Score", f"{gr['overall_groundability_score']:.1%}", "Corpus support"),
            ("Supported", str(gr["supported_count"]), "Verified evidence"),
            ("Partially Supported", str(gr["partially_supported_count"]), "Partial coverage"),
            ("Unsupported", str(gr["unsupported_count"]), "Recommended refusal"),
        ])
        render_callout("Limitations Summary", gr.get("limitations_summary", ""), tone="warning")

        g_rows = [
            [
                html.escape(item["requirement"]),
                status_badge(
                    item["status"].replace("_", " ").title(),
                    "green" if item["status"] == "supported" else ("amber" if item["status"] == "partially_supported" else "red"),
                ),
                f"{item['confidence']:.2f}",
                ", ".join(item.get("supporting_documents", [])) or "None",
                html.escape(item.get("gaps") or "—"),
            ]
            for item in gr.get("items", [])
        ]
        render_html_table(
            headers=["Requirement / Probe", "Status", "Confidence", "Supporting Docs", "Missing Evidence / Gaps"],
            rows=g_rows,
            raw_html_cols={1},
        )

        col_gen, col_eval = st.columns(2)
        with col_gen:
            if st.button("3. Approve Requirements & Generate Agent", type="primary", use_container_width=True):
                with st.status("Selecting tools dynamically, generating agent_definition.json, and indexing ChromaDB...", expanded=True) as status:
                    try:
                        res = service.build_agent_from_requirements(wizard_run_id)
                        ag_res = res["agent_definition"]
                        status.update(
                            label=f"Generated `{ag_res['agent_name']}` ({res['indexed_chunks']} chunks indexed).",
                            state="complete",
                        )
                        st.rerun()
                    except Exception as exc:
                        status.update(label=f"Agent generation failed: {exc}", state="error")

        with col_eval:
            if has_agent and st.button("4. Run >=20 Evals, Optimize (<=3 Iters) & Report", use_container_width=True):
                with st.status("Generating >=20 document-derived tests, judging, optimizing (<=3 iters), and exporting reports...", expanded=True) as status:
                    try:
                        res = service.evaluate_and_optimize(wizard_run_id)
                        opt = res["optimization_history"]
                        status.update(
                            label=f"Done: {res['eval_dataset']['total_cases']} cases | Score {opt['initial_score']:.1%} → {opt['best_score']:.1%}.",
                            state="complete",
                        )
                        st.rerun()
                    except Exception as exc:
                        status.update(label=f"Evaluation failed: {exc}", state="error")

    if has_agent:
        ag = bundle["agent_definition"]
        st.success(
            f"Agent **{ag['agent_name']}** (`{wizard_run_id}`) is built. "
            f"Tools: `{', '.join(ag.get('selected_tools', [])) or 'retrieval_only'}`."
        )
        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("⚙️ Inspect Agent Config", use_container_width=True):
                st.session_state["nav_target"] = "⚙️ Agent Configuration"
                st.rerun()
        with c2:
            if st.button("🧪 View Evaluation Dashboard", use_container_width=True):
                st.session_state["nav_target"] = "🧪 Evaluation Dashboard"
                st.rerun()
        with c3:
            if st.button("💬 Test in Playground", use_container_width=True):
                st.session_state["nav_target"] = "💬 Generated Agent Playground"
                st.rerun()
