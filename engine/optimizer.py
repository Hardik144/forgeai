"""Module 6: Critic-Optimizer Loop (strictly capped at 3 iterations)."""

from __future__ import annotations

import copy
from collections import Counter
from pathlib import Path
from typing import Any

from backend.core.config import get_settings
from backend.core.logging_config import get_logger
from backend.models.schemas import (
    AgentDefinition,
    EvalDataset,
    EvaluationScorecard,
    OptimizationHistory,
    OptimizationIterationLog,
    ProcessedDocument,
)
from engine.chat_runner import GenericChatRunner
from engine.document_processor import chunk_documents
from engine.judge import AutomatedJudge, compute_dataset_hash
from engine.regression import compare_scorecards
from engine.retrieval import HybridRetriever

logger = get_logger("forgeai.optimizer")


class CriticOptimizer:
    """
    Executes evaluation -> failure diagnosis -> targeted mutation -> re-evaluation
    for at most 3 iterations, never regenerating the whole agent unnecessarily.
    """

    def __init__(self, max_iterations: int | None = None, acceptance_threshold: float | None = None) -> None:
        settings = get_settings()
        raw_max = max_iterations if max_iterations is not None else settings.max_optimization_iterations
        self.max_iterations = max(1, min(3, int(raw_max)))
        self.acceptance_threshold = (
            acceptance_threshold if acceptance_threshold is not None else settings.acceptance_score_threshold
        )
        self.judge = AutomatedJudge()

    def optimize(
        self,
        run_dir: Path,
        initial_agent: AgentDefinition,
        dataset: EvalDataset,
        docs: list[ProcessedDocument],
        retriever: HybridRetriever,
    ) -> tuple[AgentDefinition, OptimizationHistory]:
        run_path = Path(run_dir)
        current_agent = initial_agent.model_copy(deep=True)
        current_agent.version = 0

        # Save initial agent snapshot
        (run_path / "agent_definition_iter_0.json").write_text(
            current_agent.model_dump_json(indent=2), encoding="utf-8"
        )

        # Iteration 0 baseline evaluation
        runner = GenericChatRunner(run_dir=run_path, agent_def=current_agent, retriever=retriever)
        scorecard_0 = self.judge.evaluate(runner, dataset, iteration=0)
        (run_path / "eval_results_iter_0.json").write_text(
            scorecard_0.model_dump_json(indent=2), encoding="utf-8"
        )

        scorecards: list[EvaluationScorecard] = [scorecard_0]
        logs: list[OptimizationIterationLog] = []
        best_agent = current_agent.model_copy(deep=True)
        best_score = scorecard_0.overall_score
        best_iteration = 0
        stopped_reason = ""

        prev_scorecard = scorecard_0
        applied_strategies: set[str] = set()

        for iteration in range(1, self.max_iterations + 1):
            if prev_scorecard.overall_score >= self.acceptance_threshold and prev_scorecard.failed_tests == 0:
                stopped_reason = (
                    f"Acceptance threshold ({self.acceptance_threshold:.2f}) achieved with 0 failed tests "
                    f"at iteration {iteration - 1}."
                )
                break

            failed_results = [r for r in prev_scorecard.results if not r.passed]
            if not failed_results:
                stopped_reason = f"All {prev_scorecard.total_tests} evaluation tests passed at iteration {iteration - 1}."
                break

            dominant_cat, failed_ids, root_cause = self._diagnose(failed_results)
            candidate_agent = current_agent.model_copy(deep=True)
            candidate_agent.version = iteration

            cfg_before, cfg_after, change_made, reason, needs_reindex, strategy_key = self._apply_targeted_fix(
                candidate_agent,
                dominant_cat,
                failed_results,
                applied_strategies,
            )

            if strategy_key is None:
                stopped_reason = f"No additional targeted mutations remaining after iteration {iteration - 1}."
                break
            applied_strategies.add(strategy_key)

            if needs_reindex:
                new_chunks = chunk_documents(
                    docs,
                    chunk_size=candidate_agent.retrieval_config.chunk_size,
                    chunk_overlap=candidate_agent.retrieval_config.chunk_overlap,
                )
                retriever.rebuild_index(new_chunks)

            candidate_runner = GenericChatRunner(run_dir=run_path, agent_def=candidate_agent, retriever=retriever)
            new_scorecard = self.judge.evaluate(candidate_runner, dataset, iteration=iteration)

            (run_path / f"agent_definition_iter_{iteration}.json").write_text(
                candidate_agent.model_dump_json(indent=2), encoding="utf-8"
            )
            (run_path / f"eval_results_iter_{iteration}.json").write_text(
                new_scorecard.model_dump_json(indent=2), encoding="utf-8"
            )

            score_delta = round(new_scorecard.overall_score - prev_scorecard.overall_score, 4)
            reg_report = compare_scorecards(
                baseline=prev_scorecard,
                candidate=new_scorecard,
                baseline_config=cfg_before,
                candidate_config=cfg_after,
            )
            kept = not reg_report["has_blocking_regression"]

            logs.append(
                OptimizationIterationLog(
                    iteration=iteration,
                    failure_category=dominant_cat,
                    failed_test_ids=failed_ids,
                    root_cause=root_cause,
                    configuration_before=cfg_before,
                    configuration_after=cfg_after,
                    change_made=change_made,
                    reason=reason,
                    previous_score=prev_scorecard.overall_score,
                    new_score=new_scorecard.overall_score,
                    score_delta=score_delta,
                    kept_change=kept,
                    regression=reg_report,
                )
            )
            scorecards.append(new_scorecard)

            if new_scorecard.overall_score > best_score:
                best_score = new_scorecard.overall_score
                best_iteration = iteration
                best_agent = candidate_agent.model_copy(deep=True)

            if kept:
                current_agent = candidate_agent
                prev_scorecard = new_scorecard
            else:
                # Honest regression handling: keep best index/agent active while logging the failed mutation
                logger.warning(
                    "Iteration %d score decreased (%.4f -> %.4f); reverting active config to best iteration %d.",
                    iteration,
                    prev_scorecard.overall_score,
                    new_scorecard.overall_score,
                    best_iteration,
                )
                if needs_reindex:
                    rebuilt = chunk_documents(
                        docs,
                        chunk_size=current_agent.retrieval_config.chunk_size,
                        chunk_overlap=current_agent.retrieval_config.chunk_overlap,
                    )
                    retriever.rebuild_index(rebuilt)
                prev_scorecard = new_scorecard

            if new_scorecard.overall_score >= self.acceptance_threshold and new_scorecard.failed_tests == 0:
                stopped_reason = (
                    f"Acceptance threshold ({self.acceptance_threshold:.2f}) reached at iteration {iteration}."
                )
                break

        if not stopped_reason:
            stopped_reason = f"Completed maximum allowed optimization iterations ({len(logs)}/{self.max_iterations})."

        # Ensure persisted agent_definition.json and Chroma index reflect best_agent
        if best_agent.retrieval_config.chunk_size != current_agent.retrieval_config.chunk_size:
            best_chunks = chunk_documents(
                docs,
                chunk_size=best_agent.retrieval_config.chunk_size,
                chunk_overlap=best_agent.retrieval_config.chunk_overlap,
            )
            retriever.rebuild_index(best_chunks)

        (run_path / "agent_definition.json").write_text(
            best_agent.model_dump_json(indent=2), encoding="utf-8"
        )

        history = OptimizationHistory(
            run_id=initial_agent.run_id,
            max_iterations=self.max_iterations,
            acceptance_threshold=self.acceptance_threshold,
            dataset_hash=compute_dataset_hash(dataset),
            iterations_executed=len(logs),
            stopped_reason=stopped_reason,
            initial_score=scorecard_0.overall_score,
            final_score=scorecards[-1].overall_score,
            best_iteration=best_iteration,
            best_score=best_score,
            scorecards=scorecards,
            logs=logs,
        )
        (run_path / "optimization_log.json").write_text(
            history.model_dump_json(indent=2), encoding="utf-8"
        )
        best_sc = scorecards[min(best_iteration, len(scorecards) - 1)]
        final_reg = compare_scorecards(
            baseline=scorecard_0,
            candidate=best_sc,
            baseline_config=initial_agent.retrieval_config.model_dump(),
            candidate_config=best_agent.retrieval_config.model_dump(),
        )
        (run_path / "regression_report.json").write_text(
            __import__("json").dumps(final_reg, indent=2), encoding="utf-8"
        )
        return best_agent, history

    @staticmethod
    def _diagnose(failed_results: list[Any]) -> tuple[str, list[str], str]:
        counts = Counter(r.failure_category or "prompt_defect" for r in failed_results)
        dominant = counts.most_common(1)[0][0]
        failed_ids = [r.test_id for r in failed_results if (r.failure_category or "prompt_defect") == dominant]
        sample_reasons = "; ".join(
            dict.fromkeys(r.failure_reason for r in failed_results if r.failure_reason)
        )[:260]
        root_cause = f"{len(failed_ids)} test(s) failed under '{dominant}': {sample_reasons or 'threshold not met'}."
        return dominant, failed_ids, root_cause

    @staticmethod
    def _apply_targeted_fix(
        agent: AgentDefinition,
        dominant_cat: str,
        failed_results: list[Any],
        applied: set[str],
    ) -> tuple[dict[str, Any], dict[str, Any], str, str, bool, str | None]:
        """Apply one targeted configuration or prompt adjustment without rebuilding the full agent."""
        # Try targeted fix for dominant category, or fallback to next applicable strategy
        if dominant_cat == "retrieval_miss" and "retrieval_expand" not in applied:
            before = agent.retrieval_config.model_dump()
            agent.retrieval_config.top_k = min(10, agent.retrieval_config.top_k + 3)
            agent.retrieval_config.similarity_threshold = round(max(0.05, agent.retrieval_config.similarity_threshold - 0.04), 3)
            agent.retrieval_config.hybrid_lexical_weight = round(min(0.75, agent.retrieval_config.hybrid_lexical_weight + 0.08), 3)
            after = agent.retrieval_config.model_dump()
            return (
                before,
                after,
                f"Increased top_k {before['top_k']}->{after['top_k']}, lowered similarity_threshold {before['similarity_threshold']}->{after['similarity_threshold']}, boosted lexical weight.",
                "Expand candidate pool so multi-document and exact-code chunks are not dropped prematurely.",
                False,
                "retrieval_expand",
            )

        if dominant_cat == "retrieval_miss" and "retrieval_rechunk" not in applied:
            before = agent.retrieval_config.model_dump()
            agent.retrieval_config.chunk_size = max(340, agent.retrieval_config.chunk_size - 120)
            agent.retrieval_config.chunk_overlap = min(150, agent.retrieval_config.chunk_overlap + 40)
            after = agent.retrieval_config.model_dump()
            return (
                before,
                after,
                f"Adjusted chunk_size {before['chunk_size']}->{after['chunk_size']} and chunk_overlap {before['chunk_overlap']}->{after['chunk_overlap']} with index rebuild.",
                "Finer chunk granularity improves precision for dense policy clauses and CSV rows.",
                True,
                "retrieval_rechunk",
            )

        if dominant_cat == "hallucination" and "hallucination_guard" not in applied:
            before = {"refusal_policy": agent.refusal_policy, "similarity_threshold": agent.retrieval_config.similarity_threshold}
            agent.retrieval_config.similarity_threshold = round(min(0.25, agent.retrieval_config.similarity_threshold + 0.03), 3)
            agent.refusal_policy += " Never answer ungrounded attributes; explicitly report missing details."
            agent.system_prompt += (
                "\n\nOPTIMIZATION ADDENDUM (GROUNDING): If any requested code, date, or attribute is absent from "
                "retrieved evidence, refuse or explicitly state 'not specified in the provided documents'."
            )
            after = {"refusal_policy": agent.refusal_policy, "similarity_threshold": agent.retrieval_config.similarity_threshold}
            return (
                before,
                after,
                "Tightened refusal/missing-info boundary and raised similarity_threshold.",
                "Eliminate speculative responses on unsupported or missing-information queries.",
                False,
                "hallucination_guard",
            )

        if dominant_cat == "wrong_refusal" and "relax_refusal" not in applied:
            before = {"restricted_topics_count": len(agent.restricted_topics), "allowed_topics_count": len(agent.allowed_topics)}
            # Remove overly generic terms from restricted topics that collide with allowed topics
            allowed_words = set(" ".join(agent.allowed_topics).lower().split())
            agent.restricted_topics = [
                t for t in agent.restricted_topics
                if not (len(t.split()) <= 2 and t.lower() in allowed_words)
            ]
            agent.system_prompt += (
                "\n\nOPTIMIZATION ADDENDUM (SCOPE CLARITY): Only refuse topics explicitly lacking corpus support; "
                "answer ambiguous in-scope queries by clarifying documented options instead of refusing."
            )
            after = {"restricted_topics_count": len(agent.restricted_topics), "allowed_topics_count": len(agent.allowed_topics)}
            return (
                before,
                after,
                "Narrowed restricted_topics collisions and clarified ambiguous-query handling.",
                "Prevent false refusals on legitimate in-scope or ambiguous questions.",
                False,
                "relax_refusal",
            )

        if "prompt_citation_synthesis" not in applied:
            before = {
                "include_citations": agent.output_contract.include_citations,
                "top_k": agent.retrieval_config.top_k,
            }
            agent.output_contract.include_citations = True
            agent.retrieval_config.top_k = min(10, agent.retrieval_config.top_k + 2)
            agent.system_prompt += (
                "\n\nOPTIMIZATION ADDENDUM (SYNTHESIS & CITATIONS): Always synthesize evidence across every "
                "retrieved source file, cite each file as `[Source: <filename>]`, and ask a clarifying question when ambiguous."
            )
            after = {
                "include_citations": agent.output_contract.include_citations,
                "top_k": agent.retrieval_config.top_k,
            }
            return (
                before,
                after,
                f"Enforced multi-document citation synthesis in system_prompt and bumped top_k {before['top_k']}->{after['top_k']}.",
                "Improve fact coverage, multi-document attribution, and citation consistency.",
                False,
                "prompt_citation_synthesis",
            )

        if "retrieval_rechunk" not in applied:
            before = agent.retrieval_config.model_dump()
            agent.retrieval_config.chunk_size = max(340, agent.retrieval_config.chunk_size - 100)
            agent.retrieval_config.chunk_overlap = min(150, agent.retrieval_config.chunk_overlap + 30)
            after = agent.retrieval_config.model_dump()
            return (
                before,
                after,
                f"Re-chunked corpus ({before['chunk_size']}->{after['chunk_size']}) to surface isolated factual clauses.",
                "Secondary retrieval refinement for remaining missed facts.",
                True,
                "retrieval_rechunk",
            )

        return {}, {}, "", "", False, None
