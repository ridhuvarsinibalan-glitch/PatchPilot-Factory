# PatchPilot Factory — MVP Scope & Acceptance Criteria

> **Document Version:** 1.0.0  
> **Target Project:** `D:\COLLEGE\patchpilot-factory` (Project 2)  
> **Organization:** AIVAR Innovations  
> **Status:** APPROVED & BASELINED  
> **Author:** Senior AI Systems Architect & Quality Assurance Lead  
> **Date:** 2026-11-30  

---

## 1. Scope Prioritization Framework (MoSCoW)

PatchPilot Factory enforces a disciplined, delivery-focused prioritization framework. Rather than spreading engineering effort thinly across experimental features (such as unbounded agent swarms, vector databases, or multi-cloud deployment scripts), the project prioritizes an unshakeable, deterministic, and verifiable **P0 Autonomous Assembly Line**.

```
+----------------------------------------------------------------------------------------------------+
|                                    MOSCOW PRIORITIZATION MATRIX                                    |
+----------------------------------------------------------------------------------------------------+
| P0 — MUST HAVE (Core MVP)                                                                          |
|   - Single natural language prompt ingestion.                                                      |
|   - Central Orchestrator managing 11-state deterministic state machine.                            |
|   - All 6 specialized agents (Requirements, Architecture, Coding, Testing, Debug, Documentation).  |
|   - Strongly-typed Pydantic v2 handoff validation between every stage.                             |
|   - Dynamic, isolated filesystem workspace per project (`workspaces/{project_id}/`).               |
|   - Real local test execution via subprocess (`pytest`) with output parsing.                       |
|   - Autonomous, bounded self-healing debug loop (hard-capped at 3 retry cycles).                   |
|   - Automated `README.md` and API documentation generation.                                        |
|   - SQLite metadata, execution state, and artifact persistence.                                    |
|   - Real-time pipeline progress telemetry streamed via Server-Sent Events (SSE).                   |
|   - Frontend multi-pane dashboard: Pipeline Stepper, Console Logs, File Tree, and Monaco Editor.   |
+----------------------------------------------------------------------------------------------------+
| P1 — SHOULD HAVE (Post-MVP Enhancements)                                                           |
|   - Interactive human approval gates for critical architectural decisions or destructive edits.    |
|   - Multi-project history browser with search, tag filtering, and deletion.                        |
|   - Zip archive download of the generated workspace directly from the browser.                     |
|   - Re-run / resume pipeline from an intermediate stage without starting from scratch.             |
+----------------------------------------------------------------------------------------------------+
| P2 — COULD HAVE (Future Advanced Features)                                                         |
|   - RAG integration (SentenceTransformers + FAISS) for incremental refactoring of legacy repos.    |
|   - Multi-language runtime support (Go, Rust, Java, React/Vite frontends).                         |
|   - Docker containerization of workspaces for isolated dependency environments.                    |
|   - Parallel agent execution swarms for independent microservice components.                       |
|   - Git integration (automated initial commit, branch creation, GitHub PR creation).               |
+----------------------------------------------------------------------------------------------------+
```

---

## 2. Explicit MVP Boundaries

To ensure feasibility within the Windows 11 / Python 3.13.15 environment audited in Section 1, the MVP operates under the following strict boundaries:

1. **Target Technology Domain:** Greenfield Python application generation using FastAPI, SQLite, SQLAlchemy/Pydantic, and Pytest. This provides clean, rapid, and reproducible execution without requiring external background daemons or multi-gigabyte build tools.
2. **Execution Environment:** Tests run directly on the host operating system inside the isolated project directory via `subprocess.run` with timeouts and strict sandboxing. No Docker engine or virtualization layer is required.
3. **LLM Provider:** Google Gemini API using the direct standard library `urllib` REST transport established in Project 1, with automatic failover between `gemini-2.5-flash` and `gemini-2.0-flash`.
4. **Vector Store / RAG Exclusion:** SentenceTransformers and FAISS vector embeddings are **excluded** from the MVP. Greenfield code generation does not require semantic vector indexing; excluding this removes ~1.5 GB of PyTorch dependencies and eliminates cold-start latency.

---

## 3. Reference Demonstration Scenario

To rigorously validate the Factory MVP during grading, viva, and technical review, the system must execute the following canonical end-to-end demonstration scenario.

### Scenario: Student Task Management Application

#### Input Prompt
> *"Build a student task management web application with FastAPI and SQLite. Students should be able to create tasks with title, description, priority (low, medium, high), and deadline. Include endpoints to mark tasks as completed, filter tasks by priority or status, and view a summary dashboard of pending vs completed tasks. Provide comprehensive automated tests."*

#### Step-by-Step Execution & Expected Trace

| Stage | Responsible Agent | Expected Action | Verification Evidence |
|---|---|---|---|
| **1. Ingestion** | Central Orchestrator | Receives prompt, creates `workspaces/proj-taskmgr-001/`, initializes DB record `CREATED`. | Directory exists; HTTP 201 response. |
| **2. Requirements** | Requirements Agent | Parses prompt; extracts 4 functional requirements (Task CRUD, Status Update, Priority Filter, Metrics Dashboard); emits `RequirementsSpecification`. | `.patchpilot/requirements.json` generated; valid Pydantic schema. |
| **3. Architecture** | Architecture Agent | Selects FastAPI + SQLite; designs modular structure (`main.py`, `models.py`, `schemas.py`, `database.py`, `test_main.py`); emits `ArchitectureSpecification`. | `.patchpilot/architecture.json` generated; file manifest contains 5 source/test files. |
| **4. Coding** | Coding Agent | Writes complete, functional code for all 5 files into `workspaces/proj-taskmgr-001/`; creates `requirements.txt`. | All 5 files exist on disk; 0 syntax errors via `ast.parse()`. |
| **5. Testing (Run 1)** | Testing Agent | Executes `pytest -v` via subprocess in the workspace. | Subprocess runs; logs captured; exit code recorded. |
| **6. Defect Injection / Self-Healing** | Debugging Agent | *(If tests fail or intentional defect present)* Ingests error traceback; identifies bug (e.g., missing status filter parameter); patches `main.py`. | `DebuggingReport` generated; `main.py` modified with valid fix. |
| **7. Retesting (Run 2)** | Testing Agent | Re-runs `pytest -v` against patched code. | All tests pass (e.g., `5 passed in 0.42s`); exit code 0. |
| **8. Documentation** | Documentation Agent | Ingests all artifacts; generates `README.md` with setup instructions, curl examples, and test summary. | `workspaces/proj-taskmgr-001/README.md` written to disk. |
| **9. Finalization** | Central Orchestrator | Marks project state as `COMPLETED`; streams final SSE event; renders completion UI. | Dashboard displays 100% progress, green test badge, code editor unlocked. |

---

## 4. Stage-by-Stage Acceptance Criteria

### Stage 1: Project Initialization & Orchestration
- **AC-001:** Orchestrator must generate a collision-free UUIDv4 project identifier and create an empty workspace directory under `workspaces/{project_id}/`.
- **AC-002:** Orchestrator must record the initial project state as `CREATED` in SQLite.
- **AC-003:** Invalid prompts (< 10 characters or consisting solely of whitespace/punctuation) must be rejected with HTTP 422 before agent invocation.

### Stage 2: Requirements Analysis
- **AC-004:** Requirements Agent must emit a structured `RequirementsSpecification` validated against Pydantic v2.
- **AC-005:** The output must contain at least:
  - 1 Project Title & Overview
  - 3 Functional Requirements with priority classifications
  - 2 Non-Functional Requirements
  - 2 User Stories with verifiable acceptance criteria
- **AC-006:** The agent must synthesize missing technical defaults (e.g., SQLite as storage) without blocking on human prompts.

### Stage 3: Architecture & Design
- **AC-007:** Architecture Agent must emit an `ArchitectureSpecification` containing a concrete file manifest.
- **AC-008:** The file manifest must specify relative paths, components, and responsibilities for all required application layers (entrypoint, models, schemas, storage, tests).
- **AC-009:** The architecture must adhere to lightweight standards suitable for local execution (FastAPI, SQLite, Pytest).

### Stage 4: Code Generation & Sandboxing
- **AC-010:** Coding Agent must create 100% of the files listed in the architectural file manifest on physical disk.
- **AC-011:** All generated Python source files must be syntactically valid (verified via `ast.parse()`).
- **AC-012:** Generated code must be free of incomplete placeholders (`# TODO`, `pass`, `NotImplementedError`).
- **AC-013:** All filesystem operations must be confined to `workspaces/{project_id}/`. Any attempt to escape via `..` or absolute paths must trigger a `SecurityException`.
- **AC-014:** A valid `requirements.txt` file must be generated with explicitly pinned or minimum compatible library versions.

### Stage 5: Automated Testing
- **AC-015:** Testing Agent must execute the real test suite using a local subprocess runner (`pytest`).
- **AC-016:** Under no circumstances may the system fake or simulate test outcomes. The `TestExecutionReport` must be parsed directly from the subprocess stdout/stderr and exit code.
- **AC-017:** Test execution must enforce a hard timeout of 30 seconds to prevent hanging on infinite loops.
- **AC-018:** If all tests pass (`exit_code == 0`), the workflow must bypass the Debugging Agent and advance directly to Documentation.

### Stage 6: Self-Healing Debugging Loop
- **AC-019:** If any test fails (`exit_code != 0`), the Orchestrator must immediately invoke the Debugging Agent with the failure logs.
- **AC-020:** The Debugging Agent must parse the traceback, formulate a patch, and modify the faulty workspace file(s).
- **AC-021:** The Orchestrator must trigger `RETESTING` immediately after patches are applied.
- **AC-022:** The self-healing loop must be bounded by a hard ceiling of **3 retry cycles**. If tests still fail on the 3rd attempt, the Orchestrator must transition the workflow to `FAILED` with honest error diagnostics.

### Stage 7: Documentation Generation
- **AC-023:** Documentation Agent must write a comprehensive `README.md` to the workspace root.
- **AC-024:** `README.md` must include: Project Overview, Architecture Summary, Installation Steps (`pip install -r requirements.txt`), Execution Instructions (`uvicorn main:app --reload`), and Test Execution Commands (`pytest`).
- **AC-025:** `ProjectDocumentation` schema must accurately document all exposed API routes and actual verification test results.

### Stage 8: Frontend Presentation & Telemetry
- **AC-026:** UI must display the active pipeline state in real-time via Server-Sent Events (SSE).
- **AC-027:** Live console panel must display stdout/stderr logs and agent status messages.
- **AC-028:** Generated workspace file tree must be browsable; clicking any file must render its contents in the Monaco editor.

---

## 5. System Failure Conditions & Handling

```
+----------------------------------------------------------------------------------------------------+
|                                    FAILURE CONDITIONS & RESPONSES                                  |
+----------------------------------------------------------------------------------------------------+
| Failure Scenario                           | System Behavior / Response                             |
+--------------------------------------------+--------------------------------------------------------+
| Gemini API 429 Quota Exceeded              | Automatic failover to backup model (flash-2.0);        |
|                                            | exponential backoff (2s, 4s, 8s).                      |
+--------------------------------------------+--------------------------------------------------------+
| Agent output fails Pydantic schema         | Orchestrator retries agent once with error feedback;   |
|                                            | transitions to FAILED if second attempt fails.         |
+--------------------------------------------+--------------------------------------------------------+
| Test execution times out (> 30s)           | Subprocess is terminated (`kill()`); captured logs     |
|                                            | marked as TIMEOUT; routed to Debugging Agent.          |
+--------------------------------------------+--------------------------------------------------------+
| Unresolvable bug after 3 debug cycles      | Workflow transitions to FAILED; all partial code,      |
|                                            | failure logs, and patch history preserved for user.    |
+--------------------------------------------+--------------------------------------------------------+
| Unauthorized path traversal attempt        | Operation aborted immediately; SecurityException logged|
|                                            | to database; agent execution terminated.               |
+--------------------------------------------+--------------------------------------------------------+
```

---

## 6. Definition of Done (DoD) for the Factory MVP

A build of PatchPilot Factory is declared **COMPLETE and VERIFIED** when and only when all of the following conditions are met:

1. **End-to-End Execution:** The canonical Student Task Management prompt executes through all 6 agents from prompt to final documentation with 0 human intervention.
2. **Physical Artifact Existence:** All generated code files, configuration files, test scripts, and `README.md` physically exist on disk in the project workspace.
3. **Verified Passing Tests:** `pytest` executes via subprocess against the generated project files and exits with code 0.
4. **Self-Healing Demonstrated:** The system successfully detects a failing test case, invokes the Debugging Agent, applies a patch, and verifies the fix on re-test.
5. **Contract Compliance:** 100% of inter-agent data transfers pass Pydantic v2 validation and are recorded in SQLite.
6. **Zero Host Contamination:** All operations are strictly confined to `workspaces/{project_id}/`. Project 1 (`D:\COLLEGE\patchpilot`) remains completely untouched.
7. **Offline Test Suite:** The PatchPilot Factory backend test suite runs offline (`pytest -m "not live"`) with 100% passing tests.
