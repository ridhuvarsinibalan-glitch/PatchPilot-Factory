import React, { useState } from 'react';
import { CheckCircle2, Clock, FileWarning, ShieldAlert, XCircle } from 'lucide-react';
import type { ApprovalRecordDTO } from '../../types/factory';
import { StatusBadge } from '../common/StatusBadge';

interface ApprovalBannerProps {
  approvals: ApprovalRecordDTO[];
  isSubmittingDecision: boolean;
  approvalError: string | null;
  onApprove: (approval: ApprovalRecordDTO, note: string) => Promise<void>;
  onReject: (approval: ApprovalRecordDTO, note: string) => Promise<void>;
}

function extractFilesAffected(payloadJson: string): string[] {
  try {
    const parsed = JSON.parse(payloadJson) as Record<string, unknown>;
    if (Array.isArray(parsed.files_affected)) {
      return parsed.files_affected.map((item) => String(item));
    }
  } catch {
    // Ignore malformed payload JSON
  }
  return [];
}

export const ApprovalBanner: React.FC<ApprovalBannerProps> = ({
  approvals,
  isSubmittingDecision,
  approvalError,
  onApprove,
  onReject,
}) => {
  const [notes, setNotes] = useState<Record<string, string>>({});

  if (approvals.length === 0) return null;

  const pending = approvals.filter((a) => a.status === 'PENDING');
  const resolved = approvals.filter((a) => a.status !== 'PENDING');

  return (
    <div className="space-y-3">
      {approvalError && (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-300"
        >
          {approvalError}
        </div>
      )}

      {pending.map((approval) => {
        const filesAffected = extractFilesAffected(approval.payload_json);
        const note = notes[approval.id] ?? '';
        return (
          <div
            key={approval.id}
            className="space-y-3 rounded-xl border border-amber-500/40 bg-amber-500/10 p-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-amber-300">
                <ShieldAlert className="h-4 w-4 shrink-0" />
                Human Approval Required: {approval.action_type}
              </div>
              <StatusBadge status={approval.status} />
            </div>

            <div className="grid gap-3 text-xs sm:grid-cols-3">
              <div>
                <span style={{ color: 'var(--text-muted)' }}>Requesting Agent:</span>{' '}
                <span className="font-mono font-semibold">{approval.requested_by}</span>
              </div>
              <div>
                <span style={{ color: 'var(--text-muted)' }}>Stage:</span>{' '}
                <span className="font-mono font-semibold">{approval.stage}</span>
              </div>
              <div className="flex items-center gap-1">
                <Clock className="h-3.5 w-3.5 text-amber-400" />
                <span style={{ color: 'var(--text-muted)' }}>Expires:</span>{' '}
                <span className="font-mono">
                  {approval.expires_at
                    ? new Date(approval.expires_at).toLocaleString()
                    : 'No expiry'}
                </span>
              </div>
            </div>

            {approval.reason && (
              <p className="text-xs" style={{ color: 'var(--text-primary)' }}>
                <span className="font-semibold">Reason:</span> {approval.reason}
              </p>
            )}

            {filesAffected.length > 0 && (
              <div className="text-xs">
                <div className="mb-1 flex items-center gap-1 font-semibold text-amber-300">
                  <FileWarning className="h-3.5 w-3.5" />
                  Files Affected ({filesAffected.length}):
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {filesAffected.map((file) => (
                    <span
                      key={file}
                      className="rounded border px-2 py-0.5 font-mono text-[11px]"
                      style={{
                        backgroundColor: 'var(--bg-elevated)',
                        borderColor: 'var(--border-subtle)',
                      }}
                    >
                      {file}
                    </span>
                  ))}
                </div>
              </div>
            )}

            <div className="text-[11px] font-mono" style={{ color: 'var(--text-muted)' }}>
              SHA-256 Checksum: {approval.payload_hash}
            </div>

            <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
              <input
                type="text"
                value={note}
                disabled={isSubmittingDecision}
                onChange={(e) => setNotes((prev) => ({ ...prev, [approval.id]: e.target.value }))}
                placeholder="Optional decision note (audit trail)..."
                className="flex-1 rounded-lg border px-3 py-1.5 text-xs outline-none focus:border-blue-500"
                style={{
                  backgroundColor: 'var(--bg-surface)',
                  borderColor: 'var(--border-strong)',
                  color: 'var(--text-primary)',
                }}
              />

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={isSubmittingDecision}
                  onClick={() => void onApprove(approval, note)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Approve
                </button>
                <button
                  type="button"
                  disabled={isSubmittingDecision}
                  onClick={() => void onReject(approval, note)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500 disabled:opacity-50"
                >
                  <XCircle className="h-3.5 w-3.5" />
                  Reject
                </button>
              </div>
            </div>
          </div>
        );
      })}

      {resolved.length > 0 && (
        <div
          className="rounded-xl border p-3 text-xs"
          style={{
            backgroundColor: 'var(--bg-surface)',
            borderColor: 'var(--border-subtle)',
          }}
        >
          <div className="mb-2 font-semibold" style={{ color: 'var(--text-secondary)' }}>
            Approval Decision History ({resolved.length})
          </div>
          <div className="space-y-1.5">
            {resolved.map((item) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-md px-2.5 py-1.5 font-mono text-[11px]"
                style={{ backgroundColor: 'var(--bg-elevated)' }}
              >
                <span>
                  {item.stage} • {item.action_type} ({item.requested_by})
                </span>
                <StatusBadge status={item.status} />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
