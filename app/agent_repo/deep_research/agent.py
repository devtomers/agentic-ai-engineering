"""Deep Research – a dynamic workflow (ADK 2: orchestration in code with ``ctx.run_node``).

The orchestrator node ``research_orchestrator`` decides at runtime what runs next:

    plan = run_node(planner)                       # 2-4 sub-questions, decided by the LLM
    answers = gather(run_node(researcher, q) …,    # one parallel web run per question
                     run_node(course_researcher))  # + the course documents, in parallel
    loop (max. 2 rounds):
        gaps = run_node(gap_checker, answers)      # structured: complete? follow-up questions?
        if complete: break
        answers += gather(run_node(researcher, f) …)
    return run_node(synthesizer, answers)          # the final answer

No graph edges: the control flow is plain Python (loop, branch, dynamic fan-out). Each
child run is checkpointed, so a resumed workflow skips children that already finished
(``rerun_on_resume=True``).
"""

import asyncio
import json

from google.adk import Context, Workflow
from google.adk.agents import LlmAgent
from google.adk.tools import preload_memory
from google.adk.workflow import node
from pydantic import BaseModel, Field

from app.agent_repo.course_expert_agent import create_course_expert_agent
from app.agent_repo.models import default_model
from app.agent_repo.researcher_agent import create_researcher_agent
from app.agent_repo.team_structure import register_dynamic_children

MAX_FOLLOW_UP_ROUNDS = 2
MAX_QUESTIONS = 4


class ResearchPlan(BaseModel):
    questions: list[str] = Field(description="2-4 focused sub-questions that together answer the request")


class GapCheck(BaseModel):
    complete: bool = Field(description="True if the answers cover the request well enough")
    follow_up: list[str] = Field(default_factory=list, description="At most 2 follow-up questions for missing points")


planner = LlmAgent(
    name="planner",
    model=default_model(),
    description="Splits the request into 2-4 focused research questions.",
    instruction="Split the research request into 2-4 focused, non-overlapping sub-questions. Return JSON.",
    output_schema=ResearchPlan,
)

researcher = create_researcher_agent(
    "researcher",
    extra_instruction="\nYou answer ONE sub-question of a larger research task: max. ~150 words, with sources.",
)

course_researcher = create_course_expert_agent(
    "course_researcher",
    extra_instruction=(
        "\nYou answer the research request from the COURSE DOCUMENTS only: what does the lecture "
        "say about it? Max. ~200 words, name the source documents. If the documents do not cover "
        "it, reply with one sentence saying so."
    ),
)

gap_checker = LlmAgent(
    name="gap_checker",
    model=default_model(),
    description="Checks whether the collected answers cover the request.",
    instruction=(
        "You get the research request and the answers collected so far (JSON). Decide whether "
        "they cover the request. If not, give at most 2 follow-up questions. Return JSON."
    ),
    output_schema=GapCheck,
)

synthesizer = LlmAgent(
    name="synthesizer",
    model=default_model(),
    description="Writes the final answer from all collected answers.",
    instruction=(
        "You get the research request and all answers (JSON); answers with source 'course' come "
        "from the lecture's course documents, the others from the web. Write one clear, "
        "well-structured answer in Markdown with a short summary first. Where the course documents "
        "say something, make clear what the lecture says and what the web adds. End with a "
        "'Sources' section. Use only the answers. Write in the language of the request. "
        "If memory tells you something about the user (level, interests), fit the answer to it."
    ),
    # The shared memory of the user – the final answer fits their level.
    tools=[preload_memory],
)

CHILD_NODES = [planner, researcher, course_researcher, gap_checker, synthesizer]


def _text(node_input) -> str:
    if isinstance(node_input, str):
        return node_input.strip() or "(The message had no text – no topic given. Say so and ask the user for a topic.)"
    parts = getattr(node_input, "parts", None) or []
    # Never fall back to str(Content): that object repr would become the research topic.
    return " ".join(p.text for p in parts if getattr(p, "text", None)).strip() or "(The message had no text – no topic given. Say so and ask the user for a topic.)"


def _as_dict(value, model):
    if isinstance(value, model):
        return value.model_dump()
    if isinstance(value, dict):
        return value
    try:
        return json.loads(value)
    except Exception:
        return {}


@node(name="research_orchestrator", rerun_on_resume=True)
async def research_orchestrator(ctx: Context, node_input):
    """Plans, fans out researchers in parallel, checks for gaps, loops, then synthesizes."""
    request = _text(node_input)

    plan = _as_dict(await ctx.run_node(planner, node_input=request), ResearchPlan)
    questions = [q for q in plan.get("questions", []) if q][:MAX_QUESTIONS] or [request]

    async def research(qs: list[str], with_course: bool = False) -> list[dict]:
        runs = [ctx.run_node(researcher, node_input=q, use_sub_branch=True) for q in qs]
        if with_course:  # the course documents, in parallel with the web researchers
            runs.append(ctx.run_node(course_researcher, node_input=request, use_sub_branch=True))
        outputs = await asyncio.gather(*runs)
        found = [{"question": q, "answer": str(a or ""), "source": "web"} for q, a in zip(qs, outputs)]
        if with_course:
            found.append({"question": request, "answer": str(outputs[-1] or ""), "source": "course"})
        return found

    answers = await research(questions, with_course=True)
    for _ in range(MAX_FOLLOW_UP_ROUNDS):
        check = _as_dict(
            await ctx.run_node(gap_checker, node_input=json.dumps({"request": request, "answers": answers}, ensure_ascii=False)),
            GapCheck,
        )
        follow_up = [q for q in check.get("follow_up", []) if q][:2]
        if check.get("complete", True) or not follow_up:
            break
        answers += await research(follow_up)

    final = await ctx.run_node(
        synthesizer, node_input=json.dumps({"request": request, "answers": answers}, ensure_ascii=False)
    )
    return str(final or "")


register_dynamic_children("research_orchestrator", CHILD_NODES)

deep_research = Workflow(
    name="deep_research",
    description="Dynamic workflow: plan → parallel web and course research (fan-out decided at runtime) → gap check loop → synthesis.",
    edges=[("START", research_orchestrator)],
)
