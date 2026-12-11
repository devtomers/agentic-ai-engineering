"""Peer Team – Level 5: a self-organizing team.

There is no coordinator: an entry agent only picks the peer that starts. From then on the
peers decide themselves who continues (transfer_to_agent between peers) and coordinate via
a shared blackboard in session state (post_note / read_board).

Controlled by the user (team_controls.gate_peer_handoff on every peer):
handoff mode off / ask (approve each handoff) / auto, and a max number of handoffs.
"""

from google.adk.agents import LlmAgent

from app.agent_repo import team_controls as tc
from app.agent_repo.course_expert_agent import create_course_expert_agent
from app.agent_repo.fact_checker_agent import create_fact_checker_agent
from app.agent_repo.models import default_model
from app.agent_repo.peer_team.prompt import ENTRY_INSTRUCTION, PEER_PROTOCOL
from app.agent_repo.report_agent import create_critic_agent, create_writer_agent
from app.agent_repo.researcher_agent import create_researcher_agent
from app.agent_repo.summarizer_agent import create_summarizer_agent
from google.adk.tools import preload_memory

from app.agent_repo.tools import post_note, read_board
from app.agent_repo.tools.blackboard import reset_board_on_new_request

_peer = dict(
    extra_instruction=PEER_PROTOCOL,
    disallow_transfer_to_parent=True,   # peers talk to peers, not back to the entry agent
    disallow_transfer_to_peers=False,
    before_tool_callback=tc.gate_peer_handoff,
    before_agent_callback=reset_board_on_new_request,
)

peer_team = LlmAgent(
    name="peer_team",
    model=default_model(),
    description="Self-organizing team: peers decide among themselves who continues.",
    instruction=ENTRY_INSTRUCTION,
    before_agent_callback=reset_board_on_new_request,
    # Every peer may give you the final answer, so they read the shared memory – except the
    # fact checker, which sends text to an external agent (KARP).
    tools=[preload_memory],
    sub_agents=[
        create_researcher_agent("researcher", extra_tools=[post_note, read_board, preload_memory], **_peer),
        create_course_expert_agent("course_expert", extra_tools=[post_note, read_board, preload_memory], **_peer),
        create_summarizer_agent("summarizer", extra_tools=[post_note, read_board, preload_memory], **_peer),
        create_writer_agent("writer", tools=[post_note, read_board, preload_memory], **_peer),
        create_critic_agent("critic", tools=[post_note, read_board, preload_memory], **_peer),
        create_fact_checker_agent("fact_checker", extra_tools=[post_note, read_board], **_peer),
    ],
)
