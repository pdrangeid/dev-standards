"""Conformance report models.

They are plain data with stable ids, so a later ingestion can map ``Workspace``,
``AgentAdapter``, ``Repository``, ``Standard`` and ``ValidationResult`` nodes from the
JSON without a schema change.
"""

from collections.abc import Iterable
from enum import StrEnum
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, computed_field, field_validator


class CheckStatus(StrEnum):
    """Outcome of one check."""

    PASS = "PASS"
    WARN = "WARN"  # partial configuration, or a limit of the runtime
    FAIL = "FAIL"  # required configuration is missing or invalid
    UNKNOWN = "UNKNOWN"  # nothing here can establish whether it holds


class ConformanceLevel(StrEnum):
    """Outcome of a whole report."""

    CONFORMANT = "CONFORMANT"
    PARTIALLY_CONFORMANT = "PARTIALLY CONFORMANT"
    NON_CONFORMANT = "NON-CONFORMANT"


class CheckResult(BaseModel):
    """One check. ``check_id`` is unique within a report and stable across runs."""

    check_id: str = Field(min_length=1)
    standard_id: str | None = None
    capability: str | None = None
    status: CheckStatus
    message: str = Field(min_length=1)
    evidence: str | None = None  # where the result comes from; never a secret


def rollup(statuses: Iterable[CheckStatus]) -> ConformanceLevel:
    """Any FAIL is non-conformant; any WARN or UNKNOWN is partial."""
    found = set(statuses)
    if CheckStatus.FAIL in found:
        return ConformanceLevel.NON_CONFORMANT
    if found - {CheckStatus.PASS}:
        return ConformanceLevel.PARTIALLY_CONFORMANT
    return ConformanceLevel.CONFORMANT


class EnvironmentReport(BaseModel):
    """Every check of one workspace or single repo for one agent."""

    workspace: str  # the name of the validated folder, also for a single repo
    kind: Literal["workspace", "repo"] = "workspace"
    repositories: list[str] = Field(default_factory=list)
    agent: str
    adapter_version: str  # the runtime version the adapter was checked against
    runtime_version: str | None = None  # the version installed here, if known
    declared: bool
    timestamp: AwareDatetime
    checks: list[CheckResult] = Field(min_length=1)

    @field_validator("checks")
    @classmethod
    def _unique_ids(cls, v: list[CheckResult]) -> list[CheckResult]:
        ids = [c.check_id for c in v]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"duplicate check ids: {dupes}")
        return v

    @computed_field
    @property
    def overall(self) -> ConformanceLevel:
        """Derived from the checks, so the two can never disagree."""
        return rollup(c.status for c in self.checks)

    def count(self, status: CheckStatus) -> int:
        """Number of checks with this status."""
        return sum(c.status is status for c in self.checks)


class ConformanceReport(BaseModel):
    """What ``validate --format json`` emits: one entry per validated agent."""

    schema_version: int = Field(default=1, ge=1, le=1)
    reports: list[EnvironmentReport] = Field(min_length=1)
