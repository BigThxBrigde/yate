"""L2 file manager git row coloring (git-integration wave-2 plan-c).

Covers the pure model mapping (:func:`git_row_style`, the ``git_style``
parameter of :func:`build_row_text`) and the screen's ``_rebuild_rows``
wiring through an injected ``git_kind`` callback.  Rows are asserted from
the built rich :class:`~rich.text.Text` spans (the
``tests/widgets/test_file_manager_model.py`` precedent for the pure layer).
"""

# tests legitimately poke at screen internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import pytest
from rich.text import Text

from yate.config import FilePreviewConfig
from yate.editor_components import theme
from yate.editor_components.file_manager.model import build_row_text, git_row_style
from yate.editor_components.file_manager.screen import FileManagerScreen
from yate.editor_components.theme.themes import THEMES
from yate.flows.file_manager_flows import FileManagerFlows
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


def test_screen_refresh_git_colors_repaints_in_place_when_attached(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A changed git kind recolors rows, keeping filter, cursor and cache."""
    f = tmp_path / "a.py"
    f.write_text("x\n", encoding="utf-8")
    kinds: list[GitFileKind | None] = [None]
    screen = _screen(tmp_path, lambda p: kinds[0])
    screen._entries = [Entry(f, "a.py", False)]
    screen._all = list(screen._entries)
    screen._stats = {}
    screen._filter = "keep-me"
    monkeypatch.setattr(FileManagerScreen, "is_attached", property(lambda self: True))
    monkeypatch.setattr(screen, "_cursor_path", lambda: f)
    rendered: list[dict[str, object]] = []
    status: list[object] = []

    def record_render(**kwargs: object) -> None:
        rendered.append(kwargs)

    monkeypatch.setattr(screen, "_render_list", record_render)
    monkeypatch.setattr(screen, "_refresh_status", lambda: status.append(True))

    screen._rebuild_rows()
    plain = screen._rows[0]
    assert isinstance(plain, Text)
    assert all(span.style != theme.active().yellow for span in plain.spans)

    kinds[0] = GitFileKind.MODIFIED
    screen.refresh_git_colors()

    row = screen._rows[0]
    assert isinstance(row, Text)
    assert row.spans[-1].style == theme.active().yellow
    assert rendered == [{"previous": f}]
    assert status == [True]
    assert screen._filter == "keep-me"
    assert screen._all == [Entry(f, "a.py", False)]


def test_screen_refresh_git_colors_skips_detached_screen_stub(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A detached screen is a no-op for git repaints even with entries."""
    f = tmp_path / "a.py"
    f.write_text("x\n", encoding="utf-8")
    screen = _screen(tmp_path, lambda p: GitFileKind.MODIFIED)
    monkeypatch.setattr(FileManagerScreen, "is_attached", property(lambda self: False))
    # Non-empty entries make the skip attributable to the detached guard
    # rather than an empty-list short circuit.
    screen._entries = [Entry(f, "a.py", False)]

    def forbid_query(*args: object, **kwargs: object) -> None:
        raise AssertionError("detached screen must not query the DOM")

    monkeypatch.setattr(screen, "query_one", forbid_query)
    rendered: list[dict[str, object]] = []

    def record_render(**kwargs: object) -> None:
        rendered.append(kwargs)

    monkeypatch.setattr(screen, "_render_list", record_render)
    screen.refresh_git_colors()
    assert screen._rows == []
    assert rendered == []


class _FakeScreen:
    """Minimal mounted-screen stand-in for the flows delegation case."""

    def __init__(self, *, attached: bool) -> None:
        self.is_attached = attached
        self.calls = 0

    def refresh_git_colors(self) -> None:
        self.calls += 1


def test_flows_delegate_git_repaint_only_when_attached() -> None:
    """FileManagerFlows forwards repaints to a live screen, not a stale one."""
    flows = FileManagerFlows.__new__(FileManagerFlows)
    live = _FakeScreen(attached=True)
    stale = _FakeScreen(attached=False)
    setattr(flows, "_screen", live)
    flows.refresh_git_colors()
    assert live.calls == 1
    setattr(flows, "_screen", stale)
    flows.refresh_git_colors()
    assert stale.calls == 0


def test_restore_index_skips_detached_screen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A deferred cursor restore after screen pop must not touch the DOM.

    Textual keeps ``is_mounted`` true after unmount, so the guard must rely
    on DOM attachment instead.
    """
    screen = _screen(tmp_path, lambda p: None)
    screen._is_mounted = True

    def forbid_query(*args: object, **kwargs: object) -> None:
        raise AssertionError("detached screen must not query the DOM")

    monkeypatch.setattr(screen, "query_one", forbid_query)
    screen._restore_index(0)
