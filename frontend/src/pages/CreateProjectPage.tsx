import React, { useState } from 'react';
import { AlertCircle, Cpu, Layers, Loader2, PlusCircle, Sparkles } from 'lucide-react';
import { EXAMPLE_PROMPTS } from '../data/demoProjects';
import type { ProjectCreationInput, WorkspaceSettings } from '../types/factory';

interface CreateProjectPageProps {
  settings: WorkspaceSettings;
  isSubmitting: boolean;
  submitError: string | null;
  onCreateProject: (input: ProjectCreationInput) => Promise<void>;
}

export const CreateProjectPage: React.FC<CreateProjectPageProps> = ({
  settings,
  isSubmitting,
  submitError,
  onCreateProject,
}) => {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [targetLanguage, setTargetLanguage] = useState<'python' | 'typescript'>(
    settings.defaultLanguage
  );
  const [framework, setFramework] = useState<'fastapi' | 'flask' | 'express'>(
    settings.defaultFramework
  );
  const [database, setDatabase] = useState<'sqlite' | 'postgresql' | 'none'>(
    settings.defaultDatabase
  );
  const [additionalRequirements, setAdditionalRequirements] = useState('');
  const [maxRetries, setMaxRetries] = useState<number>(settings.defaultMaxRetries);
  const [requireApproval, setRequireApproval] = useState<boolean>(false);
  const [errors, setErrors] = useState<{ name?: string; description?: string }>({});

  const applyPreset = (presetIdx: number) => {
    const preset = EXAMPLE_PROMPTS[presetIdx];
    if (!preset) return;
    setName(preset.name);
    setDescription(preset.description);
    setTargetLanguage(preset.targetLanguage);
    setFramework(preset.framework);
    setDatabase(preset.database);
    setAdditionalRequirements(preset.additionalRequirements);
    setErrors({});
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const nextErrors: { name?: string; description?: string } = {};

    if (name.trim().length < 1) {
      nextErrors.name = 'Project name is required.';
    }
    if (description.trim().length < 10) {
      nextErrors.description =
        'Project description must contain at least 10 non-whitespace characters.';
    }

    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors);
      return;
    }

    setErrors({});
    await onCreateProject({
      name: name.trim(),
      description: description.trim(),
      targetLanguage,
      framework,
      database,
      additionalRequirements: additionalRequirements.trim(),
      maxRetries,
      requireApproval,
    });
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div
        className="rounded-xl border p-6"
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderColor: 'var(--border-subtle)',
        }}
      >
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-2 rounded-full border border-blue-500/30 bg-blue-500/10 px-3 py-1 text-xs font-medium text-blue-400">
            <Cpu className="h-3.5 w-3.5" />
            PatchPilot Factory — Live Multi-Agent Software Factory
          </div>
          <h2 className="text-xl font-bold tracking-tight">
            Create &amp; Launch a Software Project
          </h2>
          <p className="max-w-2xl text-xs leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
            Submit your software specification to the FastAPI backend (`POST /api/workflows` + `POST /api/workflows/&#123;id&#125;/start`). The Orchestrator runs all six Gemini-powered SDLC agents in an isolated workspace with real pytest verification and SSE progress streaming.
          </p>
        </div>

        <div className="mt-5">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
            <Sparkles className="h-3.5 w-3.5 text-amber-400" />
            Example Project Prompts
          </div>
          <div className="flex flex-wrap gap-2">
            {EXAMPLE_PROMPTS.map((preset, idx) => (
              <button
                key={preset.label}
                type="button"
                disabled={isSubmitting}
                onClick={() => applyPreset(idx)}
                className="rounded-lg border px-3 py-1.5 text-xs font-medium transition hover:border-blue-500/50 hover:bg-blue-500/10 disabled:opacity-50"
                style={{
                  backgroundColor: 'var(--bg-elevated)',
                  borderColor: 'var(--border-subtle)',
                  color: 'var(--text-primary)',
                }}
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {submitError && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-300"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <div>
            <div className="font-semibold">Backend Submission Error</div>
            <div className="mt-0.5">{submitError}</div>
          </div>
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        noValidate
        className="space-y-5 rounded-xl border p-6"
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderColor: 'var(--border-subtle)',
        }}
      >
        <div>
          <label htmlFor="project-name" className="mb-1.5 block text-xs font-semibold">
            Project Name <span className="text-rose-400">*</span>
          </label>
          <input
            id="project-name"
            type="text"
            value={name}
            disabled={isSubmitting}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g., Student Task Manager"
            className="w-full rounded-lg border px-3 py-2 text-sm outline-none focus:border-blue-500 disabled:opacity-60"
            style={{
              backgroundColor: 'var(--bg-elevated)',
              borderColor: errors.name ? '#f43f5e' : 'var(--border-strong)',
              color: 'var(--text-primary)',
            }}
          />
          {errors.name && <p className="mt-1 text-xs text-rose-400">{errors.name}</p>}
        </div>

        <div>
          <label htmlFor="project-description" className="mb-1.5 block text-xs font-semibold">
            Project Description &amp; Functional Requirements <span className="text-rose-400">*</span>
          </label>
          <textarea
            id="project-description"
            rows={5}
            value={description}
            disabled={isSubmitting}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe the application endpoints, data models, user workflows, and validation rules..."
            className="w-full rounded-lg border px-3 py-2 text-sm leading-relaxed outline-none focus:border-blue-500 disabled:opacity-60"
            style={{
              backgroundColor: 'var(--bg-elevated)',
              borderColor: errors.description ? '#f43f5e' : 'var(--border-strong)',
              color: 'var(--text-primary)',
            }}
          />
          <div className="mt-1 flex items-center justify-between text-[11px]">
            <span className="text-rose-400">{errors.description ?? ''}</span>
            <span style={{ color: 'var(--text-muted)' }}>
              {description.trim().length} / 4000 chars (min 10)
            </span>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label htmlFor="target-language" className="mb-1.5 block text-xs font-semibold">
              Target Language
            </label>
            <select
              id="target-language"
              value={targetLanguage}
              disabled={isSubmitting}
              onChange={(e) => setTargetLanguage(e.target.value as 'python' | 'typescript')}
              className="w-full rounded-lg border px-3 py-2 text-xs outline-none focus:border-blue-500"
              style={{
                backgroundColor: 'var(--bg-elevated)',
                borderColor: 'var(--border-strong)',
                color: 'var(--text-primary)',
              }}
            >
              <option value="python">Python 3.13</option>
              <option value="typescript">TypeScript (Node)</option>
            </select>
          </div>

          <div>
            <label htmlFor="framework" className="mb-1.5 block text-xs font-semibold">
              Framework
            </label>
            <select
              id="framework"
              value={framework}
              disabled={isSubmitting}
              onChange={(e) => setFramework(e.target.value as 'fastapi' | 'flask' | 'express')}
              className="w-full rounded-lg border px-3 py-2 text-xs outline-none focus:border-blue-500"
              style={{
                backgroundColor: 'var(--bg-elevated)',
                borderColor: 'var(--border-strong)',
                color: 'var(--text-primary)',
              }}
            >
              <option value="fastapi">FastAPI</option>
              <option value="flask">Flask</option>
              <option value="express">Express</option>
            </select>
          </div>

          <div>
            <label htmlFor="database" className="mb-1.5 block text-xs font-semibold">
              Database Preference
            </label>
            <select
              id="database"
              value={database}
              disabled={isSubmitting}
              onChange={(e) => setDatabase(e.target.value as 'sqlite' | 'postgresql' | 'none')}
              className="w-full rounded-lg border px-3 py-2 text-xs outline-none focus:border-blue-500"
              style={{
                backgroundColor: 'var(--bg-elevated)',
                borderColor: 'var(--border-strong)',
                color: 'var(--text-primary)',
              }}
            >
              <option value="sqlite">SQLite</option>
              <option value="postgresql">PostgreSQL</option>
              <option value="none">In-Memory / None</option>
            </select>
          </div>

          <div>
            <label htmlFor="max-retries" className="mb-1.5 block text-xs font-semibold">
              Max Debug Retries (0–3)
            </label>
            <select
              id="max-retries"
              value={maxRetries}
              disabled={isSubmitting}
              onChange={(e) => setMaxRetries(Number(e.target.value))}
              className="w-full rounded-lg border px-3 py-2 text-xs outline-none focus:border-blue-500"
              style={{
                backgroundColor: 'var(--bg-elevated)',
                borderColor: 'var(--border-strong)',
                color: 'var(--text-primary)',
              }}
            >
              <option value={0}>0 (No debug loop)</option>
              <option value={1}>1 cycle</option>
              <option value={2}>2 cycles</option>
              <option value={3}>3 cycles (Default)</option>
            </select>
          </div>
        </div>

        <div>
          <label htmlFor="additional-reqs" className="mb-1.5 block text-xs font-semibold">
            Additional Constraints &amp; Testing Preferences
          </label>
          <input
            id="additional-reqs"
            type="text"
            value={additionalRequirements}
            disabled={isSubmitting}
            onChange={(e) => setAdditionalRequirements(e.target.value)}
            placeholder="e.g., Strict Pydantic validation, pytest fixtures, REST error codes..."
            className="w-full rounded-lg border px-3 py-2 text-xs outline-none focus:border-blue-500"
            style={{
              backgroundColor: 'var(--bg-elevated)',
              borderColor: 'var(--border-strong)',
              color: 'var(--text-primary)',
            }}
          />
        </div>

        <label
          className="flex cursor-pointer items-center gap-2.5 rounded-lg border px-3.5 py-2.5 text-xs"
          style={{
            backgroundColor: 'var(--bg-elevated)',
            borderColor: 'var(--border-subtle)',
            color: 'var(--text-primary)',
          }}
        >
          <input
            type="checkbox"
            checked={requireApproval}
            disabled={isSubmitting}
            onChange={(e) => setRequireApproval(e.target.checked)}
            className="accent-blue-500"
          />
          <span>
            <span className="font-semibold">Require Human Approval Gate</span>{' '}
            <span style={{ color: 'var(--text-secondary)' }}>
              — pause workflow in <code>PAUSED_FOR_APPROVAL</code> before writing generated workspace files or applying debug patches
            </span>
          </span>
        </label>

        <div
          className="flex flex-wrap items-center justify-between gap-3 border-t pt-4"
          style={{ borderColor: 'var(--border-subtle)' }}
        >
          <div className="flex items-center gap-2 text-xs" style={{ color: 'var(--text-muted)' }}>
            <Layers className="h-4 w-4" />
            Creates SQLite project, isolated workspace, and starts workflow
          </div>
          <button
            type="submit"
            disabled={isSubmitting}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Creating &amp; Starting...
              </>
            ) : (
              <>
                <PlusCircle className="h-4 w-4" />
                Create &amp; Start Workflow
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
};
