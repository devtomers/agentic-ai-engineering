"""Fact-Checker – a local agent that consults the external agent KARP over A2A."""

from google.adk.agents import LlmAgent

from app.agent_repo.external import ask_karp
from app.agent_repo.fact_checker_agent.prompt import FACT_CHECKER_INSTRUCTION
from app.agent_repo.models import default_model

DESCRIPTION = (
    "Checks facts with KARP, an external agent (A2A): GPT, Gemini, Grok and Claude "
    "each search the web and judge a claim. Use it to verify concrete factual claims "
    "(numbers, dates, names, records) before they go into a final answer."
)


def create_fact_checker_agent(
    name: str = "fact_checker_agent", *, extra_instruction: str = "", extra_tools=(), **kwargs
) -> LlmAgent:
    """Create a fact-checker agent (one instance per parent)."""
    return LlmAgent(
        name=name,
        model=default_model(),
        description=DESCRIPTION,
        instruction=FACT_CHECKER_INSTRUCTION + extra_instruction,
        tools=[ask_karp, *extra_tools],
        **kwargs,
    )


fact_checker_agent = create_fact_checker_agent()
