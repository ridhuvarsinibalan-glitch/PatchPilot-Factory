# PatchPilot Factory — Architecture Decision Records (ADRs)

> **Document Version:** 1.0.0  
> **Target Project:** `D:\COLLEGE\patchpilot-factory` (Project 2)  
> **Organization:** AIVAR Innovations  
> **Status:** BASELINED & APPROVED  
> **Author:** Senior AI Systems Architect & Backend Architect  
> **Date:** 2026-11-30  

---

## Index of Architecture Decision Records

| ADR ID | Decision Title | Status |
|---|---|---|
| **ADR-001** | Centralized Orchestrator Pattern vs. Decentralized Swarm | **APPROVED** |
| **ADR-002** | Sequential Stage Execution Model for MVP | **APPROVED** |
| **ADR-003** | Strongly-Typed Pydantic v2 Contract Handoffs | **APPROVED** |
| **ADR-004** | Centralized Shared Context Custody by Orchestrator | **APPROVED** |
| **ADR-005** | Centralized Gemini LLM Service with Urllib REST Transport | **APPROVED** |
| **ADR-006** | Dispatcher-Enforced Role-Based Access Control (RBAC) | **APPROVED** |
| **ADR-007** | Local SQLite Relational Persistence for Factory MVP | **APPROVED** |
| **ADR-008** | Server-Sent Events (SSE) for Unidirectional Telemetry | **APPROVED** |
| **ADR-009** | Bounded Self-Healing Debug Loop Capped at 3 Cycles | **APPROVED** |
| **ADR-010** | Exclusion of SentenceTransformers / FAISS RAG from MVP | **APPROVED** |

---

### ADR-001: Centralized Orchestrator Pattern vs. Decentralized Swarm
- **Context:** Multi-agent architectures can be organized as peer-to-peer swarms (where agents message each other opportunistically) or centralized orchestrators (where a supervisor controls state and handoffs).
- **Decision:** Adopt a deterministic, centralized Python State Machine Orchestrator (Hub-and-Spoke pattern).
- **Alternatives Considered:** Decentralized Agent Swarm (AutoGen / CrewAI style peer chat).
- **Reasoning:** In software engineering, the SDLC is inherently sequential and gated. Peer-to-peer swarms produce non-deterministic conversation loops, high token consumption, and difficulty in proving termination. A state machine guarantees predictable execution, reliable error handling, and complete reproducibility.
- **Consequences:** Eliminates agent chatter; simplifies testing; requires explicit state modeling for every stage.

---

### ADR-002: Sequential Stage Execution Model for MVP
- **Context:** Certain software engineering tasks can theoretically run in parallel (e.g., generating documentation while testing).
- **Decision:** Execute all SDLC phases strictly sequentially for the P0 MVP: Requirements $\rightarrow$ Architecture $\rightarrow$ Coding $\rightarrow$ Testing $\rightarrow$ (Debug Loop) $\rightarrow$ Documentation.
- **Alternatives Considered:** Parallel asynchronous execution of testing and documentation; speculative pre-generation.
- **Reasoning:** Testing requires complete code; documentation requires actual test outcomes. Parallelism introduces complex concurrency locks on physical workspace files without offering tangible latency benefits for small-to-medium greenfield projects.
- **Consequences:** Maximizes predictability and code safety; simplifies mental model for grading and viva.

---

### ADR-003: Strongly-Typed Pydantic v2 Contract Handoffs
- **Context:** AI agents need a protocol to pass information between SDLC stages.
- **Decision:** Mandate that all inter-agent handoffs use strictly validated Pydantic v2 schemas (`RequirementsSpecification`, `ArchitectureSpecification`, etc.).
- **Alternatives Considered:** Unstructured markdown string passing; raw dictionary dumping.
- **Reasoning:** Passing unstructured markdown leads to prompt dilution, lost parameters, and parsing fragility. Pydantic v2 guarantees schema enforcement, runtime validation, automated JSON schema generation for Gemini, and seamless SQLite serialization.
- **Consequences:** Zero schema ambiguity; errors are caught programmatically before downstream agents execute.

---

### ADR-004: Centralized Shared Context Custody by Orchestrator
- **Context:** Multiple agents need access to historical project data and prior stage outputs.
- **Decision:** The Orchestrator alone maintains custody of `ProjectContext` and injects only the required validated artifact slice into each specialized agent.
- **Alternatives Considered:** Appending the full conversation history to every LLM turn.
- **Reasoning:** Appending entire conversation histories degrades instruction adherence, wastes tokens, and risks context truncation. Slicing context gives each agent only what it needs to succeed.
- **Consequences:** Highly efficient token usage; prevents cross-agent context contamination.

---

### ADR-005: Centralized Gemini LLM Service with Urllib REST Transport
- **Context:** In Project 1 on Windows 11 with Python 3.13, async HTTP clients (`httpx`) caused occasional SSL EOF disconnects. Furthermore, having six agents instantiate separate LLM clients creates connection chaos.
- **Decision:** Build a single, centralized `GeminiService` utilizing the standard library `urllib.request` REST transport, configured with automatic failover between `gemini-2.5-flash` and `gemini-2.0-flash`.
- **Alternatives Considered:** Scattered `google-genai` SDK instances; async `httpx` transport.
- **Reasoning:** Proven 100% stable in Project 1 on the exact workstation runtime; centralizes API key management, exponential backoff, rate limiting, and structured response parsing.
- **Consequences:** Highly reliable network transport; zero SSL EOF crashes; robust quota failover.

---

### ADR-006: Dispatcher-Enforced Role-Based Access Control (RBAC)
- **Context:** Agents interact with physical workspace files and execute terminal commands.
- **Decision:** Enforce tool permissions at the `ToolDispatcher` level using an immutable RBAC matrix.
- **Alternatives Considered:** Prompt-only instructions (telling the agent "Do not use run_command").
- **Reasoning:** LLMs can be jailbroken or hallucinate tool calls. Security boundaries must be programmatic in Python code. If the Requirements Agent attempts to call `write_file`, the Dispatcher throws `PermissionError` immediately.
- **Consequences:** True least-privilege security; prevents unauthorized file writes or command execution.

---

### ADR-007: Local SQLite Relational Persistence for Factory MVP
- **Context:** Factory projects, tasks, states, artifacts, and logs require persistent storage.
- **Decision:** Use SQLite 3 via SQLAlchemy engine for all metadata and event persistence.
- **Alternatives Considered:** PostgreSQL; MongoDB; pure flat-file JSON logging.
- **Reasoning:** Zero external daemon configuration; completely self-contained on Windows; ACID transaction safety; perfectly suited for single-workstation local development and grading.
- **Consequences:** Instant setup; 0 infrastructure footprint; easy inspection via DB tools.

---

### ADR-008: Server-Sent Events (SSE) for Unidirectional Telemetry
- **Context:** The frontend needs real-time updates of pipeline progress, agent thoughts, and logs.
- **Decision:** Implement SSE (`text/event-stream`) on endpoint `/api/projects/{id}/events`.
- **Alternatives Considered:** WebSockets; HTTP polling.
- **Reasoning:** Telemetry from backend to frontend is strictly unidirectional. SSE runs over standard HTTP, avoids WebSocket handshake and connection state complexity, supports automatic browser reconnection, and is lightweight.
- **Consequences:** Smooth, real-time UI updates with minimal backend complexity.

---

### ADR-009: Bounded Self-Healing Debug Loop Capped at 3 Cycles
- **Context:** When generated code fails tests, the system must attempt automated defect repair.
- **Decision:** Implement a closed-loop `Testing -> Debugging -> Retesting` cycle strictly capped at **3 retry iterations**.
- **Alternatives Considered:** Unbounded `while` loop until passing; single-shot fail-fast without debugging.
- **Reasoning:** Single-shot generation fails on minor syntax/schema bugs that are easily repaired. However, an unbounded loop risks infinite execution and quota exhaustion on fundamental design flaws. Three retries strikes the optimal balance between resilience and safety.
- **Consequences:** Recovers from ~70% of routine coding bugs while guaranteeing pipeline termination.

---

### ADR-010: Exclusion of SentenceTransformers / FAISS RAG from MVP
- **Context:** Project 1 included a local RAG pipeline using SentenceTransformers and FAISS.
- **Decision:** Exclude the heavy RAG stack from the Project 2 Greenfield Factory MVP.
- **Alternatives Considered:** Forcing RAG integration into the greenfield generation pipeline.
- **Reasoning:** Project 2 builds new applications from scratch (greenfield). There is no existing codebase to semantically search. Loading PyTorch, SentenceTransformers, and FAISS consumes 1.5 GB of RAM and adds cold-start delays without adding value. RAG is deferred to P2 for legacy refactoring.
- **Consequences:** Lightweight, fast backend startup; zero heavy PyTorch dependencies for MVP.
