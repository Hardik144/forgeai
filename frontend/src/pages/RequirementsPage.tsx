import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Save, ShieldCheck, Sparkles } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../api/client';
import type { GroundabilityItem } from '../api/types';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { DataTable, type DataColumn } from '../components/ui/DataTable';
import { EmptyState, ErrorBanner, LoadingSkeleton } from '../components/ui/EmptyState';
import { PageHeader } from '../components/ui/PageHeader';
import { ProgressRing, ScoreBadge } from '../components/ui/Primitives';
import { Tabs } from '../components/ui/Tabs';
import { useToast } from '../components/ui/Toast';

export function RequirementsPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const qc = useQueryClient();
  const { notify } = useToast();

  const [activeTab, setActiveTab] = useState<'intake' | 'groundability' | 'scope'>('intake');
  const [briefInput, setBriefInput] = useState('');
  const [answerMap, setAnswerMap] = useState<Record<string, string>>({});
  const [extraRestricted, setExtraRestricted] = useState('');
  const [scopeEdit, setScopeEdit] = useState('');
  const [audienceEdit, setAudienceEdit] = useState('');
  const [toneEdit, setToneEdit] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  const reqQuery = useQuery({
    queryKey: ['requirements', projectId],
    queryFn: () => api.getRequirements(projectId!),
    enabled: Boolean(projectId),
  });

  useEffect(() => {
    const data = reqQuery.data;
    if (!data) return;
    setBriefInput(data.business_brief || '');
    const map: Record<string, string> = {};
    for (const q of data.questions) {
      const existingAns = data.answers.find((a) => a.question_id === q.question_id)?.answer;
      map[q.question_id] = existingAns ?? q.suggested_options[0] ?? '';
    }
    setAnswerMap(map);
    if (data.requirements) {
      setScopeEdit(data.requirements.scope);
      setAudienceEdit(data.requirements.audience);
      setToneEdit(data.requirements.tone);
    }
  }, [reqQuery.data]);

  const intakeMut = useMutation({
    mutationFn: () => api.startIntake(projectId!, briefInput),
    onSuccess: () => {
      setErrorMsg('');
      notify('Clarification questions generated', 'success');
      qc.invalidateQueries({ queryKey: ['requirements', projectId] });
      qc.invalidateQueries({ queryKey: ['project', projectId] });
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const clarifyMut = useMutation({
    mutationFn: () => {
      const questions = reqQuery.data?.questions ?? [];
      const answers = questions.map((q) => ({
        question_id: q.question_id,
        answer: answerMap[q.question_id] ?? '',
      }));
      const extra = extraRestricted
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      return api.submitClarifications(projectId!, answers, extra);
    },
    onSuccess: () => {
      setErrorMsg('');
      notify('Requirements and groundability updated', 'success');
      qc.invalidateQueries({ queryKey: ['requirements', projectId] });
      qc.invalidateQueries({ queryKey: ['project', projectId] });
      setActiveTab('groundability');
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  const patchMut = useMutation({
    mutationFn: () =>
      api.patchRequirements(projectId!, {
        scope: scopeEdit,
        audience: audienceEdit,
        tone: toneEdit,
      }),
    onSuccess: () => {
      setErrorMsg('');
      notify('Scope updated', 'success');
      qc.invalidateQueries({ queryKey: ['requirements', projectId] });
    },
    onError: (err: Error) => setErrorMsg(err.message),
  });

  if (reqQuery.isLoading) return <LoadingSkeleton rows={5} />;
  if (reqQuery.isError) return <ErrorBanner message={(reqQuery.error as Error).message} />;

  const data = reqQuery.data;
  const req = data?.requirements ?? null;
  const gr = data?.groundability_report ?? null;

  const grColumns: DataColumn<GroundabilityItem>[] = [
    {
      key: 'req',
      header: 'Requirement',
      render: (item) => (
        <div className="space-y-1">
          <div className="text-[13.5px] font-medium text-[var(--text-primary)]">{item.requirement}</div>
          {item.gaps && <div className="text-[12.5px] text-[var(--text-secondary)]">{item.gaps}</div>}
          {item.evidence_snippets.length > 0 && (
            <details className="text-[12px] text-[var(--text-muted)]">
              <summary className="cursor-pointer font-mono text-[11.5px] hover:text-[var(--text-primary)]">
                Supporting evidence ({item.evidence_snippets.length})
              </summary>
              <ul className="mt-1.5 space-y-1 pl-3 border-l-2 border-[var(--accent-primary)]/40">
                {item.evidence_snippets.map((sn, i) => (
                  <li key={i} className="text-[var(--text-secondary)]">
                    {sn}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (item) => (
        <Badge
          tone={item.status === 'supported' ? 'green' : item.status === 'partially_supported' ? 'amber' : 'red'}
          dot
          mono
        >
          {item.status === 'supported'
            ? 'Supported'
            : item.status === 'partially_supported'
              ? 'Partial'
              : 'Unsupported'}
        </Badge>
      ),
    },
    {
      key: 'conf',
      header: 'Confidence',
      align: 'right',
      render: (item) => <ScoreBadge score={item.confidence} />,
    },
    {
      key: 'docs',
      header: 'Sources',
      render: (item) => (
        <span className="font-mono text-[12px] text-[var(--text-secondary)]">
          {item.supporting_documents.length > 0 ? item.supporting_documents.join(', ') : 'None'}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Requirements"
        serif
        actions={
          <Button variant="primary" loading={intakeMut.isPending} onClick={() => intakeMut.mutate()}>
            <Sparkles className="w-3.5 h-3.5" />
            Generate Questions
          </Button>
        }
      />

      {errorMsg && <ErrorBanner message={errorMsg} />}

      <Tabs
        activeId={activeTab}
        onChange={(id) => setActiveTab(id as 'intake' | 'groundability' | 'scope')}
        tabs={[
          { id: 'intake', label: 'Brief & Clarifications', count: data?.questions.length ?? 0 },
          { id: 'groundability', label: 'Groundability', count: gr?.items.length ?? 0 },
          { id: 'scope', label: 'Scope & Boundaries' },
        ]}
      />

      {activeTab === 'intake' && (
        <div className="space-y-5">
          <Card title="Business Brief">
            <div className="space-y-3">
              <label htmlFor="req-brief" className="sr-only">
                Business brief
              </label>
              <textarea
                id="req-brief"
                rows={3}
                value={briefInput}
                onChange={(e) => setBriefInput(e.target.value)}
                className="textarea-base"
              />
            </div>
          </Card>

          {data && data.questions.length > 0 && (
            <Card
              title="Clarification Questions"
              action={
                <Button variant="primary" size="sm" loading={clarifyMut.isPending} onClick={() => clarifyMut.mutate()}>
                  <Save className="w-3.5 h-3.5" />
                  Save Answers
                </Button>
              }
            >
              <div className="space-y-5">
                {data.questions.map((q) => (
                  <div key={q.question_id} className="space-y-1.5">
                    <label
                      htmlFor={`clar-${q.question_id}`}
                      className="block text-[13.5px] font-medium text-[var(--text-primary)]"
                    >
                      {q.question}
                    </label>
                    <input
                      id={`clar-${q.question_id}`}
                      type="text"
                      value={answerMap[q.question_id] ?? ''}
                      onChange={(e) => setAnswerMap((prev) => ({ ...prev, [q.question_id]: e.target.value }))}
                      className="input-base"
                    />
                  </div>
                ))}

                <div className="pt-3 border-t border-[var(--border-subtle)]">
                  <label
                    htmlFor="extra-restricted"
                    className="block text-[12px] font-mono text-[var(--text-secondary)] mb-1.5"
                  >
                    Additional restricted topics (comma-separated)
                  </label>
                  <input
                    id="extra-restricted"
                    type="text"
                    value={extraRestricted}
                    onChange={(e) => setExtraRestricted(e.target.value)}
                    placeholder="e.g. executive salaries, private customer billing"
                    className="input-base"
                  />
                </div>
              </div>
            </Card>
          )}
        </div>
      )}

      {activeTab === 'groundability' && (
        <div className="space-y-5">
          {gr ? (
            <>
              <div className="surface-panel p-4 flex flex-wrap items-center justify-between gap-4 bg-ember-heat">
                <div className="flex items-center gap-3.5">
                  <ProgressRing value={gr.overall_groundability_score} size={48} strokeWidth={4.5} />
                  <div>
                    <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
                      Corpus Coverage
                    </div>
                    <div className="text-[18px] font-mono font-semibold text-[var(--text-primary)] tabular-nums">
                      {(gr.overall_groundability_score * 100).toFixed(0)}%
                    </div>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="green" dot mono>
                    Supported: {gr.supported_count}
                  </Badge>
                  <Badge tone="amber" dot mono>
                    Partial: {gr.partially_supported_count}
                  </Badge>
                  <Badge tone="red" dot mono>
                    Unsupported: {gr.unsupported_count}
                  </Badge>
                </div>
              </div>

              <DataTable
                caption="Groundability analysis"
                columns={grColumns}
                rows={gr.items}
                rowKey={(it) => it.requirement}
              />
            </>
          ) : (
            <EmptyState
              icon={<ShieldCheck className="w-5 h-5" />}
              title="No groundability report yet"
              description="Generate clarification questions and save answers to check corpus coverage."
            />
          )}
        </div>
      )}

      {activeTab === 'scope' && (
        <div>
          {req ? (
            <Card
              title="Scope & Boundaries"
              action={
                <Button variant="primary" size="sm" loading={patchMut.isPending} onClick={() => patchMut.mutate()}>
                  <Save className="w-3.5 h-3.5" />
                  Save Changes
                </Button>
              }
            >
              <div className="space-y-5">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div>
                    <label
                      htmlFor="req-audience"
                      className="block text-[12px] font-mono text-[var(--text-secondary)] mb-1.5"
                    >
                      Audience
                    </label>
                    <input
                      id="req-audience"
                      type="text"
                      value={audienceEdit}
                      onChange={(e) => setAudienceEdit(e.target.value)}
                      className="input-base"
                    />
                  </div>
                  <div>
                    <label htmlFor="req-tone" className="block text-[12px] font-mono text-[var(--text-secondary)] mb-1.5">
                      Tone
                    </label>
                    <input
                      id="req-tone"
                      type="text"
                      value={toneEdit}
                      onChange={(e) => setToneEdit(e.target.value)}
                      className="input-base"
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="req-scope" className="block text-[12px] font-mono text-[var(--text-secondary)] mb-1.5">
                    Scope
                  </label>
                  <textarea
                    id="req-scope"
                    rows={3}
                    value={scopeEdit}
                    onChange={(e) => setScopeEdit(e.target.value)}
                    className="textarea-base"
                  />
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-6 pt-3 border-t border-[var(--border-subtle)]">
                  <div>
                    <div className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)] mb-2">
                      Allowed topics
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {req.must_answer_topics.map((t) => (
                        <Badge key={t} tone="green">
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
                      {req.must_refuse_topics.map((t) => (
                        <Badge key={t} tone="red">
                          {t}
                        </Badge>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </Card>
          ) : (
            <EmptyState
              icon={<ShieldCheck className="w-5 h-5" />}
              title="No structured requirements yet"
              description="Complete the Brief & Clarifications tab to generate structured requirements."
            />
          )}
        </div>
      )}
    </div>
  );
}
