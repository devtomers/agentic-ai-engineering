"""Collaborative Team – the ADK 2 collaborative workflow (coordinator + sub-agent modes).

A coordinator LlmAgent decomposes the request and delegates to sub-agents. ADK injects one
delegation tool per sub-agent (named after it); each sub-agent's ``mode`` defines how it
works and returns:

    single_turn  researcher, course_expert, writer, critic – no user interaction, return
                 their result automatically, can run in parallel
    task         quiz_master – may ask the user clarifying questions, returns via finish_task

Communication is top-down (coordinator → sub-agent with a task) and bottom-up (result back
to the coordinator); siblings never talk directly. ``writer`` and ``critic`` have
input/output schemas as data contracts.
"""

from google.adk.agents import LlmAgent
from pydantic import BaseModel, Field

from app.agent_repo.course_expert_agent import create_course_expert_agent
from app.agent_repo.models import default_model
from app.agent_repo.report_agent.prompt import CRITIC_INSTRUCTION, WRITER_INSTRUCTION
from app.agent_repo.researcher_agent import create_researcher_agent


class WritingTask(BaseModel):
    topic: str = Field(description="What to write about")
    material: str = Field(description="All facts and sources the text must be based on")
    length_words: int = Field(default=250, description="Target length in words")


class Review(BaseModel):
    approved: bool = Field(description="True if the text is good enough")
    issues: list[str] = Field(default_factory=list, description="At most 5 concrete issues")


COORDINATOR_INSTRUCTION = """\
You are the coordinator of a collaborative study team. Decompose the request, delegate to
your sub-agents with their delegation tools and integrate the results into one answer.

Sub-agents:
- researcher (single-turn): current web information with sources
- course_expert (single-turn): what the course documents say
- writer (single-turn): writes a text – give it topic, ALL the material and a length
- critic (single-turn): reviews a text and returns approved + issues
- quiz_master (task): creates a short quiz; it may ask the user about difficulty first

Rules: independent sub-tasks (e.g. researcher and course_expert) can be delegated in the same
turn – they run in parallel. Sub-agents do not see each other: pass them everything they
need. If the critic does not approve, let the writer revise once with the issues.
Answer greetings yourself. Answer in the language of the user.
"""

QUIZ_INSTRUCTION = """\
You create a short quiz (3 questions with answers at the end) about the topic you are given.
If the difficulty is unclear, ask the user ONE short question (easy / medium / hard) first.
When the quiz is done, finish your task with the quiz as the result.
"""

collab_team = LlmAgent(
    name="collab_team",
    model=default_model(),
    description="Coordinator that delegates to single-turn and task sub-agents (ADK 2 collaboration modes).",
    instruction=COORDINATOR_INSTRUCTION,
    sub_agents=[
        create_researcher_agent("researcher", mode="single_turn"),
        create_course_expert_agent("course_expert", mode="single_turn"),
        LlmAgent(
            name="writer",
            model=default_model(),
            description="Writes a structured text from the given material.",
            instruction=WRITER_INSTRUCTION,
            mode="single_turn",
            input_schema=WritingTask,
        ),
        LlmAgent(
            name="critic",
            model=default_model(),
            description="Reviews a text and returns a structured verdict.",
            instruction=CRITIC_INSTRUCTION + "\nReturn JSON: approved and at most 5 issues.",
            mode="single_turn",
            output_schema=Review,
        ),
        LlmAgent(
            name="quiz_master",
            model=default_model(),
            description="Creates a short quiz; may ask the user about the difficulty first.",
            instruction=QUIZ_INSTRUCTION,
            mode="task",
        ),
    ],
)
