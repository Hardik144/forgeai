import type { ReactNode } from 'react';

export function Card({
  title,
  subtitle,
  action,
  children,
  className = '',
  noPadding = false,
  variant = 'panel',
}: {
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  noPadding?: boolean;
  variant?: 'panel' | 'raised' | 'hairline';
}) {
  const surfaceClass =
    variant === 'raised'
      ? 'surface-raised'
      : variant === 'hairline'
        ? 'bg-transparent border-t border-[var(--border)] rounded-none'
        : 'surface-panel';

  return (
    <section className={`${surfaceClass} ${className}`}>
      {(title || action) && (
        <header className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-[var(--border)]">
          <div className="min-w-0">
            {title && (
              <h2 className="text-[14px] leading-[20px] font-semibold text-[var(--text-primary)] tracking-[-0.01em]">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="text-[12px] leading-[17px] text-[var(--text-secondary)] mt-0.5">{subtitle}</p>
            )}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </header>
      )}
      <div className={noPadding ? '' : 'p-4'}>{children}</div>
    </section>
  );
}
