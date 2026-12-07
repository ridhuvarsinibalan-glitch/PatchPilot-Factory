import React from 'react';
import { CheckCircle2, Clock, Loader2, SkipForward, XCircle } from 'lucide-react';
import type { AgentStepStatus, WorkflowState } from '../../types/factory';

interface StatusBadgeProps {
  status: AgentStepStatus | WorkflowState | string;
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({ status }) => {
  const normalized = status.toUpperCase();

  if (normalized === 'COMPLETED' || normalized === 'PASSED' || normalized === 'APPROVED') {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-xs font-medium text-emerald-400">
        <CheckCircle2 className="h-3.5 w-3.5" />
        {status}
      </span>
    );
  }

  if (
    normalized === 'RUNNING' ||
    normalized === 'REQUIREMENTS_ANALYSIS' ||
    normalized === 'ARCHITECTURE_DESIGN' ||
    normalized === 'CODE_GENERATION' ||
    normalized === 'TESTING' ||
    normalized === 'DEBUGGING' ||
    normalized === 'RETESTING' ||
    normalized === 'DOCUMENTATION'
  ) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-500/30 bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-400">
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        {status}
      </span>
    );
  }

  if (normalized === 'FAILED' || normalized === 'CANCELLED' || normalized === 'REJECTED' || normalized === 'EXPIRED') {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-rose-500/30 bg-rose-500/10 px-2.5 py-0.5 text-xs font-medium text-rose-400">
        <XCircle className="h-3.5 w-3.5" />
        {status}
      </span>
    );
  }

  if (normalized === 'SKIPPED') {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-500/30 bg-slate-500/10 px-2.5 py-0.5 text-xs font-medium text-slate-400">
        <SkipForward className="h-3.5 w-3.5" />
        {status}
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-xs font-medium text-amber-400">
      <Clock className="h-3.5 w-3.5" />
      {status}
    </span>
  );
};
