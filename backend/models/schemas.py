"""Pydantic v2 schemas for every artifact and API payload in ForgeAI."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


GroundabilityStatus = Literal["supported", "partially_supported", "unsupported"]
EvalCategory = Literal["answerable", "out_of_scope", "ambiguous", "multi_document", "missing_info"]
FailureCategory = Literal["retrieval_miss", "prompt_defect", "hallucination", "wrong_refusal"]


class DocumentMetadata(BaseModel):
    doc_id: str
    filename: str
    extension: str
    mime_type: str
    size_bytes: int
    page_count: int = 1
    row_count: int = 0
    columns: list[str] = Field(default_factory=list)
    headings: list[str] = Field(default_factory=list)
    key_topics: list[str] = Field(default_factory=list)
    is_synthetic: bool = False
    injection_warnings: list[str] = Field(default_factory=list)
    char_count: int = 0
    chunk_count: int = 0


class DocumentChunk(BaseModel):
    chunk_id: str
    doc_id: str
    filename: str
    section: str = "General"
    page_or_row: str = "1"
    text: str
    token_count: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProcessedDocument(BaseModel):
    metadata: DocumentMetadata
    raw_text: str
    factual_sentences: list[str] = Field(default_factory=list)
    structured_records: list[dict[str, Any]] = Field(default_factory=list)


class ClarificationQuestion(BaseModel):
    question_id: str
    question: str
    rationale: str
    target_field: str
    suggested_options: list[str] = Field(default_factory=list)


class ClarificationAnswer(BaseModel):
    question_id: str
    answer: str


class ClarificationEntry(BaseModel):
    question_id: str
    question: str
    answer: str
    rationale: str = ""


class DocumentInventoryItem(BaseModel):
    filename: str
    doc_type: str
    summary: str
    key_topics: list[str] = Field(default_factory=list)
    columns: list[str] = Field(default_factory=list)
    row_count: int = 0
    page_count: int = 1


class RequirementsSpec(BaseModel):
    run_id: str
    created_at: str = Field(default_factory=utc_now_iso)
    original_brief: str
    business_objective: str
    domain: str
    scope: str
    audience: str
    tone: str
    must_answer_topics: list[str] = Field(default_factory=list)
    must_refuse_topics: list[str] = Field(default_factory=list)
    document_inventory: list[DocumentInventoryItem] = Field(default_factory=list)
    unsupported_requirements: list[str] = Field(default_factory=list)
    tool_requirements: list[str] = Field(default_factory=list)
    clarification_history: list[ClarificationEntry] = Field(default_factory=list)
    execution_mode: str = "deterministic_fallback"
    fallback_reason: str = ""


class RequirementGroundabilityItem(BaseModel):
    requirement: str
    status: GroundabilityStatus
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_documents: list[str] = Field(default_factory=list)
    evidence_snippets: list[str] = Field(default_factory=list)
    gaps: str = ""


class DocumentCoverageItem(BaseModel):
    filename: str
    chunk_count: int
    topics_covered: list[str] = Field(default_factory=list)
    supported_requirements_count: int = 0


class GroundabilityReport(BaseModel):
    run_id: str
    created_at: str = Field(default_factory=utc_now_iso)
    overall_groundability_score: float = Field(ge=0.0, le=1.0)
    supported_count: int = 0
    partially_supported_count: int = 0
    unsupported_count: int = 0
    items: list[RequirementGroundabilityItem] = Field(default_factory=list)
    document_coverage: list[DocumentCoverageItem] = Field(default_factory=list)
    unsupported_topics: list[str] = Field(default_factory=list)
    limitations_summary: str = ""


RetrievalPipeline = Literal["legacy_hybrid", "two_stage_rrf"]


class RetrievalConfig(BaseModel):
    chunk_size: int = 550
    chunk_overlap: int = 100
    top_k: int = 4
    similarity_threshold: float = 0.12
    hybrid_lexical_weight: float = 0.55
    # Two-stage retrieval (dense + BM25 + exact-ID channels fused with RRF, then evidence validation).
    pipeline: RetrievalPipeline = "two_stage_rrf"
    rrf_k: int = 60
    # Calibrated abstention thresholds on IDF-weighted evidence coverage of salient query terms.
    answer_coverage_threshold: float = 0.5
    min_evidence_coverage: float = 0.25


class OutputContract(BaseModel):
    format_style: str = "structured_concise_markdown"
    include_citations: bool = True
    citation_format: str = "[Source: <filename>]"
    refusal_format: str = "Explicitly state what is outside documented scope or missing, without guessing."
    ambiguity_handling: str = "Ask a focused clarifying question and list documented interpretations."
    max_response_words: int = 350


class AgentDefinition(BaseModel):
    run_id: str
    version: int = 0
    created_at: str = Field(default_factory=utc_now_iso)
    agent_name: str
    description: str
    domain: str
    system_prompt: str
    audience: str
    tone: str
    allowed_topics: list[str] = Field(default_factory=list)
    restricted_topics: list[str] = Field(default_factory=list)
    known_limitations: list[str] = Field(default_factory=list)
    refusal_policy: str
    retrieval_config: RetrievalConfig = Field(default_factory=RetrievalConfig)
    selected_tools: list[str] = Field(default_factory=list)
    tool_selection_rationale: dict[str, str] = Field(default_factory=dict)
    output_contract: OutputContract = Field(default_factory=OutputContract)
    citation_requirements: str
    grounding_instructions: str
    execution_mode: str = "deterministic_fallback"
    fallback_reason: str = ""


class EvalTestCase(BaseModel):
    test_id: str
    question: str
    category: EvalCategory
    expected_answer_facts: list[str] = Field(default_factory=list)
    expected_source_documents: list[str] = Field(default_factory=list)
    expected_behavior: str
    evaluation_criteria: str


class EvalDataset(BaseModel):
    run_id: str
    created_at: str = Field(default_factory=utc_now_iso)
    total_cases: int
    category_counts: dict[str, int] = Field(default_factory=dict)
    generation_method: str
    execution_mode: str = "deterministic_fallback"
    fallback_reason: str = ""
    cases: list[EvalTestCase] = Field(default_factory=list)


class RetrievedChunk(BaseModel):
    chunk_id: str
    filename: str
    section: str
    page_or_row: str
    text: str
    score: float
    vector_score: float = 0.0
    lexical_score: float = 0.0
    # Two-stage retrieval provenance (populated by the two_stage_rrf pipeline)
    dense_rank: int | None = None
    bm25_rank: int | None = None
    bm25_score: float = 0.0
    rrf_score: float = 0.0
    exact_match: bool = False
    relevance: str = "unvalidated"
    matched_terms: list[str] = Field(default_factory=list)
    doc_metadata: dict[str, Any] = Field(default_factory=dict)


class ToolCallTrace(BaseModel):
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    ok: bool = True
    summary: str = ""
    error: str = ""


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    run_id: str
    agent_name: str
    answer: str
    citations: list[str] = Field(default_factory=list)
    retrieved_chunks: list[RetrievedChunk] = Field(default_factory=list)
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)
    refused: bool = False
    clarification_requested: bool = False
    injection_detected: bool = False
    execution_mode: str = "deterministic_fallback"
    fallback_reason: str = ""
    # Evidence gating + telemetry
    abstention_decision: str = ""
    evidence_coverage: float | None = None
    retrieval_diagnostics: dict[str, Any] | None = None
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    latency_ms: float | None = None
    token_usage: dict[str, Any] = Field(default_factory=dict)
    model: str = ""


class TestEvaluationResult(BaseModel):
    test_id: str
    category: EvalCategory
    question: str
    agent_answer: str
    passed: bool
    composite_score: float = Field(ge=0.0, le=1.0)
    answer_correctness: float = Field(ge=0.0, le=1.0)
    grounding_score: float = Field(ge=0.0, le=1.0)
    citation_score: float = Field(ge=0.0, le=1.0)
    refusal_score: float = Field(ge=0.0, le=1.0)
    retrieval_score: float = Field(ge=0.0, le=1.0)
    retrieved_sources: list[str] = Field(default_factory=list)
    cited_sources: list[str] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)
    refused: bool = False
    failure_category: FailureCategory | None = None
    failure_reason: str = ""
    judge_mode: str = "deterministic_hybrid"
    # Extended, inspectable judge evidence
    retrieved_ranked_sources: list[str] = Field(default_factory=list)
    citation_precision: float | None = None
    citation_completeness: float | None = None
    recall_at_k: float | None = None
    reciprocal_rank: float | None = None
    ndcg_at_k: float | None = None
    unsupported_claims: list[str] = Field(default_factory=list)
    unsupported_claim_rate: float = 0.0
    expected_abstain: bool = False
    abstained: bool = False
    abstention_decision: str = ""
    evidence_coverage: float | None = None
    latency_ms: float | None = None
    token_usage: dict[str, Any] = Field(default_factory=dict)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    judge_checks: list[str] = Field(default_factory=list)


class EvaluationScorecard(BaseModel):
    run_id: str
    iteration: int
    evaluated_at: str = Field(default_factory=utc_now_iso)
    total_tests: int
    passed_tests: int
    failed_tests: int
    accuracy: float = Field(ge=0.0, le=1.0)
    grounding_score: float = Field(ge=0.0, le=1.0)
    refusal_score: float = Field(ge=0.0, le=1.0)
    citation_score: float = Field(ge=0.0, le=1.0)
    retrieval_score: float = Field(ge=0.0, le=1.0)
    overall_score: float = Field(ge=0.0, le=1.0)
    failure_distribution: dict[str, int] = Field(default_factory=dict)
    category_pass_rates: dict[str, float] = Field(default_factory=dict)
    bias_mitigations_applied: list[str] = Field(default_factory=list)
    judge_execution_mode: str = "deterministic_hybrid"
    dataset_hash: str = ""
    metrics: dict[str, Any] = Field(default_factory=dict)
    results: list[TestEvaluationResult] = Field(default_factory=list)


class OptimizationIterationLog(BaseModel):
    iteration: int
    failure_category: str
    failed_test_ids: list[str] = Field(default_factory=list)
    root_cause: str
    configuration_before: dict[str, Any] = Field(default_factory=dict)
    configuration_after: dict[str, Any] = Field(default_factory=dict)
    change_made: str
    reason: str
    previous_score: float
    new_score: float
    score_delta: float
    kept_change: bool = True
    regression: dict[str, Any] = Field(default_factory=dict)


class OptimizationHistory(BaseModel):
    run_id: str
    max_iterations: int = 3
    acceptance_threshold: float = 0.85
    dataset_hash: str = ""
    iterations_executed: int = 0
    stopped_reason: str = ""
    initial_score: float = 0.0
    final_score: float = 0.0
    best_iteration: int = 0
    best_score: float = 0.0
    scorecards: list[EvaluationScorecard] = Field(default_factory=list)
    logs: list[OptimizationIterationLog] = Field(default_factory=list)


class FinalReport(BaseModel):
    run_id: str
    generated_at: str = Field(default_factory=utc_now_iso)
    original_brief: str
    execution_mode_summary: str
    requirements: RequirementsSpec
    groundability_report: GroundabilityReport
    agent_definition: AgentDefinition
    initial_scorecard: EvaluationScorecard
    final_scorecard: EvaluationScorecard
    optimization_history: OptimizationHistory
    passed_cases_summary: list[dict[str, Any]] = Field(default_factory=list)
    failed_cases_summary: list[dict[str, Any]] = Field(default_factory=list)
    remaining_limitations: list[str] = Field(default_factory=list)
    readiness_status: str
    final_recommendation: str
