import React, { useState } from 'react';
import { Check, Copy, FileCode2 } from 'lucide-react';
import type { GeneratedFileItem } from '../../types/factory';

interface CodeViewerProps {
  file: GeneratedFileItem | null;
}

export const CodeViewer: React.FC<CodeViewerProps> = ({ file }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    if (!file) return;
    try {
      await navigator.clipboard.writeText(file.content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  if (!file) {
    return (
      <div
        className="flex h-full min-h-[380px] flex-col items-center justify-center rounded-xl border p-8 text-center"
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderColor: 'var(--border-subtle)',
        }}
      >
        <FileCode2 className="mb-3 h-10 w-10" style={{ color: 'var(--text-muted)' }} />
        <div className="text-sm font-medium">No File Selected</div>
        <p className="mt-1 max-w-sm text-xs" style={{ color: 'var(--text-secondary)' }}>
          Select any generated module from the workspace file tree to inspect its source code.
        </p>
      </div>
    );
  }

  const lines = file.content.split('\n');

  return (
    <div
      className="flex h-full min-h-[380px] flex-col overflow-hidden rounded-xl border"
      style={{
        backgroundColor: 'var(--bg-surface)',
        borderColor: 'var(--border-subtle)',
      }}
    >
      <div
        className="flex items-center justify-between border-b px-4 py-2.5"
        style={{ borderColor: 'var(--border-subtle)' }}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <FileCode2 className="h-4 w-4 shrink-0 text-blue-400" />
          <span className="truncate font-mono text-xs font-semibold">{file.relativePath}</span>
          <span
            className="rounded px-1.5 py-0.5 text-[10px] font-mono uppercase"
            style={{
              backgroundColor: 'var(--bg-elevated)',
              color: 'var(--text-secondary)',
            }}
          >
            {file.language}
          </span>
          <span className="hidden text-[11px] font-mono sm:inline" style={{ color: 'var(--text-muted)' }}>
            {file.lineCount} lines • {file.sizeBytes} bytes
          </span>
        </div>

        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition hover:bg-slate-500/10"
          style={{
            borderColor: 'var(--border-strong)',
            color: 'var(--text-primary)',
          }}
        >
          {copied ? (
            <>
              <Check className="h-3.5 w-3.5 text-emerald-400" />
              Copied
            </>
          ) : (
            <>
              <Copy className="h-3.5 w-3.5" />
              Copy
            </>
          )}
        </button>
      </div>

      <div
        className="flex-1 overflow-auto p-4 font-mono text-xs leading-6 text-slate-200"
        style={{ backgroundColor: 'var(--bg-code)' }}
      >
        <table className="w-full border-collapse">
          <tbody>
            {lines.map((line, idx) => (
              <tr key={idx} className="hover:bg-slate-800/40">
                <td className="w-10 select-none pr-4 text-right text-slate-500">{idx + 1}</td>
                <td className="whitespace-pre text-slate-100">{line || ' '}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
