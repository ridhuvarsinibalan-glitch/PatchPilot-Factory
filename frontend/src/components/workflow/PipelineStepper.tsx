import React, { useState } from 'react';
import {
  ArrowRight,
  Ban,
  ChevronDown,
  ChevronRight,
  RefreshCw,
} from 'lucide-react';
import type { AgentStageInfo, WorkflowState } from '../../types/factory';
import type { SseConnectionState } from '../../services/sseClient';
import { StatusBadge } from '../common/StatusBadge';

interface PipelineStepperProps {
  workflowId: string;
  workflowState: WorkflowState | string;
  retryCount: number;
  maxRetries: number;
  errorMessage: string | null;
  stages: AgentStageInfo[];
  sseState: SseConnectionState;
  isCancelling: boolean;
  onCancelWorkflow: () => void;
  onRefresh: () => void;
}

const ACTIVE_OR_CREATED_STATES = new Set<string>([
  'CREATED',
  'REQUIREMENTS_ANALYSIS',
  'ARCHITECTURE_DESIGN',
  'CODE_GENERATION',
  'TESTING',
  'DEBUGGING',
  'RETESTING',
  'DOCUMENTATION',
  'PAUSED_FOR_APPROVAL',
]);

export const PipelineStepper: React.FC<PipelineStepperProps> = ({
  workflowId,
  workflowState,
  retryCount,
  maxRetries,
  errorMessage,
  stages,
  sseState,
  isCancelling,
  onCancelWorkflow,
  onRefresh,
}) => {
  const [expandedId, setExpandedId] = useState<string | null>('REQUIREMENTS');

  const completedCount = stages.filter(
    (s) => s.status === 'Completed' || s.status === 'Skipped'
  ).length;
  const overallPercent =
    stages.length > 0 ? Math.round((completedCount / stages.length) * 100) : 0;
  const canCancel = ACTIVE_OR_CREATED_STATES.has(String(workflowState).toUpperCase());

  return (
    <div className="space-y-4">
      <div
        className="flex flex-col gap-4 rounded-xl border p-4 sm:flex-row sm:items-center sm:justify-between"
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderColor: 'var(--border-subtle)',
        }}
      >
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold">Six-Agent SDLC Pipeline</h2>
            <StatusBadge status={workflowState} />
            <span className="font-mono text-xs" style={{ color: 'var(--text-muted)' }}>
              Retry {retryCount}/{maxRetries}
            </span>
            <span
              className="rounded border px-2 py-0.5 font-mono text-[11px]"
              style={{
                borderColor: 'var(--border-subtle)',
                color: sseState === 'open' ? '#34d399' : 'var(--text-secondary)',
              }}
            >
              SSE: {sseState}
            </span>
          </div>
          <div className="flex items-center gap-3">
            <div className="h-2 w-48 overflow-hidden rounded-full bg-slate-700/40">
              <div
                className={`h-full transition-all duration-300 ${
                  workflowState === 'FAILED' || workflowState === 'CANCELLED'
                    ? 'bg-rose-500'
                    : workflowState === 'COMPLETED'
                    ? 'bg-emerald-500'
                    : 'bg-blue-500'
                }`}
                style={{ width: `${overallPercent}%` }}
              />
            </div>
            <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
              {overallPercent}% ({completedCount}/{stages.length} stages)
            </span>
            <span className="hidden font-mono text-[11px] md:inline" style={{ color: 'var(--text-muted)' }}>
              ID: {workflowId.slice(0, 8)}...
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onRefresh}
            className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition hover:bg-slate-500/10"
            style={{
              borderColor: 'var(--border-strong)',
              color: 'var(--text-primary)',
            }}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh State
          </button>

          {canCancel && (
            <button
              type="button"
              disabled={isCancelling}
              onClick={onCancelWorkflow}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-300 transition hover:bg-rose-500/25 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Ban className="h-3.5 w-3.5" />
              {isCancelling ? 'Cancelling...' : 'Cancel Workflow'}
            </button>
          )}
        </div>
      </div>

      {errorMessage && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          <span className="font-semibold">Workflow Error:</span> {errorMessage}
        </div>
      )}

      {/* Horizontal stage overview */}
      <div
        className="flex flex-wrap items-center gap-2 rounded-xl border px-4 py-3"
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderColor: 'var(--border-subtle)',
        }}
      >
        {stages.map((stage, idx) => (
          <React.Fragment key={stage.id}>
            <button
              type="button"
              onClick={() => setExpandedId(stage.id)}
              className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                expandedId === stage.id ? 'ring-1 ring-blue-500/50' : ''
              }`}
              style={{
                backgroundColor: 'var(--bg-elevated)',
                borderColor:
                  stage.status === 'Running'
                    ? '#3b82f6'
                    : stage.status === 'Completed'
                    ? '#10b981'
                    : stage.status === 'Failed'
                    ? '#f43f5e'
                    : 'var(--border-subtle)',
              }}
            >
              {stage.order}. {stage.shortTitle}
            </button>
            {idx < stages.length - 1 && (
              <ArrowRight className="h-3.5 w-3.5 shrink-0" style={{ color: 'var(--text-muted)' }} />
            )}
          </React.Fragment>
        ))}
      </div>

      {/* Expandable agent stage cards */}
      <div className="space-y-2.5">
        {stages.map((stage) => {
          const isOpen = expandedId === stage.id;
          return (
            <div
              key={stage.id}
              className="rounded-xl border transition-colors"
              style={{
                backgroundColor: 'var(--bg-surface)',
                borderColor: isOpen ? 'var(--border-strong)' : 'var(--border-subtle)',
              }}
            >
              <button
                type="button"
                onClick={() => setExpandedId(isOpen ? null : stage.id)}
                className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left"
              >
                <div className="flex min-w-0 items-center gap-3">
                  {isOpen ? (
                    <ChevronDown className="h-4 w-4 shrink-0" style={{ color: 'var(--text-muted)' }} />
                  ) : (
                    <ChevronRight className="h-4 w-4 shrink-0" style={{ color: 'var(--text-muted)' }} />
                  )}
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs text-blue-400">0{stage.order}</span>
                      <span className="text-sm font-semibold">{stage.name}</span>
                      <StatusBadge status={stage.status} />
                    </div>
                    <p className="mt-0.5 truncate text-xs" style={{ color: 'var(--text-secondary)' }}>
                      {stage.description}
                    </p>
                  </div>
                </div>

                <div className="hidden shrink-0 items-center gap-4 sm:flex">
                  <div className="w-24">
                    <div className="h-1.5 overflow-hidden rounded-full bg-slate-700/40">
                      <div
                        className={`h-full transition-all ${
                          stage.status === 'Failed'
                            ? 'bg-rose-500'
                            : stage.status === 'Completed'
                            ? 'bg-emerald-500'
                            : 'bg-blue-500'
                        }`}
                        style={{ width: `${stage.progressPercent}%` }}
                      />
                    </div>
                  </div>
                  <span className="w-16 text-right font-mono text-xs" style={{ color: 'var(--text-muted)' }}>
                    {stage.durationSeconds !== null ? `${stage.durationSeconds.toFixed(2)}s` : '--'}
                  </span>
                </div>
              </button>

              {isOpen && (
                <div
                  className="border-t px-4 py-3 text-xs"
                  style={{ borderColor: 'var(--border-subtle)' }}
                >
                  <div className="grid gap-3 md:grid-cols-2">
                    <div
                      className="rounded-lg border p-3"
                      style={{
                        backgroundColor: 'var(--bg-elevated)',
                        borderColor: 'var(--border-subtle)',
                      }}
                    >
                      <div
                        className="mb-1 text-[11px] font-semibold uppercase tracking-wider"
                        style={{ color: 'var(--text-muted)' }}
                      >
                        Input Summary
                      </div>
                      <div className="break-words" style={{ color: 'var(--text-primary)' }}>
                        {stage.inputSummary}
                      </div>
                    </div>
                    <div
                      className="rounded-lg border p-3"
                      style={{
                        backgroundColor: 'var(--bg-elevated)',
                        borderColor: 'var(--border-subtle)',
                      }}
                    >
                      <div
                        className="mb-1 text-[11px] font-semibold uppercase tracking-wider"
                        style={{ color: 'var(--text-muted)' }}
                      >
                        Output Summary
                      </div>
                      <div className="break-words" style={{ color: 'var(--text-primary)' }}>
                        {stage.outputSummary}
                      </div>
                    </div>
                  </div>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                    <ul className="space-y-1" style={{ color: 'var(--text-secondary)' }}>
                      {stage.details.map((detail, i) => (
                        <li key={i} className="font-mono text-[11px]">
                          • {detail}
                        </li>
                      ))}
                    </ul>
                    <div className="font-mono text-[11px]" style={{ color: 'var(--text-muted)' }}>
                      Tokens: {stage.tokenUsage}
                    </div>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
