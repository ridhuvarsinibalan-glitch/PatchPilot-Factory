"""Thread-safe in-process SSE event bus and payload sanitizer."""

import asyncio
from collections import defaultdict
import json
import re
import threading
from typing import Any, Dict, List, Optional, Tuple

# Map internal underscore event types to canonical Section 6 dotted SSE names
SSE_EVENT_NAME_MAP: Dict[str, str] = {
    "project_created": "project.created",
    "workflow_created": "workflow.created",
    "workflow_started": "workflow.started",
    "workflow_state_changed": "workflow.stage_changed",
    "agent_started": "agent.started",
    "agent_progress": "agent.progress",
    "agent_completed": "agent.completed",
    "agent_failed": "agent.failed",
    "test_started": "testing.started",
    "testing.started": "testing.started",
    "test_passed": "testing.completed",
    "test_failed": "testing.completed",
    "testing.completed": "testing.completed",
    "debugging_started": "debugging.started",
    "debugging.started": "debugging.started",
    "debugging_completed": "debugging.completed",
    "debugging.completed": "debugging.completed",
    "approval_requested": "approval.requested",
    "approval.requested": "approval.requested",
    "approval_resolved": "approval.resolved",
    "approval.resolved": "approval.resolved",
    "approval_expired": "approval.expired",
    "approval.expired": "approval.expired",
    "workflow_cancelled": "workflow.cancelled",
    "workflow_failed": "workflow.failed",
    "workflow_completed": "workflow.completed",
}

TERMINAL_SSE_EVENTS = {"workflow.completed", "workflow.failed", "workflow.cancelled"}

_SECRET_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_-]{20,}")
_SENSITIVE_FIELD_NAMES = {"api_key", "gemini_api_key", "token", "secret", "password", "authorization"}


def to_sse_event_name(event_type: str) -> str:
    """Normalize internal or dotted event types to canonical SSE event names."""
    return SSE_EVENT_NAME_MAP.get(event_type, event_type)


def sanitize_value(value: Any) -> Any:
    """Redact potential secrets or API keys before streaming over SSE."""
    if isinstance(value, str):
        return _SECRET_KEY_PATTERN.sub("[REDACTED_KEY]", value)
    if isinstance(value, dict):
        sanitized: Dict[str, Any] = {}
        for k, v in value.items():
            if str(k).lower() in _SENSITIVE_FIELD_NAMES:
                sanitized[k] = "[REDACTED]"
            else:
                sanitized[k] = sanitize_value(v)
        return sanitized
    if isinstance(value, list):
        return [sanitize_value(item) for item in value]
    return value


def format_sse_frame(event_record_dict: Dict[str, Any]) -> str:
    """Format an event record dictionary into a W3C Server-Sent Events frame."""
    event_id = event_record_dict["id"]
    sse_name = to_sse_event_name(event_record_dict["event_type"])
    safe_payload = sanitize_value(event_record_dict)
    safe_payload["sse_event"] = sse_name
    data_str = json.dumps(safe_payload, default=str)
    return f"id: {event_id}\nevent: {sse_name}\ndata: {data_str}\n\n"


class WorkflowEventBus:
    """
    Thread-safe pub/sub bridge from synchronous DB/orchestrator threads
    to asynchronous FastAPI SSE streaming endpoints.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: Dict[str, List[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = defaultdict(list)

    def subscribe(self, workflow_id: str) -> asyncio.Queue:
        """Register an asyncio Queue on the caller's running event loop."""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        with self._lock:
            self._subscribers[workflow_id].append((loop, queue))
        return queue

    def unsubscribe(self, workflow_id: str, queue: asyncio.Queue) -> None:
        """Remove a subscriber queue cleanly on SSE client disconnect."""
        with self._lock:
            subs = self._subscribers.get(workflow_id, [])
            self._subscribers[workflow_id] = [
                (loop, q) for (loop, q) in subs if q is not queue
            ]
            if not self._subscribers[workflow_id]:
                self._subscribers.pop(workflow_id, None)

    def publish(self, workflow_id: Optional[str], event_payload: Dict[str, Any]) -> None:
        """Broadcast a persisted event safely from any thread to subscribed async queues."""
        if not workflow_id:
            return
        with self._lock:
            subscribers = list(self._subscribers.get(workflow_id, []))

        safe_payload = sanitize_value(event_payload)
        for loop, queue in subscribers:
            if not loop.is_closed():
                loop.call_soon_threadsafe(queue.put_nowait, safe_payload)


# Shared application-level event bus instance
default_event_bus = WorkflowEventBus()
