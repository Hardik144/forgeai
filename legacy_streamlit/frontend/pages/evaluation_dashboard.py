"""Page 6: Detailed Evaluation Dashboard & Test Case Inspector."""

from __future__ import annotations

import html
import streamlit as st

from backend.services.run_service import RunService
from frontend.components.charts import chart_failure_distribution, chart_passed_vs_failed
from frontend.components.styles import (
    render_html_table,
    render_kpi_row,
    render_page_header,
    status_badge,
)


def render(service: RunService, active_run_id: str | None) -> None:
    render_page_header(
        "Evaluation Dashboard",
        "Inspect document-derived evaluation test cases, multi-axis automated judge scores, bias mitigations, and per-test evidence drill-downs.",
        badge_text="Modules 4 & 5",
        badge_tone="blue",
    )
    if not active_run_id:
        st.info("Select a run in the sidebar.")
        return

    bundle = service.load_run(active_run_id)
    dataset = bundle.get("eval_dataset")
    opt = bundle.get("optimization_history")

    col_btn, col_meta = st.columns([1.9, 2.5])
    with col_btn:
        if st.button("Run / Re-Run Evaluation", type="primary", use_container_width=True):
            with st.status("Running Automated Judge & Critic-Optimizer loop...", expanded=True) as status:
                try:
                    service.evaluate_and_optimize(active_run_id)
                    status.update(label="Evaluation and optimization completed.", state="complete")
                    st.rerun()
                except Exception as exc:
                    status.update(label=f"Evaluation failed: {exc}", state="error")

    if not dataset or not opt:
        st.info("No evaluation results yet for this run. Click the button above to run evaluation.")
        return

    scorecards = opt.get("scorecards") or []
    best_idx = min(int(opt.get("best_iteration", 0)), len(scorecards) - 1)
    best_sc = scorecards[best_idx]
    case_lookup = {c["test_id"]: c for c in dataset.get("cases", [])}

    with col_meta:
        st.caption(
            f"Showing Best Iteration **Iter {best_sc['iteration']}** | Dataset Method: `{dataset['generation_method']}` | "
            f"Judge Mode: `{best_sc.get('judge_execution_mode', 'deterministic_hybrid')}`"
        )

    render_kpi_row([
        ("Total Test Cases", str(best_sc["total_tests"]), "Document-derived"),
        ("Passed / Failed", f"{best_sc['passed_tests']} / {best_sc['failed_tests']}", f"Overall: {best_sc['overall_score']:.1%}"),
        ("Answer Accuracy", f"{best_sc['accuracy']:.1%}", "Binary pass rate"),
        ("Grounding Score", f"{best_sc['grounding_score']:.1%}", "Evidence alignment"),
        ("Citation Accuracy", f"{best_sc['citation_score']:.1%}", "Source attribution"),
        ("Refusal Accuracy", f"{best_sc['refusal_score']:.1%}", "Out-of-scope / missing"),
        ("Retrieval Score", f"{best_sc.get('retrieval_score', 0.0):.1%}", "Expected doc recall"),
    ])

    col1, col2 = st.columns(2)
    with col1:
        st.plotly_chart(chart_passed_vs_failed(best_sc), use_container_width=True)
    with col2:
        st.plotly_chart(chart_failure_distribution(best_sc.get("failure_distribution") or {}), use_container_width=True)

    with st.expander("Automated Judge Bias Defenses & Category Pass Rates"):
        for b in best_sc.get("bias_mitigations_applied", []):
            st.markdown(f"- {b}")
        cat_rates = best_sc.get("category_pass_rates", {})
        if cat_rates:
            cat_rows = [[cat, f"{rate:.1%}"] for cat, rate in cat_rates.items()]
            render_html_table(headers=["Category", "Pass Rate"], rows=cat_rows)

    st.markdown("### Evaluation Test Cases")
    f1, f2 = st.columns(2)
    with f1:
        status_filter = st.selectbox("Filter by Pass/Fail Status", ["All", "Passed Only", "Failed Only"])
    with f2:
        cat_filter = st.selectbox(
            "Filter by Category",
            ["All", "answerable", "out_of_scope", "ambiguous", "multi_document", "missing_info"],
        )

    filtered_results = []
    table_rows = []
    for r in best_sc.get("results", []):
        if status_filter == "Passed Only" and not r["passed"]:
            continue
        if status_filter == "Failed Only" and r["passed"]:
            continue
        if cat_filter != "All" and r["category"] != cat_filter:
            continue
        filtered_results.append(r)
        pass_badge = status_badge("PASS", "green") if r["passed"] else status_badge("FAIL", "red")
        fail_cls = status_badge(r["failure_category"], "amber") if r.get("failure_category") else "—"
        table_rows.append([
            f"<code>{html.escape(r['test_id'])}</code>",
            status_badge(r["category"], "purple"),
            pass_badge,
            f"{r['composite_score']:.2f} (C:{r['answer_correctness']:.1f} G:{r['grounding_score']:.1f})",
            fail_cls,
            html.escape(r["question"][:90] + ("..." if len(r["question"]) > 90 else "")),
        ])

    render_html_table(
        headers=["Test ID", "Category", "Status", "Composite", "Failure Class", "Question"],
        rows=table_rows,
        raw_html_cols={0, 1, 2, 4},
    )

    st.markdown("### Test Case Detail Inspector")
    if not filtered_results:
        st.info("No test cases match the selected filters.")
        return

    option_labels = [f"{r['test_id']} [{r['category']}] — {'PASS' if r['passed'] else 'FAIL'}" for r in filtered_results]
    chosen_label = st.selectbox("Select a Test Case to Inspect Full Details", option_labels)
    chosen_res = filtered_results[option_labels.index(chosen_label)]
    ds_case = case_lookup.get(chosen_res["test_id"], {})

    pass_badge = status_badge("PASSED", "green") if chosen_res["passed"] else status_badge("FAILED", "red")
    fail_badge = status_badge(chosen_res.get("failure_category") or "none", "amber" if chosen_res.get("failure_category") else "slate")

    st.markdown(
        f'<div class="forge-card">'
        f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">'
        f'<div><strong><code>{html.escape(chosen_res["test_id"])}</code></strong> &nbsp; {status_badge(chosen_res["category"], "purple")}</div>'
        f'<div>{pass_badge} &nbsp; Failure Class: {fail_badge}</div>'
        f'</div>'
        f'<p style="margin-top:0.7rem;"><strong>Question:</strong> {html.escape(chosen_res["question"])}</p>'
        f'</div>',
        unsafe_allow_html=True,
    )

    c_left, c_right = st.columns(2)
    with c_left:
        st.markdown("**Expected Facts**")
        expected_facts = ds_case.get("expected_answer_facts") or []
        if expected_facts:
            for ef in expected_facts:
                st.markdown(f"- `{ef}`")
        else:
            st.caption("None specified.")
        st.markdown("**Expected Source Document(s)**")
        st.write(", ".join(ds_case.get("expected_source_documents") or []) or "None (out-of-scope / missing-info refusal)")
        st.markdown("**Retrieved Sources**")
        st.write(", ".join(chosen_res.get("retrieved_sources") or []) or "None")
        st.markdown("**Cited Sources**")
        st.write(", ".join(chosen_res.get("cited_sources") or []) or "None")

    with c_right:
        st.markdown("**Actual Agent Answer**")
        st.markdown(
            f'<div class="forge-card" style="background:#F8FAFC;">{html.escape(chosen_res.get("agent_answer", ""))}</div>',
            unsafe_allow_html=True,
        )
        st.markdown("**Judge Evaluation**")
        st.write(
            f"- Mode: `{chosen_res.get('judge_mode', 'deterministic_hybrid')}`\n"
            f"- Composite: **{chosen_res['composite_score']:.2f}** | Correctness: **{chosen_res['answer_correctness']:.2f}** | "
            f"Grounding: **{chosen_res['grounding_score']:.2f}**\n"
            f"- Citation: **{chosen_res['citation_score']:.2f}** | Refusal: **{chosen_res['refusal_score']:.2f}** | "
            f"Retrieval: **{chosen_res['retrieval_score']:.2f}**"
        )
        if chosen_res.get("failure_reason"):
            st.error(f"**Failure Reason:** {chosen_res['failure_reason']}")
