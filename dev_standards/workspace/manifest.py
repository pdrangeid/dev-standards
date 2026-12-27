"""``.dev-standards-manifest.json``: which files are managed, what they came from,
and what the last generate wrote.

Committed, and free of machine-specific data: relative paths plus hashes of the
canonical sources and of the generated outputs. ``generate --check`` uses it to find
stale files, and to tell a changed source from a hand-edited output. It is a hint,
never an authority: a listed path is touched only if an adapter owns it.
"""

import hashlib
import logging
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .models import WorkspaceError

logger = logging.getLogger(__name__)

MANIFEST_NAME = ".dev-standards-manifest.json"


class Manifest(BaseModel):
    """The state recorded by the last generate."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(default=2, ge=1, le=2)
    sources: dict[str, str] = Field(default_factory=dict)  # source -> content hash
    files: dict[str, list[str]] = Field(default_factory=dict)  # path -> its sources
    outputs: dict[str, str] = Field(default_factory=dict)  # path -> output hash

    @field_validator("files", "outputs")
    @classmethod
    def _inside_workspace(cls, v: dict[str, object]) -> dict[str, object]:
        for rel in v:
            path = PurePosixPath(rel)
            if path.is_absolute() or ".." in path.parts or not path.parts:
                raise ValueError(f"path {rel!r} is outside the workspace")
        return v

    def dump(self) -> str:
        """Stable JSON, so an unchanged workspace produces no diff."""
        ordered = Manifest(
            version=2,
            sources=dict(sorted(self.sources.items())),
            files={k: self.files[k] for k in sorted(self.files)},
            outputs=dict(sorted(self.outputs.items())),
        )
        return ordered.model_dump_json(indent=2) + "\n"


def load_manifest(root: Path) -> Manifest | None:
    """The manifest in ``root``; None if the workspace has never been generated."""
    path = Path(root) / MANIFEST_NAME
    try:
        return Manifest.model_validate_json(path.read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValidationError) as e:
        raise WorkspaceError(
            f"{path} is not a valid manifest ({e}); restore it from git, or delete it "
            "and run generate"
        ) from e


def digest(text: str) -> str:
    """Short content hash; it identifies a change and is not a security control."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def changed_sources(rel: str, old: Manifest, new: Manifest) -> list[str]:
    """Sources of ``rel`` whose content differs between two manifests."""
    names = dict.fromkeys(old.files.get(rel, []) + new.files.get(rel, []))
    return [n for n in names if old.sources.get(n) != new.sources.get(n)]
