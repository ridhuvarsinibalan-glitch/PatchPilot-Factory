import type { DemoProject } from '../types/factory';

export interface ExamplePromptPreset {
  label: string;
  name: string;
  description: string;
  targetLanguage: 'python' | 'typescript';
  framework: 'fastapi' | 'flask' | 'express';
  database: 'sqlite' | 'postgresql' | 'none';
  additionalRequirements: string;
}

export const EXAMPLE_PROMPTS: ExamplePromptPreset[] = [
  {
    label: 'Student Task Manager API',
    name: 'Student Task Manager',
    description:
      'Build a student task management web API with FastAPI and SQLite. Students can create tasks with title, description, priority (low, medium, high), and deadline, mark tasks as completed, filter by priority or status, and view summary counts.',
    targetLanguage: 'python',
    framework: 'fastapi',
    database: 'sqlite',
    additionalRequirements: 'Include Pydantic v2 input validation, HTTP 201 status codes, and pytest integration tests.',
  },
  {
    label: 'Expense & Budget Tracker',
    name: 'Campus Expense Tracker',
    description:
      'Create a personal expense and monthly budget tracking backend using FastAPI and SQLite with category tagging, date range filtering, and overspending alerts.',
    targetLanguage: 'python',
    framework: 'fastapi',
    database: 'sqlite',
    additionalRequirements: 'Ensure negative expense amounts are rejected with HTTP 422 and provide category totals.',
  },
  {
    label: 'Library Book Lending Service',
    name: 'Library Lending API',
    description:
      'Develop a university library book catalog and borrowing REST API supporting ISBN lookup, checkout/return state transitions, and overdue book reporting.',
    targetLanguage: 'python',
    framework: 'fastapi',
    database: 'sqlite',
    additionalRequirements: 'Prevent borrowing when available_copies == 0 and include automated test coverage.',
  },
];

export const INITIAL_DEMO_PROJECTS: DemoProject[] = [
  {
    id: 'demo-proj-taskmgr-001',
    workflowId: 'demo-wf-taskmgr-001',
    name: 'Student Task Manager',
    description:
      'Build a student task management web API with FastAPI and SQLite. Students can create tasks with title, description, priority (low, medium, high), and deadline, mark tasks as completed, filter by priority or status, and view summary metrics.',
    targetLanguage: 'python',
    framework: 'fastapi',
    database: 'sqlite',
    targetStack: 'fastapi_sqlite',
    additionalRequirements: 'Include Pydantic v2 validation and comprehensive pytest suite.',
    workflowState: 'COMPLETED',
    retryCount: 1,
    maxRetries: 3,
    createdAt: '2026-12-07T09:10:00Z',
    updatedAt: '2026-12-07T09:11:18Z',
    isDemoData: true,
    stages: [
      {
        id: 'REQUIREMENTS',
        order: 1,
        name: 'Requirements Analysis Agent',
        shortTitle: 'Requirements',
        description: 'Parses natural-language prompt into RequirementsSpecification JSON.',
        status: 'Completed',
        progressPercent: 100,
        durationSeconds: 1.42,
        tokenUsage: 540,
        inputSummary: 'Natural-language prompt (239 chars), target_stack=fastapi_sqlite',
        outputSummary: '4 functional requirements, 2 NFRs, 2 user stories, domain entity: Task',
        details: [
          'FR-1: Create task with title, priority, and deadline',
          'FR-2: Mark task as completed / pending',
          'FR-3: Filter tasks by priority and completion status',
          'FR-4: Summary dashboard counts (total, pending, completed)',
        ],
      },
      {
        id: 'ARCHITECTURE',
        order: 2,
        name: 'Architecture Design Agent',
        shortTitle: 'Architecture',
        description: 'Designs stack, data models, API routes, and concrete file_manifest.',
        status: 'Completed',
        progressPercent: 100,
        durationSeconds: 1.68,
        tokenUsage: 690,
        inputSummary: 'Validated RequirementsSpecification (.patchpilot/requirements.json)',
        outputSummary: 'Layered REST Service: 5 files planned, 6 API endpoints',
        details: [
          'Planned files: requirements.txt, database.py, models.py, main.py, test_main.py',
          'Database: SQLite3 via SQLAlchemy ORM with local file persistence',
        ],
      },
      {
        id: 'CODING',
        order: 3,
        name: 'Software Coding Agent',
        shortTitle: 'Coding',
        description: 'Generates complete source modules with pre-write AST & manifest validation.',
        status: 'Completed',
        progressPercent: 100,
        durationSeconds: 2.85,
        tokenUsage: 1420,
        inputSummary: 'RequirementsSpecification + ArchitectureSpecification',
        outputSummary: '5 files written to workspace; 0 AST syntax errors',
        details: [
          'Validated 100% of file_manifest entries before disk write',
          'AST checked database.py, models.py, main.py, test_main.py',
        ],
      },
      {
        id: 'TESTING',
        order: 4,
        name: 'Automated Testing Agent',
        shortTitle: 'Testing',
        description: 'Runs allowlisted pytest subprocess and captures genuine results.',
        status: 'Completed',
        progressPercent: 100,
        durationSeconds: 0.74,
        tokenUsage: 0,
        inputSummary: 'GeneratedProjectArtifacts (5 files) + RETESTING pass',
        outputSummary: 'Run #1: 4/5 passed (1 failed) -> Run #2 (Retest): 5/5 passed',
        details: [
          'Executed pytest -v with sanitized subprocess environment',
          'Run #1 captured AssertionError on priority filter query parameter',
          'Run #2 verified 5 passed in 0.42s after Debugging patch',
        ],
      },
      {
        id: 'DEBUGGING',
        order: 5,
        name: 'Self-Healing Debugging Agent',
        shortTitle: 'Debugging',
        description: 'Diagnoses failing test tracebacks and applies backed-up source patches.',
        status: 'Completed',
        progressPercent: 100,
        durationSeconds: 1.54,
        tokenUsage: 615,
        inputSummary: 'Failed TestExecutionReport (Run #1) + workspace snapshots',
        outputSummary: 'Cycle 1/3: PATCH_APPLIED to main.py (backup preserved)',
        details: [
          'Root cause: list_tasks() ignored optional priority query filter',
          'Created backup at .patchpilot/backups/20261207_main.py.bak',
          'Applied surgical query filter fix in main.py',
        ],
      },
      {
        id: 'DOCUMENTATION',
        order: 6,
        name: 'Technical Documentation Agent',
        shortTitle: 'Documentation',
        description: 'Synthesizes README.md and ProjectDocumentation from verified outputs.',
        status: 'Completed',
        progressPercent: 100,
        durationSeconds: 1.12,
        tokenUsage: 480,
        inputSummary: 'All verified artifacts + passing TestExecutionReport (5/5)',
        outputSummary: 'Wrote README.md (1,482 bytes) via Documentation RBAC',
        details: [
          'Verified RBAC allowed write to README.md only',
          'Embedded verified test summary (5 passed, 0 failed)',
        ],
      },
    ],
    files: [
      {
        relativePath: 'requirements.txt',
        language: 'plaintext',
        sizeBytes: 84,
        lineCount: 5,
        content: 'fastapi>=0.115.0\nuvicorn[standard]>=0.30.0\npydantic>=2.7.0\nsqlalchemy>=2.0.0\npytest>=8.0.0\n',
      },
      {
        relativePath: 'database.py',
        language: 'python',
        sizeBytes: 412,
        lineCount: 18,
        content: `from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = "sqlite:///./tasks.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
`,
      },
      {
        relativePath: 'models.py',
        language: 'python',
        sizeBytes: 478,
        lineCount: 19,
        content: `from sqlalchemy import Boolean, Column, Integer, String
from database import Base

class TaskItem(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(120), nullable=False)
    description = Column(String(500), default="")
    priority = Column(String(16), nullable=False, default="medium")
    deadline = Column(String(32), nullable=True)
    completed = Column(Boolean, nullable=False, default=False)
`,
      },
      {
        relativePath: 'main.py',
        language: 'python',
        sizeBytes: 1380,
        lineCount: 56,
        content: `from typing import List, Optional
from fastapi import Depends, FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import Base, engine, get_db
from models import TaskItem

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Student Task Manager")

class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    description: str = ""
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")
    deadline: Optional[str] = None

@app.post("/tasks", status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, db: Session = Depends(get_db)):
    task = TaskItem(**payload.model_dump())
    db.add(task)
    db.commit()
    db.refresh(task)
    return task

@app.get("/tasks")
def list_tasks(
    priority: Optional[str] = Query(default=None),
    completed: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(TaskItem)
    if priority is not None:
        query = query.filter(TaskItem.priority == priority)
    if completed is not None:
        query = query.filter(TaskItem.completed == completed)
    return query.all()

@app.patch("/tasks/{task_id}/complete")
def complete_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(TaskItem).filter(TaskItem.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task.completed = True
    db.commit()
    db.refresh(task)
    return task

@app.get("/tasks/summary")
def task_summary(db: Session = Depends(get_db)):
    total = db.query(TaskItem).count()
    completed = db.query(TaskItem).filter(TaskItem.completed.is_(True)).count()
    return {"total": total, "completed": completed, "pending": total - completed}
`,
      },
      {
        relativePath: 'test_main.py',
        language: 'python',
        sizeBytes: 1090,
        lineCount: 38,
        content: `from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_create_and_complete_task():
    res = client.post("/tasks", json={"title": "Finish OS Lab", "priority": "high"})
    assert res.status_code == 201
    task_id = res.json()["id"]

    done = client.patch(f"/tasks/{task_id}/complete")
    assert done.status_code == 200
    assert done.json()["completed"] is True

def test_filter_by_priority():
    client.post("/tasks", json={"title": "Low priority reading", "priority": "low"})
    client.post("/tasks", json={"title": "High priority exam prep", "priority": "high"})

    high_only = client.get("/tasks", params={"priority": "high"})
    assert high_only.status_code == 200
    assert all(item["priority"] == "high" for item in high_only.json())

def test_summary_counts():
    res = client.get("/tasks/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == data["completed"] + data["pending"]
`,
      },
    ],
    testReports: [
      {
        runNumber: 1,
        stage: 'TESTING',
        success: false,
        exitCode: 1,
        totalTests: 3,
        passedTests: 2,
        failedTests: 1,
        durationSeconds: 0.52,
        executedAt: '2026-12-07T09:10:42Z',
        failures: [
          {
            testName: 'test_filter_by_priority',
            file: 'test_main.py',
            lineNumber: 20,
            failureType: 'AssertionError',
            errorMessage: "assert all(item['priority'] == 'high' for item in high_only.json())",
            traceback: `================================== FAILURES ===================================
___________________________ test_filter_by_priority ___________________________

    def test_filter_by_priority():
        client.post("/tasks", json={"title": "Low priority reading", "priority": "low"})
        client.post("/tasks", json={"title": "High priority exam prep", "priority": "high"})
        high_only = client.get("/tasks", params={"priority": "high"})
>       assert all(item["priority"] == "high" for item in high_only.json())
E       AssertionError: assert False

test_main.py:20: AssertionError`,
          },
        ],
        rawOutput: `============================= test session starts =============================
collected 3 items

test_main.py::test_create_and_complete_task PASSED                       [ 33%]
test_main.py::test_filter_by_priority FAILED                             [ 66%]
test_main.py::test_summary_counts PASSED                                 [100%]

========================= 1 failed, 2 passed in 0.52s =========================`,
      },
      {
        runNumber: 2,
        stage: 'RETESTING',
        success: true,
        exitCode: 0,
        totalTests: 3,
        passedTests: 3,
        failedTests: 0,
        durationSeconds: 0.41,
        executedAt: '2026-12-07T09:11:05Z',
        failures: [],
        rawOutput: `============================= test session starts =============================
collected 3 items

test_main.py::test_create_and_complete_task PASSED                       [ 33%]
test_main.py::test_filter_by_priority PASSED                             [ 66%]
test_main.py::test_summary_counts PASSED                                 [100%]

============================== 3 passed in 0.41s ==============================`,
      },
    ],
    debugReports: [
      {
        iteration: 1,
        status: 'PATCH_APPLIED',
        detectedIssue: 'GET /tasks ignored the optional priority query parameter.',
        errorExplanation:
          'list_tasks() accepted priority: Optional[str] in the signature, but returned db.query(TaskItem).all() without filtering by TaskItem.priority.',
        proposedCorrection:
          'Apply conditional SQLAlchemy .filter(TaskItem.priority == priority) and .filter(TaskItem.completed == completed) before .all().',
        changedFile: 'main.py',
        modifiedFiles: ['main.py'],
        backupPath: '.patchpilot/backups/20261207T091050_main.py.bak',
        beforeCode: `@app.get("/tasks")
def list_tasks(
    priority: Optional[str] = Query(default=None),
    completed: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
):
    return db.query(TaskItem).all()`,
        afterCode: `@app.get("/tasks")
def list_tasks(
    priority: Optional[str] = Query(default=None),
    completed: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(TaskItem)
    if priority is not None:
        query = query.filter(TaskItem.priority == priority)
    if completed is not None:
        query = query.filter(TaskItem.completed == completed)
    return query.all()`,
      },
    ],
    documentation: {
      title: 'Student Task Manager',
      overview:
        'A lightweight FastAPI + SQLite REST API for managing student tasks with priority levels, deadlines, completion toggling, and summary metrics.',
      architectureSummary:
        'Modular FastAPI application backed by SQLite3 via SQLAlchemy ORM (database.py, models.py, main.py) with pytest integration coverage (test_main.py).',
      installationInstructions: 'pip install -r requirements.txt',
      usageInstructions: 'uvicorn main:app --host 127.0.0.1 --port 8000 --reload',
      testingInstructions: 'pytest -v',
      knownLimitations: [
        'Demo artifact preview — live backend integration is pending manual wiring.',
        'Local SQLite single-file database intended for prototype workloads.',
      ],
      rawMarkdown: `# Student Task Manager

A lightweight FastAPI + SQLite REST API for managing student tasks with priority levels, deadlines, completion toggling, and summary metrics.

## Architecture
- \`database.py\` — SQLite engine and \`SessionLocal\` dependency
- \`models.py\` — SQLAlchemy \`TaskItem\` model
- \`main.py\` — FastAPI CRUD, filtering, and summary endpoints
- \`test_main.py\` — Automated \`TestClient\` verification suite

## Setup & Installation
\`\`\`bash
pip install -r requirements.txt
\`\`\`

## Running the Application
\`\`\`bash
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
\`\`\`

## Testing Summary
- **Status:** PASSED (after 1 self-healing debug cycle)
- **Passed:** 3 / 3
`,
    },
    logs: [
      {
        id: 1,
        timestamp: '2026-12-07T09:10:00Z',
        level: 'INFO',
        source: 'orchestrator',
        eventType: 'workflow.started',
        message: "[DEMO] Orchestrator started workflow for 'Student Task Manager'.",
      },
      {
        id: 2,
        timestamp: '2026-12-07T09:10:15Z',
        level: 'INFO',
        source: 'requirements_agent',
        eventType: 'agent.completed',
        message: '[DEMO] Requirements Analysis Agent persisted .patchpilot/requirements.json.',
      },
      {
        id: 3,
        timestamp: '2026-12-07T09:10:28Z',
        level: 'INFO',
        source: 'architecture_agent',
        eventType: 'agent.completed',
        message: '[DEMO] Architecture Design Agent planned 5 files in file_manifest.',
      },
      {
        id: 4,
        timestamp: '2026-12-07T09:10:38Z',
        level: 'INFO',
        source: 'coding_agent',
        eventType: 'agent.completed',
        message: '[DEMO] Software Coding Agent wrote 5 AST-validated files.',
      },
      {
        id: 5,
        timestamp: '2026-12-07T09:10:42Z',
        level: 'WARNING',
        source: 'testing_agent',
        eventType: 'testing.completed',
        message: '[DEMO] Test run #1: passed=2, failed=1. Initiating debug cycle 1 of 3.',
      },
      {
        id: 6,
        timestamp: '2026-12-07T09:10:55Z',
        level: 'INFO',
        source: 'debugging_agent',
        eventType: 'debugging.completed',
        message: '[DEMO] Debugging cycle 1 finished (PATCH_APPLIED to main.py).',
      },
      {
        id: 7,
        timestamp: '2026-12-07T09:11:05Z',
        level: 'INFO',
        source: 'testing_agent',
        eventType: 'testing.completed',
        message: '[DEMO] Retest run #2: passed=3, failed=0.',
      },
      {
        id: 8,
        timestamp: '2026-12-07T09:11:18Z',
        level: 'INFO',
        source: 'documentation_agent',
        eventType: 'workflow.completed',
        message: '[DEMO] Documentation generated and workflow marked COMPLETED.',
      },
    ],
  },
  {
    id: 'demo-proj-inventory-002',
    workflowId: 'demo-wf-inventory-002',
    name: 'Inventory Stock Alert Service',
    description:
      'Build a warehouse inventory service with SKU tracking, reorder threshold alerts, and stock reservation endpoints.',
    targetLanguage: 'python',
    framework: 'fastapi',
    database: 'sqlite',
    targetStack: 'fastapi_sqlite',
    additionalRequirements: 'Reject negative stock updates with HTTP 409.',
    workflowState: 'CREATED',
    retryCount: 0,
    maxRetries: 3,
    createdAt: '2026-12-07T10:30:00Z',
    updatedAt: '2026-12-07T10:30:00Z',
    isDemoData: true,
    stages: [
      {
        id: 'REQUIREMENTS',
        order: 1,
        name: 'Requirements Analysis Agent',
        shortTitle: 'Requirements',
        description: 'Extracts structured requirements and domain entities.',
        status: 'Pending',
        progressPercent: 0,
        durationSeconds: null,
        tokenUsage: 0,
        inputSummary: 'Warehouse inventory prompt (118 chars)',
        outputSummary: 'Awaiting demo run',
        details: ['Ready to analyze SKU & threshold rules'],
      },
      {
        id: 'ARCHITECTURE',
        order: 2,
        name: 'Architecture Design Agent',
        shortTitle: 'Architecture',
        description: 'Designs modular files and REST endpoint specs.',
        status: 'Pending',
        progressPercent: 0,
        durationSeconds: null,
        tokenUsage: 0,
        inputSummary: 'RequirementsSpecification',
        outputSummary: 'Awaiting upstream stage',
        details: ['Will produce file_manifest'],
      },
      {
        id: 'CODING',
        order: 3,
        name: 'Software Coding Agent',
        shortTitle: 'Coding',
        description: 'Writes AST-verified Python application files.',
        status: 'Pending',
        progressPercent: 0,
        durationSeconds: null,
        tokenUsage: 0,
        inputSummary: 'ArchitectureSpecification',
        outputSummary: 'Awaiting upstream stage',
        details: ['Pre-write AST & manifest validation'],
      },
      {
        id: 'TESTING',
        order: 4,
        name: 'Automated Testing Agent',
        shortTitle: 'Testing',
        description: 'Runs pytest inside isolated workspace.',
        status: 'Pending',
        progressPercent: 0,
        durationSeconds: null,
        tokenUsage: 0,
        inputSummary: 'GeneratedProjectArtifacts',
        outputSummary: 'Awaiting upstream stage',
        details: ['Allowlisted pytest execution'],
      },
      {
        id: 'DEBUGGING',
        order: 5,
        name: 'Self-Healing Debugging Agent',
        shortTitle: 'Debugging',
        description: 'Diagnoses failures and patches with backups.',
        status: 'Pending',
        progressPercent: 0,
        durationSeconds: null,
        tokenUsage: 0,
        inputSummary: 'Failing TestExecutionReport',
        outputSummary: 'Idle until failure',
        details: ['Max 3 bounded cycles'],
      },
      {
        id: 'DOCUMENTATION',
        order: 6,
        name: 'Technical Documentation Agent',
        shortTitle: 'Documentation',
        description: 'Generates README.md from verified artifacts.',
        status: 'Pending',
        progressPercent: 0,
        durationSeconds: null,
        tokenUsage: 0,
        inputSummary: 'Verified artifacts + passing tests',
        outputSummary: 'Awaiting upstream stage',
        details: ['Writes README.md only'],
      },
    ],
    files: [],
    testReports: [],
    debugReports: [],
    documentation: null,
    logs: [
      {
        id: 1,
        timestamp: '2026-12-07T10:30:00Z',
        level: 'INFO',
        source: 'demo_simulator',
        eventType: 'workflow.created',
        message: "[DEMO] Project 'Inventory Stock Alert Service' initialized in CREATED state.",
      },
    ],
  },
];
