"""Pydantic models for the refresh report; a later command stores them as JSON."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Outcome(StrEnum):
    """What became of one target; ``UPDATED`` belongs to the writing command."""

    CURRENT = "CURRENT"
    STALE = "STALE"
    UPDATED = "UPDATED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    SKIPPED = "SKIPPED"
    FAILED = "FAILED"


class Change(BaseModel):
    """One file that differs from the plan."""

    path: str
    kind: str
    cause: str = ""
    hand_edited: bool | None = None
    review: str | None = None  # why this file needs a person


class TargetResult(BaseModel):
    """One target's outcome, reason and changes."""

    path: str
    name: str
    kind: Literal["repo", "workspace"] | None = None
    outcome: Outcome
    reason: str = ""
    enabled: bool = True
    changes: list[Change] = Field(default_factory=list)
    commit: str | None = None  # full id of the commit this refresh made
    pushed: bool = False


class RefreshReport(BaseModel):
    """The whole run: one result per target, plus the state of the standards."""

    action: str
    standards_revision: str | None
    standards_problem: str | None = None
    results: list[TargetResult] = Field(default_factory=list)

    def counts(self) -> dict[str, int]:
        """Every outcome as a lower-case key, zero included."""
        counts = {outcome.value.lower(): 0 for outcome in Outcome}
        for result in self.results:
            counts[result.outcome.value.lower()] += 1
        return counts

    @property
    def exit_code(self) -> int:
        """0 when every target is current, updated or disabled; else 1."""
        for result in self.results:
            if (
                result.outcome
                in (
                    Outcome.CURRENT,
                    Outcome.UPDATED,
                )
                or not result.enabled
            ):
                continue
            return 1
        return 0
