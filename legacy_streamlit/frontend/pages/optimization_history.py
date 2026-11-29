"""Page 7: Critic-Optimizer Loop History (Max 3 Iterations)."""

from __future__ import annotations

import html
import streamlit as st

from backend.services.run_service import RunService
from frontend.components.charts import chart_score_across_iterations
from frontend.components.styles import (
    render_callout,
    render_html_table,
    render_kpi_row,
    render_page_header,
    status_badge,
)


def render(service: RunService, active_run_id: str | None) -> None:
    render_page_header(
        "Optimization History",
        "Inspect every Critic-Optimizer iteration (hard-capped at 3), root cause diagnoses, configuration diffs, and unvarnished score deltas.",
        badge_text="Module 6 (Max 3 Iterations)",
        badge_tone="purple",
    )
    if not active_run_id:
        st.info("Select a run in the sidebar.")
        return

    bundle = service.load_run(active_run_id)
    opt = bundle.get("optimization_history")
    if not opt:
        st.warning("Optimization has not been run for this workspace yet.")
        return

    net_delta = opt["best_score"] - opt["initial_score"]
    render_kpi_row([
        ("Initial Score (Iter 0)", f"{opt['initial_score']:.1%}", "Baseline agent"),
        ("Best Score", f"{opt['best_score']:.1%}", f"Achieved at Iter {opt['best_iteration']}"),
        ("Net Improvement", f"{net_delta:+.1%}", "Verified against eval set"),
        ("Iterations Executed", f"{opt['iterations_executed']} / {opt['max_iterations']}", "Strict max: 3"),
    ])
    render_callout("Stopping Condition", opt.get("stopped_reason", ""), tone="info")

    st.plotly_chart(chart_score_across_iterations(opt.get("scorecards") or []), use_container_width=True)

    sc_rows = [
        [
            f"Iter {s['iteration']}" + (" ★ Best" if s["iteration"] == opt["best_iteration"] else ""),
            str(s["passed_tests"]),
            str(s["failed_tests"]),
            f"{s['accuracy']:.1%}",
            f"{s['grounding_score']:.1%}",
            f"{s['refusal_score']:.1%}",
            f"{s['citation_score']:.1%}",
            f"{s['retrieval_score']:.1%}",
            f"<strong>{s['overall_score']:.1%}</strong>",
        ]
        for s in opt.get("scorecards", [])
    ]
    st.markdown("### Per-Iteration Scorecards")
    render_html_table(
        headers=["Iteration", "Passed", "Failed", "Accuracy", "Grounding", "Refusal", "Citation", "Retrieval", "Overall Score"],
        rows=sc_rows,
        raw_html_cols={8},
    )

    st.markdown("### Targeted Optimization Mutations")
    logs = opt.get("logs") or []
    if not logs:
        st.success("No optimization mutations were needed; baseline iteration already met the stopping criteria.")
        return

    for log in logs:
        delta = log["score_delta"]
        delta_tone = "green" if delta > 0 else ("slate" if delta == 0 else "red")
        kept_badge = status_badge("Kept", "green") if log["kept_change"] else status_badge("Reverted (Score Dropped)", "red")
        st.markdown(
            f'<div class="forge-card">'
            f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">'
            f'<div><strong>Iteration {log["iteration"]}</strong> &nbsp; {status_badge(log["failure_category"], "amber")} &nbsp; {kept_badge}</div>'
            f'<div><strong>{log["previous_score"]:.4f} → {log["new_score"]:.4f}</strong> &nbsp; {status_badge(f"{delta:+.4f}", delta_tone)}</div>'
            f'</div>'
            f'<p style="margin-top:0.65rem;"><strong>Root Cause:</strong> {html.escape(log["root_cause"])}</p>'
            f'<p><strong>Failed Test IDs:</strong> <code>{html.escape(", ".join(log.get("failed_test_ids", [])) or "None")}</code></p>'
            f'<p><strong>Change Made:</strong> {html.escape(log["change_made"])}</p>'
            f'<p><strong>Modification Reason:</strong> {html.escape(log["reason"])}</p>'
            f'</div>',
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns(2)
        with c1:
            st.caption(f"Original Configuration (Before Iter {log['iteration']})")
            st.json(log.get("configuration_before", {}))
        with c2:
            st.caption(f"Updated Configuration (After Iter {log['iteration']})")
            st.json(log.get("configuration_after", {}))
