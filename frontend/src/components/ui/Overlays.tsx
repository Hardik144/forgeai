import { X } from 'lucide-react';
import { useEffect, useId, useRef, useState, type ReactNode } from 'react';

/**
 * Right-side slide-over Drawer for Settings, Case Inspector, and Document Preview.
 */
export function Drawer({
  open,
  onClose,
  title,
  subtitle,
  widthClass = 'max-w-xl',
  children,
  footer,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  widthClass?: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  const titleId = useId();

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        onClose();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-labelledby={titleId}>
      <div
        className="fixed inset-0 bg-[var(--backdrop)] backdrop-blur-[3px] transition-opacity"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside
        className={`relative z-10 w-full ${widthClass} h-full bg-[var(--surface)] border-l border-[var(--border-strong)] shadow-[var(--shadow-overlay)] flex flex-col`}
      >
        <header className="px-5 py-4 border-b border-[var(--border)] flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 id={titleId} className="text-[16px] font-semibold text-[var(--text-primary)] tracking-[-0.015em]">
              {title}
            </h2>
            {subtitle && <p className="text-[12px] text-[var(--text-secondary)] mt-0.5 font-mono">{subtitle}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="p-1.5 rounded-[6px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--surface-hover)] transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </header>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
        {footer && <footer className="px-5 py-3.5 border-t border-[var(--border)] bg-[var(--bg-subtle)]">{footer}</footer>}
      </aside>
    </div>
  );
}

/**
 * Anchored Popover for quick actions, confirm popovers, and metric breakdowns.
 */
export function Popover({
  trigger,
  children,
  align = 'right',
  widthClass = 'w-72',
  fullWidth = false,
}: {
  trigger: (props: { open: boolean; toggle: () => void }) => ReactNode;
  children: (props: { close: () => void }) => ReactNode;
  align?: 'left' | 'right';
  widthClass?: string;
  fullWidth?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  return (
    <div ref={wrapRef} className={`relative ${fullWidth ? 'block w-full min-w-0' : 'inline-block'}`}>
      {trigger({ open, toggle: () => setOpen((v) => !v) })}
      {open && (
        <div
          className={`absolute z-40 mt-1.5 ${widthClass} ${
            align === 'right' ? 'right-0' : 'left-0'
          } surface-raised p-3.5 text-[13px]`}
        >
          {children({ close: () => setOpen(false) })}
        </div>
      )}
    </div>
  );
}

/**
 * Compact Tooltip with optional keyboard shortcut display.
 */
export function Tooltip({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <span className="relative group inline-flex">
      {children}
      <span
        role="tooltip"
        className="pointer-events-none opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity duration-120 absolute bottom-full left-1/2 -translate-x-1/2 mb-1.5 z-50 px-2 py-1 rounded-[6px] bg-[var(--surface-raised)] border border-[var(--border-strong)] shadow-[var(--shadow-raised)] text-[11px] text-[var(--text-primary)] whitespace-nowrap inline-flex items-center gap-1.5"
      >
        <span>{label}</span>
      </span>
    </span>
  );
}
