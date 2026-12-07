/**
 * Backend API Contract Reference & Local Demo Fallback Helpers.
 * Live REST connectivity lives in ./apiClient.ts and SSE streaming in ./sseClient.ts.
 */

import type {
  DemoProject,
  ProjectCreationInput,
  WorkflowState,
} from '../types/factory';

/**
 * Exact FastAPI routes implemented in backend/app/api/*.py for future manual wiring.
 */
export const BACKEND_API_CONTRACT = {
  health: { method: 'GET', path: '/api/health' },
  createWorkflowFromPrompt: { method: 'POST', path: '/api/workflows' },
  startWorkflow: { method: 'POST', path: '/api/workflows/{workflow_id}/start' },
  cancelWorkflow: { method: 'POST', path: '/api/workflows/{workflow_id}/cancel' },
  getWorkflowDetail: { method: 'GET', path: '/api/workflows/{workflow_id}' },
  getWorkflowEvents: { method: 'GET', path: '/api/workflows/{workflow_id}/events' },
  streamWorkflowEvents: { method: 'GET', path: '/api/workflows/{workflow_id}/events/stream' },
  listWorkflowApprovals: { method: 'GET', path: '/api/workflows/{workflow_id}/approvals' },
  approveOperation: { method: 'POST', path: '/api/approvals/{approval_id}/approve' },
  rejectOperation: { method: 'POST', path: '/api/approvals/{approval_id}/reject' },
  listProjects: { method: 'GET', path: '/api/projects' },
  getProjectStats: { method: 'GET', path: '/api/projects/stats' },
  listProjectFiles: { method: 'GET', path: '/api/projects/{project_id}/files' },
  readProjectFileContent: { method: 'GET', path: '/api/projects/{project_id}/files/content' },
  listProjectArtifacts: { method: 'GET', path: '/api/projects/{project_id}/artifacts' },
  listProjectTestReports: { method: 'GET', path: '/api/projects/{project_id}/test-reports' },
} as const;

/**
 * Request payload matching backend/app/schemas/workflow.py -> WorkflowCreateRequest.
 */
export interface BackendWorkflowCreatePayload {
  name?: string;
  prompt: string;
  target_stack: string;
  max_retries: number;
}

/**
 * Placeholder interface to be implemented manually when wiring the live FastAPI backend.
 */
export interface FactoryApiClientContract {
  readonly mode: 'demo' | 'live';
  createLocalProjectDraft(input: ProjectCreationInput): DemoProject;
  advanceDemoStage(project: DemoProject, simulateFailure?: boolean): DemoProject;
  resetDemoWorkflow(project: DemoProject): DemoProject;
}

function buildTargetStackSlug(input: ProjectCreationInput): string {
  return `${input.framework}_${input.database}`;
}

function buildInitialStages(input: ProjectCreationInput): DemoProject['stages'] {
  return [
    {
      id: 'REQUIREMENTS',
      order: 1,
      name: 'Requirements Analysis Agent',
      shortTitle: 'Requirements',
      description: 'Extracts functional/non-functional requirements, user stories, and domain entities.',
      status: 'Pending',
      progressPercent: 0,
      durationSeconds: null,
      tokenUsage: 0,
      inputSummary: `User prompt (${input.description.trim().length} chars), stack=${buildTargetStackSlug(input)}`,
      outputSummary: 'Awaiting execution in demo mode',
      details: ['Validates prompt length >= 10 chars', 'Emits RequirementsSpecification JSON'],
    },
    {
      id: 'ARCHITECTURE',
      order: 2,
      name: 'Architecture Design Agent',
      shortTitle: 'Architecture',
      description: 'Designs modular layout, data models, API endpoints, and file manifest.',
      status: 'Pending',
      progressPercent: 0,
      durationSeconds: null,
      tokenUsage: 0,
      inputSummary: 'Validated RequirementsSpecification',
      outputSummary: 'Awaiting upstream requirements',
      details: ['Selects framework & DB modules', 'Emits ArchitectureSpecification file_manifest'],
    },
    {
      id: 'CODING',
      order: 3,
      name: 'Software Coding Agent',
      shortTitle: 'Coding',
      description: 'Generates complete source modules inside the isolated workspace with AST checks.',
      status: 'Pending',
      progressPercent: 0,
      durationSeconds: null,
      tokenUsage: 0,
      inputSummary: 'RequirementsSpecification + ArchitectureSpecification',
      outputSummary: 'Awaiting architecture blueprint',
      details: ['Pre-write AST & manifest validation', 'Writes files via ExecutionInterface'],
    },
    {
      id: 'TESTING',
      order: 4,
      name: 'Automated Testing Agent',
      shortTitle: 'Testing',
      description: 'Runs pytest inside the workspace and parses exit code, passes, and tracebacks.',
      status: 'Pending',
      progressPercent: 0,
      durationSeconds: null,
      tokenUsage: 0,
      inputSummary: 'GeneratedProjectArtifacts',
      outputSummary: 'Awaiting generated source files',
      details: ['Executes allowlisted pytest runner', 'Emits real TestExecutionReport'],
    },
    {
      id: 'DEBUGGING',
      order: 5,
      name: 'Self-Healing Debugging Agent',
      shortTitle: 'Debugging',
      description: 'Diagnoses failing tracebacks and applies backed-up surgical patches (max 3 retries).',
      status: 'Pending',
      progressPercent: 0,
      durationSeconds: null,
      tokenUsage: 0,
      inputSummary: 'Triggered only when Testing fails',
      outputSummary: 'Idle (invoked on test failure)',
      details: ['Creates .patchpilot/backups/ before patching', 'Triggers RETESTING cycle'],
    },
    {
      id: 'DOCUMENTATION',
      order: 6,
      name: 'Technical Documentation Agent',
      shortTitle: 'Documentation',
      description: 'Synthesizes README.md and ProjectDocumentation from verified artifacts & test results.',
      status: 'Pending',
      progressPercent: 0,
      durationSeconds: null,
      tokenUsage: 0,
      inputSummary: 'Verified artifacts + passing TestExecutionReport',
      outputSummary: 'Awaiting passing test verification',
      details: ['Writes workspace README.md', 'Documents actual verified test counts'],
    },
  ];
}

/**
 * Standalone local demonstration implementation.
 * Manipulates in-browser demo state only — does NOT perform any backend API requests.
 */
export const localDemoFactoryService: FactoryApiClientContract = {
  mode: 'demo',

  createLocalProjectDraft(input: ProjectCreationInput): DemoProject {
    const now = new Date().toISOString();
    const shortId = Math.random().toString(36).slice(2, 8);
    const stack = buildTargetStackSlug(input);
    return {
      id: `demo-proj-${shortId}`,
      workflowId: `demo-wf-${shortId}`,
      name: input.name.trim(),
      description: input.description.trim(),
      targetLanguage: input.targetLanguage,
      framework: input.framework,
      database: input.database,
      targetStack: stack,
      additionalRequirements: input.additionalRequirements.trim(),
      workflowState: 'CREATED',
      retryCount: 0,
      maxRetries: Math.min(Math.max(input.maxRetries, 0), 3),
      createdAt: now,
      updatedAt: now,
      isDemoData: true,
      stages: buildInitialStages(input),
      files: [
        {
          relativePath: 'requirements.txt',
          language: 'plaintext',
          sizeBytes: 56,
          lineCount: 4,
          content:
            input.framework === 'fastapi'
              ? 'fastapi>=0.115.0\nuvicorn>=0.30.0\npydantic>=2.7.0\npytest>=8.0.0\n'
              : 'flask>=3.0.0\npytest>=8.0.0\n',
        },
        {
          relativePath: 'main.py',
          language: 'python',
          sizeBytes: 420,
          lineCount: 18,
          content: [
            `"""${input.name.trim()} — Generated Demo Entrypoint (${stack})"""`,
            'from fastapi import FastAPI',
            '',
            `app = FastAPI(title="${input.name.trim()}")`,
            '',
            '@app.get("/health")',
            'def health_check() -> dict:',
            '    return {"status": "ok", "mode": "local_demo_preview"}',
            '',
          ].join('\n'),
        },
        {
          relativePath: 'test_main.py',
          language: 'python',
          sizeBytes: 210,
          lineCount: 8,
          content: [
            'from fastapi.testclient import TestClient',
            'from main import app',
            '',
            'client = TestClient(app)',
            '',
            'def test_health_endpoint():',
            '    response = client.get("/health")',
            '    assert response.status_code == 200',
            '    assert response.json()["status"] == "ok"',
            '',
          ].join('\n'),
        },
      ],
      testReports: [],
      debugReports: [],
      documentation: null,
      logs: [
        {
          id: 1,
          timestamp: now,
          level: 'INFO',
          source: 'demo_simulator',
          eventType: 'workflow.created',
          message: `[DEMO MODE] Local project '${input.name.trim()}' created in browser state.`,
        },
      ],
    };
  },

  advanceDemoStage(project: DemoProject, simulateFailure = false): DemoProject {
    const now = new Date().toISOString();
    const nextStages = project.stages.map((s) => ({ ...s }));
    const nextLogs = [...project.logs];
    const nextTests = [...project.testReports];
    const nextDebugs = [...project.debugReports];
    let nextState: WorkflowState = project.workflowState;
    let nextRetry = project.retryCount;
    let nextDocs = project.documentation;

    const firstPendingIdx = nextStages.findIndex((s) => s.status === 'Pending' || s.status === 'Running');
    if (firstPendingIdx === -1) {
      return project;
    }

    const current = nextStages[firstPendingIdx];
    const nextLogId = (nextLogs[nextLogs.length - 1]?.id ?? 0) + 1;

    if (current.status === 'Pending') {
      current.status = 'Running';
      current.progressPercent = 55;
      current.outputSummary = `Running ${current.shortTitle} simulation...`;
      const stateMap: Record<DemoProject['stages'][number]['id'], WorkflowState> = {
        REQUIREMENTS: 'REQUIREMENTS_ANALYSIS',
        ARCHITECTURE: 'ARCHITECTURE_DESIGN',
        CODING: 'CODE_GENERATION',
        TESTING: project.retryCount > 0 ? 'RETESTING' : 'TESTING',
        DEBUGGING: 'DEBUGGING',
        DOCUMENTATION: 'DOCUMENTATION',
      };
      nextState = stateMap[current.id];
      nextLogs.push({
        id: nextLogId,
        timestamp: now,
        level: 'INFO',
        source: current.id.toLowerCase(),
        eventType: 'agent.started',
        message: `[DEMO] ${current.name} started stage ${nextState}.`,
      });
    } else {
      // Transition Running -> Completed or Simulated Failure
      if (current.id === 'TESTING' && simulateFailure && project.retryCount === 0 && project.maxRetries >= 1) {
        current.status = 'Failed';
        current.progressPercent = 100;
        current.durationSeconds = 0.64;
        current.outputSummary = '1 of 4 tests failed (simulated defect for debug demo)';
        nextRetry = 1;
        nextState = 'DEBUGGING';

        nextTests.push({
          runNumber: 1,
          stage: 'TESTING',
          success: false,
          exitCode: 1,
          totalTests: 4,
          passedTests: 3,
          failedTests: 1,
          durationSeconds: 0.64,
          executedAt: now,
          failures: [
            {
              testName: 'test_create_item_defaults_pending',
              file: 'test_main.py',
              lineNumber: 24,
              failureType: 'AssertionError',
              errorMessage: "assert 'completed' == 'pending'",
              traceback:
                "FAILED test_main.py::test_create_item_defaults_pending - AssertionError: assert 'completed' == 'pending'",
            },
          ],
          rawOutput: '3 passed, 1 failed in 0.64s (Demo Simulation)',
        });

        nextLogs.push({
          id: nextLogId,
          timestamp: now,
          level: 'WARNING',
          source: 'testing_agent',
          eventType: 'testing.completed',
          message: '[DEMO] Test run #1 failed (1 failure). Entering Debugging Cycle 1.',
        });
      } else {
        current.status = 'Completed';
        current.progressPercent = 100;
        current.durationSeconds = current.id === 'CODING' ? 2.4 : 1.15;
        current.tokenUsage = current.id === 'TESTING' ? 0 : 480;

        if (current.id === 'REQUIREMENTS') {
          current.outputSummary = 'Extracted 4 functional requirements, 2 NFRs, and 2 user stories';
        } else if (current.id === 'ARCHITECTURE') {
          current.outputSummary = `Designed ${project.framework} + ${project.database} manifest (${project.files.length} files)`;
        } else if (current.id === 'CODING') {
          current.outputSummary = `Generated ${project.files.length} AST-verified source files`;
        } else if (current.id === 'TESTING') {
          const runNum = nextTests.length + 1;
          current.outputSummary = `All ${project.files.length > 2 ? 4 : 1} tests passed (exit_code=0)`;
          nextTests.push({
            runNumber: runNum,
            stage: runNum > 1 ? 'RETESTING' : 'TESTING',
            success: true,
            exitCode: 0,
            totalTests: 4,
            passedTests: 4,
            failedTests: 0,
            durationSeconds: 0.48,
            executedAt: now,
            failures: [],
            rawOutput: '4 passed in 0.48s (Demo Simulation)',
          });
        } else if (current.id === 'DEBUGGING') {
          current.outputSummary = 'Patched main.py default status and created backup';
          nextDebugs.push({
            iteration: Math.max(1, project.retryCount),
            status: 'PATCH_APPLIED',
            detectedIssue: 'New item created with status="completed" instead of "pending"',
            errorExplanation: 'Default status field in create handler returned completed=True.',
            proposedCorrection: 'Update create handler default to status="pending".',
            changedFile: 'main.py',
            modifiedFiles: ['main.py'],
            beforeCode: 'return {"id": item_id, "status": "completed"}',
            afterCode: 'return {"id": item_id, "status": "pending"}',
            backupPath: '.patchpilot/backups/demo_main.py.bak',
          });
          // Re-open Testing as Pending for retest
          const testingStage = nextStages.find((s) => s.id === 'TESTING');
          if (testingStage) {
            testingStage.status = 'Pending';
            testingStage.progressPercent = 0;
            testingStage.outputSummary = 'Queued for RETESTING after patch';
          }
        } else if (current.id === 'DOCUMENTATION') {
          current.outputSummary = 'Generated README.md and ProjectDocumentation';
          nextState = 'COMPLETED';
          nextDocs = {
            title: project.name,
            overview: project.description,
            architectureSummary: `${project.framework} service with ${project.database} persistence.`,
            installationInstructions: 'pip install -r requirements.txt',
            usageInstructions: 'uvicorn main:app --reload',
            testingInstructions: 'pytest -v',
            knownLimitations: ['Generated in offline Demo Mode preview.'],
            rawMarkdown: `# ${project.name}\n\n${project.description}\n\n## Setup\n\`\`\`bash\npip install -r requirements.txt\n\`\`\`\n\n## Run\n\`\`\`bash\nuvicorn main:app --reload\n\`\`\`\n\n## Test\n\`\`\`bash\npytest -v\n\`\`\`\n`,
          };
        }

        // If debugging stage wasn't triggered, skip Debugging when Testing passes
        if (current.id === 'TESTING' && project.retryCount === 0) {
          const dbg = nextStages.find((s) => s.id === 'DEBUGGING');
          if (dbg && dbg.status === 'Pending') {
            dbg.status = 'Skipped';
            dbg.outputSummary = 'Skipped (all tests passed on first run)';
          }
        }

        nextLogs.push({
          id: nextLogId,
          timestamp: now,
          level: 'INFO',
          source: current.id.toLowerCase(),
          eventType: current.id === 'DOCUMENTATION' ? 'workflow.completed' : 'agent.completed',
          message: `[DEMO] ${current.name} completed (${current.outputSummary}).`,
        });
      }
    }

    return {
      ...project,
      workflowState: nextState,
      retryCount: nextRetry,
      updatedAt: now,
      stages: nextStages,
      testReports: nextTests,
      debugReports: nextDebugs,
      documentation: nextDocs,
      logs: nextLogs,
    };
  },

  resetDemoWorkflow(project: DemoProject): DemoProject {
    const now = new Date().toISOString();
    return {
      ...project,
      workflowState: 'CREATED',
      retryCount: 0,
      updatedAt: now,
      stages: project.stages.map((s) => ({
        ...s,
        status: 'Pending',
        progressPercent: 0,
        durationSeconds: null,
        tokenUsage: 0,
        outputSummary: 'Reset — awaiting demo execution',
      })),
      testReports: [],
      debugReports: [],
      documentation: null,
      logs: [
        {
          id: 1,
          timestamp: now,
          level: 'INFO',
          source: 'demo_simulator',
          eventType: 'workflow.created',
          message: `[DEMO] Workflow reset to CREATED for '${project.name}'.`,
        },
      ],
    };
  },
};
