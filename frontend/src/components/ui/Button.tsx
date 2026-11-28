import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { Loader2 } from 'lucide-react';

export type ButtonVariant = 'primary' | 'secondary' | 'danger' | 'ghost';

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    'bg-[var(--accent-primary)] text-[var(--accent-ink)] font-semibold border-transparent hover:bg-[var(--accent-hover)] shadow-[0_1px_2px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.22)] disabled:opacity-45',
  secondary:
    'bg-[var(--surface)] text-[var(--text-primary)] border-[var(--border)] hover:bg-[var(--surface-raised)] hover:border-[var(--border-strong)] shadow-[inset_0_1px_0_var(--inner-highlight)] disabled:opacity-45',
  danger:
    'bg-[var(--status-danger)] text-[var(--danger-ink)] font-semibold border-transparent hover:opacity-90 disabled:opacity-45',
  ghost:
    'bg-transparent text-[var(--text-secondary)] border-transparent hover:bg-[var(--surface-hover)] hover:text-[var(--text-primary)] disabled:opacity-45',
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: 'sm' | 'md';
  loading?: boolean;
  children: ReactNode;
}

export function Button({
  variant = 'secondary',
  size = 'md',
  type = 'button',
  loading = false,
  disabled,
  className = '',
  children,
  ...rest
}: ButtonProps) {
  const sizeClass = size === 'sm' ? 'h-7 px-2.5 text-[12px]' : 'h-[34px] px-3 text-[13px]';
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center gap-1.5 font-medium rounded-[6px] border transition-all duration-150 ease-out cursor-pointer disabled:cursor-not-allowed whitespace-nowrap ${sizeClass} ${VARIANT_CLASSES[variant]} ${className}`}
      {...rest}
    >
      {loading && <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" />}
      {children}
    </button>
  );
}
