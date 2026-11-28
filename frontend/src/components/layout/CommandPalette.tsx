import { useQuery } from '@tanstack/react-query';
import {
  Bot,
  FileText,
  FolderKanban,
  GitBranch,
  LayoutDashboard,
  MessageSquare,
  Moon,
  Package,
  RefreshCw,
  Search,
  Settings,
  ShieldCheck,
  Sun,
  TestTube2,
} from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../../api/client';
import { useTheme } from '../ui/ThemeProvider';

interface CommandItem {
  id: string;
  group: 'Navigation' | 'Projects' | 'Actions';
  label: string;
  subtitle?: string;
  icon: ReactNode;
  onSelect: () => void;
}

export function CommandPalette({
  open,
  onClose,
  projectId,
  onOpenSettings,
  onTestProvider,
}: {
  open: boolean;
  onClose: () => void;
  projectId?: string;
  onOpenSettings: () => void;
  onTestProvider: () => void;
}) {
  const navigate = useNavigate();
  const { theme, toggleTheme } = useTheme();
  const [query, setQuery] = useState('');
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const projectsQuery = useQuery({
    queryKey: ['projects-quick-switch'],
    queryFn: () => api.listProjects(),
    enabled: open,
    staleTime: 30_000,
  });

  useEffect(() => {
    if (!open) return;
    setQuery('');
    setActiveIndex(0);
    const raf = requestAnimationFrame(() => {
      inputRef.current?.focus();
    });
    const onGlobalKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      }
    };
    window.addEventListener('keydown', onGlobalKey, true);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('keydown', onGlobalKey, true);
    };
  }, [open, onClose]);

  const items = useMemo<CommandItem[]>(() => {
    const list: CommandItem[] = [];

    list.push({
      id: 'nav-projects',
      group: 'Navigation',
      label: 'All Projects',
      subtitle: 'Workspace index',
      icon: <FolderKanban className="w-4 h-4" />,
      onSelect: () => navigate('/'),
    });

    if (projectId) {
      list.push(
        {
          id: 'nav-overview',
          group: 'Navigation',
          label: 'Project Overview',
          icon: <LayoutDashboard className="w-4 h-4" />,
          onSelect: () => navigate(`/projects/${projectId}`),
        },
        {
          id: 'nav-kb',
          group: 'Navigation',
          label: 'Knowledge Base',
          icon: <FileText className="w-4 h-4" />,
          onSelect: () => navigate(`/projects/${projectId}/knowledge-base`),
        },
        {
          id: 'nav-req',
          group: 'Navigation',
          label: 'Requirements',
          icon: <ShieldCheck className="w-4 h-4" />,
          onSelect: () => navigate(`/projects/${projectId}/requirements`),
        },
        {
          id: 'nav-agent',
          group: 'Navigation',
          label: 'Agent Configuration',
          icon: <Bot className="w-4 h-4" />,
          onSelect: () => navigate(`/projects/${projectId}/agent`),
        },
        {
          id: 'nav-evals',
          group: 'Navigation',
          label: 'Evaluations',
          icon: <TestTube2 className="w-4 h-4" />,
          onSelect: () => navigate(`/projects/${projectId}/evaluations`),
        },
        {
          id: 'nav-opt',
          group: 'Navigation',
          label: 'Optimization',
          icon: <GitBranch className="w-4 h-4" />,
          onSelect: () => navigate(`/projects/${projectId}/optimization`),
        },
        {
          id: 'nav-play',
          group: 'Navigation',
          label: 'Playground',
          icon: <MessageSquare className="w-4 h-4" />,
          onSelect: () => navigate(`/projects/${projectId}/playground`),
        },
        {
          id: 'nav-reports',
          group: 'Navigation',
          label: 'Reports & Artifacts',
          icon: <Package className="w-4 h-4" />,
          onSelect: () => navigate(`/projects/${projectId}/reports`),
        },
      );
    } else {
      list.push({
        id: 'nav-play-global',
        group: 'Navigation',
        label: 'Playground',
        subtitle: 'Interactive agent testbench',
        icon: <MessageSquare className="w-4 h-4" />,
        onSelect: () => navigate('/playground'),
      });
    }

    for (const p of projectsQuery.data?.projects ?? []) {
      list.push({
        id: `proj-${p.id}`,
        group: 'Projects',
        label: p.name,
        subtitle: p.domain || p.id,
        icon: <FolderKanban className="w-4 h-4 text-[var(--accent-primary)]" />,
        onSelect: () => navigate(`/projects/${p.id}`),
      });
    }

    list.push(
      {
        id: 'act-theme',
        group: 'Actions',
        label: theme === 'dark' ? 'Switch to Light Theme (Warm Paper)' : 'Switch to Dark Theme (Forge Graphite)',
        icon: theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />,
        onSelect: toggleTheme,
      },
      {
        id: 'act-settings',
        group: 'Actions',
        label: 'Open Provider & Workspace Settings',
        icon: <Settings className="w-4 h-4" />,
        onSelect: onOpenSettings,
      },
      {
        id: 'act-test-llm',
        group: 'Actions',
        label: 'Test LLM Provider Connection',
        icon: <RefreshCw className="w-4 h-4" />,
        onSelect: onTestProvider,
      },
    );

    return list;
  }, [navigate, onOpenSettings, onTestProvider, projectId, projectsQuery.data?.projects, theme, toggleTheme]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        (item.subtitle && item.subtitle.toLowerCase().includes(q)) ||
        item.group.toLowerCase().includes(q),
    );
  }, [items, query]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  if (!open) return null;

  const grouped: Record<string, CommandItem[]> = {};
  for (const item of filtered) {
    if (!grouped[item.group]) grouped[item.group] = [];
    grouped[item.group].push(item);
  }

  let flatIdx = -1;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-4"
      role="dialog"
      aria-modal="true"
      aria-label="Quick search"
    >
      <div
        className="fixed inset-0 bg-black/60 backdrop-blur-[3px]"
        onClick={onClose}
        aria-hidden="true"
      />
      <div className="relative z-10 w-full max-w-xl surface-overlay overflow-hidden animate-[fade-in-up_120ms_ease-out]">
        <div className="flex items-center gap-2.5 px-4 h-12 border-b border-[var(--border-subtle)]">
          <Search className="w-4 h-4 text-[var(--text-muted)] shrink-0" />
          <input
            ref={inputRef}
            autoFocus
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                e.preventDefault();
                onClose();
              } else if (e.key === 'ArrowDown') {
                e.preventDefault();
                setActiveIndex((i) => Math.min(filtered.length - 1, i + 1));
              } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                setActiveIndex((i) => Math.max(0, i - 1));
              } else if (e.key === 'Enter' && filtered[activeIndex]) {
                e.preventDefault();
                filtered[activeIndex].onSelect();
                onClose();
              }
            }}
            placeholder="Jump to a project, page, or action..."
            className="w-full bg-transparent text-[14px] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none"
          />
        </div>

        <div className="max-h-[360px] overflow-y-auto p-2 space-y-2">
          {filtered.length === 0 ? (
            <div className="py-10 text-center text-[13px] text-[var(--text-muted)]">
              No matching results for &ldquo;{query}&rdquo;
            </div>
          ) : (
            Object.entries(grouped).map(([group, groupItems]) => (
              <div key={group}>
                <div className="px-2.5 py-1 text-[10.5px] font-mono uppercase tracking-[0.08em] text-[var(--text-muted)]">
                  {group}
                </div>
                <div className="space-y-0.5">
                  {groupItems.map((item) => {
                    flatIdx += 1;
                    const idx = flatIdx;
                    const isActive = idx === activeIndex;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onMouseEnter={() => setActiveIndex(idx)}
                        onClick={() => {
                          item.onSelect();
                          onClose();
                        }}
                        className={`w-full flex items-center justify-between gap-3 px-2.5 py-2 rounded-[6px] text-left transition-colors cursor-pointer ${
                          isActive
                            ? 'bg-[var(--bg-hover)] text-[var(--text-primary)]'
                            : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]'
                        }`}
                      >
                        <span className="flex items-center gap-2.5 min-w-0">
                          <span className={isActive ? 'text-[var(--accent-primary)]' : 'text-[var(--text-muted)]'}>
                            {item.icon}
                          </span>
                          <span className="truncate text-[13px] font-medium">{item.label}</span>
                          {item.subtitle && (
                            <span className="truncate text-[11.5px] font-mono text-[var(--text-muted)]">
                              {item.subtitle}
                            </span>
                          )}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
