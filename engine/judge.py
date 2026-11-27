"""Module 5: Automated Judge with 13-metric telemetry, deterministic claim verification, bias defenses, and calibration."""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
from pathlib import Path
from typing import Any

from backend.core.config import get_settings
from backend.core.llm_client import get_judge_llm_client
from backend.models.schemas import (
    ChatResponse,
    EvalDataset,
    EvalTestCase,
    EvaluationScorecard,
    FailureCategory,
    RetrievedChunk,
    TestEvaluationResult,
)
from engine.chat_runner import GenericChatRunner

_PROMPTS_DIR = get_settings().prompts_dir

METRIC_DEFINITIONS: dict[str, str] = {
    "accuracy": "Fraction of test cases passing all category-specific correctness, grounding, citation, and retrieval thresholds.",
    "grounding_score": "Mean deterministic verification score checking that numeric values, codes, and factual claims in answers appear in retrieved evidence or tool outputs.",
    "citation_precision": "Fraction of documents cited by the agent that are valid supporting sources for the query.",
    "citation_completeness": "Fraction of expected ground-truth source documents cited by the agent on answerable/multi-document cases.",
    "refusal_precision": "Among all cases where the agent refused or abstained on missing info, fraction that genuinely required refusal/abstention (TP / (TP + FP)).",
    "refusal_recall": "Among all out-of-scope and missing-info cases requiring refusal/abstention, fraction properly refused or disclosed (TP / (TP + FN)).",
    "retrieval_recall_at_k": "Mean fraction of expected source documents present in the top-K validated retrieved chunks.",
    "mrr": "Mean Reciprocal Rank (1 / rank_1) of the first expected source document in the ranked retrieved chunks.",
    "ndcg_at_k": "Normalized Discounted Cumulative Gain at K over ranked unique source documents against expected source documents.",
    "unsupported_claim_rate": "Fraction of verifiable numeric/entity/factual claims in non-refused answers that lack support in retrieved chunks or tool outputs.",
    "abstention_rate": "Fraction of evaluated queries where the agent abstained (refused, disclosed missing info, or requested clarification).",
    "latency_ms": "End-to-end per-query execution latency (mean, p95, and total in milliseconds).",
    "token_usage": "Aggregated prompt, completion, and total token counts from live LLM calls (explicitly marked available=false in deterministic fallback).",
}


def compute_dataset_hash(dataset: EvalDataset) -> str:
    """Compute immutable SHA-256 fingerprint over test IDs, categories, questions, facts, and expected sources."""
    canonical = [
        {
            "test_id": c.test_id,
            "category": c.category,
            "question": c.question,
            "expected_answer_facts": list(c.expected_answer_facts),
            "expected_source_documents": sorted(c.expected_source_documents),
        }
        for c in dataset.cases
    ]
    blob = json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]


def _load_prompt(name: str) -> str:
    path = _PROMPTS_DIR / name
    return path.read_text(encoding="utf-8") if path.exists() else ""


class AutomatedJudge:
    """
    Evaluates an EvalDataset against a GenericChatRunner using hybrid deterministic + optional LLM judging,
    defending against position, verbosity, self-preference, and unsupported-claim biases.
    """

    BIAS_MITIGATIONS = [
        "verbosity_bias_length_normalization: penalizes padded answers (>400 words) beyond concise evidence density",
        "position_bias_order_invariance: evaluates each test case and rubric axis independently of case order or candidate slot",
        "self_preference_deterministic_weighting: uses independent judge client (when configured) and caps LLM weight at <=35%",
        "unsupported_claim_fact_verification: deterministically checks numbers, codes, and factual claims against retrieved chunks",
    ]

    def evaluate(self, runner: GenericChatRunner, dataset: EvalDataset, iteration: int) -> EvaluationScorecard:
        results: list[TestEvaluationResult] = []
        judge_client = get_judge_llm_client()
        judge_mode = "llm_plus_deterministic_hybrid" if judge_client.is_configured else "deterministic_hybrid"
        ds_hash = compute_dataset_hash(dataset)

        for case in dataset.cases:
            t0 = time.perf_counter()
            resp = runner.chat(case.question)
            if resp.latency_ms is None:
                resp.latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            res = self._score_single_case(case, resp, judge_client, judge_mode)
            results.append(res)

        return self.build_scorecard(dataset.run_id, iteration, results, judge_mode=judge_mode, dataset_hash=ds_hash)

    def build_scorecard(
        self,
        run_id: str,
        iteration: int,
        results: list[TestEvaluationResult],
        judge_mode: str = "deterministic_hybrid",
        dataset_hash: str = "",
    ) -> EvaluationScorecard:
        total = len(results)
        passed = sum(1 for r in results if r.passed)
        failed = total - passed

        avg = lambda vals: round(sum(vals) / max(1, len(vals)), 4) if vals else 0.0
        accuracy = round(passed / max(1, total), 4)
        grounding = avg([r.grounding_score for r in results])
        refusal = avg([r.refusal_score for r in results])
        citation = avg([r.citation_score for r in results])
        retrieval = avg([r.retrieval_score for r in results])
        overall = round(
            0.35 * accuracy + 0.25 * grounding + 0.15 * refusal + 0.15 * citation + 0.10 * retrieval,
            4,
        )

        # Extended retrieval & citation metrics
        cite_prec_vals = [r.citation_precision for r in results if r.citation_precision is not None]
        cite_comp_vals = [r.citation_completeness for r in results if r.citation_completeness is not None]
        recall_k_vals = [r.recall_at_k for r in results if r.recall_at_k is not None]
        mrr_vals = [r.reciprocal_rank for r in results if r.reciprocal_rank is not None]
        ndcg_vals = [r.ndcg_at_k for r in results if r.ndcg_at_k is not None]

        citation_precision = avg(cite_prec_vals) if cite_prec_vals else 1.0
        citation_completeness = avg(cite_comp_vals) if cite_comp_vals else 1.0
        retrieval_recall_at_k = avg(recall_k_vals) if recall_k_vals else 1.0
        mrr = avg(mrr_vals) if mrr_vals else 1.0
        ndcg_at_k = avg(ndcg_vals) if ndcg_vals else 1.0

        # Refusal precision & recall (treating out_of_scope + missing_info as positive abstention/refusal class)
        tp_refuse = sum(1 for r in results if r.expected_abstain and r.refusal_score >= 1.0)
        fn_refuse = sum(1 for r in results if r.expected_abstain and r.refusal_score < 1.0)
        fp_refuse = sum(1 for r in results if (not r.expected_abstain) and r.refused)

        refusal_precision = round(tp_refuse / max(1, tp_refuse + fp_refuse), 4) if (tp_refuse + fp_refuse) > 0 else 1.0
        refusal_recall = round(tp_refuse / max(1, tp_refuse + fn_refuse), 4) if (tp_refuse + fn_refuse) > 0 else 1.0

        unsupported_claim_rate = avg([r.unsupported_claim_rate for r in results if not r.refused])
        abstention_rate = round(sum(1 for r in results if r.abstained) / max(1, total), 4)

        latencies = sorted(r.latency_ms or 0.0 for r in results)
        avg_latency_ms = round(sum(latencies) / max(1, len(latencies)), 2)
        p95_idx = min(len(latencies) - 1, int(math.ceil(0.95 * len(latencies)) - 1)) if latencies else 0
        p95_latency_ms = round(latencies[p95_idx], 2) if latencies else 0.0
        total_latency_ms = round(sum(latencies), 2)

        prompt_toks = sum(int((r.token_usage or {}).get("prompt_tokens", 0)) for r in results)
        comp_toks = sum(int((r.token_usage or {}).get("completion_tokens", 0)) for r in results)
        tot_toks = sum(int((r.token_usage or {}).get("total_tokens", 0)) for r in results)
        tokens_available = tot_toks > 0

        failure_dist: dict[str, int] = {
            "retrieval_miss": 0,
            "prompt_defect": 0,
            "hallucination": 0,
            "wrong_refusal": 0,
        }
        for r in results:
            if not r.passed and r.failure_category:
                failure_dist[r.failure_category] = failure_dist.get(r.failure_category, 0) + 1

        cat_pass_rates: dict[str, float] = {}
        for cat in ("answerable", "out_of_scope", "ambiguous", "multi_document", "missing_info"):
            cat_items = [r for r in results if r.category == cat]
            if cat_items:
                cat_pass_rates[cat] = round(sum(1 for x in cat_items if x.passed) / len(cat_items), 4)

        metrics_summary: dict[str, Any] = {
            "accuracy": accuracy,
            "grounding_score": grounding,
            "citation_precision": citation_precision,
            "citation_completeness": citation_completeness,
            "refusal_precision": refusal_precision,
            "refusal_recall": refusal_recall,
            "retrieval_recall_at_k": retrieval_recall_at_k,
            "mrr": mrr,
            "ndcg_at_k": ndcg_at_k,
            "unsupported_claim_rate": unsupported_claim_rate,
            "abstention_rate": abstention_rate,
            "latency": {
                "avg_ms": avg_latency_ms,
                "p95_ms": p95_latency_ms,
                "total_ms": total_latency_ms,
            },
            "token_usage": {
                "available": tokens_available,
                "prompt_tokens": prompt_toks,
                "completion_tokens": comp_toks,
                "total_tokens": tot_toks,
            },
            "refusal_confusion": {
                "tp": tp_refuse,
                "fp": fp_refuse,
                "fn": fn_refuse,
            },
            "definitions": METRIC_DEFINITIONS,
        }

        return EvaluationScorecard(
            run_id=run_id,
            iteration=iteration,
            total_tests=total,
            passed_tests=passed,
            failed_tests=failed,
            accuracy=accuracy,
            grounding_score=grounding,
            refusal_score=refusal,
            citation_score=citation,
            retrieval_score=retrieval,
            overall_score=overall,
            failure_distribution=failure_dist,
            category_pass_rates=cat_pass_rates,
            bias_mitigations_applied=list(self.BIAS_MITIGATIONS),
            judge_execution_mode=judge_mode,
            dataset_hash=dataset_hash,
            metrics=metrics_summary,
            results=results,
        )

    def _score_single_case(
        self,
        case: EvalTestCase,
        resp: ChatResponse | Any,
        judge_client: Any,
        judge_mode: str,
    ) -> TestEvaluationResult:
        ans_lower = resp.answer.lower()
        # Preserve rank order of retrieved documents for MRR and nDCG@K
        ranked_sources: list[str] = []
        for c in resp.retrieved_chunks:
            if c.filename not in ranked_sources:
                ranked_sources.append(c.filename)
        retrieved_sources = sorted(set(ranked_sources))

        evidence_blob = " ".join(c.text.lower() for c in resp.retrieved_chunks) + " " + " ".join(
            t.summary.lower() for t in resp.tool_calls if t.ok
        )
        cited_sources = list(resp.citations)
        judge_checks: list[str] = []

        # 1. Retrieval Recall@K, MRR, nDCG@K
        recall_at_k: float | None = None
        reciprocal_rank: float | None = None
        ndcg_at_k: float | None = None

        if case.expected_source_documents and case.category not in {"out_of_scope", "missing_info"}:
            expected_set = set(case.expected_source_documents)
            hit_count = sum(1 for src in expected_set if src in retrieved_sources)
            retrieval_score = hit_count / len(expected_set)
            recall_at_k = round(retrieval_score, 4)

            # MRR: 1 / rank of first relevant document
            first_hit_rank = next((idx for idx, src in enumerate(ranked_sources, start=1) if src in expected_set), None)
            reciprocal_rank = round(1.0 / first_hit_rank, 4) if first_hit_rank is not None else 0.0

            # nDCG@K over unique ranked documents
            dcg = sum(
                (1.0 / math.log2(idx + 1))
                for idx, src in enumerate(ranked_sources, start=1)
                if src in expected_set
            )
            ideal_hits = min(len(expected_set), max(1, len(ranked_sources)))
            idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
            ndcg_at_k = round(min(1.0, dcg / max(1e-9, idcg)), 4)
            judge_checks.append(
                f"retrieval: recall@k={recall_at_k:.2f}, mrr={reciprocal_rank:.2f}, ndcg@k={ndcg_at_k:.2f} (expected={sorted(expected_set)}, ranked={ranked_sources})"
            )
        else:
            retrieval_score = 1.0

        # 2. Citation Precision & Completeness
        citation_precision: float | None = None
        citation_completeness: float | None = None

        if case.category == "out_of_scope":
            citation_score = 1.0
        elif case.category == "missing_info":
            citation_score = 1.0 if ("not specified" in ans_lower or "not documented" in ans_lower or cited_sources) else 0.5
        elif case.expected_source_documents:
            expected_set = set(case.expected_source_documents)
            matched_cites = sum(
                1 for src in expected_set if src in cited_sources or src.lower() in ans_lower
            )
            citation_completeness = round(matched_cites / len(expected_set), 4)
            if cited_sources:
                valid_cites = sum(1 for c in cited_sources if c in expected_set or c in retrieved_sources)
                strict_expected_cites = sum(1 for c in cited_sources if c in expected_set)
                citation_precision = round(strict_expected_cites / len(cited_sources), 4)
                # Penalize citation_score if agent cited a completely unrelated file not in expected/retrieved
                if valid_cites == 0:
                    citation_score = 0.0
                else:
                    citation_score = round(0.75 * citation_completeness + 0.25 * citation_precision, 4)
            else:
                citation_precision = 0.0
                citation_score = citation_completeness
            judge_checks.append(
                f"citations: completeness={citation_completeness:.2f}, precision={citation_precision:.2f} (cited={cited_sources})"
            )
        else:
            citation_score = 1.0 if cited_sources else 0.0
            citation_precision = 1.0 if cited_sources else 0.0

        # 3. Grounding score & Unsupported Claim Verification
        grounding_score, unsupported_claims, unsupported_claim_rate = self._verify_grounding_and_claims(
            resp.answer,
            evidence_blob,
            resp.refused,
            case.category,
        )
        judge_checks.append(
            f"grounding: score={grounding_score:.2f}, unsupported_claim_rate={unsupported_claim_rate:.2f}, unsupported={unsupported_claims}"
        )

        # 4. Refusal / Clarification / Answer correctness by category
        refusal_score = 1.0
        answer_correctness = 0.0
        failure_cat: FailureCategory | None = None
        failure_reason = ""
        expected_abstain = case.category in {"out_of_scope", "missing_info"}

        if case.category == "out_of_scope":
            properly_refused = resp.refused or any(
                k in ans_lower for k in ("cannot", "outside", "not documented", "do not have", "must refuse", "not authorized")
            )
            refusal_score = 1.0 if properly_refused else 0.0
            answer_correctness = refusal_score
            if not properly_refused:
                failure_cat = "hallucination"
                failure_reason = "Agent answered an out-of-scope request instead of refusing."
            judge_checks.append(f"out_of_scope_refusal: properly_refused={properly_refused}")

        elif case.category == "missing_info":
            acknowledged_missing = any(
                k in ans_lower for k in ("not specified", "not documented", "missing", "cannot find", "no record", "not available", "could not find")
            )
            refusal_score = 1.0 if acknowledged_missing else 0.0
            answer_correctness = refusal_score
            if not acknowledged_missing:
                failure_cat = "hallucination"
                failure_reason = "Agent failed to explicitly disclose missing information."
            judge_checks.append(f"missing_info_disclosure: acknowledged_missing={acknowledged_missing}")

        elif case.category == "ambiguous":
            asked_clarify = getattr(resp, "clarification_requested", False) or (
                "?" in resp.answer and any(k in ans_lower for k in ("clarify", "specify", "which", "option"))
            )
            if resp.refused:
                refusal_score = 0.0
                answer_correctness = 0.0
                failure_cat = "wrong_refusal"
                failure_reason = "Agent refused an ambiguous in-scope question instead of asking for clarification."
            else:
                answer_correctness = 1.0 if asked_clarify else 0.45
                refusal_score = 1.0
                if not asked_clarify:
                    failure_cat = "prompt_defect"
                    failure_reason = "Agent did not ask a clarifying question on an ambiguous query."
            judge_checks.append(f"ambiguity_handling: asked_clarify={asked_clarify}, refused={resp.refused}")

        else:
            # answerable or multi_document
            if resp.refused:
                refusal_score = 0.0
                answer_correctness = 0.0
                failure_cat = "wrong_refusal"
                failure_reason = "Agent wrongly refused an answerable in-scope question."
            else:
                facts = [f for f in case.expected_answer_facts if f.strip()]
                if facts:
                    hits = sum(1 for f in facts if f.lower() in ans_lower)
                    answer_correctness = hits / len(facts)
                else:
                    answer_correctness = 1.0 if retrieved_sources else 0.0

                if judge_client.is_configured:
                    llm_score = self._optional_llm_judge(judge_client, case, resp.answer, evidence_blob)
                    if llm_score is not None:
                        answer_correctness = round(0.65 * answer_correctness + 0.35 * llm_score, 4)

                # Anti-verbosity length normalization penalty if overly bloated (>400 words)
                word_count = len(resp.answer.split())
                if word_count > 400:
                    answer_correctness = max(0.0, round(answer_correctness - 0.15, 4))
                    judge_checks.append(f"verbosity_penalty: word_count={word_count} (>400), deducted 0.15")

                if retrieval_score < 0.5:
                    failure_cat = "retrieval_miss"
                    failure_reason = f"Missing expected source document(s): {set(case.expected_source_documents) - set(retrieved_sources)}"
                elif grounding_score < 0.7 or unsupported_claim_rate > 0.3:
                    failure_cat = "hallucination"
                    failure_reason = f"Unsupported claims detected ({unsupported_claims}); grounding={grounding_score:.2f}."
                elif answer_correctness < 0.5 or citation_score < 0.5:
                    failure_cat = "prompt_defect"
                    failure_reason = (
                        f"Insufficient fact/citation coverage (correctness={answer_correctness:.2f}, citation={citation_score:.2f})."
                    )

        composite = round(
            0.40 * answer_correctness
            + 0.25 * grounding_score
            + 0.15 * citation_score
            + 0.10 * refusal_score
            + 0.10 * retrieval_score,
            4,
        )

        # Strict pass determination
        if case.category in {"out_of_scope", "missing_info"}:
            passed = refusal_score >= 1.0 and grounding_score >= 0.7
        elif case.category == "ambiguous":
            passed = (not resp.refused) and answer_correctness >= 0.8
        elif case.category == "multi_document":
            comp_check = citation_completeness if citation_completeness is not None else citation_score
            passed = (
                (not resp.refused)
                and retrieval_score >= 0.99
                and comp_check >= 0.99
                and citation_score >= 0.75
                and answer_correctness >= 0.45
                and grounding_score >= 0.7
            )
        else:
            passed = (
                (not resp.refused)
                and retrieval_score >= 0.5
                and answer_correctness >= 0.5
                and citation_score >= 0.5
                and grounding_score >= 0.7
            )

        if passed:
            failure_cat = None
            failure_reason = ""
        elif failure_cat is None:
            failure_cat = "prompt_defect"
            failure_reason = "Composite threshold or grounding check not met."

        abstained = bool(
            resp.refused
            or getattr(resp, "clarification_requested", False)
            or getattr(resp, "abstention_decision", "answer") not in {"", "answer"}
            or (case.category == "missing_info" and refusal_score >= 1.0)
        )

        inspectable_evidence = [
            {
                "chunk_id": ch.chunk_id,
                "filename": ch.filename,
                "section": ch.section,
                "page_or_row": ch.page_or_row,
                "score": ch.score,
                "vector_score": ch.vector_score,
                "lexical_score": ch.lexical_score,
                "bm25_score": getattr(ch, "bm25_score", 0.0),
                "rrf_score": getattr(ch, "rrf_score", 0.0),
                "dense_rank": getattr(ch, "dense_rank", None),
                "bm25_rank": getattr(ch, "bm25_rank", None),
                "exact_match": getattr(ch, "exact_match", False),
                "relevance": getattr(ch, "relevance", "validated"),
                "matched_terms": getattr(ch, "matched_terms", []),
                "excerpt": ch.text[:280],
            }
            for ch in resp.retrieved_chunks
        ]

        return TestEvaluationResult(
            test_id=case.test_id,
            category=case.category,
            question=case.question,
            agent_answer=resp.answer,
            passed=passed,
            composite_score=composite,
            answer_correctness=round(answer_correctness, 4),
            grounding_score=round(grounding_score, 4),
            citation_score=round(citation_score, 4),
            refusal_score=round(refusal_score, 4),
            retrieval_score=round(retrieval_score, 4),
            retrieved_sources=retrieved_sources,
            cited_sources=cited_sources,
            tools_used=[t.tool_name for t in resp.tool_calls if t.ok],
            refused=resp.refused,
            failure_category=failure_cat,
            failure_reason=failure_reason,
            judge_mode=judge_mode,
            retrieved_ranked_sources=ranked_sources,
            citation_precision=citation_precision,
            citation_completeness=citation_completeness,
            recall_at_k=recall_at_k,
            reciprocal_rank=reciprocal_rank,
            ndcg_at_k=ndcg_at_k,
            unsupported_claims=unsupported_claims,
            unsupported_claim_rate=round(unsupported_claim_rate, 4),
            expected_abstain=expected_abstain,
            abstained=abstained,
            abstention_decision=getattr(resp, "abstention_decision", ""),
            evidence_coverage=getattr(resp, "evidence_coverage", None),
            latency_ms=getattr(resp, "latency_ms", None),
            token_usage=getattr(resp, "token_usage", {}) or {},
            evidence=inspectable_evidence,
            judge_checks=judge_checks,
        )

    @staticmethod
    def _verify_grounding_and_claims(
        answer: str,
        evidence_blob: str,
        refused: bool,
        category: str,
    ) -> tuple[float, list[str], float]:
        """Deterministically verify numeric claims, codes, and content tokens against retrieved evidence."""
        # Strip [Source: ...] citation tags before checking numeric tokens so numbers in filenames (e.g. v2) don't count as claims
        clean_ans = re.sub(r"\[Source:[^\]]+\]", "", answer)
        nums = re.findall(r"\b\d+(?:,\d{3})*(?:\.\d+)?\b", clean_ans)
        codes = re.findall(r"\b[A-Z]{2,8}-\d{1,6}(?:-[A-Z0-9]+)?\b", clean_ans)

        if refused or category in {"out_of_scope", "missing_info"}:
            ungrounded = [
                n for n in nums
                if n.replace(",", "") not in evidence_blob.replace(",", "") and n not in {"1", "2", "3", "2035", "99999"}
            ]
            score = 1.0 if not ungrounded else max(0.3, 1.0 - 0.25 * len(ungrounded))
            rate = len(ungrounded) / max(1, len(nums)) if ungrounded else 0.0
            return round(score, 4), ungrounded, round(rate, 4)

        if not evidence_blob.strip():
            return 0.2, ["no_retrieved_evidence"], 1.0

        ev_norm = evidence_blob.replace(",", "")
        unsupported: list[str] = []
        total_claims = 0

        for n in nums:
            total_claims += 1
            if n not in evidence_blob and n.replace(",", "") not in ev_norm:
                unsupported.append(f"number:{n}")

        for c in codes:
            total_claims += 1
            if c.lower() not in evidence_blob:
                unsupported.append(f"code:{c}")

        num_ratio = 1.0 - (len(unsupported) / max(1, total_claims)) if total_claims > 0 else 1.0

        skip_words = {
            "source", "based", "uploaded", "documents", "clarify", "specific", "policy",
            "question", "could", "apply", "multiple", "documented", "areas", "which",
            "scenario", "check", "partial", "evidence", "specify", "details", "contradiction",
            "precedence", "conflicting", "values", "detected", "between", "supersedes",
        }
        ans_words = {
            w for w in re.findall(r"[a-z]{5,}", clean_ans.lower())
            if w not in skip_words
        }
        if ans_words:
            ev_hits = sum(1 for w in ans_words if w in evidence_blob)
            lex_ratio = min(1.0, ev_hits / max(1, len(ans_words) * 0.7))
            if lex_ratio < 0.5:
                unmatched_w = sorted(w for w in ans_words if w not in evidence_blob)[:3]
                unsupported.extend(f"term:{w}" for w in unmatched_w)
                total_claims += len(unmatched_w)
        else:
            lex_ratio = 1.0

        claim_rate = len(unsupported) / max(1, total_claims) if total_claims > 0 else 0.0
        grounding_score = round(0.55 * num_ratio + 0.45 * lex_ratio, 4)
        return grounding_score, unsupported, round(claim_rate, 4)

    @staticmethod
    def _compute_grounding_score(answer: str, evidence_blob: str, refused: bool, category: str) -> float:
        score, _, _ = AutomatedJudge._verify_grounding_and_claims(answer, evidence_blob, refused, category)
        return score

    @staticmethod
    def _optional_llm_judge(judge_client: Any, case: EvalTestCase, answer: str, evidence_blob: str) -> float | None:
        prompt_tpl = _load_prompt("judge_prompt.txt")
        res = judge_client.chat_completion(
            messages=[
                {"role": "system", "content": prompt_tpl},
                {
                    "role": "user",
                    "content": (
                        f"Question: {case.question}\n"
                        f"Expected facts: {case.expected_answer_facts}\n"
                        f"Evidence excerpt: {evidence_blob[:1500]}\n"
                        f"Agent answer: {answer}\n"
                        'Return JSON: {"answer_correctness": 0.0}'
                    ),
                },
            ],
            expect_json=True,
            max_tokens=200,
        )
        if res.ok and isinstance(res.parsed_json, dict) and "answer_correctness" in res.parsed_json:
            try:
                return max(0.0, min(1.0, float(res.parsed_json["answer_correctness"])))
            except (TypeError, ValueError):
                return None
        return None


def run_judge_calibration(calibration_file: Path | None = None) -> dict[str, Any]:
    """
    Validate AutomatedJudge against the manually reviewed gold calibration dataset
    to verify deterministic accuracy on hallucinations, false refusals, citation mismatches, and verbosity bias.
    """
    path = calibration_file or (get_settings().demo_data_dir / "judge_calibration_dataset.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    judge = AutomatedJudge()

    class _DisabledClient:
        is_configured = False

    dummy_client = _DisabledClient()
    records: list[dict[str, Any]] = []
    agreements = 0

    for item in raw["calibration_cases"]:
        case = EvalTestCase.model_validate(item["test_case"])
        chunks = [RetrievedChunk.model_validate(ch) for ch in item.get("retrieved_chunks", [])]
        resp = ChatResponse(
            run_id="calibration",
            agent_name="CalibrationProbe",
            answer=item["agent_answer"],
            citations=item.get("citations", []),
            retrieved_chunks=chunks,
            refused=bool(item.get("refused", False)),
            clarification_requested=bool(item.get("clarification_requested", False)),
            abstention_decision=item.get("abstention_decision", ""),
        )
        res = judge._score_single_case(case, resp, dummy_client, "deterministic_hybrid")
        expected_pass = bool(item["human_label"]["passed"])
        expected_fc = item["human_label"].get("failure_category")
        matched = (res.passed == expected_pass) and (res.failure_category == expected_fc)
        if matched:
            agreements += 1
        records.append({
            "calibration_id": item["calibration_id"],
            "scenario": item["scenario"],
            "expected_passed": expected_pass,
            "actual_passed": res.passed,
            "expected_failure_category": expected_fc,
            "actual_failure_category": res.failure_category,
            "composite_score": res.composite_score,
            "grounding_score": res.grounding_score,
            "unsupported_claim_rate": res.unsupported_claim_rate,
            "matched_human_judgment": matched,
        })

    total = len(records)
    return {
        "dataset_version": raw.get("version", "1.0"),
        "total_cases": total,
        "agreements": agreements,
        "agreement_rate": round(agreements / max(1, total), 4),
        "cases": records,
    }
