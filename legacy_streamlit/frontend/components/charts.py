"""Plotly visualization builders driven strictly by real evaluation & run data."""

from __future__ import annotations

from typing import Any

import plotly.graph_objects as go


_LAYOUT_DEFAULTS = dict(
    template="plotly_white",
    paper_bgcolor="#FFFFFF",
    plot_bgcolor="#FFFFFF",
    font=dict(family="Inter, sans-serif", color="#0F172A", size=12),
    title_font=dict(color="#0F172A", size=14),
    legend=dict(font=dict(color="#0F172A", size=11)),
    xaxis=dict(color="#334155", tickfont=dict(color="#334155"), title_font=dict(color="#0F172A"), gridcolor="#E2E8F0"),
    yaxis=dict(color="#334155", tickfont=dict(color="#334155"), title_font=dict(color="#0F172A"), gridcolor="#E2E8F0"),
    margin=dict(l=45, r=20, t=52, b=72),
    height=350,
)


def chart_score_across_iterations(scorecards: list[dict[str, Any]]) -> go.Figure:
    fig = go.Figure()
    if not scorecards:
        fig.update_layout(title="Score Trajectory Across Iterations (No Data)", **_LAYOUT_DEFAULTS)
        return fig

    iters = [f"Iter {s['iteration']}" for s in scorecards]
    overall = [round(s["overall_score"] * 100, 2) for s in scorecards]
    accuracy = [round(s["accuracy"] * 100, 2) for s in scorecards]
    grounding = [round(s["grounding_score"] * 100, 2) for s in scorecards]

    fig.add_trace(go.Scatter(x=iters, y=overall, mode="lines+markers", name="Overall Score (%)", line=dict(color="#2563EB", width=3)))
    fig.add_trace(go.Scatter(x=iters, y=accuracy, mode="lines+markers", name="Pass Accuracy (%)", line=dict(color="#7C3AED", width=2, dash="dot")))
    fig.add_trace(go.Scatter(x=iters, y=grounding, mode="lines+markers", name="Grounding (%)", line=dict(color="#059669", width=2)))
    fig.update_layout(
        title="Score Trajectory Across Iterations",
        **_LAYOUT_DEFAULTS,
    )
    fig.update_yaxes(range=[0, 105], title_text="Score (%)")
    fig.update_layout(legend=dict(orientation="h", yanchor="top", y=-0.22, xanchor="center", x=0.5, font=dict(color="#0F172A")))
    return fig


def chart_passed_vs_failed(scorecard: dict[str, Any]) -> go.Figure:
    passed = int(scorecard.get("passed_tests", 0))
    failed = int(scorecard.get("failed_tests", 0))
    fig = go.Figure(
        data=[
            go.Bar(
                x=["Passed", "Failed"],
                y=[passed, failed],
                marker_color=["#059669", "#DC2626"],
                text=[passed, failed],
                textposition="auto",
                width=[0.45, 0.45],
            )
        ]
    )
    fig.update_layout(
        title=f"Passed vs Failed Tests (Iter {scorecard.get('iteration', 0)})",
        **_LAYOUT_DEFAULTS,
    )
    fig.update_yaxes(title_text="Test Count")
    return fig


def chart_failure_distribution(failure_dist: dict[str, int]) -> go.Figure:
    labels = list(failure_dist.keys())
    values = [int(failure_dist[k]) for k in labels]
    fig = go.Figure(
        data=[
            go.Bar(
                x=labels,
                y=values,
                marker_color=["#2563EB", "#D97706", "#DC2626", "#7C3AED"],
                text=values,
                textposition="auto",
            )
        ]
    )
    fig.update_layout(
        title="Failure Category Distribution",
        **_LAYOUT_DEFAULTS,
    )
    fig.update_yaxes(title_text="Count")
    return fig


def chart_document_coverage(groundability_report: dict[str, Any]) -> go.Figure:
    cov = groundability_report.get("document_coverage") or []
    names = [c["filename"] for c in cov]
    chunks = [int(c.get("chunk_count", 0)) for c in cov]
    reqs = [int(c.get("supported_requirements_count", 0)) for c in cov]

    fig = go.Figure()
    fig.add_trace(go.Bar(x=names, y=chunks, name="Indexed Chunks", marker_color="#93C5FD"))
    fig.add_trace(go.Bar(x=names, y=reqs, name="Supported Reqs", marker_color="#2563EB"))
    fig.update_layout(
        title="Document Coverage & Support",
        barmode="group",
        **_LAYOUT_DEFAULTS,
    )
    fig.update_yaxes(title_text="Count")
    fig.update_layout(
        margin=dict(l=45, r=20, t=52, b=100),
        height=375,
        legend=dict(orientation="h", yanchor="top", y=-0.48, xanchor="center", x=0.5, font=dict(color="#0F172A")),
    )
    return fig


def chart_groundability_breakdown(groundability_report: dict[str, Any]) -> go.Figure:
    sup = int(groundability_report.get("supported_count", 0))
    part = int(groundability_report.get("partially_supported_count", 0))
    unsup = int(groundability_report.get("unsupported_count", 0))
    fig = go.Figure(
        data=[
            go.Bar(
                x=["Supported", "Partially Supported", "Unsupported"],
                y=[sup, part, unsup],
                marker_color=["#059669", "#D97706", "#DC2626"],
                text=[sup, part, unsup],
                textposition="auto",
                width=[0.48, 0.48, 0.48],
            )
        ]
    )
    fig.update_layout(
        title="Groundability Classification",
        **_LAYOUT_DEFAULTS,
    )
    fig.update_yaxes(title_text="Requirement Probes")
    return fig
