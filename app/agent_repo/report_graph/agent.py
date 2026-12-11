"""Report Graph – a graph-based workflow (ADK 2 ``Workflow``).

The same task as the Report Writer, but defined as an explicit directed graph of nodes:
LLM agents, plain functions, a ``JoinNode`` and a conditional, cyclic route.

    START → prepare_topic ─┬→ web_research ───┐
                           └→ course_research ┴→ research_join (JoinNode) → collect_research
    → draft_writer → keep_draft → critic → review_gate ─ "revise"   → draft_writer (cycle)
                                                       └ "approved" → publish_pdf

- Data flows as node outputs (``Event(output=…)``): each node's output is the next node's
  input. Function nodes keep the research and the draft in session state (``ctx.state``).
- ``critic`` has an ``output_schema`` (data contract), ``review_gate`` routes on it with
  ``Event(route=…)`` and stops the cycle after MAX_ROUNDS.
"""

import json

from google.adk import Event, Workflow
from google.adk.agents import LlmAgent
from google.adk.agents.context import Context
from google.adk.workflow import JoinNode
from google.genai.types import Blob, Part
from pydantic import BaseModel, Field

from app.agent_repo.course_expert_agent import create_course_expert_agent
from app.agent_repo.models import default_model
from app.agent_repo.report_agent.prompt import CRITIC_INSTRUCTION, WRITER_INSTRUCTION
from app.agent_repo.report_graph.prompt import (
    GRAPH_COURSE_RESEARCH,
    GRAPH_CRITIC,
    GRAPH_WEB_RESEARCH,
    GRAPH_WRITER,
)
from app.agent_repo.researcher_agent import create_researcher_agent
from app.agent_repo.tools.report_pdf import (
    markdown_to_pdf,
    report_filename,
    report_title,
)

MAX_ROUNDS = 3
_STATE = "graph_report"  # session state key of this workflow's working data


class Review(BaseModel):
    """Data contract of the critic node."""

    approved: bool = Field(description="True if the report is good enough to publish.")
    issues: list[str] = Field(default_factory=list, description="At most 5 concrete issues to fix.")


# ── Function nodes (deterministic code, no LLM) ─────────────────────────


def prepare_topic(ctx: Context, node_input) -> Event:
    """Take the user's message as the topic and reset the working data."""
    if isinstance(node_input, str):
        topic = node_input.strip()
    else:  # never str(Content): that object repr would become the topic
        parts = getattr(node_input, "parts", None) or []
        topic = " ".join(p.text for p in parts if getattr(p, "text", None)).strip()
    topic = topic or "(The message had no text – no topic given. Say so and ask the user for a topic.)"
    ctx.state[_STATE] = {"topic": topic, "round": 0}
    return Event(output=topic)


def collect_research(ctx: Context, node_input: dict) -> Event:
    """Merge the parallel branches (the JoinNode delivers {node_name: output})."""
    research = {"web": node_input.get("web_research", ""), "course": node_input.get("course_research", "")}
    data = {**ctx.state.get(_STATE, {}), "research": research}
    ctx.state[_STATE] = data
    return Event(output=json.dumps({"topic": data.get("topic", ""), "research": research}, ensure_ascii=False))


def keep_draft(ctx: Context, node_input) -> Event:
    """Store the draft so the gate and the publisher can use it; pass it on to the critic."""
    draft = node_input if isinstance(node_input, str) else str(node_input)
    data = {**ctx.state.get(_STATE, {}), "draft": draft, "round": ctx.state.get(_STATE, {}).get("round", 0) + 1}
    ctx.state[_STATE] = data
    return Event(output=draft)


def review_gate(ctx: Context, node_input: dict) -> Event:
    """Conditional route: publish if approved (or after MAX_ROUNDS), else back to the writer."""
    data = ctx.state.get(_STATE, {})
    review = node_input if isinstance(node_input, dict) else {}
    approved = bool(review.get("approved"))
    if approved or data.get("round", 0) >= MAX_ROUNDS:
        reason = "approved by the critic" if approved else f"{MAX_ROUNDS} rounds reached"
        return Event(route="approved", output=reason)
    revision = {
        "topic": data.get("topic", ""),
        "research": data.get("research", {}),
        "previous_draft": data.get("draft", ""),
        "review": review.get("issues", []),
    }
    return Event(route="revise", output=json.dumps(revision, ensure_ascii=False))


async def publish_pdf(ctx: Context, node_input) -> Event:
    """Save the final draft as a PDF artifact and show the report to the user."""
    data = ctx.state.get(_STATE, {})
    draft = (data.get("draft") or "").strip()
    if not draft:
        return Event(message="No report draft was produced, so nothing was saved.")
    title = report_title(draft)
    filename = report_filename(title)
    await ctx.save_artifact(
        filename, Part(inline_data=Blob(mime_type="application/pdf", data=markdown_to_pdf(draft)))
    )
    rounds = data.get("round", 1)
    return Event(
        message=f"📄 Saved **{title}** as `{filename}` (Artifacts panel) – {node_input}, "
        f"after {rounds} round{'s' if rounds != 1 else ''}.\n\n---\n\n{draft}",
        output=filename,
    )


# ── Agent nodes ─────────────────────────────────────────────────────────

web_research = create_researcher_agent("web_research", extra_instruction=GRAPH_WEB_RESEARCH)
course_research = create_course_expert_agent("course_research", extra_instruction=GRAPH_COURSE_RESEARCH)
research_join = JoinNode(name="research_join")
draft_writer = LlmAgent(
    name="draft_writer",
    model=default_model(),
    description="Writes or revises the report from the research (and the review).",
    instruction=WRITER_INSTRUCTION + GRAPH_WRITER,
)
critic = LlmAgent(
    name="critic",
    model=default_model(),
    description="Reviews the draft and returns a structured verdict.",
    instruction=CRITIC_INSTRUCTION + GRAPH_CRITIC,
    output_schema=Review,
)

report_graph = Workflow(
    name="report_graph",
    description=(
        "Graph-based workflow: research in parallel, join, write, review and loop back "
        "until approved, then save as PDF."
    ),
    edges=[
        ("START", prepare_topic, (web_research, course_research)),
        (web_research, research_join),
        (course_research, research_join),
        (research_join, collect_research, draft_writer, keep_draft, critic, review_gate),
        (review_gate, {"revise": draft_writer, "approved": publish_pdf}),
    ],
)
