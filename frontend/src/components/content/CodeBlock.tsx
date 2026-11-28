import { Check, Copy } from 'lucide-react';
import { useState } from 'react';

export function CodeBlock({
  code,
  language = 'text',
  title,
  maxHeight = '420px',
  showLineNumbers = true,
}: {
  code: string;
  language?: string;
  title?: string;
  maxHeight?: string;
  showLineNumbers?: boolean;
}) {
  const [copied, setCopied] = useState(false);
  const lines = code.split('\n');

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // ignore clipboard errors in jsdom
    }
  };

  return (
    <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)] overflow-hidden">
      <div className="flex items-center justify-between gap-2 px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <div className="flex items-center gap-2 min-w-0">
          {title && <span className="text-[12px] font-medium text-[var(--text-primary)] truncate">{title}</span>}
          <span className="text-[10.5px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">
            {language}
          </span>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <span className="text-[10.5px] font-mono text-[var(--text-muted)] tabular-nums">
            {lines.length} {lines.length === 1 ? 'line' : 'lines'}
          </span>
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1 h-6 px-2 rounded-[4px] text-[11px] font-mono text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer"
          >
            {copied ? <Check className="w-3 h-3 text-[var(--status-green)]" /> : <Copy className="w-3 h-3" />}
            {copied ? 'Copied' : 'Copy'}
          </button>
        </div>
      </div>

      <div className="overflow-auto font-mono text-[12px] leading-[1.6]" style={{ maxHeight }}>
        <table className="w-full border-collapse">
          <tbody>
            {lines.map((line, idx) => (
              <tr key={idx} className="hover:bg-[var(--bg-hover)]/40">
                {showLineNumbers && (
                  <td className="w-10 select-none text-right pr-3 pl-2 py-0.5 text-[11px] text-[var(--text-muted)]/70 border-r border-[var(--border-subtle)]/60 align-top tabular-nums">
                    {idx + 1}
                  </td>
                )}
                <td className="px-3 py-0.5 text-[var(--text-primary)] whitespace-pre-wrap break-words align-top">
                  {line || ' '}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function PromptEditor({
  id,
  value,
  onChange,
  label,
  rows = 12,
  placeholder,
}: {
  id: string;
  value: string;
  onChange: (val: string) => void;
  label?: string;
  rows?: number;
  placeholder?: string;
}) {
  const [copied, setCopied] = useState(false);
  const words = value.trim() ? value.trim().split(/\s+/).length : 0;
  const estTokens = Math.round(words * 1.33);
  const lineCount = value.split('\n').length;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // ignore
    }
  };

  return (
    <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)] overflow-hidden focus-within:border-[var(--accent-primary)] transition-colors">
      <div className="flex items-center justify-between gap-2 px-3 py-2 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <label htmlFor={id} className="text-[12px] font-medium text-[var(--text-primary)]">
          {label || 'System Prompt'}
        </label>
        <div className="flex items-center gap-3 text-[11px] font-mono text-[var(--text-muted)] tabular-nums">
          <span>{lineCount} lines</span>
          <span>~{estTokens} tokens</span>
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1 h-6 px-2 rounded-[4px] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer"
          >
            {copied ? <Check className="w-3 h-3 text-[var(--status-green)]" /> : <Copy className="w-3 h-3" />}
            {copied ? 'Copied' : 'Copy'}
          </button>
        </div>
      </div>
      <textarea
        id={id}
        rows={rows}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="w-full p-3.5 bg-transparent font-mono text-[12.5px] leading-[1.65] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none resize-y"
      />
    </div>
  );
}
