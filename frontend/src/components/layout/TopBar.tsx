import React from 'react';
import { Menu, Moon, RefreshCw, Sun, Terminal, Wifi, WifiOff } from 'lucide-react';
import type { ProjectDTO, WorkflowState } from '../../types/factory';
import type { SseConnectionState } from '../../services/sseClient';
import { StatusBadge } from '../common/StatusBadge';

interface TopBarProps {
  activeProject: ProjectDTO | null;
  workflowState: WorkflowState | string | null;
  pageTitle: string;
  theme: 'dark' | 'light';
  backendConnected: boolean;
  sseState: SseConnectionState;
  isRefreshing: boolean;
  onRefresh: () => void;
  onToggleTheme: () => void;
  onOpenMobileMenu: () => void;
}

export const TopBar: React.FC<TopBarProps> = ({
  activeProject,
  workflowState,
  pageTitle,
  theme,
  backendConnected,
  sseState,
  isRefreshing,
  onRefresh,
  onToggleTheme,
  onOpenMobileMenu,
}) => {
  return (
    <header
      className="flex h-14 shrink-0 items-center justify-between border-b px-4 sm:px-6"
      style={{
        backgroundColor: 'var(--bg-surface)',
        borderColor: 'var(--border-subtle)',
      }}
    >
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="rounded-lg border p-1.5 lg:hidden"
          style={{
            borderColor: 'var(--border-subtle)',
            color: 'var(--text-secondary)',
          }}
          aria-label="Open navigation"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="flex min-w-0 items-center gap-2">
          <Terminal className="hidden h-4 w-4 text-blue-400 sm:block" />
          <h1 className="truncate text-sm font-semibold sm:text-base">{pageTitle}</h1>
          {activeProject && (
            <>
              <span className="hidden text-xs sm:inline" style={{ color: 'var(--text-muted)' }}>
                /
              </span>
              <span
                className="hidden truncate font-mono text-xs sm:inline"
                style={{ color: 'var(--text-secondary)' }}
              >
                {activeProject.name}
              </span>
            </>
          )}
        </div>
      </div>

      <div className="flex items-center gap-2">
        <span
          className={`hidden items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium md:inline-flex ${
            backendConnected
              ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
              : 'border-rose-500/30 bg-rose-500/10 text-rose-400'
          }`}
        >
          {backendConnected ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
          {backendConnected ? 'API Live' : 'API Offline'}
        </span>

        {sseState === 'open' && (
          <span className="hidden rounded-md border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-[11px] font-medium text-blue-400 sm:inline-flex">
            SSE Live
          </span>
        )}

        {workflowState && <StatusBadge status={workflowState} />}

        <button
          type="button"
          onClick={onRefresh}
          disabled={isRefreshing}
          className="rounded-lg border p-1.5 transition-colors hover:bg-slate-500/10 disabled:opacity-50"
          style={{
            borderColor: 'var(--border-subtle)',
            color: 'var(--text-secondary)',
          }}
          title="Refresh data from backend"
          aria-label="Refresh backend data"
        >
          <RefreshCw className={`h-4 w-4 ${isRefreshing ? 'animate-spin' : ''}`} />
        </button>

        <button
          type="button"
          onClick={onToggleTheme}
          className="rounded-lg border p-1.5 transition-colors hover:bg-slate-500/10"
          style={{
            borderColor: 'var(--border-subtle)',
            color: 'var(--text-secondary)',
          }}
          title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
          aria-label="Toggle theme"
        >
          {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
      </div>
    </header>
  );
};
