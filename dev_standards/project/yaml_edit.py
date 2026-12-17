"""Comment-preserving edit of ``workspace.yaml``: append one repo to ``repos:``.

PyYAML drops comments, and the live workspace files are mostly comments, so a
load-modify-dump round trip would destroy them. Instead this is a line-anchored text
insert, checked afterwards by parsing both texts: the only allowed difference is the
new repo at the end of ``repos``. Anything unusual (flow style, no ``repos:`` key,
odd layout) returns None and the caller prints the snippet for a hand edit.

Switch to ruamel.yaml round-trip once a second kind of edit is needed (see D11 in
``.session/2026-12-16-project-bootstrap-command.md``).
"""

import logging
import re
from typing import Any

import yaml

logger = logging.getLogger(__name__)

_REPOS_KEY = re.compile(r"^repos:[ \t]*(#.*)?$")
_ITEM = re.compile(r"^([ \t]*)-[ \t]")


def repo_snippet(name: str, indent: str = "  ") -> str:
    """The line a user would paste under ``repos:`` by hand."""
    return f"{indent}- name: {name}\n"


def _parse(text: str) -> Any:
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as e:
        logger.debug(f"workspace.yaml does not parse: {e}")
        return None


def _expected(old: Any, name: str) -> dict | None:
    """``old`` with ``name`` appended to its repos list, or None if not applicable."""
    if not isinstance(old, dict) or not isinstance(old.get("repos"), list):
        return None
    return {**old, "repos": [*old["repos"], {"name": name}]}


def add_repo(text: str, name: str) -> str | None:
    """Return ``text`` with ``- name: <name>`` appended to the top-level repos block.

    Returns None (write nothing) when the block cannot be found as a block-style list,
    or when the edited text does not parse to exactly the old data plus the new repo.
    """
    expected = _expected(_parse(text), name)
    if expected is None:
        logger.debug("No block-style top-level repos list; falling back to snippet")
        return None

    lines = text.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if _REPOS_KEY.match(line.rstrip("\n"))]
    if len(starts) != 1:
        logger.debug(f"Found {len(starts)} 'repos:' block lines; need exactly one")
        return None
    start = starts[0]

    indent: str | None = None
    last = None  # index of the last line belonging to the repos block
    for i in range(start + 1, len(lines)):
        body = lines[i].rstrip("\n")
        if not body.strip():
            continue  # blank or whitespace-only: may sit inside or after the block
        item = _ITEM.match(body)
        if indent is None:
            if not item:
                return None  # first content line is not a list item
            indent = item.group(1)
        if item and item.group(1) == indent:
            last = i
            continue
        if body.startswith((" ", "\t")) and len(body) - len(body.lstrip()) > len(
            indent
        ):
            last = i  # continuation of the current item (e.g. its role: line)
            continue
        break  # next top-level key, or a column-0 comment after the block
    if indent is None or last is None:
        return None

    before = "".join(lines[: last + 1])
    if not before.endswith("\n"):
        before += "\n"
    new_text = before + repo_snippet(name, indent) + "".join(lines[last + 1 :])

    if _parse(new_text) != expected:
        logger.debug("Edited text does not parse to old repos + new repo; refusing")
        return None
    return new_text
