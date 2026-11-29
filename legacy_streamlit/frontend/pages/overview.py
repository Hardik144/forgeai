"""Page 1: Overview Dashboard."""

from __future__ import annotations

import html
import streamlit as st

from backend.services.run_service import RunService
from frontend.components.charts import (
    chart_document_coverage,
    chart_failure_distribution,
    chart_passed_vs_failed,
    chart_score_across_iterations,
)
from frontend.components.styles import (
    render_callout,
    render_html_table,
    render_kpi_row,
    render_page_header,
    status_badge,
)


def render(service: RunService, active_run_id: str | None) -> None:
    metrics = service.get_dashboard_metrics()
    cfg = metrics["runtime_config"]
    exec_label = "Live LLM Execution" if cfg["actual_llm_execution"] else "Deterministic Fallback Mode"
    exec_tone = "green" if cfg["actual_llm_execution"] else "amber"

    render_page_header(
        "Overview Dashboard",
        "Real-time factory telemetry computed strictly from persisted runs, document corpora, evaluations, and optimization logs.",
        badge_text=exec_label,
        badge_tone=exec_tone,
    )

    if not cfg["actual_llm_execution"]:
        render_callout(
            "AI Execution Transparency",
            f"Configured provider is {cfg['configured_provider']} ({cfg['configured_model']}), "
            f"active provider is {cfg['active_provider']}. Reason: {cfg['fallback_reason']} "
            "All displayed metrics and answers reflect deterministic execution rather than fabricated LLM calls.",
            tone="info",
        )

    render_kpi_row([
        ("Total Factory Runs", str(metrics["total_runs"]), "Persisted workspaces"),
        ("Generated Agents", str(metrics["generated_agents"]), "Declarative JSON definitions"),
        ("Processed Documents", str(metrics["processed_documents"]), "PDF, CSV, TXT, MD, JSON"),
        ("Generated Eval Cases", str(metrics["total_eval_cases"]), "Document-derived cases"),
        ("Average Eval Score", f"{metrics['average_eval_score']:.1%}", "Best-iteration mean"),
        ("Optimization Iters", str(metrics["optimization_iterations"]), "Hard cap: 3 per run"),
    ])

    col_cta1, col_cta2, _ = st.columns([1.8, 1.8, 2.0])
    with col_cta1:
        if st.button("✨ Create New Agent", type="primary", use_container_width=True):
            st.session_state["nav_target"] = "✨ Create New Agent"
            st.rerun()
    with col_cta2:
        if st.button("💬 Open Playground", use_container_width=True):
            st.session_state["nav_target"] = "💬 Generated Agent Playground"
            st.rerun()

    runs = metrics["runs"]
    if not runs:
        st.info("No factory runs persisted yet. Click **Create New Agent** to launch your first agent build.")
        return

    st.markdown("### Factory Run History & Agent Inventory")
    run_rows: list[list[str]] = []
    for r in runs:
        tools = r.get("selected_tools") or []
        tools_html = " ".join(status_badge(t, "blue") for t in tools) if tools else status_badge("retrieval_only", "slate")
        readiness = r.get("readiness_status", "In Progress")
        tone = "green" if "Ready for" in readiness else ("amber" if "Conditionally" in readiness else "red" if "Needs" in readiness else "slate")
        init_s = f"{r['initial_score']:.1%}" if "initial_score" in r else "—"
        best_s = f"{r['best_score']:.1%}" if "best_score" in r else "—"
        passed_str = f"{r.get('passed_tests', 0)}/{r.get('total_tests', 0)}" if r.get("total_tests") else "—"
        run_rows.append([
            f"<div><strong>{html.escape(r.get('agent_name', '—'))}</strong><br><code>{html.escape(r['run_id'])}</code> · {html.escape(r.get('domain', '—'))}</div>",
            tools_html,
            f"{passed_str} · {init_s} → {best_s} ({r.get('iterations_executed', 0)}/3 iters)",
            status_badge(readiness, tone),
        ])

    render_html_table(
        headers=["Agent & Run ID", "Selected Tools", "Eval & Opt Trajectory", "Readiness"],
        rows=run_rows,
        raw_html_cols={0, 1, 3},
    )

    target_run = active_run_id or runs[0]["run_id"]
    st.markdown(f"### Active Run Visualizations — `{target_run}`")
    try:
        bundle = service.load_run(target_run)
    except FileNotFoundError:
        st.warning(f"Selected run '{target_run}' not found.")
        return

    opt = bundle.get("optimization_history") or {}
    scorecards = opt.get("scorecards") or []
    groundability = bundle.get("groundability_report") or {}

    col1, col2 = st.columns(2)
    with col1:
        st.plotly_chart(chart_score_across_iterations(scorecards), use_container_width=True)
    with col2:
        if scorecards:
            best_sc = scorecards[min(int(opt.get("best_iteration", 0)), len(scorecards) - 1)]
            st.plotly_chart(chart_passed_vs_failed(best_sc), use_container_width=True)
        else:
            st.info("Evaluation has not been executed for this run yet.")

    col3, col4 = st.columns(2)
    with col3:
        if scorecards:
            best_sc = scorecards[min(int(opt.get("best_iteration", 0)), len(scorecards) - 1)]
            st.plotly_chart(chart_failure_distribution(best_sc.get("failure_distribution") or {}), use_container_width=True)
        else:
            st.info("No failure distribution available yet.")
    with col4:
        if groundability:
            st.plotly_chart(chart_document_coverage(groundability), use_container_width=True)
        else:
            st.info("Groundability analysis not run yet.")

    st.markdown("### Recent Factory Activity")
    activity = metrics.get("recent_activity") or []
    act_rows = [
        [
            ev["timestamp"][:16].replace("T", " ") + "Z",
            f"<code>{html.escape(ev['run_id'])}</code>",
            f"{status_badge(ev['stage'], 'purple')}<br><span style='color:#475569;'>{html.escape(ev['detail'])}</span>",
        ]
        for ev in activity
    ]
    render_html_table(
        headers=["Timestamp", "Run ID", "Stage & Artifact Detail"],
        rows=act_rows,
        raw_html_cols={1, 2},
    )
