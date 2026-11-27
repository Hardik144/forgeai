"""Module 7: Honest Quality Reporting (JSON + Markdown)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.models.schemas import (
    AgentDefinition,
    FinalReport,
    GroundabilityReport,
    OptimizationHistory,
    RequirementsSpec,
)


def generate_honest_report(
    run_dir: Path,
    requirements: RequirementsSpec,
    groundability: GroundabilityReport,
    agent_def: AgentDefinition,
    history: OptimizationHistory,
) -> FinalReport:
    """Build and persist transparent JSON and Markdown quality reports."""
    run_path = Path(run_dir)
    initial_sc = history.scorecards[0]
    best_sc = history.scorecards[min(history.best_iteration, len(history.scorecards) - 1)]

    passed_summary = [
        {
            "test_id": r.test_id,
            "category": r.category,
            "question": r.question,
            "composite_score": r.composite_score,
            "cited_sources": r.cited_sources,
        }
        for r in best_sc.results
        if r.passed
    ]
    failed_summary = [
        {
            "test_id": r.test_id,
            "category": r.category,
            "question": r.question,
            "composite_score": r.composite_score,
            "failure_category": r.failure_category,
            "failure_reason": r.failure_reason,
            "agent_answer": r.agent_answer[:320],
        }
        for r in best_sc.results
        if not r.passed
    ]

    # Honest execution mode disclosure
    if agent_def.execution_mode == "llm":
        exec_summary = (
            f"Live LLM execution enabled ({best_sc.judge_execution_mode}). "
            "All evaluations combine deterministic checks with LLM judging."
        )
    else:
        exec_summary = (
            f"Deterministic fallback mode active ({agent_def.fallback_reason or 'no LLM API key configured'}). "
            "Scores and responses reflect genuine deterministic retrieval, tool execution, and rubric checks — "
            "NOT fabricated LLM outputs."
        )

    remaining_limitations: list[str] = [groundability.limitations_summary]
    if failed_summary:
        remaining_limitations.append(
            f"{len(failed_summary)} of {best_sc.total_tests} evaluation test(s) still failed in the best iteration "
            f"(iteration {history.best_iteration})."
        )
    if agent_def.execution_mode != "llm":
        remaining_limitations.append(
            "Generated responses and intake/eval synthesis ran in deterministic fallback mode without a live LLM API key; "
            "conversational fluency will improve when LLM_API_KEY is configured."
        )

    # Honest, evidence-backed readiness verdict
    if best_sc.overall_score >= 0.85 and best_sc.failed_tests == 0 and agent_def.execution_mode == "llm":
        readiness_status = "Ready for Controlled Pilot"
        recommendation = (
            f"Best iteration ({history.best_iteration}) scored {best_sc.overall_score:.2%} with 0 failed tests. "
            "Proceed to staging pilot with human spot-checks on boundary queries."
        )
    elif best_sc.overall_score >= 0.80 and best_sc.failed_tests <= 2:
        readiness_status = "Conditionally Ready (Pilot with Guardrails)"
        recommendation = (
            f"Best iteration ({history.best_iteration}) achieved {best_sc.overall_score:.2%} overall score "
            f"({best_sc.passed_tests}/{best_sc.total_tests} tests passed). "
            + (
                "Configure a live LLM provider and re-run evaluation before external production rollout."
                if agent_def.execution_mode != "llm"
                else "Review remaining failed cases and expand document coverage before broad rollout."
            )
        )
    else:
        readiness_status = "Needs Remediation Before Deployment"
        recommendation = (
            f"Best iteration ({history.best_iteration}) scored {best_sc.overall_score:.2%} with "
            f"{best_sc.failed_tests} failing test(s). Address documented corpus gaps or retrieval misses first."
        )

    report = FinalReport(
        run_id=requirements.run_id,
        original_brief=requirements.original_brief,
        execution_mode_summary=exec_summary,
        requirements=requirements,
        groundability_report=groundability,
        agent_definition=agent_def,
        initial_scorecard=initial_sc,
        final_scorecard=best_sc,
        optimization_history=history,
        passed_cases_summary=passed_summary,
        failed_cases_summary=failed_summary,
        remaining_limitations=remaining_limitations,
        readiness_status=readiness_status,
        final_recommendation=recommendation,
    )

    (run_path / "final_report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
    md_text = render_markdown_report(report)
    (run_path / "final_report.md").write_text(md_text, encoding="utf-8")
    return report


def render_markdown_report(report: FinalReport) -> str:
    """Render a clean, honest Markdown quality report."""
    req = report.requirements
    gr = report.groundability_report
    ag = report.agent_definition
    init_sc = report.initial_scorecard
    best_sc = report.final_scorecard
    opt = report.optimization_history

    lines: list[str] = [
        f"# ForgeAI Quality & Evaluation Report — `{report.run_id}`",
        "",
        f"**Generated:** {report.generated_at}  ",
        f"**Agent Name:** {ag.agent_name} (v{ag.version})  ",
        f"**Readiness Verdict:** `{report.readiness_status}`",
        "",
        f"> **Execution Mode Disclosure:** {report.execution_mode_summary}",
        "",
        "## 1. Original Business Brief & Structured Requirements",
        f"- **Brief:** {report.original_brief}",
        f"- **Domain:** {req.domain}",
        f"- **Audience:** {req.audience}",
        f"- **Tone:** {req.tone}",
        f"- **Must-Answer Topics:** {', '.join(req.must_answer_topics) or 'None'}",
        f"- **Must-Refuse Topics:** {', '.join(req.must_refuse_topics) or 'None'}",
        "",
        "## 2. Document Coverage & Groundability Analysis",
        f"- **Overall Groundability Score:** {gr.overall_groundability_score:.2%}",
        f"- **Supported:** {gr.supported_count} | **Partially Supported:** {gr.partially_supported_count} | **Unsupported:** {gr.unsupported_count}",
        f"- **Limitations Summary:** {gr.limitations_summary}",
        "",
        "| Document | Chunks | Topics Covered | Supported Reqs |",
        "|---|---:|---|---:|",
    ]
    for cov in gr.document_coverage:
        lines.append(
            f"| {cov.filename} | {cov.chunk_count} | {', '.join(cov.topics_covered[:5])} | {cov.supported_requirements_count} |"
        )

    lines.extend([
        "",
        "## 3. Generated Agent Configuration",
        f"- **Selected Tools:** {', '.join(ag.selected_tools) if ag.selected_tools else 'None (retrieval-only)'}",
        f"- **Retrieval Config:** chunk_size={ag.retrieval_config.chunk_size}, chunk_overlap={ag.retrieval_config.chunk_overlap}, top_k={ag.retrieval_config.top_k}, threshold={ag.retrieval_config.similarity_threshold}",
        "",
        "### Tool Selection Rationale",
    ])
    for tname, why in ag.tool_selection_rationale.items():
        lines.append(f"- **{tname}:** {why}")

    lines.extend([
        "",
        "## 4. Evaluation Scorecards (Initial vs. Best)",
        "",
        "| Metric | Initial (Iter 0) | Best (Iter " + str(opt.best_iteration) + ") |",
        "|---|---:|---:|",
        f"| Total Tests | {init_sc.total_tests} | {best_sc.total_tests} |",
        f"| Passed Tests | {init_sc.passed_tests} | {best_sc.passed_tests} |",
        f"| Failed Tests | {init_sc.failed_tests} | {best_sc.failed_tests} |",
        f"| Accuracy | {init_sc.accuracy:.2%} | {best_sc.accuracy:.2%} |",
        f"| Grounding Score | {init_sc.grounding_score:.2%} | {best_sc.grounding_score:.2%} |",
        f"| Refusal Score | {init_sc.refusal_score:.2%} | {best_sc.refusal_score:.2%} |",
        f"| Citation Score | {init_sc.citation_score:.2%} | {best_sc.citation_score:.2%} |",
        f"| Retrieval Score | {init_sc.retrieval_score:.2%} | {best_sc.retrieval_score:.2%} |",
        f"| **Overall Score** | **{init_sc.overall_score:.2%}** | **{best_sc.overall_score:.2%}** |",
        "",
        "## 5. Optimization Iterations",
        f"- **Iterations Executed:** {opt.iterations_executed} / {opt.max_iterations}",
        f"- **Stopped Reason:** {opt.stopped_reason}",
        "",
    ])

    if opt.logs:
        for log in opt.logs:
            lines.extend([
                f"### Iteration {log.iteration} — `{log.failure_category}`",
                f"- **Failed Test IDs:** {', '.join(log.failed_test_ids)}",
                f"- **Root Cause:** {log.root_cause}",
                f"- **Change Made:** {log.change_made}",
                f"- **Reason:** {log.reason}",
                f"- **Score Change:** {log.previous_score:.4f} -> {log.new_score:.4f} (delta {log.score_delta:+.4f}, kept={log.kept_change})",
                "",
            ])
    else:
        lines.append("_No optimization mutations were required after Iteration 0._\n")

    lines.extend([
        "## 6. Passed Test Cases",
        f"Total Passed: {len(report.passed_cases_summary)}",
        "",
    ])
    for item in report.passed_cases_summary[:25]:
        lines.append(f"- `{item['test_id']}` [{item['category']}] (score {item['composite_score']:.2f}): {item['question']}")

    lines.extend([
        "",
        "## 7. Failed Test Cases",
        f"Total Failed: {len(report.failed_cases_summary)}",
        "",
    ])
    if report.failed_cases_summary:
        for item in report.failed_cases_summary:
            lines.append(
                f"- `{item['test_id']}` [{item['category']}] (`{item['failure_category']}`, score {item['composite_score']:.2f}): "
                f"{item['question']} — *{item['failure_reason']}*"
            )
    else:
        lines.append("_0 failed test cases in best iteration._")

    lines.extend([
        "",
        "## 8. Remaining Limitations & Final Recommendation",
    ])
    for lim in report.remaining_limitations:
        lines.append(f"- {lim}")
    lines.extend([
        "",
        f"**Final Recommendation:** {report.final_recommendation}",
        "",
    ])
    return "\n".join(lines)
