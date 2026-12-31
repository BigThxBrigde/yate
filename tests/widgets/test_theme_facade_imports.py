"""Theme-facade import guards (audit IL3XKW m5).

``yate/editor_components/theme/__init__.py`` re-exports the theme surface
(the rule 3.5 facade exception); ``editor_components`` modules must enter
the subpackage through the facade, not by importing ``theme.themes``
directly.  ``tests/`` are not scanned (they unit-test the internals on
purpose, same carve-out as the R14 facade guard).
"""

from __future__ import annotations

import ast
from pathlib import Path

PROJECT: Path = Path(__file__).resolve().parent.parent.parent
EDITOR_COMPONENTS: Path = PROJECT / "yate" / "editor_components"


def _editor_components_files() -> list[Path]:
    """Every ``editor_components`` module except the ``theme/`` subpackage,
    whose own internal imports are legal by definition."""
    return [
        p
        for p in EDITOR_COMPONENTS.rglob("*.py")
        if "__pycache__" not in p.parts
        and not p.relative_to(EDITOR_COMPONENTS).as_posix().startswith("theme/")
    ]


def test_editor_components_import_theme_via_facade_only() -> None:
    """No ``editor_components`` module may reach past the theme facade into
    ``yate.editor_components.theme.*`` (IL3XKW m5 regression fence)."""
    offenders: list[str] = []
    for path in _editor_components_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module is not None
                and node.module.startswith("yate.editor_components.theme.")
            ):
                offenders.append(f"{path.relative_to(PROJECT).as_posix()}:{node.lineno}")
    assert offenders == [], offenders


def test_facade_exports_theme_type() -> None:
    """The facade re-export must not drift: ``Theme`` via the facade is the
    very same object as ``Theme`` from the deep module."""
    from yate.editor_components.theme import Theme as facade_theme
    from yate.editor_components.theme.themes import Theme as deep_theme

    assert facade_theme is deep_theme
