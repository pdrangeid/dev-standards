"""Pydantic model for the YAML frontmatter of a canonical standard."""

import re
from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

BASE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
DEFAULT_BASE = "python"


class StandardsError(Exception):
    """Any user-facing problem with the standards library."""


class Classification(StrEnum):
    """How binding a standard is."""

    mandatory = "mandatory"
    recommended = "recommended"
    optional = "optional"
    agent_specific = "agent-specific"

    @property
    def label(self) -> str:
        """Display form, e.g. ``Agent-specific``."""
        return self.value.capitalize()


class LoadMode(StrEnum):
    """Whether a standard is compiled into AGENTS.md or read on demand."""

    bootstrap = "bootstrap"
    on_demand = "on-demand"


class Scope(StrEnum):
    """What kind of consumer a standard applies to."""

    code = "code"
    workspace = "workspace"


class Section(StrEnum):
    """The AGENTS.md section a bootstrap standard is rendered into."""

    context_loading = "context-loading"
    principles = "principles"
    session_protocol = "session-protocol"


class Trigger(BaseModel):
    """Which files bring a standard into play. Unknown keys are rejected."""

    model_config = ConfigDict(extra="forbid")

    paths: list[str] = []
    imports: list[str] = []
    shebangs: list[str] = []
    dependencies: list[str] = []

    @model_validator(mode="after")
    def _has_entries(self) -> "Trigger":
        entries = [*self.paths, *self.imports, *self.shebangs, *self.dependencies]
        if not entries:
            raise ValueError(
                "at least one of paths, imports, shebangs, dependencies is needed"
            )
        for entry in entries:
            if not entry.strip():
                raise ValueError("entries must not be empty")
        return self


class StandardMeta(BaseModel):
    """Validated frontmatter. Unknown keys are rejected."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^std-[a-z0-9]+(-[a-z0-9]+)*$")
    title: str = Field(min_length=1)
    classification: Classification
    applies_to: list[Scope] = Field(min_length=1)
    load_mode: LoadMode
    summary: str = Field(min_length=1)
    order: int = Field(ge=0)
    # Selection: a standard with neither key goes to every consumer in `applies_to`.
    base: str | None = None
    module: str | None = None
    section: Section | None = None  # bootstrap only
    read_when: str | None = None  # on-demand only: completes "Read before ..."
    trigger: Trigger | Literal["always", "manual"] | None = None

    @field_validator("summary", "read_when")
    @classmethod
    def _one_table_cell(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if "\n" in v or "|" in v:
            raise ValueError("must be a single line without '|'")
        return v

    @field_validator("base", "module")
    @classmethod
    def _valid_name(cls, v: str | None) -> str | None:
        if v is not None and not BASE_NAME_RE.match(v):
            raise ValueError(f"invalid name {v!r}")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> "StandardMeta":
        if self.base and self.module:
            raise ValueError("set at most one of base and module")
        if self.load_mode is LoadMode.bootstrap:
            if self.section is None:
                raise ValueError("a bootstrap standard needs a section")
            if self.read_when is not None:
                raise ValueError("read_when is only for on-demand standards")
            if self.classification is not Classification.mandatory:
                raise ValueError("only mandatory standards may be bootstrap")
        else:
            if self.read_when is None:
                raise ValueError("an on-demand standard needs read_when")
            if self.section is not None:
                raise ValueError("section is only for bootstrap standards")
        return self


@dataclass(frozen=True)
class Standard:
    """A loaded standard: its metadata, Markdown body and source file."""

    meta: StandardMeta
    body: str
    path: Path

    @property
    def output_path(self) -> str:
        """Where an on-demand standard is rendered in a consumer."""
        return f"docs/standards/{self.path.name}"

    @property
    def agent(self) -> str | None:
        """The runtime an agent-specific standard is for (its file name), else None."""
        if self.meta.classification is not Classification.agent_specific:
            return None
        return self.path.stem

    def selected(
        self,
        scope: str,
        base: str,
        modules: list[str],
        agents: Collection[str] | None = None,
    ) -> bool:
        """True if a consumer with this scope, base, modules and agents gets it.

        ``agents`` of None means every runtime.
        """
        return (
            (self.agent is None or agents is None or self.agent in agents)
            and scope in self.meta.applies_to
            and self.meta.base in (None, base)
            and (self.meta.module is None or self.meta.module in modules)
        )
