import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Eye, FileText, Trash2, Upload } from 'lucide-react';
import { useRef, useState, type DragEvent } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../api/client';
import type { DocumentItem } from '../api/types';
import { CodeBlock } from '../components/content/CodeBlock';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { DataTable, type DataColumn } from '../components/ui/DataTable';
import { EmptyState, ErrorBanner, LoadingSkeleton } from '../components/ui/EmptyState';
import { ModalDialog } from '../components/ui/ModalDialog';
import { Drawer } from '../components/ui/Overlays';
import { PageHeader } from '../components/ui/PageHeader';
import { useToast } from '../components/ui/Toast';

const ALLOWED_EXTS = ['.pdf', '.csv', '.txt', '.md', '.json'];
const MAX_BYTES = 15 * 1024 * 1024;

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function KnowledgeBasePage() {
  const { projectId } = useParams<{ projectId: string }>();
  const qc = useQueryClient();
  const { notify } = useToast();

  const fileInputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const [previewDocId, setPreviewDocId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DocumentItem | null>(null);

  const docsQuery = useQuery({
    queryKey: ['documents', projectId],
    queryFn: () => api.listDocuments(projectId!),
    enabled: Boolean(projectId),
  });

  const previewQuery = useQuery({
    queryKey: ['document-preview', previewDocId],
    queryFn: () => api.previewDocument(previewDocId!),
    enabled: Boolean(previewDocId),
  });

  const uploadMut = useMutation({
    mutationFn: (files: File[]) => api.uploadDocuments(projectId!, files),
    onSuccess: (res) => {
      setUploadError('');
      notify(`Uploaded ${res.documents.length} file(s)`, 'success');
      qc.invalidateQueries({ queryKey: ['documents', projectId] });
      qc.invalidateQueries({ queryKey: ['project', projectId] });
    },
    onError: (err: Error) => setUploadError(err.message),
  });

  const deleteMut = useMutation({
    mutationFn: (docId: string) => api.deleteDocument(docId),
    onSuccess: () => {
      setDeleteTarget(null);
      notify('Document removed', 'success');
      qc.invalidateQueries({ queryKey: ['documents', projectId] });
      qc.invalidateQueries({ queryKey: ['project', projectId] });
    },
    onError: (err: Error) => setUploadError(err.message),
  });

  const handleFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const files = Array.from(fileList);
    for (const f of files) {
      const lower = f.name.toLowerCase();
      if (!ALLOWED_EXTS.some((ext) => lower.endsWith(ext))) {
        setUploadError(`Unsupported file type for '${f.name}'. Allowed: ${ALLOWED_EXTS.join(', ')}`);
        return;
      }
      if (f.size === 0 || f.size > MAX_BYTES) {
        setUploadError(`File '${f.name}' must be between 1 byte and 15 MB.`);
        return;
      }
    }
    setUploadError('');
    uploadMut.mutate(files);
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    handleFiles(e.dataTransfer.files);
  };

  const docs = docsQuery.data?.documents ?? [];

  const columns: DataColumn<DocumentItem>[] = [
    {
      key: 'name',
      header: 'File name',
      render: (d) => (
        <div className="flex items-center gap-2.5">
          <FileText className="w-4 h-4 text-[var(--accent-primary)] shrink-0" />
          <span className="font-mono text-[13px] font-medium text-[var(--text-primary)]">{d.filename}</span>
        </div>
      ),
    },
    {
      key: 'type',
      header: 'Type',
      render: (d) => (
        <Badge tone="neutral" mono>
          {d.extension.replace('.', '').toUpperCase()}
        </Badge>
      ),
    },
    {
      key: 'size',
      header: 'Size',
      align: 'right',
      render: (d) => <span className="font-mono text-[12px] text-[var(--text-muted)]">{formatBytes(d.size_bytes)}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (d) => (
        <Badge tone={d.indexing_status === 'indexed' ? 'green' : d.status === 'processed' ? 'teal' : 'amber'} dot mono>
          {d.indexing_status === 'indexed' ? 'Indexed' : d.status}
        </Badge>
      ),
    },
    {
      key: 'chunks',
      header: 'Chunks',
      align: 'right',
      render: (d) => <span className="font-mono text-[12.5px] text-[var(--text-primary)]">{d.chunk_count}</span>,
    },
    {
      key: 'date',
      header: 'Uploaded',
      align: 'right',
      render: (d) => (
        <span className="font-mono text-[12px] text-[var(--text-muted)] whitespace-nowrap">
          {new Date(d.created_at).toLocaleDateString()}
        </span>
      ),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (d) => (
        <div className="inline-flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
          <Button variant="ghost" size="sm" aria-label={`Preview ${d.filename}`} onClick={() => setPreviewDocId(d.id)}>
            <Eye className="w-3.5 h-3.5" />
          </Button>
          <Button variant="ghost" size="sm" aria-label={`Delete ${d.filename}`} onClick={() => setDeleteTarget(d)}>
            <Trash2 className="w-3.5 h-3.5 text-[var(--status-red)]" />
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Knowledge Base"
        serif
        actions={
          <Button variant="primary" loading={uploadMut.isPending} onClick={() => fileInputRef.current?.click()}>
            <Upload className="w-3.5 h-3.5" />
            Upload Files
          </Button>
        }
      />

      <input
        ref={fileInputRef}
        type="file"
        multiple
        accept={ALLOWED_EXTS.join(',')}
        className="hidden"
        onChange={(e) => {
          handleFiles(e.target.files);
          e.target.value = '';
        }}
      />

      {uploadError && <ErrorBanner message={uploadError} />}

      {/* Compact drag-and-drop dropzone */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`flex items-center justify-between gap-4 px-5 py-4 rounded-[10px] border border-dashed transition-colors ${
          dragging
            ? 'border-[var(--accent-primary)] bg-[var(--accent-soft)]'
            : 'border-[var(--border-strong)] bg-[var(--bg-surface)]'
        }`}
      >
        <div className="flex items-center gap-3 min-w-0">
          <Upload className="w-4 h-4 text-[var(--accent-primary)] shrink-0" />
          <span className="text-[13px] text-[var(--text-secondary)] truncate">
            Drop files here to add them to this project&apos;s isolated knowledge base.
          </span>
        </div>
        <Button variant="secondary" size="sm" onClick={() => fileInputRef.current?.click()}>
          Browse
        </Button>
      </div>

      {docsQuery.isLoading ? (
        <LoadingSkeleton rows={4} />
      ) : docsQuery.isError ? (
        <ErrorBanner message={(docsQuery.error as Error).message} />
      ) : docs.length === 0 ? (
        <EmptyState
          icon={<FileText className="w-5 h-5" />}
          title="No documents uploaded"
          description="Upload reference documents to build this agent's isolated index."
        />
      ) : (
        <DataTable
          caption="Project documents"
          columns={columns}
          rows={docs}
          rowKey={(d) => d.id}
          onRowClick={(d) => setPreviewDocId(d.id)}
        />
      )}

      {/* Slide-over Document Preview Drawer */}
      <Drawer
        open={Boolean(previewDocId)}
        onClose={() => setPreviewDocId(null)}
        title={previewQuery.data?.filename ?? 'Document Preview'}
        subtitle={
          previewQuery.data
            ? `${previewQuery.data.page_count} pages · ${previewQuery.data.chunk_count} chunks · ${previewQuery.data.total_chars.toLocaleString()} chars`
            : undefined
        }
        widthClass="max-w-2xl"
      >
        {previewQuery.isLoading ? (
          <LoadingSkeleton rows={4} />
        ) : previewQuery.data ? (
          <CodeBlock
            code={previewQuery.data.preview}
            language="text"
            title={previewQuery.data.filename}
            maxHeight="72vh"
          />
        ) : (
          <p className="text-[13.5px] text-[var(--status-red)]">Could not load document preview.</p>
        )}
      </Drawer>

      <ModalDialog open={Boolean(deleteTarget)} onClose={() => setDeleteTarget(null)} title="Delete Document">
        <p className="text-[13.5px] text-[var(--text-secondary)] leading-relaxed">
          Remove <strong className="font-mono text-[var(--text-primary)]">{deleteTarget?.filename}</strong> from this
          knowledge base?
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
