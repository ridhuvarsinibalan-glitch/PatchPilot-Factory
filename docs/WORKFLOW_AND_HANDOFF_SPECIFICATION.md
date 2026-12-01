# PatchPilot Factory — Workflow & Handoff Specification

> **Document Version:** 1.0.0  
> **Target Project:** `D:\COLLEGE\patchpilot-factory` (Project 2)  
> **Organization:** AIVAR Innovations  
> **Status:** APPROVED & BASELINED  
> **Author:** Senior AI Systems Architect & Software Requirements Engineer  
> **Date:** 2026-11-30  

---

## 1. End-to-End SDLC Lifecycle Overview

PatchPilot Factory maps the classic Software Development Life Cycle (SDLC) to an automated multi-agent pipeline governed by an event-driven **Central Orchestrator**. 

The lifecycle moves through distinct phases:
1. **Requirements Engineering:** Natural language ingestion, functional decomposition, user story formulation.
2. **System Architecture & Design:** Technology selection, modular breakdown, directory layout, API and data modeling.
3. **Software Construction:** Production-quality code generation conforming to architectural manifests.
4. **Automated Verification:** Local subprocess test execution (`pytest`), output parsing, and failure capture.
5. **Self-Healing & Defect Repair:** Closed-loop diagnosis, surgical source code patching, and automated retesting (max 3 cycles).
6. **Technical Documentation:** Automated `README.md` and developer documentation synthesis.
7. **Release & Archival:** Workspace lock, telemetry recording, and user presentation.

---

## 2. Orchestrator State Machine & Transition Rules

### 2.1 State Definitions
The Orchestrator governs execution through 11 formal, discrete lifecycle states:

| State | Category | Description |
|---|---|---|
| `CREATED` | Initial | Project record initialized in DB; workspace directory created on disk. |
| `REQUIREMENTS_ANALYSIS` | Active | Requirements Agent parses prompt and generates formal specification. |
| `ARCHITECTURE_DESIGN` | Active | Architecture Agent generates technical design and file manifest. |
| `CODE_GENERATION` | Active | Coding Agent generates application source and dependency files. |
| `TESTING` | Active | Testing Agent executes automated test suite via subprocess. |
| `DEBUGGING` | Active / Loop | Debugging Agent diagnoses failure traceback and applies surgical patches. |
| `RETESTING` | Active / Loop | Testing Agent re-runs tests against patched codebase. |
| `DOCUMENTATION` | Active | Documentation Agent generates `README.md` and project guide. |
| `COMPLETED` | Terminal | All stages executed successfully; all tests passing; project ready. |
| `FAILED` | Terminal | Execution failed due to unrecoverable error or max debug retries exceeded. |
| `CANCELLED` | Terminal | Workflow manually aborted by user. |

### 2.2 State Transition Matrix

```
+----------------------------------------------------------------------------------------------------+
|                                    STATE TRANSITION TABLE                                          |
+------------------------+------------------------+-------------------------+------------------------+
| Current State          | Trigger Event          | Guard Condition         | Next State             |
+------------------------+------------------------+-------------------------+------------------------+
| CREATED                | START_WORKFLOW         | Prompt valid (len >= 10)| REQUIREMENTS_ANALYSIS  |
| REQUIREMENTS_ANALYSIS  | REQS_GENERATED         | Valid Pydantic schema   | ARCHITECTURE_DESIGN    |
| REQUIREMENTS_ANALYSIS  | REQS_FAILED            | Max retries exceeded    | FAILED                 |
| ARCHITECTURE_DESIGN    | ARCH_GENERATED         | Valid file manifest     | CODE_GENERATION        |
| ARCHITECTURE_DESIGN    | ARCH_FAILED            | Max retries exceeded    | FAILED                 |
| CODE_GENERATION        | CODE_GENERATED         | All files created on disk| TESTING               |
| CODE_GENERATION        | CODE_FAILED            | Syntax error / disk err | FAILED                 |
| TESTING                | TESTS_PASSED           | test_report.success=True| DOCUMENTATION          |
| TESTING                | TESTS_FAILED           | test_report.success=False| DEBUGGING             |
| DEBUGGING              | PATCH_APPLIED          | retry_count < 3         | RETESTING              |
| DEBUGGING              | MAX_RETRIES_EXCEEDED   | retry_count >= 3        | FAILED                 |
| RETESTING              | TESTS_PASSED           | test_report.success=True| DOCUMENTATION          |
| RETESTING              | TESTS_FAILED           | retry_count < 3         | DEBUGGING              |
| RETESTING              | TESTS_FAILED           | retry_count >= 3        | FAILED                 |
| DOCUMENTATION          | DOCS_GENERATED         | README.md exists on disk| COMPLETED              |
| DOCUMENTATION          | DOCS_FAILED            | Disk write error        | FAILED                 |
| ANY ACTIVE STATE       | USER_CANCEL            | None                    | CANCELLED              |
+------------------------+------------------------+-------------------------+------------------------+
```

---

## 3. Visual Workflow Models (Mermaid Diagrams)

### 3.1 End-to-End SDLC Flowchart

```mermaid
flowchart TD
    Start(["User Submits Prompt"]) --> Init["Orchestrator: Initialize Project & Workspace"]
    Init --> Reqs["Requirements Agent: Parse & Structure Requirements"]
    Reqs --> ValReqs{"Valid Schema?"}
    ValReqs -- No --> FailReqs["Mark FAILED"]
    ValReqs -- Yes --> Arch["Architecture Agent: Design Blueprint & File Manifest"]
    Arch --> ValArch{"Valid Manifest?"}
    ValArch -- No --> FailArch["Mark FAILED"]
    ValArch -- Yes --> Code["Coding Agent: Generate Code in Workspace"]
    Code --> ValCode{"Files Exist & Valid AST?"}
    ValCode -- No --> FailCode["Mark FAILED"]
    ValCode -- Yes --> Test["Testing Agent: Run Pytest Subprocess"]
    Test --> CheckTest{"All Tests Passed?"}
    CheckTest -- Yes --> Docs["Documentation Agent: Generate README.md"]
    CheckTest -- No --> DebugCheck{"Retry Count < 3?"}
    DebugCheck -- No --> FailDebug["Mark FAILED (Max Retries)"]
    DebugCheck -- Yes --> Debug["Debugging Agent: Analyze Trace & Patch Code"]
    Debug --> Retest["Testing Agent: Re-run Pytest"]
    Retest --> CheckRetest{"All Tests Passed?"}
    CheckRetest -- Yes --> Docs
    CheckRetest -- No --> IncrLoop["Increment Retry Counter"]
    IncrLoop --> DebugCheck
    Docs --> Complete(["Project COMPLETED: Unlock UI & Files"])
```

### 3.2 Agent Data Handoff Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    actor User as User / Developer
    participant Orch as Central Orchestrator
    participant DB as SQLite Database
    participant Reqs as Requirements Agent
    participant Arch as Architecture Agent
    participant Code as Coding Agent
    participant Test as Testing Agent
    participant Debug as Debugging Agent
    participant Docs as Documentation Agent
    participant Disk as Workspace Filesystem

    User->>Orch: Submit Prompt (Task Management App)
    Orch->>DB: Create Project Record (State: CREATED)
    Orch->>Disk: Create workspaces/{project_id}/
    
    Orch->>Reqs: Analyze Prompt (ProjectGenerationRequest)
    Reqs-->>Orch: Return RequirementsSpecification
    Orch->>DB: Store Requirements Artifact
    
    Orch->>Arch: Design System (RequirementsSpecification)
    Arch-->>Orch: Return ArchitectureSpecification
    Orch->>DB: Store Architecture Artifact
    
    Orch->>Code: Generate Project (Reqs + Arch)
    Code->>Disk: Write main.py, models.py, schemas.py, requirements.txt
    Code-->>Orch: Return GeneratedProjectArtifacts
    
    Orch->>Test: Run Tests (Workspace Path)
    Test->>Disk: Execute 'pytest -v' subprocess
    Test-->>Orch: Return TestExecutionReport (failed: 1)
    
    Note over Orch,Debug: Self-Healing Feedback Loop Triggered
    Orch->>Debug: Diagnose & Patch (TestExecutionReport + Code)
    Debug->>Disk: Write Patched main.py
    Debug-->>Orch: Return DebuggingReport (Status: PATCH_APPLIED)
    
    Orch->>Test: Retest Patched Code
    Test->>Disk: Execute 'pytest -v' subprocess
    Test-->>Orch: Return TestExecutionReport (failed: 0, passed: 5)
    
    Orch->>Docs: Synthesize Documentation (All Artifacts)
    Docs->>Disk: Write README.md
    Docs-->>Orch: Return ProjectDocumentation
    
    Orch->>DB: Update Project Status (COMPLETED)
    Orch-->>User: Stream Completion Event & Telemetry
```

### 3.3 Orchestrator State Machine Diagram

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> REQUIREMENTS_ANALYSIS: Start
    REQUIREMENTS_ANALYSIS --> ARCHITECTURE_DESIGN: Requirements Valid
    REQUIREMENTS_ANALYSIS --> FAILED: Error
    ARCHITECTURE_DESIGN --> CODE_GENERATION: Architecture Valid
    ARCHITECTURE_DESIGN --> FAILED: Error
    CODE_GENERATION --> TESTING: Code Created
    CODE_GENERATION --> FAILED: Syntax/Disk Error
    TESTING --> DOCUMENTATION: Tests Passed
    TESTING --> DEBUGGING: Tests Failed
    DEBUGGING --> RETESTING: Patch Applied
    DEBUGGING --> FAILED: Max Retries (>=3)
    RETESTING --> DOCUMENTATION: Retest Passed
    RETESTING --> DEBUGGING: Retest Failed (Retry < 3)
    RETESTING --> FAILED: Retest Failed (Retry >= 3)
    DOCUMENTATION --> COMPLETED: Docs Written
    DOCUMENTATION --> FAILED: Disk Error
    CREATED --> CANCELLED: User Cancel
    REQUIREMENTS_ANALYSIS --> CANCELLED: User Cancel
    ARCHITECTURE_DESIGN --> CANCELLED: User Cancel
    CODE_GENERATION --> CANCELLED: User Cancel
    TESTING --> CANCELLED: User Cancel
    DEBUGGING --> CANCELLED: User Cancel
    RETESTING --> CANCELLED: User Cancel
    DOCUMENTATION --> CANCELLED: User Cancel
    COMPLETED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

### 3.4 Bounded Self-Healing Debug/Retest Loop

```mermaid
flowchart TD
    Entry["Enter Testing Phase"] --> RunTest["Execute 'pytest' Subprocess"]
    RunTest --> Eval{"Test Exit Code = 0?"}
    Eval -- Yes --> ExitLoop["Advance to Documentation Stage"]
    Eval -- No --> CheckCount{"Retry Count < 3?"}
    CheckCount -- No --> AbortLoop["Mark Workflow FAILED (Max Retries)"]
    CheckCount -- Yes --> Analyze["Debugging Agent: Ingest Traceback & Code"]
    Analyze --> PlanPatch["Formulate Root Cause & Minimal Patch Plan"]
    PlanPatch --> ApplyPatch["Write Patched Files to Workspace"]
    ApplyPatch --> Increment["Retry Count = Retry Count + 1"]
    Increment --> RunTest
```

---

## 4. Strongly-Typed Pydantic Data Contract Specifications

All inter-agent communication and state persistence rely on Pydantic v2 schemas. This ensures zero runtime ambiguity, full serialization to SQLite/JSON, and strict validation.

### 4.1 Input Request Schema
```python
from pydantic import BaseModel, Field
from typing import Optional

class ProjectGenerationRequest(BaseModel):
    """Initial user request to launch a project generation workflow."""
    prompt: str = Field(..., min_length=10, max_length=4000, description="Natural-language description of application")
    project_name: Optional[str] = Field(None, max_length=100, description="User-specified project name")
    target_stack: str = Field("fastapi_sqlite", description="Requested software stack preset")
```

### 4.2 Requirements Specification Schema
```python
from pydantic import BaseModel, Field
from typing import List

class FunctionalRequirementItem(BaseModel):
    id: str = Field(..., description="FR identifier e.g., FR-1")
    title: str = Field(..., description="Short summary title")
    description: str = Field(..., description="Detailed functional specification")
    priority: str = Field("high", description="high | medium | low")

class NonFunctionalRequirementItem(BaseModel):
    id: str = Field(..., description="NFR identifier e.g., NFR-1")
    category: str = Field(..., description="Performance, Security, Reliability, etc.")
    description: str = Field(..., description="Requirement details")

class UserStoryItem(BaseModel):
    persona: str = Field(..., description="User role, e.g., Student")
    action: str = Field(..., description="Action desired, e.g., create a task")
    benefit: str = Field(..., description="Reason/outcome, e.g., track deadlines")
    acceptance_criteria: List[str] = Field(default_factory=list)

class RequirementsSpecification(BaseModel):
    """Structured output emitted by the Requirements Analysis Agent."""
    project_name: str
    overview: str
    target_users: List[str]
    functional_requirements: List[FunctionalRequirementItem]
    non_functional_requirements: List[NonFunctionalRequirementItem]
    user_stories: List[UserStoryItem]
    domain_entities: List[str]
    assumptions_and_defaults: List[str]
```

### 4.3 Architecture Specification Schema
```python
from pydantic import BaseModel, Field
from typing import List, Dict

class FileManifestItem(BaseModel):
    relative_path: str = Field(..., description="Path relative to workspace root")
    description: str = Field(..., description="Purpose of this file")
    dependencies: List[str] = Field(default_factory=list, description="Internal/external modules imported")

class APIEndpointSpecification(BaseModel):
    method: str = Field(..., description="GET, POST, PUT, DELETE")
    path: str = Field(..., description="Endpoint route path")
    summary: str = Field(..., description="Brief endpoint description")
    request_model: Optional[str] = Field(None)
    response_model: Optional[str] = Field(None)

class ArchitectureSpecification(BaseModel):
    """Structured output emitted by the Architecture Agent."""
    architecture_style: str
    language: str = "python"
    framework: str = "fastapi"
    database: str = "sqlite"
    test_runner: str = "pytest"
    file_manifest: List[FileManifestItem]
    data_models: List[Dict[str, str]]
    api_endpoints: List[APIEndpointSpecification]
```

### 4.4 Code Generation Artifacts Schema
```python
from pydantic import BaseModel, Field
from typing import List

class GeneratedFileItem(BaseModel):
    relative_path: str
    size_bytes: int
    line_count: int

class GeneratedProjectArtifacts(BaseModel):
    """Summary manifest emitted by the Coding Agent."""
    manifest: List[GeneratedFileItem]
    total_files: int
    dependencies_file: str
    entry_point: str
```

### 4.5 Testing Report Schema
```python
from pydantic import BaseModel, Field
from typing import List, Optional

class TestFailureItem(BaseModel):
    test_name: str
    file: str
    line_number: Optional[int] = None
    failure_type: str
    error_message: str
    traceback: str

class TestExecutionReport(BaseModel):
    """Real test execution telemetry emitted by the Testing Agent."""
    success: bool
    exit_code: int
    total_tests: int
    passed_tests: int
    failed_tests: int
    duration_seconds: float
    failures: List[TestFailureItem] = Field(default_factory=list)
    raw_output: str
```

### 4.6 Debugging Report Schema
```python
from pydantic import BaseModel, Field
from typing import List

class PatchPlanItem(BaseModel):
    file_path: str
    diagnosis: str
    proposed_fix: str

class DebuggingReport(BaseModel):
    """Diagnostic and patch summary emitted by the Debugging Agent."""
    iteration: int
    failures_analyzed: int
    root_cause_analysis: str
    patch_plan: List[PatchPlanItem]
    modified_files: List[str]
    status: str = "PATCH_APPLIED"  # PATCH_APPLIED | UNRESOLVABLE
```

### 4.7 Documentation Schema
```python
from pydantic import BaseModel, Field
from typing import List

class ProjectDocumentation(BaseModel):
    """Structured documentation emitted by the Documentation Agent."""
    title: str
    description: str
    architecture_summary: str
    setup_and_installation: str
    running_instructions: str
    testing_summary: str
    known_limitations: List[str] = Field(default_factory=list)
```

---

## 5. Telemetry & Shared Context Lifecycle

### 5.1 Shared Project Context
The Central Orchestrator maintains a shared in-memory and database-backed `ProjectContext` object for each project. As each stage executes:
1. The agent's output Pydantic model is validated.
2. The model is serialized to JSON and persisted in `.patchpilot/{stage}.json` inside the project workspace.
3. The database record is updated in SQLite within a single transaction.
4. Downstream agents receive the validated Pydantic model directly as an input parameter.
5. If the backend restarts, the Orchestrator can reconstruct the entire `ProjectContext` from SQLite without data loss.

### 5.2 Server-Sent Events (SSE) Protocol
To provide a smooth, real-time user interface, the Orchestrator broadcasts JSON events over SSE (`/api/projects/{id}/events`):

| Event Type | Payload Fields | Purpose |
|---|---|---|
| `stage_changed` | `stage, status, timestamp` | Updates the frontend pipeline progress stepper. |
| `log_emitted` | `source, level, message, timestamp` | Streams real-time agent thoughts and subprocess output to console. |
| `artifact_created` | `stage, artifact_type, file_path` | Notifies the UI that a new artifact is available for viewing. |
| `test_completed` | `total, passed, failed, duration` | Updates test metrics badges. |
| `workflow_completed`| `status, duration_seconds, summary` | Triggers final completion state and unlocks code editor. |
