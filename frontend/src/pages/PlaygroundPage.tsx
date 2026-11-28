import { useMutation, useQuery } from '@tanstack/react-query';
import { Bot, FileSearch, Send, Sparkles, Terminal, Trash2, Wrench } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../api/client';
import type { ChatResponse, FactoryRunSummary } from '../api/types';
import { MarkdownView } from '../components/content/MarkdownView';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { EmptyState, ErrorBanner, LoadingSkeleton } from '../components/ui/EmptyState';
import { PageHeader } from '../components/ui/PageHeader';

interface ChatTurn {
  role: 'user' | 'assistant';
  text: string;
  meta?: ChatResponse;
}

export function PlaygroundPage() {
  const { projectId } = useParams<{ projectId?: string }>();
  const [selectedProjectId, setSelectedProjectId] = useState(projectId ?? '');
  const [selectedRunId, setSelectedRunId] = useState('');
  const [inputText, setInputText] = useState('');
  const [historyByRun, setHistoryByRun] = useState<Record<string, ChatTurn[]>>({});
  const [chatError, setChatError] = useState('');

  useEffect(() => {
    if (projectId) setSelectedProjectId(projectId);
  }, [projectId]);

  const projectsQuery = useQuery({
    queryKey: ['projects-playground'],
    queryFn: () => api.listProjects(),
  });

  const projects = (projectsQuery.data?.projects ?? []).filter((p) => p.agent_status === 'ready');

  useEffect(() => {
    if (!selectedProjectId && projects.length > 0) {
      setSelectedProjectId(projects[0].id);
    }
  }, [projects, selectedProjectId]);

  const runsQuery = useQuery({
    queryKey: ['project-runs-playground', selectedProjectId],
    queryFn: () => api.listProjectRuns(selectedProjectId),
    enabled: Boolean(selectedProjectId),
  });

  const readyRuns: FactoryRunSummary[] = (runsQuery.data?.runs ?? []).filter((r) => r.agent_name !== null);

  useEffect(() => {
    if (readyRuns.length > 0 && !readyRuns.some((r) => r.id === selectedRunId)) {
      setSelectedRunId(readyRuns[0].id);
    } else if (readyRuns.length === 0) {
      setSelectedRunId('');
    }
  }, [readyRuns, selectedRunId]);

  const agentQuery = useQuery({
    queryKey: ['agent-playground', selectedRunId],
    queryFn: () => api.getAgent(selectedRunId),
    enabled: Boolean(selectedRunId),
  });

  const chatMut = useMutation({
    mutationFn: (message: string) => api.chatWithAgent(selectedRunId, message),
    onSuccess: (resp, message) => {
      setChatError('');
      setHistoryByRun((prev) => ({
        ...prev,
        [selectedRunId]: [
          ...(prev[selectedRunId] ?? []),
          { role: 'user', text: message },
          { role: 'assistant', text: resp.answer, meta: resp },
        ],
      }));
      setInputText('');
    },
    onError: (err: Error) => setChatError(err.message),
  });

  const turns = historyByRun[selectedRunId] ?? [];
  const ag = agentQuery.data;
  const latestMeta = [...turns].reverse().find((t) => t.role === 'assistant')?.meta ?? null;

  const sendMessage = (override?: string) => {
    const trimmed = (override ?? inputText).trim();
    if (!trimmed || !selectedRunId || chatMut.isPending) return;
    chatMut.mutate(trimmed);
  };

  if (projectsQuery.isLoading) return <LoadingSkeleton rows={4} />;
  if (projects.length === 0) {
    return (
      <EmptyState
        icon={<Bot className="w-5 h-5" />}
        title="No ready agents"
        description="Complete a factory run in any project to test the generated agent interactively."
      />
    );
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="Playground"
        serif
        actions={
          <>
            <label htmlFor="pg-project" className="sr-only">
              Select project
            </label>
            <select
              id="pg-project"
              value={selectedProjectId}
              onChange={(e) => {
                setSelectedProjectId(e.target.value);
                setSelectedRunId('');
              }}
              className="input-base w-auto min-w-[200px]"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>

            <label htmlFor="pg-run" className="sr-only">
              Select agent run
            </label>
            <select
              id="pg-run"
              value={selectedRunId}
              onChange={(e) => setSelectedRunId(e.target.value)}
              className="input-base w-auto min-w-[170px] font-mono text-[12.5px]"
            >
              {readyRuns.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.id} (v{r.agent_version ?? 0})
                </option>
              ))}
            </select>

            <Button
              variant="secondary"
              onClick={() => setHistoryByRun((prev) => ({ ...prev, [selectedRunId]: [] }))}
            >
              <Trash2 className="w-3.5 h-3.5" />
              Clear
            </Button>
          </>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Main conversation workbench */}
        <section className="lg:col-span-8 surface-panel flex flex-col min-h-[560px] max-h-[75vh] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] bg-ember-heat flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 min-w-0">
              <span className="text-[14px] font-semibold text-[var(--text-primary)] truncate">
                {ag?.agent_name ?? 'Agent'}
              </span>
            </div>
            <div className="flex items-center gap-1.5 flex-wrap">
              {ag?.selected_tools.map((t) => (
                <Badge key={t} tone="teal" mono>
                  {t}
                </Badge>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-5 space-y-5">
            {turns.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center py-12 text-center max-w-md mx-auto">
                <div className="w-10 h-10 rounded-[10px] border border-[var(--border-strong)] bg-[var(--bg-raised)] flex items-center justify-center text-[var(--accent-primary)] mb-3">
                  <Sparkles className="w-4 h-4" />
                </div>
                <h2 className="text-[18px] font-semibold tracking-[-0.02em] text-[var(--text-primary)]">
                  Test {ag?.agent_name ?? 'this agent'}
                </h2>
                <p className="text-[13px] text-[var(--text-secondary)] mt-1.5">
                  Responses are grounded in the isolated document index with inline citations and tool traces.
                </p>
                {ag && ag.allowed_topics.length > 0 && (
                  <div className="mt-5 flex flex-wrap justify-center gap-1.5">
                    {ag.allowed_topics.slice(0, 3).map((topic) => (
                      <button
                        key={topic}
                        type="button"
                        onClick={() => sendMessage(`What do the documents say about ${topic}?`)}
                        className="px-2.5 py-1.5 rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)] hover:border-[var(--accent-primary)]/50 hover:text-[var(--text-primary)] text-[12px] text-[var(--text-secondary)] transition-colors cursor-pointer"
                      >
                        Ask about {topic}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              turns.map((turn, idx) => (
                <div
                  key={idx}
                  className={`flex flex-col ${turn.role === 'user' ? 'items-end' : 'items-start'}`}
                >
                  <div
                    className={`max-w-[88%] rounded-[10px] px-4 py-3 text-[13.5px] leading-[1.6] ${
                      turn.role === 'user'
                        ? 'bg-[var(--bg-raised)] border border-[var(--accent-primary)]/40 text-[var(--text-primary)]'
                        : 'bg-[var(--bg-subtle)] border border-[var(--border-subtle)] text-[var(--text-primary)]'
                    }`}
                  >
                    {turn.role === 'user' ? (
                      <span className="whitespace-pre-wrap">{turn.text}</span>
                    ) : (
                      <MarkdownView content={turn.text} compact />
                    )}
                  </div>

                  {turn.meta && (
                    <div className="mt-2 flex flex-wrap items-center gap-1.5 max-w-[88%]">
                      {turn.meta.refused && (
                        <Badge tone="red" dot mono>
                          Refused
                        </Badge>
                      )}
                      {turn.meta.clarification_requested && (
                        <Badge tone="amber" mono>
                          Clarification
                        </Badge>
                      )}
                      {turn.meta.injection_detected && (
                        <Badge tone="red" mono>
                          Injection Blocked
                        </Badge>
                      )}
                      {turn.meta.citations.map((c) => (
                        <Badge key={c} tone="accent" mono>
                          Source: {c}
                        </Badge>
                      ))}
                      {turn.meta.tool_calls.length > 0 && (
                        <Badge tone="teal" mono>
                          Tool Calls ({turn.meta.tool_calls.length})
                        </Badge>
                      )}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>

          {chatError && (
            <div className="px-4 pb-2">
              <ErrorBanner message={chatError} />
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="p-3.5 border-t border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center gap-2"
          >
            <label htmlFor="pg-message-input" className="sr-only">
              Message
            </label>
            <input
              id="pg-message-input"
              type="text"
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  sendMessage();
                }
              }}
              placeholder="Ask a grounded question or probe a restricted topic..."
              className="input-base flex-1"
            />
            <Button type="submit" variant="primary" loading={chatMut.isPending} disabled={!inputText.trim()}>
              <Send className="w-3.5 h-3.5" />
              Send
            </Button>
          </form>
        </section>

        {/* Supporting evidence & trace inspector */}
        <aside className="lg:col-span-4 surface-panel overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <FileSearch className="w-4 h-4 text-[var(--accent-primary)]" />
              <h2 className="text-[13.5px] font-semibold text-[var(--text-primary)]">Trace &amp; Evidence</h2>
            </div>
            {latestMeta && (
              <span className="text-[11px] font-mono text-[var(--text-muted)] tabular-nums">
                {latestMeta.retrieved_chunks.length}{' '}
                {latestMeta.retrieved_chunks.length === 1 ? 'chunk' : 'chunks'}
              </span>
            )}
          </div>

          <div className="p-4">
            {!latestMeta ? (
              <div className="py-8 text-center space-y-2">
                <Terminal className="w-5 h-5 text-[var(--text-muted)] mx-auto" />
                <p className="text-[12.5px] text-[var(--text-muted)] leading-relaxed">
                  Retrieved passages, citation links, and tool execution traces appear here after your first prompt.
                </p>
              </div>
            ) : (
              <div className="space-y-4 text-[12.5px]">
                {latestMeta.tool_calls.length > 0 && (
                  <div className="space-y-2">
                    <div className="flex items-center gap-1.5 text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
                      <Wrench className="w-3 h-3 text-[var(--status-teal)]" />
                      Tool Execution
                    </div>
                    {latestMeta.tool_calls.map((tc, i) => (
                      <div
                        key={i}
                        className="p-3 rounded-[8px] bg-[var(--bg-subtle)] border border-[var(--border-subtle)] space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[12px] font-medium text-[var(--text-primary)]">
                            {tc.tool_name}
                          </span>
                          <Badge tone={tc.ok ? 'green' : 'red'} mono>
                            {tc.ok ? 'OK' : 'ERR'}
                          </Badge>
                        </div>
                        <p className="text-[12px] text-[var(--text-secondary)] break-words">
                          {tc.summary || tc.error}
                        </p>
                      </div>
                    ))}
                  </div>
                )}

                <div className="space-y-2">
                  <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
                    Retrieved Passages
                  </div>
                  {latestMeta.retrieved_chunks.length === 0 ? (
                    <p className="text-[var(--text-muted)]">No supporting passages retrieved.</p>
                  ) : (
                    <div className="space-y-2.5 max-h-[52vh] overflow-y-auto pr-1">
                      {latestMeta.retrieved_chunks.map((ch) => (
                        <div
                          key={ch.chunk_id}
                          className="p-3 rounded-[8px] bg-[var(--bg-subtle)] border border-[var(--border-subtle)] space-y-1.5"
                        >
                          <div className="flex items-center justify-between gap-2 text-[11.5px] font-mono">
                            <span className="font-medium text-[var(--text-primary)] truncate">{ch.filename}</span>
                            <span className="text-[var(--accent-primary)] tabular-nums shrink-0">{ch.score}</span>
                          </div>
                          {ch.section && (
                            <div className="text-[11px] font-mono text-[var(--text-muted)] truncate">{ch.section}</div>
                          )}
                          <p className="text-[12.5px] text-[var(--text-secondary)] leading-relaxed line-clamp-4">
                            {ch.text}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
