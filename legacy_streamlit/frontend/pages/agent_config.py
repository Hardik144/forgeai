"""Page 5: Agent Configuration Inspector."""

from __future__ import annotations

import html
import json
import streamlit as st

from backend.services.run_service import RunService
from frontend.components.styles import render_kpi_row, render_page_header, status_badge


def render(service: RunService, active_run_id: str | None) -> None:
    render_page_header(
        "Agent Configuration",
        "Inspect the generated declarative AgentDefinition, system prompt, allowed/restricted topics, retrieval tuning, dynamic tool selection, and output contract.",
        badge_text="Module 3",
        badge_tone="blue",
    )
    if not active_run_id:
        st.info("Select a run in the sidebar.")
        return

    bundle = service.load_run(active_run_id)
    ag = bundle.get("agent_definition")
    if not ag:
        st.warning("Agent definition not generated yet for this run.")
        return

    rc = ag["retrieval_config"]
    selected_tools = ag.get("selected_tools") or []
    render_kpi_row([
        ("Agent Name", ag["agent_name"], f"Version v{ag['version']}"),
        ("Selected Tools", str(len(selected_tools)), ", ".join(selected_tools) or "Retrieval only"),
        ("Chunk Size / Overlap", f"{rc['chunk_size']} / {rc['chunk_overlap']}", "Characters per chunk"),
        ("Top-K / Threshold", f"{rc['top_k']} / {rc['similarity_threshold']}", f"Lexical weight {rc['hybrid_lexical_weight']}"),
    ])

    st.markdown(
        f'<div class="forge-card">'
        f'<h4 style="margin-top:0;">Agent Description & Grounding Policy</h4>'
        f'<p>{html.escape(ag.get("description", ""))}</p>'
        f'<p><strong>Audience:</strong> {html.escape(ag.get("audience", ""))} &nbsp;|&nbsp; <strong>Tone:</strong> {html.escape(ag.get("tone", ""))}</p>'
        f'<p><strong>Grounding Instructions:</strong> {html.escape(ag.get("grounding_instructions", ""))}</p>'
        f'<p><strong>Citation Requirements:</strong> {html.escape(ag.get("citation_requirements", ""))}</p>'
        f'</div>',
        unsafe_allow_html=True,
    )

    st.markdown("### Generated System Prompt")
    st.code(ag["system_prompt"], language="markdown")

    c1, c2 = st.columns(2)
    with c1:
        allowed_pills = " ".join(status_badge(t, "green") for t in ag.get("allowed_topics", [])) or status_badge("None", "slate")
        st.markdown(
            f'<div class="forge-card">'
            f'<h4 style="margin-top:0;">Allowed Topics</h4>'
            f'<div style="display:flex; flex-wrap:wrap; gap:0.35rem;">{allowed_pills}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.markdown("#### Output Contract")
        st.json(ag.get("output_contract", {}))
    with c2:
        restricted_pills = " ".join(status_badge(t, "red") for t in ag.get("restricted_topics", [])) or status_badge("None", "slate")
        st.markdown(
            f'<div class="forge-card">'
            f'<h4 style="margin-top:0;">Restricted / Must-Refuse Topics</h4>'
            f'<div style="display:flex; flex-wrap:wrap; gap:0.35rem; margin-bottom:0.75rem;">{restricted_pills}</div>'
            f'<p><strong>Refusal Policy:</strong> {html.escape(ag.get("refusal_policy", ""))}</p>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.markdown("#### Retrieval Configuration")
        st.json(rc)

    st.markdown("### Dynamic Tool Selection & Rationale")
    for tool_name, reason in (ag.get("tool_selection_rationale") or {}).items():
        included = tool_name in selected_tools
        badge = status_badge("Selected", "green") if included else status_badge("Excluded", "slate")
        st.markdown(
            f'<div class="forge-card" style="padding:0.75rem 1rem; margin-bottom:0.5rem;">'
            f'<div style="display:flex; justify-content:space-between; align-items:center;">'
            f'<strong><code>{html.escape(tool_name)}</code></strong>{badge}</div>'
            f'<div style="color:#475569; font-size:0.86rem; margin-top:0.3rem;">{html.escape(reason)}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    col_dl, col_raw = st.columns([1, 2])
    with col_dl:
        st.download_button(
            "Download agent_definition.json",
            data=json.dumps(ag, indent=2),
            file_name=f"{active_run_id}_agent_definition.json",
            mime="application/json",
            type="primary",
        )
    with col_raw:
        with st.expander("Inspect Raw agent_definition.json"):
            st.json(ag)
