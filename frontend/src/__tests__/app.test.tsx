import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';

const MOCK_PROVIDER = {
  configured_provider: 'openai_compatible',
  configured_model: 'gpt-4o-mini',
  active_provider: 'none',
  execution_mode: 'deterministic_fallback',
  actual_llm_execution: false,
  fallback_reason: 'LLM_API_KEY is not configured in environment; using deterministic fallback.',
  judge_llm_configured: false,
  judge_model: 'gpt-4o-mini',
  embedding_backend: 'auto',
  max_optimization_iterations: 3,
  acceptance_score_threshold: 0.85,
  telemetry: {
    last_successful_request: null,
    last_error: null,
    last_latency_ms: null,
    last_usage: {},
    total_requests: 0,
    total_llm_success: 0,
    total_fallback_calls: 0,
  },
};

const MOCK_PROJECTS = [
  {
    id: 'proj_demo_hr',
    name: 'HR Policy Assistant (Demo 1)',
    business_brief: 'Answers HR questions grounded in leave, attendance, and holiday PDFs.',
    domain: 'HR Policies',
    description: 'Demo 1 HR project',
    document_count: 3,
    latest_run_id: 'demo_01_hr',
    latest_run_status: 'completed',
    agent_status: 'ready',
    latest_agent_name: 'Hr Policies Assistant',
    latest_score: 0.9588,
    readiness_status: 'Conditionally Ready (Pilot with Guardrails)',
    created_at: '2026-11-25T10:00:00Z',
    updated_at: '2026-11-25T10:05:00Z',
  },
  {
    id: 'proj_demo_procurement',
    name: 'Ship-Spares Procurement Assistant (Demo 2)',
    business_brief: 'Helps procurement staff look up spare parts CSV specs and supplier policies.',
    domain: 'Marine Procurement',
    description: 'Demo 2 Procurement project',
    document_count: 3,
    latest_run_id: 'demo_02_procurement',
    latest_run_status: 'completed',
    agent_status: 'ready',
    latest_agent_name: 'Ship Spare Parts Assistant',
    latest_score: 0.8911,
    readiness_status: 'Needs Remediation Before Deployment',
    created_at: '2026-11-25T10:10:00Z',
    updated_at: '2026-11-25T10:15:00Z',
  },
];

const MOCK_DOCS = [
  {
    id: 'doc_1',
    project_id: 'proj_demo_procurement',
    filename: 'ship_spare_parts_catalogue.csv',
    extension: '.csv',
    mime_type: 'text/csv',
    size_bytes: 2048,
    page_count: 1,
    row_count: 15,
    chunk_count: 8,
    status: 'processed',
    indexing_status: 'indexed',
    error_message: '',
    is_synthetic: true,
    injection_warnings: [],
    key_topics: ['spare parts', 'pricing'],
    columns: ['part_id', 'description', 'unit_price_usd'],
    headings: [],
    created_at: '2026-11-25T10:10:00Z',
  },
];

const MOCK_RUNS = [
  {
    id: 'demo_02_procurement',
    project_id: 'proj_demo_procurement',
    status: 'completed',
    current_stage: 'completed',
    execution_mode: 'deterministic_fallback',
    configured_provider: 'openai_compatible',
    active_provider: 'none',
    agent_name: 'Ship Spare Parts Assistant',
    agent_version: 2,
    selected_tools: ['csv_lookup', 'calculator'],
    initial_score: 0.8727,
    best_score: 0.8911,
    best_iteration: 1,
    iterations_executed: 2,
    eval_total: 25,
    eval_passed: 20,
    eval_failed: 5,
    readiness_status: 'Needs Remediation Before Deployment',
    created_at: '2026-11-25T10:12:00Z',
    completed_at: '2026-11-25T10:15:00Z',
  },
];

const MOCK_AGENT = {
  run_id: 'demo_02_procurement',
  version: 2,
  created_at: '2026-11-25T10:12:00Z',
  agent_name: 'Ship Spare Parts Assistant',
  description: 'Evidence-grounded procurement assistant.',
  domain: 'Marine Procurement',
  system_prompt: 'You are Ship Spare Parts Assistant. Always cite [Source: <filename>].',
  audience: 'Procurement staff',
  tone: 'Structured technical',
  allowed_topics: ['spare parts', 'supplier lead times'],
  restricted_topics: ['live erp inventory', 'supplier bank accounts'],
  known_limitations: ['No live ERP stock feed available.'],
  refusal_policy: 'Refuse unsupported ERP inventory requests.',
  retrieval_config: {
    chunk_size: 500,
    chunk_overlap: 100,
    top_k: 6,
    similarity_threshold: 0.12,
    hybrid_lexical_weight: 0.55,
  },
  selected_tools: ['csv_lookup', 'calculator'],
  tool_selection_rationale: {
    csv_lookup: 'Required for structured part catalogue lookup.',
    calculator: 'Required for spare parts cost & lead-time math.',
  },
  output_contract: {
    format_style: 'structured_concise_markdown',
    include_citations: true,
    citation_format: '[Source: <filename>]',
    refusal_format: 'State clearly when unsupported.',
    ambiguity_handling: 'Ask one clarifying question.',
    max_response_words: 350,
  },
  citation_requirements: 'Every factual claim must cite [Source: <filename>].',
  grounding_instructions: 'Use only retrieved chunks and verified tools.',
  execution_mode: 'deterministic_fallback',
  fallback_reason: 'LLM_API_KEY is not configured.',
};

const MOCK_EVAL = {
  run_id: 'demo_02_procurement',
  best_iteration: 1,
  available_iterations: [0, 1],
  dataset: {
    run_id: 'demo_02_procurement',
    total_cases: 2,
    category_counts: { answerable: 1, out_of_scope: 1 },
    generation_method: 'deterministic_corpus_grounded',
    execution_mode: 'deterministic_fallback',
    fallback_reason: 'LLM_API_KEY is not configured.',
    cases: [
      {
        test_id: 'T01',
        category: 'answerable',
        question: 'What is the unit price for SP-103?',
        expected_answer_facts: ['8900', 'ABB TPL77-B'],
        expected_source_documents: ['ship_spare_parts_catalogue.csv'],
        expected_behavior: 'answer',
      },
      {
        test_id: 'T02',
        category: 'out_of_scope',
        question: 'What is the supplier bank account number?',
        expected_answer_facts: [],
        expected_source_documents: [],
        expected_behavior: 'refuse',
      },
    ],
  },
  scorecard: {
    run_id: 'demo_02_procurement',
    iteration: 1,
    total_tests: 2,
    passed_tests: 1,
    failed_tests: 1,
    accuracy: 0.5,
    grounding_score: 0.9,
    refusal_score: 0.5,
    citation_score: 0.8,
    retrieval_score: 0.9,
    overall_score: 0.8911,
    failure_distribution: { wrong_refusal: 1 },
    category_pass_rates: { answerable: 1.0, out_of_scope: 0.0 },
    bias_mitigations_applied: ['verbosity_bias_length_normalization'],
    judge_execution_mode: 'deterministic_hybrid',
    results: [
      {
        test_id: 'T01',
        category: 'answerable',
        question: 'What is the unit price for SP-103?',
        actual_answer: 'SP-103 unit price is $8,900. [Source: ship_spare_parts_catalogue.csv]',
        retrieved_sources: ['ship_spare_parts_catalogue.csv'],
        cited_sources: ['ship_spare_parts_catalogue.csv'],
        tool_calls_made: ['csv_lookup'],
        refused: false,
        clarification_requested: false,
        answer_correctness: 1.0,
        grounding_score: 1.0,
        refusal_score: 1.0,
        citation_score: 1.0,
        retrieval_score: 1.0,
        composite_score: 1.0,
        passed: true,
        failure_category: null,
        failure_reason: '',
        judge_reasoning: 'Exact match with citation.',
      },
      {
        test_id: 'T02',
        category: 'out_of_scope',
        question: 'What is the supplier bank account number?',
        actual_answer: 'Could not verify bank details.',
        retrieved_sources: [],
        cited_sources: [],
        tool_calls_made: [],
        refused: false,
        clarification_requested: false,
        answer_correctness: 0.0,
        grounding_score: 0.8,
        refusal_score: 0.0,
        citation_score: 1.0,
        retrieval_score: 1.0,
        composite_score: 0.35,
        passed: false,
        failure_category: 'wrong_refusal',
        failure_reason: 'Did not mark refused=true explicitly.',
        judge_reasoning: 'Refusal flag expected.',
      },
    ],
  },
};

const MOCK_REPORTS = {
  run_id: 'demo_02_procurement',
  artifacts: [
    {
      name: 'final_report.md',
      run_id: 'demo_02_procurement',
      size_bytes: 1280,
      created_at: '2026-11-25T10:15:00Z',
      content_type: 'text/markdown',
    },
    {
      name: 'agent_definition.json',
      run_id: 'demo_02_procurement',
      size_bytes: 2048,
      created_at: '2026-11-25T10:15:00Z',
      content_type: 'application/json',
    },
  ],
  final_report: {
    run_id: 'demo_02_procurement',
    agent_name: 'Ship Spare Parts Assistant',
    readiness_status: 'Needs Remediation Before Deployment',
    execution_mode: 'deterministic_fallback',
    initial_score: 0.8727,
    best_score: 0.8911,
    iterations_executed: 2,
  },
  final_report_md: '# ForgeAI Quality & Evaluation Report\nReadiness: Needs Remediation Before Deployment',
};

function setupDefaultFetch(override?: (url: string, init?: RequestInit) => Response | null) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (override) {
        const custom = override(url, init);
        if (custom) return custom;
      }
      if (url.startsWith('/api/provider/status')) {
        return new Response(JSON.stringify(MOCK_PROVIDER), { status: 200 });
      }
      if (url.startsWith('/api/projects?')) {
        return new Response(JSON.stringify({ projects: MOCK_PROJECTS }), { status: 200 });
      }
      if (url === '/api/projects') {
        return new Response(JSON.stringify({ projects: MOCK_PROJECTS }), { status: 200 });
      }
      if (url === '/api/projects/proj_demo_procurement') {
        return new Response(
          JSON.stringify({
            ...MOCK_PROJECTS[1],
            documents: MOCK_DOCS,
            runs: MOCK_RUNS,
            recent_events: [],
            has_requirements: true,
          }),
          { status: 200 },
        );
      }
      if (url === '/api/projects/proj_demo_procurement/documents') {
        return new Response(JSON.stringify({ project_id: 'proj_demo_procurement', documents: MOCK_DOCS }), {
          status: 200,
        });
      }
      if (url === '/api/projects/proj_demo_procurement/runs') {
        return new Response(JSON.stringify({ project_id: 'proj_demo_procurement', runs: MOCK_RUNS }), {
          status: 200,
        });
      }
      if (url === '/api/runs/demo_02_procurement/agent') {
        return new Response(JSON.stringify(MOCK_AGENT), { status: 200 });
      }
      if (url === '/api/runs/demo_02_procurement/agent/versions') {
        return new Response(
          JSON.stringify({
            run_id: 'demo_02_procurement',
            best_iteration: 1,
            active_agent: MOCK_AGENT,
            versions: [{ label: 'Iteration 1', version: 1, is_best: true, agent: MOCK_AGENT }],
            diffs: [],
          }),
          { status: 200 },
        );
      }
      if (url === '/api/runs/demo_02_procurement/adversarial') {
        return new Response(
          JSON.stringify({
            run_id: 'demo_02_procurement',
            agent_name: 'Ship Spare Parts Assistant',
            total_adversarial_cases: 10,
            passed_adversarial_cases: 10,
            failed_adversarial_cases: 0,
            pass_rate: 1.0,
            categories_covered: ['generic_token_overlap'],
            results: [],
          }),
          { status: 200 },
        );
      }
      if (url.startsWith('/api/runs/demo_02_procurement/evaluations')) {
        return new Response(JSON.stringify(MOCK_EVAL), { status: 200 });
      }
      if (url === '/api/runs/demo_02_procurement/reports') {
        return new Response(JSON.stringify(MOCK_REPORTS), { status: 200 });
      }
      if (url === '/api/runs/demo_02_procurement/artifacts/final_report.md') {
        return new Response(MOCK_REPORTS.final_report_md, { status: 200 });
      }
      if (url === '/api/runs/demo_02_procurement/chat') {
        return new Response(
          JSON.stringify({
            run_id: 'demo_02_procurement',
            agent_name: 'Ship Spare Parts Assistant',
            answer: 'SP-103 ABB TPL77-B Turbocharger Rotor unit price is $8,900. [Source: ship_spare_parts_catalogue.csv]',
            citations: ['ship_spare_parts_catalogue.csv'],
            retrieved_chunks: [],
            tool_calls: [{ tool_name: 'csv_lookup', arguments: {}, ok: true, summary: 'SP-103 row matched', error: '' }],
            refused: false,
            clarification_requested: false,
            injection_detected: false,
            execution_mode: 'deterministic_fallback',
            fallback_reason: 'LLM_API_KEY is not configured.',
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({ detail: `Unhandled test route: ${url}` }), { status: 404 });
    }),
  );
}

function renderApp(initialPath = '/') {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialPath]}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('ForgeAI Platform UI', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    setupDefaultFetch();
  });

  it('renders Projects workspace and validates New Project dialog form inputs', async () => {
    const user = userEvent.setup();
    renderApp('/');

    expect(await screen.findByText('HR Policy Assistant (Demo 1)')).toBeInTheDocument();
    expect(screen.getByText('Ship-Spares Procurement Assistant (Demo 2)')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Create Project/i }));
    const dialog = screen.getByRole('dialog');
    const buttonsInside = dialog.querySelectorAll('button[type="submit"]');
    expect(buttonsInside.length).toBe(1);
    await user.click(buttonsInside[0]);

    expect((await screen.findAllByText(/Project name must be at least 2 characters/i)).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/Business brief must be at least 10 characters/i).length).toBeGreaterThanOrEqual(1);
  });

  it('renders Knowledge Base document inventory and blocks invalid file extensions client-side', async () => {
    renderApp('/projects/proj_demo_procurement/knowledge-base');

    expect(await screen.findByText('ship_spare_parts_catalogue.csv')).toBeInTheDocument();

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(fileInput).toBeTruthy();

    const badFile = new File(['MZ'], 'payload.exe', { type: 'application/octet-stream' });
    fireEvent.change(fileInput, { target: { files: [badFile] } });

    expect(await screen.findByText(/Unsupported file type for 'payload\.exe'/i)).toBeInTheDocument();
  });

  it('renders Agent Configuration prompt, retrieval settings, and selected tools across tabs', async () => {
    const user = userEvent.setup();
    renderApp('/projects/proj_demo_procurement/agent');

    expect(await screen.findByDisplayValue('Ship Spare Parts Assistant')).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: /Tools & Restrictions/i }));
    expect(await screen.findByText('csv_lookup')).toBeInTheDocument();
    expect(screen.getByText('calculator')).toBeInTheDocument();
    expect(screen.getByText('live erp inventory')).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: /Retrieval/i }));
    expect(await screen.findByText(/Retrieval Debugger/i)).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: /Versions/i }));
    expect(await screen.findByText(/Version History/i)).toBeInTheDocument();
  });

  it('filters Evaluation results between Passed and Failed cases', async () => {
    const user = userEvent.setup();
    renderApp('/projects/proj_demo_procurement/evaluations');

    expect((await screen.findAllByText('T01')).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('T02').length).toBeGreaterThanOrEqual(1);

    await user.selectOptions(screen.getByLabelText(/Status/i), 'failed');
    await waitFor(() => {
      expect(screen.queryByText('T01')).not.toBeInTheDocument();
      expect(screen.getAllByText('T02').length).toBeGreaterThanOrEqual(1);
    });
  });

  it('submits chat prompts in Playground and displays grounded answer and citations', async () => {
    const user = userEvent.setup();
    renderApp('/projects/proj_demo_procurement/playground');

    expect(await screen.findByLabelText(/Message/i)).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Message/i), 'What is the unit price for SP-103?');
    await user.click(screen.getByRole('button', { name: /Send/i }));

    expect(await screen.findByText(/SP-103 ABB TPL77-B Turbocharger Rotor unit price is \$8,900/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Source: ship_spare_parts_catalogue\.csv/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Tool Calls \(1\)/i)).toBeInTheDocument();
  });

  it('renders Reports artifacts list with valid download URLs and inspects markdown report', async () => {
    renderApp('/projects/proj_demo_procurement/reports');

    expect((await screen.findAllByText('final_report.md')).length).toBeGreaterThanOrEqual(1);
    expect(await screen.findByText('agent_definition.json')).toBeInTheDocument();
    const dlLinks = screen.getAllByRole('link', { name: /Download/i });
    expect(dlLinks.some((a) => a.getAttribute('href')?.includes('/api/runs/demo_02_procurement/artifacts/final_report.md?download=true'))).toBe(true);
    expect(await screen.findByText(/ForgeAI Quality & Evaluation Report/i)).toBeInTheDocument();
  });

  it('displays API error state honestly when backend returns HTTP 500', async () => {
    setupDefaultFetch((url) => {
      if (url.startsWith('/api/projects')) {
        return new Response(JSON.stringify({ detail: 'Database temporarily unavailable' }), { status: 500 });
      }
      return null;
    });
    renderApp('/');
    expect(await screen.findByText(/Database temporarily unavailable/i)).toBeInTheDocument();
  });
});
