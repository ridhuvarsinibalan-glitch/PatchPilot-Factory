# PatchPilot Factory — Section 4: Database & Backend Foundation

> **Document:** `docs/SECTION_4_DATABASE_AND_BACKEND.md`  
> **Section:** Section 4 — Database and Backend Foundation  
> **Target Project:** `D:\COLLEGE\patchpilot-factory`  
> **Reference Project:** `D:\COLLEGE\patchpilot` (Read-Only)  
> **Date:** 2026-12-01  
> **Status:** IMPLEMENTED & VERIFIED  

---

## 1. Database Architecture & Design Decisions

PatchPilot Factory uses **SQLite 3** managed through **SQLAlchemy 2.x** (`backend/app/database/session.py`, `backend/app/database/models.py`). 

### Core Persistence Principles
1. **Strict Foreign-Key & Cascade Integrity on SQLite:** SQLite disables foreign keys by default. `create_db_engine()` attaches a connection event listener (`_configure_sqlite_pragma`) that executes `PRAGMA foreign_keys=ON` and `PRAGMA journal_mode=WAL` on every SQLite connection. Deleting a parent `Project` cleanly cascades across `workflows`, `tasks`, `agent_executions`, `artifacts`, `events`, `tool_logs`, `test_reports`, and `approvals`.
2. **No Source Code Blobs in Database:** In compliance with Section 11 of the Master Prompt and Section 3 ADRs, generated application source files are written exclusively to `workspaces/{project_id}/` on disk. SQLite `artifacts` stores only structured Pydantic JSON contracts and relative `.patchpilot/` file references.
3. **Strict Cross-Project Isolation:** All repository methods (`ProjectRepository`, `WorkflowRepository`, `TaskRepository`, `ArtifactRepository`, `EventRepository`) enforce `project_id` scoping on queries and foreign ownership checks before writes.
4. **No Unnecessary Migration Framework:** Tables initialize deterministically via `init_db()` (`Base.metadata.create_all(bind=engine)`), keeping local Windows setup zero-dependency and repeatable.

---

## 2. Entity Relationship Diagram

```mermaid
erDiagram
    PROJECTS ||--o{ WORKFLOWS : has
    PROJECTS ||--o{ TASKS : owns
    PROJECTS ||--o{ AGENT_EXECUTIONS : owns
    PROJECTS ||--o{ ARTIFACTS : owns
    PROJECTS ||--o{ EVENTS : logs
    PROJECTS ||--o{ TOOL_LOGS : records
    PROJECTS ||--o{ TEST_REPORTS : stores
    PROJECTS ||--o{ APPROVALS : gates

    WORKFLOWS ||--o{ TASKS : schedules
    WORKFLOWS ||--o{ AGENT_EXECUTIONS : tracks
    WORKFLOWS ||--o{ ARTIFACTS : produces
    WORKFLOWS ||--o{ EVENTS : emits
    WORKFLOWS ||--o{ TEST_REPORTS : evaluates
    WORKFLOWS ||--o{ APPROVALS : pauses_for

    TASKS ||--o{ AGENT_EXECUTIONS : runs

    PROJECTS {
        string id PK
        string name
        text prompt
        string target_stack
        string status
        string workspace_path UK
        datetime created_at
        datetime updated_at
    }

    WORKFLOWS {
        string id PK
        string project_id FK
        string current_state
        string status
        int retry_count
        int max_retries
        datetime started_at
        datetime completed_at
    }

    TASKS {
        string id PK
        string project_id FK
        string workflow_id FK
        string title
        string assigned_agent
        string stage
        string status
        int order_index
    }

    AGENT_EXECUTIONS {
        string id PK
        string project_id FK
        string workflow_id FK
        string task_id FK
        string agent_name
        string stage
        string status
        int token_usage
        float duration_seconds
    }

    ARTIFACTS {
        string id PK
        string project_id FK
        string workflow_id FK
        string stage
        string artifact_type
        int version
        string file_path
        text content_json
    }

    EVENTS {
        int id PK
        string event_uuid UK
        string project_id FK
        string workflow_id FK
        string event_type
        string level
        string source
        text message
        text payload_json
    }

    TOOL_LOGS {
        string id PK
        string project_id FK
        string workflow_id FK
        string agent_name
        string tool_name
        text arguments_json
        string status
    }

    TEST_REPORTS {
        string id PK
        string project_id FK
        string workflow_id FK
        int run_number
        bool success
        int exit_code
        int total_tests
        int passed_tests
        int failed_tests
    }

    APPROVALS {
        string id PK
        string project_id FK
        string workflow_id FK
        string stage
        string action_type
        string payload_hash
        string status
    }
```

---

## 3. Database Schema Summary

| Table | Primary Key | Key Constraints & Indexes | Purpose |
|---|---|---|---|
| `projects` | `id` (`String(36)`) | `UNIQUE(workspace_path)`, `CHECK(length(trim(name)) >= 1)`, `CHECK(length(trim(prompt)) >= 10)`, `ix_projects_created_at` | Root factory project record and isolated workspace pointer. |
| `workflows` | `id` (`String(36)`) | `FK(project_id) CASCADE`, `CHECK(retry_count >= 0)`, `ix_workflows_project_created` | State-machine tracking across the 11 SDLC states. |
| `tasks` | `id` (`String(36)`) | `FK(project_id, workflow_id) CASCADE`, `ix_tasks_project_workflow_order` | Discrete SDLC tasks assigned to specialized agents. |
| `agent_executions` | `id` (`String(36)`) | `FK(project_id, workflow_id) CASCADE`, `FK(task_id) SET NULL`, `ix_agent_exec_project_stage` | Per-invocation agent timing, token count, and outcome telemetry. |
| `artifacts` | `id` (`String(36)`) | `UNIQUE(project_id, stage, version)`, `CHECK(version >= 1)`, `ix_artifacts_project_stage` | Versioned Pydantic JSON handoff artifacts per SDLC stage. |
| `events` | `id` (`Integer` autoincrement) | `UNIQUE(event_uuid)`, `FK(project_id) CASCADE`, `ix_events_project_id_seq` | Monotonically ordered audit log ready for SSE replay. |
| `tool_logs` | `id` (`String(36)`) | `FK(project_id) CASCADE`, `ix_tool_logs_project_created` | Audit trail of tool invocations and RBAC decisions. |
| `test_reports` | `id` (`String(36)`) | `UNIQUE(workflow_id, run_number)`, `CHECK(run_number >= 1)` | Preserved history of genuine test runs across retries. |
| `approvals` | `id` (`String(36)`) | `FK(project_id, workflow_id) CASCADE`, `ix_approvals_project_status` | Approval gate records with SHA-256 payload checksums. |

---

## 4. Backend Module Structure

```text
patchpilot-factory/
├── .env.example
├── .gitignore
├── data/
│   └── .gitkeep
├── workspaces/
│   └── .gitkeep
└── backend/
    ├── pytest.ini
    ├── requirements.txt
    ├── app/
    │   ├── __init__.py
    │   ├── main.py                      # FastAPI app factory, lifespan, CORS, error handlers
    │   ├── core/
    │   │   ├── __init__.py
    │   │   ├── config.py                # Centralized Pydantic Settings & env loading
    │   │   ├── exceptions.py            # Domain exceptions + global HTTP JSON handlers
    │   │   └── logging.py               # Standard output structured logging setup
    │   ├── database/
    │   │   ├── __init__.py
    │   │   ├── session.py               # SQLAlchemy engine, PRAGMA foreign_keys=ON, get_db, init_db
    │   │   ├── models.py                # 9 relational ORM models
    │   │   └── repository.py            # Project-scoped repository classes
    │   ├── schemas/
    │   │   ├── __init__.py
    │   │   ├── enums.py                 # WorkflowState (11), TaskStatus, AgentRole, etc.
    │   │   ├── common.py                # HealthResponse, ErrorResponse
    │   │   ├── project.py               # ProjectCreate/Update/Response/List/Stats
    │   │   ├── workflow.py              # WorkflowCreate/Response/Detail
    │   │   ├── task.py                  # Task & AgentExecution schemas
    │   │   ├── artifact.py              # ArtifactCreate/Response/Detail
    │   │   ├── event.py                 # Event, ToolLog, TestReport, Approval schemas
    │   │   └── handoffs.py              # 6 Section 3 Pydantic v2 inter-agent contracts
    │   ├── services/
    │   │   ├── __init__.py
    │   │   └── workspace_service.py     # Project workspace creation & path traversal defense
    │   └── api/
    │       ├── __init__.py
    │       ├── deps.py                  # Dependency providers
    │       ├── health.py                # /health & /api/health
    │       ├── projects.py              # Project CRUD, stats, workspace file inspection
    │       ├── workflows.py             # Workflow creation and queries
    │       ├── tasks.py                 # Project-scoped task and execution endpoints
    │       ├── artifacts.py             # Stage artifact persistence & retrieval
    │       └── events.py                # Ordered events, tool logs, and test reports
    └── tests/
        ├── __init__.py
        ├── conftest.py
        ├── test_database_init.py
        ├── test_repositories.py
        ├── test_schemas.py
        └── test_api_foundation.py
```

---

## 5. Foundational API Endpoints Implemented

| Method | Path | Purpose | Status Codes |
|---|---|---|---|
| `GET` | `/` | Root API metadata | `200` |
| `GET` | `/health`, `/api/health` | SQLite connectivity, workspace dir, Gemini config status | `200` |
| `POST` | `/api/projects` | Create project, initialize `workspaces/{id}/`, log event | `201`, `422` |
| `GET` | `/api/projects` | List projects with pagination (`skip`, `limit`) | `200` |
| `GET` | `/api/projects/stats` | Factory aggregate stats from SQLite | `200` |
| `GET` | `/api/projects/{project_id}` | Get project details | `200`, `404` |
| `PATCH` | `/api/projects/{project_id}` | Update project metadata | `200`, `404`, `422` |
| `DELETE` | `/api/projects/{project_id}` | Delete project (cascade DB records) | `200`, `404` |
| `GET` | `/api/projects/{project_id}/files` | List files in isolated project workspace | `200`, `404` |
| `GET` | `/api/projects/{project_id}/files/content` | Read file inside workspace (blocks `../` traversal) | `200`, `403`, `404` |
| `POST` | `/api/projects/{project_id}/workflows` | Initialize workflow record (`CREATED`) | `201`, `404`, `422` |
| `GET` | `/api/workflows` | List workflows across projects | `200` |
| `GET` | `/api/projects/{project_id}/workflows` | List workflows for a project | `200`, `404` |
| `GET` | `/api/workflows/{workflow_id}` | Get workflow details + child counts | `200`, `404` |
| `POST` | `/api/projects/{project_id}/workflows/{workflow_id}/tasks` | Create project-scoped task | `201`, `404`, `422` |
| `GET` | `/api/projects/{project_id}/tasks` | List project tasks | `200`, `404` |
| `PATCH` | `/api/projects/{project_id}/tasks/{task_id}` | Update project task status | `200`, `404`, `422` |
| `GET` | `/api/projects/{project_id}/executions` | List agent execution history for project | `200`, `404` |
| `POST` | `/api/projects/{project_id}/artifacts` | Persist versioned stage artifact JSON | `201`, `404`, `422` |
| `GET` | `/api/projects/{project_id}/artifacts` | List stage artifacts for project | `200`, `404` |
| `GET` | `/api/projects/{project_id}/artifacts/{stage}` | Get latest artifact version for stage | `200`, `404` |
| `POST` | `/api/projects/{project_id}/events` | Append ordered audit event | `201`, `404`, `422` |
| `GET` | `/api/projects/{project_id}/events` | List ordered events (`after_id` replay support) | `200`, `404` |
| `GET` | `/api/projects/{project_id}/tool-logs` | List tool execution audit logs for project | `200`, `404` |
| `GET` | `/api/projects/{project_id}/test-reports` | List test execution reports for project | `200`, `404` |

---

## 6. Configuration & Environment Setup

Environment configuration is loaded via `backend/app/core/config.py` using `.env` (template in `.env.example`):
- `GEMINI_API_KEY`: Stored exclusively in `.env` (never committed, never exposed to frontend).
- `DATABASE_URL`: Defaults to `sqlite:///D:/COLLEGE/patchpilot-factory/data/patchpilot_factory.db`.
- `WORKSPACES_DIR`: Defaults to `D:/COLLEGE/patchpilot-factory/workspaces`.
- `MAX_DEBUG_RETRIES`: Defaults to `3`.
- `COMMAND_TIMEOUT_SECONDS`: Defaults to `30`.

---

## 7. Testing Methodology & Verified Results

Tests run hermetically against isolated temporary SQLite databases and temporary workspace directories created via `pytest`'s `tmp_path` fixture (`backend/tests/conftest.py`), ensuring zero cross-test leakage and zero mutation of runtime databases.

### Executed Command & Actual Output
- Command: `python -m pytest -p no:cacheprovider -v` (in `D:\COLLEGE\patchpilot-factory\backend`)
- Result: **17 passed, 0 failed, 0 errors in 6.89s**
  - `test_database_init.py`: 4 passed (table/index creation, FK enforcement, check constraints, cascade deletes)
  - `test_repositories.py`: 5 passed (Project CRUD & stats, cross-project isolation, artifact versioning & event replay ordering, approval SHA-256 integrity, execution/tool log/test report preservation)
  - `test_schemas.py`: 2 passed (Pydantic input validation + all 6 handoff contracts)
  - `test_api_foundation.py`: 6 passed (health checks, project lifecycle & workspace creation, 422/404 handlers, path traversal `403` defense, cross-project API isolation, lifespan DB startup)
