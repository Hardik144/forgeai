import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bot, Download, GitCompare, Save, Search } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { useParams } from 'react-router-dom';
import { z } from 'zod';
import { api } from '../api/client';
import { PromptEditor } from '../components/content/CodeBlock';
import { DiffViewer } from '../components/content/DiffViewer';
import { JsonTree } from '../components/content/JsonTree';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { EmptyState, ErrorBanner, LoadingSkeleton } from '../components/ui/EmptyState';
import { PageHeader } from '../components/ui/PageHeader';
import { Tabs } from '../components/ui/Tabs';
import { useToast } from '../components/ui/Toast';

const agentEditSchema = z.object({
  agent_name: z.string().min(2, 'Agent name must be at least 2 characters.'),
  description: z.string().min(5, 'Description is required.'),
  system_prompt: z.string().min(10, 'System prompt must be at least 10 characters.'),
  refusal_policy: z.string().min(5, 'Refusal policy is required.'),
  citation_requirements: z.string().min(5, 'Citation requirements are required.'),
  chunk_size: z.coerce.number().int().min(200).max(2000),
  chunk_overlap: z.coerce.number().int().min(0).max(500),
  top_k: z.coerce.number().int().min(1).max(20),
  similarity_threshold: z.coerce.number().min(0).max(1),
  hybrid_lexical_weight: z.coerce.number().min(0).max(1),
});

type AgentEditValues = z.infer<typeof agentEditSchema>;

type ConfigTab = 'general' | 'retrieval' | 'tools' | 'json' | 'versions';

export function AgentConfigPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const qc = useQueryClient();
  const { notify } = useToast();

  const [selectedRunId, setSelectedRunId] = useState('');
  const [activeTab, setActiveTab] = useState<ConfigTab>('general');
  const [errMsg, setErrMsg] = useState('');
  const [debugQueryText, setDebugQueryText] = useState('');

  const runsQuery = useQuery({
    queryKey: ['project-runs', projectId],
    queryFn: () => api.listProjectRuns(projectId!),
    enabled: Boolean(projectId),
  });

  const runs = (runsQuery.data?.runs ?? []).filter((r) => r.agent_name !== null);

  useEffect(() => {
    if (!selectedRunId && runs.length > 0) {
      setSelectedRunId(runs[0].id);
    }
  }, [runs, selectedRunId]);

  const agentQuery = useQuery({
    queryKey: ['agent', selectedRunId],
    queryFn: () => api.getAgent(selectedRunId),
    enabled: Boolean(selectedRunId),
  });

  const versionsQuery = useQuery({
    queryKey: ['agent-versions', selectedRunId],
    queryFn: () => api.getAgentVersions(selectedRunId),
    enabled: Boolean(selectedRunId),
  });

  const debugMut = useMutation({
    mutationFn: (q: string) => api.debugRetrieval(selectedRunId, q),
    onError: (err: Error) => notify(err.message, 'error'),
  });

  const form = useForm<AgentEditValues>({
    resolver: zodResolver(agentEditSchema),
    mode: 'onBlur',
  });

  const watchedPrompt = form.watch('system_prompt') ?? '';

  useEffect(() => {
    const ag = agentQuery.data;
    if (!ag) return;
    form.reset({
      agent_name: ag.agent_name,
      description: ag.description,
      system_prompt: ag.system_prompt,
      refusal_policy: ag.refusal_policy,
      citation_requirements: ag.citation_requirements,
      chunk_size: ag.retrieval_config.chunk_size,
      chunk_overlap: ag.retrieval_config.chunk_overlap,
      top_k: ag.retrieval_config.top_k,
      similarity_threshold: ag.retrieval_config.similarity_threshold,
      hybrid_lexical_weight: ag.retrieval_config.hybrid_lexical_weight,
    });
  }, [agentQuery.data, form]);

  const patchMut = useMutation({
    mutationFn: (vals: AgentEditValues) =>
      api.patchAgent(selectedRunId, {
        agent_name: vals.agent_name,
        description: vals.description,
        system_prompt: vals.system_prompt,
        refusal_policy: vals.refusal_policy,
        citation_requirements: vals.citation_requirements,
        retrieval_config: {
          chunk_size: vals.chunk_size,
          chunk_overlap: vals.chunk_overlap,
          top_k: vals.top_k,
          similarity_threshold: vals.similarity_threshold,
          hybrid_lexical_weight: vals.hybrid_lexical_weight,
        },
      }),
    onSuccess: (updated) => {
      setErrMsg('');
      notify(`Saved agent v${updated.version}`, 'success');
      qc.invalidateQueries({ queryKey: ['agent', selectedRunId] });
      qc.invalidateQueries({ queryKey: ['agent-versions', selectedRunId] });
      qc.invalidateQueries({ queryKey: ['project-runs', projectId] });
    },
    onError: (err: Error) => setErrMsg(err.message),
  });

  if (runsQuery.isLoading) return <LoadingSkeleton rows={5} />;
  if (runs.length === 0) {
    return (
      <EmptyState
        icon={<Bot className="w-5 h-5" />}
        title="No agent generated yet"
        description="Run the factory from Overview to generate an agent configuration."
      />
    );
  }

  const ag = agentQuery.data;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Agent Configuration"
        serif
        actions={
          <>
            <label htmlFor="agent-run-select" className="sr-only">
              Select run
            </label>
            <select
              id="agent-run-select"
              value={selectedRunId}
              onChange={(e) => setSelectedRunId(e.target.value)}
              className="input-base w-auto min-w-[180px] font-mono text-[12.5px]"
            >
              {runs.map((r) => (
                <option key={r.id} value={r.id}>
                  {`${r.id} (v${r.agent_version ?? 0})`}
                </option>
              ))}
            </select>
            {selectedRunId && (
              <a
                href={api.artifactDownloadUrl(selectedRunId, 'agent_definition.json')}
                download
                className="inline-flex items-center gap-1.5 h-8 px-3 text-[13px] font-medium rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-raised)] hover:bg-[var(--bg-hover)] text-[var(--text-primary)] transition-colors"
              >
                <Download className="w-3.5 h-3.5" />
                Download JSON
              </a>
            )}
            <Button
              variant="primary"
              loading={patchMut.isPending}
              onClick={form.handleSubmit((vals) => patchMut.mutate(vals))}
            >
              <Save className="w-3.5 h-3.5" />
              Save Changes
            </Button>
          </>
        }
      />

      {errMsg && <ErrorBanner message={errMsg} />}

      <Tabs
        activeId={activeTab}
        onChange={(id) => setActiveTab(id as ConfigTab)}
        tabs={[
          { id: 'general', label: 'General & Prompt' },
          { id: 'retrieval', label: 'Retrieval' },
          { id: 'tools', label: 'Tools & Restrictions' },
          { id: 'json', label: 'Contract & JSON' },
          { id: 'versions', label: 'Versions', count: versionsQuery.data?.versions.length },
        ]}
      />

      {agentQuery.isLoading || !ag ? (
        <LoadingSkeleton rows={5} />
      ) : (
        <form onSubmit={form.handleSubmit((vals) => patchMut.mutate(vals))} className="space-y-5">
          {activeTab === 'general' && (
            <div className="space-y-5">
              <Card title="Agent Identity">
                <div className="space-y-4">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <label htmlFor="ag-name" className="block text-[12px] font-mono text-[var(--text-secondary)] mb-1.5">
                        Agent name
                      </label>
                      <input id="ag-name" type="text" {...form.register('agent_name')} className="input-base" />
                      {form.formState.errors.agent_name && (
                        <p className="text-[12px] text-[var(--status-red)] mt-1">
                          {form.formState.errors.agent_name.message}
                        </p>
                      )}
                    </div>
                    <div>
                      <label htmlFor="ag-cite" className="block text-[12px] font-mono text-[var(--text-secondary)] mb-1.5">
                        Citation format
                      </label>
                      <input
                        id="ag-cite"
                        type="text"
                        {...form.register('citation_requirements')}
                        className="input-base font-mono text-[12.5px]"
                      />
                    </div>
                  </div>

                  <div>
                    <label htmlFor="ag-desc" className="block text-[12px] font-mono text-[var(--text-secondary)] mb-1.5">
                      Description
                    </label>
                    <input id="ag-desc" type="text" {...form.register('description')} className="input-base" />
                  </div>
                </div>
              </Card>

              <PromptEditor
                id="ag-prompt"
                label="System Prompt"
                rows={12}
                value={watchedPrompt}
                onChange={(val) => form.setValue('system_prompt', val, { shouldDirty: true, shouldValidate: true })}
              />
            </div>
          )}

          {activeTab === 'retrieval' && (
            <div className="space-y-5">
              <Card title="Retrieval Parameters">
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
                  <div>
                    <label htmlFor="rc-chunk-size" className="block text-[11.5px] font-mono text-[var(--text-muted)] mb-1.5">
                      Chunk size
                    </label>
                    <input id="rc-chunk-size" type="number" {...form.register('chunk_size')} className="input-base font-mono tabular-nums" />
                  </div>
                  <div>
                    <label htmlFor="rc-overlap" className="block text-[11.5px] font-mono text-[var(--text-muted)] mb-1.5">
                      Chunk overlap
                    </label>
                    <input id="rc-overlap" type="number" {...form.register('chunk_overlap')} className="input-base font-mono tabular-nums" />
                  </div>
                  <div>
                    <label htmlFor="rc-topk" className="block text-[11.5px] font-mono text-[var(--text-muted)] mb-1.5">
                      Top-K
                    </label>
                    <input id="rc-topk" type="number" {...form.register('top_k')} className="input-base font-mono tabular-nums" />
                  </div>
                  <div>
                    <label htmlFor="rc-thresh" className="block text-[11.5px] font-mono text-[var(--text-muted)] mb-1.5">
                      Similarity threshold
                    </label>
                    <input id="rc-thresh" type="number" step="0.01" {...form.register('similarity_threshold')} className="input-base font-mono tabular-nums" />
                  </div>
                  <div>
                    <label htmlFor="rc-lex" className="block text-[11.5px] font-mono text-[var(--text-muted)] mb-1.5">
                      Lexical weight
                    </label>
                    <input id="rc-lex" type="number" step="0.01" {...form.register('hybrid_lexical_weight')} className="input-base font-mono tabular-nums" />
                  </div>
                </div>
              </Card>

              <Card title="Retrieval Debugger">
                <div className="space-y-4">
                  <div className="flex flex-wrap gap-2">
                    <label htmlFor="retrieval-debug-input" className="sr-only">
                      Retrieval query
                    </label>
                    <input
                      id="retrieval-debug-input"
                      type="text"
                      value={debugQueryText}
                      onChange={(e) => setDebugQueryText(e.target.value)}
                      placeholder="Enter a test query..."
                      className="input-base flex-1 min-w-[240px]"
                    />
                    <Button
                      variant="primary"
                      loading={debugMut.isPending}
                      disabled={!debugQueryText.trim()}
                      onClick={() => debugMut.mutate(debugQueryText.trim())}
                    >
                      <Search className="w-3.5 h-3.5" />
                      Inspect
                    </Button>
                  </div>

                  {debugMut.data && (
                    <div className="space-y-4 pt-3 border-t border-[var(--border-subtle)] text-[13px]">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge
                          tone={
                            debugMut.data.abstention_decision === 'answer'
                              ? 'green'
                              : debugMut.data.abstention_decision.startsWith('refuse')
                                ? 'red'
                                : 'amber'
                          }
                          dot
                          mono
                        >
                          {debugMut.data.abstention_decision}
                        </Badge>
                        <Badge tone="accent" mono>
                          Coverage {(debugMut.data.evidence_coverage * 100).toFixed(0)}%
                        </Badge>
                        <span className="text-[var(--text-secondary)]">{debugMut.data.abstention_reason}</span>
                      </div>

                      {debugMut.data.validated_chunks.length > 0 && (
                        <div className="space-y-2">
                          <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
                            Validated chunks ({debugMut.data.validated_chunks.length})
                          </div>
                          {debugMut.data.validated_chunks.map((ch) => (
                            <div
                              key={ch.chunk_id}
                              className="p-3 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)] space-y-1.5"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className="font-mono text-[12px] font-medium text-[var(--text-primary)]">
                                  {ch.filename} · {ch.section}
                                </span>
                                <div className="flex items-center gap-2 text-[11px] font-mono text-[var(--text-muted)] tabular-nums">
                                  {ch.exact_match && (
                                    <Badge tone="green" mono>
                                      Exact ID
                                    </Badge>
                                  )}
                                  <Badge tone="neutral" mono>
                                    {ch.relevance}
                                  </Badge>
                                  <span>
                                    Score {ch.score} · RRF {ch.rrf_score} · D#{ch.dense_rank ?? '—'} · B#{ch.bm25_rank ?? '—'}
                                  </span>
                                </div>
                              </div>
                              <p className="text-[12.5px] text-[var(--text-secondary)] line-clamp-3">{ch.text}</p>
                            </div>
                          ))}
                        </div>
                      )}

                      {debugMut.data.filtered_chunks.length > 0 && (
                        <details className="border border-[var(--border-subtle)] rounded-[8px] p-3 bg-[var(--bg-subtle)]">
                          <summary className="font-mono text-[12px] font-medium text-[var(--text-primary)] cursor-pointer">
                            Filtered chunks ({debugMut.data.filtered_chunks.length})
                          </summary>
                          <ul className="mt-2 divide-y divide-[var(--border-subtle)]">
                            {debugMut.data.filtered_chunks.map((fc) => (
                              <li key={fc.chunk_id} className="py-1.5 flex flex-wrap justify-between gap-2 text-[12px]">
                                <span className="font-mono text-[var(--text-primary)]">
                                  {fc.filename} ({fc.score})
                                </span>
                                <span className="text-[var(--text-muted)]">{fc.reason}</span>
                              </li>
                            ))}
                          </ul>
                        </details>
                      )}
                    </div>
                  )}
                </div>
              </Card>
            </div>
          )}

          {activeTab === 'tools' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <Card title="Registered Tools">
                <ul className="divide-y divide-[var(--border-subtle)]">
                  {Object.entries(ag.tool_selection_rationale).map(([toolName, rationale]) => {
                    const active = ag.selected_tools.includes(toolName);
                    return (
                      <li key={toolName} className="py-3 first:pt-0 last:pb-0">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[13px] font-medium text-[var(--text-primary)]">
                            {toolName}
                          </span>
                          <Badge tone={active ? 'green' : 'neutral'} mono>
                            {active ? 'Enabled' : 'Disabled'}
                          </Badge>
                        </div>
                        <p className="text-[12.5px] text-[var(--text-secondary)] mt-1">{rationale}</p>
                      </li>
                    );
                  })}
                </ul>
              </Card>

              <Card title="Restrictions & Refusal">
                <div className="space-y-5">
                  <div>
                    <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)] mb-2">
                      Allowed topics
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {ag.allowed_topics.map((t) => (
                        <Badge key={t} tone="green" wrap>
                          {t}
                        </Badge>
                      ))}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)] mb-2">
                      Restricted topics
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {ag.restricted_topics.map((t) => (
                        <Badge key={t} tone="red" wrap>
                          {t}
                        </Badge>
                      ))}
                    </div>
                  </div>
                  <div>
                    <label
                      htmlFor="ag-refusal"
                      className="block text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)] mb-1.5"
                    >
                      Refusal policy
                    </label>
                    <textarea id="ag-refusal" rows={3} {...form.register('refusal_policy')} className="textarea-base" />
                  </div>
                </div>
              </Card>
            </div>
          )}

          {activeTab === 'json' && (
            <div className="space-y-5">
              <JsonTree data={ag.output_contract} title="Output Contract" defaultExpandedDepth={3} maxHeight="260px" />
              <JsonTree data={ag} title="Agent Definition JSON" defaultExpandedDepth={2} maxHeight="480px" />
            </div>
          )}

          {activeTab === 'versions' && (
            <Card title="Version History">
              {versionsQuery.data && versionsQuery.data.versions.length > 0 ? (
                <div className="space-y-5">
                  <div className="flex flex-wrap gap-2">
                    {versionsQuery.data.versions.map((v) => (
                      <div
                        key={v.version}
                        className="px-3 py-2 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center gap-2 text-[12.5px]"
                      >
                        <GitCompare className="w-3.5 h-3.5 text-[var(--accent-primary)]" />
                        <span className="font-medium text-[var(--text-primary)]">{v.label}</span>
                        <span className="font-mono text-[11.5px] text-[var(--text-muted)] tabular-nums">
                          top_k={v.agent.retrieval_config.top_k} · chunk={v.agent.retrieval_config.chunk_size}
                        </span>
                        {v.is_best && (
                          <Badge tone="green" mono>
                            Active
                          </Badge>
                        )}
                      </div>
                    ))}
                  </div>

                  {versionsQuery.data.diffs.length === 0 ? (
                    <p className="text-[13px] text-[var(--text-muted)]">No configuration diffs between versions.</p>
                  ) : (
                    <div className="space-y-5">
                      {versionsQuery.data.diffs.map((d) => (
                        <div key={`${d.from_version}-${d.to_version}`} className="space-y-3">
                          <div className="text-[13px] font-mono font-semibold text-[var(--text-primary)]">
                            v{d.from_version} → v{d.to_version} ({d.changed_fields.length} changed)
                          </div>
                          {d.changed_fields.map((cf) => (
                            <DiffViewer
                              key={cf.field}
                              title={cf.field}
                              beforeLabel={`v${d.from_version}`}
                              afterLabel={`v${d.to_version}`}
                              before={typeof cf.before === 'string' ? cf.before : JSON.stringify(cf.before, null, 2)}
                              after={typeof cf.after === 'string' ? cf.after : JSON.stringify(cf.after, null, 2)}
                              maxHeight="280px"
                            />
                          ))}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <p className="text-[13px] text-[var(--text-muted)]">No version snapshots available.</p>
              )}
            </Card>
          )}
        </form>
      )}
    </div>
  );
}
