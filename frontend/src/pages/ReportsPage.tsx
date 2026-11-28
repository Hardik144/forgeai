import { useQuery } from '@tanstack/react-query';
import { Download, Eye, FileCode2, FileText } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../api/client';
import type { ArtifactInfo } from '../api/types';
import { CodeBlock } from '../components/content/CodeBlock';
import { JsonTree } from '../components/content/JsonTree';
import { MarkdownView } from '../components/content/MarkdownView';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { DataTable, type DataColumn } from '../components/ui/DataTable';
import { EmptyState, ErrorBanner, LoadingSkeleton } from '../components/ui/EmptyState';
import { PageHeader } from '../components/ui/PageHeader';

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function ReportsPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const [selectedRunId, setSelectedRunId] = useState('');
  const [selectedArtifact, setSelectedArtifact] = useState<string>('final_report.md');
  const [mdMode, setMdMode] = useState<'rendered' | 'raw'>('rendered');

  const runsQuery = useQuery({
    queryKey: ['project-runs', projectId],
    queryFn: () => api.listProjectRuns(projectId!),
    enabled: Boolean(projectId),
  });

  const runs = runsQuery.data?.runs ?? [];

  useEffect(() => {
    if (!selectedRunId && runs.length > 0) {
      const completed = runs.find((r) => r.status === 'completed');
      setSelectedRunId((completed ?? runs[0]).id);
    }
  }, [runs, selectedRunId]);

  const reportsQuery = useQuery({
    queryKey: ['reports', selectedRunId],
    queryFn: () => api.getReports(selectedRunId),
    enabled: Boolean(selectedRunId),
  });

  const bundle = reportsQuery.data;
  const artifacts = bundle?.artifacts ?? [];

  useEffect(() => {
    if (artifacts.length > 0 && !artifacts.some((a) => a.name === selectedArtifact)) {
      const preferred = artifacts.find((a) => a.name === 'final_report.md') ?? artifacts[0];
      setSelectedArtifact(preferred.name);
    }
  }, [artifacts, selectedArtifact]);

  const artifactTextQuery = useQuery({
    queryKey: ['artifact-text', selectedRunId, selectedArtifact],
    queryFn: () => api.fetchArtifactText(selectedRunId, selectedArtifact),
    enabled: Boolean(selectedRunId && selectedArtifact && artifacts.some((a) => a.name === selectedArtifact)),
  });

  if (runsQuery.isLoading) return <LoadingSkeleton rows={5} />;
  if (runs.length === 0) {
    return (
      <EmptyState
        icon={<FileText className="w-5 h-5" />}
        title="No reports yet"
        description="Run the factory from Overview to generate artifacts and readiness reports."
      />
    );
  }

  const finalReport = bundle?.final_report ?? null;
  const readiness =
    (finalReport?.readiness_status as string | undefined) ||
    runs.find((r) => r.id === selectedRunId)?.readiness_status ||
    '';

  const columns: DataColumn<ArtifactInfo>[] = [
    {
      key: 'name',
      header: 'Artifact',
      render: (a) => (
        <div className="flex items-center gap-2.5">
          {a.name.endsWith('.json') ? (
            <FileCode2 className="w-4 h-4 text-[var(--accent-primary)] shrink-0" />
          ) : (
            <FileText className="w-4 h-4 text-[var(--text-muted)] shrink-0" />
          )}
          <span className="font-mono text-[13px] font-medium text-[var(--text-primary)]">{a.name}</span>
        </div>
      ),
    },
    {
      key: 'type',
      header: 'Type',
      render: (a) => (
        <Badge tone="neutral" mono>
          {a.name.endsWith('.json') ? 'JSON' : 'Markdown'}
        </Badge>
      ),
    },
    {
      key: 'size',
      header: 'Size',
      align: 'right',
      render: (a) => <span className="font-mono text-[12px] text-[var(--text-muted)]">{formatBytes(a.size_bytes)}</span>,
    },
    {
      key: 'created',
      header: 'Generated',
      align: 'right',
      render: (a) => (
        <span className="font-mono text-[12px] text-[var(--text-muted)] whitespace-nowrap">
          {a.created_at ? new Date(a.created_at).toLocaleString() : '—'}
        </span>
      ),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (a) => (
        <div className="inline-flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
          <Button
            variant={selectedArtifact === a.name ? 'primary' : 'secondary'}
            size="sm"
            onClick={() => setSelectedArtifact(a.name)}
          >
            <Eye className="w-3.5 h-3.5" />
            Preview
          </Button>
          <a
            href={api.artifactDownloadUrl(selectedRunId, a.name)}
            download={a.name}
            className="inline-flex items-center gap-1.5 h-7 px-2.5 text-[12px] font-medium rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-raised)] text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors"
          >
            <Download className="w-3.5 h-3.5" />
            Download
          </a>
        </div>
      ),
    },
  ];

  let parsedJson: unknown = null;
  let isJson = selectedArtifact.endsWith('.json');
  if (isJson && artifactTextQuery.data) {
    try {
      parsedJson = JSON.parse(artifactTextQuery.data);
    } catch {
      isJson = false;
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Reports"
        serif
        actions={
          <>
            {readiness && (
              <Badge
                tone={
                  readiness.toLowerCase().includes('remediation')
                    ? 'red'
                    : readiness.toLowerCase().includes('conditional')
                      ? 'amber'
                      : 'green'
                }
                dot
                wrap
              >
                {readiness}
              </Badge>
            )}
            <label htmlFor="reports-run-select" className="sr-only">
              Select run
            </label>
            <select
              id="reports-run-select"
              value={selectedRunId}
              onChange={(e) => setSelectedRunId(e.target.value)}
              className="input-base w-auto min-w-[180px] font-mono text-[12.5px]"
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.id} ({r.status})
                </option>
              ))}
            </select>
          </>
        }
      />

      {reportsQuery.isLoading ? (
        <LoadingSkeleton rows={4} />
      ) : reportsQuery.isError ? (
        <ErrorBanner message={(reportsQuery.error as Error).message} />
      ) : (
        <DataTable
          caption="Run artifacts"
          density="compact"
          columns={columns}
          rows={artifacts}
          rowKey={(a) => a.name}
          selectedKey={selectedArtifact}
          onRowClick={(a) => setSelectedArtifact(a.name)}
          emptyMessage="No artifacts generated for this run."
        />
      )}

      {selectedArtifact && (
        <Card
          title={selectedArtifact}
          action={
            <div className="flex items-center gap-2">
              {!isJson && (
                <div className="inline-flex rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-0.5 text-[11px] font-mono">
                  <button
                    type="button"
                    onClick={() => setMdMode('rendered')}
                    className={`px-2 py-0.5 rounded-[4px] cursor-pointer transition-colors ${
                      mdMode === 'rendered'
                        ? 'bg-[var(--bg-raised)] text-[var(--text-primary)]'
                        : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                    }`}
                  >
                    Rendered
                  </button>
                  <button
                    type="button"
                    onClick={() => setMdMode('raw')}
                    className={`px-2 py-0.5 rounded-[4px] cursor-pointer transition-colors ${
                      mdMode === 'raw'
                        ? 'bg-[var(--bg-raised)] text-[var(--text-primary)]'
                        : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
                    }`}
                  >
                    Raw
                  </button>
                </div>
              )}
              <a
                href={api.artifactDownloadUrl(selectedRunId, selectedArtifact)}
                download={selectedArtifact}
                className="inline-flex items-center gap-1.5 h-7 px-2.5 text-[12px] font-medium rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-raised)] text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors"
              >
                <Download className="w-3.5 h-3.5" />
                Download
              </a>
            </div>
          }
        >
          {artifactTextQuery.isLoading ? (
            <LoadingSkeleton rows={4} />
          ) : artifactTextQuery.isError ? (
            <ErrorBanner message={(artifactTextQuery.error as Error).message} />
          ) : isJson && parsedJson !== null ? (
            <JsonTree data={parsedJson} title={selectedArtifact} defaultExpandedDepth={2} maxHeight="540px" />
          ) : mdMode === 'raw' ? (
            <CodeBlock
              code={artifactTextQuery.data ?? bundle?.final_report_md ?? ''}
              language="markdown"
              title={selectedArtifact}
              maxHeight="540px"
            />
          ) : (
            <div className="bg-[var(--bg-subtle)] border border-[var(--border-subtle)] rounded-[8px] p-5 max-h-[540px] overflow-auto">
              <MarkdownView content={artifactTextQuery.data ?? bundle?.final_report_md ?? ''} />
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
