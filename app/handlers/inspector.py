"""Inspector – raw, compact views of ADK events, session state and session metadata.

Used by the UI's Inspector drawer (Events · State · Session · Timeline):
  - live:  ``inspect_event`` for every event of a run (WebSocket message "inspect"),
           plus the state after the run ("inspect_state")
  - full:  ``session_snapshot`` for a stored session (GET /api/v1/inspect)

Long texts, tool arguments and results are shortened and file bytes are replaced by a
placeholder, so the payload stays small and no uploaded document is sent back in full.
"""

from typing import Any

from google.adk.events import Event
from google.adk.sessions import Session

from app import config

_MAX_TEXT = 1500
_MAX_ITEMS = 60
_MAX_EVENTS = 600


def _short(value: Any, limit: int = _MAX_TEXT, depth: int = 0) -> Any:
    """JSON-safe copy of *value* with long strings / lists / deep nesting shortened."""
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + f" …(+{len(value) - limit} chars)"
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if depth > 6:
        return "…"
    if isinstance(value, dict):
        items = list(value.items())
        out = {str(k): _short(v, limit, depth + 1) for k, v in items[:_MAX_ITEMS]}
        if len(items) > _MAX_ITEMS:
            out["…"] = f"+{len(items) - _MAX_ITEMS} more keys"
        return out
    if isinstance(value, (list, tuple, set)):
        items = list(value)
        out = [_short(v, limit, depth + 1) for v in items[:_MAX_ITEMS]]
        if len(items) > _MAX_ITEMS:
            out.append(f"…(+{len(items) - _MAX_ITEMS} more)")
        return out
    if hasattr(value, "model_dump"):
        try:
            return _short(value.model_dump(exclude_none=True, mode="json"), limit, depth + 1)
        except Exception:
            pass
    return _short(str(value), limit, depth + 1)


def inspect_event(event: Event) -> dict:
    """One ADK event as a compact dict: who, when, what kind, content, actions, tokens."""
    kinds: list[str] = []
    texts: list[str] = []
    thoughts: list[str] = []
    calls: list[dict] = []
    responses: list[dict] = []
    files: list[str] = []
    parts = event.content.parts if event.content and event.content.parts else []
    for part in parts:
        if part.text and part.thought:
            thoughts.append(part.text)
        elif part.text:
            texts.append(part.text)
        if part.function_call:
            fc = part.function_call
            calls.append({"id": fc.id, "name": fc.name, "args": _short(fc.args or {}, 600)})
        if part.function_response:
            fr = part.function_response
            responses.append({"id": fr.id, "name": fr.name, "response": _short(fr.response or {}, 800)})
        if part.inline_data:
            files.append(f"{part.inline_data.mime_type or 'file'} ({len(part.inline_data.data or b'')} bytes)")
        if part.file_data:
            files.append(f"{part.file_data.mime_type or 'file'} {part.file_data.file_uri or ''}")

    actions = event.actions
    state_delta = dict(actions.state_delta) if actions and actions.state_delta else {}
    artifact_delta = dict(actions.artifact_delta) if actions and actions.artifact_delta else {}
    transfer = actions.transfer_to_agent if actions else None

    if texts:
        kinds.append("text")
    if thoughts:
        kinds.append("thought")
    if any(c["name"] == "adk_request_confirmation" for c in calls):
        kinds.append("approval")
    if any(c["name"] != "adk_request_confirmation" for c in calls):
        kinds.append("call")
    if responses:
        kinds.append("result")
    if transfer:
        kinds.append("transfer")
    if state_delta:
        kinds.append("state")
    if artifact_delta:
        kinds.append("artifact")
    if files:
        kinds.append("file")
    if event.error_code or event.error_message:
        kinds.append("error")
    if actions and actions.escalate:
        kinds.append("escalate")

    usage = None
    if event.usage_metadata:
        u = event.usage_metadata
        usage = {
            "prompt": u.prompt_token_count,
            "output": u.candidates_token_count,
            "thoughts": getattr(u, "thoughts_token_count", None),
            "total": u.total_token_count,
        }

    return {
        "id": event.id,
        "invocation_id": event.invocation_id,
        "author": event.author,
        "branch": event.branch,
        "timestamp": event.timestamp,
        "final": event.is_final_response(),
        "kinds": kinds or ["other"],
        "text": _short("\n".join(texts)) if texts else None,
        "thought": _short("\n".join(thoughts), 600) if thoughts else None,
        "function_calls": calls or None,
        "function_responses": responses or None,
        "files": files or None,
        "state_delta": _short(state_delta, 600) if state_delta else None,
        "artifact_delta": artifact_delta or None,
        "transfer_to_agent": transfer,
        "usage": usage,
        "finish_reason": str(event.finish_reason) if event.finish_reason else None,
        "error": (f"{event.error_code}: {event.error_message}" if (event.error_code or event.error_message) else None),
    }


def inspect_state(state: dict) -> dict:
    """Session state, shortened for display."""
    return _short(dict(state or {}), 1200)


def session_snapshot(session: Session, agent_id: str, artifacts: list[str]) -> dict:
    """Everything the Inspector shows for a stored session."""
    events = session.events[-_MAX_EVENTS:]
    invocations = list(dict.fromkeys(e.invocation_id for e in session.events))
    tokens = sum((e.usage_metadata.total_token_count or 0) for e in session.events if e.usage_metadata)
    return {
        "session": {
            "id": session.id,
            "agent_id": agent_id,
            "app_name": session.app_name,
            "user_id": session.user_id,
            "backend": config.SESSION_BACKEND,
            "last_update_time": session.last_update_time,
            "event_count": len(session.events),
            "events_shown": len(events),
            "invocation_count": len(invocations),
            "total_tokens": tokens,
            "artifacts": artifacts,
        },
        "state": inspect_state(session.state),
        "events": [inspect_event(e) for e in events],
    }
