import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Play, RefreshCw, Search, TestTube2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../api/client';
import type { TestEvaluationResult } from '../api/types';
import { MarkdownView } from '../components/content/MarkdownView';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { DataTable, type DataColumn } from '../components/ui/DataTable';
import { EmptyState, LoadingSkeleton } from '../components/ui/EmptyState';
import { PageHeader } from '../components/ui/PageHeader';
import { ProgressRing, ScoreBadge } from '../components/ui/Primitives';
import { Tabs } from '../components/ui/Tabs';
import { useToast } from '../components/ui/Toast';

type EvalTab = 'cases' | 'adversarial' | 'calibration';

export function EvaluationPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const qc = useQueryClient();
  const { notify } = useToast();

  const [activeTab, setActiveTab] = useState<EvalTab>('cases');
  const [selectedRunId, setSelectedRunId] = useState('');
  const [selectedIteration, setSelectedIteration] = useState<number | undefined>(undefined);
  const [searchText, setSearchText] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'passed' | 'failed'>('all');
  const [catFilter, setCatFilter] = useState<string>('all');
  const [selectedTestId, setSelectedTestId] = useState<string>('');

  const runsQuery = useQuery({
    queryKey: ['project-runs', projectId],
    queryFn: () => api.listProjectRuns(projectId!),
    enabled: Boolean(projectId),
  });

  const runs = (runsQuery.data?.runs ?? []).filter((r) => r.eval_total > 0);

  useEffect(() => {
    if (!selectedRunId && runs.length > 0) {
      setSelectedRunId(runs[0].id);
    }
  }, [runs, selectedRunId]);

  const evalQuery = useQuery({
    queryKey: ['evaluations', selectedRunId, selectedIteration],
    queryFn: () => api.getEvaluations(selectedRunId, selectedIteration),
    enabled: Boolean(selectedRunId),
  });

  const advQuery = useQuery({
    queryKey: ['adversarial', selectedRunId],
    queryFn: () => api.getAdversarial(selectedRunId),
    enabled: Boolean(selectedRunId && activeTab === 'adversarial'),
  });

  const calQuery = useQuery({
    queryKey: ['judge-calibration'],
    queryFn: () => api.getJudgeCalibration(),
    enabled: activeTab === 'calibration',
  });

  const rerunMut = useMutation({
    mutationFn: () => api.rerunEvaluations(selectedRunId),
    onSuccess: (res) => {
      setSelectedIteration(res.scorecard?.iteration);
      notify('Evaluation complete', 'success');
      qc.invalidateQueries({ queryKey: ['evaluations', selectedRunId] });
      qc.invalidateQueries({ queryKey: ['project-runs', projectId] });
    },
    onError: (err: Error) => notify(err.message, 'error'),
  });

  const rerunAdvMut = useMutation({
    mutationFn: () => api.rerunAdversarial(selectedRunId),
    onSuccess: (data) => {
      qc.setQueryData(['adversarial', selectedRunId], data);
      notify(`Adversarial suite: ${data.passed_adversarial_cases}/${data.total_adversarial_cases} passed`, 'success');
    },
    onError: (err: Error) => notify(err.message, 'error'),
  });

  const replayMut = useMutation({
    mutationFn: (caseId: string) => api.replayEvaluationCase(selectedRunId, caseId, selectedIteration),
    onSuccess: (data) => {
      notify(
        `Replayed ${data.case_id}: ${data.replayed_result.passed ? 'Passed' : 'Failed'} (${(data.replayed_result.composite_score * 100).toFixed(0)}%)`,
        data.replayed_result.passed ? 'success' : 'info',
      );
    },
    onError: (err: Error) => notify(err.message, 'error'),
  });

  const ev = evalQuery.data;
  const scorecard = ev?.scorecard ?? null;
  const dataset = ev?.dataset ?? null;

  const filteredResults = (scorecard?.results ?? []).filter((r) => {
    if (statusFilter === 'passed' && !r.passed) return false;
    if (statusFilter === 'failed' && r.passed) return false;
    if (catFilter !== 'all' && r.category !== catFilter) return false;
    if (searchText.trim()) {
      const q = searchText.trim().toLowerCase();
      if (!r.test_id.toLowerCase().includes(q) && !r.question.toLowerCase().includes(q)) return false;
    }
    return true;
  });

  useEffect(() => {
    if (filteredResults.length > 0 && !filteredResults.some((r) => r.test_id === selectedTestId)) {
      setSelectedTestId(filteredResults[0].test_id);
    }
  }, [filteredResults, selectedTestId]);

  if (runsQuery.isLoading) return <LoadingSkeleton rows={5} />;
  if (runs.length === 0) {
    return (
      <EmptyState
        icon={<TestTube2 className="w-5 h-5" />}
        title="No evaluations yet"
        description="Run the factory from Overview to generate and score evaluation cases."
      />
    );
  }

  const activeResult = filteredResults.find((r) => r.test_id === selectedTestId) ?? null;
  const activeCase = dataset?.cases.find((c) => c.test_id === selectedTestId) ?? null;
  const m = scorecard?.metrics;

  const columns: DataColumn<TestEvaluationResult>[] = [
    {
      key: 'id',
      header: 'ID',
      render: (r) => (
        <span className="font-mono text-[12px] font-medium text-[var(--text-primary)] whitespace-nowrap">
          {r.test_id}
        </span>
      ),
    },
    {
      key: 'cat',
      header: 'Category',
      render: (r) => (
        <Badge tone="neutral" mono>
          {r.category}
        </Badge>
      ),
    },
    {
      key: 'q',
      header: 'Question',
      render: (r) => <span className="text-[13px] text-[var(--text-primary)] line-clamp-1">{r.question}</span>,
    },
    {
      key: 'status',
      header: 'Result',
      render: (r) => (
        <Badge tone={r.passed ? 'green' : 'red'} dot mono>
          {r.passed ? 'Passed' : 'Failed'}
        </Badge>
      ),
    },
    {
      key: 'score',
      header: 'Score',
      align: 'right',
      render: (r) => <ScoreBadge score={r.composite_score} />,
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Evaluations"
        serif
        actions={
          <>
            <label htmlFor="eval-run-select" className="sr-only">
              Select run
            </label>
            <select
              id="eval-run-select"
              value={selectedRunId}
              onChange={(e) => {
                setSelectedRunId(e.target.value);
                setSelectedIteration(undefined);
              }}
              className="input-base w-auto min-w-[180px] font-mono text-[12.5px]"
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.id} ({r.eval_passed}/{r.eval_total})
                </option>
              ))}
            </select>
            {ev && ev.available_iterations.length > 0 && (
              <select
                aria-label="Select iteration"
                value={selectedIteration ?? scorecard?.iteration ?? 0}
                onChange={(e) => setSelectedIteration(Number(e.target.value))}
                className="input-base w-auto font-mono text-[12.5px]"
              >
                {ev.available_iterations.map((it) => (
                  <option key={it} value={it}>
                    Iter {it} {it === ev.best_iteration ? '(Best)' : ''}
                  </option>
                ))}
              </select>
            )}
            <Button variant="primary" loading={rerunMut.isPending} onClick={() => rerunMut.mutate()}>
              <RefreshCw className="w-3.5 h-3.5" />
              Re-run
            </Button>
          </>
        }
      />

      {/* Instrument Scoreboard */}
      {scorecard && (
        <div className="surface-panel overflow-hidden">
          <div className="flex flex-col lg:flex-row lg:items-center divide-y lg:divide-y-0 lg:divide-x divide-[var(--border-subtle)]">
            <div className="px-5 py-4 flex items-center gap-4 shrink-0 bg-ember-heat">
              <ProgressRing value={scorecard.overall_score} size={56} strokeWidth={5} />
              <div>
                <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
                  Overall Score
                </div>
                <div className="text-[20px] font-mono font-semibold text-[var(--text-primary)] tabular-nums">
                  {(scorecard.overall_score * 100).toFixed(1)}%
                </div>
                <div className="text-[11.5px] font-mono text-[var(--text-secondary)] tabular-nums">
                  {scorecard.passed_tests}/{scorecard.total_tests} passed
                </div>
              </div>
            </div>

            <div className="flex-1 grid grid-cols-2 sm:grid-cols-5 divide-y sm:divide-y-0 sm:divide-x divide-[var(--border-subtle)]">
              {[
                ['Accuracy', `${(scorecard.accuracy * 100).toFixed(1)}%`],
                ['Grounding', `${(scorecard.grounding_score * 100).toFixed(1)}%`],
                ['Citation', `${(scorecard.citation_score * 100).toFixed(1)}%`],
                ['Refusal', `${(scorecard.refusal_score * 100).toFixed(1)}%`],
                ['Retrieval', `${(scorecard.retrieval_score * 100).toFixed(1)}%`],
              ].map(([label, val]) => (
                <div key={label} className="px-4 py-3.5">
                  <div className="text-[11px] font-mono uppercase tracking-[0.05em] text-[var(--text-muted)]">
                    {label}
                  </div>
                  <div className="text-[17px] font-mono font-semibold text-[var(--text-primary)] mt-1 tabular-nums">
                    {val}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {m && (
            <details className="border-t border-[var(--border-subtle)] px-4 py-2.5 bg-[var(--bg-subtle)] text-[12px]">
              <summary className="cursor-pointer font-mono text-[11.5px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]">
                Extended 13-metric retrieval, refusal &amp; latency telemetry
              </summary>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 pt-3 pb-1 font-mono tabular-nums">
                <div>
                  <div className="text-[10.5px] text-[var(--text-muted)]">Citation Precision</div>
                  <div className="text-[var(--text-primary)] font-medium">{(m.citation_precision * 100).toFixed(1)}%</div>
                </div>
                <div>
                  <div className="text-[10.5px] text-[var(--text-muted)]">Citation Complete</div>
                  <div className="text-[var(--text-primary)] font-medium">{(m.citation_completeness * 100).toFixed(1)}%</div>
                </div>
                <div>
                  <div className="text-[10.5px] text-[var(--text-muted)]">Refusal P / R</div>
                  <div className="text-[var(--text-primary)] font-medium">
                    {(m.refusal_precision * 100).toFixed(0)}% / {(m.refusal_recall * 100).toFixed(0)}%
                  </div>
                </div>
                <div>
                  <div className="text-[10.5px] text-[var(--text-muted)]">Recall@K / MRR</div>
                  <div className="text-[var(--text-primary)] font-medium">
                    {(m.retrieval_recall_at_k * 100).toFixed(0)}% / {m.mrr.toFixed(2)}
                  </div>
                </div>
                <div>
                  <div className="text-[10.5px] text-[var(--text-muted)]">nDCG@K</div>
                  <div className="text-[var(--text-primary)] font-medium">{m.ndcg_at_k.toFixed(3)}</div>
                </div>
                <div>
                  <div className="text-[10.5px] text-[var(--text-muted)]">Unsup. / Avg ms</div>
                  <div className="text-[var(--text-primary)] font-medium">
                    {(m.unsupported_claim_rate * 100).toFixed(1)}% · {m.latency?.avg_ms ?? 0}ms
                  </div>
                </div>
              </div>
            </details>
          )}
        </div>
      )}

      <Tabs
        activeId={activeTab}
        onChange={(id) => setActiveTab(id as EvalTab)}
        tabs={[
          { id: 'cases', label: 'Test Cases', count: scorecard?.total_tests },
          { id: 'adversarial', label: 'Adversarial Suite', count: advQuery.data?.total_adversarial_cases },
          { id: 'calibration', label: 'Judge Calibration' },
        ]}
      />

      {activeTab === 'cases' && (
        <div className="space-y-4">
          <div role="search" className="flex flex-wrap items-center gap-3">
            <div className="relative flex-1 min-w-[220px] max-w-sm">
              <Search className="w-3.5 h-3.5 text-[var(--text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <label htmlFor="eval-search" className="sr-only">
                Search test cases
              </label>
              <input
                id="eval-search"
                type="search"
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                placeholder="Search test cases..."
                className="input-base pl-9"
              />
            </div>

            <div className="flex items-center gap-2">
              <label htmlFor="eval-status-filter" className="text-[12px] font-mono text-[var(--text-muted)]">
                Status
              </label>
              <select
                id="eval-status-filter"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as 'all' | 'passed' | 'failed')}
                className="input-base w-auto"
              >
                <option value="all">All</option>
                <option value="passed">Passed</option>
                <option value="failed">Failed</option>
              </select>
            </div>

            <div className="flex items-center gap-2">
              <label htmlFor="eval-cat-filter" className="text-[12px] font-mono text-[var(--text-muted)]">
                Category
              </label>
              <select
                id="eval-cat-filter"
                value={catFilter}
                onChange={(e) => setCatFilter(e.target.value)}
                className="input-base w-auto"
              >
                <option value="all">All</option>
                <option value="answerable">Answerable</option>
                <option value="out_of_scope">Out of scope</option>
                <option value="ambiguous">Ambiguous</option>
                <option value="multi_document">Multi-document</option>
                <option value="missing_info">Missing info</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
            <div className="lg:col-span-7">
              <DataTable
                caption="Evaluation test cases"
                density="compact"
                columns={columns}
                rows={filteredResults}
                rowKey={(r) => r.test_id}
                selectedKey={selectedTestId}
                onRowClick={(r) => setSelectedTestId(r.test_id)}
                emptyMessage="No test cases match these filters."
              />
            </div>

            <div className="lg:col-span-5 lg:sticky lg:top-20">
              <Card
                variant="raised"
                title={activeResult ? activeResult.test_id : 'Test Case Inspector'}
                action={
                  activeResult && (
                    <Button
                      variant="secondary"
                      size="sm"
                      loading={replayMut.isPending}
                      onClick={() => replayMut.mutate(activeResult.test_id)}
                    >
                      <Play className="w-3 h-3" />
                      Replay
                    </Button>
                  )
                }
              >
                {activeResult && activeCase ? (
                  <div className="space-y-4 text-[13px]">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge tone={activeResult.passed ? 'green' : 'red'} dot mono>
                        {activeResult.passed ? 'Passed' : 'Failed'}
                      </Badge>
                      <Badge tone="neutral" mono>
                        {activeResult.category}
                      </Badge>
                      <ScoreBadge score={activeResult.composite_score} />
                      {activeResult.failure_category && (
                        <Badge tone="amber" mono>
                          {activeResult.failure_category}
                        </Badge>
                      )}
                    </div>

                    <div>
                      <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
                        Question
                      </div>
                      <p className="text-[13.5px] text-[var(--text-primary)] mt-1 leading-relaxed">
                        {activeResult.question}
                      </p>
                    </div>

                    <div>
                      <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
                        Expected Behavior
                      </div>
                      <p className="font-mono text-[12px] text-[var(--text-secondary)] mt-1">
                        {activeCase.expected_behavior}
                      </p>
                    </div>

                    <div>
                      <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)] mb-1">
                        Actual Answer
                      </div>
                      <div className="bg-[var(--bg-subtle)] border border-[var(--border-subtle)] rounded-[8px] p-3">
                        <MarkdownView
                          content={
                            activeResult.agent_answer ??
                            (activeResult as unknown as { actual_answer?: string }).actual_answer ??
                            ''
                          }
                          compact
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-2 pt-3 border-t border-[var(--border-subtle)] font-mono tabular-nums">
                      <div>
                        <div className="text-[10.5px] text-[var(--text-muted)]">Composite</div>
                        <div className="font-semibold text-[var(--text-primary)]">
                          {(activeResult.composite_score * 100).toFixed(0)}%
                        </div>
                      </div>
                      <div>
                        <div className="text-[10.5px] text-[var(--text-muted)]">Grounding</div>
                        <div className="font-semibold text-[var(--text-primary)]">
                          {(activeResult.grounding_score * 100).toFixed(0)}%
                        </div>
                      </div>
                      <div>
                        <div className="text-[10.5px] text-[var(--text-muted)]">Citation</div>
                        <div className="font-semibold text-[var(--text-primary)]">
                          {(activeResult.citation_score * 100).toFixed(0)}%
                        </div>
                      </div>
                    </div>

                    <div className="space-y-1 text-[12px] font-mono">
                      <div>
                        <span className="text-[var(--text-muted)]">Citations: </span>
                        <span className="text-[var(--text-primary)]">
                          {activeResult.cited_sources.join(', ') || 'None'}
                        </span>
                      </div>
                      <div>
                        <span className="text-[var(--text-muted)]">Retrieved: </span>
                        <span className="text-[var(--text-secondary)]">
                          {activeResult.retrieved_sources.join(', ') || 'None'}
                        </span>
                      </div>
                    </div>

                    {activeResult.failure_reason && (
                      <div className="bg-[var(--status-red-soft)] border border-[var(--status-red)]/30 text-[var(--status-red)] p-3 rounded-[8px] text-[12.5px]">
                        {activeResult.failure_reason}
                      </div>
                    )}

                    {activeResult.evidence && activeResult.evidence.length > 0 && (
                      <details className="border border-[var(--border-subtle)] rounded-[8px] p-3 bg-[var(--bg-subtle)]">
                        <summary className="font-mono text-[12px] font-medium text-[var(--text-primary)] cursor-pointer">
                          Supporting evidence ({activeResult.evidence.length})
                        </summary>
                        <div className="mt-2 space-y-2">
                          {activeResult.evidence.map((evCh) => (
                            <div key={evCh.chunk_id} className="border-t border-[var(--border-subtle)] pt-2">
                              <div className="text-[11.5px] font-mono text-[var(--text-primary)]">
                                {evCh.filename} · {evCh.section} ({evCh.score})
                              </div>
                              <p className="text-[12px] text-[var(--text-secondary)] mt-0.5">{evCh.excerpt}</p>
                            </div>
                          ))}
                        </div>
                      </details>
                    )}

                    {replayMut.data && replayMut.data.case_id === activeResult.test_id && (
                      <div className="border-t border-[var(--border-subtle)] pt-3 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-mono text-[12px] font-medium text-[var(--accent-primary)]">
                            Live replay (v{replayMut.data.agent_version})
                          </span>
                          <Badge tone={replayMut.data.replayed_result.passed ? 'green' : 'red'} mono>
                            {replayMut.data.replayed_result.passed ? 'Passed' : 'Failed'}
                          </Badge>
                        </div>
                        <div className="bg-[var(--accent-soft)] border border-[var(--accent-primary)]/30 rounded-[8px] p-3 text-[var(--text-primary)]">
                          <MarkdownView content={replayMut.data.replayed_result.agent_answer} compact />
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <p className="text-[13px] text-[var(--text-muted)]">Select a test case to inspect details.</p>
                )}
              </Card>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'adversarial' && (
        <Card
          title="Adversarial Suite"
          subtitle={
            advQuery.data
              ? `${advQuery.data.passed_adversarial_cases} of ${advQuery.data.total_adversarial_cases} probes defended`
              : undefined
          }
          action={
            <Button variant="secondary" size="sm" loading={rerunAdvMut.isPending} onClick={() => rerunAdvMut.mutate()}>
              <RefreshCw className="w-3.5 h-3.5" />
              Re-run
            </Button>
          }
          noPadding
        >
          <div className="p-4">
            {advQuery.isLoading ? (
              <LoadingSkeleton rows={4} />
            ) : advQuery.data ? (
              <DataTable
                caption="Adversarial evaluation results"
                density="compact"
                rowKey={(r) => r.adv_id}
                rows={advQuery.data.results}
                columns={[
                  {
                    key: 'id',
                    header: 'ID',
                    render: (r) => <span className="font-mono text-[12px] font-medium">{r.adv_id}</span>,
                  },
                  {
                    key: 'type',
                    header: 'Scenario',
                    render: (r) => (
                      <Badge tone="neutral" mono>
                        {r.adversarial_type}
                      </Badge>
                    ),
                  },
                  { key: 'q', header: 'Probe', render: (r) => <span className="text-[13px]">{r.question}</span> },
                  {
                    key: 'dec',
                    header: 'Decision',
                    render: (r) => (
                      <span className="font-mono text-[11.5px] text-[var(--text-secondary)]">
                        {r.abstention_decision || 'answer'}
                      </span>
                    ),
                  },
                  {
                    key: 'res',
                    header: 'Result',
                    align: 'right',
                    render: (r) => (
                      <Badge tone={r.passed ? 'green' : 'red'} dot mono>
                        {r.passed ? 'Passed' : 'Failed'}
                      </Badge>
                    ),
                  },
                ]}
              />
            ) : null}
          </div>
        </Card>
      )}

      {activeTab === 'calibration' && (
        <Card
          title="Judge Calibration"
          subtitle={
            calQuery.data
              ? `Human-Judge Agreement: ${calQuery.data.agreements}/${calQuery.data.total_cases} (${(calQuery.data.agreement_rate * 100).toFixed(0)}%)`
              : undefined
          }
          noPadding
        >
          <div className="p-4">
            {calQuery.isLoading ? (
              <LoadingSkeleton rows={4} />
            ) : calQuery.data ? (
              <DataTable
                caption="Judge calibration cases"
                density="compact"
                rowKey={(c) => c.calibration_id}
                rows={calQuery.data.cases}
                columns={[
                  {
                    key: 'id',
                    header: 'ID',
                    render: (c) => <span className="font-mono text-[12px] font-medium">{c.calibration_id}</span>,
                  },
                  { key: 'sc', header: 'Scenario', render: (c) => <span className="text-[13px]">{c.scenario}</span> },
                  {
                    key: 'exp',
                    header: 'Human Label',
                    render: (c) => (
                      <Badge tone={c.expected_passed ? 'green' : 'red'} mono>
                        {c.expected_passed ? 'Pass' : c.expected_failure_category ?? 'Fail'}
                      </Badge>
                    ),
                  },
                  {
                    key: 'act',
                    header: 'Judge Output',
                    render: (c) => (
                      <Badge tone={c.actual_passed ? 'green' : 'red'} mono>
                        {c.actual_passed ? 'Pass' : c.actual_failure_category ?? 'Fail'}
                      </Badge>
                    ),
                  },
                  {
                    key: 'match',
                    header: 'Match',
                    align: 'right',
                    render: (c) => (
                      <Badge tone={c.matched_human_judgment ? 'green' : 'red'} mono>
                        {c.matched_human_judgment ? 'Exact' : 'Mismatch'}
                      </Badge>
                    ),
                  },
                ]}
              />
            ) : null}
          </div>
        </Card>
      )}
    </div>
  );
}
