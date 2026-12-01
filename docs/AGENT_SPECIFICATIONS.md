# PatchPilot Factory — Agent Specifications Document

> **Document Version:** 1.0.0  
> **Target Project:** `D:\COLLEGE\patchpilot-factory` (Project 2)  
> **Organization:** AIVAR Innovations  
> **Status:** APPROVED & BASELINED  
> **Author:** Senior AI Systems Architect & Software Requirements Engineer  
> **Date:** 2026-11-30  

---

## 1. Architectural Paradigm: The Orchestrated Multi-Agent Assembly Line

PatchPilot Factory adopts a **Centralized Orchestrator Pattern** (Hub-and-Spoke) with discrete, single-responsibility specialized agents. 

Rather than deploying an unconstrained, peer-to-peer swarm where agents communicate nondeterministically and consume unbounded tokens, PatchPilot Factory models software engineering as a deterministic **assembly line**. The Central Orchestrator manages the workflow state machine, acts as the custody holder of the shared context, and enforces strict data contract validation across every handoff.

```
                                  +-----------------------+
                                  |  CENTRAL ORCHESTRATOR |
                                  |    (State Machine)    |
                                  +-----------+-----------+
                                              |
      +--------------------+------------------+------------------+--------------------+
      |                    |                  |                  |                    |
+-----v------+      +------v-----+      +-----v------+     +-----v------+      +------v-----+
| 1. REQS    | ---> | 2. ARCH    | ---> | 3. CODING  | --> | 4. TESTING | <--> | 5. DEBUG   |
|   AGENT    |      |   AGENT    |      |   AGENT    |     |   AGENT    |      |   AGENT    |
+------------+      +------------+      +------------+     +-----+------+      +------------+
                                                                 |
                                                           +-----v------+
                                                           | 6. DOCS    |
                                                           |   AGENT    |
                                                           +------------+
```

### 1.1 Tool Access Control & Principle of Least Privilege (RBAC)
To prevent unintended actions or security compromises, each agent is granted only the exact subset of tools required to fulfill its specific responsibilities:

| Agent Name | `list_files` | `read_file` | `write_file` | `search_code` | `run_command` | Access Classification |
|---|---|---|---|---|---|---|
| **Central Orchestrator** | Yes | Yes | Internal | Yes | No | Governance & Routing |
| **1. Requirements Agent** | No | No | No | No | No | Pure Semantic Reasoner (No tools) |
| **2. Architecture Agent** | No | No | No | No | No | Pure Structural Designer (No tools) |
| **3. Coding Agent** | Yes | Yes | Yes | Yes | No | Workspace Author (Filesystem R/W) |
| **4. Testing Agent** | Yes | Yes | Yes (test files) | Yes | **Yes (`pytest` only)** | Test Engineer (R/W + Runner) |
| **5. Debugging Agent** | Yes | Yes | Yes (patching) | Yes | No | Patch Engineer (Filesystem R/W) |
| **6. Documentation Agent**| Yes | Yes | Yes (`README.md`)| Yes | No | Technical Writer (Filesystem R/W) |

---

## 2. Central Orchestrator Specification

### 2.1 Role & Core Responsibilities
The Central Orchestrator is the supervisory engine of the factory. It does not generate code or write documentation directly; instead, it coordinates agents, manages the database state machine, monitors execution timeouts, routes structured payloads, and enforces the bounded self-healing cycle.

- **Lifecycle Governance:** Receives user prompt, creates project workspace, and transitions project through SDLC states.
- **Contract Enforcement:** Validates that each agent's output strictly adheres to its designated Pydantic schema before passing it to the downstream agent.
- **Loop & Circuit Breaker Control:** Monitors the testing/debugging loop, enforcing a hard limit of **maximum 3 debugging iterations**.
- **Telemetry Streaming:** Emits real-time SSE events to the frontend representing stage changes, log lines, and execution metrics.

### 2.2 Input Specification
- **Trigger:** User submission of project prompt.
- **Input Model:** `ProjectGenerationRequest`
  - `prompt: str` (User application idea)
  - `project_name: Optional[str]`
  - `target_stack: Optional[str]` (Default: "fastapi_sqlite")

### 2.3 Output Specification
- **Primary Artifact:** Completed project workspace at `workspaces/{project_id}/`.
- **Database Record:** `ProjectRecord` updated to `COMPLETED` or `FAILED`.
- **Summary Report:** `WorkflowExecutionSummary` containing timeline, token usage, and status.

### 2.4 Error Handling & Fallback Strategy
- If an agent times out (default 60s for LLM calls, 30s for test execution), the Orchestrator retries once.
- If the agent fails a second time, the Orchestrator sets the workflow state to `FAILED`, records the error trace, and terminates execution safely without corrupting the workspace.

---

## 3. Agent 1: Requirements Analysis Agent

### 3.1 Role & Purpose
Acts as a Senior Product Analyst and Business Systems Architect. Its purpose is to parse the user's unstructured natural-language input, extract functional requirements, identify implicit constraints, formulate user stories, and produce a formal, machine-readable `RequirementsSpecification`.

### 3.2 Input Specification
- **Source:** Central Orchestrator.
- **Payload:**
  - `user_prompt: str`
  - `project_id: str`

### 3.3 Output Specification
- **Artifact:** `RequirementsSpecification` (JSON artifact stored in `workspaces/{project_id}/.patchpilot/requirements.json` and SQLite).
- **Core Schema Fields:**
  - `project_name: str`
  - `overview: str`
  - `target_users: List[str]`
  - `functional_requirements: List[FunctionalRequirementItem]` (id, title, description, priority)
  - `non_functional_requirements: List[NonFunctionalRequirementItem]` (id, category, description)
  - `user_stories: List[UserStoryItem]` (persona, action, benefit, acceptance_criteria)
  - `domain_entities: List[str]` (Identified core entities like Task, User, Deadline)
  - `assumptions_and_defaults: List[str]`

### 3.4 Persona & System Prompt Strategy
- **Tone:** Methodical, analytical, and structured.
- **Constraints:** Must not design technical architectures or write code. Must provide sensible, standard defaults for unstated user requirements rather than halting with clarification questions.
- **Prompt Directive:** *"You are the Requirements Analysis Agent. Deconstruct the user's idea into complete, unambiguous software requirements. Focus on user needs, data inputs/outputs, and verifiable acceptance criteria."*

### 3.5 Allowed Tools
- **None.** Operates strictly as a pure LLM semantic parsing and reasoning engine, ensuring fast execution without filesystem side effects.

### 3.6 Completion Condition & Definition of Done (DoD)
- The emitted payload successfully deserializes into `RequirementsSpecification`.
- Contains at least 3 functional requirements, 2 non-functional requirements, and 2 user stories.

---

## 4. Agent 2: Architecture Agent

### 4.1 Role & Purpose
Acts as a Principal Software Architect. Its purpose is to ingest the approved `RequirementsSpecification` and design a modular, maintainable, and testable system architecture. It specifies the technology stack, module layout, directory tree, database models, and API endpoints.

### 4.2 Input Specification
- **Source:** Central Orchestrator.
- **Payload:** `RequirementsSpecification` (Validated Pydantic model).

### 4.3 Output Specification
- **Artifact:** `ArchitectureSpecification` (JSON artifact stored in `workspaces/{project_id}/.patchpilot/architecture.json` and SQLite).
- **Core Schema Fields:**
  - `architecture_style: str` (e.g., "Modular Monolith", "Layered Service-Repository")
  - `technology_stack: TechStackSpecification` (language, framework, orm, database, test_runner)
  - `directory_layout: List[DirectoryLayoutItem]` (path, purpose)
  - `file_manifest: List[FileManifestItem]` (relative_path, description, exported_symbols, dependencies)
  - `data_models: List[DataModelSpecification]` (entity_name, fields, relationships)
  - `api_endpoints: List[APIEndpointSpecification]` (method, path, summary, request_model, response_model)

### 4.4 Persona & System Prompt Strategy
- **Tone:** Rigorous, clean, and adhering to SOLID and Clean Architecture principles.
- **Constraints:** Must select standard, lightweight, easily testable libraries (FastAPI, SQLite, SQLAlchemy, Pydantic, Pytest). Must never choose heavy external services (e.g., Kafka, Redis, AWS S3) for an MVP.
- **Prompt Directive:** *"You are the Architecture Agent. Design a clean, decoupled software blueprint based strictly on the provided requirements. Every file needed for a working, testable application must be defined in the manifest."*

### 4.5 Allowed Tools
- **None.** Pure reasoning and structural modeling engine.

### 4.6 Completion Condition & Definition of Done (DoD)
- Emitted payload validates against `ArchitectureSpecification`.
- File manifest includes main entrypoint, models, routes/services, config, dependencies, and test modules.

---

## 5. Agent 3: Coding Agent

### 5.1 Role & Purpose
Acts as a Senior Full-Stack Software Engineer. Its purpose is to transform the `RequirementsSpecification` and `ArchitectureSpecification` into concrete, working, production-quality source files inside the physical project workspace.

### 5.2 Input Specification
- **Source:** Central Orchestrator.
- **Payload:**
  - `requirements: RequirementsSpecification`
  - `architecture: ArchitectureSpecification`
  - `workspace_path: Path`

### 5.3 Output Specification
- **Physical Output:** Source files created on disk under `workspaces/{project_id}/`.
- **Artifact:** `GeneratedProjectArtifacts`
  - `manifest: List[GeneratedFileItem]` (relative_path, size_bytes, line_count)
  - `total_files: int`
  - `dependencies_file: str` (e.g., "requirements.txt")
  - `entry_point: str` (e.g., "main.py")

### 5.4 Persona & System Prompt Strategy
- **Tone:** Pragmatic, idiomatic, and security-conscious.
- **Constraints:** Must write complete, functional code with 0 placeholders (`# TODO`, `pass`, `...`). Must strictly follow the directory layout and file manifest defined by the Architecture Agent.
- **Prompt Directive:** *"You are the Coding Agent. Write complete, robust, syntactically flawless code for every file specified in the architecture. Ensure all imports match and dependencies are declared."*

### 5.5 Allowed Tools & Execution Boundaries
- **Tools:** `list_files`, `read_file`, `write_file`, `search_code`.
- **Permission:** Filesystem Read/Write restricted to `workspaces/{project_id}/`.
- **Path Traversal Protection:** Any tool call containing `..`, absolute drive paths outside workspace, or null bytes is intercepted and blocked by the sandbox layer.

### 5.6 Completion Condition & Definition of Done (DoD)
- All files listed in `ArchitectureSpecification.file_manifest` exist on disk.
- All Python files pass a baseline AST syntax check (`ast.parse()`) with 0 syntax errors.
- `requirements.txt` is present and populated.

---

## 6. Agent 4: Testing Agent

### 6.1 Role & Purpose
Acts as a Lead QA Automation Engineer. Its purpose is to verify the generated application by executing actual automated tests against the workspace using real system runtimes. It identifies logic errors, schema mismatches, and runtime exceptions.

### 6.2 Input Specification
- **Source:** Central Orchestrator.
- **Payload:**
  - `requirements: RequirementsSpecification`
  - `architecture: ArchitectureSpecification`
  - `workspace_path: Path`
  - `is_retest: bool` (True if running after a debugging iteration)

### 6.3 Output Specification
- **Artifact:** `TestExecutionReport`
  - `success: bool` (True if all tests passed and exit_code == 0)
  - `exit_code: int`
  - `total_tests: int`
  - `passed_tests: int`
  - `failed_tests: int`
  - `duration_seconds: float`
  - `failures: List[TestFailureItem]` (test_name, file, line_number, failure_type, error_message, traceback)
  - `raw_output: str` (Captured stdout and stderr)

### 6.4 Persona & System Prompt Strategy
- **Tone:** Objective, adversarial, and uncompromising.
- **Truthfulness Mandate:** Never simulate or hallucinate test outcomes. The `TestExecutionReport` must be derived 100% from actual test runner output.
- **Prompt Directive:** *"You are the Testing Agent. Ensure comprehensive automated test coverage for the generated application. Execute the test runner and accurately report the exact execution results."*

### 6.5 Allowed Tools & Execution Boundaries
- **Tools:** `list_files`, `read_file`, `write_file` (for test suite generation if not present), `search_code`, `run_command`.
- **Command Whitelist:** Only allowlisted test runners permitted:
  - `pytest -v`
  - `python -m pytest`
  - `python -m unittest`
- **Execution Limits:** 30-second timeout, 50 KB max output buffer, `shell=False`.

### 6.6 Completion Condition & Definition of Done (DoD)
- Subprocess test execution completes with exit code captured.
- `TestExecutionReport` correctly parsed and validated.

---

## 7. Agent 5: Debugging Agent

### 7.1 Role & Purpose
Acts as an Expert Software Debugging Specialist. Its purpose is to analyze failing test cases and stack traces, diagnose root causes, formulate surgical patch plans, and modify the source code to resolve errors.

### 7.2 Input Specification
- **Source:** Central Orchestrator (invoked only when `TestExecutionReport.success == false`).
- **Payload:**
  - `test_report: TestExecutionReport` (with tracebacks and failure messages)
  - `architecture: ArchitectureSpecification`
  - `workspace_path: Path`
  - `iteration_number: int` (1, 2, or 3)

### 7.3 Output Specification
- **Physical Output:** Modified/patched source files in `workspaces/{project_id}/`.
- **Artifact:** `DebuggingReport`
  - `iteration: int`
  - `failures_analyzed: int`
  - `root_cause_analysis: str`
  - `patch_plan: List[PatchPlanItem]` (file_path, diagnosis, proposed_fix)
  - `modified_files: List[str]`
  - `status: str` ("PATCH_APPLIED" or "UNRESOLVABLE")

### 7.4 Persona & System Prompt Strategy
- **Tone:** Diagnostic, surgical, and minimal.
- **Constraints:** Make only targeted, minimal repairs necessary to fix the reported defects. Do not refactor unrelated working modules or rewrite architecture from scratch.
- **Prompt Directive:** *"You are the Debugging Agent. Analyze the test failure traceback, identify the exact broken line or logic flaw, and apply a surgical fix to resolve the failure."*

### 7.5 Allowed Tools & Execution Boundaries
- **Tools:** `read_file`, `write_file`, `search_code`, `list_files`.
- **Restriction:** May NOT run terminal commands directly (re-testing is delegated to the Testing Agent via the Orchestrator).

### 7.6 Completion Condition & Definition of Done (DoD)
- Identified faulty files are patched and saved to disk.
- `DebuggingReport` is returned to the Orchestrator to trigger `RETESTING`.

---

## 8. Agent 6: Documentation Agent

### 8.1 Role & Purpose
Acts as a Senior Technical Writer and Developer Advocate. Its purpose is to synthesize all accumulated artifacts (requirements, architecture, code files, test outcomes, debugging history) into clear, comprehensive, and professional documentation for end users and developers.

### 8.2 Input Specification
- **Source:** Central Orchestrator (invoked when tests pass or after debug completion).
- **Payload:**
  - `requirements: RequirementsSpecification`
  - `architecture: ArchitectureSpecification`
  - `test_report: TestExecutionReport`
  - `debugging_history: List[DebuggingReport]`
  - `workspace_path: Path`

### 8.3 Output Specification
- **Physical Output:** `README.md` written directly to root of `workspaces/{project_id}/README.md`.
- **Artifact:** `ProjectDocumentation`
  - `title: str`
  - `description: str`
  - `architecture_summary: str`
  - `setup_and_installation: str`
  - `running_instructions: str`
  - `testing_summary: str`
  - `api_reference: List[APIDocItem]`
  - `known_limitations: List[str]`

### 8.4 Persona & System Prompt Strategy
- **Tone:** Clear, professional, instructional, and complete.
- **Constraints:** Must accurately reflect the real state of the project. If tests failed after 3 debug cycles, the documentation must honestly report known issues rather than claiming perfection.
- **Prompt Directive:** *"You are the Documentation Agent. Generate a crystal-clear, exhaustive README and technical guide for this project, detailing installation, usage, architecture, and verification results."*

### 8.5 Allowed Tools & Execution Boundaries
- **Tools:** `read_file`, `write_file` (restricted to `README.md` and `docs/`), `list_files`.

### 8.6 Completion Condition & Definition of Done (DoD)
- `README.md` successfully written to workspace root.
- `ProjectDocumentation` artifact validated and committed to database.
