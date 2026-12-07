import React, { useState } from 'react';
import { BookOpen, Check, Code, Copy, Eye } from 'lucide-react';
import type { ProjectDocumentation } from '../../types/factory';

interface DocumentationViewerProps {
  documentation: ProjectDocumentation | null;
}

export const DocumentationViewer: React.FC<DocumentationViewerProps> = ({ documentation }) => {
  const [viewMode, setViewMode] = useState<'rendered' | 'markdown'>('rendered');
  const [copied, setCopied] = useState(false);

  if (!documentation) {
    return (
      <div
        className="flex min-h-[320px] flex-col items-center justify-center rounded-xl border p-8 text-center"
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderColor: 'var(--border-subtle)',
        }}
      >
        <BookOpen className="mb-3 h-10 w-10" style={{ color: 'var(--text-muted)' }} />
        <div className="text-sm font-medium">Documentation Not Generated Yet</div>
        <p className="mt-1 max-w-md text-xs" style={{ color: 'var(--text-secondary)' }}>
          The Documentation Agent generates README.md only after all automated tests pass. Complete the demo pipeline to inspect it.
        </p>
      </div>
    );
  }

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(documentation.rawMarkdown);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="space-y-4">
      <div
        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border px-4 py-3"
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderColor: 'var(--border-subtle)',
        }}
      >
        <div className="flex items-center gap-2">
          <BookOpen className="h-4 w-4 text-blue-400" />
          <span className="text-sm font-semibold">README.md — {documentation.title}</span>
        </div>

        <div className="flex items-center gap-2">
          <div
            className="inline-flex rounded-lg border p-0.5"
            style={{
              backgroundColor: 'var(--bg-elevated)',
              borderColor: 'var(--border-subtle)',
            }}
          >
            <button
              type="button"
              onClick={() => setViewMode('rendered')}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium ${
                viewMode === 'rendered' ? 'bg-blue-600 text-white' : ''
              }`}
            >
              <Eye className="h-3.5 w-3.5" />
              Preview
            </button>
            <button
              type="button"
              onClick={() => setViewMode('markdown')}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium ${
                viewMode === 'markdown' ? 'bg-blue-600 text-white' : ''
              }`}
            >
              <Code className="h-3.5 w-3.5" />
              Raw Markdown
            </button>
          </div>

          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium hover:bg-slate-500/10"
            style={{ borderColor: 'var(--border-strong)' }}
          >
            {copied ? (
              <>
                <Check className="h-3.5 w-3.5 text-emerald-400" />
                Copied
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5" />
                Copy README
              </>
            )}
          </button>
        </div>
      </div>

      {viewMode === 'markdown' ? (
        <pre
          className="overflow-x-auto rounded-xl border p-5 font-mono text-xs leading-6 text-slate-200"
          style={{
            backgroundColor: 'var(--bg-code)',
            borderColor: 'var(--border-subtle)',
          }}
        >
          {documentation.rawMarkdown}
        </pre>
      ) : (
        <div
          className="space-y-5 rounded-xl border p-6"
          style={{
            backgroundColor: 'var(--bg-surface)',
            borderColor: 'var(--border-subtle)',
          }}
        >
          <div>
            <h2 className="text-xl font-bold">{documentation.title}</h2>
            <p className="mt-2 text-sm leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              {documentation.overview}
            </p>
          </div>

          <div className="space-y-1.5">
            <h3 className="text-sm font-semibold">Architecture Summary</h3>
            <p className="text-xs leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              {documentation.architectureSummary}
            </p>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            {[
              { title: 'Installation', cmd: documentation.installationInstructions },
              { title: 'Usage / Run', cmd: documentation.usageInstructions },
              { title: 'Testing', cmd: documentation.testingInstructions },
            ].map((block) => (
              <div
                key={block.title}
                className="rounded-lg border p-3"
                style={{
                  backgroundColor: 'var(--bg-elevated)',
                  borderColor: 'var(--border-subtle)',
                }}
              >
                <div className="mb-1.5 text-xs font-semibold">{block.title}</div>
                <pre
                  className="overflow-x-auto rounded p-2.5 font-mono text-[11px] text-slate-200"
                  style={{ backgroundColor: 'var(--bg-code)' }}
                >
                  {block.cmd}
                </pre>
              </div>
            ))}
          </div>

          <div>
            <h3 className="mb-1.5 text-sm font-semibold">Known Limitations</h3>
            <ul className="list-disc space-y-1 pl-5 text-xs" style={{ color: 'var(--text-secondary)' }}>
              {documentation.knownLimitations.map((item, i) => (
                <li key={i}>{item}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
};
