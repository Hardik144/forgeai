import { useEffect, useId, useRef, type ReactNode } from 'react';
import { X } from 'lucide-react';

interface ModalDialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  maxWidthClass?: string;
}

/**
 * Native <dialog> modal using showModal() per modern-web-guidance:
 * - No manual role="dialog" or aria-modal (native modal provides both)
 * - Esc dismissal and returnValue reset handled cleanly
 */
export function ModalDialog({
  open,
  onClose,
  title,
  children,
  maxWidthClass = 'max-w-lg',
}: ModalDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;

    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  const handleClose = () => {
    if (ref.current) {
      ref.current.returnValue = '';
    }
    onClose();
  };

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onClose={handleClose}
      onCancel={(e) => {
        e.preventDefault();
        handleClose();
      }}
      className={`m-auto w-[calc(100%-2rem)] ${maxWidthClass} rounded-[14px] border border-[var(--border-strong)] bg-[var(--surface-raised)] text-[var(--text-primary)] p-0 shadow-[var(--shadow-overlay)]`}
    >
      <div className="flex items-center justify-between px-5 py-3.5 border-b border-[var(--border)]">
        <h2
          id={titleId}
          className="text-[16px] leading-[22px] font-semibold text-[var(--text-primary)] tracking-[-0.015em]"
        >
          {title}
        </h2>
        <button
          type="button"
          onClick={handleClose}
          aria-label="Close dialog"
          className="p-1.5 rounded-[6px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--surface-hover)] transition-colors cursor-pointer"
        >
          <X className="w-4 h-4" />
        </button>
      </div>
      <div className="p-5 max-h-[80vh] overflow-y-auto">{children}</div>
    </dialog>
  );
}
