"""Controlled filesystem and test-command execution interface for agents."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import subprocess
import sys
import time
from typing import Callable, Dict, List, Optional, Set
from pathlib import Path

from app.core.config import settings
from app.core.exceptions import PatchPilotError, WorkspaceSecurityError
from app.schemas.enums import AgentRole
from app.services.workspace_service import WorkspaceService

logger = logging.getLogger(__name__)


class ToolPermissionError(PatchPilotError):
    """Raised when an agent attempts a tool operation not permitted for its role."""

    def __init__(self, agent_role: AgentRole, operation: str):
        super().__init__(
            message=f"RBAC permission denied: role '{agent_role.value}' cannot perform '{operation}'.",
            status_code=403,
            error_code="TOOL_PERMISSION_DENIED",
        )


@dataclass(frozen=True)
class FileWriteOutcome:
    """Result metadata of a controlled workspace file write."""

    relative_path: str
    size_bytes: int
    line_count: int
    backup_path: Optional[str] = None


@dataclass(frozen=True)
class CommandExecutionOutcome:
    """Result metadata of a controlled, allowlisted test command execution."""

    command: List[str]
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool = False


class ExecutionInterface(ABC):
    """Abstract interface isolating agents from raw OS filesystem/subprocess APIs."""

    @abstractmethod
    def write_file(
        self,
        project_id: str,
        agent_role: AgentRole,
        relative_path: str,
        content: str,
        *,
        overwrite: bool = True,
        backup_if_exists: bool = False,
    ) -> FileWriteOutcome:
        """Write UTF-8 text content inside the project's isolated workspace."""

    @abstractmethod
    def read_file(self, project_id: str, agent_role: AgentRole, relative_path: str) -> str:
        """Read UTF-8 text content from inside the project's isolated workspace."""

    @abstractmethod
    def list_files(self, project_id: str, agent_role: AgentRole) -> List[str]:
        """List relative paths inside the project's isolated workspace."""

    @abstractmethod
    def run_test_command(
        self,
        project_id: str,
        agent_role: AgentRole,
        command_args: List[str],
        *,
        timeout_seconds: Optional[int] = None,
    ) -> CommandExecutionOutcome:
        """Run an allowlisted test runner command inside the project workspace."""


# Immutable RBAC matrix matching Section 2 & Section 3 specifications
ROLE_PERMITTED_OPS: Dict[AgentRole, Set[str]] = {
    AgentRole.ORCHESTRATOR: {"list_files", "read_file"},
    AgentRole.REQUIREMENTS: set(),
    AgentRole.ARCHITECTURE: set(),
    AgentRole.CODING: {"list_files", "read_file", "write_file"},
    AgentRole.TESTING: {"list_files", "read_file", "write_file", "run_test_command"},
    AgentRole.DEBUGGING: {"list_files", "read_file", "write_file"},
    AgentRole.DOCUMENTATION: {"list_files", "read_file", "write_file"},
}

ALLOWED_TEST_COMMAND_PREFIXES: List[List[str]] = [
    ["pytest"],
    ["python", "-m", "pytest"],
    ["python", "-m", "unittest"],
]


class WorkspaceExecutionService(ExecutionInterface):
    """
    Production execution service backed by WorkspaceService and restricted subprocesses.
    Optionally accepts an injected test_runner callable for deterministic unit tests.
    """

    def __init__(
        self,
        workspace_service: Optional[WorkspaceService] = None,
        test_runner: Optional[Callable[[Path, List[str], int], CommandExecutionOutcome]] = None,
    ):
        self.workspace_service = workspace_service or WorkspaceService()
        self._test_runner = test_runner

    def _check_permission(self, agent_role: AgentRole, operation: str) -> None:
        allowed = ROLE_PERMITTED_OPS.get(agent_role, set())
        if operation not in allowed:
            raise ToolPermissionError(agent_role, operation)

    def write_file(
        self,
        project_id: str,
        agent_role: AgentRole,
        relative_path: str,
        content: str,
        *,
        overwrite: bool = True,
        backup_if_exists: bool = False,
    ) -> FileWriteOutcome:
        self._check_permission(agent_role, "write_file")

        # DocumentationAgent may only write README.md or files under docs/
        normalized_rel = relative_path.replace("\\", "/").lstrip("./")
        if agent_role == AgentRole.DOCUMENTATION and not (
            normalized_rel == "README.md" or normalized_rel.startswith("docs/")
        ):
            raise ToolPermissionError(agent_role, f"write_file:{normalized_rel}")

        target_path = self.workspace_service.resolve_safe_path(project_id, relative_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)

        backup_rel_path: Optional[str] = None
        if target_path.exists():
            if not overwrite:
                raise WorkspaceSecurityError(
                    f"Refused to overwrite existing file '{relative_path}' with overwrite=False."
                )
            if backup_if_exists:
                ws_root = self.workspace_service.get_project_workspace(project_id)
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
                safe_name = normalized_rel.replace("/", "__")
                backup_target = ws_root / ".patchpilot" / "backups" / f"{stamp}_{safe_name}.bak"
                backup_target.parent.mkdir(parents=True, exist_ok=True)
                backup_target.write_text(target_path.read_text(encoding="utf-8"), encoding="utf-8")
                backup_rel_path = backup_target.relative_to(ws_root).as_posix()

        target_path.write_text(content, encoding="utf-8")
        encoded = content.encode("utf-8")
        return FileWriteOutcome(
            relative_path=normalized_rel,
            size_bytes=len(encoded),
            line_count=len(content.splitlines()),
            backup_path=backup_rel_path,
        )

    def read_file(self, project_id: str, agent_role: AgentRole, relative_path: str) -> str:
        self._check_permission(agent_role, "read_file")
        return self.workspace_service.read_project_file(project_id, relative_path)

    def list_files(self, project_id: str, agent_role: AgentRole) -> List[str]:
        self._check_permission(agent_role, "list_files")
        return self.workspace_service.list_project_files(project_id, include_internal=False)

    def run_test_command(
        self,
        project_id: str,
        agent_role: AgentRole,
        command_args: List[str],
        *,
        timeout_seconds: Optional[int] = None,
    ) -> CommandExecutionOutcome:
        self._check_permission(agent_role, "run_test_command")
        if not command_args:
            raise WorkspaceSecurityError("Empty command rejected.")

        if not self._is_allowlisted_test_command(command_args):
            raise WorkspaceSecurityError(
                f"Command '{' '.join(command_args)}' is not in the approved test runner allowlist."
            )

        workspace_root = self.workspace_service.get_project_workspace(project_id)
        effective_timeout = timeout_seconds or settings.command_timeout_seconds

        if self._test_runner is not None:
            return self._test_runner(workspace_root, command_args, effective_timeout)

        # Normalize "pytest" or "python -m pytest" to active Python interpreter for Windows reliability
        resolved_cmd = list(command_args)
        if resolved_cmd[0] == "pytest":
            resolved_cmd = [sys.executable, "-m", "pytest", *resolved_cmd[1:]]
        elif resolved_cmd[0] == "python":
            resolved_cmd = [sys.executable, *resolved_cmd[1:]]

        start = time.perf_counter()
        try:
            proc = subprocess.run(
                resolved_cmd,
                cwd=str(workspace_root),
                capture_output=True,
                text=True,
                timeout=effective_timeout,
                shell=False,
            )
            elapsed = round(time.perf_counter() - start, 4)
            limit = settings.max_output_chars
            return CommandExecutionOutcome(
                command=command_args,
                exit_code=proc.returncode,
                stdout=(proc.stdout or "")[:limit],
                stderr=(proc.stderr or "")[:limit],
                duration_seconds=elapsed,
                timed_out=False,
            )
        except subprocess.TimeoutExpired as exc:
            elapsed = round(time.perf_counter() - start, 4)
            stdout_str = (exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""))
            stderr_str = (exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or ""))
            return CommandExecutionOutcome(
                command=command_args,
                exit_code=124,
                stdout=stdout_str[: settings.max_output_chars],
                stderr=f"Command timed out after {effective_timeout}s.\n{stderr_str}"[: settings.max_output_chars],
                duration_seconds=elapsed,
                timed_out=True,
            )

    @staticmethod
    def _is_allowlisted_test_command(command_args: List[str]) -> bool:
        for prefix in ALLOWED_TEST_COMMAND_PREFIXES:
            if len(command_args) >= len(prefix) and command_args[: len(prefix)] == prefix:
                # Reject shell metacharacters anywhere in arguments
                forbidden = {";", "&&", "||", "|", ">", "<", "`", "$("}
                for token in command_args:
                    if any(bad in token for bad in forbidden):
                        return False
                return True
        return False
