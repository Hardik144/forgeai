"""Page 9: Reports & Artifact Download Center."""

from __future__ import annotations

import html
import json
import streamlit as st

from backend.services.run_service import RunService
from frontend.components.styles import render_callout, render_html_table, render_page_header, status_badge


def render(service: RunService, active_run_id: str | None) -> None:
    render_page_header(
        "Run Reports & Artifact Exports",
        "Inspect honest quality reports and download every generated JSON and Markdown artifact for auditability.",
        badge_text="Module 7",
        badge_tone="blue",
    )
    if not active_run_id:
        st.info("Select a run in the sidebar.")
        return

    bundle = service.load_run(active_run_id)
    rep = bundle.get("final_report")
    rep_md = bundle.get("final_report_md")
    eval_files = service.list_eval_result_files(active_run_id)

    if rep:
        verdict = rep["readiness_status"]
        tone = "green" if "Ready for" in verdict else ("amber" if "Conditionally" in verdict else "red")
        st.markdown(
            f'<div class="forge-card">'
            f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">'
            f'<div><strong>Readiness Verdict:</strong> {status_badge(verdict, tone)}</div>'
            f'<div style="color:#475569; font-size:0.84rem;">Generated: {html.escape(rep["generated_at"][:19])} UTC</div>'
            f'</div>'
            f'<p style="margin:0.6rem 0 0 0;">{html.escape(rep["final_recommendation"])}</p>'
            f'</div>',
            unsafe_allow_html=True,
        )
        render_callout("Execution Mode Disclosure", rep["execution_mode_summary"], tone="warning")
    else:
        st.info("Final report has not been generated yet for this run. Individual available artifacts can still be downloaded below.")

    st.markdown("### Downloadable Run Artifacts")

    def _safe_artifact(fname: str) -> str | None:
        try:
            return service.get_artifact_content(active_run_id, fname)
        except FileNotFoundError:
            return None

    selected_eval_file = eval_files[-1] if eval_files else "eval_results_iter_0.json"
    if len(eval_files) > 1:
        selected_eval_file = st.selectbox("Select Evaluation Results Iteration File", eval_files, index=len(eval_files) - 1)

    artifact_specs = [
        ("Requirements JSON", "requirements.json", "application/json"),
        ("Agent Definition JSON", "agent_definition.json", "application/json"),
        ("Generated Evaluation Cases", "eval_dataset.json", "application/json"),
        ("Evaluation Results", selected_eval_file, "application/json"),
        ("Optimization Logs", "optimization_log.json", "application/json"),
        ("Final Report (Markdown)", "final_report.md", "text/markdown"),
        ("Final Report (JSON)", "final_report.json", "application/json"),
    ]

    cols = st.columns(2)
    for idx, (label, fname, mime) in enumerate(artifact_specs):
        data = _safe_artifact(fname)
        with cols[idx % 2]:
            if data is not None:
                st.download_button(
                    f"⬇ {label}",
                    data=data,
                    file_name=f"{active_run_id}_{fname}",
                    mime=mime,
                    use_container_width=True,
                    key=f"dl_{active_run_id}_{fname}_{idx}",
                )
            else:
                st.button(f"{label} (N/A)", disabled=True, use_container_width=True, key=f"na_{active_run_id}_{fname}_{idx}")

    st.divider()
    tab_md, tab_pf, tab_json = st.tabs(["Rendered Markdown Report", "Passed & Failed Summary", "Raw Artifact JSON Inspector"])

    with tab_md:
        if rep_md:
            st.markdown(rep_md)
        else:
            st.info("`final_report.md` not yet generated.")

    with tab_pf:
        if rep:
            st.markdown("#### Failed Test Cases")
            failed = rep.get("failed_cases_summary") or []
            if failed:
                render_html_table(
                    headers=["Test ID", "Category", "Failure Class", "Score", "Question", "Failure Reason"],
                    rows=[
                        [
                            f"<code>{html.escape(f['test_id'])}</code>",
                            status_badge(f["category"], "purple"),
                            status_badge(f.get("failure_category") or "unknown", "amber"),
                            f"{f['composite_score']:.2f}",
                            html.escape(f["question"]),
                            html.escape(f.get("failure_reason", "")),
                        ]
                        for f in failed
                    ],
                    raw_html_cols={0, 1, 2},
                )
            else:
                st.success("0 failed test cases in best iteration.")

            st.markdown("#### Passed Test Cases")
            passed = rep.get("passed_cases_summary") or []
            render_html_table(
                headers=["Test ID", "Category", "Score", "Cited Sources", "Question"],
                rows=[
                    [
                        f"<code>{html.escape(p['test_id'])}</code>",
                        status_badge(p["category"], "purple"),
                        f"{p['composite_score']:.2f}",
                        ", ".join(p.get("cited_sources") or []) or "—",
                        html.escape(p["question"]),
                    ]
                    for p in passed
                ],
                raw_html_cols={0, 1},
            )
        else:
            st.info("Run evaluation first to populate passed/failed summaries.")

    with tab_json:
        inspect_choices = [fname for _, fname, _ in artifact_specs if _safe_artifact(fname) is not None and fname.endswith(".json")]
        if inspect_choices:
            chosen = st.selectbox("Inspect Artifact JSON", inspect_choices)
            content = _safe_artifact(chosen)
            if content:
                st.json(json.loads(content))
        else:
            st.info("No JSON artifacts available for inspection.")
