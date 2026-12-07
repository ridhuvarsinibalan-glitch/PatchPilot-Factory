import React, { useState } from 'react';
import { CheckCircle2, FlaskConical, Terminal, XCircle } from 'lucide-react';
import type { TestRunReport } from '../../types/factory';
import { StatusBadge } from '../common/StatusBadge';

interface TestResultsPanelProps {
  reports: TestRunReport[];
}

export const TestResultsPanel: React.FC<TestResultsPanelProps> = ({ reports }) => {
  const [selectedRun, setSelectedRun] = useState<number>(
    reports.length > 0 ? reports[reports.length - 1].runNumber : 1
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
        <FlaskConical className="mb-3 h-10 w-10" style={{ color: 'var(--text-muted)' }} />
        <div className="text-sm font-medium">No Test Reports Yet</div>
        <p className="mt-1 max-w-md text-xs" style={{ color: 'var(--text-secondary)' }}>
          Run the workflow demo to generate pytest execution reports, metrics, and failure tracebacks.
        </p>
      </div>
    );
  }

  const active =
    reports.find((r) => r.runNumber === selectedRun) ?? reports[reports.length - 1];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          {reports.map((rep) => (
            <button
              key={rep.runNumber}
              type="button"
              onClick={() => setSelectedRun(rep.runNumber)}
              className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                active.runNumber === rep.runNumber ? 'ring-1 ring-blue-500/40' : ''
              }`}
              style={{
                backgroundColor: 'var(--bg-surface)',
                borderColor:
                  active.runNumber === rep.runNumber
                    ? 'var(--border-strong)'
                    : 'var(--border-subtle)',
              }}
            >
              {rep.success ? (
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
              ) : (
                <XCircle className="h-3.5 w-3.5 text-rose-400" />
              )}
              Run #{rep.runNumber} ({rep.stage})
            </button>
          ))}
        </div>
        <StatusBadge status={active.success ? 'PASSED' : 'FAILED'} />
      </div>

      <div className="grid gap-3 sm:grid-cols-4">
        {[
          { label: 'Total Tests', value: active.totalTests, tone: 'text-slate-200' },
          { label: 'Passed', value: active.passedTests, tone: 'text-emerald-400' },
          { label: 'Failed', value: active.failedTests, tone: 'text-rose-400' },
          { label: 'Duration / Exit', value: `${active.durationSeconds.toFixed(2)}s (code ${active.exitCode})`, tone: 'text-blue-400' },
        ].map((metric) => (
          <div
            key={metric.label}
            className="rounded-xl border p-4"
            style={{
              backgroundColor: 'var(--bg-surface)',
              borderColor: 'var(--border-subtle)',
            }}
          >
            <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
              {metric.label}
            </div>
            <div className={`mt-1 text-xl font-semibold font-mono ${metric.tone}`}>
              {metric.value}
            </div>
          </div>
        ))}
      </div>

      {active.failures.length > 0 && (
        <div
          className="rounded-xl border border-rose-500/30 p-4"
          style={{ backgroundColor: 'var(--bg-surface)' }}
        >
          <h3 className="mb-3 text-sm font-semibold text-rose-400">
            Failure Details ({active.failures.length})
          </h3>
          <div className="space-y-3">
            {active.failures.map((fail, idx) => (
              <div
                key={idx}
                className="rounded-lg border p-3"
                style={{
                  backgroundColor: 'var(--bg-elevated)',
                  borderColor: 'var(--border-subtle)',
                }}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-mono font-semibold text-rose-300">
                    {fail.file}:{fail.lineNumber} — {fail.testName}
                  </span>
                  <span className="rounded bg-rose-500/15 px-2 py-0.5 font-mono text-[11px] text-rose-300">
                    {fail.failureType}
                  </span>
                </div>
                <p className="mt-1.5 text-xs font-mono text-amber-300">{fail.errorMessage}</p>
                <pre
                  className="mt-2 overflow-x-auto rounded-lg p-3 text-[11px] leading-relaxed text-slate-200"
                  style={{ backgroundColor: 'var(--bg-code)' }}
                >
                  {fail.traceback}
                </pre>
              </div>
            ))}
          </div>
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
          className="flex items-center gap-2 border-b px-4 py-2.5 text-xs font-semibold"
          style={{ borderColor: 'var(--border-subtle)' }}
        >
          <Terminal className="h-4 w-4 text-blue-400" />
          Pytest Execution Console (Run #{active.runNumber})
        </div>
        <pre
          className="overflow-x-auto p-4 text-xs leading-relaxed text-slate-200"
          style={{ backgroundColor: 'var(--bg-code)' }}
        >
          {active.rawOutput}
        </pre>
      </div>
    </div>
  );
};
