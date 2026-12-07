"""Comprehensive offline tests for Section 6: Workflow API, Execution Manager, and SSE."""

import asyncio
import json
import threading
import time
from typing import Dict, List
import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents import CodeGenerationBundle
from app.api.deps import (
    get_event_bus,
    get_execution_manager,
    get_sse_heartbeat_seconds,
    get_workspace_service,
)
from app.core.exceptions import ConflictError
from app.database.repository import EventRepository, ProjectRepository, WorkflowRepository
from app.database.session import get_db
from app.llm import LLMProviderError, MockLLMProvider
from app.main import create_app
from app.schemas.enums import WorkflowState
from app.services.event_bus import WorkflowEventBus, format_sse_frame
from app.services.execution_manager import WorkflowExecutionManager
from app.services.execution_service import WorkspaceExecutionService


def _parse_sse_frames(raw_text: str) -> List[Dict[str, object]]:
    """Parse SSE text stream into structured frames (comments and events)."""
    frames: List[Dict[str, object]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip():
            continue
        lines = block.splitlines()
        if all(line.startswith(":") for line in lines):
            frames.append({"comment": lines[0]})
            continue
        frame: Dict[str, object] = {}
        for line in lines:
            if line.startswith("id:"):
                frame["id"] = int(line[3:].strip())
            elif line.startswith("event:"):
                frame["event"] = line[6:].strip()
            elif line.startswith("data:"):
                frame["data"] = json.loads(line[5:].strip())
        if frame:
            frames.append(frame)
    return frames


def _build_isolated_api(
    temp_env,
    workspace_service,
    llm_factory=None,
    heartbeat_seconds: float = 0.05,
):
    """Build an isolated FastAPI app, EventBus, and ExecutionManager for Section 6 tests."""
    event_bus = WorkflowEventBus()
    exec_manager = WorkflowExecutionManager(
        session_factory=temp_env["SessionLocal"],
        llm_provider_factory=llm_factory or MockLLMProvider,
        workspace_service=workspace_service,
        execution_service_factory=lambda: WorkspaceExecutionService(
            workspace_service=workspace_service
        ),
        event_bus=event_bus,
    )
    app = create_app(initialize_runtime=False)

    def _override_db():
        db = temp_env["SessionLocal"]()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_workspace_service] = lambda: workspace_service
    app.dependency_overrides[get_event_bus] = lambda: event_bus
    app.dependency_overrides[get_execution_manager] = lambda: exec_manager
    app.dependency_overrides[get_sse_heartbeat_seconds] = lambda: heartbeat_seconds
    return app, exec_manager, event_bus


def test_workflow_api_create_retrieve_cancel_and_validation(temp_env, workspace_service):
    """Verify POST /api/workflows, GET /api/workflows/{id}, validation 422s, 404s, and cancellation."""
    app, exec_manager, _ = _build_isolated_api(temp_env, workspace_service)
    with TestClient(app) as client:
        # Invalid prompt (< 10 chars) must return 422
        bad_res = client.post("/api/workflows", json={"prompt": "short"})
        assert bad_res.status_code == 422

        # Out-of-bounds max_retries (4, 5) must return 422; 0, 1, 3 are valid
        for invalid_retry in (4, 5):
            bad_retry_res = client.post(
                "/api/workflows",
                json={
                    "prompt": "Build a valid task manager with FastAPI and SQLite.",
                    "max_retries": invalid_retry,
                },
            )
            assert bad_retry_res.status_code == 422

        # Missing workflow must return 404
        assert client.get("/api/workflows/nonexistent-id").status_code == 404
        assert client.post("/api/workflows/nonexistent-id/start").status_code == 404

        # Valid workflow creation from natural-language prompt
        create_res = client.post(
            "/api/workflows",
            json={
                "name": "Student Task Factory App",
                "prompt": "Build a student task manager with deadlines and priority filtering.",
                "target_stack": "fastapi_sqlite",
                "max_retries": 3,
            },
        )
        assert create_res.status_code == 201
        wf = create_res.json()
        wf_id = wf["id"]
        proj_id = wf["project_id"]
        assert wf["current_state"] == "CREATED"
        assert wf["status"] == "CREATED"
        assert workspace_service.get_project_workspace(proj_id).exists()

        # Retrieve comprehensive details
        detail_res = client.get(f"/api/workflows/{wf_id}")
        assert detail_res.status_code == 200
        detail = detail_res.json()
        assert detail["project_name"] == "Student Task Factory App"
        assert "deadlines" in detail["project_description"]
        assert detail["agent_executions"] == []
        assert detail["test_reports"] == []

        # Cancel created workflow cleanly
        cancel_res = client.post(f"/api/workflows/{wf_id}/cancel")
        assert cancel_res.status_code == 200
        assert cancel_res.json()["status"] == "CANCELLED"

        # Cancelling or starting an already terminal workflow returns 409 Conflict
        assert client.post(f"/api/workflows/{wf_id}/cancel").status_code == 409
        assert client.post(f"/api/workflows/{wf_id}/start").status_code == 409

        # Events endpoint shows workflow_created and workflow_cancelled
        events_res = client.get(f"/api/workflows/{wf_id}/events")
        assert events_res.status_code == 200
        evt_types = [e["event_type"] for e in events_res.json()]
        assert evt_types == ["workflow_created", "workflow_cancelled"]


@pytest.mark.anyio
async def test_execution_manager_async_concurrent_duplicate_and_crash_handling(
    temp_env, workspace_service
):
    """Verify async execution, duplicate start prevention, concurrent isolation, and crash safety."""
    app, exec_manager, _ = _build_isolated_api(temp_env, workspace_service)

    # Create two isolated projects/workflows
    db = temp_env["SessionLocal"]()
    try:
        p1 = "proj-conc-1"
        p2 = "proj-conc-2"
        ws1 = workspace_service.initialize_workspace(p1)
        ws2 = workspace_service.initialize_workspace(p2)
        ProjectRepository(db).create(p1, "App One", "Build FastAPI app one with tests.", "fastapi_sqlite", str(ws1))
        ProjectRepository(db).create(p2, "App Two", "Build FastAPI app two with tests.", "fastapi_sqlite", str(ws2))
        wf1 = WorkflowRepository(db).create(p1, max_retries=2)
        wf2 = WorkflowRepository(db).create(p2, max_retries=2)
        wf1_id, wf2_id = wf1.id, wf2.id
    finally:
        db.close()

    # Concurrent start of the SAME workflow -> exactly one succeeds, duplicate raises ConflictError
    res_a, res_b = await asyncio.gather(
        exec_manager.start_workflow(wf1_id),
        exec_manager.start_workflow(wf1_id),
        return_exceptions=True,
    )
    outcomes = [res_a, res_b]
    assert sum(1 for r in outcomes if isinstance(r, dict) and r.get("accepted")) == 1
    assert sum(1 for r in outcomes if isinstance(r, ConflictError)) == 1

    # Start second independent workflow concurrently
    start2 = await exec_manager.start_workflow(wf2_id)
    assert start2["accepted"] is True

    sum1, sum2 = await asyncio.gather(
        exec_manager.wait_for_workflow(wf1_id, timeout=30.0),
        exec_manager.wait_for_workflow(wf2_id, timeout=30.0),
    )
    assert sum1 is not None and sum1.final_state == WorkflowState.COMPLETED
    assert sum2 is not None and sum2.final_state == WorkflowState.COMPLETED
    assert (workspace_service.get_project_workspace(p1) / "README.md").exists()
    assert (workspace_service.get_project_workspace(p2) / "README.md").exists()

    # Verify background crash handling records terminal FAILED state
    def _crashing_factory():
        raise RuntimeError("Simulated worker crash")

    crash_mgr = WorkflowExecutionManager(
        session_factory=temp_env["SessionLocal"],
        llm_provider_factory=_crashing_factory,
        workspace_service=workspace_service,
    )
    db = temp_env["SessionLocal"]()
    try:
        p3 = "proj-crash-3"
        ws3 = workspace_service.initialize_workspace(p3)
        ProjectRepository(db).create(p3, "Crash App", "Build FastAPI crash test app.", "fastapi_sqlite", str(ws3))
        wf3 = WorkflowRepository(db).create(p3)
        wf3_id = wf3.id
    finally:
        db.close()

    await crash_mgr.start_workflow(wf3_id)
    await crash_mgr.wait_for_workflow(wf3_id, timeout=10.0)

    db = temp_env["SessionLocal"]()
    try:
        wf3_after = WorkflowRepository(db).get(wf3_id)
        assert wf3_after.current_state == WorkflowState.FAILED.value
        assert "Simulated worker crash" in (wf3_after.error_message or "")
    finally:
        db.close()


@pytest.mark.anyio
async def test_api_end_to_end_live_sse_replay_last_event_id_and_secrets(
    temp_env, workspace_service
):
    """Verify full Create -> Start -> Live SSE -> Complete, Last-Event-ID replay, and secret masking."""
    app, exec_manager, _ = _build_isolated_api(temp_env, workspace_service, heartbeat_seconds=0.05)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        create_res = await ac.post(
            "/api/workflows",
            json={
                "name": "SSE Live App",
                "prompt": "Create a task app with API key AIzaSySecretValueThatMustBeMasked12345 in notes.",
            },
        )
        assert create_res.status_code == 201
        wf_id = create_res.json()["id"]

        # Start async workflow
        start_res = await ac.post(f"/api/workflows/{wf_id}/start")
        assert start_res.status_code == 202
        assert start_res.json()["accepted"] is True

        # Stream live SSE until workflow.completed terminates the connection
        collected_raw = ""
        async with ac.stream("GET", f"/api/workflows/{wf_id}/events/stream") as stream_resp:
            assert stream_resp.status_code == 200
            assert "text/event-stream" in stream_resp.headers["content-type"]
            assert stream_resp.headers["cache-control"] == "no-cache"
            async for chunk in stream_resp.aiter_text():
                collected_raw += chunk

        frames = _parse_sse_frames(collected_raw)
        event_frames = [f for f in frames if "event" in f]
        event_names = [f["event"] for f in event_frames]
        event_ids = [f["id"] for f in event_frames]

        # Monotonic strictly increasing event IDs with zero duplicates
        assert event_ids == sorted(event_ids)
        assert len(event_ids) == len(set(event_ids))

        # Required dotted lifecycle events present
        assert "workflow.created" in event_names
        assert "workflow.started" in event_names
        assert "agent.started" in event_names
        assert "agent.progress" in event_names
        assert "agent.completed" in event_names
        assert "testing.started" in event_names
        assert "testing.completed" in event_names
        assert event_names[-1] == "workflow.completed"

        # Each frame includes timestamp and workflow_id
        for ef in event_frames:
            assert ef["data"]["workflow_id"] == wf_id
            assert "created_at" in ef["data"]

        # Secret sanitization verified
        assert "AIzaSySecretValueThatMustBeMasked12345" not in collected_raw

        # Last-Event-ID replay must return strictly events after cursor
        pivot_id = event_ids[len(event_ids) // 2]
        async with ac.stream(
            "GET",
            f"/api/workflows/{wf_id}/events/stream",
            headers={"Last-Event-ID": str(pivot_id)},
        ) as replay_resp:
            replay_raw = ""
            async for chunk in replay_resp.aiter_text():
                replay_raw += chunk

        replay_frames = [f for f in _parse_sse_frames(replay_raw) if "event" in f]
        replay_ids = [f["id"] for f in replay_frames]
        assert replay_ids == [eid for eid in event_ids if eid > pivot_id]

        # Verify GET /api/workflows/{id} now reports full execution + test history
        final_detail = (await ac.get(f"/api/workflows/{wf_id}")).json()
        assert final_detail["status"] == "COMPLETED"
        assert len(final_detail["agent_executions"]) == 5
        assert len(final_detail["test_reports"]) == 1
        assert final_detail["test_reports"][0]["success"] is True


@pytest.mark.anyio
async def test_sse_heartbeat_disconnect_and_repair_loop_integration(temp_env, workspace_service):
    """Verify SSE heartbeat emission, safe disconnect cleanup, and Testing->Debugging->Retesting via API."""
    gate_started = threading.Event()
    gate_release = threading.Event()

    def _gated_llm_factory():
        def _slow_reqs(_sys, _usr, _idx):
            gate_started.set()
            gate_release.wait(timeout=5.0)
            return MockLLMProvider()._default_payload_for_schema("RequirementsSpecification", _usr)

        buggy_code = CodeGenerationBundle(
            dependencies_file="requirements.txt",
            entry_point="main.py",
            files=[
                {"relative_path": "requirements.txt", "content": "pytest>=8.0.0\n"},
                {
                    "relative_path": "main.py",
                    "content": "def add_task(title: str) -> dict:\n    return {'title': title, 'completed': True}\n",
                },
                {
                    "relative_path": "test_main.py",
                    "content": "from main import add_task\n\ndef test_pending():\n    assert add_task('Read')['completed'] is False\n",
                },
            ],
        )
        return MockLLMProvider(
            responses={"CodeGenerationBundle": buggy_code},
            call_handlers={"RequirementsSpecification": _slow_reqs},
        )

    app, exec_manager, event_bus = _build_isolated_api(
        temp_env,
        workspace_service,
        llm_factory=_gated_llm_factory,
        heartbeat_seconds=0.05,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        wf_id = (
            await ac.post(
                "/api/workflows",
                json={"name": "Repair & Heartbeat", "prompt": "Build a task app requiring one repair cycle."},
            )
        ).json()["id"]

        await ac.post(f"/api/workflows/{wf_id}/start")
        assert await asyncio.to_thread(gate_started.wait, 3.0)

        # Connect directly via ASGI receive/send to observe live non-buffered SSE chunks & real disconnect
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "headers": [(b"accept", b"text/event-stream")],
            "scheme": "http",
            "path": f"/api/workflows/{wf_id}/events",
            "raw_path": f"/api/workflows/{wf_id}/events".encode("ascii"),
            "query_string": b"",
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
        }
        disconnect_event = asyncio.Event()
        received_chunks: asyncio.Queue = asyncio.Queue()

        async def asgi_receive():
            if not disconnect_event.is_set():
                await disconnect_event.wait()
            return {"type": "http.disconnect"}

        async def asgi_send(message):
            await received_chunks.put(message)

        sse_task = asyncio.create_task(app(scope, asgi_receive, asgi_send))

        seen_heartbeat = False
        seen_live_agent_start = False
        start_msg = await asyncio.wait_for(received_chunks.get(), timeout=2.0)
        assert start_msg["type"] == "http.response.start"
        assert start_msg["status"] == 200
        headers_dict = {k.decode(): v.decode() for k, v in start_msg["headers"]}
        assert "text/event-stream" in headers_dict["content-type"]

        # Read live chunks while RequirementsAgent is still paused at gate_started
        while not seen_heartbeat:
            msg = await asyncio.wait_for(received_chunks.get(), timeout=2.0)
            body_text = msg.get("body", b"").decode("utf-8", errors="replace")
            if "agent.started" in body_text:
                seen_live_agent_start = True
            if ": heartbeat" in body_text:
                seen_heartbeat = True

        assert seen_live_agent_start is True
        assert seen_heartbeat is True

        # Trigger real client disconnect while workflow is still paused
        disconnect_event.set()
        await asyncio.wait_for(sse_task, timeout=2.0)
        assert len(event_bus._subscribers.get(wf_id, [])) == 0

        # Release gated worker and wait for full repair loop completion
        gate_release.set()
        summary = await exec_manager.wait_for_workflow(wf_id, timeout=30.0)
        assert summary is not None
        assert summary.final_state == WorkflowState.COMPLETED
        assert summary.debug_retries_used == 1
        assert summary.total_tests_run == 2

        # Replay all events via SSE and verify debugging & retesting events are present
        async with ac.stream("GET", f"/api/workflows/{wf_id}/stream") as full_stream:
            full_raw = ""
            async for chunk in full_stream.aiter_text():
                full_raw += chunk
        full_events = [f["event"] for f in _parse_sse_frames(full_raw) if "event" in f]
        assert "debugging.started" in full_events
        assert "debugging.completed" in full_events
        assert full_events.count("testing.completed") == 2
        assert full_events[-1] == "workflow.completed"


@pytest.mark.anyio
async def test_api_cancellation_during_execution_and_failure_flow(temp_env, workspace_service):
    """Verify mid-run cooperative cancellation via API and workflow failure SSE terminal delivery."""
    gate_started = threading.Event()
    gate_release = threading.Event()

    def _cancellable_llm_factory():
        def _slow_reqs(_sys, _usr, _idx):
            gate_started.set()
            gate_release.wait(timeout=5.0)
            return MockLLMProvider()._default_payload_for_schema("RequirementsSpecification", _usr)

        return MockLLMProvider(call_handlers={"RequirementsSpecification": _slow_reqs})

    app, exec_manager, _ = _build_isolated_api(
        temp_env, workspace_service, llm_factory=_cancellable_llm_factory
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        wf_id = (
            await ac.post(
                "/api/workflows",
                json={"name": "Cancel Mid-Run", "prompt": "Build a task app and cancel it mid-execution."},
            )
        ).json()["id"]

        await ac.post(f"/api/workflows/{wf_id}/start")
        assert await asyncio.to_thread(gate_started.wait, 3.0)

        cancel_res = await ac.post(f"/api/workflows/{wf_id}/cancel")
        assert cancel_res.status_code == 200
        assert cancel_res.json()["cancellation_requested"] is True

        gate_release.set()
        summary = await exec_manager.wait_for_workflow(wf_id, timeout=15.0)
        assert summary is not None
        assert summary.final_state == WorkflowState.CANCELLED

        detail = (await ac.get(f"/api/workflows/{wf_id}")).json()
        assert detail["status"] == "CANCELLED"

    # Also verify failure SSE terminal event
    fail_app, fail_mgr, _ = _build_isolated_api(
        temp_env,
        workspace_service,
        llm_factory=lambda: MockLLMProvider(
            responses={"ArchitectureSpecification": LLMProviderError("Simulated LLM outage")}
        ),
    )
    fail_transport = httpx.ASGITransport(app=fail_app)
    async with httpx.AsyncClient(transport=fail_transport, base_url="http://testserver") as ac:
        wf_fail_id = (
            await ac.post(
                "/api/workflows",
                json={"name": "Fail Flow", "prompt": "Build a task app that fails at architecture stage."},
            )
        ).json()["id"]
        await ac.post(f"/api/workflows/{wf_fail_id}/start")
        await fail_mgr.wait_for_workflow(wf_fail_id, timeout=15.0)

        async with ac.stream("GET", f"/api/workflows/{wf_fail_id}/events/stream") as stream_resp:
            raw_fail = ""
            async for chunk in stream_resp.aiter_text():
                raw_fail += chunk
        fail_events = [f["event"] for f in _parse_sse_frames(raw_fail) if "event" in f]
        assert "agent.failed" in fail_events
        assert fail_events[-1] == "workflow.failed"


def test_format_sse_frame_sanitizes_sensitive_keys():
    """Verify format_sse_frame redacts sensitive field names and API key patterns."""
    frame = format_sse_frame(
        {
            "id": 99,
            "event_type": "workflow_failed",
            "workflow_id": "wf-1",
            "message": "Failed calling key=AIzaSy1234567890ABCDEFGHIJKLMNOP",
            "payload": {"api_key": "secret-val", "detail": "safe"},
            "created_at": "2026-12-01T15:00:00Z",
        }
    )
    assert "id: 99\n" in frame
    assert "event: workflow.failed\n" in frame
    assert "AIzaSy1234567890ABCDEFGHIJKLMNOP" not in frame
    assert "secret-val" not in frame
    assert "[REDACTED_KEY]" in frame
    assert "[REDACTED]" in frame


def test_startup_reconcile_stale_workflows_recovery_lifecycle(temp_env, workspace_service):
    """Verify startup reconciliation marks stale active workflows FAILED while preserving COMPLETED/CREATED."""
    from app.database.repository import TaskRepository
    from app.schemas.enums import AgentRole, TaskStatus

    SessionLocal = temp_env["SessionLocal"]
    mgr = WorkflowExecutionManager(
        session_factory=SessionLocal,
        llm_provider_factory=MockLLMProvider,
        workspace_service=workspace_service,
    )

    db = SessionLocal()
    try:
        proj_repo = ProjectRepository(db)
        wf_repo = WorkflowRepository(db)
        task_repo = TaskRepository(db)

        # 1. Stale active workflow left in CODE_GENERATION with RUNNING task & execution
        p_stale = "proj-stale-1"
        ws_stale = workspace_service.initialize_workspace(p_stale)
        proj_repo.create(p_stale, "Stale App", "Build a stale interrupted workflow app.", "fastapi_sqlite", str(ws_stale))
        wf_stale = wf_repo.create(p_stale)
        wf_repo.update_state(wf_stale.id, WorkflowState.CODE_GENERATION, project_id=p_stale)
        proj_repo.update(p_stale, status=WorkflowState.CODE_GENERATION.value)
        stale_task = task_repo.create_task(p_stale, wf_stale.id, "Generate code", AgentRole.CODING.value, "CODE_GENERATION")
        task_repo.update_task_status(p_stale, stale_task.id, TaskStatus.RUNNING)
        stale_exec = task_repo.create_execution(p_stale, wf_stale.id, "Software Coding Agent", "CODE_GENERATION", task_id=stale_task.id)

        # 2. Completed workflow (must NOT be touched)
        p_done = "proj-done-2"
        ws_done = workspace_service.initialize_workspace(p_done)
        proj_repo.create(p_done, "Done App", "Build a completed workflow app.", "fastapi_sqlite", str(ws_done))
        wf_done = wf_repo.create(p_done)
        wf_repo.update_state(wf_done.id, WorkflowState.COMPLETED, project_id=p_done)
        proj_repo.update(p_done, status=WorkflowState.COMPLETED.value)

        # 3. CREATED workflow (must NOT be touched)
        p_new = "proj-new-3"
        ws_new = workspace_service.initialize_workspace(p_new)
        proj_repo.create(p_new, "New App", "Build a created awaiting start app.", "fastapi_sqlite", str(ws_new))
        wf_new = wf_repo.create(p_new)

        stale_id, done_id, new_id = wf_stale.id, wf_done.id, wf_new.id
        stale_task_id, stale_exec_id = stale_task.id, stale_exec.id
    finally:
        db.close()

    reconciled = mgr.reconcile_stale_workflows()
    assert reconciled == [stale_id]

    # Second reconciliation pass is idempotent (no duplicate recovery)
    assert mgr.reconcile_stale_workflows() == []

    db = SessionLocal()
    try:
        wf_stale_after = WorkflowRepository(db).get(stale_id)
        assert wf_stale_after.current_state == WorkflowState.FAILED.value
        assert "restart" in (wf_stale_after.error_message or "").lower()
        assert ProjectRepository(db).get(p_stale).status == WorkflowState.FAILED.value
        assert TaskRepository(db).get_task(p_stale, stale_task_id).status == TaskStatus.FAILED.value
        execs = TaskRepository(db).list_executions_by_project(p_stale, workflow_id=stale_id)
        assert execs[0].id == stale_exec_id and execs[0].status == TaskStatus.FAILED.value

        evts = EventRepository(db).list_events_by_workflow(stale_id)
        assert any(e.event_type == "workflow_failed" and e.source == "startup_recovery" for e in evts)

        # COMPLETED and CREATED workflows remain intact
        assert WorkflowRepository(db).get(done_id).current_state == WorkflowState.COMPLETED.value
        assert ProjectRepository(db).get(p_done).status == WorkflowState.COMPLETED.value
        assert WorkflowRepository(db).get(new_id).current_state == WorkflowState.CREATED.value
    finally:
        db.close()


@pytest.mark.anyio
async def test_milestone_7_full_api_artifacts_backups_and_workspace_retrieval(
    temp_env, workspace_service
):
    """Verify full API flow consumed by the integrated frontend: create, start, SSE, debug backups, files, docs."""
    buggy_code = CodeGenerationBundle(
        dependencies_file="requirements.txt",
        entry_point="main.py",
        files=[
            {"relative_path": "requirements.txt", "content": "pytest>=8.0.0\n"},
            {
                "relative_path": "main.py",
                "content": "def add_task(title: str) -> dict:\n    return {'title': title, 'completed': True}\n",
            },
            {
                "relative_path": "test_main.py",
                "content": "from main import add_task\n\ndef test_pending():\n    assert add_task('Study')['completed'] is False\n",
            },
        ],
    )
    app, exec_manager, _ = _build_isolated_api(
        temp_env,
        workspace_service,
        llm_factory=lambda: MockLLMProvider(responses={"CodeGenerationBundle": buggy_code}),
        heartbeat_seconds=0.05,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        create_res = await ac.post(
            "/api/workflows",
            json={
                "name": "Milestone 7 E2E App",
                "prompt": "Build a task app with FastAPI and SQLite and automated tests.",
                "target_stack": "fastapi_sqlite",
                "max_retries": 3,
            },
        )
        assert create_res.status_code == 201
        wf_data = create_res.json()
        wf_id = wf_data["id"]
        proj_id = wf_data["project_id"]

        start_res = await ac.post(f"/api/workflows/{wf_id}/start")
        assert start_res.status_code == 202

        async with ac.stream("GET", f"/api/workflows/{wf_id}/events/stream") as stream_resp:
            stream_raw = ""
            async for chunk in stream_resp.aiter_text():
                stream_raw += chunk

        frames = [f for f in _parse_sse_frames(stream_raw) if "event" in f]
        assert frames[-1]["event"] == "workflow.completed"

        # Frontend dashboard & workflow detail queries
        detail = (await ac.get(f"/api/workflows/{wf_id}")).json()
        assert detail["current_state"] == "COMPLETED"
        assert detail["retry_count"] == 1
        assert len(detail["test_reports"]) == 2
        assert detail["test_reports"][0]["success"] is False
        assert detail["test_reports"][1]["success"] is True

        # Frontend files explorer (public + internal debug/backups)
        public_files = (await ac.get(f"/api/projects/{proj_id}/files?include_internal=false")).json()["files"]
        assert "main.py" in public_files
        assert "README.md" in public_files

        internal_files = (await ac.get(f"/api/projects/{proj_id}/files?include_internal=true")).json()["files"]
        debug_jsons = [p for p in internal_files if p.startswith(".patchpilot/debug_report_cycle_")]
        backups = [p for p in internal_files if p.startswith(".patchpilot/backups/")]
        assert len(debug_jsons) == 1
        assert len(backups) == 1

        # Frontend debugging & documentation artifact queries
        dbg_art = (await ac.get(f"/api/projects/{proj_id}/artifacts/DEBUGGING")).json()
        assert dbg_art["content"]["status"] == "PATCH_APPLIED"

        doc_art = (await ac.get(f"/api/projects/{proj_id}/artifacts/DOCUMENTATION")).json()
        assert doc_art["content"]["title"]

        readme_res = await ac.get(f"/api/projects/{proj_id}/files/content", params={"path": "README.md"})
        assert readme_res.status_code == 200
        assert "PASSED" in readme_res.json()["content"]

        # Tool logs recorded for workflow
        tool_logs = (await ac.get(f"/api/projects/{proj_id}/tool-logs")).json()
        assert len(tool_logs) > 0
