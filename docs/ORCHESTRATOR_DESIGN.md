# PatchPilot Factory — Central Orchestrator Design

> **Document Version:** 1.0.0  
> **Target Project:** `D:\COLLEGE\patchpilot-factory` (Project 2)  
> **Organization:** AIVAR Innovations  
> **Status:** ARCHITECTURE BASELINED  
> **Author:** Senior Multi-Agent Systems Architect & Backend Architect  
> **Date:** 2026-11-30  

---

## 1. Orchestrator Role & Architectural Rationale

The **Central Orchestrator** is the supervisory backbone of PatchPilot Factory. It governs execution through a deterministic Python state machine, ensuring that software development tasks are executed in a reliable, ordered, and observable sequence.

### Why a Deterministic Python State Machine?
- **Zero Hallucinated Flow:** Language models are probabilistic and prone to drift if allowed to decide their own scheduling. By anchoring the workflow in a strict, code-enforced Python state machine, state transitions occur **only** when predefined programmatic criteria (e.g., Pydantic schema validation, real subprocess exit codes) are fulfilled.
- **Single Source of Truth:** The Orchestrator alone holds custody of the `ProjectContext`, preventing race conditions, conflicting file writes, or premature phase advances.
- **Deterministic Failure Recovery:** Bounded retry loops (e.g., maximum 3 debugging cycles) are strictly enforced at the state-machine level, guaranteeing that unresolvable bugs cannot cause infinite token-consuming loops.

---

## 2. Orchestrator Responsibilities (The 19 Core Duties)

The Orchestrator's internal implementation encompasses 19 explicit duties:

1. **Request Ingestion:** Receives `ProjectGenerationRequest` from the API layer and sanitizes input.
2. **Workflow Initialization:** Generates a unique UUIDv4 `project_id` and records the initial workflow state in SQLite as `CREATED`.
3. **Workspace Isolation:** Coordinates with the Workspace Manager to provision `workspaces/{project_id}/` on disk.
4. **Context Initialization:** Creates the shared in-memory `ProjectContext` container.
5. **Requirements Invocation:** Dispatches the normalized prompt to the Requirements Analysis Agent.
6. **Requirements Validation:** Validates the emitted `RequirementsSpecification` against its Pydantic v2 schema.
7. **Architecture Invocation:** Injects approved requirements into the Architecture Agent.
8. **Architecture Validation:** Validates `ArchitectureSpecification` and verifies the completeness of the file manifest.
9. **Coding Invocation:** Passes architecture blueprints and workspace path to the Coding Agent.
10. **File Manifest Verification:** Confirms that all files listed in the architecture manifest physically exist on disk and pass Python AST syntax checks.
11. **Testing Invocation:** Dispatches the physical workspace to the Testing Agent.
12. **Test Telemetry Evaluation:** Inspects the returned `TestExecutionReport`. If `success == True`, advances to Documentation.
13. **Defect Routing:** If `success == False`, bundles error tracebacks and failing code into a task for the Debugging Agent.
14. **Retesting Trigger:** Dispatches the patched codebase back to the Testing Agent (`RETESTING`).
15. **Retry Counter Enforcement:** Increments the retry counter on each debug cycle and halts the loop if `retry_count >= 3`.
16. **Documentation Invocation:** Invokes the Documentation Agent to synthesize `README.md` and user guides.
17. **Documentation Verification:** Verifies `README.md` exists on disk and is populated.
18. **Persistence & Archival:** Commits final state (`COMPLETED` or `FAILED`), artifact records, and telemetry logs to SQLite.
19. **Real-Time Event Publishing:** Streams fine-grained lifecycle and telemetry events via SSE throughout the execution.

---

## 3. Workflow States & Transition Matrix

### 3.1 State Definitions
The Orchestrator implements an explicit 11-state lifecycle:

```
+----------------------------------------------------------------------------------------------------+
|                                    11-STATE SDLC LIFECYCLE                                         |
+-------------------+--------------------------------------------------------------------------------+
| State Name        | Phase Description                                                              |
+-------------------+--------------------------------------------------------------------------------+
| CREATED           | Project initialized in SQLite; directory created on disk; awaiting start.      |
| REQUIREMENTS_     | Requirements Agent parsing prompt into functional/non-functional requirements. |
|   ANALYSIS        |                                                                                |
| ARCHITECTURE_     | Architecture Agent designing technology stack, data models, and file manifest. |
|   DESIGN          |                                                                                |
| CODE_GENERATION   | Coding Agent generating complete source files into workspace via tools.        |
| TESTING           | Testing Agent executing automated test suite via local subprocess (pytest).    |
| DEBUGGING         | Debugging Agent analyzing traceback, formulating patch, and modifying files.   |
| RETESTING         | Testing Agent re-executing pytest against the patched workspace.               |
| DOCUMENTATION     | Documentation Agent generating README.md, usage guides, and test summaries.    |
| COMPLETED         | Workflow finished successfully; all tests passing; project ready for use.      |
| FAILED            | Workflow halted due to fatal error, invalid contract, or max retries exceeded. |
| CANCELLED         | Workflow aborted by explicit user request.                                     |
+-------------------+--------------------------------------------------------------------------------+
```

### 3.2 State Transition Matrix & Guards

```
+-------------------------------------------------------------------------------------------------------------------------------+
|                                                STATE TRANSITION TABLE                                                         |
+------------------------+---------------------+-------------------------------+-----------------------+-------------+----------+
| Current State          | Trigger Event       | Guard Condition               | Next State            | Failure Dest| SSE Event|
+------------------------+---------------------+-------------------------------+-----------------------+-------------+----------+
| CREATED                | START_WORKFLOW      | Prompt valid (len >= 10)      | REQUIREMENTS_ANALYSIS | FAILED      | started  |
| REQUIREMENTS_ANALYSIS  | REQS_COMPLETE       | Valid RequirementsSpecification| ARCHITECTURE_DESIGN  | FAILED      | state_chg|
| ARCHITECTURE_DESIGN    | ARCH_COMPLETE       | Valid ArchitectureSpecification| CODE_GENERATION       | FAILED      | state_chg|
| CODE_GENERATION        | CODE_COMPLETE       | All files exist; AST valid    | TESTING               | FAILED      | state_chg|
| TESTING                | TESTS_PASSED        | test_report.success == True   | DOCUMENTATION         | -           | test_comp|
| TESTING                | TESTS_FAILED        | test_report.success == False  | DEBUGGING             | -           | test_comp|
| DEBUGGING              | PATCH_APPLIED       | retry_count < 3               | RETESTING             | FAILED      | state_chg|
| RETESTING              | TESTS_PASSED        | test_report.success == True   | DOCUMENTATION         | -           | test_comp|
| RETESTING              | TESTS_FAILED        | retry_count < 3               | DEBUGGING             | FAILED      | test_comp|
| RETESTING              | TESTS_FAILED        | retry_count >= 3              | FAILED                | -           | failed   |
| DOCUMENTATION          | DOCS_COMPLETE       | README.md exists on disk      | COMPLETED             | FAILED      | completed|
| ANY ACTIVE STATE       | CANCEL_REQUESTED    | None                          | CANCELLED             | -           | cancelled|
+------------------------+---------------------+-------------------------------+-----------------------+-------------+----------+
```

### 3.3 Visual State Machine Diagram

```mermaid
stateDiagram-v2
    [*] --> CREATED
    
    CREATED --> REQUIREMENTS_ANALYSIS: Start Workflow
    REQUIREMENTS_ANALYSIS --> ARCHITECTURE_DESIGN: Requirements Validated
    REQUIREMENTS_ANALYSIS --> FAILED: Parse/Validation Error
    
    ARCHITECTURE_DESIGN --> CODE_GENERATION: Architecture Validated
    ARCHITECTURE_DESIGN --> FAILED: Manifest Error
    
    CODE_GENERATION --> TESTING: Files Created & AST Valid
    CODE_GENERATION --> FAILED: Syntax/Disk Error
    
    TESTING --> DOCUMENTATION: Tests Passed (exit code 0)
    TESTING --> DEBUGGING: Tests Failed (exit code != 0)
    
    DEBUGGING --> RETESTING: Patch Applied (retry < 3)
    DEBUGGING --> FAILED: Patch Failed or Max Retries
    
    RETESTING --> DOCUMENTATION: Retest Passed
    RETESTING --> DEBUGGING: Retest Failed (retry < 3)
    RETESTING --> FAILED: Retest Failed (retry >= 3)
    
    DOCUMENTATION --> COMPLETED: README Generated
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

---

## 4. Agent Invocation Lifecycle & Execution Engine

The Orchestrator executes agents using a standard async lifecycle template:

```python
async def run_stage(self, agent: BaseAgent, expected_schema: Type[BaseModel]) -> BaseModel:
    """Standardized lifecycle for invoking an individual specialized agent."""
    stage_name = self.current_state.name
    
    # 1. Pre-execution telemetry
    await self.event_bus.publish("agent_started", {"stage": stage_name, "project_id": self.project_id})
    
    try:
        # 2. Invoke specialized agent
        result: AgentResult = await agent.execute(self.context)
        
        # 3. Guard: Validate output schema
        if not isinstance(result.payload, expected_schema):
            validated_payload = expected_schema.model_validate(result.payload)
        else:
            validated_payload = result.payload
            
        # 4. Update Shared Context & Persist to disk (.patchpilot/{stage}.json)
        self.context.update_stage(stage_name, validated_payload)
        await self.persist_artifact(stage_name, validated_payload)
        
        # 5. Post-execution telemetry
        await self.event_bus.publish("agent_completed", {"stage": stage_name, "project_id": self.project_id})
        return validated_payload
        
    except ValidationError as ve:
        logger.error(f"Contract violation in stage {stage_name}: {ve}")
        await self.transition_to(WorkflowState.FAILED, error=f"Schema validation failed: {ve}")
        raise
    except Exception as exc:
        logger.error(f"Unhandled exception in stage {stage_name}: {exc}")
        await self.transition_to(WorkflowState.FAILED, error=str(exc))
        raise
```

---

## 5. Failure Recovery & Retry Management

The Orchestrator categorizes failures into **recoverable** and **fatal** errors:

```
+----------------------------------------------------------------------------------------------------+
|                                    FAILURE RECOVERY POLICIES                                       |
+-------------------------+----------------------+---------------------------------------------------+
| Failure Type            | Classification       | Orchestrator Recovery Action                      |
+-------------------------+----------------------+---------------------------------------------------+
| Gemini 429 Rate Limit   | Recoverable Transient| Automatic model failover + exponential backoff.   |
| Pydantic Schema Error   | Recoverable (1 retry)| Re-prompts agent with schema error feedback.      |
| Pytest Test Failure     | Recoverable (Loop)   | Routes to Debugging Agent (up to 3 cycles).       |
| Command Timeout (> 30s) | Recoverable (Loop)   | Kills subprocess; routes stdout/stderr to Debug.  |
| Max Retries Exceeded    | Fatal Terminal       | Transitions to FAILED; preserves all logs.        |
| Path Traversal Violation| Fatal Security Breach| Aborts immediately; logs security violation.      |
| SQLite Storage Failure  | Fatal System Error   | Aborts workflow; writes emergency disk log.       |
+-------------------------+----------------------+---------------------------------------------------+
```

### Self-Healing Feedback Loop Algorithm
```python
async def execute_testing_and_repair_loop(self):
    """Executes the closed-loop test -> debug -> retest cycle up to 3 times."""
    while self.context.retry_count < 3:
        test_report: TestExecutionReport = await self.testing_agent.execute(self.context)
        self.context.test_report = test_report
        
        if test_report.success:
            logger.info("All tests passed successfully.")
            await self.transition_to(WorkflowState.DOCUMENTATION)
            return
            
        # Tests failed: check loop guard
        self.context.retry_count += 1
        logger.warning(f"Tests failed. Initiating Debug Cycle {self.context.retry_count} of 3.")
        
        if self.context.retry_count > 3:
            break
            
        await self.transition_to(WorkflowState.DEBUGGING)
        debug_report: DebuggingReport = await self.debugging_agent.execute(self.context)
        self.context.debugging_history.append(debug_report)
        
        # Advance to Retesting
        await self.transition_to(WorkflowState.RETESTING)

    # If loop terminates without success, mark FAILED
    logger.error("Maximum debugging retries (3) exhausted. Marking workflow FAILED.")
    await self.transition_to(WorkflowState.FAILED, error="Maximum debugging retries (3) exceeded without passing tests.")
```

---

## 6. Workflow Cancellation Handling

When a user submits a cancellation request (`POST /api/projects/{id}/cancel`):
1. The Orchestrator sets an internal `asyncio.Event` (`self.cancel_requested.set()`).
2. If a subprocess is running (e.g., `pytest`), the command runner sends `SIGTERM`, waits 2 seconds, and if still alive, issues `SIGKILL`.
3. The active database transaction is committed with state `CANCELLED`.
4. A `workflow_cancelled` SSE event is emitted to the client.
5. The workspace directory is left intact so the user can inspect partial progress.
