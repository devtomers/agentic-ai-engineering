"""Course Expert with a fixed test knowledge base – does it use what the knowledge base has?

The eval cases set the session state `okf_fixture: "okf_usage"`, so the OKF tools read
`evals/okf_usage/okf/` (two concepts) instead of the live, learned knowledge base.
"""

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.agent_repo.course_expert_agent import course_expert_agent  # noqa: E402

root_agent = course_expert_agent
