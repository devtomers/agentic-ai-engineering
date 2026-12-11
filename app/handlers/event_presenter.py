"""Translate ADK events into messages for the chat UI.

Message types sent to the browser:
  partial / final – agent text (one bubble per author)
  activity        – what the team does: handoffs, worker calls, plans, new specialists,
                    blocked actions (shown as small status lines in the chat)
  confirm         – an action waits for the user's approval (Approve / Reject buttons)
  team            – live state of one team member for the team overview:
                    {agent?, call_id?, state, detail, kind?, spawned?, label?, via?}
                    state: working / waiting / done / blocked
                    kind:  handoff / delegate / spawn / external (for the counters)
                    A message with a call_id refers to the member started by that tool call
                    (workers called as AgentTool, specialists created at runtime).
  plan            – the orchestrator's current plan {steps}
  board           – a note a peer posted to the shared board {author, note}
"""

import json

from google.adk.events import Event

from app.agent_repo.external import EXTERNAL_AGENTS
from app.agent_repo.orchestrator_agent import specialist_name

CONFIRMATION_CALL = "adk_request_confirmation"

# Tool name → external agent id (e.g. "ask_karp" → "karp"): calls to agents of other
# organisations over A2A. Shown as a 🌐 remote member in the team overview.
_EXTERNAL_TOOLS = {meta["tool"]: agent_id for agent_id, meta in EXTERNAL_AGENTS.items()}
# Tools whose approval card belongs to the member the call creates (not the caller).
_OWN_APPROVAL_TOOLS = {"spawn_specialist", *_EXTERNAL_TOOLS}

# Tool calls that are not worth showing in the chat.
_SILENT_CALLS = {"read_board", "load_artifacts", "preload_memory", "load_memory"}

# Tools whose responses are not a member finishing its work.
_NO_MEMBER_RESPONSE = _SILENT_CALLS | {
    "transfer_to_agent", "record_plan", "post_note", "exit_loop", "search_course_documents",
    "okf_search", "okf_read", "okf_browse", "okf_propose",
}

# What a member is doing while it calls a tool (team overview).
_CALL_DETAILS = {
    "read_board": "reads the board",
    "post_note": "posts to the board",
    "record_plan": "plans",
    "spawn_specialist": "creates a specialist",
    "transfer_to_agent": "hands over",
    "exit_loop": "approves the draft",
    "search_course_documents": "searches the course documents",
    "okf_search": "searches the knowledge base",
    "okf_read": "reads the knowledge base",
    "okf_browse": "browses the knowledge base",
    "okf_propose": "adds to the knowledge base",
    "google_search_agent": "searches the web",
    "load_artifacts": "reads the uploaded files",
    "preload_memory": "recalls memory",
    "load_memory": "recalls memory",
}

_BLOCKED_STATUSES = {
    "disabled": "⛔ Creating specialists is switched off",
    "rejected_by_user": "⛔ Rejected by you",
    "limit_reached": "⛔ Limit reached",
    "handoffs_disabled": "⛔ Handoffs are switched off – {author} finishes the task",
    "handoff_rejected_by_user": "⛔ Handoff rejected – {author} finishes the task",
    "handoff_limit_reached": "⛔ Handoff limit reached – {author} finishes the task",
    "external_disabled": "⛔ External agents are switched off",
    "okf_disabled": "⛔ Writing to the knowledge base is switched off",
    "unreachable": "⚠️ The external agent did not answer",
}


def _label(agent_name: str) -> str:
    return agent_name.replace("_", " ").title()


def _team(state: str, agent: str | None = None, detail: str = "", **extra) -> dict:
    message = {"type": "team", "state": state, "detail": detail}
    if agent:
        message["agent"] = agent
    message.update({k: v for k, v in extra.items() if v is not None})
    return message


def _describe_call(author: str, name: str, args: dict) -> str | None:
    if name in _SILENT_CALLS:
        return None
    if name == "transfer_to_agent":
        return f"↪ {_label(author)} hands over to **{_label(args.get('agent_name', '?'))}**"
    if name == "record_plan":
        steps = "\n".join(f"{i}. {s}" for i, s in enumerate(args.get("steps") or [], 1))
        return f"📋 **Plan**\n{steps}"
    if name == "spawn_specialist":
        tools = ", ".join(args.get("tools") or []) or "no tools"
        return f"✨ {_label(author)} wants a new specialist: **{args.get('role', '?')}** (tools: {tools})"
    if name == "post_note":
        return f"📌 {_label(author)} posted to the board: {str(args.get('note', ''))[:160]}"
    if name == "exit_loop":
        return f"✅ {_label(author)} approved the draft"
    if name == "search_course_documents":
        return f"📚 {_label(author)} searches the course documents: “{args.get('query', '')}”"
    if name == "okf_search":
        return f"📖 {_label(author)} searches the knowledge base (OKF): “{args.get('query', '')}”"
    if name == "okf_read":
        return f"📖 {_label(author)} reads **{args.get('concept', '?')}** in the knowledge base"
    if name == "okf_browse":
        return f"📖 {_label(author)} browses the knowledge base: {args.get('directory') or '/'}"
    if name == "okf_propose":
        what = "an update of " + str(args["update_of"]) if args.get("update_of") else "a new concept"
        return f"📖 {_label(author)} proposes {what} for the knowledge base: **{args.get('title', '?')}**"
    if name == "google_search_agent":
        return f"🔎 {_label(author)} searches the web: “{args.get('request', '')}”"
    if name in _EXTERNAL_TOOLS:
        label = EXTERNAL_AGENTS[_EXTERNAL_TOOLS[name]]["label"]
        what = args.get("request") or args.get("summary") or ""
        skill = f" ({args['skill']})" if args.get("skill") else ""
        return f"🌐 {_label(author)} asks the external agent **{label}** via A2A{skill}: “{str(what)[:160]}”"
    request = args.get("request")
    detail = f": {str(request)[:160]}" if request else ""
    return f"🛠 {_label(author)} → **{_label(name)}**{detail}"


def _team_for_call(author: str, name: str, call_id: str | None, args: dict) -> list[dict]:
    """Team overview updates for one tool call."""
    if name == "spawn_specialist":
        role = str(args.get("role") or "Specialist")
        return [
            _team("working", author, "creates a specialist"),
            _team(
                "working", specialist_name(role), str(args.get("task") or "")[:160],
                call_id=call_id, kind="spawn", spawned=True, label=role,
                tools=list(args.get("tools") or []), via=author,
            ),
        ]
    if name == "record_plan":
        return [_team("working", author, "plans"), {"type": "plan", "steps": list(args.get("steps") or [])}]
    if name == "post_note":
        note = str(args.get("note", "")).strip()
        return [_team("working", author, "posts to the board"), {"type": "board", "author": author, "note": note[:240]}]
    if name in _EXTERNAL_TOOLS:
        remote = _EXTERNAL_TOOLS[name]
        label = EXTERNAL_AGENTS[remote]["label"]
        return [
            _team("working", author, f"asks {label} (external)"),
            _team("working", remote, f"{args.get('skill') or 'evaluates'}: {str(args.get('request') or args.get('summary') or '')[:140]}",
                  call_id=call_id, kind="external", via=author),
        ]
    if name in _CALL_DETAILS:
        return [_team("working", author, _CALL_DETAILS[name])]
    # Any other call is a worker run as AgentTool (it receives a "request").
    request = str(args.get("request") or "")[:160]
    return [
        _team("working", author, f"delegates to {_label(name)}"),
        _team("working", name, request, call_id=call_id, kind="delegate", via=author),
    ]


def _event_author(event: Event) -> str:
    """The agent or graph node that produced the event.

    In a graph-based Workflow, function nodes emit events with the workflow as author;
    the node itself is the last segment of ``node_info.path`` (e.g. "report_graph@1/review_gate@2").
    """
    path = event.node_info.path if getattr(event, "node_info", None) else None
    if path:
        node = path.split("/")[-1].split("@")[0]
        if node:
            return node
    return event.author or "agent"


def _describe_output(author: str, output, route) -> str | None:
    """A graph node's output / route as a short status line (no chat bubble)."""
    if isinstance(output, dict) and "approved" in output:
        issues = output.get("issues") or []
        verdict = "✅ approved" if output.get("approved") else f"✗ not approved – {len(issues)} issue(s)"
        lines = "".join(f"\n- {str(i)[:140]}" for i in issues[:5])
        return f"🧐 **{_label(author)}**: {verdict}{lines}"
    if isinstance(output, dict) and isinstance(output.get("questions"), list):
        qs = "".join(f"\n{i}. {str(q)[:140]}" for i, q in enumerate(output["questions"], 1))
        return f"📋 **{_label(author)}**: {len(output['questions'])} question(s){qs}"
    if isinstance(output, dict) and "complete" in output:
        if output.get("complete"):
            return f"🔍 **{_label(author)}**: the answers cover the request"
        ups = "".join(f"\n- {str(q)[:140]}" for q in output.get("follow_up") or [])
        return f"🔍 **{_label(author)}**: gaps found – follow-up questions{ups}"
    text = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False, default=str)
    text = (text or "").strip().replace("\n", " ")
    if len(text) > 140:
        text = text[:140] + "…"
    route_txt = f" → route **{route}**" if route else ""
    return f"⚙️ **{_label(author)}**{route_txt}" + (f": {text}" if text and not route else "")


def present_event(event: Event) -> list[dict]:
    """Return the UI messages for one ADK event."""
    author = _event_author(event)
    messages: list[dict] = []
    output = getattr(event, "output", None)
    route = event.actions.route if event.actions else None

    for call in event.get_function_calls():
        args = call.args or {}
        if call.name == CONFIRMATION_CALL:
            confirmation = args.get("toolConfirmation") or args.get("tool_confirmation") or {}
            original = args.get("originalFunctionCall") or args.get("original_function_call") or {}
            hint = confirmation.get("hint") or f"Allow {original.get('name', 'this action')}?"
            messages.append({
                "type": "confirm",
                "id": call.id,
                "author": author,
                "tool": original.get("name", ""),
                "content": hint,
            })
            # A specialist waits for its own approval; a handoff makes the peer wait.
            waiting_call = original.get("id") if original.get("name") in _OWN_APPROVAL_TOOLS else None
            messages.append(_team("waiting", None if waiting_call else author, "waits for your approval",
                                  call_id=waiting_call))
            continue
        text = _describe_call(author, call.name, args)
        if text:
            messages.append({"type": "activity", "author": author, "content": text})
        messages.extend(_team_for_call(author, call.name, call.id, args))

    for response in event.get_function_responses():
        result = response.response or {}
        status = result.get("status")
        if status == "awaiting_user_approval":
            continue
        if status in _BLOCKED_STATUSES:
            text = _BLOCKED_STATUSES[status].format(author=_label(author))
            messages.append({"type": "activity", "author": author, "content": text})
            if response.name == "transfer_to_agent":
                messages.append(_team("working", author, "finishes the task itself"))
            else:
                messages.append(_team("blocked", response.name, text.lstrip("⛔ "), call_id=response.id))
            continue
        if response.name not in _NO_MEMBER_RESPONSE:
            messages.append(_team("done", response.name, "", call_id=response.id))

    target = event.actions.transfer_to_agent if event.actions else None
    if target:
        messages.append(_team("done", author, f"handed over to {_label(target)}"))
        messages.append(_team("working", target, f"took over from {_label(author)}", kind="handoff", via=author))

    text = ""
    if event.content and event.content.parts:
        text = "".join(p.text for p in event.content.parts if p.text and not p.thought)
    structured = isinstance(output, dict) and text.strip().startswith("{")
    if text and not structured:
        final = event.is_final_response()
        messages.append({"type": "final" if final else "partial", "author": author, "content": text})
        messages.append(_team("done" if final else "working", author, "" if final else "writes"))
    elif output is not None or route:
        # A graph node's output / route (function nodes, structured agent output)
        line = _describe_output(author, output, route)
        if line and not (text and not structured):
            messages.append({"type": "activity", "author": author, "content": line})
        detail = f"route: {route}" if route else "done"
        if isinstance(output, dict):
            if "approved" in output:
                detail = "approved" if output.get("approved") else "not approved"
            elif isinstance(output.get("questions"), list):
                detail = f"planned {len(output['questions'])} questions"
            elif "complete" in output:
                detail = "complete" if output.get("complete") else f"{len(output.get('follow_up') or [])} follow-up(s)"
        messages.append(_team("done", author, detail, route=route))
    for message in messages:
        if message["type"] == "team":
            message["ts"] = event.timestamp  # when it happened (activity list in the team panel)
    return messages
