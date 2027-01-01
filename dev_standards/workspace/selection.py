"""Which standards a target gets: its config, plus what its files bring into play.

A repo's ``repo-standards.yaml`` selects standards through its base and modules, and
its tracked files select more through each standard's trigger. ``standards.exclude``
drops a standard whatever selected it.
"""

import logging
from collections.abc import Collection
from pathlib import Path

from dev_standards.standards.library import load_library
from dev_standards.standards.models import Standard, StandardsError
from dev_standards.standards.render import select_standards
from dev_standards.standards.triggers import Match, match_repo

from .models import RepoTarget, Workspace

logger = logging.getLogger(__name__)


def repo_matches(ws: Workspace | RepoTarget, root: Path, library: Path) -> list[Match]:
    """The standards the repo's tracked files bring into play.

    A workspace has no files of its own, and a repo is rendered once before it is a
    git repo, so neither always has matches. A broken library raises: without the
    matches we would delete standards that the repo needs.
    """
    if not ws.is_repo:
        return []
    if not (root / ".git").exists():
        logger.debug(f"{root} is not a git repo yet; its files match nothing")
        return []
    return match_repo(load_library(library), root)


def chosen_standards(
    ws: Workspace | RepoTarget,
    root: Path,
    library: Path,
    agents: Collection[str] | None,
) -> list[Standard]:
    """What the config selects, plus the file matches, minus the exclusions.

    ``library`` is the ``standards/`` folder. The result follows the order of
    ``load_library``. An excluded id that is no standard of the library is an error.
    """
    standards = load_library(library)
    config = select_standards(
        library,
        scope=ws.scope,
        base=ws.standards.base,
        modules=ws.standards.modules,
        agents=agents,
    )
    matches = repo_matches(ws, root, library)
    excluded = {e.standard for e in ws.standards.exclude}
    unknown = sorted(excluded - {s.meta.id for s in standards})
    if unknown:
        raise StandardsError(
            f"standards.exclude names {', '.join(unknown)}: "
            "no such standard in the library"
        )
    wanted = ({s.meta.id for s in config} | {m.standard_id for m in matches}) - excluded
    return [s for s in standards if s.meta.id in wanted]


def file_reasons(
    ws: Workspace | RepoTarget, root: Path, library: Path
) -> dict[str, str]:
    """Output path -> why, for each standard that only the repo's files bring in."""
    config = {
        s.meta.id
        for s in select_standards(
            library,
            scope=ws.scope,
            base=ws.standards.base,
            modules=ws.standards.modules,
            agents=ws.agents.enabled,
        )
    }
    paths = {s.meta.id: s.output_path for s in load_library(library)}
    return {
        paths[m.standard_id]: f"{m.reason} matches {m.file}" if m.file else m.reason
        for m in repo_matches(ws, root, library)
        if m.standard_id not in config
    }
