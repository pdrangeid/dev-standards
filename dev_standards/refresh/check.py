"""One read-only outcome per managed target, shared by ``refresh check`` and ``run``.

Each target gets an outcome and a reason; checking writes nothing. The dev-standards
checkout that holds the standards goes last, because a later command commits to
it, which would move the standards under the other targets.
"""

import logging
from pathlib import Path

from dev_standards.adapters import ADAPTERS
from dev_standards.adapters.models import Desired
from dev_standards.standards.render import FAIL_BYTES, size_status
from dev_standards.workspace.generate import compile_target, kind
from dev_standards.workspace.manifest import Manifest, load_manifest
from dev_standards.workspace.models import RepoTarget, Workspace, load_target
from dev_standards.workspace.render import Drift, drift_of, owner

from .git_state import GitError, ineligible, revision, top_folder
from .managed import ManagedList, ManagedTarget
from .models import Change, Outcome, RefreshReport, TargetResult

logger = logging.getLogger(__name__)


def review_reason(
    drift: Drift, ws: Workspace | RepoTarget, old: Manifest | None
) -> str | None:
    """Why a refresh may not write this file, or None when it may."""
    if old is None:
        return "no manifest, so no recorded output to compare with"
    if old.version == 1:
        return "manifest version 1 has no output hashes"
    if drift.hand_edited is True:
        return "edited by hand since the last generate"
    if drift.hand_edited is None and not _preserves_user(drift.path, ws):
        return "no recorded hash for this file"
    return None


def _preserves_user(rel: str, ws: Workspace | RepoTarget) -> bool:
    """True when a render keeps the user's own part of ``rel``."""
    if rel == ".gitignore":
        return True
    adapter = owner(rel)
    return adapter is not None and ADAPTERS[adapter].merges(rel, ws)


def checkout_state(library: Path) -> tuple[Path | None, str | None]:
    """The dev-standards checkout and why a refresh may not use it, or None."""
    checkout = top_folder(library)
    if checkout is None:
        return None, "not in a git repository"
    try:
        return checkout, ineligible(checkout, is_repo=True)
    except GitError as e:
        return checkout, str(e)


def ordered_targets(managed: ManagedList, checkout: Path | None) -> list[ManagedTarget]:
    """The targets in the order both commands work them: the checkout last."""
    targets = list(managed.targets)
    if checkout is not None:
        targets.sort(key=lambda t: t.path == checkout)
    return targets


def check_targets(managed: ManagedList, library: Path) -> RefreshReport:
    """Check every target of the managed list against the standards; write nothing."""
    library = Path(library)
    checkout, problem = checkout_state(library)
    ordered = ordered_targets(managed, checkout)
    results = [check_target(target, library) for target in ordered]
    return RefreshReport(
        action="check",
        standards_revision=revision(checkout) if checkout else None,
        standards_problem=problem,
        results=results,
    )


def check_target(target: ManagedTarget, library: Path) -> TargetResult:
    """One target's outcome; never raises, so one bad target cannot stop the run."""
    return assess_target(target, library)[0]


def assess_target(
    target: ManagedTarget, library: Path
) -> tuple[TargetResult, dict[str, Desired] | None]:
    """One target's outcome and the plan behind it; never raises."""
    path = target.path
    if not target.enabled:
        return (
            TargetResult(
                path=str(path),
                name=path.name,
                outcome=Outcome.SKIPPED,
                reason="disabled in the managed list",
                enabled=False,
            ),
            None,
        )
    if not path.exists():
        return (
            TargetResult(
                path=str(path),
                name=path.name,
                outcome=Outcome.SKIPPED,
                reason="folder not found",
            ),
            None,
        )
    try:
        ws = load_target(path)
    except Exception as e:
        return _failed(path, path.name, e), None
    try:
        return _inspect(path, ws, library)
    except Exception as e:
        return _failed(path, ws.name, e), None


def _inspect(
    path: Path, ws: Workspace | RepoTarget, library: Path
) -> tuple[TargetResult, dict[str, Desired] | None]:
    """Eligibility, plan, size and drift for one loaded target."""
    reason = ineligible(path, is_repo=ws.is_repo)
    if reason:
        return (
            TargetResult(
                path=str(path),
                name=ws.name,
                kind=kind(ws),
                outcome=Outcome.SKIPPED,
                reason=reason,
            ),
            None,
        )
    _, root, _, plan = compile_target(path, None, library)
    size, status = size_status(str(plan["AGENTS.md"]))
    if status == "fail":
        return (
            TargetResult(
                path=str(path),
                name=ws.name,
                kind=kind(ws),
                outcome=Outcome.FAILED,
                reason=(
                    f"AGENTS.md is {size:,} bytes (limit {FAIL_BYTES:,}); move "
                    "hand-written text to docs/ and link to it"
                ),
            ),
            None,
        )
    drift = drift_of(ws, root, library, plan)
    changes: list[Change] = []
    reviews: list[str] = []
    old = load_manifest(root)
    for d in drift:
        review = review_reason(d, ws, old)
        changes.append(
            Change(
                path=d.path,
                kind=d.kind,
                cause=d.cause,
                hand_edited=d.hand_edited,
                review=review,
            )
        )
        if review:
            reviews.append(f"{d.path}: {review}")
    if not drift:
        outcome, reason = Outcome.CURRENT, ""
    elif old is None or old.version == 1:
        # The reason is the same for every file, so say it once.
        outcome = Outcome.REVIEW_REQUIRED
        reason = f"{changes[0].review} ({len(changes)} file(s) differ)"
    elif reviews:
        outcome, reason = Outcome.REVIEW_REQUIRED, "; ".join(reviews)
    else:
        outcome, reason = Outcome.STALE, f"{len(drift)} file(s) to refresh"
    return (
        TargetResult(
            path=str(path),
            name=ws.name,
            kind=kind(ws),
            outcome=outcome,
            reason=reason,
            changes=changes,
        ),
        plan,
    )


def _failed(path: Path, name: str, e: Exception) -> TargetResult:
    """A FAILED result for one target; an empty exception text becomes its type."""
    return TargetResult(
        path=str(path),
        name=name,
        outcome=Outcome.FAILED,
        reason=str(e) or type(e).__name__,
    )
