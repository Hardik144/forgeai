import { Check } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';

export type StatusTone = 'success' | 'warn' | 'danger' | 'ember' | 'info' | 'muted';

const STATUS_DOT_COLOR: Record<StatusTone, string> = {
  success: 'bg-[var(--status-success)]',
  warn: 'bg-[var(--status-warn)]',
  danger: 'bg-[var(--status-danger)]',
  ember: 'bg-[var(--accent-primary)]',
  info: 'bg-[var(--status-info)]',
  muted: 'bg-[var(--text-muted)]',
};

export function StatusDot({
  tone = 'muted',
  pulse = false,
  label,
}: {
  tone?: StatusTone;
  pulse?: boolean;
  label?: string;
}) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="relative inline-flex w-2 h-2 shrink-0">
        {pulse && (
          <span
            className={`animate-ping absolute inline-flex h-full w-full rounded-full opacity-75 ${STATUS_DOT_COLOR[tone]}`}
          />
        )}
        <span className={`relative inline-flex rounded-full w-2 h-2 ${STATUS_DOT_COLOR[tone]}`} />
      </span>
      {label && <span className="text-[12px] text-[var(--text-secondary)]">{label}</span>}
    </span>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="inline-flex items-center justify-center px-1.5 py-0.5 text-[11px] leading-none font-mono font-medium text-[var(--text-secondary)] bg-[var(--bg-subtle)] border border-[var(--border-strong)] rounded-[4px] shadow-[inset_0_-1px_0_rgba(0,0,0,0.25)]">
      {children}
    </kbd>
  );
}

export function ScoreBadge({
  score,
  threshold = 0.85,
  size = 'md',
}: {
  score: number | null | undefined;
  threshold?: number;
  size?: 'sm' | 'md' | 'lg';
}) {
  if (score === null || score === undefined) {
    return <span className="font-mono text-[12px] text-[var(--text-muted)]">—</span>;
  }
  const pct = score <= 1 ? score * 100 : score;
  const toneClass =
    pct >= threshold * 100
      ? 'text-[var(--status-success)] bg-[var(--status-success-bg)]'
      : pct >= 70
        ? 'text-[var(--status-warn)] bg-[var(--status-warn-bg)]'
        : 'text-[var(--status-danger)] bg-[var(--status-danger-bg)]';

  const sizeClass =
    size === 'lg'
      ? 'px-2.5 py-1 text-[15px] font-semibold'
      : size === 'sm'
        ? 'px-1.5 py-0.5 text-[11px]'
        : 'px-2 py-0.5 text-[12px] font-medium';

  return (
    <span className={`inline-flex items-center font-mono tabular-nums rounded-[6px] ${sizeClass} ${toneClass}`}>
      {pct.toFixed(1)}%
    </span>
  );
}

export function DeltaChip({ delta, isPercent = true }: { delta: number; isPercent?: boolean }) {
  const val = isPercent && Math.abs(delta) <= 1 ? delta * 100 : delta;
  const isPos = val > 0.01;
  const isNeg = val < -0.01;
  const color = isPos
    ? 'text-[var(--status-success)] bg-[var(--status-success-bg)]'
    : isNeg
      ? 'text-[var(--status-danger)] bg-[var(--status-danger-bg)]'
      : 'text-[var(--text-muted)] bg-[var(--bg-subtle)]';

  return (
    <span className={`inline-flex items-center px-1.5 py-0.5 rounded-[5px] font-mono text-[11px] tabular-nums ${color}`}>
      {isPos ? '+' : ''}
      {val.toFixed(1)}
      {isPercent ? '%' : ''}
    </span>
  );
}

export function Sparkline({
  values,
  width = 76,
  height = 22,
}: {
  values: number[];
  width?: number;
  height?: number;
}) {
  if (!values || values.length === 0) return null;
  const pts = values.length === 1 ? [values[0], values[0]] : values;
  const min = Math.min(...pts, 0.5);
  const max = Math.max(...pts, 1.0);
  const span = Math.max(0.05, max - min);

  const coords = pts.map((v, i) => {
    const x = (i / (pts.length - 1)) * (width - 4) + 2;
    const y = height - 3 - ((v - min) / span) * (height - 6);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });

  return (
    <svg width={width} height={height} className="overflow-visible" aria-hidden="true">
      <polyline
        fill="none"
        stroke="var(--accent-primary)"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={coords.join(' ')}
      />
    </svg>
  );
}

export function ProgressRing({
  value,
  size = 72,
  strokeWidth = 6,
}: {
  value: number;
  size?: number;
  strokeWidth?: number;
}) {
  const pct = Math.max(0, Math.min(100, value <= 1 ? value * 100 : value));
  const radius = (size - strokeWidth) / 2;
  const circ = 2 * Math.PI * radius;
  const offset = circ - (pct / 100) * circ;
  const color =
    pct >= 85 ? 'var(--status-success)' : pct >= 70 ? 'var(--status-warn)' : 'var(--accent-primary)';

  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="transparent"
          stroke="var(--border)"
          strokeWidth={strokeWidth}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="transparent"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeDasharray={circ}
          strokeDashoffset={offset}
          strokeLinecap="round"
          className="transition-all duration-300 ease-out"
        />
      </svg>
      <span
        className={`absolute font-mono font-semibold text-[var(--text-primary)] tabular-nums ${
          size <= 56 ? 'text-[11.5px]' : 'text-[14px]'
        }`}
      >
        {pct.toFixed(1)}%
      </span>
    </div>
  );
}

export interface PipelineStepItem {
  id: string;
  label: string;
  to: string;
  status: 'done' | 'active' | 'pending' | 'blocked';
  meta?: string;
}

export function PipelineStepper({
  steps,
  currentPath,
}: {
  steps: PipelineStepItem[];
  currentPath: string;
}) {
  return (
    <nav
      aria-label="Agent engineering pipeline"
      className="surface-panel px-3 py-2 flex items-center justify-between gap-1 overflow-x-auto"
    >
      {steps.map((step, idx) => {
        const isCurrent = currentPath === step.to;

        return (
          <div key={step.id} className="flex items-center gap-1.5 shrink-0">
            <Link
              to={step.to}
              className={`inline-flex items-center gap-2 px-2.5 py-1 rounded-[6px] text-[12px] transition-colors ${
                isCurrent
                  ? 'bg-[var(--accent-subtle)] text-[var(--text-primary)] font-medium'
                  : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--surface-hover)]'
              }`}
            >
              <span className="font-mono text-[11px] text-[var(--text-muted)]">{idx + 1}.</span>
              <span>{step.label}</span>
              {step.meta && (
                <span className="font-mono text-[11px] text-[var(--text-muted)] tabular-nums">
                  {step.meta}
                </span>
              )}
              {step.status === 'done' && <Check className="w-3 h-3 text-[var(--status-success)]" />}
            </Link>
            {idx < steps.length - 1 && (
              <span className="text-[var(--border-strong)] text-[11px] select-none" aria-hidden="true">
                /
              </span>
            )}
          </div>
        );
      })}
    </nav>
  );
}

export interface TimelineItem {
  id: string;
  title: ReactNode;
  subtitle?: ReactNode;
  timestamp?: string;
  tone?: StatusTone;
  right?: ReactNode;
  children?: ReactNode;
}

export function Timeline({ items }: { items: TimelineItem[] }) {
  return (
    <ol className="relative border-l border-[var(--border-strong)] ml-2.5 space-y-4">
      {items.map((item) => (
        <li key={item.id} className="ml-4">
          <span className="absolute -left-[5px] mt-1.5">
            <StatusDot tone={item.tone ?? 'muted'} />
          </span>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-[13px] font-medium text-[var(--text-primary)]">{item.title}</div>
            <div className="flex items-center gap-2">
              {item.right}
              {item.timestamp && (
                <time className="font-mono text-[11px] text-[var(--text-muted)] tabular-nums">
                  {item.timestamp}
                </time>
              )}
            </div>
          </div>
          {item.subtitle && (
            <div className="text-[12px] text-[var(--text-secondary)] mt-0.5">{item.subtitle}</div>
          )}
          {item.children && <div className="mt-2">{item.children}</div>}
        </li>
      ))}
    </ol>
  );
}
