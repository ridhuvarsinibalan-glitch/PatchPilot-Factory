# PatchPilot Factory — LLM & Real-Time Event Architecture

> **Document Version:** 1.0.0  
> **Target Project:** `D:\COLLEGE\patchpilot-factory` (Project 2)  
> **Organization:** AIVAR Innovations  
> **Status:** ARCHITECTURE BASELINED  
> **Author:** Senior AI Systems Architect & Backend Architect  
> **Date:** 2026-11-30  

---

## 1. Centralized Gemini LLM Service Architecture

In Project 1, development on Windows 11 with Python 3.13 uncovered a critical operating-system issue: high-level async HTTP libraries (such as `httpx` and `aiohttp`) occasionally suffered from abrupt SSL EOF disconnections during TLS handshakes with `generativelanguage.googleapis.com`. Project 1 successfully solved this by implementing a **standard library `urllib.request` REST transport**.

PatchPilot Factory adapts this battle-tested solution into a **single, centralized, enterprise-grade LLM service**.

### 1.1 Why a Single Centralized Service?
- **Unified Key & Connection Management:** Prevents scattering API keys or client instantiations across six agent modules.
- **Coordinated Rate Limiting & Quota Tracking:** Manages API call volumes centrally to prevent self-inflicted 429 errors.
- **Global Model Failover:** Automatically reroutes requests from primary (`gemini-2.5-flash`) to secondary (`gemini-2.0-flash`) across all agents if quota or outage occurs.
- **Strict Secret Isolation:** Ensures API keys are injected via environment variables (`GEMINI_API_KEY`) and are never written to logs, disk artifacts, or SSE streams.

```
                              +---------------------------------------+
                              |      Specialized Agent Invocation     |
                              |  (Requirements, Arch, Coding, etc.)   |
                              +-------------------+-------------------+
                                                  |
                                                  ▼
                              +---------------------------------------+
                              |      Centralized Gemini Service       |
                              +-------------------+-------------------+
                                                  |
                    ┌─────────────────────────────┴─────────────────────────────┐
                    ▼                                                           ▼
       [Primary Model: gemini-2.5-flash]                           [Failover: gemini-2.0-flash]
                    │                                                           │
        HTTP 200    │      HTTP 429 / 503                                       │
        Success     └───────────────────────────┐                               │
                    │                           ▼                               │
                    │               [Exponential Backoff: 2s, 4s, 8s]           │
                    │                           │                               │
                    │                           └───────────────────────────────┘
                    ▼                                                           │
       [Pydantic v2 Schema Validation] <────────────────────────────────────────┘
                    │
                    ▼
       [Validated Structured Payload]
```

---

## 2. LLM Service Specifications

### 2.1 Interface & Request Construction
The Gemini service exposes a unified asynchronous method:
```python
class GeminiService:
    async def generate_structured(
        self,
        system_instruction: str,
        user_prompt: str,
        response_schema: Type[BaseModel],
        temperature: float = 0.2,
        max_output_tokens: int = 4096
    ) -> BaseModel:
        """
        Executes a REST request to Gemini using standard library urllib transport.
        Enforces structured JSON output validated against response_schema.
        """
```

### 2.2 Native Structured Output Integration
The service leverages the Gemini REST API's native structured output capabilities:
- `generationConfig.responseMimeType = "application/json"`
- `generationConfig.responseSchema = response_schema.model_json_schema()`

This ensures that the model emits syntactically valid JSON matching our Pydantic contracts on the first pass, drastically reducing JSON parsing failures and secondary correction calls.

### 2.3 Transient Failure & Failover Policy
```python
RETRY_DELAYS = [2.0, 4.0, 8.0]
MODELS_PRIORITY = ["gemini-2.5-flash", "gemini-2.0-flash"]
```
1. If Gemini returns HTTP 429 (Resource Exhausted) or HTTP 503 (Unavailable), the service sleeps for 2 seconds and retries.
2. If the primary model fails on the second attempt, the request immediately fails over to `gemini-2.0-flash`.
3. If all retry attempts across both models are exhausted, the service raises a `LLMQuotaExceededException`, allowing the Orchestrator to transition gracefully to `FAILED`.

---

## 3. Agent-Specific Prompt Management

System instructions are decoupled from agent execution logic and managed in dedicated prompt templates:

```
+----------------------------------------------------------------------------------------------------+
|                                    PROMPT TEMPLATE STRUCTURE                                       |
+-------------------+--------------------------------------------------------------------------------+
| Component         | Content Specification                                                          |
+-------------------+--------------------------------------------------------------------------------+
| 1. Persona/Role   | Explicit domain identity (e.g., "You are the Senior Systems Architect...").    |
| 2. Objectives     | Bulleted list of required tasks and analysis steps.                            |
| 3. Hard Boundary  | Strict prohibitions (e.g., "Do NOT write code; output architecture only.").    |
| 4. Input Context  | Injected Pydantic artifact JSON from prior stages.                             |
| 5. Output Schema  | Formal schema definition with instructions to populate all fields.             |
+-------------------+--------------------------------------------------------------------------------+
```

---

## 4. Real-Time Event Architecture (Server-Sent Events)

### 4.1 SSE Architecture Overview
The user interface connects to `/api/projects/{id}/events` via standard W3C `EventSource`. The backend uses an asynchronous in-memory event bus (`EventBus`) to broadcast lifecycle milestones, agent thoughts, tool calls, and test outputs without requiring complex WebSocket setups.

```mermaid
sequenceDiagram
    autonumber
    actor Browser as Frontend UI (React)
    participant API as FastAPI /events Endpoint
    participant Bus as In-Memory EventBus
    participant Orch as Central Orchestrator
    participant Agent as Specialized Agent

    Browser->>API: GET /api/projects/{id}/events (Accept: text/event-stream)
    API-->>Browser: HTTP 200 OK (Connection: keep-alive)
    
    Orch->>Bus: publish("workflow_started")
    Bus-->>API: Yield Event
    API-->>Browser: event: workflow_started\ndata: {"status": "RUNNING"}\n\n
    
    Agent->>Bus: publish("tool_execution_started", {"tool": "write_file", "path": "main.py"})
    Bus-->>API: Yield Event
    API-->>Browser: event: tool_execution_started\ndata: {"file": "main.py"}\n\n
    
    Orch->>Bus: publish("test_completed", {"passed": 5, "failed": 0})
    Bus-->>API: Yield Event
    API-->>Browser: event: test_completed\ndata: {"passed": 5, "failed": 0}\n\n
```

---

## 5. Catalogue of Event Types & Payload Contracts

The event bus supports **14 standardized event types**:

| # | Event Name | Trigger Condition | Payload Contract | Persistence |
|---|---|---|---|---|
| **1** | `workflow_started` | Orchestrator initializes workflow. | `{"project_id": str, "timestamp": str}` | Yes (`events`) |
| **2** | `workflow_state_changed` | State machine transitions state. | `{"old_state": str, "new_state": str}` | Yes (`events`) |
| **3** | `agent_started` | Agent begins processing stage. | `{"agent_name": str, "stage": str}` | Yes (`tasks`) |
| **4** | `agent_completed` | Agent successfully emits artifact. | `{"agent_name": str, "duration_s": float}`| Yes (`tasks`) |
| **5** | `agent_failed` | Agent encounters unhandled error. | `{"agent_name": str, "error": str}` | Yes (`tasks`) |
| **6** | `artifact_created` | Artifact saved to `.patchpilot/`. | `{"stage": str, "file_path": str}` | Yes (`artifacts`)|
| **7** | `tool_execution_started` | Tool Dispatcher begins tool call. | `{"tool": str, "agent": str, "args": dict}`| Yes (`tool_logs`)|
| **8** | `tool_execution_completed`| Tool Dispatcher finishes tool call.| `{"tool": str, "status": "success", "duration_s": float}` | Yes (`tool_logs`)|
| **9** | `test_started` | Subprocess test runner invoked. | `{"runner": "pytest", "command": str}` | Yes (`events`) |
| **10**| `test_completed` | Subprocess test runner exits. | `{"success": bool, "passed": int, "failed": int, "duration_s": float}` | Yes (`events`) |
| **11**| `debugging_started` | Self-healing repair loop begins. | `{"iteration": int, "failures_count": int}`| Yes (`events`) |
| **12**| `approval_required` | Sensitive tool call awaits signoff.| `{"tool": str, "args": dict, "sha256": str}`| Yes (`events`) |
| **13**| `workflow_completed` | All stages passed; project ready. | `{"duration_total_s": float, "summary": str}`| Yes (`events`) |
| **14**| `workflow_failed` | Terminal error or max retries hit. | `{"error": str, "failed_stage": str}` | Yes (`events`) |

---

## 6. Privacy & Telemetry Guardrails

To prevent cognitive clutter, security exposure, and UI performance degradation:
1. **Zero Chain-of-Thought Leakage:** Private LLM internal deliberation tokens are **never** streamed over SSE. Only sanitized status messages and validated schema outputs are broadcast.
2. **Secret Masking:** Any event payload passing through the `EventBus` is processed through an automated credential scrubbing filter that redacts API keys, tokens, and authorization headers.
3. **Payload Truncation:** Terminal output logs streamed over SSE are hard-truncated at 4 KB per chunk to ensure the browser DOM does not freeze during high-frequency test output streaming.
