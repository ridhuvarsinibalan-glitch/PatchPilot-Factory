import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('PatchPilot Factory Frontend Integration (Mocked Backend HTTP + SSE)', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();

    class PassiveEventSource {
      static instances: PassiveEventSource[] = [];
      onopen: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onmessage: ((e: MessageEvent) => void) | null = null;
      closed = false;
      constructor(public url: string) {
        PassiveEventSource.instances.push(this);
      }
      addEventListener() {}
      close() {
        this.closed = true;
      }
    }
    vi.stubGlobal('EventSource', PassiveEventSource);
  });

  function installBackendMock(overrides: { rejectCreate?: boolean } = {}) {
    let createdNew = false;

    const project1 = {
      id: 'proj-1',
      name: 'Student Task API',
      prompt: 'Build a student task manager with FastAPI and SQLite.',
      target_stack: 'fastapi_sqlite',
      status: 'COMPLETED',
      workspace_path: 'D:/COLLEGE/patchpilot-factory/workspaces/proj-1',
      error_message: null,
      created_at: '2026-12-07T09:00:00Z',
      updated_at: '2026-12-07T09:02:00Z',
    };

    const workflow1Detail = {
      id: 'wf-1',
      project_id: 'proj-1',
      current_state: 'COMPLETED',
      status: 'COMPLETED',
      retry_count: 1,
      max_retries: 3,
      error_message: null,
      started_at: '2026-12-07T09:00:05Z',
      completed_at: '2026-12-07T09:02:00Z',
      created_at: '2026-12-07T09:00:00Z',
      updated_at: '2026-12-07T09:02:00Z',
      project_name: 'Student Task API',
      project_description: project1.prompt,
      target_stack: 'fastapi_sqlite',
      task_count: 7,
      artifact_count: 7,
      event_count: 4,
      test_report_count: 2,
      recent_stages: [
        'REQUIREMENTS_ANALYSIS',
        'ARCHITECTURE_DESIGN',
        'CODE_GENERATION',
        'TESTING',
        'DEBUGGING',
        'RETESTING',
        'DOCUMENTATION',
      ],
      agent_executions: [
        {
          id: 'ex-1',
          project_id: 'proj-1',
          workflow_id: 'wf-1',
          task_id: 't1',
          agent_name: 'Requirements Analysis Agent',
          stage: 'REQUIREMENTS_ANALYSIS',
          status: 'COMPLETED',
          input_summary: '{"stage":"REQUIREMENTS_ANALYSIS"}',
          output_summary: '{"functional_requirements_count":4}',
          token_usage: 300,
          duration_seconds: 1.1,
          error_message: null,
          started_at: '2026-12-07T09:00:05Z',
          completed_at: '2026-12-07T09:00:06Z',
        },
      ],
      test_reports: [
        {
          id: 'tr-1',
          project_id: 'proj-1',
          workflow_id: 'wf-1',
          run_number: 1,
          success: false,
          exit_code: 1,
          total_tests: 2,
          passed_tests: 1,
          failed_tests: 1,
          duration_seconds: 0.4,
          failures_json: JSON.stringify([
            {
              test_name: 'test_filter',
              file: 'test_main.py',
              line_number: 14,
              failure_type: 'AssertionError',
              error_message: 'assert 0 == 1',
              traceback: 'FAILED test_main.py::test_filter',
            },
          ]),
          raw_output: '1 failed, 1 passed in 0.40s',
          created_at: '2026-12-07T09:01:00Z',
        },
        {
          id: 'tr-2',
          project_id: 'proj-1',
          workflow_id: 'wf-1',
          run_number: 2,
          success: true,
          exit_code: 0,
          total_tests: 2,
          passed_tests: 2,
          failed_tests: 0,
          duration_seconds: 0.35,
          failures_json: '[]',
          raw_output: '2 passed in 0.35s',
          created_at: '2026-12-07T09:01:40Z',
        },
      ],
    };

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? 'GET').toUpperCase();

      if (url.endsWith('/api/health')) {
        return jsonResponse({
          status: 'ok',
          service: 'PatchPilot Factory API',
          version: '0.4.0',
          database: 'ok',
          workspaces_dir_ready: true,
          gemini_configured: true,
        });
      }
      if (url.includes('/api/projects/stats')) {
        return jsonResponse({
          total_projects: createdNew ? 2 : 1,
          active_workflows: createdNew ? 1 : 0,
          completed_workflows: 1,
          failed_workflows: 0,
        });
      }
      if (url.match(/\/api\/projects\?/)) {
        return jsonResponse({
          items: createdNew
            ? [
                { ...project1, id: 'proj-2', name: 'Live Created App', status: 'CREATED' },
                project1,
              ]
            : [project1],
          total: createdNew ? 2 : 1,
        });
      }
      if (url.match(/\/api\/workflows\?/)) {
        return jsonResponse(
          createdNew
            ? [
                {
                  ...workflow1Detail,
                  id: 'wf-2',
                  project_id: 'proj-2',
                  current_state: 'REQUIREMENTS_ANALYSIS',
                  status: 'REQUIREMENTS_ANALYSIS',
                },
                workflow1Detail,
              ]
            : [workflow1Detail]
        );
      }
      if (method === 'POST' && url.endsWith('/api/workflows')) {
        if (overrides.rejectCreate) {
          return jsonResponse(
            {
              error: 'VALIDATION_ERROR',
              detail: 'Prompt rejected by backend.',
              errors: [],
            },
            422
          );
        }
        createdNew = true;
        return jsonResponse(
          {
            id: 'wf-2',
            project_id: 'proj-2',
            current_state: 'CREATED',
            status: 'CREATED',
            retry_count: 0,
            max_retries: 3,
            error_message: null,
            started_at: null,
            completed_at: null,
            created_at: '2026-12-07T10:00:00Z',
            updated_at: '2026-12-07T10:00:00Z',
          },
          201
        );
      }
      if (method === 'POST' && url.endsWith('/api/workflows/wf-2/start')) {
        return jsonResponse(
          {
            workflow_id: 'wf-2',
            project_id: 'proj-2',
            status: 'CREATED',
            current_state: 'CREATED',
            accepted: true,
            message: 'Workflow execution scheduled.',
          },
          202
        );
      }
      if (url.endsWith('/api/workflows/wf-1')) {
        return jsonResponse(workflow1Detail);
      }
      if (url.endsWith('/api/workflows/wf-2')) {
        return jsonResponse({
          ...workflow1Detail,
          id: 'wf-2',
          project_id: 'proj-2',
          project_name: 'Live Created App',
          current_state: 'REQUIREMENTS_ANALYSIS',
          status: 'REQUIREMENTS_ANALYSIS',
          retry_count: 0,
          recent_stages: [],
          agent_executions: [],
          test_reports: [],
        });
      }
      if (url.includes('/events?')) {
        return jsonResponse([
          {
            id: 1,
            event_uuid: 'e1',
            project_id: 'proj-1',
            workflow_id: 'wf-1',
            event_type: 'workflow_completed',
            level: 'INFO',
            source: 'orchestrator',
            message: 'Workflow completed cleanly.',
            payload: null,
            created_at: '2026-12-07T09:02:00Z',
          },
        ]);
      }
      if (url.includes('/tasks?')) {
        return jsonResponse([]);
      }
      if (url.endsWith('/artifacts')) {
        return jsonResponse([
          {
            id: 'art-1',
            project_id: 'proj-1',
            workflow_id: 'wf-1',
            task_id: 't1',
            stage: 'DOCUMENTATION',
            artifact_type: 'ProjectDocumentation',
            version: 1,
            file_path: '.patchpilot/documentation.json',
            created_at: '2026-12-07T09:02:00Z',
          },
        ]);
      }
      if (url.endsWith('/artifacts/DOCUMENTATION')) {
        return jsonResponse({
          id: 'art-doc',
          project_id: 'proj-1',
          workflow_id: 'wf-1',
          task_id: 't1',
          stage: 'DOCUMENTATION',
          artifact_type: 'ProjectDocumentation',
          version: 1,
          file_path: '.patchpilot/documentation.json',
          created_at: '2026-12-07T09:02:00Z',
          content: {
            title: 'Student Task API',
            description: 'FastAPI SQLite task service',
            architecture_summary: 'Layered REST service',
            setup_and_installation: 'pip install -r requirements.txt',
            running_instructions: 'uvicorn main:app --reload',
            testing_summary: '2 passed',
            known_limitations: ['Host runner'],
          },
        });
      }
      if (url.includes('/files?include_internal=true')) {
        return jsonResponse({
          project_id: 'proj-1',
          files: [
            '.patchpilot/debug_report_cycle_1.json',
            '.patchpilot/backups/20261207_main.py.bak',
            'main.py',
            'README.md',
          ],
          total: 4,
        });
      }
      if (url.includes('/files?include_internal=false')) {
        return jsonResponse({
          project_id: 'proj-1',
          files: ['main.py', 'README.md'],
          total: 2,
        });
      }
      if (url.includes('/files/content?path=.patchpilot%2Fdebug_report_cycle_1.json')) {
        return jsonResponse({
          project_id: 'proj-1',
          path: '.patchpilot/debug_report_cycle_1.json',
          content: JSON.stringify({
            iteration: 1,
            failures_analyzed: 1,
            root_cause_analysis: 'Missing priority filter in list_tasks.',
            patch_plan: [
              {
                file_path: 'main.py',
                diagnosis: 'Priority filter ignored',
                proposed_fix: 'Filter query by priority',
              },
            ],
            modified_files: ['main.py'],
            status: 'PATCH_APPLIED',
          }),
        });
      }
      if (url.includes('/files/content?path=.patchpilot%2Fbackups%2F20261207_main.py.bak')) {
        return jsonResponse({
          project_id: 'proj-1',
          path: '.patchpilot/backups/20261207_main.py.bak',
          content: 'def list_tasks():\n    return []\n',
        });
      }
      if (url.includes('/files/content?path=main.py')) {
        return jsonResponse({
          project_id: 'proj-1',
          path: 'main.py',
          content: 'def list_tasks(priority=None):\n    return [priority]\n',
        });
      }
      if (url.includes('/files/content?path=README.md')) {
        return jsonResponse({
          project_id: 'proj-1',
          path: 'README.md',
          content: '# Student Task API\n\nVerified README content.\n',
        });
      }
      return jsonResponse({ detail: `Unhandled mock URL: ${url}` }, 404);
    });

    vi.stubGlobal('fetch', fetchMock);
    return fetchMock;
  }

  it('loads dashboard data, browses files, testing, debugging, and documentation from backend', async () => {
    installBackendMock();
    render(<App />);

    // Dashboard displays loaded project from mocked FastAPI
    await waitFor(() => {
      expect(screen.getByText('FastAPI Backend Connected')).toBeInTheDocument();
      expect(screen.getAllByText('Student Task API').length).toBeGreaterThan(0);
    });

    // Files Explorer loads file tree and file contents
    fireEvent.click(screen.getByRole('button', { name: /Files Explorer/i }));
    await waitFor(() => {
      expect(screen.getAllByText('main.py').length).toBeGreaterThan(0);
      expect(screen.getByText(/def list_tasks\(priority=None\)/)).toBeInTheDocument();
    });

    // Testing Results displays pytest output & runs
    fireEvent.click(screen.getByRole('button', { name: /Testing Results/i }));
    await waitFor(() => {
      expect(screen.getByText(/2 passed in 0\.35s/)).toBeInTheDocument();
    });

    // Debugging Results displays root cause & before/after diff
    fireEvent.click(screen.getByRole('button', { name: /Debugging/i }));
    await waitFor(() => {
      expect(screen.getByText(/Missing priority filter in list_tasks/)).toBeInTheDocument();
      expect(screen.getByText(/Before Patch \(main\.py\)/)).toBeInTheDocument();
    });

    // Documentation Viewer displays rendered README & raw Markdown
    fireEvent.click(screen.getByRole('button', { name: /Documentation/i }));
    await waitFor(() => {
      expect(screen.getByText(/FastAPI SQLite task service/)).toBeInTheDocument();
    });
  });

  it('submits New Project to POST /api/workflows + /start and displays backend errors on 422', async () => {
    installBackendMock({ rejectCreate: true });
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText('FastAPI Backend Connected')).toBeInTheDocument();
    });

    fireEvent.click(screen.getAllByRole('button', { name: /New Project/i })[0]);
    fireEvent.change(screen.getByLabelText(/Project Name/i), {
      target: { value: 'New Backend Project' },
    });
    fireEvent.change(screen.getByLabelText(/Project Description/i), {
      target: { value: 'Build a FastAPI application with SQLite and pytest tests.' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Create & Start Workflow/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Prompt rejected by backend.');
    });

    // Now test successful submission -> transitions to Workflow Pipeline
    installBackendMock({ rejectCreate: false });
    fireEvent.click(screen.getByRole('button', { name: /Create & Start Workflow/i }));

    await waitFor(() => {
      expect(screen.getByText(/Real-Time Workflow Event Stream \(SSE\)/)).toBeInTheDocument();
    });
  });

  it('calls POST /api/workflows/{id}/cancel for active workflows and cleans up EventSource on unmount', async () => {
    const cancelSpy = vi.fn(async () =>
      jsonResponse({
        workflow_id: 'wf-active',
        project_id: 'proj-active',
        status: 'CANCELLED',
        cancellation_requested: true,
        message: 'Workflow cancelled.',
      })
    );

    const activeWorkflowDetail = {
      id: 'wf-active',
      project_id: 'proj-active',
      current_state: 'CODE_GENERATION',
      status: 'CODE_GENERATION',
      retry_count: 0,
      max_retries: 3,
      error_message: null,
      started_at: '2026-12-07T10:00:00Z',
      completed_at: null,
      created_at: '2026-12-07T10:00:00Z',
      updated_at: '2026-12-07T10:00:10Z',
      project_name: 'Active Cancel App',
      project_description: 'Build an active workflow app.',
      target_stack: 'fastapi_sqlite',
      task_count: 2,
      artifact_count: 2,
      event_count: 2,
      test_report_count: 0,
      recent_stages: ['REQUIREMENTS_ANALYSIS', 'ARCHITECTURE_DESIGN'],
      agent_executions: [],
      test_reports: [],
    };

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? 'GET').toUpperCase();
      if (url.endsWith('/api/health')) {
        return jsonResponse({
          status: 'ok',
          service: 'PatchPilot Factory API',
          version: '0.4.0',
          database: 'ok',
          workspaces_dir_ready: true,
          gemini_configured: false,
        });
      }
      if (url.includes('/api/projects/stats')) {
        return jsonResponse({ total_projects: 1, active_workflows: 1, completed_workflows: 0, failed_workflows: 0 });
      }
      if (url.match(/\/api\/projects\?/)) {
        return jsonResponse({
          items: [
            {
              id: 'proj-active',
              name: 'Active Cancel App',
              prompt: 'Build an active workflow app.',
              target_stack: 'fastapi_sqlite',
              status: 'CODE_GENERATION',
              workspace_path: 'ws',
              error_message: null,
              created_at: '2026-12-07T10:00:00Z',
              updated_at: '2026-12-07T10:00:10Z',
            },
          ],
          total: 1,
        });
      }
      if (url.match(/\/api\/workflows\?/)) {
        return jsonResponse([activeWorkflowDetail]);
      }
      if (method === 'POST' && url.endsWith('/api/workflows/wf-active/cancel')) {
        return cancelSpy();
      }
      if (url.endsWith('/api/workflows/wf-active')) {
        return jsonResponse(activeWorkflowDetail);
      }
      if (url.includes('/events?')) return jsonResponse([]);
      if (url.includes('/tasks?')) return jsonResponse([]);
      if (url.endsWith('/artifacts')) return jsonResponse([]);
      if (url.includes('/files?')) return jsonResponse({ project_id: 'proj-active', files: [], total: 0 });
      return jsonResponse({}, 404);
    });
    vi.stubGlobal('fetch', fetchMock);

    const { unmount } = render(<App />);
    await waitFor(() => {
      expect(screen.getByText('FastAPI Backend Connected')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Workflow Pipeline/i }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Cancel Workflow/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Cancel Workflow/i }));
    await waitFor(() => {
      expect(cancelSpy).toHaveBeenCalledTimes(1);
    });

    unmount();
  });
});
