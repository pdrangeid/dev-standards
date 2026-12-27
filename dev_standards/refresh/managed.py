"""The managed list: which folders ``refresh`` checks, machine-local, never committed.

``managed.yaml`` names one or more target folders, each optionally disabled::

    schema_version: 1
    targets:
      - {path: ~/develop/lifeos-core}
      - {path: ~/workspaces/llm-infra, enabled: false}
"""

import logging
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from dev_standards.registry.hub import resolve_hub

logger = logging.getLogger(__name__)

MANAGED_NAME = "managed.yaml"


class ManagedError(Exception):
    """The managed list is missing, unreadable or invalid."""


class ManagedTarget(BaseModel):
    """One folder in the managed list."""

    model_config = ConfigDict(extra="forbid")

    path: Path
    enabled: bool = True


class ManagedList(BaseModel):
    """The whole managed list."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    targets: list[ManagedTarget] = Field(min_length=1)


def load_managed(path: Path) -> ManagedList:
    """Read and validate the managed list at ``path``; problems are ManagedError."""
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text())
    except (OSError, UnicodeDecodeError) as e:
        raise ManagedError(f"Cannot read managed list {path}: {e}") from e
    except yaml.YAMLError as e:
        raise ManagedError(f"Invalid YAML in {path}: {e}") from e
    if not isinstance(raw, dict):
        raise ManagedError(f"{path} must contain a YAML mapping at the top level")
    try:
        managed = ManagedList.model_validate(raw)
    except ValidationError as e:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or 'managed list'}: {err['msg']}"
            for err in e.errors()
        )
        raise ManagedError(f"Invalid managed list {path}: {problems}") from e
    seen: set[Path] = set()
    for target in managed.targets:
        try:
            expanded = target.path.expanduser()
        except RuntimeError as e:  # ~name of a user that does not exist
            raise ManagedError(f"{path}: target path {target.path}: {e}") from e
        if not expanded.is_absolute():
            raise ManagedError(
                f"{path}: target path {target.path} is not absolute, even after "
                "expanding '~'"
            )
        resolved = expanded.resolve()
        if resolved in seen:
            raise ManagedError(f"{path}: duplicate target {resolved}")
        seen.add(resolved)
        target.path = resolved
    return managed


def managed_path(override: Path | None) -> Path:
    """The managed list: the override, else ``managed.yaml`` in the registry hub."""
    if override is not None:
        return Path(override).expanduser()
    return resolve_hub() / MANAGED_NAME
