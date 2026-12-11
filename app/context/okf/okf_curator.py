"""Knowledge curator: lets the OKF knowledge base grow from every agent's work.

``OkfCuratorPlugin`` runs after every request of every app (``after_run_callback``),
like the memory writer. It only looks closer when the answer used knowledge from
*outside* the knowledge base – the course documents (RAG), a web search, an external
agent (A2A) or an uploaded file. Then, in the background (the answer is not delayed),
one LLM call gets the question, the answer, that material and the existing concepts
and decides:

  none    nothing lasting or new (small talk, personal facts, one-off tasks, known)
  new     a new concept (title, description, short Markdown body, sources)
  update  an existing concept is incomplete – a full improved version

The result goes to the learned layer through ``okf_editor``:
  - mode "suggest": a suggestion in ``_proposals/`` – you accept or reject it in 📖 Knowledge
  - mode "auto":    straight into the knowledge base, *unverified* until you check it
Every open browser tab gets a notification (``notifier``). The mode comes from the
🎛️ Settings box (session state ``team_okf_curator``), default ``OKF_CURATOR_MODE``;
at most ``OKF_CURATOR_MAX_PER_DAY`` concepts and suggestions per day.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Literal

import structlog
from google.adk.agents.invocation_context import InvocationContext
from google.adk.plugins.base_plugin import BasePlugin
from google.genai import types
from pydantic import BaseModel, Field

from app import config
from app.context.okf.okf_handler import CONCEPT_TYPES, TYPES_TEXT

logger = structlog.get_logger(__name__)

CURATOR_MODE = "team_okf_curator"
CURATOR_MODES = ("off", "suggest", "auto")

# Tools that bring knowledge from outside the knowledge base → where it came from.
KNOWLEDGE_TOOLS = {
    "search_course_documents": "course documents",
    "google_search_agent": "web search",
    "google_search": "web search",
    "ask_karp": "external agent KARP",
    "ask_summary_critic": "external agent Summary Critic",
}
_UPLOAD = re.compile(r'\[Uploaded Artifact: "([^"]+)"\]')
_MAX_MATERIAL = 14_000
_tasks: set[asyncio.Task] = set()


class _Source(BaseModel):
    title: str = Field(description="Document name, page title or agent name")
    resource: str = Field(description="URL, document file name or 'external agent …'")


class CuratorDecision(BaseModel):
    action: Literal["none", "new", "update"]
    reason: str = Field(description="One sentence: why")
    title: str = Field(description="Concept title (empty for none)")
    description: str = Field(description="One sentence that says what it is (empty for none)")
    body: str = Field(description="Markdown body, 80-300 words (empty for none)")
    tags: list[str]
    sources: list[_Source]
    directory: str = Field(description="concepts | workflows | course | project | learned")
    concept_type: Literal[tuple(CONCEPT_TYPES)] = Field(  # type: ignore[valid-type]
        description="Kind of knowledge – see the rules")
    update_of: str = Field(description="Id of the concept to update (only for update)")


CURATOR_RULES = """You curate the knowledge base (OKF) of a study assistant for the FHNW course
"Agentic AI Engineering" (Google ADK, agents, workflows, A2A, MCP, RAG, memory, Cloud Run).
The knowledge base holds short, linked, general concepts that every agent can reuse.

An agent has just answered a question using knowledge from OUTSIDE the knowledge base
(material below). Decide whether that answer contains LASTING, GENERAL knowledge that
the knowledge base does not have yet – or that makes an existing concept clearly better.

Judge the ANSWER, not the material: only knowledge that the answer itself explains can
become a concept; the material is there to check it and to name the sources. Never mine
the material for facts the answer does not explain.

Choose "none" for: small talk; anything about the user personally (name, level, plans –
that is Memory, not the knowledge base); one-off work (a quiz question, a summary of the
user's own text, a report, a to-do) – even if the material around it contains general
facts; opinions; minor or uncertain facts not backed by the material; anything an
existing concept already covers. When in doubt, choose "none".

Choose "new" for a self-contained topic: a short title, a one-sentence description and
a neutral Markdown body of 80-300 words with only facts backed by the material. Link
related existing concepts as [Title](/<id>.md). directory: concepts (lecture concepts),
workflows (workflow patterns), course (course organisation and exam), project (this
app), learned (anything else). concept_type – what kind of knowledge the body holds:
""" + TYPES_TEXT + """. Pick by the shape of the body, not by the topic (a
comparison of two lecture concepts is a "Comparison"). For an update, keep the type of
the existing concept unless the body changes its kind. Directory and type usually go
together (workflows → "Workflow Pattern", course → "Course Info"), but a comparison of
two concepts is still a "Comparison". Give the sources the facts come from (document names or
URLs from the material). Write in English.

Choose "update" if an existing concept (shown in full below) is incomplete or wrong:
update_of = its id, body = the COMPLETE improved body: start from the old body, keep
every correct statement of it (do not shorten it) and add the new part,
sources = its sources plus the new ones.

Answer with the JSON object only.
"""

# The input of one decision (also used by the eval in evals/okf_curator/).
CURATOR_INPUT = """## Existing concepts (id | title | description)
{index}

## Closest existing concepts in full
{related}

## Question
{question}

## Answer of the agent ({agent})
{answer}

## Material from outside the knowledge base
{material}
"""


def build_input(*, index: str, related: str, question: str, answer: str, agent: str, material: str) -> str:
    """The curator's input: existing concepts, the closest ones in full, the exchange, the material."""
    return CURATOR_INPUT.format(index=index or "(the knowledge base is empty)", related=related or "(none)",
                                question=question[:2000], answer=answer[:6000], agent=agent,
                                material=material[:_MAX_MATERIAL])


# ── Reading the request ─────────────────────────────────────────────────


def _text(content) -> str:
    if not content or not content.parts:
        return ""
    return "\n".join(p.text for p in content.parts if getattr(p, "text", None) and not getattr(p, "thought", False))


def _collect(events) -> dict:
    """Question, final answer, outside material and its kinds from one invocation's events."""
    question, answer, kinds, material, uploads, proposed = "", "", [], [], [], False
    for e in events:
        if e.author == "user":
            text = _text(e.content)
            uploads += _UPLOAD.findall(text)
            if text and not e.get_function_responses():
                question = (question + "\n" + _UPLOAD.sub("", text)).strip()
            continue
        for call in e.get_function_calls():
            if call.name == "okf_propose":
                proposed = True
        for resp in e.get_function_responses():
            kind = KNOWLEDGE_TOOLS.get(resp.name)
            if kind:
                kinds.append(kind)
                material.append(f"### {kind} ({resp.name})\n" + json.dumps(resp.response, ensure_ascii=False)[:5000])
        gm = getattr(e, "grounding_metadata", None)
        if gm and getattr(gm, "grounding_chunks", None):
            webs = [c.web for c in gm.grounding_chunks if getattr(c, "web", None)]
            if webs:
                kinds.append("web search")
                material.append("### web search (grounding)\n" + "\n".join(f"- {w.title}: {w.uri}" for w in webs))
        if e.content and not e.partial and not e.get_function_calls() and not e.get_function_responses():
            text = _text(e.content)
            if text.strip():
                answer = text
    if uploads:
        kinds.append("uploaded file")
        material.append("### uploaded files\n" + "\n".join(f"- {u}" for u in uploads))
    return {"question": question, "answer": answer, "kinds": list(dict.fromkeys(kinds)),
            "material": "\n\n".join(material)[:_MAX_MATERIAL], "proposed": proposed}


def mode_of(state) -> str:
    mode = str((state or {}).get(CURATOR_MODE) or config.OKF_CURATOR_MODE).lower()
    return mode if mode in CURATOR_MODES else "off"


# ── Deciding and writing ────────────────────────────────────────────────


async def _decide(data: dict, agent_label: str) -> CuratorDecision:
    from app.agent_repo.models import default_model
    from app.context.okf import get_bundle

    bundle = await asyncio.to_thread(get_bundle)  # may read the bucket – not on the event loop
    index = "\n".join(f"{c.id} | {c.title} | {c.meta.get('description', '')}" for c in bundle.concepts.values())
    hits = bundle.search(data["question"] + " " + data["answer"][:400], limit=3)
    related = "\n\n".join(
        f"### {h['id']}\n{bundle.concepts[h['id']].body[:2500]}" for h in hits if h["id"] in bundle.concepts
    ) or "(none)"
    prompt = build_input(index=index, related=related, question=data["question"], answer=data["answer"],
                         agent=agent_label, material=data["material"])
    client = default_model(config.OKF_CURATOR_MODEL).api_client
    response = await client.aio.models.generate_content(
        model=config.OKF_CURATOR_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=CURATOR_RULES,
            response_mime_type="application/json", response_schema=CuratorDecision, temperature=0.2),
    )
    return CuratorDecision.model_validate_json(response.text)


_curate_lock = asyncio.Lock()  # one decision at a time per instance, so the daily limit holds


async def curate(*, data: dict, mode: str, agent_id: str, agent_label: str, session_id: str) -> dict:
    """Decide and write; returns what happened (also published as a notification)."""
    from app.context.okf import okf_editor
    from app.handlers import notifier

    async with _curate_lock:
        return await _curate_locked(data=data, mode=mode, agent_id=agent_id, agent_label=agent_label,
                                    session_id=session_id, okf_editor=okf_editor, notifier=notifier)


async def _curate_locked(*, data, mode, agent_id, agent_label, session_id, okf_editor, notifier) -> dict:
    if await asyncio.to_thread(okf_editor.curator_writes_today) >= config.OKF_CURATOR_MAX_PER_DAY:
        logger.info("Knowledge curator: daily limit reached")
        return {"action": "limit"}
    decision = await _decide(data, agent_label)
    if decision.body.count("\\n") > decision.body.count("\n"):  # JSON-escaped twice by the model
        decision.body = decision.body.replace("\\n", "\n")
    logger.info("Knowledge curator decided", action=decision.action, title=decision.title, reason=decision.reason)
    if decision.action == "none" or not decision.title.strip():
        return {"action": "none", "reason": decision.reason}
    result = await asyncio.to_thread(
        okf_editor.propose_concept,
        title=decision.title,
        description=decision.description,
        body=decision.body,
        by=f"curator:{agent_id}",
        directory=decision.directory or "learned",
        concept_type=decision.concept_type,
        tags=decision.tags,
        sources=[s.model_dump() for s in decision.sources],
        update_of=decision.update_of.strip() if decision.action == "update" else None,
        pending=(mode == "suggest"),
        origin_note=", ".join(data["kinds"]),
    )
    if result.get("status") != "ok":
        logger.info("Knowledge curator: not written", result=result)
        return {"action": "skipped", **result}
    await asyncio.to_thread(okf_editor.count_curator_write)
    message = {
        "type": "okf_curator",
        "action": result["action"],            # suggested | added | updated
        "update": decision.action == "update",
        "id": result["id"],
        "title": result.get("title") or decision.title,
        "reason": decision.reason,
        "from": ", ".join(data["kinds"]),
        "agent": agent_label,
        "session_id": session_id,
    }
    await notifier.publish(message)
    return message


def _agent_label(root_name: str) -> tuple[str, str]:
    """(registry id, "icon label") of the app's root agent."""
    try:
        from app.agent_repo import get_agent, list_agents
        for a in list_agents():
            if get_agent(a["id"]).name == root_name:
                return a["id"], f"{a.get('icon', '')} {a.get('label', a['id'])}".strip()
    except Exception:
        pass
    return root_name, root_name


class OkfCuratorPlugin(BasePlugin):
    """After each request: hand outside knowledge to the curator (in the background)."""

    def __init__(self) -> None:
        super().__init__(name="okf_curator")

    async def after_run_callback(self, *, invocation_context: InvocationContext) -> None:
        session = invocation_context.session
        # Only the app's own run: agent tools (e.g. google_search_agent) start nested runs
        # with the same plugins – ADK marks them with the parent's invocation id.
        if session is None or getattr(invocation_context, "_parent_invocation_id", None):
            return
        mode = mode_of(session.state)
        if mode == "off":
            return
        events = [e for e in session.events if e.invocation_id == invocation_context.invocation_id]
        data = _collect(events)
        # Only outside knowledge is worth a look; an explicit okf_propose already handled it.
        if not data["kinds"] or data["proposed"] or len(data["answer"]) < 200:
            return
        root_name = session.app_name[:-4] if session.app_name.endswith("_app") else invocation_context.agent.name
        agent_id, label = _agent_label(root_name)

        async def run():
            try:
                await curate(data=data, mode=mode, agent_id=agent_id, agent_label=label, session_id=session.id)
            except Exception as e:  # the curator is optional – never break anything
                logger.warning("Knowledge curator failed", error=str(e))

        task = asyncio.create_task(run())
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
