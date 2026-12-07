import React from 'react';
import { Activity, Terminal } from 'lucide-react';
import type {
  AgentStageInfo,
  ApprovalRecordDTO,
  WorkflowDetailDTO,
  WorkflowLogEntry,
} from '../types/factory';
import type { SseConnectionState } from '../services/sseClient';
import { ApprovalBanner } from '../components/workflow/ApprovalBanner';
import { PipelineStepper } from '../components/workflow/PipelineStepper';

interface WorkflowMonitorPageProps {
  workflowDetail: WorkflowDetailDTO | null;
  stages: AgentStageInfo[];
  logs: WorkflowLogEntry[];
  approvals: ApprovalRecordDTO[];
  isSubmittingApproval: boolean;
  approvalError: string | null;
  sseState: SseConnectionState;
  sseError: string | null;
  isCancelling: boolean;
  onApprove: (approval: ApprovalRecordDTO, note: string) => Promise<void>;
  onReject: (approval: ApprovalRecordDTO, note: string) => Promise<void>;
  onCancelWorkflow: () => void;
  onRefresh: () => void;
}

export const WorkflowMonitorPage: React.FC<WorkflowMonitorPageProps> = ({
  workflowDetail,
  stages,
  logs,
  approvals,
  isSubmittingApproval,
  approvalError,
  sseState,
  sseError,
  isCancelling,
  onApprove,
  onReject,
  onCancelWorkflow,
  onRefresh,
}) => {
  if (!workflowDetail) {
    return (
      <div
        className="flex min-h-[320px] flex-col items-center justify-center rounded-xl border p-8 text-center"
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderColor: 'var(--border-subtle)',
        }}
      >
        <Activity className="mb-3 h-10 w-10" style={{ color: 'var(--text-muted)' }} />
        <div className="text-sm font-medium">No Active Workflow Selected</div>
        <p className="mt-1 max-w-md text-xs" style={{ color: 'var(--text-secondary)' }}>
          Create a new project or select an existing project from the sidebar to monitor real-time SSE workflow progress.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PipelineStepper
        workflowId={workflowDetail.id}
        workflowState={workflowDetail.current_state}
        retryCount={workflowDetail.retry_count}
        maxRetries={workflowDetail.max_retries}
        errorMessage={workflowDetail.error_message}
        stages={stages}
        sseState={sseState}
        isCancelling={isCancelling}
        onCancelWorkflow={onCancelWorkflow}
        onRefresh={onRefresh}
      />

      <ApprovalBanner
        approvals={approvals}
        isSubmittingDecision={isSubmittingApproval}
        approvalError={approvalError}
        onApprove={onApprove}
        onReject={onReject}
      />

      {sseError && (
        <div
          role="alert"
          className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-xs text-amber-300"
        >
          {sseError}
        </div>
      )}

      <div
        className="overflow-hidden rounded-xl border"
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderColor: 'var(--border-subtle)',
        }}
      >
        <div
          className="flex items-center justify-between border-b px-4 py-2.5"
          style={{ borderColor: 'var(--border-subtle)' }}
        >
          <div className="flex items-center gap-2 text-xs font-semibold">
            <Terminal className="h-4 w-4 text-blue-400" />
            Real-Time Workflow Event Stream (SSE)
          </div>
          <span className="font-mono text-[11px]" style={{ color: 'var(--text-muted)' }}>
            {logs.length} event(s)
          </span>
        </div>

        <div
          className="max-h-72 overflow-y-auto p-4 font-mono text-xs leading-6"
          style={{ backgroundColor: 'var(--bg-code)' }}
        >
          {logs.length === 0 ? (
            <div className="text-slate-400">Waiting for workflow events...</div>
          ) : (
            logs.map((log) => (
              <div key={log.id} className="flex flex-wrap gap-2">
                <span className="text-slate-500">#{log.id}</span>
                <span className="text-slate-500">
                  {log.timestamp ? new Date(log.timestamp).toLocaleTimeString() : ''}
                </span>
                <span className="text-blue-400">[{log.eventType}]</span>
                <span
                  className={
                    log.level === 'ERROR'
                      ? 'text-rose-400'
                      : log.level === 'WARNING'
                      ? 'text-amber-300'
                      : 'text-emerald-300'
                  }
                >
                  {log.source}:
                </span>
                <span className="text-slate-200">{log.message}</span>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
