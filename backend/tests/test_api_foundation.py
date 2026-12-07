"""FastAPI TestClient integration tests for Section 4 backend foundation."""

from app.schemas.enums import AgentRole, TaskStatus


def test_health_and_root_endpoints(client):
    """Verify root and health endpoints confirm SQLite readiness."""
    root_res = client.get("/")
    assert root_res.status_code == 200
    assert root_res.json()["status"] == "running"

    health_res = client.get("/health")
    assert health_res.status_code == 200
    body = health_res.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["workspaces_dir_ready"] is True

    api_health = client.get("/api/health")
    assert api_health.status_code == 200
    assert api_health.json()["database"] == "ok"


def test_project_lifecycle_and_workspace_creation(client, workspace_service):
    """Verify POST/GET/PATCH/DELETE /api/projects and physical workspace creation."""
    create_res = client.post(
        "/api/projects",
        json={
            "name": "Student Task App",
            "prompt": "Build a student task management application with deadlines and status dashboard.",
            "target_stack": "fastapi_sqlite",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    project_id = created["id"]
    assert created["status"] == "CREATED"

    # Physical workspace and .patchpilot folder must exist
    ws_path = workspace_service.get_project_workspace(project_id)
    assert ws_path.exists()
    assert (ws_path / ".patchpilot").exists()

    # Initial project_created event must exist
    events_res = client.get(f"/api/projects/{project_id}/events")
    assert events_res.status_code == 200
    assert len(events_res.json()) == 1
    assert events_res.json()[0]["event_type"] == "project_created"

    # List and Stats
    list_res = client.get("/api/projects")
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    stats_res = client.get("/api/projects/stats")
    assert stats_res.status_code == 200
    assert stats_res.json()["total_projects"] == 1

    # Update project
    patch_res = client.patch(
        f"/api/projects/{project_id}",
        json={"name": "Student Task App Updated"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["name"] == "Student Task App Updated"

    # Delete project
    del_res = client.delete(f"/api/projects/{project_id}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True

    # Confirm 404 after deletion
    missing_res = client.get(f"/api/projects/{project_id}")
    assert missing_res.status_code == 404


def test_invalid_inputs_and_not_found_error_responses(client):
    """Verify HTTP 422 on invalid input and HTTP 404 on missing resources."""
    bad_payload = client.post(
        "/api/projects",
        json={"name": "   ", "prompt": "short"},
    )
    assert bad_payload.status_code == 422
    assert bad_payload.json()["error"] == "VALIDATION_ERROR"

    not_found = client.get("/api/projects/does-not-exist")
    assert not_found.status_code == 404
    assert not_found.json()["error"] == "NOT_FOUND"


def test_workspace_file_endpoints_and_path_traversal_protection(client, workspace_service):
    """Verify file inspection endpoints work inside workspace and block traversal attacks."""
    res = client.post(
        "/api/projects",
        json={
            "name": "File Isolation Test",
            "prompt": "Build an application to verify safe workspace file reading.",
        },
    )
    pid = res.json()["id"]
    ws_path = workspace_service.get_project_workspace(pid)
    (ws_path / "main.py").write_text("print('hello factory')\n", encoding="utf-8")

    files_res = client.get(f"/api/projects/{pid}/files")
    assert files_res.status_code == 200
    assert files_res.json()["files"] == ["main.py"]

    content_res = client.get(f"/api/projects/{pid}/files/content", params={"path": "main.py"})
    assert content_res.status_code == 200
    assert "hello factory" in content_res.json()["content"]

    # Path traversal attempts must be blocked with HTTP 403
    traversal_res = client.get(
        f"/api/projects/{pid}/files/content", params={"path": "../../.env"}
    )
    assert traversal_res.status_code == 403
    assert traversal_res.json()["error"] == "WORKSPACE_SECURITY_ERROR"

    abs_res = client.get(
        f"/api/projects/{pid}/files/content", params={"path": "C:\\Windows\\win.ini"}
    )
    assert abs_res.status_code == 403
    assert abs_res.json()["error"] == "WORKSPACE_SECURITY_ERROR"


def test_workflow_tasks_artifacts_and_cross_project_api_isolation(client):
    """Verify end-to-end API CRUD for workflows/tasks/artifacts and strict project isolation."""
    p_a = client.post(
        "/api/projects",
        json={"name": "Project A", "prompt": "Build a FastAPI notes API with SQLite backend."},
    ).json()["id"]
    p_b = client.post(
        "/api/projects",
        json={"name": "Project B", "prompt": "Build a FastAPI bookstore API with SQLite backend."},
    ).json()["id"]

    # Create workflow for Project A
    wf_a_res = client.post(f"/api/projects/{p_a}/workflows", json={"max_retries": 3})
    assert wf_a_res.status_code == 201
    wf_a_id = wf_a_res.json()["id"]

    # Create task for Project A
    task_res = client.post(
        f"/api/projects/{p_a}/workflows/{wf_a_id}/tasks",
        json={
            "title": "Extract requirements",
            "assigned_agent": AgentRole.REQUIREMENTS.value,
            "stage": "REQUIREMENTS_ANALYSIS",
            "order_index": 1,
        },
    )
    assert task_res.status_code == 201
    task_a_id = task_res.json()["id"]

    # Update task status
    task_patch = client.patch(
        f"/api/projects/{p_a}/tasks/{task_a_id}",
        json={"status": TaskStatus.COMPLETED.value},
    )
    assert task_patch.status_code == 200
    assert task_patch.json()["status"] == "COMPLETED"

    # Persist structured artifact
    art_res = client.post(
        f"/api/projects/{p_a}/artifacts",
        json={
            "workflow_id": wf_a_id,
            "task_id": task_a_id,
            "stage": "REQUIREMENTS_ANALYSIS",
            "artifact_type": "RequirementsSpecification",
            "file_path": ".patchpilot/requirements.json",
            "content": {"project_name": "Project A", "overview": "Notes API"},
        },
    )
    assert art_res.status_code == 201
    assert art_res.json()["version"] == 1

    # Retrieve stage artifact
    get_art = client.get(f"/api/projects/{p_a}/artifacts/REQUIREMENTS_ANALYSIS")
    assert get_art.status_code == 200
    assert get_art.json()["content"]["overview"] == "Notes API"

    # Workflow detail counts must match
    wf_detail = client.get(f"/api/workflows/{wf_a_id}")
    assert wf_detail.status_code == 200
    assert wf_detail.json()["task_count"] == 1
    assert wf_detail.json()["artifact_count"] == 1

    # Cross-project isolation checks: Project B cannot see or modify Project A's task or workflow
    b_tasks = client.get(f"/api/projects/{p_b}/tasks")
    assert b_tasks.status_code == 200
    assert b_tasks.json() == []

    cross_patch = client.patch(
        f"/api/projects/{p_b}/tasks/{task_a_id}",
        json={"status": TaskStatus.FAILED.value},
    )
    assert cross_patch.status_code == 404

    cross_task_create = client.post(
        f"/api/projects/{p_b}/workflows/{wf_a_id}/tasks",
        json={
            "title": "Unauthorized",
            "assigned_agent": AgentRole.CODING.value,
            "stage": "CODE_GENERATION",
        },
    )
    assert cross_task_create.status_code == 404

    # Check workflow listing and executions/tool-logs/test-reports endpoints
    assert len(client.get("/api/workflows").json()) == 1
    assert len(client.get(f"/api/projects/{p_a}/workflows").json()) == 1
    assert client.get(f"/api/projects/{p_b}/workflows").json() == []
    assert client.get(f"/api/projects/{p_a}/executions").json() == []
    assert client.get(f"/api/projects/{p_a}/tool-logs").json() == []
    assert client.get(f"/api/projects/{p_a}/test-reports").json() == []


def test_app_startup_lifespan_initializes_isolated_sqlite_db(tmp_path, monkeypatch):
    """Verify create_app(initialize_runtime=True) initializes directories and SQLite tables."""
    from fastapi.testclient import TestClient
    from sqlalchemy import inspect
    from sqlalchemy.orm import sessionmaker
    import app.core.config as config_mod
    import app.database.session as session_mod
    import app.main as main_mod
    from app.services.execution_manager import WorkflowExecutionManager
    from app.services.workspace_service import WorkspaceService

    db_file = tmp_path / "startup_test.db"
    ws_dir = tmp_path / "startup_workspaces"
    data_dir = tmp_path / "startup_data"
    isolated_engine = session_mod.create_db_engine(f"sqlite:///{db_file.as_posix()}")
    isolated_session_factory = sessionmaker(
        autocommit=False, autoflush=False, bind=isolated_engine, future=True
    )
    isolated_mgr = WorkflowExecutionManager(
        session_factory=isolated_session_factory,
        workspace_service=WorkspaceService(workspaces_root=ws_dir),
    )

    monkeypatch.setattr(config_mod.settings, "workspaces_dir", ws_dir)
    monkeypatch.setattr(config_mod.settings, "data_dir", data_dir)
    monkeypatch.setattr(main_mod, "init_db", lambda: session_mod.init_db(isolated_engine))
    monkeypatch.setattr(main_mod, "get_execution_manager", lambda: isolated_mgr)

    app = main_mod.create_app(initialize_runtime=True)
    with TestClient(app):
        assert ws_dir.exists()
        assert data_dir.exists()
        assert db_file.exists()
        assert "projects" in inspect(isolated_engine).get_table_names()

    isolated_engine.dispose()


def test_project_events_endpoint_sanitizes_secrets_without_mutating_db(client):
    """Verify GET /api/projects/{id}/events masks API key patterns while preserving stored records."""
    res = client.post(
        "/api/projects",
        json={
            "name": "Sanitization Test",
            "prompt": "Build an app that tests project event sanitization.",
        },
    )
    pid = res.json()["id"]

    secret_val = "AIzaSyProjectEventSecretValue123456789"
    post_evt = client.post(
        f"/api/projects/{pid}/events",
        json={
            "event_type": "agent_failed",
            "level": "ERROR",
            "source": "gemini_provider",
            "message": f"Call failed using key={secret_val}",
            "payload": {"api_key": "raw-secret-token", "detail": f"url?key={secret_val}"},
        },
    )
    assert post_evt.status_code == 201
    post_body = post_evt.json()
    assert secret_val not in post_body["message"]
    assert post_body["payload"]["api_key"] == "[REDACTED]"

    list_evt = client.get(f"/api/projects/{pid}/events")
    assert list_evt.status_code == 200
    raw_text = list_evt.text
    assert secret_val not in raw_text
    assert "raw-secret-token" not in raw_text
    assert "[REDACTED_KEY]" in raw_text
    assert "[REDACTED]" in raw_text
