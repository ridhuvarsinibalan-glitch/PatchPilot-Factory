# PatchPilot Factory — Section 5: Multi-Agent Architecture & Orchestration Implementation

> **Document:** `docs/SECTION_5_MULTI_AGENT_ARCHITECTURE.md`  
> **Section:** Section 5 — Multi-Agent Architecture & Orchestration  
> **Target Project:** `D:\COLLEGE\patchpilot-factory`  
> **Reference Project:** `D:\COLLEGE\patchpilot` (Read-Only)  
> **Date:** 2026-12-01  
> **Status:** IMPLEMENTED & VERIFIED  

---

## 1. Architecture Overview

Section 5 implements the modular multi-agent SDLC engine and centralized Orchestrator atop Section 4's database and backend foundation:

```mermaid
flowchart TD
    Orch["WorkflowOrchestrator\n(11-State Machine + SQLite Persistence)"]
    Ctx["ProjectContext\n(Validated Upstream Contracts)"]
    LLM["BaseLLMProvider\n(MockLLMProvider / GeminiLLMProvider)"]
    Exec["ExecutionInterface\n(WorkspaceExecutionService + RBAC)"]

    Reqs["1. RequirementsAgent"]
    Arch["2. ArchitectureAgent"]
    Code["3. CodingAgent"]
    Test["4. TestingAgent"]
    Debug["5. DebuggingAgent"]
    Docs["6. DocumentationAgent"]

    Orch --> Ctx
    Orch --> Reqs & Arch & Code & Test & Debug & Docs
    Reqs & Arch & Code & Test & Debug & Docs --> LLM
    Code & Test & Debug & Docs --> Exec
```

---

## 2. BaseAgent Design (`backend/app/agents/base.py`)

Every specialized agent inherits from `BaseAgent[OutputT]`, which enforces a uniform lifecycle (`run(context) -> AgentExecutionResult`):
1. **Identity & Contract Declaration:** `agent_id`, `agent_name`, `role` (`AgentRole`), `description`, `stage`, and `output_schema` (`Type[BaseModel]`).
2. **Dependency Injection:** Accepts `llm_provider: BaseLLMProvider` and optional `execution_service: ExecutionInterface`.
3. **Input Validation (`validate_inputs`):** Verifies required project IDs and upstream artifacts before incurring LLM calls.
4. **Core Execution (`execute_core`):** Runs role-specific domain logic and workspace interactions.
5. **Output Validation (`validate_output`):** Enforces strict Pydantic v2 validation against `output_schema`.
6. **Observability & Safety:** Captures exact execution duration, token usage, `is_mock` provenance flag, structured logging without secrets, and never fabricates success on exceptions.

---

## 3. Six Specialized Agent Responsibilities

| Agent | Class & Module | Upstream Input | Allowed Operations | Output Contract |
|---|---|---|---|---|
| **Requirements** | `RequirementsAgent` (`requirements_agent.py`) | `user_prompt`, `target_stack` | None (pure reasoning) | `RequirementsSpecification` |
| **Architecture** | `ArchitectureAgent` (`architecture_agent.py`) | `RequirementsSpecification` | None (pure reasoning) | `ArchitectureSpecification` |
| **Coding** | `CodingAgent` (`coding_agent.py`) | `RequirementsSpecification`, `ArchitectureSpecification` | Workspace R/W (`ExecutionInterface`), AST syntax check | `GeneratedProjectArtifacts` |
| **Testing** | `TestingAgent` (`testing_agent.py`) | `GeneratedProjectArtifacts` | Workspace R/W (tests), allowlisted `pytest` runner | `TestExecutionReport` |
| **Debugging** | `DebuggingAgent` (`debugging_agent.py`) | Failing `TestExecutionReport`, `retry_count` | Workspace R/W with mandatory `.patchpilot/backups/` | `DebuggingReport` |
| **Documentation**| `DocumentationAgent` (`documentation_agent.py`) | All upstream + real `TestExecutionReport` | Write `README.md` / `docs/` only | `ProjectDocumentation` |

---

## 4. Orchestrator Execution Flow & State Management

`WorkflowOrchestrator` (`backend/app/orchestrator/engine.py`) coordinates the sequential SDLC pipeline:
$$\text{CREATED} \rightarrow \text{REQUIREMENTS\_ANALYSIS} \rightarrow \text{ARCHITECTURE\_DESIGN} \rightarrow \text{CODE\_GENERATION} \rightarrow \text{TESTING}$$
- If `TestExecutionReport.success == True`: advances directly to `DOCUMENTATION` $\rightarrow$ `COMPLETED`.
- If `TestExecutionReport.success == False`: checks `retry_count < max_retries` (hard capped at 3), increments `retry_count`, transitions to `DEBUGGING`, applies backed-up patches, transitions to `RETESTING`, and re-executes `TestingAgent`.
- If `retry_count` reaches `max_retries` without passing tests: transitions cleanly to `FAILED`, preserves all failed `TestReport` rows and generated files, and never fabricates `DOCUMENTATION` or `COMPLETED`.
- State transitions are guarded by `validate_transition()` in `backend/app/orchestrator/state_machine.py`, rejecting illegal jumps with `InvalidStateTransitionError`.
- Cooperative cancellation checks `cancel_event` and DB workflow status before each stage/cycle, transitioning gracefully to `CANCELLED`.

---

## 5. LLM Provider & Controlled Execution Interfaces

- **LLM Interface (`backend/app/llm/`):**
  - `BaseLLMProvider`: Abstracts `generate_structured(..., response_schema=...)` so agents remain decoupled from provider SDKs.
  - `MockLLMProvider`: Deterministic offline provider flagging every response with `is_mock=True`.
  - `GeminiLLMProvider`: Adapts Project 1's `urllib.request` REST transport, automatic failover (`gemini_model` $\rightarrow$ `gemini_fallback_model`), and Pydantic-to-Gemini OpenAPI schema cleaning. *(Note: Live Gemini calls were not executed in Section 5 offline tests.)*
- **Controlled Execution (`backend/app/services/execution_service.py`):**
  - `WorkspaceExecutionService` enforces the Section 3 RBAC permission matrix (`ROLE_PERMITTED_OPS`), `WorkspaceService.resolve_safe_path()` traversal defense, allowlisted test commands (`pytest`, `python -m pytest`, `python -m unittest`) with `shell=False`, 30s timeouts, 50 KB output bounds, and automatic `.patchpilot/backups/` preservation before file modifications by `DebuggingAgent`.

---

## 6. Database Integration

The Orchestrator reuses Section 4 repositories (`ProjectRepository`, `WorkflowRepository`, `TaskRepository`, `ArtifactRepository`, `EventRepository`) to persist:
- `Workflow` state and `retry_count` transitions.
- `Task` lifecycle rows (`PENDING` $\rightarrow$ `RUNNING` $\rightarrow$ `COMPLETED` / `FAILED` / `CANCELLED`).
- `AgentExecution` timing and token metadata.
- Versioned `Artifact` JSON payloads (`.patchpilot/*.json` + SQLite `artifacts`).
- Ordered `Event` records (`workflow_started`, `workflow_state_changed`, `agent_started`, `agent_completed`, `agent_failed`, `test_passed`, `test_failed`, `debugging_started`, `workflow_completed`, `workflow_failed`, `workflow_cancelled`).
- Multi-run `TestReport` history (preserving earlier failing runs alongside later passing retest runs) and `ToolLog` records.

---

## 7. Offline Test Coverage & Actual Results

Command executed in `D:\COLLEGE\patchpilot-factory\backend`:
```powershell
& 'D:\DELL UZER\Program Files\python\python.exe' -m pytest -p no:cacheprovider -v
```
**Actual Result:** **`28 passed, 1 warning in 21.70s`** (0 failed, 0 errors).
- `tests/test_agents_and_llm.py` (6 passed): Mock/Gemini provider validation & schema cleaning, RBAC matrix & backup preservation & command allowlist/traversal blocking, `BaseAgent` lifecycle, all 6 agents individually offline, AST syntax error detection.
- `tests/test_orchestrator_e2e.py` (5 passed): State transition validation, end-to-end happy path with real `pytest` execution & SQLite persistence, `Testing -> Debugging -> Retesting -> Documentation` loop preserving multi-run history and backups, retry ceiling enforcement (`max_retries=2`), agent failure handling, cooperative cancellation, and cross-project isolation.
- Existing Section 4 tests (`test_api_foundation.py`, `test_database_init.py`, `test_repositories.py`, `test_schemas.py`): all 17 passed.

---

## 8. Known Limitations
1. **Live Gemini API Not Exercised Yet:** All Section 5 tests used `MockLLMProvider` (`is_mock=True`) and real local `pytest` subprocesses on generated code; live Gemini verification is deferred to the dedicated Gemini integration section.
2. **Synchronous Orchestration Call:** `WorkflowOrchestrator.execute_workflow()` runs synchronously in-process; background task execution, live SSE streaming endpoints, and approval pause/resume UI endpoints remain reserved for later sections.
3. **Subprocess Sandbox Scope:** As documented in Section 3, `WorkspaceExecutionService` provides userspace workspace path containment and test command allowlisting, not an OS container sandbox.
