"""Study Team – Level 2: dynamic routing (coordinator / dispatcher).

The coordinator (an LlmAgent with sub_agents) decides at runtime which member handles a
request and transfers control to it (transfer_to_agent). Members can only transfer back to
the coordinator, not to each other (hub-and-spoke) – that is the difference to Level 5.
"""

from google.adk.agents import LlmAgent
from google.adk.tools import preload_memory

from app.agent_repo.course_expert_agent import create_course_expert_agent
from app.agent_repo.fact_checker_agent import create_fact_checker_agent
from app.agent_repo.models import default_model
from app.agent_repo.report_agent import create_report_pipeline
from app.agent_repo.researcher_agent import create_researcher_agent
from app.agent_repo.study_team.prompt import COORDINATOR_INSTRUCTION, MEMBER_EXTRA
from app.agent_repo.summarizer_agent import create_summarizer_agent
from app.agent_repo.tutor_agent import create_tutor_agent

_member = dict(extra_instruction=MEMBER_EXTRA, disallow_transfer_to_peers=True)

study_team = LlmAgent(
    name="study_team",
    model=default_model(),
    description="Coordinator that routes each request to the best study assistant.",
    instruction=COORDINATOR_INSTRUCTION,
    # Members you talk to read the shared memory; the fact checker (external A2A) and the
    # report pipeline (workflow) do not.
    tools=[preload_memory],
    sub_agents=[
        create_summarizer_agent("summarizer", extra_tools=[preload_memory], **_member),
        create_researcher_agent("researcher", extra_tools=[preload_memory], **_member),
        create_course_expert_agent("course_expert", extra_tools=[preload_memory], **_member),
        create_tutor_agent("tutor", **_member),
        create_fact_checker_agent("fact_checker", **_member),
        create_report_pipeline("report_writer"),
    ],
)
