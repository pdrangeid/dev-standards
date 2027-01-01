"""Edge cases of the trigger resolver that the task text describes."""

import subprocess
from pathlib import Path

from dev_standards.standards.models import Standard, StandardMeta
from dev_standards.standards.triggers import match_files, match_repo


def std(trigger):
    data = {
        "id": "std-x",
        "title": "X",
        "classification": "mandatory",
        "applies_to": ["code"],
        "load_mode": "on-demand",
        "summary": "About X.",
        "order": 10,
        "read_when": "Doing X",
        "trigger": trigger,
    }
    return Standard(StandardMeta.model_validate(data), "Body", Path("x.md"))


def reasons(root, trigger, files):
    return [m.reason for m in match_files([std(trigger)], root, files)]


def test_brackets_in_a_pattern_are_literal(tmp_path):
    assert reasons(tmp_path, {"paths": ["a[b].md"]}, ["a[b].md"])
    assert not reasons(tmp_path, {"paths": ["a[b].md"]}, ["ab.md"])


def test_deleted_tracked_file_does_not_count(tmp_path):
    (tmp_path / "q.cypher").write_text("x")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    (tmp_path / "q.cypher").unlink()
    assert match_repo([std({"paths": ["**/*.cypher"]})], tmp_path) == []
