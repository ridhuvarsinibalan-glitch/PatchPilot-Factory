# PatchPilot Factory — Section 3 Technical Report
## Multi-Agent System Architecture & Orchestration Design

> **Document:** `docs/SECTION_3_REPORT.md`  
> **Section:** Section 3 — Multi-Agent System Architecture & Orchestration Design  
> **Target Project:** `D:\COLLEGE\patchpilot-factory` (Project 2)  
> **Reference Project:** `D:\COLLEGE\patchpilot` (Project 1 - Read Only)  
> **Author:** Senior Multi-Agent Systems Architect & Technical Mentor  
> **Date:** 2026-11-30  
> **Status:** COMPLETED & ARCHITECTURE BASELINED  

---

## 1. Executive Summary

Section 3 of **PatchPilot Factory** (Assignment 2: *Build an Agentic Software Factory* for AIVAR Innovations) has been successfully executed, documented, and verified.

Using the baseline requirements, agent specifications, and scope boundaries established in Section 2, Section 3 delivered a comprehensive, implementation-ready architectural blueprint for the autonomous software factory. 

All seven architectural specification documents have been authored and deposited in `D:\COLLEGE\patchpilot-factory\docs\`:
1. `MULTI_AGENT_ARCHITECTURE.md`
2. `ORCHESTRATOR_DESIGN.md`
3. `AGENT_COMMUNICATION_AND_CONTEXT.md`
4. `TOOL_AND_SECURITY_ARCHITECTURE.md`
5. `LLM_AND_EVENT_ARCHITECTURE.md`
6. `ARCHITECTURE_DECISION_RECORDS.md`
7. `SECTION_3_REPORT.md`

In strict adherence to the **Section 3 Stop Condition**, this section remained purely architectural: no source code classes, database tables, API routes, or package dependencies were implemented.

---

## 2. Summary of Work Completed

### 2.1 Multi-Agent System Architecture
- Defined a **6-Layer Architectural Hierarchy**: Presentation (React), API (FastAPI), Orchestration (State Machine), Agent (6 Specialized Agents), Shared Services (Gemini, Tool Dispatcher, Workspace Manager), and Persistence (SQLite + NTFS Filesystem).
- Designed the internal workflows, input/output schemas, and execution boundaries for all six specialized agents.
- Formulated a deterministic, sequential execution model that eliminates non-deterministic agent chatter.

### 2.2 Central Orchestrator Design
- Designed the Central Orchestrator as a deterministic Python state machine with **19 enumerated core responsibilities**.
- Formulated the **11-state lifecycle** (`CREATED`, `REQUIREMENTS_ANALYSIS`, `ARCHITECTURE_DESIGN`, `CODE_GENERATION`, `TESTING`, `DEBUGGING`, `RETESTING`, `DOCUMENTATION`, `COMPLETED`, `FAILED`, `CANCELLED`).
- Established the full State Transition Matrix with explicit triggers, guard conditions, and failure destinations.
- Designed the bounded self-healing debug loop (hard-capped at 3 retry cycles).

### 2.3 Agent Communication & Shared Context
- Designed the uniform `BaseAgent` abstract interface (`execute(context) -> AgentResult`).
- Formulated the `ProjectContext` unified shared data structure.
- Separated project data into **Shared Context**, **Persistent Artifacts** (`.patchpilot/*.json`), and **Execution History** (SQLite).
- Documented concrete JSON payload examples for every inter-agent handoff.

### 2.4 Tool System & RBAC Security
- Designed the centralized `ToolRegistry` and `ToolDispatcher`.
- Established the immutable **Role-Based Access Control (RBAC)** matrix enforced programmatically at the dispatcher level.
- Designed filesystem path traversal prevention (`resolve_safe_path()`) locking operations to `workspaces/{project_id}/`.
- Specified command runner security: allowlisting (`pytest` only), execution timeout (30s), output cap (50 KB), and `shell=False`.

### 2.5 LLM Service & Real-Time Event Architecture
- Designed the centralized `GeminiService` adapting Project 1's standard library `urllib.request` transport to avoid Windows Python 3.13 SSL EOF disconnects.
- Built-in automatic model failover (`gemini-2.5-flash` $\rightarrow$ `gemini-2.0-flash`) and exponential backoff on 429 rate limits.
- Designed Server-Sent Events (SSE) telemetry on `/api/projects/{id}/events` supporting **14 standardized event contracts**.

### 2.6 Architecture Decision Records (ADRs)
- Formulated **10 formal Architecture Decision Records** (ADR-001 through ADR-010) documenting the context, decisions, alternatives considered, technical justifications, and trade-offs.

---

## 3. Architecture Validation Checklist

The completed architecture was rigorously verified against the Section 3 requirements:

- [x] **Distinct Agent Responsibilities:** All six agents have single-purpose, non-overlapping SDLC responsibilities.
- [x] **Defined Contracts:** Every agent has explicit, strongly-typed Pydantic v2 input and output models.
- [x] **Orchestrator Control:** The state machine exclusively governs workflow progression and agent scheduling.
- [x] **Deterministic Transitions:** All 11 states have explicit trigger events and guard conditions.
- [x] **Structured Handoffs:** Zero unstructured chat turn passing; all transfers rely on Pydantic schemas.
- [x] **Shared Context Architecture:** `ProjectContext` holds validated state; agents receive only relevant slices.
- [x] **Artifact Persistence:** Double-persisted to `workspaces/{project_id}/.patchpilot/` and SQLite `artifacts` table.
- [x] **Dispatcher-Enforced RBAC:** Tool permissions are checked programmatically by Python code, not prompts.
- [x] **Filesystem Sandboxing:** All operations are path-validated against `workspaces/{project_id}/`.
- [x] **Command Safety Controls:** Allowlisted to `pytest`, 30s timeout, 50 KB output limit, `shell=False`.
- [x] **Centralized LLM Service:** Single Gemini service with failover; no scattered API clients.
- [x] **Zero-Simulation Testing:** Subprocess `pytest` execution with real exit code parsing.
- [x] **Bounded Debugging Loop:** Hard-capped at 3 retry cycles before transitioning to `FAILED`.
- [x] **Historical Preservation:** Previous failed test logs and patches are never overwritten.
- [x] **SSE Event Contracts:** 14 discrete event schemas defined with zero chain-of-thought leakage.
- [x] **No Unnecessary RAG:** RAG excluded from MVP greenfield generation (per ADR-010).
- [x] **P0 MVP Alignment:** Matches all requirements from Sections 1 and 2.
- [x] **Zero Contradictions:** No conflicts with approved requirements.
- [x] **Strict Stop Condition:** Zero application code, APIs, or database migrations written.

---

## 4. Academic Viva & Technical Defense Guide

Use these structured explanations to defend the multi-agent architecture during project evaluation:

### Q1: How does PatchPilot Factory guarantee that agents do not execute unintended tools or access private files?
> *"We enforce security at the **Tool Dispatcher level**, not through LLM system prompts. Every tool call must pass through `ToolDispatcher.dispatch(tool_name, args, agent_role)`. The dispatcher checks an immutable in-code RBAC matrix. If the Requirements Agent attempts to write a file, or if the Coding Agent attempts to run a terminal command, the dispatcher immediately raises a `PermissionError`. Furthermore, all filesystem paths are canonicalized against the project's root using `Path.resolve()`; any path containing `..` or resolving outside `workspaces/{project_id}/` triggers an immediate `SecurityException`."*

### Q2: Why did we choose Server-Sent Events (SSE) over WebSockets for real-time telemetry?
> *"Telemetry in our software factory is **strictly unidirectional** (from the backend Orchestrator to the browser UI). WebSockets introduce bidirectional complexity, handshake overhead, and stateful socket management. SSE operates over standard HTTP, natively supports automatic browser reconnection, works seamlessly through enterprise proxies, and uses a clean `text/event-stream` format. For a dashboard displaying pipeline progress, console logs, and test results, SSE is simpler, more resilient, and architecturally superior."*

### Q3: How does the system handle LLM rate limits (HTTP 429) during long pipeline runs?
> *"Our centralized `GeminiService` implements a two-tier resilience strategy. First, it applies exponential backoff delays (2s, 4s, 8s). Second, if rate limits persist on the primary model (`gemini-2.5-flash`), the service automatically fails over to the secondary tier (`gemini-2.0-flash`). Because this logic is encapsulated inside a single centralized service, all six agents benefit from automatic failover without duplicating network handling code."*

### Q4: Why is the debugging loop capped at 3 retries?
> *"In automated code repair, if a defect is caused by a minor typo, schema mismatch, or import error, an agent will typically diagnose and resolve it in 1 or 2 iterations. If an error persists after 3 cycles, it almost always indicates a fundamental architectural flaw or missing dependency that the model cannot solve through localized patching. Capping the loop at 3 cycles acts as an essential **circuit breaker**, preventing infinite loops, token exhaustion, and runaway API costs."*

---

## 5. Strict Stop Condition Compliance

Section 3 is **COMPLETE**.

In compliance with explicit instructions:
- **No Orchestrator code, agent classes, database models, or FastAPI endpoints were implemented.**
- **No dependencies were installed.**
- **Section 4 has NOT been started.**
- **Project 1 (`D:\COLLEGE\patchpilot`) remains completely untouched in read-only mode.**

**Awaiting user review and explicit approval before proceeding to Section 4 (Database and Backend Foundation).**
