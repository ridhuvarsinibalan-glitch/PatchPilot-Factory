# PatchPilot Factory — Product Requirements Document (PRD)

> **Document Version:** 1.0.0  
> **Target Project:** `D:\COLLEGE\patchpilot-factory` (Project 2)  
> **Organization:** AIVAR Innovations  
> **Status:** APPROVED & BASELINED  
> **Author:** Senior Product Analyst & AI Systems Architect  
> **Date:** 2026-11-30  

---

## 1. Product Overview & Vision

**PatchPilot Factory** is an autonomous, agentic software development ecosystem designed to transform high-level natural language application concepts into fully realized, tested, debugged, and documented software projects.

Unlike single-agent coding assistants or conversational chatbots that emit disjointed snippets of code into a chat window, PatchPilot Factory operates as an **autonomous multi-agent assembly line**. It models the traditional Software Development Life Cycle (SDLC) through a team of specialized, role-bounded AI agents coordinated by an event-driven **Central Orchestrator**. 

The factory takes a single plain-English prompt (e.g., *"Build a student task management web application with deadlines and priority filtering"*), decomposes the problem into formal requirements, synthesizes an architectural blueprint, generates production-quality source files inside an isolated workspace, executes real automated tests via local subprocesses, autonomously diagnoses and repairs test failures through a bounded self-healing loop, and produces comprehensive developer documentation.

### 1.1 Core Value Proposition
- **End-to-End Autonomous Delivery:** Bridges the chasm between raw prompt and runnable project without requiring human copy-pasting of code snippets.
- **Strict Role Specialization:** Prevents cognitive overload by restricting each agent (Requirements, Architecture, Coding, Testing, Debugging, Documentation) to its specific SDLC domain.
- **True Verification & Self-Healing:** Never simulates or hallucinates test results. Tests are executed against real runtimes, and actual failure traces guide automated repairs.
- **Enterprise-Grade Safety:** Hard sandboxing, path traversal prevention, command allowlisting, and bounded retry loops prevent runaway execution or workstation compromise.

---

## 2. Problem Statement & Strategic Rationale

### 2.1 Current Industry & Academic Pain Points
1. **Chatbot Code Fragmentation:** Standard LLM chats output raw markdown blocks. Users must manually determine folder structures, create files, resolve imports, and install dependencies.
2. **Hallucinated Correctness:** General-purpose LLMs frequently claim generated code is functional without executing or validating it against syntax, runtime, or logic constraints.
3. **Fragile Debugging Workflows:** When generated code fails, developers must manually copy error stack traces back and forth between terminal and chat, leading to lost context and repetitive hallucinated fixes.
4. **Context Saturation in Monolithic Agents:** Attempting to handle requirements, architecture, coding, testing, and documentation in a single prompt or single-agent conversation window leads to context overflow, degraded instruction following, and missed architectural constraints.

### 2.2 The PatchPilot Factory Solution
PatchPilot Factory eliminates these bottlenecks by introducing an explicit **State Machine Orchestrator** managing six specialized agents. Agents communicate exclusively via **strictly validated, strongly typed Pydantic contracts**, ensuring that every SDLC phase produces deterministic, machine-readable artifacts that feed cleanly into downstream stages.

---

## 3. Product Objectives & Success Metrics

| Objective ID | Strategic Objective | Target Key Result (KR) |
|---|---|---|
| **OBJ-1** | **Autonomous Greenfield Project Generation** | Convert a natural language prompt into a structured, runnable project within 180 seconds. |
| **OBJ-2** | **Zero-Hallucination Testing** | 100% of reported test results must be derived from actual subprocess test runner outputs (e.g., `pytest`). |
| **OBJ-3** | **Autonomous Fault Correction** | Resolve at least 70% of standard runtime/logic errors autonomously via the bounded Debug-Retest loop (maximum 3 retries). |
| **OBJ-4** | **System Determinism & Traceability** | 100% of inter-agent data handoffs must be validated against formal Pydantic v2 schemas and persisted in SQLite. |
| **OBJ-5** | **Strict Host Workstation Safety** | 0 unauthorized file access events outside designated project workspaces; 0 execution of un-allowlisted shell commands. |

---

## 4. Target Personas & User Journeys

### 4.1 Target Personas

```
+----------------------------------------------------------------------------------------------------+
|                                      TARGET USER PERSONAS                                          |
+----------------------------------------------------------------------------------------------------+
| 1. Student / Academic Researcher                                                                   |
|    - Goal: Rapidly scaffold working software prototypes for coursework, capstones, and viva.     |
|    - Pain Point: Struggling with boilerplate, project structuring, and automated test setup.       |
|    - Need: Clear architecture explanations, runnable test suites, and comprehensive documentation.|
+----------------------------------------------------------------------------------------------------+
| 2. Full-Stack Software Engineer                                                                    |
|    - Goal: Automate repetitive boilerplate and greenfield microservice scaffolding.               |
|    - Pain Point: Spending hours setting up directory trees, CRUD routes, schemas, and basic tests.|
|    - Need: Clean, idiomatic, PEP8-compliant code adhering to modern architectural patterns.       |
+----------------------------------------------------------------------------------------------------+
| 3. Technical Evaluator / Viva Examiner                                                             |
|    - Goal: Inspect the agentic decision-making process, state transitions, and safety boundaries. |
|    - Pain Point: Black-box AI systems that claim success without demonstrable execution evidence.  |
|    - Need: Full telemetry, state machine visibility, test logs, and reproducible local artifacts.  |
+----------------------------------------------------------------------------------------------------+
```

### 4.2 Primary User Journeys

#### Journey 1: Happy-Path Greenfield Generation (Autonomous)
1. **Initiation:** The user navigates to the PatchPilot Factory web interface and enters a prompt: *"Create a student task management application with FastAPI, SQLite, deadline tracking, and pytest coverage."*
2. **Requirements Phase:** The Central Orchestrator transitions to `REQUIREMENTS_ANALYSIS`. The Requirements Agent parses the prompt into functional requirements, non-functional requirements, user stories, and acceptance criteria.
3. **Architecture Phase:** The Orchestrator validates the requirements and routes them to the Architecture Agent (`ARCHITECTURE_DESIGN`). The agent designs modular components, defines data models, selects the FastAPI+SQLite stack, and specifies a strict directory layout.
4. **Code Generation Phase:** The Orchestrator transitions to `CODE_GENERATION`. The Coding Agent invokes filesystem tools (`write_file`) to write all source modules, dependencies (`requirements.txt`), and test files into `workspaces/{project_id}/`.
5. **Automated Testing Phase:** The Orchestrator enters `TESTING`. The Testing Agent triggers `pytest` via the safe execution engine. All tests pass on the first run.
6. **Documentation Phase:** The Orchestrator transitions to `DOCUMENTATION`. The Documentation Agent reads the workspace code, architecture schema, and test report, generating a production-ready `README.md` and setup guide.
7. **Completion:** The Orchestrator transitions to `COMPLETED`. The UI unlocks the project explorer, displaying file trees, passing test summaries, and documentation.

#### Journey 2: Self-Healing Debug-Retest Cycle (Error Recovery)
1. **Initial Execution:** Steps 1 through 4 proceed as above.
2. **Test Failure Detection:** During the `TESTING` phase, the Testing Agent executes `pytest`. Two test cases fail with `HTTP 422 Unprocessable Entity` due to a Pydantic schema validation mismatch in the task creation endpoint.
3. **Hand-off to Debugger:** The Orchestrator evaluates the test failure and transitions the workflow to `DEBUGGING` (Cycle 1 of 3).
4. **Root Cause Analysis & Patching:** The Debugging Agent ingests the error traceback, locates the faulty Pydantic model in the generated source code, calculates the minimal diff, and uses filesystem tools to apply the patch.
5. **Verification Retest:** The Orchestrator transitions to `RETESTING`. The Testing Agent re-runs `pytest`. Both previously failing tests now pass.
6. **Handoff to Documentation:** The Orchestrator notes successful resolution and proceeds to `DOCUMENTATION`.

---

## 5. Main Use Cases

### UC-1: End-to-End Application Generation from Single Prompt
- **Primary Actor:** User / Developer
- **Preconditions:** Backend server running, valid Google Gemini API key configured, workspace disk space available (> 100 MB).
- **Trigger:** User submits a prompt on the dashboard.
- **Main Flow:**
  1. System creates a unique `project_id` and initial database record with state `CREATED`.
  2. Orchestrator initializes `workspaces/{project_id}/`.
  3. System sequentially executes Requirements, Architecture, Coding, and Testing agents.
  4. Real-time telemetry is streamed via Server-Sent Events (SSE) to the frontend.
  5. Project completes and renders generated files, test reports, and README in the UI.
- **Postconditions:** Working, tested application files stored on disk in the project workspace.

### UC-2: Autonomous Test-Driven Debugging & Repair Loop
- **Primary Actor:** System (Central Orchestrator)
- **Preconditions:** Coding Agent has generated files; Testing Agent reports one or more test failures (`exit_code != 0`).
- **Trigger:** Orchestrator detects `passed == false` in `TestExecutionReport`.
- **Main Flow:**
  1. Orchestrator checks retry counter (`retry_count < 3`).
  2. Orchestrator packages failure logs, test code, and source files into a `DebuggingTask` and invokes Debugging Agent.
  3. Debugging Agent identifies root cause, generates patch plan, and applies changes to source files.
  4. Orchestrator increments retry counter and triggers Testing Agent (`RETESTING`).
  5. If all tests pass, loop terminates and workflow advances to `DOCUMENTATION`.
  6. If tests still fail and `retry_count == 3`, Orchestrator marks workflow as `FAILED` with detailed diagnostic logs.
- **Postconditions:** Either the defects are resolved and verified, or a transparent diagnostic report is generated.

### UC-3: Interactive Artifact Inspection & Manual Re-generation
- **Primary Actor:** User / Evaluator
- **Preconditions:** Project workflow has reached `COMPLETED` or `FAILED`.
- **Trigger:** User clicks on an SDLC stage node in the UI timeline or opens a generated file in the code viewer.
- **Main Flow:**
  1. Frontend requests artifact details from `/api/projects/{id}/artifacts/{stage}`.
  2. Backend returns the validated JSON schema payload and markdown representations.
  3. User reviews generated code in the read-only Monaco editor and reviews execution logs.
- **Postconditions:** User gains full transparency into how the AI agents arrived at the final solution.

### UC-4: Project Export & Local Workspace Execution
- **Primary Actor:** User
- **Preconditions:** Project workflow has completed.
- **Trigger:** User initiates local testing or exports the generated directory.
- **Main Flow:**
  1. User inspects generated workspace path: `D:\COLLEGE\patchpilot-factory\workspaces\{project_id}`.
  2. User opens the terminal in the workspace and runs standard virtual environment commands (`pip install -r requirements.txt && pytest`).
  3. Application runs identically outside the factory harness.
- **Postconditions:** Complete portability and independence from the factory host.

---

## 6. Functional Requirements Catalogue

### 6.1 Project Management Subsystem
| Requirement ID | Description | Responsible Component | Priority | Dependencies | Acceptance Criteria |
|---|---|---|---|---|---|
| **FR-001** | System shall accept a natural-language project description (10 to 2,000 characters). | Project Router / API | P0 | None | Validates prompt length; rejects empty or whitespace-only inputs with HTTP 422. |
| **FR-002** | System shall assign a unique UUIDv4 `project_id` and initialize isolated workspace directory. | Workspace Manager | P0 | FR-001 | Directory `workspaces/{project_id}` is created on disk; initial DB record inserted. |
| **FR-003** | System shall persist all project metadata, state history, and agent metrics in SQLite. | Database Service | P0 | FR-002 | Project record contains name, prompt, status, created_at, updated_at. |
| **FR-004** | System shall list all historical projects with status, timestamps, and test outcomes. | Project Router / API | P1 | FR-003 | GET `/api/projects` returns paginated list of projects ordered by creation date descending. |

### 6.2 Requirements Analysis Subsystem
| Requirement ID | Description | Responsible Component | Priority | Dependencies | Acceptance Criteria |
|---|---|---|---|---|---|
| **FR-005** | Requirements Agent shall analyze user prompt and extract functional and non-functional requirements. | Requirements Agent | P0 | FR-002 | Produces at least 3 discrete functional requirements and 2 non-functional requirements. |
| **FR-006** | Requirements Agent shall formulate user stories with clear "As a / I want / So that" format. | Requirements Agent | P0 | FR-005 | Emits minimum 2 user stories mapped to target user personas. |
| **FR-007** | Requirements Agent shall identify missing, ambiguous, or risky requirements and supply sensible defaults. | Requirements Agent | P0 | FR-005 | Assumptions list populated; no blocking prompts unless input is completely unintelligible. |
| **FR-008** | Requirements Agent shall output a structured `RequirementsSpecification` adhering to Pydantic schema. | Requirements Agent | P0 | FR-005, FR-007 | Validated against `RequirementsSpecification` model; serialized to DB and JSON artifact. |

### 6.3 Architecture & Design Subsystem
| Requirement ID | Description | Responsible Component | Priority | Dependencies | Acceptance Criteria |
|---|---|---|---|---|---|
| **FR-009** | Architecture Agent shall ingest `RequirementsSpecification` and select an appropriate technology stack. | Architecture Agent | P0 | FR-008 | Recommends standard lightweight Python/FastAPI/SQLite or Node stack appropriate for greenfield. |
| **FR-010** | Architecture Agent shall define component modular topology (controllers, services, models, tests). | Architecture Agent | P0 | FR-009 | Specifies explicit module boundaries and separation of concerns. |
| **FR-011** | Architecture Agent shall define complete directory structure and file manifest. | Architecture Agent | P0 | FR-010 | Generates list of relative file paths with purpose and blueprint specifications. |
| **FR-012** | Architecture Agent shall output a validated `ArchitectureSpecification` Pydantic artifact. | Architecture Agent | P0 | FR-011 | Schema passes Pydantic validation; stored as immutable architectural baseline. |

### 6.4 Code Generation Subsystem
| Requirement ID | Description | Responsible Component | Priority | Dependencies | Acceptance Criteria |
|---|---|---|---|---|---|
| **FR-013** | Coding Agent shall read `RequirementsSpecification` and `ArchitectureSpecification`. | Coding Agent | P0 | FR-012 | Ingests both specifications as strict context constraints. |
| **FR-014** | Coding Agent shall generate syntactically valid source files conforming to the file manifest. | Coding Agent | P0 | FR-013 | Files are written to disk using safe filesystem tools (`write_file`); 0 syntax errors. |
| **FR-015** | Coding Agent shall generate dependency specification files (`requirements.txt` or `package.json`). | Coding Agent | P0 | FR-014 | Dependency file contains explicit package versions compatible with environment. |
| **FR-016** | Coding Agent shall enforce workspace path boundaries on all file write operations. | Filesystem Sandbox | P0 | FR-014 | Attempts to write outside `workspaces/{project_id}` are blocked with `SecurityException`. |
| **FR-017** | Coding Agent shall emit a `GeneratedProjectArtifacts` manifest detailing all generated files. | Coding Agent | P0 | FR-014 | Manifest contains file paths, sizes, and line counts; total file count >= architecture plan. |

### 6.5 Automated Testing Subsystem
| Requirement ID | Description | Responsible Component | Priority | Dependencies | Acceptance Criteria |
|---|---|---|---|---|---|
| **FR-018** | Testing Agent shall generate comprehensive unit and integration test cases based on requirements. | Testing Agent | P0 | FR-017 | Generates tests covering positive flows, edge cases, and error conditions. |
| **FR-019** | Testing Agent shall execute tests using local test runners (`pytest`) via safe subprocess execution. | Execution Engine | P0 | FR-018 | Subprocess is executed in workspace with timeout (30s) and captured stdout/stderr. |
| **FR-020** | Testing Agent shall parse test runner output to extract passed, failed, and error counts. | Testing Agent | P0 | FR-019 | Accurately extracts numeric counts; captures traceback details for every failure. |
| **FR-021** | Testing Agent shall output a structured `TestExecutionReport` artifact. | Testing Agent | P0 | FR-020 | Schema contains boolean `success`, `total`, `passed`, `failed`, `duration_seconds`, and failure list. |

### 6.6 Self-Healing Debugging Subsystem
| Requirement ID | Description | Responsible Component | Priority | Dependencies | Acceptance Criteria |
|---|---|---|---|---|---|
| **FR-022** | Debugging Agent shall be invoked automatically by the Orchestrator when `TestExecutionReport.success == false`. | Central Orchestrator | P0 | FR-021 | Triggered only on genuine test failures; skipped when tests pass. |
| **FR-023** | Debugging Agent shall analyze failure tracebacks, pinpoint faulty files, and formulate a patch plan. | Debugging Agent | P0 | FR-022 | Produces structured root-cause explanation and proposed code modifications. |
| **FR-024** | Debugging Agent shall apply targeted fixes to workspace files using filesystem tools. | Debugging Agent | P0 | FR-023 | Modifies only necessary files; logs file paths and code modifications. |
| **FR-025** | Debugging Agent shall enforce a strict loop ceiling of maximum 3 retry attempts per project. | Central Orchestrator | P0 | FR-024 | Terminates loop if failure persists after 3rd attempt; transitions workflow to `FAILED`. |

### 6.7 Documentation Generation Subsystem
| Requirement ID | Description | Responsible Component | Priority | Dependencies | Acceptance Criteria |
|---|---|---|---|---|---|
| **FR-026** | Documentation Agent shall inspect project requirements, architecture, generated code, and test logs. | Documentation Agent | P0 | FR-021 | Gathers context across all prior stages without re-running LLM generation. |
| **FR-027** | Documentation Agent shall generate a comprehensive `README.md` in the project root. | Documentation Agent | P0 | FR-026 | Contains project title, description, architecture overview, setup, running, and testing commands. |
| **FR-028** | Documentation Agent shall emit a structured `ProjectDocumentation` artifact. | Documentation Agent | P0 | FR-027 | Schema contains API documentation, environment variables, known limitations, and test summary. |

### 6.8 Orchestration & State Machine Subsystem
| Requirement ID | Description | Responsible Component | Priority | Dependencies | Acceptance Criteria |
|---|---|---|---|---|---|
| **FR-029** | Orchestrator shall maintain explicit workflow state machine with 11 discrete states. | Central Orchestrator | P0 | FR-002 | States: `CREATED`, `REQUIREMENTS_ANALYSIS`, `ARCHITECTURE_DESIGN`, `CODE_GENERATION`, `TESTING`, `DEBUGGING`, `RETESTING`, `DOCUMENTATION`, `COMPLETED`, `FAILED`, `CANCELLED`. |
| **FR-030** | Orchestrator shall enforce sequential state transitions and reject invalid out-of-order transitions. | Central Orchestrator | P0 | FR-029 | Transition table strictly enforced; invalid transition raises `InvalidStateTransitionError`. |
| **FR-031** | Orchestrator shall validate all inter-agent data handoffs against Pydantic schemas prior to state change. | Central Orchestrator | P0 | FR-030 | Validation failure halts workflow and marks step as `FAILED` with schema errors. |
| **FR-032** | Orchestrator shall record all state transitions, agent execution times, and token usage in SQLite. | Database Service | P0 | FR-030 | Transition audit log queryable by project ID; captures timestamps and trigger events. |
| **FR-033** | Orchestrator shall support user-initiated cancellation of in-flight workflows. | Central Orchestrator | P1 | FR-029 | Sets state to `CANCELLED`; terminates running child subprocesses gracefully. |

### 6.9 User Interface & Telemetry Subsystem
| Requirement ID | Description | Responsible Component | Priority | Dependencies | Acceptance Criteria |
|---|---|---|---|---|---|
| **FR-034** | UI shall provide real-time visual progress of the multi-agent pipeline via SSE. | Frontend Pipeline View | P0 | FR-029 | Stage cards update dynamically (idle, running, success, failure) without page reload. |
| **FR-035** | UI shall display terminal execution logs and agent thought processes in a live console panel. | Frontend Telemetry Panel | P0 | FR-034 | Streams stdout, stderr, and agent status messages in real-time. |
| **FR-036** | UI shall provide a multi-tab file explorer and syntax-highlighted code viewer for generated projects. | Frontend Artifact Viewer | P0 | FR-017 | Displays directory tree; clicking file loads content into Monaco editor. |

---

## 7. Non-Functional Requirements Catalogue

### 7.1 Performance
| ID | Category | Description | Target Metric | Verification Method |
|---|---|---|---|---|
| **NFR-001** | Prompt Processing | Time to generate structured requirements from initial prompt. | < 20 seconds | Automated timestamp logging in DB. |
| **NFR-002** | Test Execution Timeout | Subprocess test runner execution must be hard-capped. | Hard limit 30 seconds | Subprocess execution wrapper with `TimeoutExpired`. |
| **NFR-003** | End-to-End Duration | Total execution time for greenfield project (happy path). | < 180 seconds | Automated benchmark runner across reference prompts. |

### 7.2 Reliability & Fault Tolerance
| ID | Category | Description | Target Metric | Verification Method |
|---|---|---|---|---|
| **NFR-004** | LLM API Failover | Graceful failover across Gemini model tiers (`gemini-2.5-flash`, `gemini-2.0-flash`). | 100% failover success on 429/503 | Unit tests simulating rate limit responses. |
| **NFR-005** | Bounded Self-Healing | Prevent infinite debug loops when an error cannot be resolved. | Max 3 retry cycles | State machine guard assertions in test suite. |
| **NFR-006** | State Persistence | System crash recovery must retain all completed stage artifacts. | 0 data loss for completed stages | SQLite transaction commit after each state transition. |

### 7.3 Security & Isolation
| ID | Category | Description | Target Metric | Verification Method |
|---|---|---|---|---|
| **NFR-007** | Filesystem Sandboxing | Filesystem operations must be strictly confined to `workspaces/{project_id}`. | 0 unauthorized path escapes | Path traversal unit tests (`../`, absolute paths, symlinks). |
| **NFR-008** | Command Allowlisting | Only explicitly allowlisted test runner binaries permitted (`pytest`, `python`, `npm`). | Block 100% non-allowlisted commands | Subprocess safety policy validation tests. |
| **NFR-009** | Secret Protection | API keys must never be logged, leaked in SSE, or written into generated files. | 0 key occurrences in logs or code | Automated regex scan across all artifacts and DB logs. |
| **NFR-010** | Execution Sandboxing | Subprocess commands execute with restricted environment and no shell elevation. | `shell=False` exclusively | Subprocess argument audit across backend codebase. |

### 7.4 Maintainability & Architecture
| ID | Category | Description | Target Metric | Verification Method |
|---|---|---|---|---|
| **NFR-011** | Decoupled Architecture | Agent logic must be completely decoupled from HTTP transport and UI presentation. | Agents callable via CLI or script | Headless runner integration tests. |
| **NFR-012** | Strongly-Typed Contracts | All agent inputs, outputs, and state models must use Pydantic v2. | 100% schema coverage | Static type check (`mypy` / Pydantic validation). |

### 7.5 Usability & Accessibility
| ID | Category | Description | Target Metric | Verification Method |
|---|---|---|---|---|
| **NFR-013** | Status Transparency | Current active agent and workflow status must always be evident to the user. | UI status latency < 500ms | SSE event delivery timing audit. |
| **NFR-014** | Actionable Error Reporting | Failed runs must clearly explain why failure occurred and which agent was responsible. | Detailed error message in UI | UI error state inspection during simulated failure runs. |

### 7.6 Testability
| ID | Category | Description | Target Metric | Verification Method |
|---|---|---|---|---|
| **NFR-015** | Offline Test Suite | Complete backend test suite must execute offline using mocked LLM responses. | 100% offline passing tests | `pytest -m "not live"` in sandboxed environment. |
| **NFR-016** | Live Verification Separation | Live LLM tests must be strictly quarantined under `-m live` marker. | Default test run requires no API key | Verified pytest test collection and execution. |

---

## 8. System Constraints & Technical Assumptions

### 8.1 Environmental Constraints (Verified in Section 1)
- **Host OS:** Windows 11 Build 10.0.26300 AMD64 (NTFS filesystem, case-insensitive paths).
- **Python Runtime:** Python 3.13.15 64-bit at `D:\DELL UZER\Program Files\python\python.exe`.
- **Node.js Runtime:** Node.js v24.18.0 / npm 11.16.0.
- **Available Disk Space:** ~55.49 GB available on drive `D:`.
- **Network / SSL Architecture:** Direct REST transport using Python standard library `urllib.request` must be used for Gemini API communication to bypass Python 3.13 Windows SSL EOF bugs identified in Project 1.

### 8.2 Architectural Assumptions
1. Greenfield project generation is primarily targeted at modern, lightweight Python (FastAPI / SQLite / Pytest) or TypeScript/Node backends, enabling fast automated verification within the 30-second execution window.
2. The user has access to a valid Google Gemini API key with active quota.
3. Tests are run locally on the host machine using Python subprocesses rather than heavy Docker containers to minimize initialization overhead and memory consumption on the single workstation.

---

## 9. Scope Boundaries & Out-of-Scope Features

```
+----------------------------------------------------------------------------------------------------+
|                                      SCOPE BOUNDARIES MATRIX                                       |
+----------------------------------------------------------------------------------------------------+
| IN SCOPE (P0 MVP)                                 | OUT OF SCOPE (DEFERRED TO P1 / P2)             |
+---------------------------------------------------+------------------------------------------------+
| - Single natural language prompt input            | - Multi-turn conversational requirements chat  |
| - 6 specialized agents + Central Orchestrator     | - Heavy SentenceTransformers / FAISS RAG       |
| - Deterministic state machine (11 states)         | - Docker containerization of workspaces        |
| - Strictly validated Pydantic v2 handoffs         | - Multi-cloud deployment pipelines (AWS, GCP)  |
| - Isolated workspace directory per project        | - Git repo cloning of large existing codebases |
| - Real local subprocess test execution (pytest)   | - Non-deterministic parallel agent swarms      |
| - Bounded debug-retest loop (max 3 retries)       | - Paid commercial LLM integrations (OpenAI/Anth)|
| - Automated README and documentation generation   | - Visual drag-and-drop workflow designer       |
| - SSE real-time telemetry streaming to UI         | - User authentication / multi-tenant RBAC      |
+----------------------------------------------------------------------------------------------------+
```

### 9.1 Rationale for RAG Exclusion from MVP
Project 1 utilized a local SentenceTransformers and FAISS vector store to index an existing workspace for semantic code search. In Project 2, the core objective is **greenfield project generation** (creating new applications from scratch). Injecting a 1.5 GB PyTorch/FAISS embedding stack into the initial workflow adds significant memory and cold-start overhead without providing architectural value for greenfield synthesis. RAG is deferred to P2 for scenarios involving incremental refactoring of legacy codebases.
