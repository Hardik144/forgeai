import type {
  AdversarialEvaluationBundle,
  AgentDefinition,
  AgentVersionsBundle,
  ChatResponse,
  DocumentItem,
  DocumentPreview,
  EvaluationBundle,
  EvaluationReplayBundle,
  FactoryRunSummary,
  JudgeCalibrationBundle,
  OptimizationHistory,
  ProjectDetail,
  ProjectSummary,
  ProviderStatus,
  RegressionReportBundle,
  ReportsBundle,
  RequirementsState,
  RetrievalDebugBundle,
  RunEventItem,
} from './types';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const url = path.startsWith('http') ? path : `${API_BASE}${path}`;
  const resp = await fetch(url, init);
  if (!resp.ok) {
    let msg = `HTTP ${resp.status}`;
    const raw = await resp.text();
    if (raw) {
      try {
        const data = JSON.parse(raw);
        msg = data.detail || data.message || msg;
      } catch {
        msg = raw;
      }
    }
    throw new ApiError(resp.status, msg);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  // System
  getProviderStatus: (probe = false) =>
    request<ProviderStatus>(`/api/provider/status?probe=${probe}`),
  validateProvider: () =>
    request<ProviderStatus>('/api/provider/validate', { method: 'POST' }),
  getJudgeCalibration: () =>
    request<JudgeCalibrationBundle>('/api/evaluations/calibration'),

  // Projects
  listProjects: (search = '', status = '') => {
    const params = new URLSearchParams();
    if (search) params.set('search', search);
    if (status) params.set('status', status);
    const qs = params.toString();
    return request<{ projects: ProjectSummary[] }>(`/api/projects${qs ? `?${qs}` : ''}`);
  },
  createProject: (payload: { name: string; business_brief: string; domain?: string; description?: string }) =>
    request<ProjectSummary>('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  getProject: (projectId: string) =>
    request<ProjectDetail>(`/api/projects/${encodeURIComponent(projectId)}`),
  updateProject: (
    projectId: string,
    payload: Partial<{ name: string; business_brief: string; domain: string; description: string }>,
  ) =>
    request<ProjectSummary>(`/api/projects/${encodeURIComponent(projectId)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteProject: (projectId: string) =>
    request<{ deleted: boolean; project_id: string }>(`/api/projects/${encodeURIComponent(projectId)}`, {
      method: 'DELETE',
    }),

  // Documents
  uploadDocuments: (projectId: string, files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append('files', f));
    return request<{ project_id: string; documents: DocumentItem[] }>(
      `/api/projects/${encodeURIComponent(projectId)}/documents`,
      { method: 'POST', body: form },
    );
  },
  listDocuments: (projectId: string) =>
    request<{ project_id: string; documents: DocumentItem[] }>(
      `/api/projects/${encodeURIComponent(projectId)}/documents`,
    ),
  previewDocument: (documentId: string) =>
    request<DocumentPreview>(`/api/documents/${encodeURIComponent(documentId)}/preview`),
  deleteDocument: (documentId: string) =>
    request<{ deleted: boolean; document_id: string }>(
      `/api/documents/${encodeURIComponent(documentId)}`,
      { method: 'DELETE' },
    ),

  // Intake & Requirements
  startIntake: (projectId: string, business_brief?: string) =>
    request<{ project_id: string; business_brief: string; questions: RequirementsState['questions']; execution_mode: string; fallback_reason: string }>(
      `/api/projects/${encodeURIComponent(projectId)}/intake`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ business_brief }),
      },
    ),
  submitClarifications: (
    projectId: string,
    answers: Array<{ question_id: string; answer: string }>,
    additional_restricted_topics: string[] = [],
  ) =>
    request<RequirementsState>(`/api/projects/${encodeURIComponent(projectId)}/clarifications`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ answers, additional_restricted_topics }),
    }),
  getRequirements: (projectId: string) =>
    request<RequirementsState>(`/api/projects/${encodeURIComponent(projectId)}/requirements`),
  patchRequirements: (projectId: string, payload: Record<string, unknown>) =>
    request<RequirementsState>(`/api/projects/${encodeURIComponent(projectId)}/requirements`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  // Runs & Events
  startRun: (projectId: string, background = true) =>
    request<FactoryRunSummary>(`/api/projects/${encodeURIComponent(projectId)}/runs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ background }),
    }),
  listProjectRuns: (projectId: string) =>
    request<{ project_id: string; runs: FactoryRunSummary[] }>(
      `/api/projects/${encodeURIComponent(projectId)}/runs`,
    ),
  getRun: (runId: string) =>
    request<FactoryRunSummary>(`/api/runs/${encodeURIComponent(runId)}`),
  getRunEvents: (runId: string) =>
    request<{ run_id: string; status: string; events: RunEventItem[] }>(
      `/api/runs/${encodeURIComponent(runId)}/events?stream=false`,
    ),

  // Agent & Chat
  getAgent: (runId: string) =>
    request<AgentDefinition>(`/api/runs/${encodeURIComponent(runId)}/agent`),
  patchAgent: (runId: string, payload: Record<string, unknown>) =>
    request<AgentDefinition>(`/api/runs/${encodeURIComponent(runId)}/agent`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  chatWithAgent: (runId: string, message: string) =>
    request<ChatResponse>(`/api/runs/${encodeURIComponent(runId)}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message }),
    }),

  // Evaluations
  getEvaluations: (runId: string, iteration?: number) => {
    const qs = iteration !== undefined ? `?iteration=${iteration}` : '';
    return request<EvaluationBundle>(`/api/runs/${encodeURIComponent(runId)}/evaluations${qs}`);
  },
  getEvaluationCase: (runId: string, caseId: string, iteration?: number) => {
    const qs = iteration !== undefined ? `?iteration=${iteration}` : '';
    return request<{ run_id: string; iteration: number; case: Record<string, unknown>; result: Record<string, unknown> }>(
      `/api/runs/${encodeURIComponent(runId)}/evaluations/${encodeURIComponent(caseId)}${qs}`,
    );
  },
  rerunEvaluations: (runId: string) =>
    request<EvaluationBundle>(`/api/runs/${encodeURIComponent(runId)}/evaluations/run`, {
      method: 'POST',
    }),

  // Optimization
  getOptimization: (runId: string) =>
    request<{ run_id: string; optimization: OptimizationHistory | null }>(
      `/api/runs/${encodeURIComponent(runId)}/optimization`,
    ),
  rerunOptimization: (runId: string) =>
    request<{ run_id: string; optimization: OptimizationHistory }>(
      `/api/runs/${encodeURIComponent(runId)}/optimization/run`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' },
    ),

  // Reports & Artifacts
  getReports: (runId: string) =>
    request<ReportsBundle>(`/api/runs/${encodeURIComponent(runId)}/reports`),
  fetchArtifactText: async (runId: string, artifactName: string): Promise<string> => {
    const resp = await fetch(
      `${API_BASE}/api/runs/${encodeURIComponent(runId)}/artifacts/${encodeURIComponent(artifactName)}`,
    );
    if (!resp.ok) throw new ApiError(resp.status, `Failed to load ${artifactName}`);
    return resp.text();
  },
  artifactDownloadUrl: (runId: string, artifactName: string) =>
    `${API_BASE}/api/runs/${encodeURIComponent(runId)}/artifacts/${encodeURIComponent(artifactName)}?download=true`,

  // Engineering Audit, Retrieval Debug, Version Diff, Failure Replay, Adversarial & Regression
  getAgentVersions: (runId: string) =>
    request<AgentVersionsBundle>(`/api/runs/${encodeURIComponent(runId)}/agent/versions`),
  debugRetrieval: (runId: string, query: string) =>
    request<RetrievalDebugBundle>(`/api/runs/${encodeURIComponent(runId)}/retrieval/debug`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query }),
    }),
  replayEvaluationCase: (runId: string, caseId: string, iteration?: number) => {
    const qs = iteration !== undefined ? `?iteration=${iteration}` : '';
    return request<EvaluationReplayBundle>(
      `/api/runs/${encodeURIComponent(runId)}/evaluations/${encodeURIComponent(caseId)}/replay${qs}`,
      { method: 'POST' },
    );
  },
  getAdversarial: (runId: string) =>
    request<AdversarialEvaluationBundle>(`/api/runs/${encodeURIComponent(runId)}/adversarial`),
  rerunAdversarial: (runId: string) =>
    request<AdversarialEvaluationBundle>(`/api/runs/${encodeURIComponent(runId)}/adversarial/run`, {
      method: 'POST',
    }),
  getRunRegression: (runId: string, baselineIteration = 0, candidateIteration?: number) => {
    const params = new URLSearchParams({ baseline_iteration: String(baselineIteration) });
    if (candidateIteration !== undefined) params.set('candidate_iteration', String(candidateIteration));
    return request<RegressionReportBundle>(
      `/api/runs/${encodeURIComponent(runId)}/regression?${params.toString()}`,
    );
  },
  compareExperiments: (
    projectId: string,
    baselineRunId: string,
    candidateRunId: string,
  ) => {
    const params = new URLSearchParams({
      baseline_run_id: baselineRunId,
      candidate_run_id: candidateRunId,
    });
    return request<RegressionReportBundle>(
      `/api/projects/${encodeURIComponent(projectId)}/experiments/compare?${params.toString()}`,
    );
  },
};
