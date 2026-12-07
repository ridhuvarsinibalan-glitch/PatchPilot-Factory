/**
 * Centralized FastAPI REST client for PatchPilot Factory.
 * Handles configurable base URL, timeouts, status validation, error normalization,
 * and client-side path traversal safety checks.
 */

import type {
  AgentExecutionDTO,
  ApprovalDecisionPayloadDTO,
  ApprovalRecordDTO,
  ArtifactDetailDTO,
  ArtifactSummaryDTO,
  EventDTO,
  HealthResponseDTO,
  ProjectDTO,
  ProjectFileContentDTO,
  ProjectFilesListDTO,
  ProjectListResponseDTO,
  ProjectStatsDTO,
  TaskDTO,
  TestReportDTO,
  ToolLogDTO,
  WorkflowCancelResponseDTO,
  WorkflowCreatePayloadDTO,
  WorkflowDTO,
  WorkflowDetailDTO,
  WorkflowStartResponseDTO,
} from '../types/factory';

const API_BASE_URL_STORAGE_KEY = 'patchpilot_api_base_url';
const DEFAULT_API_BASE_URL =
  (import.meta.env?.VITE_API_BASE_URL as string | undefined) || 'http://127.0.0.1:8000';
const DEFAULT_TIMEOUT_MS = 15000;

export interface ValidationFieldError {
  field: string;
  message: string;
  type: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly errorCode: string;
  readonly detail: string;
  readonly fieldErrors: ValidationFieldError[];

  constructor(
    message: string,
    status: number,
    errorCode = 'API_ERROR',
    detail = message,
    fieldErrors: ValidationFieldError[] = []
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.errorCode = errorCode;
    this.detail = detail;
    this.fieldErrors = fieldErrors;
  }
}

export function getApiBaseUrl(): string {
  try {
    const stored = window.localStorage.getItem(API_BASE_URL_STORAGE_KEY);
    if (stored && stored.trim()) {
      return stored.trim().replace(/\/+$/, '');
    }
  } catch {
    // Ignore storage access errors in restricted environments
  }
  return DEFAULT_API_BASE_URL.replace(/\/+$/, '');
}

export function setApiBaseUrl(url: string): string {
  const normalized = url.trim().replace(/\/+$/, '') || DEFAULT_API_BASE_URL;
  try {
    window.localStorage.setItem(API_BASE_URL_STORAGE_KEY, normalized);
  } catch {
    // Ignore storage access errors
  }
  return normalized;
}

export function assertSafeWorkspacePath(relativePath: string): string {
  const cleaned = relativePath.trim();
  if (!cleaned) {
    throw new ApiError('File path cannot be empty.', 400, 'INVALID_PATH');
  }
  if (cleaned.includes('\0') || cleaned.startsWith('/') || cleaned.startsWith('\\') || /^[a-zA-Z]:/.test(cleaned)) {
    throw new ApiError(`Absolute or unsafe path rejected: '${cleaned}'.`, 403, 'WORKSPACE_SECURITY_ERROR');
  }
  const parts = cleaned.replace(/\\/g, '/').split('/');
  if (parts.some((p) => p === '..')) {
    throw new ApiError(`Path traversal rejected: '${cleaned}'.`, 403, 'WORKSPACE_SECURITY_ERROR');
  }
  return cleaned.replace(/\\/g, '/').replace(/^\.\//, '');
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE';
  body?: unknown;
  timeoutMs?: number;
  baseUrl?: string;
}

export class FactoryApiClient {
  private readonly customBaseUrl?: string;
  private readonly defaultTimeoutMs: number;

  constructor(baseUrl?: string, defaultTimeoutMs = DEFAULT_TIMEOUT_MS) {
    this.customBaseUrl = baseUrl ? baseUrl.replace(/\/+$/, '') : undefined;
    this.defaultTimeoutMs = defaultTimeoutMs;
  }

  get baseUrl(): string {
    return this.customBaseUrl ?? getApiBaseUrl();
  }

  private async request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const base = (options.baseUrl ?? this.baseUrl).replace(/\/+$/, '');
    const url = `${base}${path.startsWith('/') ? path : `/${path}`}`;
    const controller = new AbortController();
    const timeoutMs = options.timeoutMs ?? this.defaultTimeoutMs;
    const timer = window.setTimeout(() => controller.abort(), timeoutMs);

    try {
      const response = await fetch(url, {
        method: options.method ?? 'GET',
        headers: {
          Accept: 'application/json',
          ...(options.body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        },
        body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
        signal: controller.signal,
      });

      const rawText = await response.text();
      let parsed: Record<string, unknown> | null = null;
      if (rawText) {
        try {
          parsed = JSON.parse(rawText) as Record<string, unknown>;
        } catch {
          parsed = null;
        }
      }

      if (!response.ok) {
        const errorCode =
          typeof parsed?.error === 'string' ? parsed.error : `HTTP_${response.status}`;
        const detail =
          typeof parsed?.detail === 'string'
            ? parsed.detail
            : rawText || `Request failed with HTTP ${response.status}`;
        const fieldErrors = Array.isArray(parsed?.errors)
          ? (parsed.errors as ValidationFieldError[])
          : [];
        const combinedMsg =
          fieldErrors.length > 0
            ? `${detail} (${fieldErrors.map((e) => `${e.field}: ${e.message}`).join('; ')})`
            : detail;
        throw new ApiError(combinedMsg, response.status, errorCode, detail, fieldErrors);
      }

      if (parsed === null && rawText) {
        throw new ApiError(
          'Backend returned a non-JSON response.',
          response.status,
          'INVALID_JSON_RESPONSE'
        );
      }

      return parsed as T;
    } catch (err) {
      if (err instanceof ApiError) {
        throw err;
      }
      if (err instanceof DOMException && err.name === 'AbortError') {
        throw new ApiError(
          `Request timed out after ${Math.round(timeoutMs / 1000)}s contacting ${base}.`,
          408,
          'REQUEST_TIMEOUT'
        );
      }
      const msg = err instanceof Error ? err.message : 'Network request failed.';
      throw new ApiError(
        `Unable to reach FastAPI backend at ${base}: ${msg}`,
        0,
        'NETWORK_ERROR',
        msg
      );
    } finally {
      window.clearTimeout(timer);
    }
  }

  checkHealth(): Promise<HealthResponseDTO> {
    return this.request<HealthResponseDTO>('/api/health', { timeoutMs: 6000 });
  }

  listProjects(skip = 0, limit = 50): Promise<ProjectListResponseDTO> {
    return this.request<ProjectListResponseDTO>(`/api/projects?skip=${skip}&limit=${limit}`);
  }

  getProjectStats(): Promise<ProjectStatsDTO> {
    return this.request<ProjectStatsDTO>('/api/projects/stats');
  }

  getProject(projectId: string): Promise<ProjectDTO> {
    return this.request<ProjectDTO>(`/api/projects/${encodeURIComponent(projectId)}`);
  }

  deleteProject(projectId: string): Promise<{ deleted: boolean; project_id: string }> {
    return this.request<{ deleted: boolean; project_id: string }>(
      `/api/projects/${encodeURIComponent(projectId)}`,
      { method: 'DELETE' }
    );
  }

  createWorkflow(payload: WorkflowCreatePayloadDTO): Promise<WorkflowDTO> {
    return this.request<WorkflowDTO>('/api/workflows', {
      method: 'POST',
      body: payload,
    });
  }

  startWorkflow(workflowId: string): Promise<WorkflowStartResponseDTO> {
    return this.request<WorkflowStartResponseDTO>(
      `/api/workflows/${encodeURIComponent(workflowId)}/start`,
      { method: 'POST' }
    );
  }

  async createAndStartWorkflow(
    payload: WorkflowCreatePayloadDTO
  ): Promise<{ workflow: WorkflowDTO; start: WorkflowStartResponseDTO }> {
    const workflow = await this.createWorkflow(payload);
    const start = await this.startWorkflow(workflow.id);
    return { workflow, start };
  }

  cancelWorkflow(workflowId: string): Promise<WorkflowCancelResponseDTO> {
    return this.request<WorkflowCancelResponseDTO>(
      `/api/workflows/${encodeURIComponent(workflowId)}/cancel`,
      { method: 'POST' }
    );
  }

  listWorkflows(skip = 0, limit = 50): Promise<WorkflowDTO[]> {
    return this.request<WorkflowDTO[]>(`/api/workflows?skip=${skip}&limit=${limit}`);
  }

  listProjectWorkflows(projectId: string): Promise<WorkflowDTO[]> {
    return this.request<WorkflowDTO[]>(
      `/api/projects/${encodeURIComponent(projectId)}/workflows`
    );
  }

  getWorkflowDetail(workflowId: string): Promise<WorkflowDetailDTO> {
    return this.request<WorkflowDetailDTO>(
      `/api/workflows/${encodeURIComponent(workflowId)}`
    );
  }

  getWorkflowEvents(workflowId: string, afterId = 0, limit = 200): Promise<EventDTO[]> {
    return this.request<EventDTO[]>(
      `/api/workflows/${encodeURIComponent(workflowId)}/events?after_id=${afterId}&limit=${limit}`
    );
  }

  listProjectTasks(projectId: string, workflowId?: string): Promise<TaskDTO[]> {
    const qs = workflowId ? `?workflow_id=${encodeURIComponent(workflowId)}` : '';
    return this.request<TaskDTO[]>(
      `/api/projects/${encodeURIComponent(projectId)}/tasks${qs}`
    );
  }

  listProjectExecutions(projectId: string, workflowId?: string): Promise<AgentExecutionDTO[]> {
    const qs = workflowId ? `?workflow_id=${encodeURIComponent(workflowId)}` : '';
    return this.request<AgentExecutionDTO[]>(
      `/api/projects/${encodeURIComponent(projectId)}/executions${qs}`
    );
  }

  listProjectArtifacts(projectId: string, stage?: string): Promise<ArtifactSummaryDTO[]> {
    const qs = stage ? `?stage=${encodeURIComponent(stage)}` : '';
    return this.request<ArtifactSummaryDTO[]>(
      `/api/projects/${encodeURIComponent(projectId)}/artifacts${qs}`
    );
  }

  getStageArtifact<T = Record<string, unknown>>(
    projectId: string,
    stage: string
  ): Promise<ArtifactDetailDTO<T>> {
    return this.request<ArtifactDetailDTO<T>>(
      `/api/projects/${encodeURIComponent(projectId)}/artifacts/${encodeURIComponent(stage)}`
    );
  }

  listProjectFiles(projectId: string, includeInternal = false): Promise<ProjectFilesListDTO> {
    return this.request<ProjectFilesListDTO>(
      `/api/projects/${encodeURIComponent(projectId)}/files?include_internal=${includeInternal}`
    );
  }

  async readProjectFile(projectId: string, relativePath: string): Promise<ProjectFileContentDTO> {
    const safePath = assertSafeWorkspacePath(relativePath);
    return this.request<ProjectFileContentDTO>(
      `/api/projects/${encodeURIComponent(projectId)}/files/content?path=${encodeURIComponent(safePath)}`
    );
  }

  listProjectTestReports(projectId: string, workflowId?: string): Promise<TestReportDTO[]> {
    const qs = workflowId ? `?workflow_id=${encodeURIComponent(workflowId)}` : '';
    return this.request<TestReportDTO[]>(
      `/api/projects/${encodeURIComponent(projectId)}/test-reports${qs}`
    );
  }

  listProjectToolLogs(projectId: string): Promise<ToolLogDTO[]> {
    return this.request<ToolLogDTO[]>(
      `/api/projects/${encodeURIComponent(projectId)}/tool-logs`
    );
  }

  listWorkflowApprovals(workflowId: string): Promise<ApprovalRecordDTO[]> {
    return this.request<ApprovalRecordDTO[]>(
      `/api/workflows/${encodeURIComponent(workflowId)}/approvals`
    );
  }

  approveOperation(
    approvalId: string,
    payload?: ApprovalDecisionPayloadDTO
  ): Promise<ApprovalRecordDTO> {
    return this.request<ApprovalRecordDTO>(
      `/api/approvals/${encodeURIComponent(approvalId)}/approve`,
      {
        method: 'POST',
        body: payload ?? {},
      }
    );
  }

  rejectOperation(
    approvalId: string,
    payload?: ApprovalDecisionPayloadDTO
  ): Promise<ApprovalRecordDTO> {
    return this.request<ApprovalRecordDTO>(
      `/api/approvals/${encodeURIComponent(approvalId)}/reject`,
      {
        method: 'POST',
        body: payload ?? {},
      }
    );
  }
}

export const factoryApiClient = new FactoryApiClient();
