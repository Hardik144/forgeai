import type { ReactNode } from 'react';

function renderInline(text: string): ReactNode[] {
  // Highlight [Source: filename], inline `code`, **bold**, and *italic*
  const pattern = /(\[Source:\s*[^\]]+\]|`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g;
  const parts = text.split(pattern);

  return parts.map((part, idx) => {
    if (part.startsWith('[Source:') && part.endsWith(']')) {
      return (
        <span
          key={idx}
          className="inline-flex items-center px-1.5 py-0.5 mx-0.5 rounded-[4px] bg-[var(--accent-soft)] text-[var(--accent-primary)] font-mono text-[11px] font-medium align-baseline"
        >
          {part}
        </span>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={idx}
          className="px-1.5 py-0.5 rounded-[4px] bg-[var(--bg-raised)] border border-[var(--border-subtle)] font-mono text-[0.9em] text-[var(--text-primary)]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-[var(--text-primary)]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={idx} className="italic text-[var(--text-primary)]">
          {part.slice(1, -1)}
        </em>
      );
    }
    return part;
  });
}

export function MarkdownView({
  content,
  compact = false,
}: {
  content: string;
  compact?: boolean;
}) {
  const lines = content.replace(/\r\n/g, '\n').split('\n');
  const blocks: ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Fenced code block
    if (line.trim().startsWith('```')) {
      const lang = line.trim().slice(3).trim();
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i++;
      }
      i++; // skip closing fence
      blocks.push(
        <pre
          key={`code-${i}`}
          className="my-2.5 p-3 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)] font-mono text-[12px] text-[var(--text-primary)] overflow-x-auto leading-[1.6]"
          data-language={lang || undefined}
        >
          <code>{codeLines.join('\n')}</code>
        </pre>,
      );
      continue;
    }

    // Blank line
    if (!line.trim()) {
      i++;
      continue;
    }

    // Horizontal rule
    if (/^---+$/.test(line.trim())) {
      blocks.push(<hr key={`hr-${i}`} className="my-4 border-[var(--border-subtle)]" />);
      i++;
      continue;
    }

    // Headings
    const headingMatch = line.match(/^(#{1,4})\s+(.*)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const text = headingMatch[2];
      if (level === 1) {
        blocks.push(
          <h1
            key={`h1-${i}`}
            className="text-[20px] font-semibold text-[var(--text-primary)] tracking-[-0.02em] mt-4 first:mt-0 mb-2 pb-1.5 border-b border-[var(--border-subtle)]"
          >
            {renderInline(text)}
          </h1>,
        );
      } else if (level === 2) {
        blocks.push(
          <h2
            key={`h2-${i}`}
            className="text-[16px] font-semibold text-[var(--text-primary)] tracking-[-0.015em] mt-4 first:mt-0 mb-1.5"
          >
            {renderInline(text)}
          </h2>,
        );
      } else {
        blocks.push(
          <h3
            key={`h3-${i}`}
            className="text-[13.5px] font-semibold text-[var(--text-primary)] mt-3 first:mt-0 mb-1"
          >
            {renderInline(text)}
          </h3>,
        );
      }
      i++;
      continue;
    }

    // Markdown table
    if (line.includes('|') && i + 1 < lines.length && /^\s*\|?[\s:-]+\|/.test(lines[i + 1])) {
      const headerCells = line
        .split('|')
        .map((c) => c.trim())
        .filter(Boolean);
      i += 2; // skip header + separator
      const bodyRows: string[][] = [];
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
        bodyRows.push(
          lines[i]
            .split('|')
            .map((c) => c.trim())
            .filter(Boolean),
        );
        i++;
      }
      blocks.push(
        <div key={`tbl-${i}`} className="my-3 overflow-x-auto rounded-[8px] border border-[var(--border-subtle)]">
          <table className="w-full text-left border-collapse text-[12.5px]">
            <thead>
              <tr className="bg-[var(--bg-subtle)] border-b border-[var(--border-subtle)]">
                {headerCells.map((cell, ci) => (
                  <th
                    key={ci}
                    className="px-3 py-2 font-mono text-[11px] uppercase tracking-[0.05em] text-[var(--text-muted)]"
                  >
                    {renderInline(cell)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]">
              {bodyRows.map((row, ri) => (
                <tr key={ri} className="hover:bg-[var(--bg-hover)]/40">
                  {row.map((cell, ci) => (
                    <td key={ci} className="px-3 py-2 text-[var(--text-secondary)]">
                      {renderInline(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    // Unordered list
    if (/^\s*[-*•]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*•]\s+(?:[-*•]\s+)?/, ''));
        i++;
      }
      blocks.push(
        <ul key={`ul-${i}`} className="my-2 pl-5 list-disc space-y-1 text-[var(--text-secondary)]">
          {items.map((item, idx) => (
            <li key={idx} className="leading-[1.6]">
              {renderInline(item)}
            </li>
          ))}
        </ul>,
      );
      continue;
    }

    // Ordered list
    if (/^\s*\d+\.\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+\.\s+/, ''));
        i++;
      }
      blocks.push(
        <ol key={`ol-${i}`} className="my-2 pl-5 list-decimal space-y-1 text-[var(--text-secondary)]">
          {items.map((item, idx) => (
            <li key={idx} className="leading-[1.6]">
              {renderInline(item)}
            </li>
          ))}
        </ol>,
      );
      continue;
    }

    // Blockquote
    if (line.trim().startsWith('>')) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].replace(/^\s*>\s?/, ''));
        i++;
      }
      blocks.push(
        <blockquote
          key={`bq-${i}`}
          className="my-2.5 pl-3 border-l-2 border-[var(--accent-primary)] text-[var(--text-secondary)] italic"
        >
          {renderInline(quoteLines.join(' '))}
        </blockquote>,
      );
      continue;
    }

    // Paragraph
    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{1,4}\s+|```|---+$|\s*[-*•]\s+|\s*\d+\.\s+|\s*>)/.test(lines[i])
    ) {
      paraLines.push(lines[i]);
      i++;
    }
    blocks.push(
      <p key={`p-${i}`} className={`${compact ? 'my-1.5' : 'my-2.5'} text-[var(--text-secondary)] leading-[1.65]`}>
        {renderInline(paraLines.join(' '))}
      </p>,
    );
  }

  return <div className={compact ? 'text-[13px]' : 'text-[13.5px]'}>{blocks}</div>;
}
