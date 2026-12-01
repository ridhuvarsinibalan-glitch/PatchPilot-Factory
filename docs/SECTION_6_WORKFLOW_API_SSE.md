# PatchPilot Factory — Section 6: Workflow API, Asynchronous Execution & Real-Time SSE

> **Document:** `docs/SECTION_6_WORKFLOW_API_SSE.md`  
> **Section:** Section 6 — Workflow API, Asynchronous Execution & Real-Time SSE Integration  
> **Target Project:** `D:\COLLEGE\patchpilot-factory`  
> **Reference Project:** `D:\COLLEGE\patchpilot` (Read-Only)  
> **Date:** 2026-12-01  
> **Status:** IMPLEMENTED & VERIFIED  

---

## 1. API & Real-Time Architecture Overview

Section 6 exposes Section 5's `WorkflowOrchestrator` through non-blocking FastAPI REST endpoints and W3C Server-Sent Events (SSE) while keeping database persistence as the authoritative source of truth.

```mermaid
sequenceDiagram
    autonumber
    actor Client as External Client / Browser
    participant API as FastAPI Workflow API
    participant Mgr as WorkflowExecutionManager
    participant Thread as Worker Thread (asyncio.to_thread)
    participant Orch as WorkflowOrchestrator
    participant DB as SQLite (events + workflows)
    participant Bus as WorkflowEventBus

    Client->>API: POST /api/workflows (prompt or project_id)
    API->>DB: Create Project + Workspace + Workflow (CREATED) + workflow_created event
    API-->>Client: 201 Created {workflow_id, status: CREATED}

    Client->>API: POST /api/workflows/{id}/start
    API->>Mgr: start_workflow(id)
    Mgr-->>API: 202 Accepted (scheduled)
    Mgr->>Thread: asyncio.create_task -> asyncio.to_thread(worker)

    Client->>API: GET /api/workflows/{id}/events/stream (Last-Event-ID optional)
    API->>Bus: subscribe(workflow_id)
    API->>DB: Replay missed events (id > Last-Event-ID)
    API-->>Client: SSE frames (id, event, data)

    loop Each SDLC Stage & Debug Cycle
        Thread->>Orch: Execute stage
        Orch->>DB: Commit Event (monotonic id)
        DB->>Bus: publish(workflow_id, sanitized_event)
        Bus-->>API: call_soon_threadsafe -> asyncio.Queue
        API-->>Client: id: N\nevent: agent.completed\ndata: {...}\n\n
    end

    Orch->>DB: Commit terminal Event (workflow.completed / failed / cancelled)
    API-->>Client: Deliver final SSE event & close stream cleanly
```

---

## 2. Endpoint Specifications

| Method | Path | Response Code | Purpose |
|---|---|---|---|
| `POST` | `/api/workflows` | `201 Created` | Create a workflow from a new project prompt (initializes Project + `workspaces/{project_id}/` + Workflow `CREATED`) or for an existing `project_id`. Rejects invalid prompts with `422`. |
| `POST` | `/api/projects/{project_id}/workflows` | `201 Created` | Create a workflow bound strictly to an existing project (`404` if missing). |
| `POST` | `/api/workflows/{workflow_id}/start` | `202 Accepted` | Schedule non-blocking background execution via `WorkflowExecutionManager`. Rejects duplicate starts or terminal/active states with `409 Conflict`. |
| `GET` | `/api/workflows/{workflow_id}` | `200 OK` | Return full workflow status, stage, project name & description, retry info, error info, child counts, `agent_executions`, and `test_reports`. |
| `POST` | `/api/workflows/{workflow_id}/cancel` | `200 OK` | Request cooperative cancellation. Immediately transitions `CREATED` workflows to `CANCELLED`; sets `cancel_event` for running workers. Rejects terminal workflows (`409`). |
| `GET` | `/api/workflows/{workflow_id}/events` | `200 OK` | Return chronological persisted events (`after_id`, `limit` cursor pagination), OR stream SSE automatically when `Accept: text/event-stream` is supplied. |
| `GET` | `/api/workflows/{workflow_id}/events/stream` | `200 OK` | Dedicated `text/event-stream` SSE endpoint supporting `Last-Event-ID` header / `after_id` cursor replay and periodic `: heartbeat` comments. |
| `GET` | `/api/workflows/{workflow_id}/stream` | `200 OK` | Alias route for dedicated SSE streaming. |

### Request & Response Examples

#### Create Workflow (`POST /api/workflows`)
```json
{
  "name": "Student Task App",
  "prompt": "Build a student task manager with deadlines and priority filtering.",
  "target_stack": "fastapi_sqlite",
  "max_retries": 3
}
```
Response (`201 Created`):
```json
{
  "id": "e1b8...",
  "project_id": "a49d...",
  "current_state": "CREATED",
  "status": "CREATED",
  "retry_count": 0,
  "max_retries": 3,
  "created_at": "2026-12-01T15:10:00Z",
  "updated_at": "2026-12-01T15:10:00Z"
}
```

#### Start Workflow (`POST /api/workflows/{workflow_id}/start`)
Response (`202 Accepted`):
```json
{
  "workflow_id": "e1b8...",
  "project_id": "a49d...",
  "status": "CREATED",
  "current_state": "CREATED",
  "accepted": true,
  "message": "Workflow execution scheduled."
}
```

---

## 3. Asynchronous Execution Manager (`backend/app/services/execution_manager.py`)

`WorkflowExecutionManager` cleanly separates HTTP API handlers from multi-agent workflow execution:
1. **Non-Blocking Offloading:** `start_workflow()` validates DB state under a thread lock, registers an `ActiveWorkflowHandle`, and schedules `asyncio.create_task(self._run_in_background(handle))` which invokes `asyncio.to_thread(self._execute_sync_worker, handle)`.
2. **Thread-Safe SQLite Sessions:** Each background worker opens and closes its own dedicated SQLAlchemy `Session` via `session_factory` so concurrent workflows never share mutable session state.
3. **Production LLM Default:** Uses `GeminiLLMProvider` by default in production (`backend/app/api/deps.py`); offline tests inject `MockLLMProvider`.
4. **Duplicate & Race Protection:** `_lock` + `_active_runs` ensures two concurrent `POST /start` requests cannot launch the same workflow (`409 Conflict`).
5. **Unhandled Exception Guard:** Any unexpected worker error rolls back the failed transaction and commits `WorkflowState.FAILED` plus a `workflow_failed` event.
6. **Graceful Shutdown:** FastAPI's `lifespan` hook awaits `execution_manager.shutdown(timeout=5.0)` to signal `cancel_event` across active tasks before exit.

---

## 4. SSE Streaming, Reconnection & Event Persistence

### Persist-First Ordering & Replay (`backend/app/services/event_bus.py`, `backend/app/database/repository.py`)
1. `EventRepository.create_event()` inserts and commits the `Event` row in SQLite first (generating a monotonic integer primary key `id`).
2. Only **after** commit does it call `WorkflowEventBus.publish(workflow_id, payload)` which dispatches safely across threads via `loop.call_soon_threadsafe(queue.put_nowait, ...)`.
3. SSE clients subscribe to `WorkflowEventBus` **before** querying missed rows (`Event.id > last_seen_id`), track `last_seen_id`, and skip any duplicate queued events whose `id <= last_seen_id`.

### SSE Event Taxonomy
Internal DB event types map cleanly to canonical Section 6 dotted SSE `event:` headers:
- `workflow.created`, `workflow.started`, `workflow.stage_changed`, `workflow.completed`, `workflow.failed`, `workflow.cancelled`
- `agent.started`, `agent.progress`, `agent.completed`, `agent.failed`
- `testing.started`, `testing.completed`
- `debugging.started`, `debugging.completed`

### Security & Secret Sanitization
`sanitize_value()` redacts API key patterns (`AIza...`) and sensitive field names (`api_key`, `gemini_api_key`, `token`, `secret`, `password`, `authorization`) before events leave REST or SSE endpoints.

---

## 5. Testing Evidence & Actual Results

Command executed from `D:\COLLEGE\patchpilot-factory\backend`:
```powershell
& 'D:\DELL UZER\Program Files\python\python.exe' -m pytest -p no:cacheprovider -v
```
**Actual Output:** **`34 passed, 1 warning in 39.34s`** (0 failed, 0 skipped, 0 errors; the single warning is Starlette's upstream `anyio.abc.BlockingPortal` deprecation notice).
- **New Section 6 Tests (`tests/test_workflow_api_sse.py`, 6 passed):**
  - `test_workflow_api_create_retrieve_cancel_and_validation`
  - `test_execution_manager_async_concurrent_duplicate_and_crash_handling`
  - `test_api_end_to_end_live_sse_replay_last_event_id_and_secrets`
  - `test_sse_heartbeat_disconnect_and_repair_loop_integration` (direct unbuffered ASGI SSE verification)
  - `test_api_cancellation_during_execution_and_failure_flow`
  - `test_format_sse_frame_sanitizes_sensitive_keys`
- **All Existing Section 4 & Section 5 Tests Preserved & Passing (28 passed).**

---

## 6. Known Limitations
1. **In-Memory Task Registry Across Restarts:** Because `WorkflowExecutionManager` tracks active background threads in process memory (`_active_runs`), a hard server crash or restart interrupts active threads without automatic resumption. However, all SQLite workflow, task, artifact, and event records up to the interruption remain intact for inspection.
2. **Offline Mock Provider in CI Suite:** Section 6 automated tests use deterministic `MockLLMProvider` paired with real SQLite transactions, real FastAPI ASGI routing, and real local `pytest` subprocesses on generated workspaces. Live Gemini verification over `/api/workflows/{id}/start` requires setting `GEMINI_API_KEY` in `.env` and was not invoked in the offline test run.
3. **Approval Pause/Resume Endpoints:** `ApprovalRecord` persistence exists in SQLite, while interactive `/api/approvals/{id}/approve|reject` endpoints and frontend dashboard integration belong to subsequent sections.
