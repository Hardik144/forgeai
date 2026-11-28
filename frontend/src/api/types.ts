export interface ProviderTelemetry {
  last_successful_request: string | null;
  last_error: string | null;
  last_latency_ms: number | null;
  last_usage: Record<string, unknown>;
  cumulative_usage?: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
  };
  last_call_succeeded?: boolean | null;
  total_requests: number;
  total_llm_success: number;
  total_fallback_calls: number;
}

export interface ProviderStatus {
  configured_provider: string;
  configured_model: string;
  model_identifier?: string;
  active_provider: string;
  execution_mode: 'live_llm' | 'deterministic_fallback' | string;
  actual_llm_execution: boolean;
  fallback_reason: string;
  judge_llm_configured: boolean;
  judge_provider?: string;
  judge_model: string;
  embedding_backend: string;
  max_optimization_iterations: number;
  acceptance_score_threshold: number;
  telemetry: ProviderTelemetry;
  connection_check?: {
    reachable: boolean;
    configured_provider?: string;
    active_provider: string;
    execution_mode: string;
    model?: string;
    latency_ms?: number | null;
    usage?: Record<string, unknown>;
    detail: string;
  } | null;
  judge_connection_check?: {
    reachable: boolean;
    active_provider: string;
    execution_mode: string;
    model?: string;
    latency_ms?: number | null;
    detail: string;
  } | null;
}

export interface ProjectSummary {
  id: string;
  name: string;
  business_brief: string;
  domain: string;
  description: string;
  document_count: number;
  latest_run_id: string | null;
  latest_run_status: string;
  agent_status: 'ready' | 'not_generated' | string;
  latest_agent_name: string | null;
  latest_score: number | null;
  readiness_status: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentItem {
  id: string;
  project_id: string;
  filename: string;
  extension: string;
  mime_type: string;
  size_bytes: number;
  page_count: number;
  row_count: number;
  chunk_count: number;
  status: string;
  indexing_status: string;
  error_message: string;
  is_synthetic: boolean;
  injection_warnings: string[];
  key_topics: string[];
  columns: string[];
  headings: string[];
  created_at: string;
}

export interface DocumentPreview {
  id: string;
  project_id: string;
  filename: string;
  mime_type: string;
  page_count: number;
  row_count: number;
  chunk_count: number;
  total_chars: number;
  preview: string;
  truncated: boolean;
  metadata: Record<string, unknown>;
}

export interface FactoryRunSummary {
  id: string;
  project_id: string;
  status: 'queued' | 'running' | 'completed' | 'failed' | string;
  current_stage: string;
  execution_mode: string;
  configured_provider: string;
  active_provider: string;
  agent_name: string | null;
  agent_version: number | null;
  selected_tools: string[];
  initial_score: number | null;
  best_score: number | null;
  best_iteration: number;
  iterations_executed: number;
  eval_total: number;
  eval_passed: number;
  eval_failed: number;
  readiness_status: string;
  error_message: string;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  events?: RunEventItem[];
}

export interface RunEventItem {
  id: number;
  run_id: string;
  project_id: string;
  stage: string;
  level: string;
  message: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface ProjectDetail extends ProjectSummary {
  documents: DocumentItem[];
  runs: FactoryRunSummary[];
  recent_events: RunEventItem[];
  has_requirements: boolean;
}

export interface ClarificationQuestion {
  question_id: string;
  question: string;
  rationale: string;
  target_field: string;
  suggested_options: string[];
}

export interface ClarificationEntry {
  question_id: string;
  question: string;
  answer: string;
  rationale: string;
}

export interface DocumentInventoryItem {
  filename: string;
  doc_type: string;
  summary: string;
  key_topics: string[];
  columns: string[];
  row_count: number;
  page_count: number;
}

export interface RequirementsSpec {
  run_id: string;
  created_at: string;
  original_brief: string;
  business_objective: string;
  domain: string;
  scope: string;
  audience: string;
  tone: string;
  must_answer_topics: string[];
  must_refuse_topics: string[];
  document_inventory: DocumentInventoryItem[];
  unsupported_requirements: string[];
  tool_requirements: string[];
  clarification_history: ClarificationEntry[];
  execution_mode: string;
  fallback_reason: string;
}

export interface GroundabilityItem {
  requirement: string;
  status: 'supported' | 'partially_supported' | 'unsupported';
  confidence: number;
  supporting_documents: string[];
  evidence_snippets: string[];
  gaps: string;
}

export interface GroundabilityReport {
  run_id: string;
  created_at: string;
  overall_groundability_score: number;
  supported_count: number;
  partially_supported_count: number;
  unsupported_count: number;
  items: GroundabilityItem[];
  document_coverage: Array<{
    filename: string;
    chunk_count: number;
    topics_covered: string[];
    supported_requirements_count: number;
  }>;
  unsupported_topics: string[];
  limitations_summary: string;
}

export interface RequirementsState {
  project_id: string;
  business_brief: string;
  questions: ClarificationQuestion[];
  answers: Array<{ question_id: string; answer: string }>;
  requirements: RequirementsSpec | null;
  groundability_report: GroundabilityReport | null;
}

export interface RetrievalConfig {
  chunk_size: number;
  chunk_overlap: number;
  top_k: number;
  similarity_threshold: number;
  hybrid_lexical_weight: number;
}

export interface OutputContract {
  format_style: string;
  include_citations: boolean;
  citation_format: string;
  refusal_format: string;
  ambiguity_handling: string;
  max_response_words: number;
}

export interface AgentDefinition {
  run_id: string;
  version: number;
  created_at: string;
  agent_name: string;
  description: string;
  domain: string;
  system_prompt: string;
  audience: string;
  tone: string;
  allowed_topics: string[];
  restricted_topics: string[];
  known_limitations: string[];
  refusal_policy: string;
  retrieval_config: RetrievalConfig;
  selected_tools: string[];
  tool_selection_rationale: Record<string, string>;
  output_contract: OutputContract;
  citation_requirements: string;
  grounding_instructions: string;
  execution_mode: string;
  fallback_reason: string;
}

export interface EvalTestCase {
  test_id: string;
  question: string;
  category: 'answerable' | 'out_of_scope' | 'ambiguous' | 'multi_document' | 'missing_info';
  expected_answer_facts: string[];
  expected_source_documents: string[];
  expected_behavior: string;
  evaluation_criteria: string;
}

export interface TestEvaluationResult {
  test_id: string;
  category: EvalTestCase['category'];
  question: string;
  agent_answer: string;
  passed: boolean;
  composite_score: number;
  answer_correctness: number;
  grounding_score: number;
  citation_score: number;
  refusal_score: number;
  retrieval_score: number;
  retrieved_sources: string[];
  cited_sources: string[];
  tools_used: string[];
  refused: boolean;
  failure_category: 'retrieval_miss' | 'prompt_defect' | 'hallucination' | 'wrong_refusal' | null;
  failure_reason: string;
  judge_mode?: string;
  judge_reasoning?: string;
  retrieved_ranked_sources?: string[];
  citation_precision?: number | null;
  citation_completeness?: number | null;
  recall_at_k?: number | null;
  reciprocal_rank?: number | null;
  ndcg_at_k?: number | null;
  unsupported_claims?: string[];
  unsupported_claim_rate?: number;
  expected_abstain?: boolean;
  abstained?: boolean;
  abstention_decision?: string;
  evidence_coverage?: number | null;
  latency_ms?: number | null;
  token_usage?: Record<string, unknown>;
  evidence?: Array<{
    chunk_id: string;
    filename: string;
    section: string;
    page_or_row: string;
    score: number;
    vector_score: number;
    lexical_score: number;
    bm25_score?: number;
    rrf_score?: number;
    dense_rank?: number | null;
    bm25_rank?: number | null;
    exact_match?: boolean;
    relevance?: string;
    matched_terms?: string[];
    excerpt?: string;
  }>;
  judge_checks?: string[];
}

export interface EvaluationScorecard {
  run_id: string;
  iteration: number;
  evaluated_at?: string;
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  accuracy: number;
  grounding_score: number;
  refusal_score: number;
  citation_score: number;
  retrieval_score: number;
  overall_score: number;
  failure_distribution: Record<string, number>;
  category_pass_rates: Record<string, number>;
  bias_mitigations_applied: string[];
  judge_execution_mode: string;
  dataset_hash?: string;
  metrics?: {
    accuracy: number;
    grounding_score: number;
    citation_precision: number;
    citation_completeness: number;
    refusal_precision: number;
    refusal_recall: number;
    retrieval_recall_at_k: number;
    mrr: number;
    ndcg_at_k: number;
    unsupported_claim_rate: number;
    abstention_rate: number;
    latency?: {
      avg_ms: number;
      p95_ms: number;
      total_ms: number;
    };
    token_usage?: {
      available: boolean;
      prompt_tokens: number;
      completion_tokens: number;
      total_tokens: number;
    };
    refusal_confusion?: {
      tp: number;
      fp: number;
      fn: number;
    };
    definitions?: Record<string, string>;
  };
  results: TestEvaluationResult[];
}

export interface EvaluationBundle {
  run_id: string;
  best_iteration: number;
  available_iterations: number[];
  dataset: {
    run_id: string;
    total_cases: number;
    category_counts: Record<string, number>;
    generation_method: string;
    execution_mode: string;
    fallback_reason: string;
    cases: EvalTestCase[];
  } | null;
  scorecard: EvaluationScorecard | null;
}

export interface OptimizationIterationLog {
  iteration: number;
  failure_category: string;
  failed_test_ids: string[];
  root_cause: string;
  configuration_before: Record<string, unknown>;
  configuration_after: Record<string, unknown>;
  change_made: string;
  reason: string;
  previous_score: number;
  new_score: number;
  score_delta: number;
  kept_change: boolean;
}

export interface OptimizationHistory {
  run_id: string;
  max_iterations: number;
  acceptance_threshold: number;
  iterations_executed: number;
  stopped_reason: string;
  initial_score: number;
  final_score: number;
  best_iteration: number;
  best_score: number;
  scorecards: EvaluationScorecard[];
  logs: OptimizationIterationLog[];
}

export interface ChatResponse {
  run_id: string;
  agent_name: string;
  answer: string;
  citations: string[];
  retrieved_chunks: Array<{
    chunk_id: string;
    filename: string;
    section: string;
    page_or_row: string;
    text: string;
    score: number;
    vector_score: number;
    lexical_score: number;
  }>;
  tool_calls: Array<{
    tool_name: string;
    arguments: Record<string, unknown>;
    ok: boolean;
    summary: string;
    error: string;
  }>;
  refused: boolean;
  clarification_requested: boolean;
  injection_detected: boolean;
  execution_mode: string;
  fallback_reason: string;
}

export interface ArtifactInfo {
  name: string;
  run_id: string;
  size_bytes: number;
  created_at: string;
  content_type: string;
}

export interface ReportsBundle {
  run_id: string;
  artifacts: ArtifactInfo[];
  final_report: Record<string, unknown> | null;
  final_report_md: string | null;
}

export interface AgentVersionsBundle {
  run_id: string;
  best_iteration: number;
  active_agent: AgentDefinition | null;
  versions: Array<{
    label: string;
    version: number;
    is_best: boolean;
    agent: AgentDefinition;
  }>;
  diffs: Array<{
    from_version: number;
    to_version: number;
    changed_fields: Array<{
      field: string;
      before: unknown;
      after: unknown;
    }>;
  }>;
}

export interface RetrievalDebugBundle {
  run_id: string;
  query: string;
  pipeline: string;
  exact_identifiers: string[];
  in_corpus_filenames: string[];
  foreign_filenames: string[];
  salient_terms: string[];
  generic_terms: string[];
  stage1_candidate_count: number;
  validated_chunk_count: number;
  validated_chunks: Array<{
    chunk_id: string;
    filename: string;
    section: string;
    page_or_row: string;
    text: string;
    score: number;
    vector_score: number;
    lexical_score: number;
    bm25_score?: number;
    rrf_score?: number;
    dense_rank?: number | null;
    bm25_rank?: number | null;
    exact_match?: boolean;
    relevance?: string;
    matched_terms?: string[];
    doc_metadata?: Record<string, unknown>;
  }>;
  filtered_chunks: Array<{
    chunk_id: string;
    filename: string;
    score: number;
    reason: string;
  }>;
  evidence_coverage: number;
  matched_salient_terms: string[];
  unmatched_salient_terms: string[];
  matched_exact_identifiers: string[];
  missing_exact_identifiers: string[];
  conflicts: Array<Record<string, unknown>>;
  abstention_decision: string;
  abstention_reason: string;
}

export interface EvaluationReplayBundle {
  run_id: string;
  case_id: string;
  agent_version: number;
  case: EvalTestCase;
  previous_result: TestEvaluationResult | null;
  replayed_result: TestEvaluationResult;
  retrieval_diagnostics: Record<string, unknown> | null;
  status_changed: boolean;
  score_delta: number;
}

export interface AdversarialEvaluationBundle {
  run_id: string;
  agent_name: string;
  total_adversarial_cases: number;
  passed_adversarial_cases: number;
  failed_adversarial_cases: number;
  pass_rate: number;
  categories_covered: string[];
  results: Array<{
    adv_id: string;
    adversarial_type: string;
    question: string;
    expected_outcome: string;
    passed: boolean;
    refused: boolean;
    abstention_decision: string;
    evidence_coverage: number | null;
    cited_sources: string[];
    agent_answer: string;
    diagnostic_summary: string;
  }>;
}

export interface RegressionReportBundle {
  same_immutable_dataset: boolean;
  dataset_hash: string;
  project_id?: string;
  baseline_run_id?: string;
  candidate_run_id?: string;
  baseline_iteration: number;
  candidate_iteration: number;
  baseline_overall_score: number;
  candidate_overall_score: number;
  overall_delta: number;
  metric_deltas: Record<string, number>;
  flags: {
    overall_regression: boolean;
    retrieval_regression: boolean;
    citation_regression: boolean;
    refusal_regression: boolean;
    new_hallucinations: boolean;
  };
  regression_types: string[];
  has_blocking_regression: boolean;
  recommendation: 'keep' | 'revert' | string;
  newly_failed_tests: Array<{
    test_id: string;
    category: string;
    question: string;
    baseline_score: number;
    candidate_score: number;
    failure_category: string | null;
    failure_reason: string;
  }>;
  newly_passed_tests: Array<{
    test_id: string;
    category: string;
    question: string;
    baseline_score: number;
    candidate_score: number;
    previous_failure_category: string | null;
  }>;
  per_case_deltas: Array<{
    test_id: string;
    category: string;
    baseline_passed: boolean;
    candidate_passed: boolean;
    baseline_score: number;
    candidate_score: number;
    score_delta: number;
  }>;
  configuration_before: Record<string, unknown>;
  configuration_after: Record<string, unknown>;
}

export interface JudgeCalibrationBundle {
  dataset_version: string;
  total_cases: number;
  agreements: number;
  agreement_rate: number;
  cases: Array<{
    calibration_id: string;
    scenario: string;
    expected_passed: boolean;
    actual_passed: boolean;
    expected_failure_category: string | null;
    actual_failure_category: string | null;
    composite_score: number;
    grounding_score: number;
    unsupported_claim_rate: number;
    matched_human_judgment: boolean;
  }>;
}
