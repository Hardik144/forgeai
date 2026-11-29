"""Shared sidebar/page runner for isolated st.Page multipage files."""

from __future__ import annotations

import html
import streamlit as st

from backend.core.config import get_safe_config_summary
from backend.services.run_service import RunService, get_run_service
from frontend.components.styles import inject_custom_css


def run_page(render_fn) -> None:
    inject_custom_css()
    service = get_run_service()
    runs = service.list_runs()
    run_ids = [r["run_id"] for r in runs]

    with st.sidebar:
        st.markdown("## ⚒️ ForgeAI")
        st.markdown(
            '<p style="color:#CBD5E1 !important; font-size:0.82rem; margin-top:-0.35rem; margin-bottom:0.4rem;">Autonomous Agent Factory &amp; Evaluator</p>',
            unsafe_allow_html=True,
        )
        st.divider()

        if run_ids:
            default_idx = 0
            if "active_run_id" in st.session_state and st.session_state["active_run_id"] in run_ids:
                default_idx = run_ids.index(st.session_state["active_run_id"])
            active_run_id = st.selectbox("Active Factory Run", run_ids, index=default_idx)
            st.session_state["active_run_id"] = active_run_id
        else:
            active_run_id = None
            st.caption("No persisted runs yet. Use Create New Agent.")

        cfg = get_safe_config_summary()
        exec_badge = (
            '<span class="badge badge-green">Live LLM</span>'
            if cfg["actual_llm_execution"]
            else '<span class="badge badge-amber">Deterministic Fallback</span>'
        )
        st.markdown(
            f'<div class="sidebar-telemetry">'
            f'<div style="font-weight:700; color:#F8FAFC; margin-bottom:0.45rem;">AI Execution Telemetry</div>'
            f'<div class="st-row"><span class="st-key">Configured Provider</span><span class="st-val">{html.escape(cfg["configured_provider"])}</span></div>'
            f'<div class="st-row"><span class="st-key">Configured Model</span><span class="st-val">{html.escape(cfg["configured_model"])}</span></div>'
            f'<div class="st-row"><span class="st-key">Active Provider</span><span class="st-val">{html.escape(cfg["active_provider"])}</span></div>'
            f'<div class="st-row"><span class="st-key">Execution Mode</span><span class="st-val">{exec_badge}</span></div>'
            f'<div class="st-row"><span class="st-key">Max Opt Iters</span><span class="st-val">{cfg["max_optimization_iterations"]}</span></div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    with st.container(key=f"page_root_{render_fn.__module__.replace('.', '_')}"):
        render_fn(service, active_run_id)
