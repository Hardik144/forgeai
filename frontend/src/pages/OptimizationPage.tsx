import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { GitBranch, Play } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api/client';
import type { OptimizationIterationLog } from '../api/types';
import { FORGE_CHART } from '../components/content/ChartTheme';
import { DiffViewer } from '../components/content/DiffViewer';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { DataTable, type DataColumn } from '../components/ui/DataTable';
import { EmptyState, LoadingSkeleton } from '../components/ui/EmptyState';
import { PageHeader } from '../components/ui/PageHeader';
import { DeltaChip, ScoreBadge } from '../components/ui/Primitives';
import { Tabs } from '../components/ui/Tabs';
import { useToast } from '../components/ui/Toast';

export function OptimizationPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const qc = useQueryClient();
  const { notify } = useToast();

  const [activeTab, setActiveTab] = useState<'iterations' | 'compare'>('iterations');
  const [selectedRunId, setSelectedRunId] = useState('');
  const [baselineRunId, setBaselineRunId] = useState('');
  const [candidateRunId, setCandidateRunId] = useState('');
  const [selectedLogIter, setSelectedLogIter] = useState<number | null>(null);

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
    if (runs.length >= 2 && (!baselineRunId || !candidateRunId)) {
      setCandidateRunId(runs[0].id);
      setBaselineRunId(runs[runs.length - 1].id);
    } else if (runs.length === 1 && !baselineRunId) {
      setBaselineRunId(runs[0].id);
      setCandidateRunId(runs[0].id);
    }
  }, [runs, selectedRunId, baselineRunId, candidateRunId]);

  const optQuery = useQuery({
    queryKey: ['optimization', selectedRunId],
    queryFn: () => api.getOptimization(selectedRunId),
    enabled: Boolean(selectedRunId),
  });

  const expCompareQuery = useQuery({
    queryKey: ['experiment-compare', projectId, baselineRunId, candidateRunId],
    queryFn: () =>
      baselineRunId === candidateRunId
        ? api.getRunRegression(selectedRunId, 0)
        : api.compareExperiments(projectId!, baselineRunId, candidateRunId),
    enabled: Boolean(projectId && baselineRunId && candidateRunId && activeTab === 'compare'),
  });

  const rerunMut = useMutation({
    mutationFn: () => api.rerunOptimization(selectedRunId),
    onSuccess: () => {
      notify('Optimization completed', 'success');
      qc.invalidateQueries({ queryKey: ['optimization', selectedRunId] });
      qc.invalidateQueries({ queryKey: ['evaluations', selectedRunId] });
      qc.invalidateQueries({ queryKey: ['project-runs', projectId] });
    },
    onError: (err: Error) => notify(err.message, 'error'),
  });

  if (runsQuery.isLoading) return <LoadingSkeleton rows={5} />;
  if (runs.length === 0) {
    return (
      <EmptyState
        icon={<GitBranch className="w-5 h-5" />}
        title="No optimization history yet"
        description="Run the factory to execute baseline evaluation and bounded critic-optimizer iterations."
      />
    );
  }

  const opt = optQuery.data?.optimization ?? null;
  const reg = expCompareQuery.data ?? null;

  const chartData = (opt?.scorecards ?? []).map((sc) => ({
    name: `Iter ${sc.iteration}`,
    score: Number((sc.overall_score * 100).toFixed(1)),
  }));

  const logColumns: DataColumn<OptimizationIterationLog>[] = [
    {
      key: 'iter',
      header: 'Iteration',
      render: (l) => <span className="font-mono text-[12px] font-medium">Iter {l.iteration}</span>,
    },
    {
      key: 'cat',
      header: 'Failure Category',
      render: (l) => (
        <Badge tone="neutral" mono>
          {l.failure_category}
        </Badge>
      ),
    },
    {
      key: 'change',
      header: 'Configuration Change',
      render: (l) => <span className="text-[13px] text-[var(--text-primary)]">{l.change_made}</span>,
    },
    {
      key: 'prev',
      header: 'Previous',
      align: 'right',
      render: (l) => (
        <span className="font-mono text-[12px] text-[var(--text-muted)]">{(l.previous_score * 100).toFixed(2)}%</span>
      ),
    },
    {
      key: 'next',
      header: 'New Score',
      align: 'right',
      render: (l) => (
        <div className="inline-flex items-center gap-1.5">
          <ScoreBadge score={l.new_score} />
          <DeltaChip delta={l.score_delta} />
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      align: 'right',
      render: (l) => (
        <Badge tone={l.kept_change ? 'green' : 'red'} dot mono>
          {l.kept_change ? 'Accepted' : 'Reverted'}
        </Badge>
      ),
    },
  ];

  const activeLog = (opt?.logs ?? []).find((l) => l.iteration === selectedLogIter) ?? opt?.logs[0] ?? null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Optimization"
        serif
        actions={
          <>
            <label htmlFor="opt-run-select" className="sr-only">
              Select run
            </label>
            <select
              id="opt-run-select"
              value={selectedRunId}
              onChange={(e) => setSelectedRunId(e.target.value)}
              className="input-base w-auto min-w-[180px] font-mono text-[12.5px]"
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.id}
                </option>
              ))}
            </select>
            <Button variant="primary" loading={rerunMut.isPending} onClick={() => rerunMut.mutate()}>
              <Play className="w-3.5 h-3.5" />
              Run Optimization
            </Button>
          </>
        }
      />

      {opt && (
        <div className="surface-panel grid grid-cols-2 lg:grid-cols-4 divide-y lg:divide-y-0 lg:divide-x divide-[var(--border-subtle)] overflow-hidden">
          <div className="px-5 py-4">
            <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
              Initial Score
            </div>
            <div className="text-[18px] font-mono font-semibold text-[var(--text-primary)] mt-1 tabular-nums">
              {(opt.initial_score * 100).toFixed(2)}%
            </div>
          </div>
          <div className="px-5 py-4 bg-ember-heat">
            <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
              Best Score
            </div>
            <div className="flex items-center gap-2 mt-1">
              <span className="text-[18px] font-mono font-semibold text-[var(--text-primary)] tabular-nums">
                {(opt.best_score * 100).toFixed(2)}%
              </span>
              <span className="text-[11.5px] font-mono text-[var(--text-muted)]">Iter {opt.best_iteration}</span>
            </div>
          </div>
          <div className="px-5 py-4">
            <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
              Net Delta
            </div>
            <div className="mt-1.5">
              <DeltaChip delta={opt.best_score - opt.initial_score} />
            </div>
          </div>
          <div className="px-5 py-4">
            <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
              Iterations
            </div>
            <div className="text-[18px] font-mono font-semibold text-[var(--text-primary)] mt-1 tabular-nums">
              {opt.iterations_executed} / {opt.max_iterations}
            </div>
          </div>
        </div>
      )}

      <Tabs
        activeId={activeTab}
        onChange={(id) => setActiveTab(id as 'iterations' | 'compare')}
        tabs={[
          { id: 'iterations', label: 'Iterations', count: opt?.logs.length ?? 0 },
          { id: 'compare', label: 'Experiment Comparison' },
        ]}
      />

      {activeTab === 'iterations' && opt && (
        <div className="space-y-5">
          <Card title="Score Trajectory" subtitle={opt.stopped_reason}>
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 8, right: 28, left: 4, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={FORGE_CHART.gridStroke} />
                  <XAxis
                    dataKey="name"
                    padding={{ left: 12, right: 12 }}
                    tick={FORGE_CHART.axisTick}
                    stroke={FORGE_CHART.gridStroke}
                  />
                  <YAxis domain={[0, 100]} tick={FORGE_CHART.axisTick} stroke={FORGE_CHART.gridStroke} />
                  <Tooltip contentStyle={FORGE_CHART.tooltipStyle} />
                  <Line
                    type="monotone"
                    dataKey="score"
                    name="Overall (%)"
                    stroke={FORGE_CHART.ember}
                    strokeWidth={2.5}
                    dot={{ r: 4, fill: FORGE_CHART.ember, strokeWidth: 0 }}
                    activeDot={{ r: 6, fill: FORGE_CHART.ember }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <DataTable
            caption="Optimization iterations"
            density="compact"
            columns={logColumns}
            rows={opt.logs}
            rowKey={(l) => String(l.iteration)}
            selectedKey={activeLog ? String(activeLog.iteration) : undefined}
            onRowClick={(l) => setSelectedLogIter(l.iteration)}
            emptyMessage="No mutations needed — Iteration 0 met acceptance criteria."
          />

          {activeLog && (
            <DiffViewer
              title={`Configuration Diff · Iteration ${activeLog.iteration} — ${activeLog.root_cause}`}
              beforeLabel="Before"
              afterLabel="After"
              before={JSON.stringify(activeLog.configuration_before, null, 2)}
              after={JSON.stringify(activeLog.configuration_after, null, 2)}
              maxHeight="340px"
            />
          )}
        </div>
      )}

      {activeTab === 'compare' && (
        <Card
          title="Experiment Comparison"
          action={
            <div className="flex flex-wrap items-center gap-2 text-[12px] font-mono">
              <label htmlFor="exp-base-select" className="text-[var(--text-muted)]">
                Baseline
              </label>
              <select
                id="exp-base-select"
                value={baselineRunId}
                onChange={(e) => setBaselineRunId(e.target.value)}
                className="input-base w-auto h-8 text-[12px] font-mono"
              >
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.id}
                  </option>
                ))}
              </select>
              <span className="text-[var(--text-muted)]">→</span>
              <label htmlFor="exp-cand-select" className="text-[var(--text-muted)]">
                Candidate
              </label>
              <select
                id="exp-cand-select"
                value={candidateRunId}
                onChange={(e) => setCandidateRunId(e.target.value)}
                className="input-base w-auto h-8 text-[12px] font-mono"
              >
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.id}
                  </option>
                ))}
              </select>
            </div>
          }
        >
          {expCompareQuery.isLoading ? (
            <LoadingSkeleton rows={3} />
          ) : reg ? (
            <div className="space-y-5 text-[13px]">
              <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-[8px] bg-[var(--bg-subtle)] border border-[var(--border-subtle)]">
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="font-mono text-[14px] font-semibold text-[var(--text-primary)] tabular-nums">
                    {(reg.baseline_overall_score * 100).toFixed(2)}% → {(reg.candidate_overall_score * 100).toFixed(2)}%
                  </span>
                  <DeltaChip delta={reg.overall_delta} />
                  <Badge tone={reg.same_immutable_dataset ? 'green' : 'amber'} mono>
                    {reg.same_immutable_dataset ? `Dataset ${reg.dataset_hash || 'matched'}` : 'Different dataset'}
                  </Badge>
                  <Badge tone={reg.has_blocking_regression ? 'red' : 'green'} dot mono>
                    {reg.recommendation === 'keep' ? 'Pass' : 'Revert'}
                  </Badge>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {Object.entries(reg.flags).map(([k, triggered]) => (
                    <Badge key={k} tone={triggered ? 'red' : 'neutral'} mono>
                      {k.replace(/_/g, ' ')}
                    </Badge>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-4 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)]">
                  <div className="text-[12px] font-mono uppercase tracking-[0.05em] text-[var(--status-green)] mb-2">
                    Newly passed ({reg.newly_passed_tests.length})
                  </div>
                  {reg.newly_passed_tests.length === 0 ? (
                    <p className="text-[var(--text-muted)]">None</p>
                  ) : (
                    <ul className="space-y-1.5">
                      {reg.newly_passed_tests.map((t) => (
                        <li key={t.test_id} className="text-[var(--text-primary)]">
                          <strong className="font-mono">{t.test_id}</strong> ({t.category}) — {t.question}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="p-4 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)]">
                  <div className="text-[12px] font-mono uppercase tracking-[0.05em] text-[var(--status-red)] mb-2">
                    Regressions ({reg.newly_failed_tests.length})
                  </div>
                  {reg.newly_failed_tests.length === 0 ? (
                    <p className="text-[var(--text-muted)]">No regressions detected.</p>
                  ) : (
                    <ul className="space-y-1.5">
                      {reg.newly_failed_tests.map((t) => (
                        <li key={t.test_id} className="text-[var(--status-red)]">
                          <strong className="font-mono">{t.test_id}</strong> ({t.failure_category}) — {t.failure_reason}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          ) : null}
        </Card>
      )}
    </div>
  );
}
