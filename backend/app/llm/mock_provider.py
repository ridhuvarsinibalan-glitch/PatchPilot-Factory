"""Deterministic mock LLM provider for offline automated unit and workflow tests."""

import json
from typing import Any, Callable, Dict, Optional, Type, TypeVar
from pydantic import BaseModel, ValidationError

from app.llm.base import BaseLLMProvider, LLMProviderError, LLMResult, LLMValidationError

T = TypeVar("T", bound=BaseModel)


class MockLLMProvider(BaseLLMProvider):
    """
    Deterministic offline LLM provider used exclusively for automated tests.
    Never impersonates live AI generation: marks all responses with is_mock=True.
    """

    def __init__(
        self,
        responses: Optional[Dict[str, Any]] = None,
        call_handlers: Optional[Dict[str, Callable[[str, str, int], Any]]] = None,
        model_id: str = "deterministic-mock-v1",
    ):
        self._responses: Dict[str, Any] = dict(responses or {})
        self._call_handlers: Dict[str, Callable[[str, str, int], Any]] = dict(call_handlers or {})
        self._model_id = model_id
        self.calls: list[Dict[str, Any]] = []

    @property
    def model_name(self) -> str:
        return self._model_id

    @property
    def is_mock(self) -> bool:
        return True

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        temperature: float = 0.2,
        timeout: Optional[float] = None,
    ) -> LLMResult:
        schema_name = response_schema.__name__
        call_index = sum(1 for c in self.calls if c["schema"] == schema_name) + 1
        self.calls.append(
            {
                "schema": schema_name,
                "call_index": call_index,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "temperature": temperature,
            }
        )

        if schema_name in self._call_handlers:
            raw_payload = self._call_handlers[schema_name](system_prompt, user_prompt, call_index)
        elif schema_name in self._responses:
            raw_payload = self._responses[schema_name]
        else:
            raw_payload = self._default_payload_for_schema(schema_name, user_prompt)

        if isinstance(raw_payload, Exception):
            raise raw_payload

        if isinstance(raw_payload, str):
            raw_text = raw_payload
            try:
                parsed_dict = json.loads(raw_payload)
            except json.JSONDecodeError as exc:
                raise LLMValidationError(f"Mock malformed JSON for {schema_name}: {exc}") from exc
        elif isinstance(raw_payload, BaseModel):
            parsed_dict = raw_payload.model_dump()
            raw_text = json.dumps(parsed_dict)
        elif isinstance(raw_payload, dict):
            parsed_dict = raw_payload
            raw_text = json.dumps(parsed_dict)
        else:
            raise LLMProviderError(f"Unsupported mock payload type for {schema_name}.")

        try:
            validated = response_schema.model_validate(parsed_dict)
        except ValidationError as exc:
            raise LLMValidationError(
                f"Mock response failed Pydantic validation for {schema_name}: {exc}"
            ) from exc

        return LLMResult(
            raw_text=raw_text,
            parsed_data=validated.model_dump(),
            model_name=self._model_id,
            token_usage=100,
            is_mock=True,
        )

    def _default_payload_for_schema(self, schema_name: str, user_prompt: str) -> Dict[str, Any]:
        """Provide valid, clearly mock-labeled structural defaults for SDLC schemas."""
        if schema_name == "RequirementsSpecification":
            return {
                "project_name": "Generated Sample App",
                "overview": f"Offline mock requirements parsed from prompt: {user_prompt[:80]}",
                "target_users": ["End User", "Administrator"],
                "functional_requirements": [
                    {
                        "id": "FR-1",
                        "title": "Core Resource Management",
                        "description": "Users can create, view, update, and manage primary entities.",
                        "priority": "high",
                    },
                    {
                        "id": "FR-2",
                        "title": "Status Filtering",
                        "description": "Users can filter items by status and priority.",
                        "priority": "medium",
                    },
                ],
                "non_functional_requirements": [
                    {
                        "id": "NFR-1",
                        "category": "Reliability",
                        "description": "Persist application state locally in SQLite.",
                    }
                ],
                "user_stories": [
                    {
                        "persona": "Student",
                        "action": "create and track tasks",
                        "benefit": "stay organized before deadlines",
                        "acceptance_criteria": ["POST /tasks persists task with HTTP 201"],
                    }
                ],
                "domain_entities": ["Task"],
                "assumptions_and_defaults": ["Local SQLite persistence selected by default."],
            }

        if schema_name == "ArchitectureSpecification":
            return {
                "architecture_style": "Layered REST Service",
                "language": "python",
                "framework": "fastapi",
                "database": "sqlite",
                "test_runner": "pytest",
                "file_manifest": [
                    {
                        "relative_path": "requirements.txt",
                        "description": "Pinned Python dependencies",
                        "dependencies": [],
                    },
                    {
                        "relative_path": "main.py",
                        "description": "FastAPI application routes and core logic",
                        "dependencies": ["fastapi", "pydantic"],
                    },
                    {
                        "relative_path": "test_main.py",
                        "description": "Pytest automated verification suite",
                        "dependencies": ["main.py", "pytest"],
                    },
                ],
                "data_models": [{"Task": "id, title, priority, completed"}],
                "api_endpoints": [
                    {
                        "method": "GET",
                        "path": "/health",
                        "summary": "Health endpoint",
                        "response_model": "dict",
                    }
                ],
            }

        if schema_name == "GeneratedProjectArtifacts":
            # Used when coding prompt asks for file contents bundle
            return {
                "manifest": [
                    {"relative_path": "main.py", "size_bytes": 120, "line_count": 6},
                    {"relative_path": "test_main.py", "size_bytes": 95, "line_count": 5},
                ],
                "total_files": 2,
                "dependencies_file": "requirements.txt",
                "entry_point": "main.py",
            }

        if schema_name == "CodeGenerationBundle":
            return {
                "dependencies_file": "requirements.txt",
                "entry_point": "main.py",
                "files": [
                    {
                        "relative_path": "requirements.txt",
                        "content": "fastapi>=0.115.0\npytest>=8.0.0\nhttpx>=0.27.0\n",
                    },
                    {
                        "relative_path": "main.py",
                        "content": (
                            "def add_task(title: str) -> dict:\n"
                            "    return {'title': title, 'completed': False}\n"
                        ),
                    },
                    {
                        "relative_path": "test_main.py",
                        "content": (
                            "from main import add_task\n\n"
                            "def test_add_task():\n"
                            "    res = add_task('Study')\n"
                            "    assert res['completed'] is False\n"
                        ),
                    },
                ],
            }

        if schema_name == "DebugPatchBundle":
            return {
                "root_cause_analysis": "Fixed business logic defect identified by failing unit test.",
                "patches": [
                    {
                        "relative_path": "main.py",
                        "diagnosis": "Incorrect state or return value",
                        "proposed_fix": "Return valid task dictionary",
                        "updated_content": (
                            "def add_task(title: str) -> dict:\n"
                            "    return {'title': title, 'completed': False}\n"
                        ),
                    }
                ],
                "status": "PATCH_APPLIED",
            }

        if schema_name == "ProjectDocumentation":
            return {
                "title": "Generated Sample App",
                "description": "Offline mock generated project documentation.",
                "architecture_summary": "FastAPI + SQLite layered service.",
                "setup_and_installation": "pip install -r requirements.txt",
                "running_instructions": "uvicorn main:app --reload",
                "testing_summary": "Tests executed via controlled workspace test runner.",
                "known_limitations": ["Generated using deterministic offline mock provider."],
            }

        raise LLMProviderError(f"No default mock response configured for {schema_name}.")
