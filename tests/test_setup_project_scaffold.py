"""Regression tests for the scaffold ``scripts/setup-project.sh`` emits.

The generated project must pass its own ``ruff check .``:

- ``main.py`` separates the stdlib import from the third-party imports with a
  blank line (ruff rule I001).
- ``pyproject.toml`` keeps ``select``/``ignore`` under ``[tool.ruff.lint]`` and
  ``line-length``/``target-version`` under ``[tool.ruff]``; the flat layout is
  deprecated.

These check the script's text, so they need no network, git or uv.
"""

from pathlib import Path

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "setup-project.sh"


def _heredoc(tag: str) -> str:
    """Return the body of the ``<< TAG ... TAG`` heredoc inside the script."""
    text = SCRIPT.read_text()
    opener = f"<< {tag}\n"
    start = text.index(opener) + len(opener)
    end = text.index(f"\n{tag}", start)
    return text[start:end]


def test_main_py_separates_stdlib_and_third_party_imports():
    body = _heredoc("MAINPY")
    assert "import logging\n\nimport typer\n" in body


def test_pyproject_keeps_ruff_settings_out_of_the_flat_tool_ruff_table():
    body = _heredoc("PYPROJECT")
    ruff_at = body.index("[tool.ruff]\n")
    lint_at = body.index("[tool.ruff.lint]\n")
    assert ruff_at < lint_at

    top = body[ruff_at:lint_at]
    lint = body[lint_at : body.index("\n[", lint_at + 1)]

    assert "line-length" in top
    assert "target-version" in top
    assert "select" not in top
    assert "ignore" not in top
    assert "select" in lint
    assert "ignore" in lint
