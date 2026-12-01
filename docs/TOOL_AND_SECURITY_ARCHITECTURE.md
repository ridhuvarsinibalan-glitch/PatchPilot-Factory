# PatchPilot Factory — Tool & Security Architecture

> **Document Version:** 1.0.0  
> **Target Project:** `D:\COLLEGE\patchpilot-factory` (Project 2)  
> **Organization:** AIVAR Innovations  
> **Status:** ARCHITECTURE BASELINED  
> **Author:** Senior Multi-Agent Systems Architect & Backend Security Architect  
> **Date:** 2026-11-30  

---

## 1. Security Architecture Principles

PatchPilot Factory enforces a **Defense-in-Depth** security model across the entire multi-agent pipeline. 

Because generative language models are inherently non-deterministic and could theoretically generate malicious code, arbitrary shell commands, or path traversal strings, the system enforces safety through **hard programmatic boundaries** in Python rather than relying on LLM self-restraint.

### Core Security Mandates:
1. **Dispatcher-Level RBAC:** Tool permissions are enforced programmatically by the `ToolDispatcher`. If an agent attempts to invoke an unauthorized tool, the call is rejected immediately before execution.
2. **Strict Workspace Isolation:** All filesystem reads, writes, and directory listings are strictly confined to `workspaces/{project_id}/`.
3. **Subprocess Allowlisting:** Terminal command execution is restricted to explicitly allowlisted test runner binaries (`pytest`). Arbitrary shell execution is impossible (`shell=False`).
4. **Execution Caps:** Hard timeouts (30s) and buffer caps (50 KB) prevent denial-of-service from infinite loops.

---

## 2. Centralized Tool Registry & Dispatcher

```
                                +-----------------------------+
                                |      Agent Tool Request     |
                                |  (agent_name, tool, args)   |
                                +--------------+--------------+
                                               |
                                               ▼
                                +-----------------------------+
                                |      Tool Dispatcher        |
                                +--------------+--------------+
                                               |
                     [Step 1: Check RBAC Permission Matrix]
                                               │
                        ┌──────────────────────┴──────────────────────┐
                        ▼                                             ▼
                 [Access Denied]                               [Access Allowed]
                        │                                             │
             Raise PermissionError                       [Step 2: Validate Schema]
             (Logged to DB & SSE)                                     │
                                                                      ▼
                                                         [Step 3: Path / Safety Guard]
                                                                      │
                                                        ┌─────────────┴─────────────┐
                                                        ▼                           ▼
                                                  [Path Escapes]             [Within Workspace]
                                                        │                           │
                                                Raise SecurityError           Execute Tool
                                                                                    │
                                                                                    ▼
                                                                           Return ToolResult
```

### 2.1 Tool Registration Interface
Every tool is registered as a discrete Python function with a strongly typed Pydantic argument model:

```python
class ToolDefinition(BaseModel):
    name: str
    description: str
    argument_schema: Type[BaseModel]
    handler: Callable

class ToolRegistry:
    def __init__(self):
        self._tools: Dict[str, ToolDefinition] = {}

    def register(self, name: str, description: str, schema: Type[BaseModel], handler: Callable):
        self._tools[name] = ToolDefinition(
            name=name,
            description=description,
            argument_schema=schema,
            handler=handler
        )
```

---

## 3. Role-Based Access Control (RBAC) Matrix

The `ToolDispatcher` intercepts all calls and evaluates them against an immutable permission matrix:

```
+----------------------------------------------------------------------------------------------------+
|                                    AGENT RBAC PERMISSION MATRIX                                    |
+----------------------+------------+-----------+------------+------------------+-------------+------+
| Agent Name           | list_files | read_file | write_file | create_directory | search_code | run_cmd
+----------------------+------------+-----------+------------+------------------+-------------+------+
| Requirements Agent   | ❌ Denied  | ❌ Denied | ❌ Denied  | ❌ Denied        | ❌ Denied   | ❌ Deny
| Architecture Agent   | ❌ Denied  | ❌ Denied | ❌ Denied  | ❌ Denied        | ❌ Denied   | ❌ Deny
| Coding Agent         | ✅ Allowed | ✅ Allowed| ✅ Allowed | ✅ Allowed       | ✅ Allowed  | ❌ Deny
| Testing Agent        | ✅ Allowed | ✅ Allowed| ✅ Allowed*| ✅ Allowed       | ✅ Allowed  | ✅ Allow*
| Debugging Agent      | ✅ Allowed | ✅ Allowed| ✅ Allowed | ✅ Allowed       | ✅ Allowed  | ❌ Deny
| Documentation Agent  | ✅ Allowed | ✅ Allowed| ✅ Allowed*| ❌ Denied        | ✅ Allowed  | ❌ Deny
+----------------------+------------+-----------+------------+------------------+-------------+------+
```
*\*Notes on conditional permissions:*
- **Testing Agent:** `write_file` is permitted only for supplemental test fixtures; `run_command` is strictly restricted to allowlisted `pytest` commands.
- **Documentation Agent:** `write_file` is restricted to `README.md` and documentation files under `docs/`.

---

## 4. Evaluated Tool Definitions & Argument Schemas

### 4.1 `list_files`
- **Purpose:** Enumerates files and subdirectories within a relative workspace path.
- **Argument Schema:**
  ```python
  class ListFilesArgs(BaseModel):
      relative_path: str = Field(".", description="Directory path relative to workspace root")
      recursive: bool = Field(False, description="Whether to list files recursively")
  ```

### 4.2 `read_file`
- **Purpose:** Reads UTF-8 contents of a workspace file with optional line-range slicing.
- **Argument Schema:**
  ```python
  class ReadFileArgs(BaseModel):
      relative_path: str = Field(..., description="File path relative to workspace root")
      start_line: Optional[int] = Field(None, ge=1)
      end_line: Optional[int] = Field(None, ge=1)
  ```

### 4.3 `write_file`
- **Purpose:** Writes or overwrites a file inside the project workspace. Parent directories are created automatically.
- **Argument Schema:**
  ```python
  class WriteFileArgs(BaseModel):
      relative_path: str = Field(..., description="Destination path relative to workspace root")
      content: str = Field(..., description="Text content to write")
      overwrite: bool = Field(True, description="Whether to overwrite existing file")
  ```

### 4.4 `create_directory`
- **Purpose:** Creates a directory tree inside the project workspace.
- **Argument Schema:**
  ```python
  class CreateDirectoryArgs(BaseModel):
      relative_path: str = Field(..., description="Directory path to create relative to workspace")
  ```

### 4.5 `search_code`
- **Purpose:** Fast regex / substring search across workspace files.
- **Argument Schema:**
  ```python
  class SearchCodeArgs(BaseModel):
      query: str = Field(..., min_length=1, description="Regex or text query")
      file_pattern: str = Field("*.py", description="Glob pattern for files to search")
  ```

### 4.6 `run_command` (Restricted Test Runner)
- **Purpose:** Executes an approved test command via subprocess inside the project workspace.
- **Argument Schema:**
  ```python
  class RunCommandArgs(BaseModel):
      command: str = Field(..., description="Command string to execute (e.g., 'pytest -v')")
      timeout_seconds: int = Field(30, le=60, description="Hard timeout limit")
  ```

---

## 5. Filesystem Safety & Path Traversal Prevention

### 5.1 Canonical Path Resolution
All filesystem operations pass through the `WorkspaceManager.resolve_safe_path()` method:

```python
def resolve_safe_path(workspace_root: Path, relative_path: str) -> Path:
    """
    Resolves relative path against workspace root and verifies that the canonical 
    resolved path lies strictly within the workspace boundaries.
    """
    # 1. Reject obvious illegal characters
    if "\0" in relative_path:
        raise SecurityException("Null bytes prohibited in file paths.")
        
    # 2. Prevent absolute Windows drive paths (e.g., "C:\Windows\System32")
    raw_path = Path(relative_path)
    if raw_path.is_absolute() or raw_path.drive:
        raise SecurityException(f"Absolute paths prohibited: {relative_path}")
        
    # 3. Canonical resolution (resolves symlinks and '..' components)
    target_path = (workspace_root / relative_path).resolve()
    root_resolved = workspace_root.resolve()
    
    # 4. Enforce strict containment
    try:
        target_path.relative_to(root_resolved)
    except ValueError:
        raise SecurityException(f"Path traversal escape detected: '{relative_path}' resolves outside workspace.")
        
    return target_path
```

### 5.2 Explicit Boundary Disclaimer
> **IMPORTANT SECURITY NOTICE:**  
> The workspace path restriction mechanism protects the host workstation against accidental or malicious path traversal (`../`) and file overwrite attacks initiated by agent tool calls. However, **it is a userspace filesystem boundary, not an operating system-level kernel sandbox or virtualized container**. Subprocesses executed via `run_command` run with the privileges of the active local user account. For enterprise multi-tenant deployments, physical containerization (Docker/gVisor) is recommended in Phase 2.

---

## 6. Command Execution Restrictions & Sandboxing

The `SafeCommandRunner` executes subprocesses under strict operational constraints:

1. **Strict Command Allowlisting:**  
   The command is tokenized and matched against an explicit allowlist:
   ```python
   ALLOWED_COMMAND_PREFIXES = [
       ["pytest"],
       ["pytest", "-v"],
       ["python", "-m", "pytest"],
       ["python", "-m", "unittest"]
   ]
   ```
   Commands such as `cmd.exe`, `powershell`, `bash`, `curl`, `wget`, `rm`, `del`, `pip install`, or `npm install` are **strictly blocked**.

2. **No Shell Invocation (`shell=False`):**  
   All commands are executed using `subprocess.Popen(args, shell=False)`. This guarantees that shell metacharacters (`;`, `&&`, `|`, `>`, `&`, `` ` ``) are treated as literal arguments rather than command chaining operators.

3. **Working Directory Binding:**  
   The subprocess working directory (`cwd`) is hardcoded to `workspaces/{project_id}`.

4. **Resource Constraints:**  
   - Hard execution timeout: **30 seconds**.
   - Stdout/stderr output buffer cap: **50 KB**.
   - Output truncation warning appended if output exceeds limit.

---

## 7. Security Boundaries Between Architectural Layers

```
[Layer 1: Frontend]
        │
    Boundary 1: Network / CORS / Sanitization (HTTP 422 on invalid input)
        ▼
[Layer 2: API Gateway]
        │
    Boundary 2: Internal Python Async Call (No direct OS or DB access)
        ▼
[Layer 3: Orchestrator]
        │
    Boundary 3: Dispatcher RBAC (Rejects unauthorized tool calls)
        ▼
[Layer 5: Tool Dispatcher]
        │
    Boundary 4: Filesystem Sandbox & Command Allowlist (Blocks escapes)
        ▼
[Layer 6: Host OS / Workspace Disk]
```
