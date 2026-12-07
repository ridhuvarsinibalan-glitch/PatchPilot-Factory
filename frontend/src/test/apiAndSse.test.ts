import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  ApiError,
  assertSafeWorkspacePath,
  FactoryApiClient,
  getApiBaseUrl,
  setApiBaseUrl,
} from '../services/apiClient';
import { subscribeWorkflowEvents } from '../services/sseClient';

describe('FactoryApiClient', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  it('supports configurable base URL persistence', () => {
    expect(getApiBaseUrl()).toBe('http://127.0.0.1:8000');
    setApiBaseUrl('http://127.0.0.1:9001/');
    expect(getApiBaseUrl()).toBe('http://127.0.0.1:9001');
  });

  it('creates and starts a workflow via POST /api/workflows and /start', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: 'wf-123',
            project_id: 'proj-123',
            current_state: 'CREATED',
            status: 'CREATED',
            retry_count: 0,
            max_retries: 3,
            error_message: null,
            started_at: null,
            completed_at: null,
            created_at: '2026-12-07T10:00:00Z',
            updated_at: '2026-12-07T10:00:00Z',
          }),
          { status: 201 }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            workflow_id: 'wf-123',
            project_id: 'proj-123',
            status: 'CREATED',
            current_state: 'CREATED',
            accepted: true,
            message: 'Workflow execution scheduled.',
          }),
          { status: 202 }
        )
      );

    vi.stubGlobal('fetch', fetchMock);
    const client = new FactoryApiClient('http://127.0.0.1:8000');
    const result = await client.createAndStartWorkflow({
      name: 'Task App',
      prompt: 'Build a FastAPI task manager with SQLite.',
      target_stack: 'fastapi_sqlite',
      max_retries: 3,
    });

    expect(result.workflow.id).toBe('wf-123');
    expect(result.start.accepted).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[0][0]).toBe('http://127.0.0.1:8000/api/workflows');
    expect(fetchMock.mock.calls[1][0]).toBe('http://127.0.0.1:8000/api/workflows/wf-123/start');
  });

  it('parses HTTP 422 validation errors and handles timeouts', async () => {
    const fetch422 = vi.fn().mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: 'VALIDATION_ERROR',
          detail: 'Request validation failed.',
          errors: [{ field: 'body.prompt', message: 'too short', type: 'value_error' }],
        }),
        { status: 422 }
      )
    );
    vi.stubGlobal('fetch', fetch422);

    const client = new FactoryApiClient('http://127.0.0.1:8000');
    await expect(client.createWorkflow({ prompt: 'short' })).rejects.toMatchObject({
      status: 422,
      errorCode: 'VALIDATION_ERROR',
    });

    const timeoutMock = vi
      .fn()
      .mockRejectedValueOnce(new DOMException('The operation was aborted.', 'AbortError'));
    vi.stubGlobal('fetch', timeoutMock);
    await expect(client.checkHealth()).rejects.toMatchObject({
      status: 408,
      errorCode: 'REQUEST_TIMEOUT',
    });
  });

  it('blocks path traversal before issuing workspace file reads', async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal('fetch', fetchSpy);
    const client = new FactoryApiClient('http://127.0.0.1:8000');

    expect(() => assertSafeWorkspacePath('../../.env')).toThrow(ApiError);
    expect(() => assertSafeWorkspacePath('C:\\Windows\\win.ini')).toThrow(ApiError);
    await expect(client.readProjectFile('proj-1', '../secret.txt')).rejects.toMatchObject({
      status: 403,
      errorCode: 'WORKSPACE_SECURITY_ERROR',
    });
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});

describe('subscribeWorkflowEvents (SSE client)', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.restoreAllMocks();
  });

  it('receives named SSE events, deduplicates IDs, reconnects, and closes on terminal/unmount', () => {
    class MockEventSource {
      static instances: MockEventSource[] = [];
      readonly url: string;
      onopen: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onmessage: ((evt: MessageEvent) => void) | null = null;
      closed = false;
      private listeners = new Map<string, Array<(evt: MessageEvent) => void>>();

      constructor(url: string) {
        this.url = url;
        MockEventSource.instances.push(this);
      }

      addEventListener(type: string, cb: (evt: MessageEvent) => void) {
        const list = this.listeners.get(type) ?? [];
        list.push(cb);
        this.listeners.set(type, list);
      }

      emit(type: string, id: number, payload: Record<string, unknown>) {
        const eventObj = {
          type,
          lastEventId: String(id),
          data: JSON.stringify({ id, ...payload }),
        } as MessageEvent;
        for (const cb of this.listeners.get(type) ?? []) {
          cb(eventObj);
        }
      }

      close() {
        this.closed = true;
      }
    }

    vi.stubGlobal('EventSource', MockEventSource);
    const received: number[] = [];
    const states: string[] = [];
    const onTerminal = vi.fn();

    const sub = subscribeWorkflowEvents('wf-sse-1', {
      baseUrl: 'http://127.0.0.1:8000',
      onEvent: (evt) => received.push(evt.id),
      onStateChange: (st) => states.push(st),
      onTerminal,
    });

    const first = MockEventSource.instances[0];
    expect(first.url).toBe('http://127.0.0.1:8000/api/workflows/wf-sse-1/events/stream?after_id=0');
    first.onopen?.();
    first.emit('agent.started', 10, {
      event_uuid: 'u10',
      project_id: 'p1',
      workflow_id: 'wf-sse-1',
      event_type: 'agent_started',
      sse_event: 'agent.started',
      level: 'INFO',
      source: 'requirements_agent',
      message: 'Started',
      payload: null,
      created_at: '2026-12-07T10:00:00Z',
    });
    // Duplicate event ID 10 must be ignored
    first.emit('agent.started', 10, {
      event_uuid: 'u10',
      project_id: 'p1',
      workflow_id: 'wf-sse-1',
      event_type: 'agent_started',
      sse_event: 'agent.started',
      level: 'INFO',
      source: 'requirements_agent',
      message: 'Duplicate',
      payload: null,
      created_at: '2026-12-07T10:00:00Z',
    });
    expect(received).toEqual([10]);

    // Simulate transient disconnect -> reconnect uses after_id=10
    first.onerror?.();
    vi.advanceTimersByTime(1000);
    expect(MockEventSource.instances.length).toBe(2);
    const second = MockEventSource.instances[1];
    expect(second.url).toBe('http://127.0.0.1:8000/api/workflows/wf-sse-1/events/stream?after_id=10');

    // Terminal event closes stream cleanly
    second.emit('workflow.completed', 11, {
      event_uuid: 'u11',
      project_id: 'p1',
      workflow_id: 'wf-sse-1',
      event_type: 'workflow_completed',
      sse_event: 'workflow.completed',
      level: 'INFO',
      source: 'orchestrator',
      message: 'Done',
      payload: null,
      created_at: '2026-12-07T10:01:00Z',
    });

    expect(received).toEqual([10, 11]);
    expect(onTerminal).toHaveBeenCalledTimes(1);
    expect(second.closed).toBe(true);
    expect(states).toContain('closed');
    sub.close();
    vi.useRealTimers();
  });
});
