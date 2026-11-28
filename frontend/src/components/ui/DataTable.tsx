import { useId, useState, type KeyboardEvent, type ReactNode } from 'react';

export interface DataColumn<T> {
  key: string;
  header: string;
  align?: 'left' | 'right';
  mono?: boolean;
  render: (row: T) => ReactNode;
}

export function DataTable<T>({
  caption,
  columns,
  rows,
  rowKey,
  onRowClick,
  selectedKey,
  emptyMessage = 'No records found.',
  density = 'normal',
}: {
  caption: string;
  columns: DataColumn<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  selectedKey?: string;
  emptyMessage?: string;
  density?: 'compact' | 'normal';
}) {
  const captionId = useId();
  const [focusedIdx, setFocusedIdx] = useState<number>(-1);
  const cellPad = density === 'compact' ? 'px-3 py-1.5' : 'px-3.5 py-2.5';

  const handleKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!onRowClick || rows.length === 0) return;
    if (e.key === 'j' || e.key === 'ArrowDown') {
      e.preventDefault();
      const next = Math.min(rows.length - 1, focusedIdx + 1);
      setFocusedIdx(next);
      onRowClick(rows[next]);
    } else if (e.key === 'k' || e.key === 'ArrowUp') {
      e.preventDefault();
      const prev = Math.max(0, focusedIdx <= 0 ? 0 : focusedIdx - 1);
      setFocusedIdx(prev);
      onRowClick(rows[prev]);
    } else if (e.key === 'Enter' && focusedIdx >= 0 && focusedIdx < rows.length) {
      e.preventDefault();
      onRowClick(rows[focusedIdx]);
    }
  };

  return (
    <div
      tabIndex={0}
      role="region"
      aria-labelledby={captionId}
      onKeyDown={handleKeyDown}
      className="table-wrapper"
    >
      <table className="w-full border-collapse text-left text-[13px]">
        <caption id={captionId} className="sr-only">
          {caption}
        </caption>
        <thead className="sticky top-0 z-10 bg-[var(--bg-subtle)] border-b border-[var(--border)]">
          <tr>
            {columns.map((col) => (
              <th
                key={col.key}
                scope="col"
                className={`px-3.5 py-2 text-[11px] leading-[16px] font-mono uppercase tracking-[0.04em] text-[var(--text-muted)] whitespace-nowrap ${
                  col.align === 'right' ? 'text-right' : 'text-left'
                }`}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-[var(--border)]">
          {rows.length === 0 ? (
            <tr>
              <td
                colSpan={columns.length}
                className="px-4 py-9 text-center text-[13px] text-[var(--text-muted)]"
              >
                {emptyMessage}
              </td>
            </tr>
          ) : (
            rows.map((row, idx) => {
              const key = rowKey(row);
              const isSelected = selectedKey !== undefined && key === selectedKey;
              return (
                <tr
                  key={key}
                  onClick={
                    onRowClick
                      ? () => {
                          setFocusedIdx(idx);
                          onRowClick(row);
                        }
                      : undefined
                  }
                  className={`transition-colors duration-120 ${
                    isSelected
                      ? 'bg-[var(--accent-subtle)] shadow-[inset_2px_0_0_var(--accent-primary)]'
                      : onRowClick
                        ? 'hover:bg-[var(--surface-hover)] cursor-pointer'
                        : 'hover:bg-[var(--bg-subtle)]/60'
                  }`}
                >
                  {columns.map((col) => (
                    <td
                      key={col.key}
                      className={`${cellPad} align-middle text-[var(--text-primary)] ${
                        col.align === 'right' ? 'text-right tabular-nums' : 'text-left'
                      } ${col.mono ? 'font-mono' : ''}`}
                    >
                      {col.render(row)}
                    </td>
                  ))}
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}
