import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FolderPlus, LayoutGrid, List, Pencil, Search, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { useNavigate } from 'react-router-dom';
import { z } from 'zod';
import { api } from '../api/client';
import type { ProjectSummary } from '../api/types';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { DataTable, type DataColumn } from '../components/ui/DataTable';
import { EmptyState, ErrorBanner, LoadingSkeleton } from '../components/ui/EmptyState';
import { ModalDialog } from '../components/ui/ModalDialog';
import { PageHeader } from '../components/ui/PageHeader';
import { ScoreBadge } from '../components/ui/Primitives';
import { useToast } from '../components/ui/Toast';

const createSchema = z.object({
  name: z.string().min(2, 'Project name must be at least 2 characters.'),
  business_brief: z.string().min(10, 'Business brief must be at least 10 characters.'),
  domain: z.string().optional(),
  description: z.string().optional(),
});

type CreateFormValues = z.infer<typeof createSchema>;

const renameSchema = z.object({
  name: z.string().min(2, 'Project name must be at least 2 characters.'),
});

type RenameFormValues = z.infer<typeof renameSchema>;

function statusTone(status: string) {
  if (status === 'completed') return 'green';
  if (status === 'running' || status === 'queued') return 'accent';
  if (status === 'failed') return 'red';
  return 'neutral';
}

export function ProjectsPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { notify } = useToast();

  const [searchText, setSearchText] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [viewMode, setViewMode] = useState<'table' | 'grid'>('table');
  const [createOpen, setCreateOpen] = useState(false);
  const [renameTarget, setRenameTarget] = useState<ProjectSummary | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<ProjectSummary | null>(null);
  const [actionError, setActionError] = useState('');

  const projectsQuery = useQuery({
    queryKey: ['projects', searchText, statusFilter],
    queryFn: () => api.listProjects(searchText, statusFilter === 'all' ? '' : statusFilter),
  });

  const createForm = useForm<CreateFormValues>({
    resolver: zodResolver(createSchema),
    mode: 'onBlur',
    defaultValues: { name: '', business_brief: '', domain: '', description: '' },
  });

  const renameForm = useForm<RenameFormValues>({
    resolver: zodResolver(renameSchema),
    mode: 'onBlur',
    defaultValues: { name: '' },
  });

  const createMut = useMutation({
    mutationFn: (vals: CreateFormValues) =>
      api.createProject({
        name: vals.name,
        business_brief: vals.business_brief,
        domain: vals.domain || 'Unclassified',
        description: vals.description || '',
      }),
    onSuccess: (proj) => {
      qc.invalidateQueries({ queryKey: ['projects'] });
      createForm.reset();
      setCreateOpen(false);
      notify(`Created ${proj.name}`, 'success');
      navigate(`/projects/${proj.id}`);
    },
    onError: (err: Error) => setActionError(err.message),
  });

  const renameMut = useMutation({
    mutationFn: ({ id, name }: { id: string; name: string }) => api.updateProject(id, { name }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['projects'] });
      setRenameTarget(null);
      notify('Project renamed', 'success');
    },
    onError: (err: Error) => setActionError(err.message),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => api.deleteProject(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['projects'] });
      setDeleteTarget(null);
      notify('Project deleted', 'success');
    },
    onError: (err: Error) => setActionError(err.message),
  });

  const projects = projectsQuery.data?.projects ?? [];

  const columns: DataColumn<ProjectSummary>[] = [
    {
      key: 'name',
      header: 'Project',
      render: (p) => (
        <div className="min-w-[200px]">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              navigate(`/projects/${p.id}`);
            }}
            className="text-[13.5px] font-medium text-[var(--text-primary)] hover:text-[var(--accent-primary)] text-left cursor-pointer transition-colors"
          >
            {p.name}
          </button>
          <div className="text-[11.5px] font-mono text-[var(--text-muted)] mt-0.5">{p.domain}</div>
        </div>
      ),
    },
    {
      key: 'docs',
      header: 'Docs',
      align: 'right',
      render: (p) => <span className="font-mono text-[12.5px] text-[var(--text-secondary)]">{p.document_count}</span>,
    },
    {
      key: 'run',
      header: 'Latest Run',
      render: (p) => (
        <Badge tone={statusTone(p.latest_run_status)} dot mono>
          {p.latest_run_status}
        </Badge>
      ),
    },
    {
      key: 'agent',
      header: 'Agent',
      render: (p) => (
        <Badge tone={p.agent_status === 'ready' ? 'green' : 'neutral'} mono>
          {p.agent_status === 'ready' ? 'Ready' : 'Not built'}
        </Badge>
      ),
    },
    {
      key: 'score',
      header: 'Score',
      align: 'right',
      render: (p) => <ScoreBadge score={p.latest_score} />,
    },
    {
      key: 'updated',
      header: 'Updated',
      align: 'right',
      render: (p) => (
        <span className="font-mono text-[12px] text-[var(--text-muted)] whitespace-nowrap">
          {new Date(p.updated_at).toLocaleDateString()}
        </span>
      ),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (p) => (
        <div className="inline-flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
          <Button
            variant="ghost"
            size="sm"
            aria-label={`Rename ${p.name}`}
            onClick={() => {
              setRenameTarget(p);
              renameForm.reset({ name: p.name });
            }}
          >
            <Pencil className="w-3.5 h-3.5" />
          </Button>
          <Button
            variant="ghost"
            size="sm"
            aria-label={`Delete ${p.name}`}
            onClick={() => setDeleteTarget(p)}
          >
            <Trash2 className="w-3.5 h-3.5 text-[var(--status-red)]" />
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Projects"
        serif
        actions={
          <Button variant="primary" onClick={() => setCreateOpen(true)}>
            <FolderPlus className="w-4 h-4" />
            Create Project
          </Button>
        }
      />

      {actionError && <ErrorBanner message={actionError} />}

      <div role="search" className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5 flex-1">
          <div className="relative flex-1 min-w-[220px] max-w-sm">
            <Search
              className="w-3.5 h-3.5 text-[var(--text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            />
            <label htmlFor="project-search" className="sr-only">
              Search projects
            </label>
            <input
              id="project-search"
              type="search"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="Search projects..."
              className="input-base pl-9"
            />
          </div>

          <label htmlFor="project-status-filter" className="sr-only">
            Filter by status
          </label>
          <select
            id="project-status-filter"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="input-base w-auto min-w-[140px]"
          >
            <option value="all">All statuses</option>
            <option value="completed">Completed</option>
            <option value="running">Running</option>
            <option value="not_run">Not run</option>
          </select>
        </div>

        <div className="inline-flex rounded-[6px] border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-0.5">
          <button
            type="button"
            aria-label="Table view"
            onClick={() => setViewMode('table')}
            className={`h-7 w-7 inline-flex items-center justify-center rounded-[4px] cursor-pointer transition-colors ${
              viewMode === 'table'
                ? 'bg-[var(--bg-raised)] text-[var(--text-primary)]'
                : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
            }`}
          >
            <List className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            aria-label="Grid view"
            onClick={() => setViewMode('grid')}
            className={`h-7 w-7 inline-flex items-center justify-center rounded-[4px] cursor-pointer transition-colors ${
              viewMode === 'grid'
                ? 'bg-[var(--bg-raised)] text-[var(--text-primary)]'
                : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
            }`}
          >
            <LayoutGrid className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {projectsQuery.isLoading ? (
        <LoadingSkeleton rows={4} />
      ) : projectsQuery.isError ? (
        <ErrorBanner message={`Failed to load projects: ${(projectsQuery.error as Error).message}`} />
      ) : projects.length === 0 ? (
        <EmptyState
          icon={<FolderPlus className="w-5 h-5" />}
          title="No projects found"
          description="Create a project to upload documents and build an evaluated agent."
          action={
            <Button variant="primary" onClick={() => setCreateOpen(true)}>
              Create Project
            </Button>
          }
        />
      ) : viewMode === 'table' ? (
        <DataTable
          caption="Projects"
          columns={columns}
          rows={projects}
          rowKey={(p) => p.id}
          onRowClick={(p) => navigate(`/projects/${p.id}`)}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {projects.map((p) => (
            <div
              key={p.id}
              onClick={() => navigate(`/projects/${p.id}`)}
              className="surface-panel p-5 hover:border-[var(--border-strong)] hover:bg-[var(--bg-raised)]/50 transition-all cursor-pointer flex flex-col justify-between gap-4"
            >
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-[14.5px] font-semibold text-[var(--text-primary)] truncate">{p.name}</div>
                    <div className="text-[11.5px] font-mono text-[var(--text-muted)] mt-0.5">{p.domain}</div>
                  </div>
                  <ScoreBadge score={p.latest_score} />
                </div>
                <p className="text-[12.5px] text-[var(--text-secondary)] line-clamp-2 leading-relaxed">
                  {p.business_brief}
                </p>
              </div>
              <div className="flex items-center justify-between pt-3 border-t border-[var(--border-subtle)] text-[11.5px] font-mono text-[var(--text-muted)]">
                <span>{p.document_count} docs</span>
                <Badge tone={statusTone(p.latest_run_status)} dot mono>
                  {p.latest_run_status}
                </Badge>
              </div>
            </div>
          ))}
        </div>
      )}

      <ModalDialog open={createOpen} onClose={() => setCreateOpen(false)} title="Create Project">
        <form onSubmit={createForm.handleSubmit((vals) => createMut.mutate(vals))} className="space-y-4">
          <div>
            <label htmlFor="proj-name" className="block text-[12px] font-mono text-[var(--text-secondary)] mb-1.5">
              Project name
            </label>
            <input
              id="proj-name"
              type="text"
              placeholder="e.g. Support Policy Assistant"
              aria-invalid={Boolean(createForm.formState.errors.name)}
              aria-describedby={createForm.formState.errors.name ? 'proj-name-err' : undefined}
              {...createForm.register('name')}
              className="input-base"
            />
            {createForm.formState.errors.name && (
              <p id="proj-name-err" className="text-[12px] text-[var(--status-red)] mt-1">
                {createForm.formState.errors.name.message}
              </p>
            )}
          </div>

          <div>
            <label htmlFor="proj-domain" className="block text-[12px] font-mono text-[var(--text-secondary)] mb-1.5">
              Domain
            </label>
            <input
              id="proj-domain"
              type="text"
              placeholder="e.g. HR Policies, Procurement, Support"
              {...createForm.register('domain')}
              className="input-base"
            />
          </div>

          <div>
            <label htmlFor="proj-brief" className="block text-[12px] font-mono text-[var(--text-secondary)] mb-1.5">
              Business brief
            </label>
            <textarea
              id="proj-brief"
              rows={4}
              placeholder="Describe what the assistant should answer and what it should refuse."
              aria-invalid={Boolean(createForm.formState.errors.business_brief)}
              aria-describedby={createForm.formState.errors.business_brief ? 'proj-brief-err' : undefined}
              {...createForm.register('business_brief')}
              className="textarea-base"
            />
            {createForm.formState.errors.business_brief && (
              <p id="proj-brief-err" className="text-[12px] text-[var(--status-red)] mt-1">
                {createForm.formState.errors.business_brief.message}
              </p>
            )}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" loading={createMut.isPending}>
              Create Project
            </Button>
          </div>
        </form>
      </ModalDialog>

      <ModalDialog open={Boolean(renameTarget)} onClose={() => setRenameTarget(null)} title="Rename Project">
        <form
          onSubmit={renameForm.handleSubmit((vals) => {
            if (renameTarget) renameMut.mutate({ id: renameTarget.id, name: vals.name });
          })}
          className="space-y-4"
        >
          <div>
            <label htmlFor="rename-input" className="block text-[12px] font-mono text-[var(--text-secondary)] mb-1.5">
              Project name
            </label>
            <input
              id="rename-input"
              type="text"
              aria-invalid={Boolean(renameForm.formState.errors.name)}
              {...renameForm.register('name')}
              className="input-base"
            />
            {renameForm.formState.errors.name && (
              <p className="text-[12px] text-[var(--status-red)] mt-1">{renameForm.formState.errors.name.message}</p>
            )}
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setRenameTarget(null)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" loading={renameMut.isPending}>
              Save
            </Button>
          </div>
        </form>
      </ModalDialog>

      <ModalDialog open={Boolean(deleteTarget)} onClose={() => setDeleteTarget(null)} title="Delete Project">
        <p className="text-[13.5px] text-[var(--text-secondary)] leading-relaxed">
          Delete <strong className="text-[var(--text-primary)]">{deleteTarget?.name}</strong> and all associated
          documents, runs, and indexes? This cannot be undone.
        </p>
        <div className="flex justify-end gap-2 pt-5">
          <Button variant="secondary" autoFocus onClick={() => setDeleteTarget(null)}>
            Cancel
          </Button>
          <Button
            variant="danger"
            loading={deleteMut.isPending}
            onClick={() => deleteTarget && deleteMut.mutate(deleteTarget.id)}
          >
            Delete
          </Button>
        </div>
      </ModalDialog>
    </div>
  );
}
