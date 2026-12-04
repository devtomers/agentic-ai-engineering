"""Summarize + Evaluate – a fixed workflow with an external evaluation step (A2A).

    SequentialAgent "summary_team"
      1. summarizer          – summarizes the pasted text / uploaded document (output_key "summary")
      2. summary_evaluator   – sends the summary and its source to the Summary Critic,
                               the project's own A2A agent, and explains the evaluation

This is the exercise from the lecture: "Implement an evaluation/critique agent for your
summarizer agent as external agent … add it as evaluation after the summarizer".
"""

from google.adk.agents import LlmAgent, SequentialAgent

from app.agent_repo.external import ask_summary_critic
from app.agent_repo.models import default_model
from app.agent_repo.summarizer_agent import create_summarizer_agent

EVALUATOR_INSTRUCTION = """\
You are the evaluation step after the summarizer. The summary is:

{summary?}

1. Call `ask_summary_critic` exactly once with
   - summary: the complete summary above,
   - source: the text it was written from – the user's pasted text or the content of the
     uploaded document in the conversation (an excerpt of up to ~6000 characters).
2. Present the evaluation of the external Summary Critic briefly: verdict and overall score,
   the four scores (coverage, faithfulness, conciseness, clarity), the most important issues
   and any unsupported claims. Say clearly that it comes from an external agent (A2A).
If there is no summary (e.g. the user only said hello), do not call the tool – just say
what this team does. If the tool is blocked, rejected or unreachable, say so and stop.
Answer in the language of the summary.
"""

summary_team = SequentialAgent(
    name="summary_team",
    description="Summarizes a text or document, then has the summary evaluated by the external Summary Critic (A2A).",
    sub_agents=[
        create_summarizer_agent("summarizer", output_key="summary"),
        LlmAgent(
            name="summary_evaluator",
            model=default_model(),
            description="Sends the summary to the external Summary Critic (A2A) and explains its evaluation.",
            instruction=EVALUATOR_INSTRUCTION,
            tools=[ask_summary_critic],
        ),
    ],
)
