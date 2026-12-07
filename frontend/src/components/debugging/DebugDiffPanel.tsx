import React, { useState } from 'react';
import { Bug, FileDiff, ShieldCheck } from 'lucide-react';
import type { DebugCycleReport } from '../../types/factory';
import { StatusBadge } from '../common/StatusBadge';

interface DebugDiffPanelProps {
  reports: DebugCycleReport[];
}

export const DebugDiffPanel: React.FC<DebugDiffPanelProps> = ({ reports }) => {
  const [selectedIter, setSelectedIter] = useState<number>(
    reports.length > 0 ? reports[0].iteration : 1
  );

  if (reports.length === 0) {
    return (
      <div
        className="flex min-h-[320px] flex-col items-center justify-center rounded-xl border p-8 text-center"
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderColor: 'var(--border-subtle)',
        }}
      >
        <Bug className="mb-3 h-10 w-10" style={{ color: 'var(--text-muted)' }} />
        <div className="text-sm font-medium">No Debugging Cycles Executed</div>
        <p className="mt-1 max-w-md text-xs" style={{ color: 'var(--text-secondary)' }}>
          Debugging activates automatically when Testing fails. Enable "Simulate Debug Loop" in Workflow Pipeline to inspect a self-healing cycle.
        </p>
      </div>
    );
  }

  const active =
    reports.find((r) => r.iteration === selectedIter) ?? reports[0];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          {reports.map((rep) => (
            <button
              key={rep.iteration}
              type="button"
              onClick={() => setSelectedIter(rep.iteration)}
              className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium ${
                active.iteration === rep.iteration ? 'ring-1 ring-blue-500/40' : ''
              }`}
              style={{
                backgroundColor: 'var(--bg-surface)',
                borderColor: 'var(--border-subtle)',
              }}
            >
              <Bug className="h-3.5 w-3.5 text-amber-400" />
              Debug Iteration #{rep.iteration}
            </button>
          ))}
        </div>
        <StatusBadge status={active.status === 'PATCH_APPLIED' ? 'COMPLETED' : 'FAILED'} />
      </div>

      <div
        className="grid gap-4 rounded-xl border p-4 md:grid-cols-3"
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderColor: 'var(--border-subtle)',
        }}
      >
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: 'var(--text-muted)' }}>
            Detected Issue
          </div>
          <p className="mt-1 text-xs leading-relaxed text-rose-300">{active.detectedIssue}</p>
        </div>
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: 'var(--text-muted)' }}>
            Root Cause Explanation
          </div>
          <p className="mt-1 text-xs leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
            {active.errorExplanation}
          </p>
        </div>
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: 'var(--text-muted)' }}>
            Proposed Correction
          </div>
          <p className="mt-1 text-xs leading-relaxed text-emerald-300">
            {active.proposedCorrection}
          </p>
        </div>
      </div>

      <div
        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border px-4 py-2.5 text-xs"
        style={{
          backgroundColor: 'var(--bg-elevated)',
          borderColor: 'var(--border-subtle)',
        }}
      >
        <span className="inline-flex items-center gap-2 font-mono font-semibold">
          <FileDiff className="h-4 w-4 text-blue-400" />
          Changed File: {active.changedFile}
        </span>
        <span className="inline-flex items-center gap-1.5 font-mono text-[11px]" style={{ color: 'var(--text-secondary)' }}>
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
          Backup: {active.backupPath}
        </span>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div
          className="overflow-hidden rounded-xl border border-rose-500/30"
          style={{ backgroundColor: 'var(--bg-surface)' }}
        >
          <div className="border-b border-rose-500/20 bg-rose-500/10 px-4 py-2 text-xs font-semibold text-rose-300">
            Before Patch ({active.changedFile})
          </div>
          <pre
            className="overflow-x-auto p-4 text-xs leading-6 text-rose-200"
            style={{ backgroundColor: 'var(--bg-code)' }}
          >
            {active.beforeCode}
          </pre>
        </div>

        <div
          className="overflow-hidden rounded-xl border border-emerald-500/30"
          style={{ backgroundColor: 'var(--bg-surface)' }}
        >
          <div className="border-b border-emerald-500/20 bg-emerald-500/10 px-4 py-2 text-xs font-semibold text-emerald-300">
            After Patch ({active.changedFile})
          </div>
          <pre
            className="overflow-x-auto p-4 text-xs leading-6 text-emerald-200"
            style={{ backgroundColor: 'var(--bg-code)' }}
          >
            {active.afterCode}
          </pre>
        </div>
      </div>
    </div>
  );
};
