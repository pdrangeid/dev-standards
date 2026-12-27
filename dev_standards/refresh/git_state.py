"""Read-only git queries for ``refresh check``: nothing here writes to a target.

Every command runs with ``--no-optional-locks`` and an environment without
``GIT_DIR`` / ``GIT_WORK_TREE`` / ``GIT_INDEX_FILE``, so even ``git status``
leaves the target's ``.git`` folder untouched, and git can never look at
another repository through inherited variables.
"""

import logging
import os
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

TIMEOUT = 60
_INHERITED = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")


class GitError(Exception):
    """A git command failed, timed out or could not run."""


def _environment() -> dict[str, str]:
    """A safe git environment: no inherited repo pointers, no prompts."""
    env = {k: v for k, v in os.environ.items() if k not in _INHERITED}
    env["GIT_TERMINAL_PROMPT"] = "0"
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")
    return env


def _run(root: Path, args: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
    """Run one git command in ``root``; a non-zero exit is the caller's to judge."""
    try:
        return subprocess.run(
            ["git", "--no-optional-locks", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            stdin=subprocess.DEVNULL,
            env=_environment(),
            check=False,
        )
    except subprocess.TimeoutExpired as e:
        raise GitError(
            f"git {' '.join(args)} timed out after {TIMEOUT}s in {root}"
        ) from e
    except OSError as e:
        raise GitError(f"Cannot run git in {root}: {e}") from e


def _git(root: Path, *args: str) -> str:
    """Run one git command; raise GitError with git's message on failure."""
    done = _run(root, args)
    if done.returncode != 0:
        message = (done.stderr or done.stdout).strip()
        raise GitError(f"git {' '.join(args)} failed in {root}: {message}")
    return done.stdout


def _ok(root: Path, *args: str) -> bool:
    """True when the git command exits 0."""
    return _run(root, args).returncode == 0


def top_folder(root: Path) -> Path | None:
    """The top folder of the git work tree containing ``root``, or None."""
    try:
        top = _git(root, "rev-parse", "--show-toplevel").strip()
    except GitError:
        return None
    return Path(top).resolve() if top else None


def revision(root: Path) -> str | None:
    """The full commit id of HEAD, or None outside git."""
    try:
        return _git(root, "rev-parse", "HEAD").strip()
    except GitError:
        return None


def ineligible(root: Path, *, is_repo: bool) -> str | None:
    """Why ``root`` must not be refreshed, or None when it is ready."""
    root = Path(root)
    if top_folder(root) != root.resolve():
        return "not the top folder of a git repository"
    expected = "develop" if is_repo else "develop or master"
    try:
        branch = _git(root, "symbolic-ref", "--short", "HEAD").strip()
    except GitError:
        branch = ""
    if not branch:
        return f"detached HEAD, not on {expected}"
    if branch not in (("develop",) if is_repo else ("develop", "master")):
        return f"on branch {branch}, not {expected}"
    status = _git(root, "status", "--porcelain").strip()
    if status:
        return f"{len(status.splitlines())} uncommitted change(s)"
    if not is_repo:
        return None  # a workspace is done here; its remote is never looked at
    return _remote_state(root)


def _remote_state(root: Path) -> str | None:
    """Why a repo is not level with origin/develop, or None. Never fetches."""
    try:
        _git(root, "remote", "get-url", "origin")
    except GitError:
        return "no remote named origin"
    out = _git(root, "ls-remote", "origin", "refs/heads/develop").strip()
    if not out:
        return "origin has no develop branch"
    sha = out.split()[0]
    if not _ok(root, "cat-file", "-e", f"{sha}^{{commit}}"):
        return "behind or diverged from origin/develop"
    head = _git(root, "rev-parse", "HEAD").strip()
    if head == sha:
        return None
    if _ok(root, "merge-base", "--is-ancestor", sha, "HEAD"):
        count = _git(root, "rev-list", "--count", f"{sha}..HEAD").strip()
        return f"{count} unpushed commit(s)"
    return "behind or diverged from origin/develop"
