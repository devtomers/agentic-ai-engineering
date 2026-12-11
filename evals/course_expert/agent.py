"""Course Expert, loaded by `adk web evals` to run its evaluation set.

`adk web` treats every folder in `evals/` as one agent and reads its
`root_agent`; the eval sets (`*.evalset.json`) lie next to this file.
"""

import sys
from pathlib import Path

# `adk web` puts only evals/ on sys.path; the agent lives in the project's `app` package.
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.agent_repo.course_expert_agent import course_expert_agent  # noqa: E402

root_agent = course_expert_agent
