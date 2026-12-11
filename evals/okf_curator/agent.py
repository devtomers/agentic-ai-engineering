"""Knowledge curator, as an agent for the evaluation of its decisions.

The app runs the curator as a plugin with one Gemini call (app/context/okf/okf_curator.py).
Here the same rules (`CURATOR_RULES`), the same input (`build_input`) and the same JSON
schema (`CuratorDecision`) run as an LlmAgent, so `adk eval` / the 🧪 Evals page can check
what it decides: nothing (small talk, personal facts, one-off work, known), a new concept
or an update.
"""

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from google.adk.agents import LlmAgent  # noqa: E402
from google.genai import types  # noqa: E402

from app import config  # noqa: E402
from app.agent_repo.models import default_model  # noqa: E402
from app.context.okf.okf_curator import CURATOR_RULES, CuratorDecision  # noqa: E402

root_agent = LlmAgent(
    name="knowledge_curator",
    model=default_model(config.OKF_CURATOR_MODEL),
    description="Decides whether an answer holds lasting knowledge for the knowledge base (OKF).",
    instruction=CURATOR_RULES,
    output_schema=CuratorDecision,
    generate_content_config=types.GenerateContentConfig(temperature=0.2),
)
