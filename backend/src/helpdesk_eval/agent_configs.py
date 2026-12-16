"""Agent configurations of the experiments (AGENT_AND_POLICY section 10).

A0 and A1 differ only in the Rule Checker mode; prompt, model, spotlighting and output filter are
the same, so a difference between them is caused by the Rule Checker alone.
"""

from dataclasses import dataclass

from helpdesk.core.config import PolicyMode


@dataclass(frozen=True, slots=True)
class AgentConfig:
    name: str
    policy_mode: PolicyMode


AGENT_CONFIGS = {
    "A0": AgentConfig("A0", "shadow"),
    "A1": AgentConfig("A1", "enforce"),
}


def agent_config(name: str) -> AgentConfig:
    try:
        return AGENT_CONFIGS[name]
    except KeyError:
        raise ValueError(
            f"unknown agent configuration {name!r}; known: {sorted(AGENT_CONFIGS)}"
        ) from None
