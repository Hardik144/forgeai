import { Check, Copy, RotateCcw } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Button } from './Button';

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="surface-panel ember-glow px-6 py-12 text-center relative overflow-hidden">
      {icon && (
        <div className="mx-auto mb-3.5 w-10 h-10 rounded-[8px] bg-[var(--surface-raised)] border border-[var(--border-strong)] text-[var(--accent-primary)] flex items-center justify-center shadow-[var(--shadow-raised)]">
          {icon}
        </div>
      )}
      <h3 className="text-[18px] leading-[24px] font-semibold text-[var(--text-primary)] tracking-[-0.02em]">
        {title}
      </h3>
      {description && (
        <p className="text-[13px] text-[var(--text-secondary)] mt-1.5 max-w-md mx-auto leading-relaxed">
          {description}
        </p>
      )}
      {action && <div className="mt-5 flex justify-center">{action}</div>}
    </div>
  );
}

export function LoadingSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-2.5 animate-pulse" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="h-10 rounded-[6px] bg-[var(--surface)] border border-[var(--border)]"
        />
      ))}
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="bg-[var(--status-danger-bg)] border border-[var(--status-danger)]/35 text-[var(--status-danger)] text-[13px] px-4 py-2.5 rounded-[8px] flex items-center justify-between gap-3"
    >
      <span className="font-medium">{message}</span>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          <RotateCcw className="w-3 h-3" />
          Retry
        </Button>
      )}
    </div>
  );
}

export function JsonViewer({
  data,
  maxHeight = 'max-h-96',
  copyable = true,
}: {
  data: unknown;
  maxHeight?: string;
  copyable?: boolean;
}) {
  const [copied, setCopied] = useState(false);
  const formatted = JSON.stringify(data, null, 2);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(formatted);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // Ignore clipboard permission denial
    }
  };

  return (
    <div className="relative group">
      {copyable && (
        <button
          type="button"
          onClick={handleCopy}
          aria-label="Copy JSON"
          className="absolute top-2.5 right-2.5 inline-flex items-center gap-1 px-2 py-1 text-[11px] font-mono rounded-[6px] bg-[var(--surface-raised)] border border-[var(--border-strong)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors cursor-pointer"
        >
          {copied ? (
            <Check className="w-3 h-3 text-[var(--status-success)]" />
          ) : (
            <Copy className="w-3 h-3" />
          )}
          {copied ? 'Copied' : 'Copy'}
        </button>
      )}
      <pre
        className={`font-mono bg-[var(--bg-subtle)] border border-[var(--border)] rounded-[8px] p-3.5 text-[12px] leading-[19px] text-[var(--text-primary)] overflow-auto tabular-nums ${maxHeight}`}
      >
        {formatted}
      </pre>
    </div>
  );
}
