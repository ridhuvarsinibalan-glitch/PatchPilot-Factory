import React, { useMemo, useState } from 'react';
import {
  ChevronDown,
  ChevronRight,
  FileCode2,
  FileText,
  Folder,
  FolderOpen,
  Search,
} from 'lucide-react';
import type { GeneratedFileItem } from '../../types/factory';

interface FileExplorerProps {
  files: GeneratedFileItem[];
  selectedPath: string | null;
  onSelectFile: (path: string) => void;
}

interface TreeNode {
  name: string;
  fullPath: string;
  isFolder: boolean;
  children: TreeNode[];
  file?: GeneratedFileItem;
}

function buildFileTree(files: GeneratedFileItem[]): TreeNode[] {
  const root: TreeNode[] = [];

  for (const file of files) {
    const parts = file.relativePath.split('/');
    let level = root;
    let currentPath = '';

    parts.forEach((part, idx) => {
      currentPath = currentPath ? `${currentPath}/${part}` : part;
      const isFile = idx === parts.length - 1;
      let existing = level.find((n) => n.name === part && n.isFolder === !isFile);
      if (!existing) {
        existing = {
          name: part,
          fullPath: currentPath,
          isFolder: !isFile,
          children: [],
          file: isFile ? file : undefined,
        };
        level.push(existing);
      }
      level = existing.children;
    });
  }

  const sortNodes = (nodes: TreeNode[]): TreeNode[] =>
    nodes
      .sort((a, b) => {
        if (a.isFolder !== b.isFolder) return a.isFolder ? -1 : 1;
        return a.name.localeCompare(b.name);
      })
      .map((n) => ({ ...n, children: sortNodes(n.children) }));

  return sortNodes(root);
}

export const FileExplorer: React.FC<FileExplorerProps> = ({
  files,
  selectedPath,
  onSelectFile,
}) => {
  const [query, setQuery] = useState('');
  const [collapsedFolders, setCollapsedFolders] = useState<Record<string, boolean>>({});

  const filteredFiles = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return files;
    return files.filter((f) => f.relativePath.toLowerCase().includes(q));
  }, [files, query]);

  const tree = useMemo(() => buildFileTree(filteredFiles), [filteredFiles]);

  const toggleFolder = (path: string) => {
    setCollapsedFolders((prev) => ({ ...prev, [path]: !prev[path] }));
  };

  const renderIcon = (name: string) => {
    if (name.endsWith('.py') || name.endsWith('.ts') || name.endsWith('.tsx')) {
      return <FileCode2 className="h-4 w-4 shrink-0 text-blue-400" />;
    }
    return <FileText className="h-4 w-4 shrink-0 text-slate-400" />;
  };

  const renderNodes = (nodes: TreeNode[], depth = 0) =>
    nodes.map((node) => {
      if (node.isFolder) {
        const isCollapsed = Boolean(collapsedFolders[node.fullPath]);
        return (
          <div key={node.fullPath}>
            <button
              type="button"
              onClick={() => toggleFolder(node.fullPath)}
              className="flex w-full items-center gap-1.5 rounded-md py-1.5 pr-2 text-left text-xs font-medium hover:bg-slate-500/10"
              style={{ paddingLeft: `${depth * 12 + 8}px`, color: 'var(--text-secondary)' }}
            >
              {isCollapsed ? (
                <ChevronRight className="h-3.5 w-3.5 shrink-0" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5 shrink-0" />
              )}
              {isCollapsed ? (
                <Folder className="h-4 w-4 shrink-0 text-amber-400" />
              ) : (
                <FolderOpen className="h-4 w-4 shrink-0 text-amber-400" />
              )}
              <span className="truncate">{node.name}</span>
            </button>
            {!isCollapsed && <div>{renderNodes(node.children, depth + 1)}</div>}
          </div>
        );
      }

      const selected = selectedPath === node.fullPath;
      return (
        <button
          key={node.fullPath}
          type="button"
          onClick={() => onSelectFile(node.fullPath)}
          className={`flex w-full items-center justify-between gap-2 rounded-md py-1.5 pr-2 text-left text-xs font-mono transition ${
            selected ? 'bg-blue-600/20 text-blue-400' : 'hover:bg-slate-500/10'
          }`}
          style={{
            paddingLeft: `${depth * 12 + 20}px`,
            color: selected ? undefined : 'var(--text-primary)',
          }}
        >
          <span className="flex items-center gap-2 truncate">
            {renderIcon(node.name)}
            <span className="truncate">{node.name}</span>
          </span>
          {node.file && (
            <span className="shrink-0 text-[10px]" style={{ color: 'var(--text-muted)' }}>
              {node.file.lineCount}L
            </span>
          )}
        </button>
      );
    });

  return (
    <div
      className="flex h-full flex-col rounded-xl border"
      style={{
        backgroundColor: 'var(--bg-surface)',
        borderColor: 'var(--border-subtle)',
      }}
    >
      <div className="border-b p-3" style={{ borderColor: 'var(--border-subtle)' }}>
        <div className="mb-2 flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider" style={{ color: 'var(--text-muted)' }}>
            Workspace Files
          </span>
          <span className="text-[11px] font-mono" style={{ color: 'var(--text-muted)' }}>
            {files.length} files
          </span>
        </div>
        <div className="relative">
          <Search
            className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5"
            style={{ color: 'var(--text-muted)' }}
          />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter files..."
            className="w-full rounded-lg border py-1.5 pl-8 pr-2.5 text-xs outline-none focus:border-blue-500"
            style={{
              backgroundColor: 'var(--bg-elevated)',
              borderColor: 'var(--border-subtle)',
              color: 'var(--text-primary)',
            }}
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2">
        {tree.length === 0 ? (
          <div className="px-3 py-8 text-center text-xs" style={{ color: 'var(--text-muted)' }}>
            No generated files in this demo workspace yet. Run the workflow demo to preview artifacts.
          </div>
        ) : (
          renderNodes(tree)
        )}
      </div>
    </div>
  );
};
