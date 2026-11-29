"""Page 4: Requirements Review & Groundability Guard Visualization."""

from __future__ import annotations

import html
import streamlit as st

from backend.services.run_service import RunService
from frontend.components.charts import chart_document_coverage, chart_groundability_breakdown
from frontend.components.styles import (
    render_callout,
    render_html_table,
    render_kpi_row,
    render_page_header,
    status_badge,
)


def render(service: RunService, active_run_id: str | None) -> None:
    render_page_header(
        "Requirements & Groundability Guard",
        "Inspect structured requirements, supported/partially supported/unsupported evidence coverage, and recommended scope restrictions before agent generation.",
        badge_text="Modules 1 & 2",
        badge_tone="purple",
    )
    if not active_run_id:
        st.info("Select a run in the sidebar.")
        return

    bundle = service.load_run(active_run_id)
    req = bundle.get("requirements")
    gr = bundle.get("groundability_report")
    if not req:
        st.warning("Requirements have not been generated for this run yet. Start in **Create New Agent**.")
        return

    col1, col2 = st.columns(2)
    with col1:
        st.markdown(
            f'<div class="forge-card">'
            f'<h4 style="margin-top:0;">Structured Requirements Spec</h4>'
            f'<p><strong>Business Objective:</strong> {html.escape(req["business_objective"])}</p>'
            f'<p><strong>Domain:</strong> {html.escape(req["domain"])} &nbsp;|&nbsp; <strong>Audience:</strong> {html.escape(req["audience"])}</p>'
            f'<p><strong>Tone:</strong> {html.escape(req["tone"])}</p>'
            f'<p><strong>Scope:</strong> {html.escape(req["scope"])}</p>'
            f'<p><strong>Execution Mode:</strong> <code>{html.escape(req.get("execution_mode", "unknown"))}</code></p>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with col2:
        must_ans = "".join(f"<li>{html.escape(t)}</li>" for t in req.get("must_answer_topics", [])[:8]) or "<li>None</li>"
        must_ref = "".join(f"<li>{html.escape(t)}</li>" for t in req.get("must_refuse_topics", [])[:8]) or "<li>None</li>"
        st.markdown(
            f'<div class="forge-card">'
            f'<h4 style="margin-top:0;">Recommended Scope Boundaries</h4>'
            f'<p><strong>Must-Answer Topics:</strong></p><ul>{must_ans}</ul>'
            f'<p><strong>Recommended Scope Restrictions (Must-Refuse):</strong></p><ul>{must_ref}</ul>'
            f'</div>',
            unsafe_allow_html=True,
        )

    clar_rows = [
        [c["question_id"], c["question"], c["answer"]]
        for c in req.get("clarification_history", [])
    ]
    if clar_rows:
        st.markdown("### Clarification Interview History (<= 5 Questions)")
        render_html_table(headers=["ID", "Clarification Question", "User Answer"], rows=clar_rows)

    if gr:
        st.divider()
        st.markdown("### Groundability Guard Analysis")
        render_kpi_row([
            ("Groundability Score", f"{gr['overall_groundability_score']:.1%}", "Positive requirement support"),
            ("Supported", str(gr["supported_count"]), "Strong corpus evidence"),
            ("Partially Supported", str(gr["partially_supported_count"]), "Requires guardrails"),
            ("Unsupported", str(gr["unsupported_count"]), "Must refuse in agent"),
        ])
        render_callout("Limitations & Recommended Restrictions", gr.get("limitations_summary", ""), tone="warning")

        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(chart_groundability_breakdown(gr), use_container_width=True)
        with c2:
            st.plotly_chart(chart_document_coverage(gr), use_container_width=True)

        status_filter = st.radio(
            "Filter Groundability Probes",
            ["All", "Supported", "Partially Supported", "Unsupported"],
            horizontal=True,
        )
        g_rows = []
        for item in gr.get("items", []):
            st_val = item["status"]
            if status_filter == "Supported" and st_val != "supported":
                continue
            if status_filter == "Partially Supported" and st_val != "partially_supported":
                continue
            if status_filter == "Unsupported" and st_val != "unsupported":
                continue

            tone = "green" if st_val == "supported" else ("amber" if st_val == "partially_supported" else "red")
            snippet = (item.get("evidence_snippets") or [""])[0][:110]
            gap_html = f"<br><span style='color:#475569;'>Gap: {html.escape(item['gaps'])}</span>" if item.get("gaps") else ""
            g_rows.append([
                f"<strong>{html.escape(item['requirement'])}</strong>{gap_html}",
                f"{status_badge(st_val.replace('_', ' ').title(), tone)}<br><span style='color:#475569;'>Conf: {item['confidence']:.2f}</span>",
                ", ".join(item.get("supporting_documents", [])) or "None",
                html.escape(snippet or "No matching snippet"),
            ])
        render_html_table(
            headers=["Requirement / Probe & Gaps", "Status", "Supporting Docs", "Evidence Preview"],
            rows=g_rows,
            raw_html_cols={0, 1},
        )

    # Allow generating the agent directly after reviewing requirements if not yet built
    if not bundle.get("agent_definition"):
        st.divider()
        st.markdown("### Pre-Generation Approval")
        extra = st.text_input("Add extra scope restrictions before generating agent (comma-separated, optional)")
        if st.button("Approve Requirements & Generate Agent", type="primary"):
            extra_list = [x.strip() for x in extra.split(",") if x.strip()]
            with st.spinner("Generating declarative AgentDefinition and building ChromaDB index..."):
                try:
                    service.build_agent_from_requirements(active_run_id, additional_restricted_topics=extra_list or None)
                    st.success("Agent generated and indexed! Inspect it in **Agent Configuration**.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Generation failed: {exc}")
