import type { ReactNode } from 'react';

export type BadgeTone = 'neutral' | 'blue' | 'accent' | 'teal' | 'green' | 'amber' | 'red';

const TONE_MAP: Record<BadgeTone, string> = {
  neutral: 'bg-[var(--bg-subtle)] text-[var(--text-secondary)] border-[var(--border)]',
  blue: 'bg-[var(--status-info-bg)] text-[var(--status-info)] border-transparent',
  accent: 'bg-[var(--accent-subtle)] text-[var(--accent-primary)] border-[var(--accent-border)]',
  teal: 'bg-[var(--status-info-bg)] text-[var(--status-info)] border-transparent',
  green: 'bg-[var(--status-success-bg)] text-[var(--status-success)] border-transparent',
  amber: 'bg-[var(--status-warn-bg)] text-[var(--status-warn)] border-transparent',
  red: 'bg-[var(--status-danger-bg)] text-[var(--status-danger)] border-transparent',
};

export function Badge({
  children,
  tone = 'neutral',
  mono = false,
  wrap = false,
}: {
  children: ReactNode;
  tone?: BadgeTone;
  dot?: boolean;
  mono?: boolean;
  wrap?: boolean;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 text-[12px] leading-[17px] font-medium rounded-[6px] border max-w-full ${
        wrap ? 'whitespace-normal break-words text-left' : 'whitespace-nowrap'
      } ${
        mono ? 'font-mono tabular-nums' : ''
      } ${TONE_MAP[tone]}`}
    >
      {children}
    </span>
  );
}
