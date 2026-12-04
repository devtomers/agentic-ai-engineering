"""Report pipeline – Level 1: a fixed workflow.

    SequentialAgent "report_writer"
      1. ParallelAgent  – web research and course-document research at the same time
      2. LoopAgent      – writer drafts, critic reviews (max. 3 rounds, critic can exit early)
      3. PdfPublisher   – deterministic step (no LLM): renders the draft to a PDF artifact

Steps exchange results through session state (output_key → {placeholders}).
"""

from collections.abc import AsyncGenerator

from google.adk.agents import (
    BaseAgent,
    LlmAgent,
    LoopAgent,
    ParallelAgent,
    SequentialAgent,
)
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.adk.tools import exit_loop
from google.genai.types import Blob, Content, Part

from app.agent_repo.course_expert_agent import create_course_expert_agent
from app.agent_repo.models import default_model
from app.agent_repo.report_agent.prompt import (
    COURSE_RESEARCH_EXTRA,
    CRITIC_INSTRUCTION,
    PIPELINE_CRITIC_EXTRA,
    PIPELINE_WRITER_EXTRA,
    WEB_RESEARCH_EXTRA,
    WRITER_INSTRUCTION,
)
from app.agent_repo.researcher_agent import create_researcher_agent
from app.agent_repo.tools.report_pdf import (
    markdown_to_pdf,
    report_filename,
    report_title,
)

DESCRIPTION = (
    "Writes a researched report on a topic: researches web and course documents in parallel, "
    "drafts, reviews and improves it, and saves it as a PDF."
)
_STATE_KEYS = ("research_web", "research_docs", "draft", "review")


def create_writer_agent(name: str = "writer", *, extra_instruction: str = "", **kwargs) -> LlmAgent:
    return LlmAgent(
        name=name,
        model=default_model(),
        description="Writes well-structured reports and texts in Markdown from given material.",
        instruction=WRITER_INSTRUCTION + extra_instruction,
        **kwargs,
    )


def create_critic_agent(name: str = "critic", *, extra_instruction: str = "", **kwargs) -> LlmAgent:
    return LlmAgent(
        name=name,
        model=default_model(),
        description="Reviews reports and texts and gives concrete, actionable feedback.",
        instruction=CRITIC_INSTRUCTION + extra_instruction,
        **kwargs,
    )


class PdfPublisherAgent(BaseAgent):
    """Deterministic agent: saves the draft from session state as a PDF artifact."""

    state_key: str = "draft"

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event]:
        draft = (ctx.session.state.get(self.state_key) or "").strip()
        if not draft:
            text, delta = "No report draft was produced, so nothing was saved.", {}
        else:
            title = report_title(draft)
            filename = report_filename(title)
            version = await ctx.artifact_service.save_artifact(
                app_name=ctx.app_name,
                user_id=ctx.user_id,
                session_id=ctx.session.id,
                filename=filename,
                artifact=Part(inline_data=Blob(mime_type="application/pdf", data=markdown_to_pdf(draft))),
            )
            text = f"📄 Saved **{title}** as `{filename}` (Artifacts panel).\n\n---\n\n{draft}"
            delta = {filename: version}
        yield Event(
            author=self.name,
            invocation_id=ctx.invocation_id,
            branch=ctx.branch,
            content=Content(role="model", parts=[Part(text=text)]),
            actions=EventActions(artifact_delta=delta),
        )


def _reset_report_state(callback_context: CallbackContext) -> None:
    """Clear results of a previous report so a new run does not 'revise' an old draft."""
    for key in _STATE_KEYS:
        callback_context.state[key] = ""


def create_report_pipeline(name: str = "report_writer", *, prefix: str = "report_") -> SequentialAgent:
    """Create the report pipeline. *prefix* keeps sub-agent names unique inside larger teams."""
    research = ParallelAgent(
        name=f"{prefix}research",
        description="Researches web and course documents in parallel.",
        sub_agents=[
            create_researcher_agent(
                f"{prefix}web_research", extra_instruction=WEB_RESEARCH_EXTRA, output_key="research_web"
            ),
            create_course_expert_agent(
                f"{prefix}course_research", extra_instruction=COURSE_RESEARCH_EXTRA, output_key="research_docs"
            ),
        ],
    )
    write_review = LoopAgent(
        name=f"{prefix}write_review",
        description="Writer drafts, critic reviews, until approved or 3 rounds.",
        max_iterations=3,
        sub_agents=[
            create_writer_agent(f"{prefix}draft_writer", extra_instruction=PIPELINE_WRITER_EXTRA, output_key="draft"),
            create_critic_agent(
                f"{prefix}critic", extra_instruction=PIPELINE_CRITIC_EXTRA, tools=[exit_loop], output_key="review"
            ),
        ],
    )
    return SequentialAgent(
        name=name,
        description=DESCRIPTION,
        sub_agents=[research, write_review, PdfPublisherAgent(name=f"{prefix}publisher")],
        before_agent_callback=_reset_report_state,
    )


report_agent = create_report_pipeline()
