/**
 * TypeScript domain models and exact FastAPI DTO contracts for PatchPilot Factory.
 */

export type PageId =
  | 'create'
  | 'dashboard'
  | 'workflow'
  | 'files'
  | 'testing'
  | 'debugging'
  | 'documentation'
  | 'settings';

export type WorkflowState =
  | 'CREATED'
  | 'REQUIREMENTS_ANALYSIS'
  | 'ARCHITECTURE_DESIGN'
  | 'CODE_GENERATION'
  | 'TESTING'
  | 'DEBUGGING'
  | 'RETESTING'
  | 'DOCUMENTATION'
  | 'PAUSED_FOR_APPROVAL'
  | 'COMPLETED'
  | 'FAILED'
  | 'CANCELLED';

export type AgentRole =
  | 'REQUIREMENTS'
  | 'ARCHITECTURE'
  | 'CODING'
  | 'TESTING'
  | 'DEBUGGING'
  | 'DOCUMENTATION';

export type AgentStepStatus = 'Pending' | 'Running' | 'Completed' | 'Failed' | 'Skipped';

/* -------------------------------------------------------------------------- */
/* Exact Backend FastAPI / Pydantic v2 Response DTOs                          */
/* -------------------------------------------------------------------------- */

export interface HealthResponseDTO {
  status: string;
  service: string;
  version: string;
  database: string;
  workspaces_dir_ready: boolean;
  gemini_configured: boolean;
}

export interface ProjectDTO {
  id: string;
  name: string;
  prompt: string;
  target_stack: string;
  status: string;
  workspace_path: string;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectListResponseDTO {
  items: ProjectDTO[];
  total: number;
}

export interface ProjectStatsDTO {
  total_projects: number;
  active_workflows: number;
  completed_workflows: number;
  failed_workflows: number;
}

export interface WorkflowCreatePayloadDTO {
  project_id?: string;
  name?: string;
  prompt?: string;
  target_stack?: string;
  max_retries?: number;
  require_approval?: boolean;
}

export interface WorkflowDTO {
  id: string;
  project_id: string;
  current_state: WorkflowState | string;
  status: string;
  retry_count: number;
  max_retries: number;
  require_approval?: boolean;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApprovalRecordDTO {
  id: string;
  project_id: string;
  workflow_id: string;
  stage: string;
  action_type: string;
  requested_by: string;
  reason: string | null;
  payload_json: string;
  payload_hash: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'EXPIRED' | string;
  decision_note: string | null;
  expires_at: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface ApprovalDecisionPayloadDTO {
  decision_note?: string;
  expected_payload_hash?: string;
  workflow_id?: string;
}

export interface WorkflowStartResponseDTO {
  workflow_id: string;
  project_id: string;
  status: string;
  current_state: string;
  accepted: boolean;
  message: string;
}

export interface WorkflowCancelResponseDTO {
  workflow_id: string;
  project_id: string;
  status: string;
  cancellation_requested: boolean;
  message: string;
}

export interface TaskDTO {
  id: string;
  project_id: string;
  workflow_id: string;
  title: string;
  description: string | null;
  assigned_agent: string;
  stage: string;
  status: string;
  order_index: number;
  retry_attempt: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AgentExecutionDTO {
  id: string;
  project_id: string;
  workflow_id: string;
  task_id: string | null;
  agent_name: string;
  stage: string;
  status: string;
  input_summary: string | null;
  output_summary: string | null;
  token_usage: number;
  duration_seconds: number | null;
  error_message: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface TestReportDTO {
  id: string;
  project_id: string;
  workflow_id: string;
  run_number: number;
  success: boolean;
  exit_code: number;
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  duration_seconds: number;
  failures_json: string | null;
  raw_output: string;
  created_at: string;
}

export interface WorkflowDetailDTO extends WorkflowDTO {
  project_name: string;
  project_description: string;
  target_stack: string;
  task_count: number;
  artifact_count: number;
  event_count: number;
  test_report_count: number;
  recent_stages: string[];
  agent_executions: AgentExecutionDTO[];
  test_reports: TestReportDTO[];
}

export interface ArtifactSummaryDTO {
  id: string;
  project_id: string;
  workflow_id: string | null;
  task_id: string | null;
  stage: string;
  artifact_type: string;
  version: number;
  file_path: string;
  created_at: string;
}

export interface ArtifactDetailDTO<T = Record<string, unknown>> extends ArtifactSummaryDTO {
  content: T;
}

export interface DebuggingArtifactContentDTO {
  iteration: number;
  failures_analyzed: number;
  root_cause_analysis: string;
  patch_plan: Array<{
    file_path: string;
    diagnosis: string;
    proposed_fix: string;
  }>;
  modified_files: string[];
  status: 'PATCH_APPLIED' | 'UNRESOLVABLE' | string;
}

export interface DocumentationArtifactContentDTO {
  title: string;
  description: string;
  architecture_summary: string;
  setup_and_installation: string;
  running_instructions: string;
  testing_summary: string;
  known_limitations: string[];
}

export interface EventDTO {
  id: number;
  event_uuid: string;
  project_id: string;
  workflow_id: string | null;
  event_type: string;
  sse_event?: string;
  level: 'INFO' | 'WARNING' | 'ERROR' | string;
  source: string;
  message: string;
  payload: Record<string, unknown> | null;
  created_at: string;
}

export interface ToolLogDTO {
  id: string;
  project_id: string;
  workflow_id: string | null;
  agent_name: string;
  tool_name: string;
  arguments_json: string;
  status: string;
  result_summary: string | null;
  error_message: string | null;
  duration_seconds: number | null;
  created_at: string;
}

export interface ProjectFilesListDTO {
  project_id: string;
  files: string[];
  total: number;
}

export interface ProjectFileContentDTO {
  project_id: string;
  path: string;
  content: string;
}

/* -------------------------------------------------------------------------- */
/* UI Presentation View Models                                                */
/* -------------------------------------------------------------------------- */

export interface ProjectCreationInput {
  name: string;
  description: string;
  targetLanguage: 'python' | 'typescript';
  framework: 'fastapi' | 'flask' | 'express';
  database: 'sqlite' | 'postgresql' | 'none';
  additionalRequirements: string;
  maxRetries: number;
  requireApproval?: boolean;
}

export interface AgentStageInfo {
  id: AgentRole;
  order: number;
  name: string;
  shortTitle: string;
  description: string;
  status: AgentStepStatus;
  progressPercent: number;
  durationSeconds: number | null;
  tokenUsage: number;
  inputSummary: string;
  outputSummary: string;
  details: string[];
}

export interface GeneratedFileItem {
  relativePath: string;
  language: string;
  sizeBytes: number;
  lineCount: number;
  content: string;
}

export interface TestFailureDetail {
  testName: string;
  file: string;
  lineNumber: number;
  failureType: string;
  errorMessage: string;
  traceback: string;
}

export interface TestRunReport {
  runNumber: number;
  stage: 'TESTING' | 'RETESTING';
  success: boolean;
  exitCode: number;
  totalTests: number;
  passedTests: number;
  failedTests: number;
  durationSeconds: number;
  failures: TestFailureDetail[];
  rawOutput: string;
  executedAt: string;
}

export interface DebugCycleReport {
  iteration: number;
  status: 'PATCH_APPLIED' | 'UNRESOLVABLE' | string;
  detectedIssue: string;
  errorExplanation: string;
  proposedCorrection: string;
  changedFile: string;
  modifiedFiles: string[];
  beforeCode: string;
  afterCode: string;
  backupPath: string;
}

export interface ProjectDocumentation {
  title: string;
  overview: string;
  architectureSummary: string;
  installationInstructions: string;
  usageInstructions: string;
  testingInstructions: string;
  knownLimitations: string[];
  rawMarkdown: string;
}

export interface WorkflowLogEntry {
  id: number;
  timestamp: string;
  level: 'INFO' | 'WARNING' | 'ERROR';
  source: string;
  eventType: string;
  message: string;
}

export interface DemoProject {
  id: string;
  workflowId: string;
  name: string;
  description: string;
  targetLanguage: string;
  framework: string;
  database: string;
  targetStack: string;
  additionalRequirements: string;
  workflowState: WorkflowState;
  retryCount: number;
  maxRetries: number;
  createdAt: string;
  updatedAt: string;
  isDemoData: boolean;
  stages: AgentStageInfo[];
  files: GeneratedFileItem[];
  testReports: TestRunReport[];
  debugReports: DebugCycleReport[];
  documentation: ProjectDocumentation | null;
  logs: WorkflowLogEntry[];
}

export interface WorkspaceSettings {
  theme: 'dark' | 'light';
  defaultLanguage: 'python' | 'typescript';
  defaultFramework: 'fastapi' | 'flask' | 'express';
  defaultDatabase: 'sqlite' | 'postgresql' | 'none';
  defaultMaxRetries: number;
  primaryModel: string;
  fallbackModel: string;
  temperature: number;
  maxOutputTokens: number;
  apiBaseUrlPlaceholder: string;
  apiKeyConfiguredPlaceholder: boolean;
}
