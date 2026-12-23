"""Agent adapters: one module per runtime, registered here.

To add a runtime, extend ``AgentName``, implement ``AgentAdapter`` and register it.
"""

from collections.abc import Iterable, Mapping

from .agy import AgyAdapter
from .base import AgentAdapter
from .claude import ClaudeAdapter
from .copilot import CopilotAdapter
from .models import CapabilityGap, CapabilityName, CapabilitySupport

ADAPTERS: dict[str, AgentAdapter] = {
    a.spec.name: a for a in (ClaudeAdapter(), AgyAdapter(), CopilotAdapter())
}


def capability_gaps(
    required: Mapping[CapabilityName, bool], agents: Iterable[str]
) -> list[CapabilityGap]:
    """Required capabilities that an agent emulates or lacks."""
    gaps = []
    for agent in agents:
        spec = ADAPTERS[agent].spec
        for capability in CapabilityName:
            support = spec.capabilities[capability]
            if required.get(capability) and support is not CapabilitySupport.NATIVE:
                note = spec.notes[capability]
                gaps.append(CapabilityGap(agent, capability, support, note))
    return gaps
