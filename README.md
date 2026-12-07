# PatchPilot Factory

An AI-powered **Agentic Software Factory** where six specialized agents collaborate across the Software Development Life Cycle (SDLC) — from requirements analysis and system architecture to code generation, automated testing, self-healing debugging, and technical documentation.

---

## Integration & Verification Status (Milestone 7)

| Component | Status | Notes |
|---|---|---|
| **FastAPI Backend & 11-State Orchestrator** | **COMPLETE AND VERIFIED (Offline)** | REST + SSE endpoints, SQLite WAL/FK persistence, startup recovery, RBAC, and bounded retries verified via automated `pytest` tests. |
| **Frontend React + Vite IDE (`frontend/`)** | **COMPLETE AND VERIFIED (Mocked HTTP/SSE)** | Integrated with FastAPI via `apiClient.ts` and `sseClient.ts` (`EventSource`), verified with Vitest (`npm test`), TypeScript (`npm run lint`), and `vite build`. |
| **Live Gemini Multi-Agent Execution** | **IMPLEMENTED BUT NOT VERIFIED** | `GeminiLLMProvider` is wired into `WorkflowExecutionManager`; live end-to-end verification requires configuring `GEMINI_API_KEY` in local `.env`. |
| **Interactive Approval Gate Endpoints** | **NOT IMPLEMENTED** | `ApprovalRecord` persistence and SHA-256 checksums exist in SQLite/repositories, while `/api/approvals/*` REST endpoints and expiration handling are not yet exposed. |

---

## Problem Statement

Traditional LLM chat interfaces output fragmented code snippets without verifying file structure, syntax, runtime behavior, or documentation consistency. Developers must manually assemble files, run tests, copy tracebacks back into prompts, and maintain documentation.

**PatchPilot Factory** replaces ad-hoc prompting with a deterministic, state-machine-governed multi-agent pipeline:
- Converts a natural-language specification into strongly typed Pydantic v2 handoff contracts.
- Generates files inside an isolated project workspace (`workspaces/{project_id}/`).
- Executes real `pytest` subprocesses (zero fabricated test results).
- Enters a bounded self-healing debug-retest loop (hard-capped at **3** retry cycles) with automatic `.patchpilot/backups/` preservation.
- Streams real-time lifecycle events over Server-Sent Events (SSE) to the React dashboard.
- Produces verified `README.md` documentation reflecting actual workspace files and test outcomes.

---

## Six-Agent Architecture & Data Flow

| Agent | Role | Input | Output Contract | Permissions |
|---|---|---|---|---|
| **1. Requirements Agent** | `REQUIREMENTS` | User prompt, target stack | `RequirementsSpecification` | Pure reasoning (no filesystem/shell) |
| **2. Architecture Agent** | `ARCHITECTURE` | `RequirementsSpecification` | `ArchitectureSpecification` | Pure reasoning (no filesystem/shell) |
| **3. Coding Agent** | `CODING` | Requirements + Architecture specs | `GeneratedProjectArtifacts` | Workspace R/W (`ExecutionInterface`), pre-write AST & manifest validation |
| **4. Testing Agent** | `TESTING` | `GeneratedProjectArtifacts` | `TestExecutionReport` | Workspace R/W (test files only), allowlisted `pytest`/`unittest` |
| **5. Debugging Agent** | `DEBUGGING` | Failing `TestExecutionReport`, retry cycle (1–3) | `DebuggingReport` | Workspace R/W with mandatory `.patchpilot/backups/` |
| **6. Documentation Agent** | `DOCUMENTATION` | All verified artifacts + `TestExecutionReport` | `ProjectDocumentation` + `README.md` | Write restricted to `README.md` and `docs/*` |

```mermaid
flowchart TD
    UI["React + Vite Frontend (frontend/src/App.tsx)"]
    API_C["apiClient.ts (REST)"]
    SSE_C["sseClient.ts (EventSource + Replay)"]
    API["FastAPI Server (backend/app/main.py)"]
    Mgr["WorkflowExecutionManager (Async + Startup Recovery)"]
    Bus["WorkflowEventBus (Thread-Safe Pub/Sub + Redaction)"]
    Orch["WorkflowOrchestrator (11-State Machine)"]
    DB[("SQLite3 (9 Tables, WAL + FK)")]
    WS["Isolated Workspace (workspaces/{project_id}/)"]

    A1["1. RequirementsAgent"]
    A2["2. ArchitectureAgent"]
    A3["3. CodingAgent"]
    A4["4. TestingAgent (Real pytest)"]
    A5["5. DebuggingAgent (Max 3 Retries)"]
    A6["6. DocumentationAgent"]
    LLM["GeminiLLMProvider / MockLLMProvider"]

    UI --> API_C --> API
    UI --> SSE_C <-- "GET /api/workflows/{id}/events/stream" --> API
    API --> Mgr --> Orch
    Orch --> DB --> Bus --> API
    Orch --> A1 --> A2 --> A3 --> A4
    A4 -- "Tests Fail (retry < 3)" --> A5 --> A4
    A4 -- "Tests Pass" --> A6
    A1 & A2 & A3 & A4 & A5 & A6 --> LLM
    A3 & A4 & A5 & A6 --> WS
```

---

## Frontend / Backend & SSE Integration

- **Centralized REST Client (`frontend/src/services/apiClient.ts`):** Uses configurable backend base URL (default `http://127.0.0.1:8000`, overridden via `VITE_API_BASE_URL` or Settings), 15s request timeouts (`AbortController`), structured `ApiError` handling, and client-side path traversal validation (`assertSafeWorkspacePath`).
- **SSE Real-Time Streaming (`frontend/src/services/sseClient.ts`):** Subscribes to `GET /api/workflows/{workflow_id}/events/stream?after_id=...` for all 14 canonical named SSE events (`workflow.created`, `workflow.started`, `workflow.stage_changed`, `agent.started`, `agent.progress`, `agent.completed`, `agent.failed`, `testing.started`, `testing.completed`, `debugging.started`, `debugging.completed`, `workflow.completed`, `workflow.failed`, `workflow.cancelled`), deduplicates event IDs, reconnects with exponential backoff on transient errors, and closes cleanly on terminal events or component unmount.

### Key Backend Endpoints Used

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Backend, SQLite, workspace dir, and `gemini_configured` boolean check (never exposes keys) |
| `POST` | `/api/workflows` | Create project + isolated workspace + workflow (`CREATED`) |
| `POST` | `/api/workflows/{workflow_id}/start` | Schedule non-blocking background workflow execution (`202 Accepted`) |
| `POST` | `/api/workflows/{workflow_id}/cancel` | Cooperative workflow cancellation |
| `GET` | `/api/workflows` | List workflows ordered newest first |
| `GET` | `/api/workflows/{workflow_id}` | Full workflow status, counts, `agent_executions`, and `test_reports` |
| `GET` | `/api/workflows/{workflow_id}/events` | JSON event history (or SSE when `Accept: text/event-stream`) |
| `GET` | `/api/workflows/{workflow_id}/events/stream` | W3C SSE stream with `Last-Event-ID` / `after_id` replay & heartbeats |
| `GET` | `/api/projects` & `/api/projects/stats` | Project listing and aggregate factory counts |
| `GET` | `/api/projects/{project_id}/files` | List generated workspace files (`include_internal=true` exposes `.patchpilot/`) |
| `GET` | `/api/projects/{project_id}/files/content?path=...` | Safely read workspace file content (`403` on traversal) |
| `GET` | `/api/projects/{project_id}/artifacts` & `/{stage}` | List and fetch structured stage artifacts (`DEBUGGING`, `DOCUMENTATION`, etc.) |
| `GET` | `/api/projects/{project_id}/tasks` | List project/workflow tasks |
| `GET` | `/api/projects/{project_id}/test-reports` | List preserved multi-run test reports |
| `GET` | `/api/projects/{project_id}/tool-logs` | List tool invocation & RBAC denial audit logs |

---

## Approval Workflow Status

- **Implemented in Backend Persistence:** `ApprovalRecord` (`backend/app/database/models.py`), `EventRepository.create_approval()` / `resolve_approval()` (`backend/app/database/repository.py`) with SHA-256 `payload_hash` integrity and single-resolution guards (`ConflictError`), and `ApprovalCreate` / `ApprovalDecisionRequest` / `ApprovalResponse` (`backend/app/schemas/event.py`).
- **Missing Backend Functionality:** Interactive REST endpoints (`/api/approvals/*`), approval expiration (`expires_at`), and orchestrator pause/resume gate hooks are **not implemented** in the current backend. The Dashboard surfaces this status honestly without bypassing security or fabricating approvals.

---

## Prerequisites & Windows Installation

- **Python 3.13** (`D:\DELL UZER\Program Files\python\python.exe` on this workstation)
- **Node.js 24+** & **npm 11+**
- **Git**

### 1. Backend Installation

From `D:\COLLEGE\patchpilot-factory\backend`:
```powershell
& 'D:\DELL UZER\Program Files\python\python.exe' -m pip install -r requirements.txt
```

### 2. Frontend Installation

From `D:\COLLEGE\patchpilot-factory\frontend`:
```powershell
npm install
```

---

## Environment Configuration (Gemini)

Copy `.env.example` to `.env` in `D:\COLLEGE\patchpilot-factory\.env` and insert your Gemini API key (**never commit `.env`**):

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
GEMINI_FALLBACK_MODEL=gemini-2.0-flash
GEMINI_TIMEOUT_SECONDS=60.0
GEMINI_MAX_OUTPUT_TOKENS=8192
GEMINI_MAX_RETRIES=3

HOST=127.0.0.1
PORT=8000
LOG_LEVEL=INFO
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
MAX_DEBUG_RETRIES=3
COMMAND_TIMEOUT_SECONDS=30
MAX_OUTPUT_CHARS=50000
```

---

## Running the Application

### 1. Start Backend Server

From `D:\COLLEGE\patchpilot-factory\backend`:
```powershell
& 'D:\DELL UZER\Program Files\python\python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- API Base URL: `http://127.0.0.1:8000`
- Swagger API Docs: `http://127.0.0.1:8000/docs`
- Health Check: `http://127.0.0.1:8000/api/health`

### 2. Start Frontend Application

From `D:\COLLEGE\patchpilot-factory\frontend`:
```powershell
npm run dev
```
- Frontend URL: `http://127.0.0.1:5173`

---

## Automated Testing & E2E Verification

### Backend Tests (Offline Mocked LLM + Real SQLite + Real `pytest`)

From `D:\COLLEGE\patchpilot-factory\backend`:
```powershell
& 'D:\DELL UZER\Program Files\python\python.exe' -m pytest -p no:cacheprovider -v
```

### Frontend Tests, Type Check & Production Build

From `D:\COLLEGE\patchpilot-factory\frontend`:
```powershell
npm test
npm run lint
npm run build
```

### Live Gemini End-to-End Verification Procedure

1. Ensure `GEMINI_API_KEY` is configured in `D:\COLLEGE\patchpilot-factory\.env`.
2. Start backend (`uvicorn`) and frontend (`npm run dev`).
3. Confirm `/api/health` reports `"gemini_configured": true` in the Settings page.
4. Open **New Project**, enter a software specification (e.g., *Student Task Manager*), and click **Create & Start Workflow**.
5. Observe live SSE progression across Requirements → Architecture → Coding → Testing → (Debugging / Retesting if needed) → Documentation → `COMPLETED`.
6. Verify generated workspace files in **Files Explorer**, pytest output in **Testing Results**, debug patches/backups in **Debugging**, and `README.md` in **Documentation**.

---

## Security Boundaries & Known Limitations

- **Host Python Subprocess Execution (Not OS-Sandboxed):** `WorkspaceExecutionService.run_test_command()` runs allowlisted `pytest` / `python -m pytest` / `python -m unittest` via `subprocess.run(..., shell=False)` using the host Python interpreter inside `workspaces/{project_id}/`. Sensitive env vars (`*_API_KEY`, `*_SECRET`, `*_TOKEN`, `*_PASSWORD`) are stripped from the child environment, **but generated code is NOT isolated inside a Docker container or OS sandbox**.
- **Path Containment & RBAC:** `WorkspaceService.resolve_safe_path()` blocks `..`, absolute/drive paths, and null bytes (`HTTP 403`). `ROLE_PERMITTED_OPS` enforces per-agent permissions (`TESTING` restricted to test files; `DOCUMENTATION` restricted to `README.md` and `docs/*`).
- **Secret Redaction:** `sanitize_value()` masks `AIza...` keys and sensitive dict fields across both SSE streams and REST `/events` endpoints.
- **In-Memory Background Task Registry:** Active workflows interrupted by a server crash/restart are reconciled as `FAILED` on next startup (`reconcile_stale_workflows()`) rather than auto-resumed.
- **Live Gemini Untested Without Key:** When `.env` lacks `GEMINI_API_KEY`, live workflows fail cleanly at the first agent with `LLMConfigurationError`.
