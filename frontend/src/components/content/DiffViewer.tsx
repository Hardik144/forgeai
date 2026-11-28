import { useMemo, useState } from 'react';

interface DiffRow {
  type: 'same' | 'added' | 'removed';
  leftLine?: number;
  rightLine?: number;
  text: string;
}

function computeLineDiff(before: string, after: string): DiffRow[] {
  const a = before.split('\n');
  const b = after.split('\n');
  const m = a.length;
  const n = b.length;

  // LCS DP for clean readable diffs on prompts/configs
  const dp: number[][] = Array.from({ length: m + 1 }, () => Array(n + 1).fill(0));
  for (let i = m - 1; i >= 0; i--) {
    for (let j = n - 1; j >= 0; j--) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }

  const rows: DiffRow[] = [];
  let i = 0;
  let j = 0;
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      rows.push({ type: 'same', leftLine: i + 1, rightLine: j + 1, text: a[i] });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      rows.push({ type: 'removed', leftLine: i + 1, text: a[i] });
      i++;
    } else {
      rows.push({ type: 'added', rightLine: j + 1, text: b[j] });
      j++;
    }
  }
  while (i < m) {
    rows.push({ type: 'removed', leftLine: i + 1, text: a[i] });
    i++;
  }
  while (j < n) {
    rows.push({ type: 'added', rightLine: j + 1, text: b[j] });
    j++;
  }
  return rows;
}

export function DiffViewer({
  before,
  after,
  beforeLabel = 'Before',
  afterLabel = 'After',
  title,
  maxHeight = '420px',
}: {
  before: string;
  after: string;
  beforeLabel?: string;
  afterLabel?: string;
  title?: string;
  maxHeight?: string;
}) {
  const [mode, setMode] = useState<'unified' | 'split'>('unified');
  const rows = useMemo(() => computeLineDiff(before, after), [before, after]);
  const addedCount = rows.filter((r) => r.type === 'added').length;
  const removedCount = rows.filter((r) => r.type === 'removed').length;

  return (
    <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)] overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <div className="flex items-center gap-2.5 min-w-0">
          {title && <span className="text-[12.5px] font-medium text-[var(--text-primary)] truncate">{title}</span>}
          <span className="text-[11px] font-mono text-[var(--status-green)] tabular-nums">+{addedCount}</span>
          <span className="text-[11px] font-mono text-[var(--status-red)] tabular-nums">-{removedCount}</span>
        </div>

        <div className="inline-flex rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-0.5 text-[11px] font-mono">
          <button
            type="button"
            onClick={() => setMode('unified')}
            className={`px-2 py-0.5 rounded-[4px] cursor-pointer transition-colors ${
              mode === 'unified'
                ? 'bg-[var(--bg-raised)] text-[var(--text-primary)]'
                : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
            }`}
          >
            Unified
          </button>
          <button
            type="button"
            onClick={() => setMode('split')}
            className={`px-2 py-0.5 rounded-[4px] cursor-pointer transition-colors ${
              mode === 'split'
                ? 'bg-[var(--bg-raised)] text-[var(--text-primary)]'
                : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
            }`}
          >
            Split
          </button>
        </div>
      </div>

      {mode === 'unified' ? (
        <div className="overflow-auto font-mono text-[12px] leading-[1.6]" style={{ maxHeight }}>
          <table className="w-full border-collapse">
            <tbody>
              {rows.map((row, idx) => (
                <tr
                  key={idx}
                  className={
                    row.type === 'added'
                      ? 'bg-[var(--status-green-soft)]'
                      : row.type === 'removed'
                        ? 'bg-[var(--status-red-soft)]'
                        : ''
                  }
                >
                  <td className="w-9 select-none text-right pr-2 pl-2 py-0.5 text-[11px] text-[var(--text-muted)]/70 border-r border-[var(--border-subtle)]/50 tabular-nums align-top">
                    {row.leftLine ?? ''}
                  </td>
                  <td className="w-9 select-none text-right pr-2 pl-2 py-0.5 text-[11px] text-[var(--text-muted)]/70 border-r border-[var(--border-subtle)]/50 tabular-nums align-top">
                    {row.rightLine ?? ''}
                  </td>
                  <td
                    className={`w-6 select-none text-center py-0.5 font-semibold align-top ${
                      row.type === 'added'
                        ? 'text-[var(--status-green)]'
                        : row.type === 'removed'
                          ? 'text-[var(--status-red)]'
                          : 'text-[var(--text-muted)]/50'
                    }`}
                  >
                    {row.type === 'added' ? '+' : row.type === 'removed' ? '-' : ' '}
                  </td>
                  <td className="px-2 py-0.5 text-[var(--text-primary)] whitespace-pre-wrap break-words align-top">
                    {row.text || ' '}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 divide-y md:divide-y-0 md:divide-x divide-[var(--border-subtle)] overflow-auto font-mono text-[12px] leading-[1.6]" style={{ maxHeight }}>
          <div>
            <div className="px-3 py-1 text-[10.5px] uppercase tracking-[0.06em] text-[var(--text-muted)] border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]">
              {beforeLabel}
            </div>
            <div className="divide-y divide-transparent">
              {rows
                .filter((r) => r.type !== 'added')
                .map((row, idx) => (
                  <div
                    key={idx}
                    className={`flex gap-2 px-2 py-0.5 ${row.type === 'removed' ? 'bg-[var(--status-red-soft)]' : ''}`}
                  >
                    <span className="w-7 text-right text-[11px] text-[var(--text-muted)]/70 shrink-0 tabular-nums">
                      {row.leftLine}
                    </span>
                    <span className="whitespace-pre-wrap break-words text-[var(--text-primary)]">{row.text || ' '}</span>
                  </div>
                ))}
            </div>
          </div>
          <div>
            <div className="px-3 py-1 text-[10.5px] uppercase tracking-[0.06em] text-[var(--text-muted)] border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]">
              {afterLabel}
            </div>
            <div className="divide-y divide-transparent">
              {rows
                .filter((r) => r.type !== 'removed')
                .map((row, idx) => (
                  <div
                    key={idx}
                    className={`flex gap-2 px-2 py-0.5 ${row.type === 'added' ? 'bg-[var(--status-green-soft)]' : ''}`}
                  >
                    <span className="w-7 text-right text-[11px] text-[var(--text-muted)]/70 shrink-0 tabular-nums">
                      {row.rightLine}
                    </span>
                    <span className="whitespace-pre-wrap break-words text-[var(--text-primary)]">{row.text || ' '}</span>
                  </div>
                ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
