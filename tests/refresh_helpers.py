"""A small world for the refresh tests: targets, bare remotes and a managed list.

Remotes are local bare repos, so no test ever talks to a real host.
"""

import shutil
import subprocess
from pathlib import Path

import yaml
from typer.testing import CliRunner

from dev_standards.main import app
from dev_standards.standards.library import default_root

# Feeds one detailed file only, so a change to it makes exactly that file stale.
SOURCE = "canonical/detailed/python-cli.md"
OUTPUT = "docs/standards/python-cli.md"


def git(root: Path, *args: str) -> str:
    """Run git in ``root`` and return its output."""
    done = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def snapshot(root: Path) -> dict[str, tuple[int, bytes]]:
    """Every file below ``root``, ``.git`` included, with its mtime and content."""
    return {
        p.relative_to(root).as_posix(): (p.stat().st_mtime_ns, p.read_bytes())
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


class World:
    """dev-standards, some targets and their remotes, all below one folder."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.standards = tmp / "src" / "dev-standards"
        self.library = self.standards / "standards"
        shutil.copytree(default_root(), self.library)
        self.managed = tmp / "hub" / "managed.yaml"
        self.managed.parent.mkdir()
        self._start(self.standards, "develop", remote=True)

    def remote(self, root: Path) -> Path:
        """The bare repo that is ``origin`` of ``root``."""
        return self.tmp / "remotes" / f"{root.name}.git"

    def _start(self, root: Path, branch: str, *, remote: bool) -> None:
        git(root, "init", "-q", "-b", branch)
        self.commit(root)
        if remote:
            bare = self.remote(root)
            bare.mkdir(parents=True)
            git(bare, "init", "-q", "--bare", "-b", branch)
            git(root, "remote", "add", "origin", str(bare))
            git(root, "push", "-q", "-u", "origin", branch)

    def generate(self, root: Path) -> None:
        """Run ``dev-standards generate`` on ``root`` with this world's standards."""
        args = ["generate", str(root), "--standards-dir", str(self.library)]
        result = CliRunner().invoke(app, args)
        assert result.exit_code == 0, result.output

    def commit(self, root: Path, message: str = "change") -> None:
        """Commit everything in ``root``."""
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", message)

    def repo(self, name: str, **config: object) -> Path:
        """A generated repo on develop, clean and level with its origin."""
        root = self.tmp / "develop" / name
        root.mkdir(parents=True)
        data = {"name": name, "description": "Does things.", **config}
        (root / "repo-standards.yaml").write_text(yaml.safe_dump(data))
        self.generate(root)
        self._start(root, "develop", remote=True)
        return root

    def workspace(self, name: str, branch: str = "develop", **config: object) -> Path:
        """A generated workspace with no remote."""
        root = self.tmp / "workspaces" / name
        root.mkdir(parents=True)
        (self.tmp / "develop" / "sibling").mkdir(parents=True, exist_ok=True)
        data = {
            "name": name,
            "description": "A workspace.",
            "repos_root": str(self.tmp / "develop"),
            "repos": [{"name": "sibling", "role": "A sibling"}],
            **config,
        }
        (root / "workspace.yaml").write_text(yaml.safe_dump(data))
        self.generate(root)
        self._start(root, branch, remote=False)
        return root

    def change_standard(self, rel: str = SOURCE) -> None:
        """Change one canonical standard, and commit and push it."""
        path = self.library / rel
        path.write_text(path.read_text() + "\nOne more rule.\n")
        self.commit(self.standards, "one more rule")
        git(self.standards, "push", "-q")

    def register(self, *targets: object) -> Path:
        """Write the managed list; a target is a path or a whole entry."""
        entries = [t if isinstance(t, dict) else {"path": str(t)} for t in targets]
        data = {"schema_version": 1, "targets": entries}
        self.managed.write_text(yaml.safe_dump(data))
        return self.managed
