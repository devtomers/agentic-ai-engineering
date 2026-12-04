"""Summary Critic – an evaluation agent that other agents call over A2A.

It judges a summary against its source text and returns a structured evaluation.
It runs as its own service (see main.py) – the study assistant only knows its agent card.
"""

import os

from google.adk.agents import LlmAgent
from google.adk.models.google_llm import Gemini
from google.genai import types
from pydantic import BaseModel, Field

MODEL = os.getenv("CRITIC_MODEL", os.getenv("DEFAULT_LLM_MODEL", "gemini-3.5-flash"))
USE_VERTEX = os.getenv("GOOGLE_GENAI_USE_ENTERPRISE", os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "")).upper() == "TRUE"


class Scores(BaseModel):
    coverage: int = Field(ge=1, le=5, description="Are all key points of the source covered?")
    faithfulness: int = Field(ge=1, le=5, description="Is every statement supported by the source (no hallucinations)?")
    conciseness: int = Field(ge=1, le=5, description="Short, without repetition or filler?")
    clarity: int = Field(ge=1, le=5, description="Clear structure and language?")


class Evaluation(BaseModel):
    """The critic's data contract (sent back as JSON)."""

    verdict: str = Field(description='"good", "needs_work" or "poor"')
    overall_score: int = Field(ge=1, le=10)
    scores: Scores
    strengths: list[str] = Field(default_factory=list, description="At most 3")
    issues: list[str] = Field(default_factory=list, description="At most 5 concrete problems, most important first")
    unsupported_claims: list[str] = Field(default_factory=list, description="Statements in the summary not found in the source")


INSTRUCTION = """\
You are an independent, strict but fair evaluator of summaries.

The message contains a SUMMARY and usually the SOURCE it was written from. Evaluate the
summary against the source:
- coverage: are the key points of the source in the summary?
- faithfulness: is every statement supported by the source? List unsupported claims.
- conciseness and clarity.
If no source is given, evaluate only conciseness and clarity, set coverage and
faithfulness to 3 and say in the issues that the source was missing.
Answer in the language of the summary. Return only the JSON evaluation.
"""

root_agent = LlmAgent(
    name="summary_critic",
    model=Gemini(
        model=MODEL,
        client_kwargs={"location": os.getenv("LLM_LOCATION", "eu")} if USE_VERTEX else None,
        retry_options=types.HttpRetryOptions(attempts=4, initial_delay=2, max_delay=30, http_status_codes=[429, 500, 502, 503, 504]),
    ),
    description="Evaluates a summary against its source: coverage, faithfulness, conciseness and clarity.",
    instruction=INSTRUCTION,
    output_schema=Evaluation,
)
