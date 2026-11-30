"""L2 file manager git row coloring (git-integration wave-2 plan-c).

Covers the pure model mapping (:func:`git_row_style`, the ``git_style``
parameter of :func:`build_row_text`) and the screen's ``_rebuild_rows``
wiring through an injected ``git_kind`` callback.  Rows are asserted from
the built rich :class:`~rich.text.Text` spans (the
``tests/test_file_manager_model.py`` precedent for the pure layer).
"""

# tests legitimately poke at screen internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from rich.text import Text

from yate.config import FilePreviewConfig
from yate.editor_components import theme
from yate.editor_components.file_manager.model import build_row_text, git_row_style
from yate.editor_components.file_manager.screen import FileManagerScreen
from yate.editor_components.theme.themes import THEMES
from yate.services.git import GitFileKind
from yate.services.workspace import Entry, Workspace


def test_build_row_text_git_style_overrides_name(tmp_path: Path) -> None:
    """A git_style recolors the name span; without one the row is unchanged."""
    f = tmp_path / "a.py"
    colored = build_row_text(
        Entry(f, "a.py", False), None, "#ff0000", False,
        dir_child_count=None, git_style="green",
    )
    assert isinstance(colored, Text)
    assert colored.plain.endswith("a.py")
    assert colored.spans[-1].style == "green"

    plain = build_row_text(
        Entry(f, "a.py", False), None, "#ff0000", False,
        dir_child_count=None,
    )
    # files keep no explicit name style: the only span is the Seti icon
    assert len(plain.spans) == 1
    assert plain.spans[0].end < len(plain.plain)

    dir_row = build_row_text(
        Entry(tmp_path, tmp_path.name, True), None, "#ff0000", False,
        dir_child_count=None,
    )
    assert dir_row.spans[-1].style == "#ff0000"

    dir_colored = build_row_text(
        Entry(tmp_path, tmp_path.name, True), None, "#ff0000", False,
        dir_child_count=None, git_style="green",
    )
    assert dir_colored.spans[-1].style == "green"


def test_git_row_style_maps_all_kinds() -> None:
    """Every git kind maps to its style; ``None`` maps to no style."""
    t = THEMES["mocha"]
    assert git_row_style(GitFileKind.ADDED, t) == t.green
    assert git_row_style(GitFileKind.MODIFIED, t) == t.yellow
    assert git_row_style(GitFileKind.RENAMED, t) == t.yellow
    assert git_row_style(GitFileKind.UNTRACKED, t) == t.orange
    assert git_row_style(GitFileKind.UNMERGED, t) == f"bold {t.red}"
    assert git_row_style(GitFileKind.DELETED, t) == f"{t.red} strike"
    assert git_row_style(None, t) is None


def _screen(
    tmp_path: Path,
    git_kind: Callable[[Path], GitFileKind | None] | None,
) -> FileManagerScreen:
    """A FileManagerScreen over *tmp_path* with stub sync callbacks."""
    return FileManagerScreen(
        workspace=Workspace(tmp_path),
        preview=FilePreviewConfig(),
        open_selected=lambda paths: None,
        close=lambda: None,
        on_renamed=lambda old, new: None,
        on_deleted=lambda path: None,
        on_show_hidden_changed=lambda visible: None,
        git_kind=git_kind,
    )


def test_screen_rows_colored_via_git_kind_callback(tmp_path: Path) -> None:
    """_rebuild_rows colors rows through the injected git_kind callback."""
    mod = tmp_path / "mod.py"
    mod.write_text("x\n", encoding="utf-8")
    screen = _screen(tmp_path, lambda p: GitFileKind.MODIFIED)
    screen._entries = [Entry(mod, "mod.py", False)]
    screen._stats = {}
    screen._rebuild_rows()
    row = screen._rows[0]
    assert isinstance(row, Text)
    assert row.plain.endswith("mod.py")
    assert row.spans[-1].style == theme.active().yellow


def test_file_manager_drive_rows_never_colored(tmp_path: Path) -> None:
    """A drive-level path keeps the accent (git_kind reports no status)."""
    drive = Path("C:\\") if os.name == "nt" else Path("/")
    plain = tmp_path / "also.py"
    screen = _screen(
        tmp_path,
        lambda p: None if p == Path(p.anchor) else GitFileKind.MODIFIED,
    )
    screen._entries = [
        Entry(drive, drive.anchor, True),
        Entry(plain, "also.py", False),
    ]
    screen._stats = {}
    screen._child_counts = {drive: -1}
    screen._rebuild_rows()
    drive_row = screen._rows[0]
    assert isinstance(drive_row, Text)
    assert drive_row.spans[-1].style == theme.active().accent
    file_row = screen._rows[1]
    assert file_row.spans[-1].style == theme.active().yellow
