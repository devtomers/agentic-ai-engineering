"""A2A server for the Summary Critic.

    uvicorn main:app --host 0.0.0.0 --port 7860

Serves the agent card at /.well-known/agent-card.json and the A2A JSON-RPC endpoint at /.
PUBLIC_URL must be the address clients use (e.g. https://<user>-summary-critic.hf.space).
"""

import os

from a2a.types import AgentCapabilities, AgentCard, AgentProvider, AgentSkill
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from starlette.responses import JSONResponse
from starlette.routing import Route

from agent import root_agent

PORT = int(os.getenv("PORT", "7860"))
PUBLIC_URL = os.getenv("PUBLIC_URL", f"http://localhost:{PORT}").rstrip("/")

card = AgentCard(
    name="Summary Critic",
    description=(
        "Independent evaluator for summaries. Send a SUMMARY and the SOURCE it was written "
        "from; get back a JSON evaluation: verdict, overall score (1-10), scores for coverage, "
        "faithfulness, conciseness and clarity (1-5), strengths, issues and unsupported claims."
    ),
    url=PUBLIC_URL + "/",
    version="1.0.0",
    protocol_version="0.3.0",
    preferred_transport="JSONRPC",
    provider=AgentProvider(organization="FHNW Agentic AI Engineering (course project)", url=PUBLIC_URL),
    capabilities=AgentCapabilities(streaming=False, push_notifications=False),
    default_input_modes=["text/plain"],
    default_output_modes=["application/json", "text/plain"],
    skills=[
        AgentSkill(
            id="evaluate_summary",
            name="Evaluate a summary",
            description=(
                "Judges a summary against its source text. Message format: 'SUMMARY:\\n<summary>"
                "\\n\\nSOURCE:\\n<source text>'. Returns the Evaluation JSON."
            ),
            tags=["evaluation", "summary", "faithfulness", "llm-as-a-judge"],
            examples=["SUMMARY:\nA2A lets agents talk.\n\nSOURCE:\nThe Agent2Agent protocol ..."],
            input_modes=["text/plain"],
            output_modes=["application/json"],
        )
    ],
)

app = to_a2a(root_agent, agent_card=card, port=PORT)


async def health(_request):
    return JSONResponse({"status": "ok", "agent": card.name, "card": PUBLIC_URL + "/.well-known/agent-card.json"})


app.router.routes.append(Route("/health", health))
