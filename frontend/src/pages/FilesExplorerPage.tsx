import React, { useEffect, useState } from 'react';
import { AlertCircle, Loader2, RefreshCw } from 'lucide-react';
import type { GeneratedFileItem } from '../types/factory';
import { CodeViewer } from '../components/files/CodeViewer';
import { FileExplorer } from '../components/files/FileExplorer';
import { detectLanguageFromPath } from '../services/workflowMapper';

interface FilesExplorerPageProps {
  projectId: string | null;
  filePaths: string[];
  fileContents: Record<string, string>;
  isLoadingFile: boolean;
  fileError: string | null;
  onLoadFile: (relativePath: string) => Promise<void>;
  onRefreshFiles: () => void;
}

export const FilesExplorerPage: React.FC<FilesExplorerPageProps> = ({
  projectId,
  filePaths,
  fileContents,
  isLoadingFile,
  fileError,
  onLoadFile,
  onRefreshFiles,
}) => {
  const [selectedPath, setSelectedPath] = useState<string | null>(filePaths[0] ?? null);

  useEffect(() => {
    if (filePaths.length === 0) {
      setSelectedPath(null);
      return;
    }
    if (!selectedPath || !filePaths.includes(selectedPath)) {
      const next = filePaths[0];
      setSelectedPath(next);
      void onLoadFile(next);
    }
  }, [projectId, filePaths]);

  const handleSelectFile = (path: string) => {
    setSelectedPath(path);
    void onLoadFile(path);
  };

  const fileNodes: GeneratedFileItem[] = filePaths.map((relativePath) => {
    const content = fileContents[relativePath] ?? '';
    return {
      relativePath,
      language: detectLanguageFromPath(relativePath),
      sizeBytes: content ? new TextEncoder().encode(content).length : 0,
      lineCount: content ? content.split('\n').length : 0,
      content,
    };
  });

  const activeFile: GeneratedFileItem | null =
    selectedPath && fileContents[selectedPath] !== undefined
      ? fileNodes.find((f) => f.relativePath === selectedPath) ?? null
      : null;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="text-xs" style={{ color: 'var(--text-secondary)' }}>
          {projectId
            ? `Workspace: workspaces/${projectId}/`
            : 'Select or create a project to inspect generated files.'}
        </div>
        <button
          type="button"
          disabled={!projectId}
          onClick={onRefreshFiles}
          className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium hover:bg-slate-500/10 disabled:opacity-50"
          style={{ borderColor: 'var(--border-strong)' }}
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh Workspace
        </button>
      </div>

      {fileError && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-300"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
          <span>{fileError}</span>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="lg:col-span-4 xl:col-span-3">
          <FileExplorer
            files={fileNodes}
            selectedPath={selectedPath}
            onSelectFile={handleSelectFile}
          />
        </div>
        <div className="lg:col-span-8 xl:col-span-9">
          {isLoadingFile && !activeFile ? (
            <div
              className="flex min-h-[380px] items-center justify-center gap-2 rounded-xl border text-xs"
              style={{
                backgroundColor: 'var(--bg-surface)',
                borderColor: 'var(--border-subtle)',
                color: 'var(--text-secondary)',
              }}
            >
              <Loader2 className="h-4 w-4 animate-spin text-blue-400" />
              Loading file content from workspace...
            </div>
          ) : (
            <CodeViewer file={activeFile} />
          )}
        </div>
      </div>
    </div>
  );
};
