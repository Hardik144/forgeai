import { Check, ChevronDown, ChevronRight, Copy } from 'lucide-react';
import { useState } from 'react';

function JsonNode({
  name,
  value,
  depth,
  defaultExpandedDepth,
}: {
  name?: string;
  value: unknown;
  depth: number;
  defaultExpandedDepth: number;
}) {
  const [expanded, setExpanded] = useState(depth < defaultExpandedDepth);

  if (value === null) {
    return (
      <div className="leading-[1.65]">
        {name !== undefined && <span className="text-[var(--text-secondary)]">&ldquo;{name}&rdquo;: </span>}
        <span className="text-[var(--text-muted)] italic">null</span>
      </div>
    );
  }

  if (typeof value === 'boolean') {
    return (
      <div className="leading-[1.65]">
        {name !== undefined && <span className="text-[var(--text-secondary)]">&ldquo;{name}&rdquo;: </span>}
        <span className="text-[var(--accent-primary)]">{String(value)}</span>
      </div>
    );
  }

  if (typeof value === 'number') {
    return (
      <div className="leading-[1.65]">
        {name !== undefined && <span className="text-[var(--text-secondary)]">&ldquo;{name}&rdquo;: </span>}
        <span className="text-[var(--status-blue)] tabular-nums">{value}</span>
      </div>
    );
  }

  if (typeof value === 'string') {
    return (
      <div className="leading-[1.65] break-words">
        {name !== undefined && <span className="text-[var(--text-secondary)]">&ldquo;{name}&rdquo;: </span>}
        <span className="text-[var(--status-green)]">&ldquo;{value}&rdquo;</span>
      </div>
    );
  }

  const isArray = Array.isArray(value);
  const entries = isArray
    ? (value as unknown[]).map((v, i) => [String(i), v] as const)
    : Object.entries(value as Record<string, unknown>);

  const openBracket = isArray ? '[' : '{';
  const closeBracket = isArray ? ']' : '}';

  if (entries.length === 0) {
    return (
      <div className="leading-[1.65]">
        {name !== undefined && <span className="text-[var(--text-secondary)]">&ldquo;{name}&rdquo;: </span>}
        <span className="text-[var(--text-muted)]">
          {openBracket}
          {closeBracket}
        </span>
      </div>
    );
  }

  return (
    <div>
      <button
        type="button"
        onClick={() => setExpanded((e) => !e)}
        className="inline-flex items-center gap-1 leading-[1.65] hover:text-[var(--text-primary)] cursor-pointer text-left"
      >
        {expanded ? (
          <ChevronDown className="w-3 h-3 text-[var(--text-muted)] shrink-0" />
        ) : (
          <ChevronRight className="w-3 h-3 text-[var(--text-muted)] shrink-0" />
        )}
        {name !== undefined && <span className="text-[var(--text-secondary)]">&ldquo;{name}&rdquo;: </span>}
        <span className="text-[var(--text-muted)]">{openBracket}</span>
        {!expanded && (
          <span className="text-[11px] text-[var(--text-muted)] px-1">
            {entries.length} {isArray ? (entries.length === 1 ? 'item' : 'items') : entries.length === 1 ? 'key' : 'keys'}
          </span>
        )}
        {!expanded && <span className="text-[var(--text-muted)]">{closeBracket}</span>}
      </button>

      {expanded && (
        <div className="pl-4 ml-1.5 border-l border-[var(--border-subtle)]/70">
          {entries.map(([k, v]) => (
            <JsonNode
              key={k}
              name={isArray ? undefined : k}
              value={v}
              depth={depth + 1}
              defaultExpandedDepth={defaultExpandedDepth}
            />
          ))}
          <div className="text-[var(--text-muted)] leading-[1.65]">{closeBracket}</div>
        </div>
      )}
    </div>
  );
}

export function JsonTree({
  data,
  title = 'JSON',
  defaultExpandedDepth = 2,
  maxHeight = '420px',
}: {
  data: unknown;
  title?: string;
  defaultExpandedDepth?: number;
  maxHeight?: string;
}) {
  const [copied, setCopied] = useState(false);
  const [expandAllKey, setExpandAllKey] = useState(0);
  const [targetDepth, setTargetDepth] = useState(defaultExpandedDepth);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(data, null, 2));
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // ignore
    }
  };

  return (
    <div className="rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)] overflow-hidden">
      <div className="flex items-center justify-between gap-2 px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <span className="text-[11px] font-mono uppercase tracking-[0.06em] text-[var(--text-muted)]">{title}</span>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => {
              setTargetDepth(10);
              setExpandAllKey((k) => k + 1);
            }}
            className="h-6 px-2 rounded-[4px] text-[11px] font-mono text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] cursor-pointer"
          >
            Expand
          </button>
          <button
            type="button"
            onClick={() => {
              setTargetDepth(1);
              setExpandAllKey((k) => k + 1);
            }}
            className="h-6 px-2 rounded-[4px] text-[11px] font-mono text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] cursor-pointer"
          >
            Collapse
          </button>
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1 h-6 px-2 rounded-[4px] text-[11px] font-mono text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] cursor-pointer"
          >
            {copied ? <Check className="w-3 h-3 text-[var(--status-green)]" /> : <Copy className="w-3 h-3" />}
            {copied ? 'Copied' : 'Copy'}
          </button>
        </div>
      </div>

      <div key={expandAllKey} className="p-3.5 overflow-auto font-mono text-[12px]" style={{ maxHeight }}>
        <JsonNode value={data} depth={0} defaultExpandedDepth={targetDepth} />
      </div>
    </div>
  );
}
