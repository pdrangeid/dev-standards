"""Write data.json for the rule explorer page: rules, standards, and who has which.

Run from the repo root:
``uv run python tools/rule-explorer/build_data.py <repos folder>``.
It reads the standards and each repo's repo-standards.yaml, and writes only data.json.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

from dev_standards.standards.library import default_root, load_library
from dev_standards.standards.models import Standard

HERE = Path(__file__).resolve().parent
ITEM = re.compile(r"^(\s*)(?:[-*]|\d+\.)\s")


def find(body: str, text: str) -> int:
    """Where the opening words start; line breaks count as spaces."""
    match = re.search(r"\s+".join(re.escape(w) for w in text.split()), body)
    if not match:
        raise SystemExit(f"Not in its standard: {text}")
    return body.rfind("\n", 0, match.start()) + 1


def full_text(body: str, start: int, starts: set[int]) -> str:
    """The list item, table row or paragraph at ``start``, up to the next rule."""
    lines, pos, kept, fence = body[start:].split("\n"), start, [], False
    item = ITEM.match(lines[0])
    indent = len(item.group(1)) if item else 0
    for i, line in enumerate(lines):
        if i and not fence:
            depth = len(line) - len(line.lstrip())
            new_item = bool(ITEM.match(line)) and depth <= indent
            left_item = bool(line.strip()) and item and not lines[i - 1].strip()
            if pos in starts or line.startswith("#") or (new_item and item):
                break
            if (left_item and depth <= indent) or (not item and not line.strip()):
                break
            if lines[0].startswith("|"):
                break
        fence ^= line.lstrip().startswith("```")
        kept.append(line)
        pos += len(line) + 1
    return "\n".join(kept).strip()


def rules_of(std: Standard, listed: list[dict]) -> list[dict]:
    """The rules of one standard, each with its full text."""
    starts = [find(std.body, r["text"]) for r in listed]
    return [
        {**r, "std": std.meta.id, "text": full_text(std.body, s, set(starts))}
        for r, s in zip(listed, starts, strict=True)
    ]


def reason(std: Standard, base: str, modules: list[str], agents: list[str]) -> str:
    """Why a repo has a standard today, or an empty string when it does not."""
    if not std.selected("code", base, modules, agents):
        return ""
    if std.agent:
        return f"agent {std.agent}"
    if std.meta.module:
        return f"module {std.meta.module}"
    return f"base {std.meta.base}" if std.meta.base else "every repo"


def main() -> None:
    """Build data.json."""
    root = default_root()
    library = load_library(root)
    book = yaml.safe_load((root / "rules.yaml").read_text(encoding="utf-8"))
    repos = []
    for path in sorted(Path(sys.argv[1]).expanduser().glob("*/repo-standards.yaml")):
        cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
        base = cfg["standards"].get("base", "python")
        modules = cfg["standards"].get("modules") or []
        agents = cfg["agents"]["enabled"]
        has = {s.meta.id: reason(s, base, modules, agents) for s in library}
        has = {k: v for k, v in has.items() if v}
        repos.append(
            {"name": path.parent.name, "base": base, "modules": modules, "has": has}
        )
    data = {
        "commit": subprocess.run(
            ["git", "describe", "--always", "--dirty", "--exclude", "*"],
            capture_output=True,
            text=True,
            check=True,
            cwd=root,
        ).stdout.strip(),
        "standards": [
            {
                "id": s.meta.id,
                "title": s.meta.title,
                "summary": s.meta.summary,
                "tier": s.meta.classification.label,
                "load": s.meta.load_mode.value,
                "base": s.meta.base,
                "module": s.meta.module,
                "agent": s.agent,
                "bytes": len(s.body.encode()),
                "unlisted": book["unlisted"].get(s.meta.id),
            }
            for s in library
        ],
        "rules": [
            r for s in library for r in rules_of(s, book["rules"].get(s.meta.id, []))
        ],
        "repos": repos,
    }
    out = HERE / "data.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(data['rules'])} rules, {len(repos)} repos, {out.stat().st_size} bytes")


if __name__ == "__main__":
    main()
