import React from 'react';
import {
  Activity,
  BookOpen,
  Bug,
  Cpu,
  FolderCode,
  FlaskConical,
  LayoutDashboard,
  PlusCircle,
  Settings,
  X,
} from 'lucide-react';
import type { PageId, ProjectDTO } from '../../types/factory';

interface SidebarProps {
  activePage: PageId;
  onSelectPage: (page: PageId) => void;
  projects: ProjectDTO[];
  activeProjectId: string | null;
  onSelectProject: (projectId: string) => void;
  backendConnected: boolean;
  geminiConfigured: boolean;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const NAV_ITEMS: Array<{ id: PageId; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'create', label: 'New Project', icon: PlusCircle },
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'workflow', label: 'Workflow Pipeline', icon: Activity },
  { id: 'files', label: 'Files Explorer', icon: FolderCode },
  { id: 'testing', label: 'Testing Results', icon: FlaskConical },
  { id: 'debugging', label: 'Debugging', icon: Bug },
  { id: 'documentation', label: 'Documentation', icon: BookOpen },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export const Sidebar: React.FC<SidebarProps> = ({
  activePage,
  onSelectPage,
  projects,
  activeProjectId,
  onSelectProject,
  backendConnected,
  geminiConfigured,
  mobileOpen,
  onCloseMobile,
}) => {
  const content = (
    <div
      className="flex h-full w-64 flex-col border-r"
      style={{
        backgroundColor: 'var(--bg-surface)',
        borderColor: 'var(--border-subtle)',
      }}
    >
      <div
        className="flex items-center justify-between border-b px-4 py-4"
        style={{ borderColor: 'var(--border-subtle)' }}
      >
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600/20 text-blue-400 ring-1 ring-blue-500/30">
            <Cpu className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight">PatchPilot Factory</div>
            <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
              Agentic SDLC Workspace
            </div>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded-md p-1 lg:hidden"
          style={{ color: 'var(--text-secondary)' }}
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="border-b px-3 py-3" style={{ borderColor: 'var(--border-subtle)' }}>
        <label
          htmlFor="active-project-select"
          className="mb-1.5 block text-[11px] font-semibold uppercase tracking-wider"
          style={{ color: 'var(--text-muted)' }}
        >
          Active Project ({projects.length})
        </label>
        <select
          id="active-project-select"
          value={activeProjectId ?? ''}
          disabled={projects.length === 0}
          onChange={(e) => onSelectProject(e.target.value)}
          className="w-full rounded-lg border px-2.5 py-1.5 text-xs font-medium outline-none focus:border-blue-500 disabled:opacity-50"
          style={{
            backgroundColor: 'var(--bg-elevated)',
            borderColor: 'var(--border-strong)',
            color: 'var(--text-primary)',
          }}
        >
          {projects.length === 0 ? (
            <option value="">No projects in database</option>
          ) : (
            projects.map((proj) => (
              <option key={proj.id} value={proj.id}>
                {proj.name} ({proj.status})
              </option>
            ))
          )}
        </select>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-3" aria-label="Primary">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activePage === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                onSelectPage(item.id);
                onCloseMobile();
              }}
              className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors ${
                active
                  ? 'bg-blue-600/15 text-blue-400 ring-1 ring-blue-500/30'
                  : 'hover:bg-slate-500/10'
              }`}
              style={{
                color: active ? undefined : 'var(--text-secondary)',
              }}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div
        className="border-t px-4 py-3 text-[11px]"
        style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-muted)' }}
      >
        <div
          className={`font-medium ${
            backendConnected ? 'text-emerald-400' : 'text-rose-400'
          }`}
        >
          {backendConnected ? 'FastAPI Backend Connected' : 'Backend Unreachable'}
        </div>
        <div className="mt-0.5 leading-relaxed">
          Gemini API:{' '}
          <span className={geminiConfigured ? 'text-emerald-400' : 'text-amber-400'}>
            {geminiConfigured ? 'Configured (.env)' : 'Not configured'}
          </span>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden lg:block lg:shrink-0">{content}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/60" onClick={onCloseMobile} />
          <div className="relative z-10 h-full">{content}</div>
        </div>
      )}
    </>
  );
};
