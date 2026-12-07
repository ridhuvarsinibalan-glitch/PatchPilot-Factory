import React from 'react';
import {
  Activity,
  AlertCircle,
  BookOpen,
  Bug,
  FolderCode,
  FlaskConical,
  Loader2,
  PlusCircle,
  ShieldAlert,
} from 'lucide-react';
import type {
  AgentStageInfo,
  ApprovalRecordDTO,
  ArtifactSummaryDTO,
  EventDTO,
  PageId,
  ProjectDTO,
  ProjectStatsDTO,
  WorkflowDetailDTO,
} from '../types/factory';
import { StatusBadge } from '../components/common/StatusBadge';

interface DashboardPageProps {
  projects: ProjectDTO[];
  stats: ProjectStatsDTO | null;
  activeProject: ProjectDTO | null;
  workflowDetail: WorkflowDetailDTO | null;
  stages: AgentStageInfo[];
  approvals: ApprovalRecordDTO[];
  workspaceFiles: string[];
  artifacts: ArtifactSummaryDTO[];
  events: EventDTO[];
  isLoading: boolean;
  loadError: string | null;
  onSelectProject: (projectId: string) => void;
  onNavigate: (page: PageId) => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({
  projects,
  stats,
  activeProject,
  workflowDetail,
  stages,
  approvals,
  workspaceFiles,
  artifacts,
  events,
  isLoading,
  loadError,
  onSelectProject,
  onNavigate,
}) => {
  const latestTest =
    workflowDetail && workflowDetail.test_reports.length > 0
      ? workflowDetail.test_reports[workflowDetail.test_reports.length - 1]
      : null;
  const completedStages = stages.filter((s) => s.status === 'Completed').length;

  return (
    <div className="space-y-6">
      {loadError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-300"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <div>
            <div className="font-semibold">Backend Connection Error</div>
            <div className="mt-0.5">{loadError}</div>
          </div>
        </div>
      )}

      {isLoading && projects.length === 0 ? (
        <div
          className="flex items-center justify-center gap-2 rounded-xl border p-12 text-sm"
          style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
        >
          <Loader2 className="h-5 w-5 animate-spin text-blue-400" />
          Loading factory telemetry from FastAPI...
        </div>
      ) : null}

      {/* Factory-Wide Stats + Active Workflow Summary */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div
          className="rounded-xl border p-4"
          style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
        >
          <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
            Factory Projects (SQLite)
          </div>
          <div className="mt-1 font-mono text-2xl font-bold">
            {stats ? stats.total_projects : projects.length}
          </div>
          <div className="mt-1 text-xs" style={{ color: 'var(--text-secondary)' }}>
            Active: {stats?.active_workflows ?? 0} • Done: {stats?.completed_workflows ?? 0} • Failed:{' '}
            {stats?.failed_workflows ?? 0}
          </div>
        </div>

        <div
          className="rounded-xl border p-4"
          style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
        >
          <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
            Active Workflow Status
          </div>
          <div className="mt-2">
            {workflowDetail ? (
              <StatusBadge status={workflowDetail.current_state} />
            ) : (
              <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
                No workflow selected
              </span>
            )}
          </div>
          <div className="mt-2 font-mono text-xs" style={{ color: 'var(--text-secondary)' }}>
            {stages.length > 0 ? `${completedStages}/${stages.length} stages completed` : '--'}
          </div>
        </div>

        <div
          className="rounded-xl border p-4"
          style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
        >
          <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
            Workspace Files &amp; Artifacts
          </div>
          <div className="mt-1 font-mono text-2xl font-bold">
            {workspaceFiles.length} / {artifacts.length}
          </div>
          <div className="mt-1 text-xs" style={{ color: 'var(--text-secondary)' }}>
            Stack: <span className="font-mono">{activeProject?.target_stack ?? '--'}</span>
          </div>
        </div>

        <div
          className="rounded-xl border p-4"
          style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
        >
          <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
            Latest Test Summary
          </div>
          <div className="mt-1 font-mono text-2xl font-bold">
            {latestTest ? `${latestTest.passed_tests}/${latestTest.total_tests}` : '--'}
          </div>
          <div className="mt-1 text-xs" style={{ color: 'var(--text-secondary)' }}>
            {latestTest
              ? latestTest.success
                ? `Passed (run #${latestTest.run_number})`
                : `${latestTest.failed_tests} failure(s) on run #${latestTest.run_number}`
              : 'No test run recorded'}
          </div>
        </div>
      </div>

      {/* Quick Actions */}
      <div
        className="rounded-xl border p-4"
        style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
      >
        <div className="mb-3 text-xs font-semibold uppercase tracking-wider" style={{ color: 'var(--text-muted)' }}>
          Quick Actions
        </div>
        <div className="flex flex-wrap gap-2.5">
          <button
            type="button"
            onClick={() => onNavigate('create')}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-500"
          >
            <PlusCircle className="h-3.5 w-3.5" />
            New Project
          </button>
          <button
            type="button"
            onClick={() => onNavigate('workflow')}
            className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium hover:bg-slate-500/10"
            style={{ borderColor: 'var(--border-strong)' }}
          >
            <Activity className="h-3.5 w-3.5 text-blue-400" />
            Live Pipeline Monitor
          </button>
          <button
            type="button"
            onClick={() => onNavigate('files')}
            className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium hover:bg-slate-500/10"
            style={{ borderColor: 'var(--border-strong)' }}
          >
            <FolderCode className="h-3.5 w-3.5 text-amber-400" />
            Browse Workspace Files
          </button>
          <button
            type="button"
            onClick={() => onNavigate('testing')}
            className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium hover:bg-slate-500/10"
            style={{ borderColor: 'var(--border-strong)' }}
          >
            <FlaskConical className="h-3.5 w-3.5 text-emerald-400" />
            View Test Results
          </button>
          <button
            type="button"
            onClick={() => onNavigate('debugging')}
            className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium hover:bg-slate-500/10"
            style={{ borderColor: 'var(--border-strong)' }}
          >
            <Bug className="h-3.5 w-3.5 text-rose-400" />
            Inspect Debug Cycles
          </button>
          <button
            type="button"
            onClick={() => onNavigate('documentation')}
            className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium hover:bg-slate-500/10"
            style={{ borderColor: 'var(--border-strong)' }}
          >
            <BookOpen className="h-3.5 w-3.5 text-indigo-400" />
            View README
          </button>
        </div>
      </div>

      {projects.length === 0 && !isLoading ? (
        <div
          className="rounded-xl border p-8 text-center"
          style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
        >
          <div className="text-sm font-semibold">No Projects Found in Database</div>
          <p className="mt-1 text-xs" style={{ color: 'var(--text-secondary)' }}>
            Create a new project to initialize a workspace and start the six-agent Gemini workflow.
          </p>
          <button
            type="button"
            onClick={() => onNavigate('create')}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-500"
          >
            <PlusCircle className="h-4 w-4" />
            Create First Project
          </button>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Agent Progress */}
          <div
            className="rounded-xl border p-5"
            style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
          >
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Agent Execution Summary</h2>
              <button
                type="button"
                onClick={() => onNavigate('workflow')}
                className="text-xs font-medium text-blue-400 hover:underline"
              >
                Open Pipeline
              </button>
            </div>
            <div className="space-y-2.5">
              {stages.map((stage) => (
                <div
                  key={stage.id}
                  className="flex items-center justify-between gap-3 rounded-lg border px-3 py-2 text-xs"
                  style={{
                    backgroundColor: 'var(--bg-elevated)',
                    borderColor: 'var(--border-subtle)',
                  }}
                >
                  <div className="min-w-0">
                    <div className="font-medium">{stage.name}</div>
                    <div className="truncate text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                      {stage.outputSummary}
                    </div>
                  </div>
                  <StatusBadge status={stage.status} />
                </div>
              ))}
            </div>
          </div>

          {/* Right Column: Recent Projects, Artifacts, Recent Events, Approval Notice */}
          <div className="space-y-6">
            <div
              className="rounded-xl border p-5"
              style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
            >
              <h2 className="mb-3 text-sm font-semibold">Projects in SQLite ({projects.length})</h2>
              <div className="max-h-48 space-y-2 overflow-y-auto">
                {projects.map((proj) => (
                  <button
                    key={proj.id}
                    type="button"
                    onClick={() => onSelectProject(proj.id)}
                    className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left text-xs transition ${
                      activeProject?.id === proj.id ? 'ring-1 ring-blue-500/40' : ''
                    }`}
                    style={{
                      backgroundColor: 'var(--bg-elevated)',
                      borderColor: 'var(--border-subtle)',
                    }}
                  >
                    <div className="min-w-0 pr-2">
                      <div className="truncate font-semibold">{proj.name}</div>
                      <div className="truncate text-[11px]" style={{ color: 'var(--text-muted)' }}>
                        {proj.target_stack} • {proj.id.slice(0, 8)}
                      </div>
                    </div>
                    <StatusBadge status={proj.status} />
                  </button>
                ))}
              </div>
            </div>

            <div
              className="rounded-xl border p-5"
              style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
            >
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold">Persisted Artifacts ({artifacts.length})</h2>
                <button
                  type="button"
                  onClick={() => onNavigate('files')}
                  className="text-xs font-medium text-blue-400 hover:underline"
                >
                  Open Files
                </button>
              </div>
              {artifacts.length === 0 ? (
                <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
                  No structured artifacts persisted yet for this project.
                </p>
              ) : (
                <div className="space-y-1.5">
                  {artifacts.slice(-6).map((art) => (
                    <div
                      key={art.id}
                      className="flex items-center justify-between rounded-md px-2.5 py-1.5 font-mono text-xs"
                      style={{ backgroundColor: 'var(--bg-elevated)' }}
                    >
                      <span className="truncate">{art.file_path}</span>
                      <span className="shrink-0 pl-2" style={{ color: 'var(--text-muted)' }}>
                        v{art.version} ({art.stage})
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div
              className="rounded-xl border p-5"
              style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
            >
              <h2 className="mb-2 text-sm font-semibold">Recent Workflow Activity</h2>
              {events.length === 0 ? (
                <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
                  No events recorded yet.
                </p>
              ) : (
                <div className="space-y-1.5">
                  {events.slice(-4).reverse().map((evt) => (
                    <div
                      key={evt.id}
                      className="rounded-md px-2.5 py-1.5 text-xs"
                      style={{ backgroundColor: 'var(--bg-elevated)' }}
                    >
                      <span className="font-mono text-[11px] text-blue-400">
                        [{evt.sse_event ?? evt.event_type}]
                      </span>{' '}
                      <span style={{ color: 'var(--text-secondary)' }}>{evt.message}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div
              className="flex items-start justify-between gap-2.5 rounded-xl border p-4 text-xs"
              style={{
                backgroundColor: 'var(--bg-surface)',
                borderColor: 'var(--border-subtle)',
                color: 'var(--text-secondary)',
              }}
            >
              <div className="flex items-start gap-2.5">
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                <div>
                  <div className="font-semibold" style={{ color: 'var(--text-primary)' }}>
                    Human Approval Gates ({approvals.filter((a) => a.status === 'PENDING').length} Pending)
                  </div>
                  <div className="mt-0.5">
                    {approvals.length === 0
                      ? 'No approval gates triggered for this workflow.'
                      : `${approvals.filter((a) => a.status === 'PENDING').length} pending, ${approvals.filter((a) => a.status === 'APPROVED').length} approved, ${approvals.filter((a) => a.status === 'REJECTED' || a.status === 'EXPIRED').length} rejected/expired.`}
                  </div>
                </div>
              </div>
              {approvals.some((a) => a.status === 'PENDING') && (
                <button
                  type="button"
                  onClick={() => onNavigate('workflow')}
                  className="shrink-0 rounded-lg bg-amber-500/20 px-2.5 py-1 text-xs font-medium text-amber-300 hover:bg-amber-500/30"
                >
                  Review
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
