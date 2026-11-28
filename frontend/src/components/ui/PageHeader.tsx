import type { ReactNode } from 'react';

export function PageHeader({
  title,
  description,
  actions,
  meta,
  serif = false,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  meta?: ReactNode;
  serif?: boolean;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4 pb-5 border-b border-[var(--border)]">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2.5">
          <h1
            className={
              serif
                ? 'text-[24px] leading-[30px] font-semibold text-[var(--text-primary)] tracking-[-0.025em]'
                : 'text-[20px] leading-[26px] font-semibold text-[var(--text-primary)] tracking-[-0.02em]'
            }
          >
            {title}
          </h1>
          {meta}
        </div>
        {description && (
          <p className="text-[13px] leading-[19px] text-[var(--text-secondary)] mt-1 max-w-2xl">
            {description}
          </p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 max-w-full min-w-0">{actions}</div>}
    </div>
  );
}
