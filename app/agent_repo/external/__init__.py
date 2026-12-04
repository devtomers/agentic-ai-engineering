"""External agents, reached over the A2A protocol (Agent2Agent).

- KARP (SoulDriver): a public agent of another organisation
- Summary Critic: the project's own agent, served as a separate A2A service
"""

from .karp import KARP_META, KARP_SKILLS, ask_karp
from .summary_critic import CRITIC_META, ask_summary_critic

# id -> {label, provider, card_url, tool, note}; used by the UI, the presenter and the topology
EXTERNAL_AGENTS: dict[str, dict] = {**KARP_META, **CRITIC_META}

__all__ = ["EXTERNAL_AGENTS", "KARP_SKILLS", "ask_karp", "ask_summary_critic"]
