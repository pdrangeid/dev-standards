"""Capability registry: what a workspace can require and what each runtime supports.

Vendor facts live in the adapter modules, pinned to the version they were checked
against. ``workspace.yaml`` holds only requirements.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

AgentName = Literal["claude", "agy", "copilot"]


class CapabilityName(StrEnum):
    """A capability a workspace can mark as required."""

    instruction_files = "instruction_files"
    skills = "skills"
    lifecycle_hooks = "lifecycle_hooks"
    mcp = "mcp"
    permission_enforcement = "permission_enforcement"
    session_protocol = "session_protocol"


class CapabilitySupport(StrEnum):
    """How a runtime provides a capability."""

    NATIVE = "native"  # the runtime itself loads or enforces it
    EMULATED = "emulated"  # works only through instructions or a wrapper we generate
    UNSUPPORTED = "unsupported"


class AdapterSpec(BaseModel):
    """One runtime's capabilities, pinned to the version they were checked against."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: AgentName
    tested_version: str = Field(min_length=1)
    # `run`: observed on that version. `docs`: read in the vendor's documentation only.
    evidence: Literal["run", "docs"]
    capabilities: dict[CapabilityName, CapabilitySupport]
    notes: dict[CapabilityName, str] = Field(default_factory=dict)
    # Set by the runtime in the shells it starts. Only a marker seen on a real run.
    env_marker: str | None = None
    version_command: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _complete(self) -> "AdapterSpec":
        missing = [c.value for c in CapabilityName if c not in self.capabilities]
        if missing:
            raise ValueError(f"adapter {self.name} does not declare {missing}")
        unexplained = [
            c.value
            for c, support in self.capabilities.items()
            if support is not CapabilitySupport.NATIVE and c not in self.notes
        ]
        if unexplained:
            raise ValueError(f"adapter {self.name} needs a note for {unexplained}")
        return self


@dataclass(frozen=True)
class CapabilityGap:
    """A required capability that an enabled agent does not support natively."""

    agent: str
    capability: CapabilityName
    support: CapabilitySupport
    note: str


# --- Plan values other than plain text ---------------------------------------


@dataclass(frozen=True)
class Link:
    """A planned symlink; ``target`` is relative to the link's own directory."""

    target: str


class Script(str):
    """Planned text for a file that must be executable."""


class Remainder(str):
    """What stays of a shared file once an agent's own keys are taken out of it."""


Desired = str | Link | None  # None means the file must not exist
