# PatchPilot Factory — Multi-Agent System Architecture

> **Document Version:** 1.0.0  
> **Target Project:** `D:\COLLEGE\patchpilot-factory` (Project 2)  
> **Organization:** AIVAR Innovations  
> **Status:** ARCHITECTURE BASELINED  
> **Author:** Senior Multi-Agent Systems Architect & Backend Architect  
> **Date:** 2026-11-30  

---

## 1. High-Level System Architecture & Layered Topology

PatchPilot Factory is architected as an **autonomous, centralized multi-agent software development ecosystem**. 

Rather than treating AI agents as autonomous entities that chat loosely or execute unmonitored code in an unstructured swarm, the architecture employs a **layered, contract-governed pipeline** supervised by a deterministic **Central Orchestrator**. 

The system comprises six distinct architectural layers designed to ensure strict separation of concerns, complete testability, sandboxed filesystem safety, and real-time observability.

```mermaid
flowchart TD
    subgraph L1["Layer 1: Presentation Layer (React + Tailwind + Monaco)"]
        UI_Dash["Project Dashboard & Prompt Input"]
        UI_Stepper["Live Pipeline Stepper (SSE)"]
        UI_Terminal["Real-Time Activity Console"]
        UI_Explorer["Workspace File Explorer"]
        UI_Editor["Monaco Code & Diff Viewer"]
    end

    subgraph L2["Layer 2: API Layer (FastAPI Application)"]
        API_Projects["/api/projects (CRUD & Launch)"]
        API_Workflow["/api/projects/{id}/workflow (State Control)"]
        API_Artifacts["/api/projects/{id}/artifacts (JSON & Code)"]
        API_SSE["/api/projects/{id}/events (SSE Stream)"]
    end

    subgraph L3["Layer 3: Orchestration Layer (State Machine Governance)"]
        Orch_Engine["Deterministic Python State Machine"]
        Orch_Scheduler["Sequential Agent Scheduler"]
        Orch_Validator["Contract & Pydantic Handoff Validator"]
        Orch_Loop["Self-Healing Debug / Retest Loop (Max 3)"]
    end

    subgraph L4["Layer 4: Agent Layer (Specialized SDLC Agents)"]
        Agent_Reqs["1. Requirements Analysis Agent"]
        Agent_Arch["2. Architecture Design Agent"]
        Agent_Code["3. Software Coding Agent"]
        Agent_Test["4. Automated Testing Agent"]
        Agent_Debug["5. Self-Healing Debugging Agent"]
        Agent_Docs["6. Technical Documentation Agent"]
    end

    subgraph L5["Layer 5: Shared Services Layer"]
        Service_LLM["Centralized Gemini REST Service (Urllib + Failover)"]
        Service_Prompt["Role-Based Prompt Manager"]
        Service_Tool["Tool Registry & Dispatcher (RBAC Enforced)"]
        Service_Workspace["Workspace Manager (Path Traversal Guard)"]
        Service_Command["Safe Command Subprocess Runner (pytest whitelist)"]
    end

    subgraph L6["Layer 6: Persistence Layer (SQLite + Filesystem)"]
        DB_SQLite[("SQLite Database (app.db)\nProjects, States, Logs, Artifacts")]
        FS_Workspace["Physical Workspace (workspaces/{project_id}/)\nGenerated Source, Tests, .patchpilot/"]
    end

    %% Cross-layer interactions
    L1 <-->|"HTTP REST / SSE Streaming"| L2
    L2 <-->|"Internal Service Invocation"| L3
    L3 <-->|"Structured Tasks & Context"| L4
    L4 <-->|"Tool Execution & LLM Invocations"| L5
    L3 <-->|"Audit Logs, State Transactions"| L6
    L5 <-->|"Sandboxed I/O & Subprocess Runtimes"| L6
```

---

## 2. Layer Responsibilities & Communication Boundaries

### 2.1 Layer 1: Presentation Layer
- **Technology:** React 18, TypeScript, Tailwind CSS, Monaco Editor, Lucide Icons.
- **Responsibilities:**
  - Ingests natural-language application prompts from the user.
  - Subscribes to real-time Server-Sent Events (`/api/projects/{id}/events`) to update pipeline step statuses without polling.
  - Streams execution logs, agent internal reasoning summaries, and terminal outputs to an active telemetry console.
  - Displays generated project file trees and renders read-only syntax-highlighted code files in Monaco editor tabs.
  - Provides inspection dialogs for intermediate JSON artifacts (`requirements.json`, `architecture.json`, `test_report.json`).
- **Communication Boundary:** Communicates strictly with Layer 2 via standard HTTP JSON requests and unilateral SSE event streams. Never interacts directly with agents, tools, or SQLite.

### 2.2 Layer 2: API Layer
- **Technology:** FastAPI, Uvicorn (ASGI), Pydantic v2 schemas.
- **Responsibilities:**
  - Validates all incoming client payloads (e.g., prompt length, character sanitization).
  - Exposes REST endpoints for project creation, workflow cancellation, artifact retrieval, and history browsing.
  - Manages asynchronous SSE connection lifecycles, broadcasting backend events to connected browser clients.
  - Translates internal domain exceptions into clean HTTP status codes (400, 404, 422, 500).
- **Communication Boundary:** Acts as the entry gateway to the backend. Calls Layer 3 (Orchestration Layer) to initialize and trigger workflows.

### 2.3 Layer 3: Orchestration Layer
- **Technology:** Pure Python deterministic state machine, Asyncio, Pydantic v2.
- **Responsibilities:**
  - Enforces the 11-state SDLC lifecycle (`CREATED` to `COMPLETED`/`FAILED`).
  - Maintains custody of the in-memory and database-backed `ProjectContext`.
  - Dispatches tasks sequentially to agents in Layer 4 based on explicit state transitions.
  - Intercepts and validates all inter-agent data handoffs against Pydantic schemas prior to state advancement.
  - Coordinates the self-healing debug loop, incrementing retry counters and tripping the circuit breaker upon reaching the 3-cycle limit.
  - Emits real-time lifecycle events to Layer 2 for SSE publishing.
- **Communication Boundary:** Invokes agents in Layer 4; reads/writes state transactions to Layer 6; uses Layer 5 for workspace initialization.

### 2.4 Layer 4: Agent Layer
- **Technology:** Modular Python agent classes implementing a uniform `BaseAgent` interface.
- **Responsibilities:**
  - Encapsulates specialized SDLC domain intelligence (Requirements, Architecture, Coding, Testing, Debugging, Documentation).
  - Translates structured inputs into role-specific system prompts.
  - Calls Layer 5 (Gemini Service) for structured reasoning and synthesis.
  - Executes approved operations via Layer 5 (Tool Dispatcher) within strict role boundaries.
  - Returns strictly typed, validated Pydantic artifacts to the Orchestrator.
- **Communication Boundary:** Agents **never** communicate with each other directly (no peer-to-peer messaging). All communication is mediated through the Orchestrator via strongly typed artifacts.

### 2.5 Layer 5: Shared Services Layer
- **Technology:** Standard library `urllib.request` (bypassing Windows Python 3.13 SSL EOF issues), Pydantic v2, Python `subprocess`, OS path validators.
- **Responsibilities:**
  - **Gemini LLM Service:** Single, centralized service managing API keys, connection pooling, model failover (`gemini-2.5-flash` to `gemini-2.0-flash`), and structured JSON response parsing.
  - **Tool Registry & Dispatcher:** Centralized registry defining tools (`read_file`, `write_file`, `list_files`, `search_code`, `run_command`); enforces Role-Based Access Control (RBAC) at dispatch time.
  - **Workspace Manager:** Creates, isolates, and monitors physical workspaces under `workspaces/{project_id}/`; enforces strict canonical path resolution to block path traversal.
  - **Command Execution Engine:** Executes subprocesses with allowlisting (`pytest` only), execution timeouts (30s), working directory binding, and output size limits (50 KB).
- **Communication Boundary:** Stateless or workspace-scoped services invoked by agents and the Orchestrator.

### 2.6 Layer 6: Persistence Layer
- **Technology:** SQLite 3 (via SQLAlchemy async / sync engine), Local NTFS Filesystem.
- **Responsibilities:**
  - Persists project records, workflow states, agent task executions, event logs, and artifact metadata.
  - Provides ACID transaction safety for state transitions.
  - Houses the physical project workspaces (`workspaces/{project_id}/`), including generated source code, dependency manifests (`requirements.txt`), test suites, and the `.patchpilot/` internal artifact cache.
- **Communication Boundary:** Written to by the Orchestrator, Workspace Manager, and Tool Dispatcher. Read by the API layer for client queries.

---

## 3. Detailed Internal Design of the Six Specialized Agents

All agents implement a uniform, predictable interface governed by the abstract base class:
```python
class BaseAgent(ABC):
    @abstractmethod
    async def execute(self, context: ProjectContext) -> AgentResult:
        """Executes the specialized agent task against the shared project context."""
        pass
```

```
+----------------------------------------------------------------------------------------------------+
|                                      AGENT PIPELINE DATAFLOW                                       |
+----------------------------------------------------------------------------------------------------+
|                                                                                                    |
|  [User Prompt]                                                                                     |
|        │                                                                                           |
|        ▼                                                                                           |
|  ┌─────────────────────────┐                                                                       |
|  │ 1. Requirements Agent   │  ──> Emits RequirementsSpecification                                  |
|  └─────────────────────────┘                                                                       |
|        │                                                                                           |
|        ▼                                                                                           |
|  ┌─────────────────────────┐                                                                       |
|  │ 2. Architecture Agent   │  ──> Emits ArchitectureSpecification (Tech Stack + File Manifest)     |
|  └─────────────────────────┘                                                                       |
|        │                                                                                           |
|        ▼                                                                                           |
|  ┌─────────────────────────┐                                                                       |
|  │ 3. Coding Agent         │  ──> Writes Source Files to Workspace (GeneratedProjectArtifacts)     |
|  └─────────────────────────┘                                                                       |
|        │                                                                                           |
|        ▼                                                                                           |
|  ┌─────────────────────────┐        ┌───────────────────────┐                                      |
|  │ 4. Testing Agent        │  ───>  │ All Tests Pass?       │                                      |
|  └─────────────────────────┘        └───────────────────────┘                                      |
|        ▲         │                            │                                                    |
|        │         │ Tests                      │ All Tests                                          |
|        │         │ Fail                       │ Pass                                               |
|        │         ▼                            ▼                                                    |
|  ┌─────────────────────────┐        ┌───────────────────────┐                                      |
|  │ 5. Debugging Agent      │        │ 6. Documentation Agent│  ──> Generates README.md             |
|  └─────────────────────────┘        └───────────────────────┘                                      |
|   (Max 3 Bounded Cycles)                      │                                                    |
|                                               ▼                                                    |
|                                     [Completed Project]                                            |
+----------------------------------------------------------------------------------------------------+
```

### 3.1 Requirements Analysis Agent

#### Execution Flow
`User Prompt` $\longrightarrow$ `Input Normalization` $\longrightarrow$ `Gemini Semantic Deconstruction` $\longrightarrow$ `Pydantic Schema Validation` $\longrightarrow$ `RequirementsSpecification`

#### Internal Components & Responsibilities
- **Prompt Sanitizer:** Trims whitespace, strips control characters, and verifies prompt length (10 to 4,000 chars).
- **Default Synthesizer:** If user prompt omits database type, authentication details, or UI constraints, the agent injects sensible industry-standard defaults (e.g., SQLite for local persistence, modular REST endpoints) rather than halting execution.
- **Ambiguity Resolver:** Detects conflicting requirements (e.g., "Must be completely offline" vs "Must sync with cloud") and resolves them toward the local-first architecture.
- **Contract Formatter:** Formats prompt into Gemini System Instructions requesting strict JSON schema output matching `RequirementsSpecification`.

#### Input & Output Schema
- **Input:** `context.request.prompt: str`, `context.project_id: str`.
- **Output:** `RequirementsSpecification` (overview, functional_requirements, non_functional_requirements, user_stories, domain_entities, assumptions).
- **Tool Access:** **NONE.** Pure semantic reasoning engine.

---

### 3.2 Architecture Agent

#### Execution Flow
`RequirementsSpecification` $\longrightarrow$ `Domain Modeling` $\longrightarrow$ `Technology Stack Selection` $\longrightarrow$ `Component Decomposition` $\longrightarrow$ `File Manifest Synthesis` $\longrightarrow$ `ArchitectureSpecification`

#### Internal Components & Responsibilities
- **Stack Selector:** Selects an appropriate, lightweight stack suitable for automated testing in the host Windows environment. Default: Python 3.13, FastAPI, SQLite, SQLAlchemy, Pytest.
- **Modular Decomposer:** Separates concerns into distinct layers: database configuration (`database.py`), data models (`models.py`), request/response schemas (`schemas.py`), business logic/routes (`main.py` or `routers/`), and automated tests (`test_main.py`).
- **File Manifest Builder:** Constructs an explicit, exhaustive list of relative file paths. Each entry specifies file purpose, expected exports, and dependencies.
- **Dynamic Adaptability:** Does **not** output a static, hardcoded architecture; dynamically sizes the file manifest (from single-file to multi-module) depending on project complexity specified in the requirements.

#### Input & Output Schema
- **Input:** `context.requirements: RequirementsSpecification`.
- **Output:** `ArchitectureSpecification` (architecture_style, technology_stack, file_manifest, data_models, api_endpoints).
- **Tool Access:** **NONE.** Pure structural design engine.

---

### 3.3 Coding Agent

#### Execution Flow
`ArchitectureSpecification` $\longrightarrow$ `Dependency Sequencing` $\longrightarrow$ `Iterative Module Synthesis` $\longrightarrow$ `Filesystem Tool Invocations` $\longrightarrow$ `AST Syntax Verification` $\longrightarrow$ `GeneratedProjectArtifacts`

#### Internal Components & Responsibilities
- **Dependency Graph Sequencer:** Orders file generation so foundational modules are generated first (e.g., `requirements.txt` $\rightarrow$ `database.py` $\rightarrow$ `models.py` $\rightarrow$ `schemas.py` $\rightarrow$ `main.py` $\rightarrow$ `test_main.py`).
- **Code Synthesizer:** Directs Gemini to produce complete, idiomatic, PEP8-compliant code. Strictly prohibits placeholders (`# TODO`, `pass`, `...`, `NotImplementedError`).
- **Safe Filesystem Writer:** Calls `write_file` tool exclusively through the Tool Dispatcher. Ensures parent directories are created automatically.
- **AST Validator:** Runs an internal Python `ast.parse()` check on all generated `.py` files immediately after writing to detect and report syntax errors before handoff.

#### Input & Output Schema
- **Input:** `context.requirements: RequirementsSpecification`, `context.architecture: ArchitectureSpecification`, `context.workspace_path: Path`.
- **Output:** `GeneratedProjectArtifacts` (manifest of created files, total files, size bytes, entry point).
- **Tool Access:** `read_file`, `write_file`, `list_files`, `search_code`. (Filesystem R/W confined strictly to `workspaces/{project_id}/`).

---

### 3.4 Testing Agent

#### Execution Flow
`Generated Project Workspace` $\longrightarrow$ `Test Suite Inspection` $\longrightarrow$ `Subprocess Test Runner Invocation` $\longrightarrow$ `Output Stream Parsing` $\longrightarrow$ `Telemetry Extraction` $\longrightarrow$ `TestExecutionReport`

#### Internal Components & Responsibilities
- **Test Runner Dispatcher:** Dispatches `pytest -v` via the safe subprocess runner (`subprocess.run(shell=False)`).
- **Execution Supervisor:** Enforces a hard **30-second execution timeout** and caps stdout/stderr capture at 50 KB to prevent memory exhaustion from infinite loops.
- **JUnit / Regex Output Parser:** Parses stdout to extract total, passed, and failed test counts, execution duration, and individual failure stack traces.
- **Zero-Simulation Policy:** Strictly forbidden from fabricating or hallucinating test outcomes. If the subprocess exits with non-zero or crashes, `TestExecutionReport.success` is set to `False` with the exact captured traceback.

#### Input & Output Schema
- **Input:** `context.workspace_path: Path`, `context.is_retest: bool`.
- **Output:** `TestExecutionReport` (success, exit_code, total_tests, passed_tests, failed_tests, duration_seconds, failures, raw_output).
- **Tool Access:** `read_file`, `write_file` (for supplementary test fixtures), `list_files`, `run_command` (whitelisted to `pytest` commands only).

---

### 3.5 Debugging Agent

#### Execution Flow
`TestExecutionReport (Failures)` $\longrightarrow$ `Traceback & Frame Analysis` $\longrightarrow$ `Source File Inspection` $\longrightarrow$ `Root Cause Isolation` $\longrightarrow$ `Surgical Patch Plan` $\longrightarrow$ `File Patching` $\longrightarrow$ `DebuggingReport`

#### Internal Components & Responsibilities
- **Traceback Deconstructer:** Parses Python stack frames to locate the exact failing file, line number, exception type (`HTTPException`, `ValidationError`, `KeyError`), and assertion failure.
- **Context Reader:** Uses `read_file` to inspect the faulty source file surrounding the failing lines.
- **Minimal Patch Synthesizer:** Instructs Gemini to formulate a minimal, targeted patch. Strictly forbids refactoring unrelated working code or rewriting the entire application.
- **Patch Applicator:** Writes the corrected code to disk via `write_file` and generates an audit of modified files and root cause explanations.
- **Retry Guard:** Operates under Orchestrator control, ensuring that cycle counters are checked before initiating work.

#### Input & Output Schema
- **Input:** `context.test_report: TestExecutionReport`, `context.architecture: ArchitectureSpecification`, `context.retry_count: int`.
- **Output:** `DebuggingReport` (iteration, failures_analyzed, root_cause_analysis, patch_plan, modified_files, status).
- **Tool Access:** `read_file`, `write_file`, `list_files`, `search_code`. (No command runner access).

---

### 3.6 Documentation Agent

#### Execution Flow
`All Accumulated Stage Artifacts` $\longrightarrow$ `Metadata Aggregation` $\longrightarrow$ `Markdown Document Synthesis` $\longrightarrow$ `README.md Write` $\longrightarrow$ `ProjectDocumentation`

#### Internal Components & Responsibilities
- **Context Aggregator:** Reads requirements, architecture models, generated file manifests, test results, and debugging history from `ProjectContext`.
- **Technical Writer:** Generates a comprehensive, professional `README.md` containing:
  - Project Title & High-Level Purpose.
  - Architecture overview and directory layout.
  - Prerequisites and installation commands (`pip install -r requirements.txt`).
  - Run commands (`uvicorn main:app --reload`).
  - API documentation with example curl requests and JSON payloads.
  - Verification & testing instructions (`pytest`).
  - Honest disclosure of known limitations or unresolved test failures.
- **File Writer:** Writes `README.md` directly to the root of `workspaces/{project_id}/README.md`.

#### Input & Output Schema
- **Input:** `context.requirements`, `context.architecture`, `context.test_report`, `context.debugging_history`, `context.workspace_path`.
- **Output:** `ProjectDocumentation` (title, description, architecture_summary, setup_and_installation, running_instructions, testing_summary, api_reference, known_limitations).
- **Tool Access:** `read_file`, `write_file` (`README.md` only), `list_files`.

---

## 4. Multi-Agent Scheduling & Sequential Collaboration Model

### 4.1 Sequential Execution Rationale
Software development is inherently staged and dependency-driven:
1. You cannot design software architecture without approved requirements.
2. You cannot generate code without a structural file manifest.
3. You cannot execute tests without physical source files on disk.
4. You cannot debug without real test failure tracebacks.
5. You cannot document a system without knowing its final, verified structure.

Therefore, PatchPilot Factory adopts a **deterministic, sequential scheduling model**. Uncontrolled agent swarms or non-deterministic parallel execution are explicitly rejected for the P0 MVP to prevent race conditions, context thrashing, and unnecessary token consumption.

### 4.2 Orchestration Flow & Handshake Protocol

```mermaid
sequenceDiagram
    autonumber
    participant Orch as Central Orchestrator
    participant Context as ProjectContext (Shared)
    participant Agent as Specialized Agent
    participant Gemini as Gemini LLM Service
    participant Tools as Tool Dispatcher
    participant DB as SQLite DB

    Orch->>Context: Get Current State & Stage Inputs
    Orch->>Agent: execute(context)
    
    rect rgb(240, 248, 255)
        Note over Agent,Gemini: Semantic Reasoning & Synthesis
        Agent->>Gemini: generate_structured(prompt, schema)
        Gemini-->>Agent: Validated Pydantic Payload
    end

    opt If Agent has Tool Permissions (Coding/Testing/Debug/Docs)
        rect rgb(255, 250, 240)
            Note over Agent,Tools: Physical Workspace Operations
            Agent->>Tools: dispatch(tool_name, args, agent_role)
            Tools-->>Agent: ToolResult (output / error)
        end
    end

    Agent-->>Orch: Return AgentResult (Pydantic Artifact)
    
    rect rgb(245, 255, 245)
        Note over Orch,DB: Validation & State Progression
        Orch->>Orch: Validate Artifact Schema
        Orch->>Context: Update Context with New Artifact
        Orch->>DB: Commit State Transition & Artifact Record
        Orch->>Orch: Advance State Machine
    end
```
