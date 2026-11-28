import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Play } from 'lucide-react';
import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { api } from '../api/client';
import type { FactoryRunSummary } from '../api/types';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { DataTable, type DataColumn } from '../components/ui/DataTable';
import { ErrorBanner, LoadingSkeleton } from '../components/ui/EmptyState';
import { PageHeader } from '../components/ui/PageHeader';
import { DeltaChip, ProgressRing, ScoreBadge, Sparkline } from '../components/ui/Primitives';
import { RunEventStream } from '../components/ui/RunEventStream';
import { useToast } from '../components/ui/Toast';

export function ProjectOverviewPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const qc = useQueryClient();
  const { notify } = useToast();
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState('');

  const projectQuery = useQuery({
    queryKey: ['project', projectId],
    queryFn: () => api.getProject(projectId!),
    enabled: Boolean(projectId),
    refetchInterval: (q) => {
      const runs = q.state.data?.runs ?? [];
      return runs.some((r) => r.status === 'running' || r.status === 'queued') ? 2000 : false;
    },
  });

  const startRunMut = useMutation({
    mutationFn: () => api.startRun(projectId!, true),
    onSuccess: (run) => {
      setErrorMsg('');
      setActiveRunId(run.id);
      notify(`Started run ${run.id}`, 'info');
      qc.invalidateQueries({ queryKey: ['project', projectId] });
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  if (projectQuery.isLoading) return <LoadingSkeleton rows={5} />;
  if (projectQuery.isError || !projectQuery.data) {
    return <ErrorBanner message={`Failed to load project: ${(projectQuery.error as Error)?.message}`} />;
  }

  const project = projectQuery.data;
  const latestRun = project.runs[0] ?? null;
  const streamRunId = activeRunId ?? latestRun?.id ?? null;
  const isRunning = Boolean(latestRun && (latestRun.status === 'running' || latestRun.status === 'queued'));

  const scoreHistory = project.runs
    .slice()
    .reverse()
    .map((r) => r.best_score)
    .filter((s): s is number => s !== null && s !== undefined);

  const runColumns: DataColumn<FactoryRunSummary>[] = [
    {
      key: 'id',
      header: 'Run',
      render: (r) => <span className="font-mono text-[12.5px] font-medium text-[var(--text-primary)]">{r.id}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => (
        <Badge tone={r.status === 'completed' ? 'green' : r.status === 'failed' ? 'red' : 'accent'} dot mono>
          {r.status}
        </Badge>
      ),
    },
    {
      key: 'score',
      header: 'Score',
      align: 'right',
      render: (r) =>
        r.best_score !== null ? (
          <div className="inline-flex items-center gap-1.5 whitespace-nowrap">
            {r.initial_score !== null && (
              <span className="font-mono text-[11.5px] text-[var(--text-muted)] tabular-nums">
                {(r.initial_score * 100).toFixed(1)}% →
              </span>
            )}
            <ScoreBadge score={r.best_score} />
          </div>
        ) : (
          <span className="font-mono text-[12px] text-[var(--text-muted)]">—</span>
        ),
    },
    {
      key: 'evals',
      header: 'Passed',
      align: 'right',
      render: (r) => (
        <span className="font-mono text-[12px] text-[var(--text-secondary)] tabular-nums">
          {r.eval_total ? `${r.eval_passed}/${r.eval_total}` : '—'}
        </span>
      ),
    },
    {
      key: 'readiness',
      header: 'Readiness',
      render: (r) => <span className="text-[12.5px] text-[var(--text-secondary)]">{r.readiness_status || '—'}</span>,
    },
  ];

  const latestDelta =
    latestRun && latestRun.best_score !== null && latestRun.initial_score !== null
      ? latestRun.best_score - latestRun.initial_score
      : null;

  return (
    <div className="space-y-5">
      <PageHeader
        title={project.name}
        serif
        description={project.business_brief}
        actions={
          <Button
            variant="primary"
            loading={startRunMut.isPending || isRunning}
            disabled={project.document_count === 0}
            onClick={() => startRunMut.mutate()}
          >
            <Play className="w-3.5 h-3.5" />
            {isRunning ? 'Running...' : 'Run Factory'}
          </Button>
        }
      />

      {errorMsg && <ErrorBanner message={errorMsg} />}

      {project.document_count === 0 && (
        <div className="bg-[var(--status-amber-soft)] border border-[var(--status-amber)]/30 text-[var(--status-amber)] text-[13px] px-4 py-3 rounded-[8px] flex items-center justify-between gap-4">
          <span>Upload at least one document to start a factory run.</span>
          <Link
            to={`/projects/${project.id}/knowledge-base`}
            className="font-medium text-[var(--accent-primary)] hover:underline shrink-0"
          >
            Upload documents
          </Link>
        </div>
      )}

      {/* Forge Instrument Cockpit Strip */}
      <div className="surface-panel overflow-hidden grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-[var(--border-subtle)]">
        {/* Highlighted score gauge */}
        <Link
          to={`/projects/${project.id}/evaluations`}
          className="lg:col-span-4 p-5 bg-ember-heat hover:bg-[var(--bg-hover)]/40 transition-colors flex items-center justify-between gap-4 group"
        >
          <div className="flex items-center gap-4 min-w-0">
            <ProgressRing value={latestRun?.best_score ?? 0} size={56} strokeWidth={5} />
            <div className="min-w-0">
              <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
                Latest Score
              </div>
              <div className="flex items-center gap-2 mt-0.5">
                <span className="text-[20px] font-mono font-semibold text-[var(--text-primary)] tabular-nums">
                  {latestRun?.best_score !== null && latestRun?.best_score !== undefined
                    ? `${(latestRun.best_score * 100).toFixed(1)}%`
                    : '—'}
                </span>
                {latestDelta !== null && <DeltaChip delta={latestDelta} />}
              </div>
              <div className="text-[11.5px] font-mono text-[var(--text-secondary)] tabular-nums mt-0.5">
                {latestRun?.eval_total ? `${latestRun.eval_passed}/${latestRun.eval_total} tests passed` : 'No evals yet'}
              </div>
            </div>
          </div>
          {scoreHistory.length >= 2 && <Sparkline values={scoreHistory} width={64} height={24} />}
        </Link>

        {/* 3 linked stage tiles */}
        <div className="lg:col-span-8 grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-[var(--border-subtle)]">
          {[
            {
              label: 'Documents',
              value: String(project.document_count),
              to: `/projects/${project.id}/knowledge-base`,
            },
            {
              label: 'Requirements',
              value: project.has_requirements ? 'Ready' : 'Pending',
              to: `/projects/${project.id}/requirements`,
            },
            {
              label: 'Agent',
              value: project.latest_agent_name ?? 'Not built',
              to: `/projects/${project.id}/agent`,
            },
          ].map((item) => (
            <Link
              key={item.label}
              to={item.to}
              className="p-5 hover:bg-[var(--bg-hover)]/40 transition-colors group flex flex-col justify-between"
            >
              <div className="flex items-center justify-between text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
                <span>{item.label}</span>
              </div>
              <div className="mt-2">
                <div className="text-[16px] font-semibold text-[var(--text-primary)] truncate tabular-nums">
                  {item.value}
                </div>
              </div>
            </Link>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <div className="lg:col-span-7">
          <Card
            title="Factory Runs"
            action={
              latestRun && (
                <Link
                  to={`/projects/${project.id}/reports`}
                  className="text-[12px] font-mono text-[var(--accent-primary)] hover:underline"
                >
                  Artifacts
                </Link>
              )
            }
            noPadding
          >
            <div className="p-4">
              <DataTable
                caption="Factory runs"
                density="compact"
                columns={runColumns}
                rows={project.runs}
                rowKey={(r) => r.id}
                selectedKey={streamRunId ?? undefined}
                onRowClick={(r) => setActiveRunId(r.id)}
                emptyMessage="No runs yet."
              />
            </div>
          </Card>
        </div>

        <div className="lg:col-span-5">
          <Card title="Execution Stream" subtitle={streamRunId ?? undefined}>
            {streamRunId ? (
              <RunEventStream
                runId={streamRunId}
                initialEvents={project.recent_events.filter((e) => e.run_id === streamRunId).slice().reverse()}
                active={isRunning}
                onComplete={() => qc.invalidateQueries({ queryKey: ['project', projectId] })}
              />
            ) : (
              <p className="text-[13px] text-[var(--text-muted)]">Run the factory to view live stage events.</p>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
