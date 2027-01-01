"""Preview which standards a repo has and which its files bring into play."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from dev_standards.standards.library import load_library
from dev_standards.standards.models import StandardsError
from dev_standards.standards.render import select_standards
from dev_standards.standards.triggers import match_repo
from dev_standards.workspace.models import RepoTarget, load_target


class State(StrEnum):
    """What one standard's relation to a repo is."""

    has = "has"  # the repo has it, and its files match
    add = "add"  # its files match, and the repo does not have it
    unmatched = "unmatched"  # the repo has it, and no file matches
    manual = "manual"  # the repo has it, and its trigger is manual
    # The config excludes it, and the config or the files would select it.
    excluded = "excluded"


@dataclass(frozen=True)
class Row:
    """One standard's line in a repo's preview."""

    standard: str  # the standard's id
    state: State
    reason: str | None  # from the Match, None without one
    file: str | None  # from the Match


def preview_repo(library: Path, root: Path) -> list[Row]:
    """Rows for every standard on either side of ``root``, in library order."""
    target = load_target(root)
    if not isinstance(target, RepoTarget):
        raise StandardsError(
            f"{root} is a workspace, not a repo; the triggers preview is for "
            "single repos only"
        )
    chosen = {
        standard.meta.id
        for standard in select_standards(
            library,
            scope=target.scope,
            base=target.standards.base,
            modules=target.standards.modules,
            agents=target.agents.enabled,
        )
    }
    matches = {
        match.standard_id: match for match in match_repo(load_library(library), root)
    }
    excluded = {e.standard for e in target.standards.exclude}
    rows: list[Row] = []
    for standard in load_library(library):
        standard_id = standard.meta.id
        match = matches.get(standard_id)
        if standard_id in excluded:
            if match is not None:
                rows.append(Row(standard_id, State.excluded, match.reason, match.file))
            elif standard_id in chosen:
                rows.append(Row(standard_id, State.excluded, None, None))
            # Nothing would select it: no row.
        elif match is not None:
            state = State.has if standard_id in chosen else State.add
            rows.append(Row(standard_id, state, match.reason, match.file))
        elif standard_id in chosen:
            if standard.meta.trigger == "manual":
                rows.append(Row(standard_id, State.manual, None, None))
            else:
                rows.append(Row(standard_id, State.unmatched, None, None))
    return rows
