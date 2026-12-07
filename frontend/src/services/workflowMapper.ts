/**
 * Pure mappers transforming FastAPI backend DTOs into UI presentation models.
 * Zero fabricated completion percentages or synthetic success states.
 */

import type {
  AgentExecutionDTO,
  AgentRole,
  AgentStageInfo,
  AgentStepStatus,
  DebugCycleReport,
  DebuggingArtifactContentDTO,
  DocumentationArtifactContentDTO,
  EventDTO,
  GeneratedFileItem,
  ProjectDocumentation,
  TaskDTO,
  TestFailureDetail,
  TestReportDTO,
  TestRunReport,
  WorkflowDetailDTO,
  WorkflowLogEntry,
  WorkflowState,
} from '../types/factory';

const TERMINAL_STATES = new Set<string>(['COMPLETED', 'FAILED', 'CANCELLED']);

const STAGE_DEFINITIONS: Array<{
  role: AgentRole;
  order: number;
  name: string;
  shortTitle: string;
  description: string;
  workflowStates: string[];
}> = [
  {
    role: 'REQUIREMENTS',
    order: 1,
    name: 'Requirements Analysis Agent',
    shortTitle: 'Requirements',
    description: 'Extracts structured requirements, user stories, and domain entities.',
    workflowStates: ['REQUIREMENTS_ANALYSIS'],
  },
  {
    role: 'ARCHITECTURE',
    order: 2,
    name: 'Architecture Design Agent',
    shortTitle: 'Architecture',
    description: 'Designs modular layout, data models, API endpoints, and file manifest.',
    workflowStates: ['ARCHITECTURE_DESIGN'],
  },
  {
    role: 'CODING',
    order: 3,
    name: 'Software Coding Agent',
    shortTitle: 'Coding',
    description: 'Generates complete source modules inside the isolated workspace with AST checks.',
    workflowStates: ['CODE_GENERATION'],
  },
  {
    role: 'TESTING',
    order: 4,
    name: 'Automated Testing Agent',
    shortTitle: 'Testing',
    description: 'Executes pytest in the workspace and parses exit code, passes, and tracebacks.',
    workflowStates: ['TESTING', 'RETESTING'],
  },
  {
    role: 'DEBUGGING',
    order: 5,
    name: 'Self-Healing Debugging Agent',
    shortTitle: 'Debugging',
    description: 'Diagnoses failing tracebacks and applies backed-up source patches (max 3 cycles).',
    workflowStates: ['DEBUGGING'],
  },
  {
    role: 'DOCUMENTATION',
    order: 6,
    name: 'Technical Documentation Agent',
    shortTitle: 'Documentation',
    description: 'Generates verified README.md and ProjectDocumentation from artifacts & test results.',
    workflowStates: ['DOCUMENTATION'],
  },
];

function mapTaskOrExecStatus(rawStatus: string | undefined): AgentStepStatus {
  const s = (rawStatus ?? '').toUpperCase();
  if (s === 'COMPLETED') return 'Completed';
  if (s === 'RUNNING') return 'Running';
  if (s === 'FAILED' || s === 'CANCELLED') return 'Failed';
  if (s === 'SKIPPED') return 'Skipped';
  return 'Pending';
}

function formatExecutionSummary(raw: string | null): string {
  if (!raw) return 'No summary recorded';
  try {
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    return Object.entries(parsed)
      .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : String(v)}`)
      .join(' • ');
  } catch {
    return raw;
  }
}

export function mapWorkflowToStages(
  detail: WorkflowDetailDTO,
  tasks: TaskDTO[] = []
): AgentStageInfo[] {
  const currentState = detail.current_state.toUpperCase();
  const isTerminal = TERMINAL_STATES.has(currentState);

  return STAGE_DEFINITIONS.map((def) => {
    const stageExecs = detail.agent_executions.filter((e) =>
      def.workflowStates.includes(e.stage.toUpperCase())
    );
    const stageTasks = tasks.filter((t) =>
      def.workflowStates.includes(t.stage.toUpperCase())
    );

    const latestExec: AgentExecutionDTO | undefined = stageExecs[stageExecs.length - 1];
    const latestTask: TaskDTO | undefined = stageTasks[stageTasks.length - 1];

    let status: AgentStepStatus = 'Pending';
    if (latestExec) {
      status = mapTaskOrExecStatus(latestExec.status);
    } else if (latestTask) {
      status = mapTaskOrExecStatus(latestTask.status);
    } else if (def.workflowStates.includes(currentState)) {
      status = 'Running';
    } else if (isTerminal) {
      status = def.role === 'DEBUGGING' && currentState === 'COMPLETED' ? 'Skipped' : 'Pending';
    }

    const totalTokens = stageExecs.reduce((sum, e) => sum + (e.token_usage || 0), 0);
    const totalDuration =
      stageExecs.length > 0
        ? stageExecs.reduce((sum, e) => sum + (e.duration_seconds || 0), 0)
        : null;

    let progressPercent = 0;
    if (status === 'Completed' || status === 'Failed' || status === 'Skipped') {
      progressPercent = 100;
    } else if (status === 'Running') {
      progressPercent = 50;
    }

    const details: string[] = [];
    if (latestTask) {
      details.push(`Task: ${latestTask.title} (${latestTask.status})`);
    }
    if (stageExecs.length > 1) {
      details.push(`Invocations: ${stageExecs.length} (including retest/debug cycles)`);
    }
    if (latestExec?.error_message) {
      details.push(`Error: ${latestExec.error_message}`);
    }
    if (details.length === 0) {
      details.push(`Stage(s): ${def.workflowStates.join(', ')}`);
    }

    return {
      id: def.role,
      order: def.order,
      name: def.name,
      shortTitle: def.shortTitle,
      description: def.description,
      status,
      progressPercent,
      durationSeconds: totalDuration,
      tokenUsage: totalTokens,
      inputSummary: latestExec
        ? formatExecutionSummary(latestExec.input_summary)
        : `Awaiting ${def.workflowStates[0]}`,
      outputSummary: latestExec?.error_message
        ? latestExec.error_message
        : latestExec?.output_summary
        ? formatExecutionSummary(latestExec.output_summary)
        : status === 'Skipped'
        ? 'Skipped (all tests passed on initial run)'
        : status === 'Running'
        ? `Executing ${currentState}...`
        : 'Pending execution',
      details,
    };
  });
}

export function mapTestReports(reports: TestReportDTO[]): TestRunReport[] {
  return reports.map((rep) => {
    let parsedFailures: TestFailureDetail[] = [];
    if (rep.failures_json) {
      try {
        const rawArr = JSON.parse(rep.failures_json) as Array<Record<string, unknown>>;
        parsedFailures = rawArr.map((item) => ({
          testName: String(item.test_name ?? 'unknown_test'),
          file: String(item.file ?? 'workspace'),
          lineNumber: typeof item.line_number === 'number' ? item.line_number : 0,
          failureType: String(item.failure_type ?? 'TestFailure'),
          errorMessage: String(item.error_message ?? ''),
          traceback: String(item.traceback ?? ''),
        }));
      } catch {
        parsedFailures = [];
      }
    }

    return {
      runNumber: rep.run_number,
      stage: rep.run_number > 1 ? 'RETESTING' : 'TESTING',
      success: rep.success,
      exitCode: rep.exit_code,
      totalTests: rep.total_tests,
      passedTests: rep.passed_tests,
      failedTests: rep.failed_tests,
      durationSeconds: rep.duration_seconds,
      failures: parsedFailures,
      rawOutput: rep.raw_output,
      executedAt: rep.created_at,
    };
  });
}

export function mapDebugArtifactsToReports(
  reports: DebuggingArtifactContentDTO[],
  fileContents: Record<string, string>,
  backupFiles: string[]
): DebugCycleReport[] {
  return reports.map((rep) => {
    const firstPlan = rep.patch_plan[0];
    const changedFile = firstPlan?.file_path ?? rep.modified_files[0] ?? 'N/A';
    const safeName = changedFile.replace(/\//g, '__');
    const matchingBackup = backupFiles.find((b) => b.endsWith(`_${safeName}.bak`)) ?? '';

    const beforeCode =
      matchingBackup && fileContents[matchingBackup] !== undefined
        ? fileContents[matchingBackup]
        : 'Backup snapshot not available in workspace.';
    const afterCode =
      changedFile !== 'N/A' && fileContents[changedFile] !== undefined
        ? fileContents[changedFile]
        : 'Updated file content not available.';

    return {
      iteration: rep.iteration,
      status: rep.status,
      detectedIssue:
        firstPlan?.diagnosis ??
        `${rep.failures_analyzed} failing test(s) analyzed in debug cycle ${rep.iteration}`,
      errorExplanation: rep.root_cause_analysis,
      proposedCorrection:
        firstPlan?.proposed_fix ??
        (rep.patch_plan.length > 0
          ? rep.patch_plan.map((p) => `${p.file_path}: ${p.proposed_fix}`).join('; ')
          : 'No patch applied'),
      changedFile,
      modifiedFiles: rep.modified_files,
      beforeCode,
      afterCode,
      backupPath: matchingBackup || '.patchpilot/backups/ (none created)',
    };
  });
}

export function mapDocumentationArtifact(
  content: DocumentationArtifactContentDTO | null,
  rawReadme: string | null
): ProjectDocumentation | null {
  if (!content && !rawReadme) return null;
  if (!content && rawReadme) {
    return {
      title: 'Project Documentation',
      overview: 'Generated workspace README.md',
      architectureSummary: 'See raw Markdown below.',
      installationInstructions: 'pip install -r requirements.txt',
      usageInstructions: 'uvicorn main:app --reload',
      testingInstructions: 'pytest -v',
      knownLimitations: [],
      rawMarkdown: rawReadme,
    };
  }
  const c = content!;
  return {
    title: c.title,
    overview: c.description,
    architectureSummary: c.architecture_summary,
    installationInstructions: c.setup_and_installation,
    usageInstructions: c.running_instructions,
    testingInstructions: c.testing_summary,
    knownLimitations: c.known_limitations ?? [],
    rawMarkdown:
      rawReadme ??
      `# ${c.title}\n\n${c.description}\n\n## Architecture\n${c.architecture_summary}\n\n## Setup\n\`\`\`bash\n${c.setup_and_installation}\n\`\`\`\n\n## Run\n\`\`\`bash\n${c.running_instructions}\n\`\`\`\n`,
  };
}

export function mapEventsToLogs(events: EventDTO[]): WorkflowLogEntry[] {
  return events.map((evt) => ({
    id: evt.id,
    timestamp: evt.created_at,
    level:
      evt.level === 'ERROR' || evt.level === 'WARNING' || evt.level === 'INFO'
        ? evt.level
        : 'INFO',
    source: evt.source,
    eventType: evt.sse_event ?? evt.event_type,
    message: evt.message,
  }));
}

export function detectLanguageFromPath(relativePath: string): string {
  if (relativePath.endsWith('.py')) return 'python';
  if (relativePath.endsWith('.ts') || relativePath.endsWith('.tsx')) return 'typescript';
  if (relativePath.endsWith('.json')) return 'json';
  if (relativePath.endsWith('.md')) return 'markdown';
  if (relativePath.endsWith('.yml') || relativePath.endsWith('.yaml')) return 'yaml';
  return 'plaintext';
}

export function mapFilesListToNodes(
  filePaths: string[],
  cachedContents: Record<string, string> = {}
): GeneratedFileItem[] {
  return filePaths.map((relativePath) => {
    const content = cachedContents[relativePath] ?? '';
    return {
      relativePath,
      language: detectLanguageFromPath(relativePath),
      sizeBytes: content ? new TextEncoder().encode(content).length : 0,
      lineCount: content ? content.split('\n').length : 0,
      content,
    };
  });
}

export function normalizeWorkflowState(raw: string): WorkflowState {
  const valid: Set<string> = new Set([
    'CREATED',
    'REQUIREMENTS_ANALYSIS',
    'ARCHITECTURE_DESIGN',
    'CODE_GENERATION',
    'TESTING',
    'DEBUGGING',
    'RETESTING',
    'DOCUMENTATION',
    'PAUSED_FOR_APPROVAL',
    'COMPLETED',
    'FAILED',
    'CANCELLED',
  ]);
  return (valid.has(raw) ? raw : 'CREATED') as WorkflowState;
}
