import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  Bot,
  ChevronDown,
  ChevronRight,
  FileText,
  Flame,
  FolderKanban,
  GitBranch,
  LayoutDashboard,
  Menu,
  MessageSquare,
  Moon,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  Search,
  Settings,
  ShieldCheck,
  Sun,
  TestTube2,
  X,
} from 'lucide-react';
import { useMemo, useState, type ReactNode } from 'react';
import { Link, NavLink, useLocation, useNavigate, useParams } from 'react-router-dom';
import { api } from '../../api/client';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Drawer, Popover } from '../ui/Overlays';
import { PipelineStepper, type PipelineStepItem } from '../ui/Primitives';
import { useTheme } from '../ui/ThemeProvider';
import { useToast } from '../ui/Toast';
import { CommandPalette } from './CommandPalette';

function NavItem({
  to,
  icon,
  label,
  collapsed,
  end = false,
  onClick,
}: {
  to: string;
  icon: ReactNode;
  label: string;
  collapsed: boolean;
  end?: boolean;
  onClick?: () => void;
}) {
  return (
    <NavLink
      to={to}
      end={end}
      onClick={onClick}
      title={collapsed ? label : undefined}
      className={({ isActive }) =>
        `group relative flex items-center justify-between gap-2 h-8 px-2.5 rounded-[6px] text-[13px] font-medium transition-colors duration-150 ${
          collapsed ? 'justify-center px-0' : ''
        } ${
          isActive
            ? 'bg-[var(--bg-raised)] text-[var(--text-primary)]'
            : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]'
        }`
      }
    >
      {({ isActive }) => (
        <>
          {isActive && (
            <span
              className="absolute left-0 top-1.5 bottom-1.5 w-[2.5px] rounded-r bg-[var(--accent-primary)]"
              aria-hidden="true"
            />
          )}
          <span className="flex items-center gap-2.5 min-w-0">
            <span
              className={`w-4 h-4 shrink-0 flex items-center justify-center ${
                isActive ? 'text-[var(--accent-primary)]' : 'text-[var(--text-muted)] group-hover:text-[var(--text-secondary)]'
              }`}
            >
              {icon}
            </span>
            {!collapsed && <span className="truncate">{label}</span>}
          </span>
        </>
      )}
    </NavLink>
  );
}

function getSectionLabel(pathname: string): string {
  if (pathname === '/') return 'Projects';
  if (pathname.endsWith('/knowledge-base')) return 'Knowledge Base';
  if (pathname.endsWith('/requirements')) return 'Requirements';
  if (pathname.endsWith('/agent')) return 'Agent Configuration';
  if (pathname.endsWith('/evaluations')) return 'Evaluations';
  if (pathname.endsWith('/optimization')) return 'Optimization';
  if (pathname.endsWith('/playground')) return 'Playground';
  if (pathname.endsWith('/reports')) return 'Reports';
  return 'Overview';
}

export function AppShell({ children }: { children: ReactNode }) {
  const { projectId } = useParams<{ projectId: string }>();
  const location = useLocation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { theme, toggleTheme } = useTheme();
  const { notify } = useToast();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);

  const providerQuery = useQuery({
    queryKey: ['provider-status'],
    queryFn: () => api.getProviderStatus(false),
    staleTime: 30_000,
  });

  const projectQuery = useQuery({
    queryKey: ['project', projectId],
    queryFn: () => api.getProject(projectId!),
    enabled: Boolean(projectId),
  });

  const projectsListQuery = useQuery({
    queryKey: ['projects-nav-list'],
    queryFn: () => api.listProjects(),
    staleTime: 30_000,
  });

  const validateProviderMut = useMutation({
    mutationFn: () => api.validateProvider(),
    onSuccess: (data) => {
      qc.setQueryData(['provider-status'], data);
      notify(
        data.actual_llm_execution
          ? `Connected to ${data.active_provider} (${data.configured_model}).`
          : data.fallback_reason || 'Running in deterministic fallback mode.',
        data.actual_llm_execution ? 'success' : 'info',
      );
    },
    onError: (err: Error) => notify(err.message, 'error'),
  });

  const provider = providerQuery.data;
  const sectionLabel = getSectionLabel(location.pathname);

  const pipelineStages = useMemo<PipelineStepItem[]>(() => {
    if (!projectId) return [];
    const proj = projectQuery.data;
    const hasDocs = (proj?.document_count ?? 0) > 0;
    const hasReqs = Boolean(proj?.has_requirements);
    const hasRun = Boolean(proj?.latest_run_id);
    const hasScore = proj?.latest_score !== null && proj?.latest_score !== undefined;
    const isOptimized = (proj?.runs?.[0]?.iterations_executed ?? 0) > 1;
    const isReady = Boolean(hasRun && hasScore);

    const path = location.pathname;
    const statusFor = (isCurrent: boolean, isDone: boolean): PipelineStepItem['status'] =>
      isCurrent ? 'active' : isDone ? 'done' : 'pending';

    return [
      {
        id: 'knowledge',
        label: 'Knowledge',
        to: `/projects/${projectId}/knowledge-base`,
        meta: proj ? String(proj.document_count) : undefined,
        status: statusFor(path.endsWith('/knowledge-base'), hasDocs),
      },
      {
        id: 'requirements',
        label: 'Requirements',
        to: `/projects/${projectId}/requirements`,
        status: statusFor(path.endsWith('/requirements'), hasReqs),
      },
      {
        id: 'agent',
        label: 'Agent',
        to: `/projects/${projectId}/agent`,
        status: statusFor(path.endsWith('/agent'), hasRun),
      },
      {
        id: 'evaluate',
        label: 'Evaluate',
        to: `/projects/${projectId}/evaluations`,
        meta: hasScore && proj?.latest_score !== null && proj?.latest_score !== undefined
          ? `${(proj.latest_score * 100).toFixed(0)}%`
          : undefined,
        status: statusFor(path.endsWith('/evaluations'), hasScore),
      },
      {
        id: 'optimize',
        label: 'Optimize',
        to: `/projects/${projectId}/optimization`,
        status: statusFor(path.endsWith('/optimization'), isOptimized),
      },
      {
        id: 'ship',
        label: 'Ship',
        to: `/projects/${projectId}/reports`,
        status: statusFor(path.endsWith('/reports'), isReady),
      },
    ];
  }, [location.pathname, projectId, projectQuery.data]);

  const sidebarContent = (isMobile = false) => {
    const isMini = collapsed && !isMobile;
    const closeMobile = () => setMobileOpen(false);
    const allProjects = projectsListQuery.data?.projects ?? [];

    return (
      <div className="flex flex-col h-full justify-between select-none">
        <div className="min-h-0 flex-1 overflow-y-auto">
          {/* Brand header */}
          <div
            className={`h-12 px-3 border-b border-[var(--border-subtle)] flex items-center ${
              isMini ? 'justify-center px-2' : 'justify-between'
            }`}
          >
            <Link to="/" onClick={closeMobile} className="flex items-center gap-2 min-w-0 group">
              <div className="w-6 h-6 rounded-[6px] bg-[var(--accent-primary)] text-[#0E0D0C] flex items-center justify-center shrink-0 shadow-[0_0_12px_var(--accent-glow)]">
                <Flame className="w-3.5 h-3.5 stroke-[2.4]" />
              </div>
              {!isMini && (
                <span className="text-[14px] font-semibold text-[var(--text-primary)] tracking-[-0.02em] truncate">
                  ForgeAI
                </span>
              )}
            </Link>
            {isMobile && (
              <button
                type="button"
                aria-label="Close navigation"
                onClick={closeMobile}
                className="p-1 rounded-[6px] text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>

          {/* Project Switcher */}
          {!isMini && (
            <div className="px-2.5 pt-2.5 pb-1">
              <Popover
                align="left"
                widthClass="w-full"
                fullWidth
                trigger={({ toggle }) => (
                  <button
                    type="button"
                    onClick={toggle}
                    className="w-full flex items-center justify-between gap-2 h-8 px-2.5 rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)] text-left transition-colors cursor-pointer"
                  >
                    <span className="text-[12.5px] font-medium text-[var(--text-primary)] truncate">
                      {projectId ? (projectQuery.data?.name ?? projectId) : 'Select a project...'}
                    </span>
                    <ChevronDown className="w-3.5 h-3.5 text-[var(--text-muted)] shrink-0" />
                  </button>
                )}
              >
                {({ close }) => (
                  <div className="space-y-0.5">
                    <div className="px-1.5 pb-1 text-[10px] font-mono uppercase tracking-[0.08em] text-[var(--text-muted)]">
                      Switch Project
                    </div>
                    {allProjects.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => {
                          navigate(`/projects/${p.id}`);
                          close();
                          closeMobile();
                        }}
                        className={`w-full flex items-center justify-between gap-2 px-2 py-1.5 rounded-[6px] text-left text-[12.5px] transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-primary)] focus-visible:ring-inset ${
                          p.id === projectId
                            ? 'bg-[var(--accent-soft)] text-[var(--accent-primary)] font-medium'
                            : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]'
                        }`}
                      >
                        <span className="truncate">{p.name}</span>
                        {p.latest_score !== null && p.latest_score !== undefined && (
                          <span className="font-mono text-[11px] tabular-nums shrink-0">
                            {(p.latest_score * 100).toFixed(0)}%
                          </span>
                        )}
                      </button>
                    ))}
                    {allProjects.length === 0 && (
                      <div className="px-2 py-2 text-[12px] text-[var(--text-muted)]">No projects yet.</div>
                    )}
                  </div>
                )}
              </Popover>
            </div>
          )}

          {/* Workspace Group */}
          <nav aria-label="Workspace navigation" className="px-2.5 pt-2.5 pb-1 space-y-0.5">
            {!isMini && (
              <div className="px-2.5 pb-1 text-[10px] font-mono uppercase tracking-[0.08em] text-[var(--text-muted)]">
                Workspace
              </div>
            )}
            <NavItem
              to="/"
              icon={<FolderKanban className="w-4 h-4" />}
              label="Projects"
              collapsed={isMini}
              end
              onClick={closeMobile}
            />
            {projectId ? (
              <NavItem
                to={`/projects/${projectId}`}
                icon={<LayoutDashboard className="w-4 h-4" />}
                label="Overview"
                collapsed={isMini}
                end
                onClick={closeMobile}
              />
            ) : (
              <NavItem
                to="/playground"
                icon={<MessageSquare className="w-4 h-4" />}
                label="Playground"
                collapsed={isMini}
                onClick={closeMobile}
              />
            )}
          </nav>

          {/* Project Scoped Groups */}
          {projectId && (
            <nav aria-label="Project navigation" className="px-2.5 pb-3 space-y-3 mt-2">
              <div className="space-y-0.5">
                {!isMini && (
                  <div className="px-2.5 pb-1 text-[10px] font-mono uppercase tracking-[0.08em] text-[var(--text-muted)]">
                    Build
                  </div>
                )}
                <NavItem
                  to={`/projects/${projectId}/knowledge-base`}
                  icon={<FileText className="w-4 h-4" />}
                  label="Knowledge Base"
                  collapsed={isMini}
                  onClick={closeMobile}
                />
                <NavItem
                  to={`/projects/${projectId}/requirements`}
                  icon={<ShieldCheck className="w-4 h-4" />}
                  label="Requirements"
                  collapsed={isMini}
                  onClick={closeMobile}
                />
                <NavItem
                  to={`/projects/${projectId}/agent`}
                  icon={<Bot className="w-4 h-4" />}
                  label="Agent Configuration"
                  collapsed={isMini}
                  onClick={closeMobile}
                />
              </div>

              <div className="space-y-0.5">
                {!isMini && (
                  <div className="px-2.5 pb-1 text-[10px] font-mono uppercase tracking-[0.08em] text-[var(--text-muted)]">
                    Quality
                  </div>
                )}
                <NavItem
                  to={`/projects/${projectId}/evaluations`}
                  icon={<TestTube2 className="w-4 h-4" />}
                  label="Evaluations"
                  collapsed={isMini}
                  onClick={closeMobile}
                />
                <NavItem
                  to={`/projects/${projectId}/optimization`}
                  icon={<GitBranch className="w-4 h-4" />}
                  label="Optimization"
                  collapsed={isMini}
                  onClick={closeMobile}
                />
                <NavItem
                  to={`/projects/${projectId}/playground`}
                  icon={<MessageSquare className="w-4 h-4" />}
                  label="Playground"
                  collapsed={isMini}
                  onClick={closeMobile}
                />
              </div>

              <div className="space-y-0.5">
                {!isMini && (
                  <div className="px-2.5 pb-1 text-[10px] font-mono uppercase tracking-[0.08em] text-[var(--text-muted)]">
                    Ship
                  </div>
                )}
                <NavItem
                  to={`/projects/${projectId}/reports`}
                  icon={<Package className="w-4 h-4" />}
                  label="Reports"
                  collapsed={isMini}
                  onClick={closeMobile}
                />
              </div>
            </nav>
          )}
        </div>

        {/* Bottom collapse */}
        {!isMobile && (
          <div className="p-2.5 border-t border-[var(--border-subtle)] flex items-center gap-1">
            <button
              type="button"
              onClick={() => setCollapsed((v) => !v)}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className={`flex-1 flex items-center gap-2 h-8 px-2 rounded-[6px] text-[12px] font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer ${
                collapsed ? 'justify-center px-0' : ''
              }`}
            >
              {collapsed ? (
                <PanelLeftOpen className="w-4 h-4 shrink-0" />
              ) : (
                <>
                  <PanelLeftClose className="w-4 h-4 shrink-0" />
                  <span>Collapse</span>
                </>
              )}
            </button>
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="min-h-screen flex bg-[var(--bg-base)] text-[var(--text-primary)]">
      {/* Desktop sidebar */}
      <aside
        className={`hidden lg:flex flex-col shrink-0 sticky top-0 h-screen bg-[var(--bg-subtle)] border-r border-[var(--border-subtle)] transition-[width] duration-200 ${
          collapsed ? 'w-[56px]' : 'w-[220px]'
        }`}
      >
        {sidebarContent(false)}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-[2px]"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-[240px] max-w-[85vw] bg-[var(--bg-subtle)] border-r border-[var(--border-subtle)] h-full shadow-2xl">
            {sidebarContent(true)}
          </aside>
        </div>
      )}

      {/* Main workspace column */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-12 bg-[var(--bg-subtle)]/90 backdrop-blur-md border-b border-[var(--border-subtle)] px-4 sm:px-6 flex items-center justify-between gap-4 sticky top-0 z-20">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 rounded-[6px] text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-hover)] cursor-pointer"
            >
              <Menu className="w-4 h-4" />
            </button>

            <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-[12.5px] min-w-0">
              <Link
                to="/"
                className="text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors shrink-0"
              >
                Projects
              </Link>
              {projectId && (
                <>
                  <ChevronRight className="w-3.5 h-3.5 text-[var(--text-muted)]/60 shrink-0" />
                  <Link
                    to={`/projects/${projectId}`}
                    className="text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors truncate max-w-[160px] sm:max-w-[240px]"
                  >
                    {projectQuery.data?.name ?? projectId}
                  </Link>
                </>
              )}
              {(projectId || location.pathname === '/playground') && (
                <>
                  <ChevronRight className="w-3.5 h-3.5 text-[var(--text-muted)]/60 shrink-0" />
                  <span className="font-medium text-[var(--text-primary)] truncate">{sectionLabel}</span>
                </>
              )}
            </nav>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            {/* Quick Search / Command Palette Trigger */}
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              className="hidden md:inline-flex items-center gap-2 h-7 px-2.5 rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)] text-[12px] text-[var(--text-muted)] hover:text-[var(--text-secondary)] transition-colors cursor-pointer shrink-0 whitespace-nowrap"
            >
              <Search className="w-3 h-3 shrink-0" />
              <span>Search...</span>
            </button>

            {/* Compact Mono Provider Status Pill */}
            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              className="inline-flex items-center gap-2 h-7 px-2.5 rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)] text-[11.5px] font-mono text-[var(--text-primary)] transition-colors cursor-pointer"
            >
              <span
                className={`uppercase tracking-[0.04em] font-medium ${
                  provider?.actual_llm_execution ? 'text-[var(--status-green)]' : 'text-[var(--status-amber)]'
                }`}
              >
                {provider ? (provider.actual_llm_execution ? 'LIVE LLM' : 'FALLBACK') : 'CHECKING'}
              </span>
              {provider && (
                <span className="text-[var(--text-muted)] hidden lg:inline border-l border-[var(--border-subtle)] pl-2">
                  {provider.configured_model}
                </span>
              )}
            </button>

            {/* Theme toggle */}
            <button
              type="button"
              aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
              onClick={toggleTheme}
              className="h-7 w-7 inline-flex items-center justify-center rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)] text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors cursor-pointer"
            >
              {theme === 'dark' ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
            </button>

            {/* Settings Drawer Trigger */}
            <button
              type="button"
              aria-label="Provider & workspace settings"
              onClick={() => setSettingsOpen(true)}
              className="h-7 w-7 inline-flex items-center justify-center rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)] text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors cursor-pointer"
            >
              <Settings className="w-3.5 h-3.5" />
            </button>
          </div>
        </header>

        {/* Project-scoped Pipeline Stepper Strip */}
        {projectId && pipelineStages.length > 0 && (
          <div className="border-b border-[var(--border-subtle)] bg-[var(--bg-base)]/80 px-4 sm:px-6 py-2">
            <div className="max-w-[1280px] mx-auto">
              <PipelineStepper steps={pipelineStages} currentPath={location.pathname} />
            </div>
          </div>
        )}

        <main className="flex-1 min-w-0">
          <div className="max-w-[1280px] mx-auto px-4 sm:px-6 lg:px-8 py-6">{children}</div>
        </main>
      </div>

      {/* Right-side Provider & Workspace Settings Drawer */}
      <Drawer
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        title="Settings"
        widthClass="max-w-md"
        footer={
          <div className="flex items-center justify-end gap-2">
            <Button variant="secondary" onClick={() => setSettingsOpen(false)}>
              Close
            </Button>
            <Button
              variant="primary"
              loading={validateProviderMut.isPending}
              onClick={() => validateProviderMut.mutate()}
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Test Connection
            </Button>
          </div>
        }
      >
        <div className="space-y-6">
          {/* Theme Switcher */}
          <div className="space-y-2">
            <div className="text-[11px] font-mono uppercase tracking-[0.08em] text-[var(--text-muted)]">
              Appearance
            </div>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => theme !== 'dark' && toggleTheme()}
                className={`flex items-center gap-2.5 p-3 rounded-[8px] border text-left transition-colors cursor-pointer ${
                  theme === 'dark'
                    ? 'border-[var(--accent-primary)] bg-[var(--accent-soft)] text-[var(--text-primary)]'
                    : 'border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:border-[var(--border-strong)]'
                }`}
              >
                <Moon className="w-4 h-4 text-[var(--accent-primary)]" />
                <div className="text-[13px] font-medium">Dark</div>
              </button>
              <button
                type="button"
                onClick={() => theme !== 'light' && toggleTheme()}
                className={`flex items-center gap-2.5 p-3 rounded-[8px] border text-left transition-colors cursor-pointer ${
                  theme === 'light'
                    ? 'border-[var(--accent-primary)] bg-[var(--accent-soft)] text-[var(--text-primary)]'
                    : 'border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:border-[var(--border-strong)]'
                }`}
              >
                <Sun className="w-4 h-4 text-[var(--accent-primary)]" />
                <div className="text-[13px] font-medium">Light</div>
              </button>
            </div>
          </div>

          {/* Provider Status */}
          {provider ? (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.08em] text-[var(--text-muted)]">
                  <Activity className="w-3.5 h-3.5 text-[var(--accent-primary)]" />
                  Execution Mode
                </div>
                <Badge tone={provider.actual_llm_execution ? 'green' : 'amber'} dot mono>
                  {provider.actual_llm_execution ? 'LIVE LLM' : 'DETERMINISTIC FALLBACK'}
                </Badge>
              </div>

              <dl className="divide-y divide-[var(--border-subtle)] border border-[var(--border-subtle)] rounded-[8px] bg-[var(--bg-subtle)] text-[12.5px]">
                {[
                  ['Configured provider', provider.configured_provider],
                  ['Active provider', provider.active_provider],
                  ['Generator model', provider.configured_model],
                  ['Judge model', provider.judge_model],
                  ['Embedding backend', provider.embedding_backend],
                  [
                    'Last latency',
                    provider.telemetry?.last_latency_ms !== null && provider.telemetry?.last_latency_ms !== undefined
                      ? `${provider.telemetry.last_latency_ms} ms`
                      : '—',
                  ],
                  [
                    'Cumulative tokens',
                    provider.telemetry?.cumulative_usage?.total_tokens
                      ? String(provider.telemetry.cumulative_usage.total_tokens)
                      : '0 (fallback)',
                  ],
                  [
                    'Last live request',
                    provider.telemetry?.last_successful_request
                      ? new Date(provider.telemetry.last_successful_request).toLocaleString()
                      : 'None',
                  ],
                ].map(([k, v]) => (
                  <div key={k} className="flex items-center justify-between gap-4 px-3 py-2">
                    <dt className="text-[var(--text-muted)]">{k}</dt>
                    <dd className="font-mono text-[12px] text-[var(--text-primary)] tabular-nums text-right truncate">
                      {v}
                    </dd>
                  </div>
                ))}
              </dl>

              {(provider.fallback_reason || provider.telemetry?.last_error) && (
                <div className="text-[12.5px] text-[var(--status-amber)] bg-[var(--status-amber-soft)] border border-[var(--status-amber)]/30 rounded-[8px] px-3 py-2.5 leading-relaxed">
                  {provider.telemetry?.last_error || provider.fallback_reason}
                </div>
              )}
            </div>
          ) : (
            <p className="text-[13px] text-[var(--text-muted)]">Loading provider status...</p>
          )}
        </div>
      </Drawer>

      {/* Command Palette */}
      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        projectId={projectId}
        onOpenSettings={() => setSettingsOpen(true)}
        onTestProvider={() => validateProviderMut.mutate()}
      />
    </div>
  );
}
