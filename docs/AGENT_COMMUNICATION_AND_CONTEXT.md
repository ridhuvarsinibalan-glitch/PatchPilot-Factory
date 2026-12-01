# PatchPilot Factory — Agent Communication & Shared Context Specification

> **Document Version:** 1.0.0  
> **Target Project:** `D:\COLLEGE\patchpilot-factory` (Project 2)  
> **Organization:** AIVAR Innovations  
> **Status:** ARCHITECTURE BASELINED  
> **Author:** Senior Multi-Agent Systems Architect & Backend Architect  
> **Date:** 2026-11-30  

---

## 1. Architectural Rationale: Contract-Driven Agent Communication

In traditional conversational LLM applications, multiple agents communicate by appending natural-language chat turns to a single shared message history. In an automated software development pipeline, this approach fails rapidly due to:
1. **Context Window Saturation:** Code snippets, file listings, and tracebacks consume tens of thousands of tokens within a few turns.
2. **Instruction Drift & Distraction:** An agent tasked with writing tests is easily distracted by irrelevant conversation history from the requirements phase.
3. **Parsing Fragility:** Downstream agents must use regex or heuristic guessing to extract file paths or schemas from unstructured markdown blocks.

**PatchPilot Factory eliminates these failure modes** through **Contract-Driven Communication**:
- Agents communicate **exclusively** through strongly-typed, schema-validated **Pydantic v2 data models**.
- Agents **never** see raw conversation histories from earlier stages; each agent receives only the exact slice of validated context required to perform its task.
- All inter-agent handoffs are stored as structured JSON artifacts on disk and committed to SQLite.

---

## 2. Common Agent Interface

Every agent in PatchPilot Factory adheres to a uniform abstract base class:

```python
from abc import ABC, abstractmethod
from typing import TypeVar, Generic
from pydantic import BaseModel
from app.models.context import ProjectContext

T = TypeVar("T", bound=BaseModel)

class AgentResult(Generic[T]):
    """Standardized result envelope returned by any specialized agent."""
    def __init__(self, payload: T, execution_time_seconds: float, token_usage: int = 0):
        self.payload = payload
        self.execution_time_seconds = execution_time_seconds
        self.token_usage = token_usage

class BaseAgent(ABC, Generic[T]):
    """Abstract base class for all specialized SDLC agents."""
    
    @property
    @abstractmethod
    def agent_name(self) -> str:
        """Unique identifier for the agent."""
        pass
        
    @property
    @abstractmethod
    def expected_output_type(self) -> type[T]:
        """Pydantic model type that must be returned by execute()."""
        pass

    @abstractmethod
    async def execute(self, context: ProjectContext) -> AgentResult[T]:
        """Executes the agent's core task against the shared project context."""
        pass
```

---

## 3. Shared Context vs. Artifacts vs. Execution History

The architecture enforces a strict tripartite separation of project data:

```
+----------------------------------------------------------------------------------------------------+
|                                    PROJECT DATA ARCHITECTURE                                       |
+----------------------------------------------------------------------------------------------------+
| 1. SHARED CONTEXT (`ProjectContext`)                                                               |
|    - Active, in-memory Python object held by the Orchestrator.                                     |
|    - Contains references to validated artifacts, workspace paths, and active retry counters.       |
|    - Dispatched selectively to agents as function arguments during `execute(context)`.             |
+----------------------------------------------------------------------------------------------------+
| 2. PERSISTENT ARTIFACTS (`.patchpilot/*.json` and `artifacts` table)                              |
|    - Immutable, versioned JSON documents produced by each stage.                                   |
|    - Saved to disk at `workspaces/{project_id}/.patchpilot/{stage}.json`.                          |
|    - Serves as the audit trail and offline inspection baseline for grading and review.             |
+----------------------------------------------------------------------------------------------------+
| 3. EXECUTION HISTORY (`tasks` and `events` tables)                                                 |
|    - Temporal audit log of when agents started, finished, or failed.                               |
|    - Records execution durations, token costs, subprocess return codes, and SSE broadcasts.        |
|    - Powers the live frontend telemetry console and historical project views.                      |
+----------------------------------------------------------------------------------------------------+
```

---

## 4. Complete Shared Project Context Model (`ProjectContext`)

```python
from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel, Field

from app.schemas.requirements import RequirementsSpecification
from app.schemas.architecture import ArchitectureSpecification
from app.schemas.coding import GeneratedProjectArtifacts
from app.schemas.testing import TestExecutionReport
from app.schemas.debugging import DebuggingReport
from app.schemas.documentation import ProjectDocumentation

class ProjectContext(BaseModel):
    """Unified shared context object managed exclusively by the Central Orchestrator."""
    project_id: str
    project_name: str
    user_prompt: str
    workspace_path: Path
    retry_count: int = 0
    max_retries: int = 3
    is_retest: bool = False
    
    # Stage Artifacts (populated progressively)
    requirements: Optional[RequirementsSpecification] = None
    architecture: Optional[ArchitectureSpecification] = None
    generated_artifacts: Optional[GeneratedProjectArtifacts] = None
    test_report: Optional[TestExecutionReport] = None
    debugging_history: List[DebuggingReport] = Field(default_factory=list)
    documentation: Optional[ProjectDocumentation] = None

    class Config:
        arbitrary_types_allowed = True

    def get_stage_artifact(self, stage: str) -> Optional[BaseModel]:
        """Retrieves artifact by stage name."""
        mapping = {
            "REQUIREMENTS_ANALYSIS": self.requirements,
            "ARCHITECTURE_DESIGN": self.architecture,
            "CODE_GENERATION": self.generated_artifacts,
            "TESTING": self.test_report,
            "DOCUMENTATION": self.documentation,
        }
        return mapping.get(stage)
```

---

## 5. Formal Agent-to-Agent Handoff Chain

```
[User Prompt] 
      │
      ▼
┌─────────────────────────┐
│ 1. Requirements Agent   │
└─────────────────────────┘
      │
      ▼  RequirementsSpecification
┌─────────────────────────┐
│ 2. Architecture Agent   │
└─────────────────────────┘
      │
      ▼  ArchitectureSpecification
┌─────────────────────────┐
│ 3. Coding Agent         │
└─────────────────────────┘
      │
      ▼  GeneratedProjectArtifacts
┌─────────────────────────┐
│ 4. Testing Agent        │
└─────────────────────────┘
      │
      ▼  TestExecutionReport (failures detected)
┌─────────────────────────┐
│ 5. Debugging Agent      │
└─────────────────────────┘
      │
      ▼  DebuggingReport (patch applied)
┌─────────────────────────┐
│ 4. Testing Agent (Retest)
└─────────────────────────┘
      │
      ▼  TestExecutionReport (all passed)
┌─────────────────────────┐
│ 6. Documentation Agent  │
└─────────────────────────┘
      │
      ▼  ProjectDocumentation + README.md
[Project Completed]
```

---

## 6. Concrete Handoff Payloads (JSON Schema Examples)

### 6.1 Handoff 1: Requirements Agent $\longrightarrow$ Architecture Agent
**Schema:** `RequirementsSpecification`
```json
{
  "project_name": "Student Task Manager",
  "overview": "A FastAPI web application allowing students to track tasks, deadlines, and priorities.",
  "target_users": ["Student", "Academic Researcher"],
  "functional_requirements": [
    {
      "id": "FR-1",
      "title": "Task Creation and Deadlines",
      "description": "Users can create tasks with title, priority (low/medium/high), and due date.",
      "priority": "high"
    },
    {
      "id": "FR-2",
      "title": "Task Status Management",
      "description": "Users can mark tasks as completed or pending.",
      "priority": "high"
    },
    {
      "id": "FR-3",
      "title": "Priority & Status Filtering",
      "description": "Users can query tasks filtered by completion status or priority level.",
      "priority": "medium"
    }
  ],
  "non_functional_requirements": [
    {
      "id": "NFR-1",
      "category": "Performance",
      "description": "Response time for all CRUD endpoints under 50ms on local SQLite."
    }
  ],
  "user_stories": [
    {
      "persona": "Student",
      "action": "filter tasks by priority",
      "benefit": "I can focus on high-priority assignments first",
      "acceptance_criteria": ["GET /tasks?priority=high returns only high priority tasks"]
    }
  ],
  "domain_entities": ["Task", "Priority", "Status"],
  "assumptions_and_defaults": [
    "Application will run locally using SQLite without external database servers."
  ]
}
```

### 6.2 Handoff 2: Architecture Agent $\longrightarrow$ Coding Agent
**Schema:** `ArchitectureSpecification`
```json
{
  "architecture_style": "Layered REST Service",
  "language": "python",
  "framework": "fastapi",
  "database": "sqlite",
  "test_runner": "pytest",
  "file_manifest": [
    {
      "relative_path": "requirements.txt",
      "description": "Pinned dependencies: fastapi, uvicorn, pydantic, sqlalchemy, pytest, httpx",
      "dependencies": []
    },
    {
      "relative_path": "database.py",
      "description": "SQLAlchemy SQLite engine and sessionmaker configuration",
      "dependencies": ["sqlalchemy"]
    },
    {
      "relative_path": "models.py",
      "description": "SQLAlchemy ORM models for Task table",
      "dependencies": ["database.py"]
    },
    {
      "relative_path": "schemas.py",
      "description": "Pydantic request and response validation models",
      "dependencies": ["pydantic"]
    },
    {
      "relative_path": "main.py",
      "description": "FastAPI application entry point, lifecycle events, and REST endpoints",
      "dependencies": ["models.py", "schemas.py", "database.py"]
    },
    {
      "relative_path": "test_main.py",
      "description": "Pytest suite using FastAPI TestClient to test CRUD and filtering",
      "dependencies": ["main.py", "pytest", "httpx"]
    }
  ],
  "data_models": [
    {
      "id": "Integer primary key",
      "title": "String(200) not null",
      "description": "String(1000) nullable",
      "priority": "String(20) default 'medium'",
      "is_completed": "Boolean default False",
      "deadline": "DateTime nullable"
    }
  ],
  "api_endpoints": [
    {"method": "POST", "path": "/tasks", "summary": "Create new task", "request_model": "TaskCreate", "response_model": "TaskResponse"},
    {"method": "GET", "path": "/tasks", "summary": "List tasks with optional priority/status filter", "response_model": "List[TaskResponse]"},
    {"method": "PUT", "path": "/tasks/{task_id}/complete", "summary": "Mark task as completed", "response_model": "TaskResponse"}
  ]
}
```

### 6.3 Handoff 3: Testing Agent $\longrightarrow$ Debugging Agent
**Schema:** `TestExecutionReport` (Failure Case)
```json
{
  "success": false,
  "exit_code": 1,
  "total_tests": 4,
  "passed_tests": 3,
  "failed_tests": 1,
  "duration_seconds": 0.48,
  "failures": [
    {
      "test_name": "test_filter_tasks_by_priority",
      "file": "test_main.py",
      "line_number": 42,
      "failure_type": "AssertionError",
      "error_message": "assert 422 == 200",
      "traceback": "Traceback (most recent call last):\n  File \"test_main.py\", line 42, in test_filter_tasks_by_priority\n    response = client.get(\"/tasks?priority=high\")\n    assert response.status_code == 200\nAssertionError: assert 422 == 200"
    }
  ],
  "raw_output": "============================= test session starts =============================\nplatform win32 -- Python 3.13.15, pytest-8.3.4\ncollected 4 items\n\ntest_main.py ...F                                                        [100%]\n\n=================================== FAILURES ===================================\n________________________ test_filter_tasks_by_priority _________________________\n...AssertionError: assert 422 == 200\n=========================== 1 failed, 3 passed in 0.48s ==========================="
}
```

### 6.4 Handoff 4: Debugging Agent $\longrightarrow$ Testing Agent (Retest)
**Schema:** `DebuggingReport`
```json
{
  "iteration": 1,
  "failures_analyzed": 1,
  "root_cause_analysis": "In main.py, the GET /tasks endpoint declared 'priority: PriorityEnum' as a required path parameter instead of an Optional query parameter, causing FastAPI to return 422 Unprocessable Entity when filtering.",
  "patch_plan": [
    {
      "file_path": "main.py",
      "diagnosis": "Missing default value None and Query() wrapper on priority parameter.",
      "proposed_fix": "Change 'priority: Optional[str] = Query(None)' in the route signature."
    }
  ],
  "modified_files": ["main.py"],
  "status": "PATCH_APPLIED"
}
```

---

## 7. Artifact Persistence Strategy

1. **Filesystem Cache:**  
   Every validated artifact is serialized to JSON and stored inside the project workspace:  
   `workspaces/{project_id}/.patchpilot/{stage_name.lower()}.json`  
   This ensures that any project workspace is completely self-describing and inspectable even if detached from the SQLite database.

2. **SQLite Database Relational Mapping:**  
   Simultaneously, a record is inserted into the `artifacts` table:
   - `artifact_id`: UUIDv4
   - `project_id`: Foreign key to `projects.id`
   - `stage`: Stage identifier (e.g., `REQUIREMENTS_ANALYSIS`)
   - `artifact_type`: Schema name (e.g., `RequirementsSpecification`)
   - `content_json`: Serialized JSON payload string
   - `file_path`: Relative disk path to `.patchpilot/` file
   - `created_at`: ISO 8601 timestamp
