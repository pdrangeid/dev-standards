"""The machine-local store of the last ``refresh check`` and ``refresh run`` results.

``refresh-report.json`` sits next to the managed list that was used, never inside a
target. Every save merges the new report into the old store, keeps a broken file
aside as ``refresh-report.json.bad``, and writes atomically.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .models import Outcome, RefreshReport

logger = logging.getLogger(__name__)

STORE_NAME = "refresh-report.json"
BAD_SUFFIX = ".bad"


class StoreError(Exception):
    """The stored report is missing, unreadable, invalid or cannot be written."""


class StoredRun(BaseModel):
    """One finished command: when it ran and the report it produced."""

    model_config = ConfigDict(extra="forbid")

    started_at: datetime
    finished_at: datetime
    report: RefreshReport


class TargetHistory(BaseModel):
    """What one target's history remembers: when it was seen, last up to date."""

    model_config = ConfigDict(extra="forbid")

    last_seen: datetime
    last_current: datetime | None = None
    last_current_revision: str | None = None


class Store(BaseModel):
    """The whole stored file: the last check, the last run, and per-target history."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    last_check: StoredRun | None = None
    last_run: StoredRun | None = None
    targets: dict[str, TargetHistory] = Field(default_factory=dict)


def report_path(managed: Path) -> Path:
    """The store file of a managed list: ``refresh-report.json`` beside it."""
    return Path(managed).expanduser().parent / STORE_NAME


def load_store(path: Path) -> Store | None:
    """The store at ``path``, None when there is no file; problems are StoreError."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise StoreError(f"Cannot read refresh report {path}: {e}") from e
    try:
        return Store.model_validate(raw)
    except ValidationError as e:
        raise StoreError(f"Invalid refresh report {path}: {e}") from e


def save(
    path: Path, report: RefreshReport, started_at: datetime, finished_at: datetime
) -> Store:
    """Merge ``report`` into the store at ``path``; returns the new store."""
    path = Path(path)
    try:
        store = load_store(path)
    except StoreError as e:
        logger.warning(f"Refresh report {path} is unusable, starting over: {e}")
        store = _keep_bad(path)
    if store is None:
        store = Store()
    run = StoredRun(started_at=started_at, finished_at=finished_at, report=report)
    if report.action == "check":
        store.last_check = run
    else:
        store.last_run = run
    store.targets = _merge_targets(store, report, finished_at)
    _write(path, store)
    return store


def _keep_bad(path: Path) -> Store:
    """Move an unusable store file aside; problems are StoreError."""
    bad = path.with_name(path.name + BAD_SUFFIX)
    try:
        os.replace(path, bad)
    except OSError as e:
        raise StoreError(
            f"Cannot move the broken refresh report {path} aside: {e}"
        ) from e
    return Store()


def _merge_targets(
    store: Store, report: RefreshReport, finished_at: datetime
) -> dict[str, TargetHistory]:
    """The target history after one report: seen now, current when it says so."""
    targets: dict[str, TargetHistory] = {}
    for result in report.results:
        old = store.targets.get(result.path)
        history = TargetHistory(
            last_seen=finished_at,
            last_current=old.last_current if old else None,
            last_current_revision=old.last_current_revision if old else None,
        )
        if result.outcome in (Outcome.CURRENT, Outcome.UPDATED):
            history.last_current = finished_at
            history.last_current_revision = report.standards_revision
        targets[result.path] = history
    return targets


def _write(path: Path, store: Store) -> None:
    """Write the store atomically; a failure is StoreError and leaves no temp file."""
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(store.model_dump_json(indent=2) + "\n")
        os.replace(temporary, path)
    except OSError as e:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise StoreError(f"Cannot write the refresh report {path}: {e}") from e
