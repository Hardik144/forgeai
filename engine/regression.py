"""Objective 4: Evaluation Regression Testing against an immutable evaluation dataset."""

from __future__ import annotations

from typing import Any

from backend.models.schemas import EvaluationScorecard


def compare_scorecards(
    baseline: EvaluationScorecard,
    candidate: EvaluationScorecard,
    baseline_config: dict[str, Any] | None = None,
    candidate_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Compare baseline and candidate scorecards evaluated against the same immutable dataset.
    Detects overall, retrieval, citation, refusal regressions, and new hallucinations.
    """
    same_dataset = (
        bool(baseline.dataset_hash and candidate.dataset_hash and baseline.dataset_hash == candidate.dataset_hash)
        or (
            baseline.total_tests == candidate.total_tests
            and [r.test_id for r in baseline.results] == [r.test_id for r in candidate.results]
        )
    )

    base_map = {r.test_id: r for r in baseline.results}
    cand_map = {r.test_id: r for r in candidate.results}

    newly_failed: list[dict[str, Any]] = []
    newly_passed: list[dict[str, Any]] = []
    new_hallucination_cases: list[str] = []
    new_retrieval_miss_cases: list[str] = []
    new_wrong_refusal_cases: list[str] = []
    per_case_deltas: list[dict[str, Any]] = []

    for tid, b_res in base_map.items():
        c_res = cand_map.get(tid)
        if c_res is None:
            continue
        delta = round(c_res.composite_score - b_res.composite_score, 4)
        if b_res.passed and not c_res.passed:
            newly_failed.append({
                "test_id": tid,
                "category": c_res.category,
                "question": c_res.question,
                "baseline_score": b_res.composite_score,
                "candidate_score": c_res.composite_score,
                "failure_category": c_res.failure_category,
                "failure_reason": c_res.failure_reason,
            })
            if c_res.failure_category == "hallucination":
                new_hallucination_cases.append(tid)
            elif c_res.failure_category == "retrieval_miss":
                new_retrieval_miss_cases.append(tid)
            elif c_res.failure_category == "wrong_refusal":
                new_wrong_refusal_cases.append(tid)
        elif (not b_res.passed) and c_res.passed:
            newly_passed.append({
                "test_id": tid,
                "category": c_res.category,
                "question": c_res.question,
                "baseline_score": b_res.composite_score,
                "candidate_score": c_res.composite_score,
                "previous_failure_category": b_res.failure_category,
            })

        if not c_res.passed and c_res.failure_category == "hallucination" and b_res.failure_category != "hallucination":
            if tid not in new_hallucination_cases:
                new_hallucination_cases.append(tid)

        if abs(delta) > 1e-4 or (b_res.passed != c_res.passed):
            per_case_deltas.append({
                "test_id": tid,
                "category": c_res.category,
                "baseline_passed": b_res.passed,
                "candidate_passed": c_res.passed,
                "baseline_score": b_res.composite_score,
                "candidate_score": c_res.composite_score,
                "score_delta": delta,
                "baseline_failure": b_res.failure_category,
                "candidate_failure": c_res.failure_category,
            })

    b_metrics = baseline.metrics or {}
    c_metrics = candidate.metrics or {}

    overall_delta = round(candidate.overall_score - baseline.overall_score, 4)
    accuracy_delta = round(candidate.accuracy - baseline.accuracy, 4)
    retrieval_delta = round(candidate.retrieval_score - baseline.retrieval_score, 4)
    citation_delta = round(candidate.citation_score - baseline.citation_score, 4)
    refusal_delta = round(candidate.refusal_score - baseline.refusal_score, 4)
    grounding_delta = round(candidate.grounding_score - baseline.grounding_score, 4)

    b_claim_rate = float(b_metrics.get("unsupported_claim_rate", 0.0))
    c_claim_rate = float(c_metrics.get("unsupported_claim_rate", 0.0))
    claim_rate_delta = round(c_claim_rate - b_claim_rate, 4)

    overall_regression = overall_delta < -1e-4 or candidate.passed_tests < baseline.passed_tests
    retrieval_regression = retrieval_delta < -1e-4 or len(new_retrieval_miss_cases) > 0
    citation_regression = citation_delta < -1e-4
    refusal_regression = refusal_delta < -1e-4 or len(new_wrong_refusal_cases) > 0
    new_hallucinations = len(new_hallucination_cases) > 0 or claim_rate_delta > 0.02 or grounding_delta < -0.02

    regression_types: list[str] = []
    if overall_regression:
        regression_types.append("overall_regression")
    if retrieval_regression:
        regression_types.append("retrieval_regression")
    if citation_regression:
        regression_types.append("citation_regression")
    if refusal_regression:
        regression_types.append("refusal_regression")
    if new_hallucinations:
        regression_types.append("new_hallucinations")

    # Blocking regression: overall score drops OR new hallucinations introduced without net pass gain
    has_blocking_regression = (
        not same_dataset
        or overall_delta < -1e-4
        or (new_hallucinations and candidate.passed_tests <= baseline.passed_tests)
        or (candidate.overall_score == baseline.overall_score and len(regression_types) > 0)
    )

    return {
        "same_immutable_dataset": same_dataset,
        "dataset_hash": candidate.dataset_hash or baseline.dataset_hash,
        "baseline_iteration": baseline.iteration,
        "candidate_iteration": candidate.iteration,
        "baseline_overall_score": baseline.overall_score,
        "candidate_overall_score": candidate.overall_score,
        "overall_delta": overall_delta,
        "metric_deltas": {
            "overall_score": overall_delta,
            "accuracy": accuracy_delta,
            "grounding_score": grounding_delta,
            "retrieval_score": retrieval_delta,
            "citation_score": citation_delta,
            "refusal_score": refusal_delta,
            "unsupported_claim_rate": claim_rate_delta,
        },
        "flags": {
            "overall_regression": overall_regression,
            "retrieval_regression": retrieval_regression,
            "citation_regression": citation_regression,
            "refusal_regression": refusal_regression,
            "new_hallucinations": new_hallucinations,
        },
        "regression_types": regression_types,
        "has_blocking_regression": has_blocking_regression,
        "recommendation": "revert" if has_blocking_regression else "keep",
        "newly_failed_tests": newly_failed,
        "newly_passed_tests": newly_passed,
        "new_hallucination_cases": new_hallucination_cases,
        "new_retrieval_miss_cases": new_retrieval_miss_cases,
        "new_wrong_refusal_cases": new_wrong_refusal_cases,
        "per_case_deltas": per_case_deltas,
        "configuration_before": baseline_config or {},
        "configuration_after": candidate_config or {},
    }
