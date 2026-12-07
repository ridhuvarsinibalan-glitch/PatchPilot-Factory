import React, { useState } from 'react';
import { Check, CheckCircle2, Cpu, Lock, Palette, RefreshCw, Server, Sliders, XCircle } from 'lucide-react';
import { BACKEND_API_CONTRACT } from '../services/apiContract';
import { setApiBaseUrl } from '../services/apiClient';
import type { HealthResponseDTO, WorkspaceSettings } from '../types/factory';

interface SettingsPageProps {
  settings: WorkspaceSettings;
  backendHealth: HealthResponseDTO | null;
  backendConnected: boolean;
  healthError: string | null;
  onUpdateSettings: (next: WorkspaceSettings) => void;
  onTestBackendConnection: () => Promise<void>;
}

export const SettingsPage: React.FC<SettingsPageProps> = ({
  settings,
  backendHealth,
  backendConnected,
  healthError,
  onUpdateSettings,
  onTestBackendConnection,
}) => {
  const [savedNotice, setSavedNotice] = useState(false);
  const [testingConn, setTestingConn] = useState(false);

  const updateField = <K extends keyof WorkspaceSettings>(
    key: K,
    value: WorkspaceSettings[K]
  ) => {
    onUpdateSettings({ ...settings, [key]: value });
    setSavedNotice(true);
    window.setTimeout(() => setSavedNotice(false), 1600);
  };

  const handleSaveAndTestUrl = async () => {
    setApiBaseUrl(settings.apiBaseUrlPlaceholder);
    setTestingConn(true);
    try {
      await onTestBackendConnection();
    } finally {
      setTestingConn(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      {savedNotice && (
        <div className="inline-flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-400">
          <Check className="h-3.5 w-3.5" />
          Preferences saved in local browser state
        </div>
      )}

      {/* Theme & Project Preferences */}
      <div className="grid gap-6 md:grid-cols-2">
        <section
          className="space-y-4 rounded-xl border p-5"
          style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
        >
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Palette className="h-4 w-4 text-blue-400" />
            Appearance &amp; Theme
          </div>
          <div className="flex gap-2">
            {(['dark', 'light'] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => updateField('theme', mode)}
                className={`flex-1 rounded-lg border px-3 py-2 text-xs font-medium capitalize ${
                  settings.theme === mode
                    ? 'border-blue-500 bg-blue-600/15 text-blue-400'
                    : ''
                }`}
                style={{
                  borderColor: settings.theme === mode ? undefined : 'var(--border-subtle)',
                }}
              >
                {mode} IDE Theme
              </button>
            ))}
          </div>
        </section>

        <section
          className="space-y-3 rounded-xl border p-5"
          style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
        >
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Sliders className="h-4 w-4 text-blue-400" />
            Default Project Preferences
          </div>
          <div className="grid grid-cols-2 gap-3 text-xs">
            <div>
              <label className="mb-1 block font-medium" style={{ color: 'var(--text-secondary)' }}>
                Framework
              </label>
              <select
                value={settings.defaultFramework}
                onChange={(e) =>
                  updateField(
                    'defaultFramework',
                    e.target.value as WorkspaceSettings['defaultFramework']
                  )
                }
                className="w-full rounded-lg border px-2.5 py-1.5"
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
              <label className="mb-1 block font-medium" style={{ color: 'var(--text-secondary)' }}>
                Max Debug Retries
              </label>
              <select
                value={settings.defaultMaxRetries}
                onChange={(e) => updateField('defaultMaxRetries', Number(e.target.value))}
                className="w-full rounded-lg border px-2.5 py-1.5"
                style={{
                  backgroundColor: 'var(--bg-elevated)',
                  borderColor: 'var(--border-strong)',
                  color: 'var(--text-primary)',
                }}
              >
                <option value={0}>0</option>
                <option value={1}>1</option>
                <option value={2}>2</option>
                <option value={3}>3</option>
              </select>
            </div>
          </div>
        </section>
      </div>

      {/* Live Backend & Gemini Status from GET /api/health */}
      <section
        className="space-y-4 rounded-xl border p-5"
        style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Server className="h-4 w-4 text-blue-400" />
            FastAPI Backend Connection &amp; Readiness (`/api/health`)
          </div>
          <span
            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-0.5 text-xs font-medium ${
              backendConnected
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
                : 'border-rose-500/30 bg-rose-500/10 text-rose-400'
            }`}
          >
            {backendConnected ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
            {backendConnected ? 'Connected' : 'Unreachable'}
          </span>
        </div>

        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1 text-xs">
            <label
              htmlFor="backend-base-url"
              className="mb-1 block font-medium"
              style={{ color: 'var(--text-secondary)' }}
            >
              FastAPI Base URL
            </label>
            <input
              id="backend-base-url"
              type="text"
              value={settings.apiBaseUrlPlaceholder}
              onChange={(e) => updateField('apiBaseUrlPlaceholder', e.target.value)}
              className="w-full rounded-lg border px-3 py-2 font-mono"
              style={{
                backgroundColor: 'var(--bg-elevated)',
                borderColor: 'var(--border-strong)',
                color: 'var(--text-primary)',
              }}
            />
          </div>
          <button
            type="button"
            disabled={testingConn}
            onClick={() => void handleSaveAndTestUrl()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-500 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${testingConn ? 'animate-spin' : ''}`} />
            Save &amp; Check Health
          </button>
        </div>

        {healthError && (
          <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            {healthError}
          </div>
        )}

        {backendHealth && (
          <div className="grid gap-3 sm:grid-cols-4 text-xs">
            <div className="rounded-lg p-3" style={{ backgroundColor: 'var(--bg-elevated)' }}>
              <div style={{ color: 'var(--text-muted)' }}>Service / Version</div>
              <div className="mt-1 font-mono font-semibold">
                {backendHealth.service} v{backendHealth.version}
              </div>
            </div>
            <div className="rounded-lg p-3" style={{ backgroundColor: 'var(--bg-elevated)' }}>
              <div style={{ color: 'var(--text-muted)' }}>SQLite Database</div>
              <div className="mt-1 font-mono font-semibold text-emerald-400">
                {backendHealth.database}
              </div>
            </div>
            <div className="rounded-lg p-3" style={{ backgroundColor: 'var(--bg-elevated)' }}>
              <div style={{ color: 'var(--text-muted)' }}>Workspaces Dir</div>
              <div className="mt-1 font-mono font-semibold">
                {backendHealth.workspaces_dir_ready ? 'ready' : 'not ready'}
              </div>
            </div>
            <div className="rounded-lg p-3" style={{ backgroundColor: 'var(--bg-elevated)' }}>
              <div style={{ color: 'var(--text-muted)' }}>Gemini Key Status</div>
              <div
                className={`mt-1 font-mono font-semibold ${
                  backendHealth.gemini_configured ? 'text-emerald-400' : 'text-amber-400'
                }`}
              >
                {backendHealth.gemini_configured ? 'configured' : 'missing in .env'}
              </div>
            </div>
          </div>
        )}

        <div
          className="flex items-center gap-2 rounded-lg border px-3 py-2 font-mono text-xs"
          style={{
            backgroundColor: 'var(--bg-elevated)',
            borderColor: 'var(--border-subtle)',
            color: 'var(--text-secondary)',
          }}
        >
          <Lock className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
          <span>GEMINI_API_KEY is never transmitted to or stored in the browser.</span>
        </div>
      </section>

      {/* Endpoint Contract Summary */}
      <section
        className="space-y-3 rounded-xl border p-5"
        style={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-subtle)' }}
      >
        <div className="flex items-center gap-2 text-sm font-semibold">
          <Cpu className="h-4 w-4 text-blue-400" />
          Connected FastAPI Endpoints (`src/services/apiClient.ts`)
        </div>
        <div className="grid gap-1.5 sm:grid-cols-2">
          {Object.entries(BACKEND_API_CONTRACT).map(([name, spec]) => (
            <div
              key={name}
              className="flex items-center justify-between rounded-md px-2.5 py-1.5 font-mono text-[11px]"
              style={{ backgroundColor: 'var(--bg-elevated)' }}
            >
              <span className="text-blue-400">{spec.method}</span>
              <span className="truncate pl-2" style={{ color: 'var(--text-secondary)' }}>
                {spec.path}
              </span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
