import { useEffect, useState } from 'react';
import { API_BASE } from '../../api/client';
import type { RunEventItem } from '../../api/types';
import { Badge } from './Badge';
import { StatusDot } from './Primitives';

const PIPELINE_STAGES = [
  { key: 'intake', label: 'Intake' },
  { key: 'groundability', label: 'Groundability' },
  { key: 'agent_generation', label: 'Agent' },
  { key: 'indexing', label: 'Indexing' },
  { key: 'eval_generation', label: 'Evaluations' },
  { key: 'evaluation_and_optimization', label: 'Optimization' },
  { key: 'adversarial_evaluation', label: 'Adversarial' },
  { key: 'reporting', label: 'Reports' },
  { key: 'completed', label: 'Done' },
];

export function RunEventStream({
  runId,
  initialEvents = [],
  active,
  onComplete,
}: {
  runId: string;
  initialEvents?: RunEventItem[];
  active: boolean;
  onComplete?: () => void;
}) {
  const [events, setEvents] = useState<RunEventItem[]>(initialEvents);

  useEffect(() => {
    setEvents(initialEvents);
  }, [runId, initialEvents]);

  useEffect(() => {
    if (!active || !runId) return;

    const es = new EventSource(`${API_BASE}/api/runs/${encodeURIComponent(runId)}/events?stream=true`);
    es.addEventListener('run_event', (evt) => {
      try {
        const parsed = JSON.parse((evt as MessageEvent).data) as RunEventItem;
        setEvents((prev) => (prev.some((p) => p.id === parsed.id) ? prev : [...prev, parsed]));
      } catch {
        // Ignore malformed SSE chunk
      }
    });
    es.addEventListener('done', () => {
      es.close();
      onComplete?.();
    });
    es.onerror = () => {
      es.close();
    };
    return () => {
      es.close();
    };
  }, [runId, active, onComplete]);

  if (events.length === 0) {
    return <p className="text-[13px] text-[var(--text-muted)]">No execution events yet.</p>;
  }

  const reachedStages = new Set(events.map((e) => e.stage));
  const startTime = events[0] ? new Date(events[0].created_at).getTime() : 0;

  return (
    <div className="space-y-3.5">
      <div className="flex flex-wrap items-center gap-1.5" aria-label="Pipeline stages">
        {active && (
          <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-[5px] bg-[var(--accent-soft)] text-[var(--accent-primary)] font-mono text-[11px] mr-1">
            <StatusDot tone="ember" pulse />
            LIVE
          </span>
        )}
        {PIPELINE_STAGES.map((st) => {
          const done = reachedStages.has(st.key) || reachedStages.has('completed');
          return (
            <span
              key={st.key}
              className={`px-2 py-0.5 rounded-[5px] text-[11px] font-mono ${
                done
                  ? 'bg-[var(--status-green-soft)] text-[var(--status-green)] border border-[var(--status-green)]/20'
                  : 'bg-[var(--bg-subtle)] text-[var(--text-muted)] border border-[var(--border-subtle)]'
              }`}
            >
              {st.label}
            </span>
          );
        })}
      </div>

      <ul className="divide-y divide-[var(--border-subtle)] border border-[var(--border-subtle)] rounded-[8px] bg-[var(--bg-subtle)] max-h-64 overflow-y-auto">
        {events.map((ev) => {
          const tMs = new Date(ev.created_at).getTime();
          const elapsedSec = startTime > 0 ? Math.max(0, (tMs - startTime) / 1000).toFixed(1) : '0.0';
          return (
            <li key={ev.id} className="px-3 py-2 flex items-center justify-between gap-3 text-[12.5px]">
              <div className="flex items-center gap-2 min-w-0">
                <Badge tone={ev.level === 'error' ? 'red' : ev.stage === 'completed' ? 'green' : 'accent'} mono>
                  {ev.stage}
                </Badge>
                <span className="text-[var(--text-primary)] truncate">{ev.message}</span>
              </div>
              <span className="text-[11px] font-mono text-[var(--text-muted)] shrink-0 tabular-nums">
                +{elapsedSec}s
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
