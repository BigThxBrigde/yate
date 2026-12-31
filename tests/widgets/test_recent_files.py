"""Tests for the session recent-files MRU (issue IL0UVG).

Wave-1 (plan-a) locks the :class:`yate.session.RecentFiles` model behavior
the Ctrl+P recent group and the ``recent.json`` restore build on (AC6/AC7
model side); wave-2 (plan-c) locks the palette integration: the empty-query
recent group, the ``(score, recency, display)`` sort and the ``recent``
palette mode.
"""

# tests legitimately poke at screen internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from rich.text import Text
from textual.app import App
from textual.widgets import Static

from yate.config import FilePreviewConfig
from yate.editor_components.palette import (
    MAX_VISIBLE,
    RECENT_GROUP_CAP,
    PaletteScreen,
)
from yate.registries import ActionRegistry, CommandRegistry
from yate.services.workspace import Workspace
from yate.session import RecentFiles

from tests.conftest import wait_until


def test_record_dedupes_by_resolved_path(tmp_path: Path) -> None:
    """Recording the same path twice keeps a single entry."""
    recent = RecentFiles()
    path = tmp_path / "a.py"
    recent.record(path, cap=10)
    recent.record(path, cap=10)
    assert len(recent.items()) == 1


def test_record_moves_existing_path_to_front(tmp_path: Path) -> None:
    """Re-recording a path promotes it; the others keep their order."""
    recent = RecentFiles()
    p1 = tmp_path / "p1.py"
    p2 = tmp_path / "p2.py"
    p3 = tmp_path / "p3.py"
    recent.record(p1, cap=10)
    recent.record(p2, cap=10)
    recent.record(p3, cap=10)
    recent.record(p1, cap=10)
    assert recent.items() == (p1.resolve(), p3.resolve(), p2.resolve())


def test_record_trim_to_cap(tmp_path: Path) -> None:
    """A lowered cap drops the tail; the newest entries stay up front."""
    recent = RecentFiles()
    p1 = tmp_path / "p1.py"
    p2 = tmp_path / "p2.py"
    p3 = tmp_path / "p3.py"
    recent.record(p1, cap=2)
    recent.record(p2, cap=2)
    recent.record(p3, cap=2)
    assert recent.items() == (p3.resolve(), p2.resolve())


def test_record_cap_zero_clears(tmp_path: Path) -> None:
    """``cap=0`` means "no MRU tracking": recording leaves an empty list."""
    recent = RecentFiles()
    recent.record(tmp_path / "p1.py", cap=0)
    assert recent.items() == ()


def test_rank_of_returns_recency_index(tmp_path: Path) -> None:
    """Ranks are 0-based recency positions; absent paths rank ``None``."""
    recent = RecentFiles()
    p1 = tmp_path / "p1.py"
    p2 = tmp_path / "p2.py"
    p3 = tmp_path / "p3.py"
    recent.record(p1, cap=10)
    recent.record(p2, cap=10)
    assert recent.rank_of(p1) == 1
    assert recent.rank_of(p2) == 0
    assert recent.rank_of(p3) is None


def test_trim_lower_cap_drops_tail(tmp_path: Path) -> None:
    """``trim`` applies a lowered cap immediately, keeping the newest."""
    recent = RecentFiles()
    p1 = tmp_path / "p1.py"
    p2 = tmp_path / "p2.py"
    p3 = tmp_path / "p3.py"
    recent.record(p1, cap=10)
    recent.record(p2, cap=10)
    recent.record(p3, cap=10)
    recent.trim(1)
    assert recent.items() == (p3.resolve(),)


def test_trim_zero_clears_all(tmp_path: Path) -> None:
    """``trim(0)`` clears the list entirely."""
    recent = RecentFiles()
    recent.record(tmp_path / "p1.py", cap=10)
    recent.record(tmp_path / "p2.py", cap=10)
    recent.trim(0)
    assert recent.items() == ()


def test_replace_all_dedupes_keeping_first_position(tmp_path: Path) -> None:
    """A restore load dedups repeats, keeping the first occurrence's slot."""
    recent = RecentFiles()
    p1 = tmp_path / "p1.py"
    p2 = tmp_path / "p2.py"
    recent.replace_all([p1, p2, p1])
    assert recent.items() == (p1.resolve(), p2.resolve())


# ------------------------------------------------------- palette integration
# (wave-2 plan-c: pilot-driven, mirroring tests/widgets/test_palette.py conventions)


class _Host(App[None]):
    """Minimal host app that pushes the PaletteScreen under test."""

    ENABLE_COMMAND_PALETTE = False

    def __init__(self, screen: PaletteScreen) -> None:
        super().__init__()
        self._screen = screen

    def on_mount(self) -> None:
        self.push_screen(self._screen)


def _palette(
    root: Path,
    mode: str,
    recent: RecentFiles | None,
    commands: CommandRegistry | None = None,
    open_calls: list[Path] | None = None,
) -> PaletteScreen:
    """A PaletteScreen over *root* with *recent* injected (inert collaborators)."""
    return PaletteScreen(
        mode,
        workspace=Workspace(root),
        commands=commands if commands is not None else CommandRegistry(),
        actions=ActionRegistry(),
        open_path=open_calls.append if open_calls is not None else (lambda _p: None),
        focus_editor=lambda: None,
        execute_action=lambda _name: True,
        run_command=lambda _name: None,
        refresh=lambda: None,
        preview=FilePreviewConfig(enable=False),
        recent=recent,
    )


def _results_text(screen: PaletteScreen) -> str:
    """Rendered plain text of the palette results pane."""
    content = screen.query_one("#palette-results", Static).content
    return content.plain if isinstance(content, Text) else ""


def _filtered_displays(screen: PaletteScreen) -> list[str]:
    """Display strings of the currently filtered rows, in row order."""
    return [screen._entries[row[2]][0] for row in screen._filtered]


def _filtered_payloads(screen: PaletteScreen) -> list[Any]:
    """Payloads of the currently filtered rows, in row order."""
    return [screen._entries[row[2]][2] for row in screen._filtered]


def test_empty_query_shows_recent_group_first_then_workspace(tmp_path: Path) -> None:
    """Empty query lists the MRU group first, then workspace files, no dupes."""
    for name in ("a.py", "b.py", "c.py"):
        (tmp_path / name).write_text("x\n", encoding="utf-8")
    recent = RecentFiles()
    recent.record(tmp_path / "a.py", cap=10)
    recent.record(tmp_path / "b.py", cap=10)

    async def scenario() -> None:
        screen = _palette(tmp_path, "files", recent)
        app = _Host(screen)
        async with app.run_test(size=(100, 30)) as pilot:
            assert await wait_until(pilot, lambda: len(screen._entries) == 3)
            screen.refilter("")
            payloads = _filtered_payloads(screen)
            assert payloads[0] == (tmp_path / "b.py").resolve()
            assert payloads[1] == (tmp_path / "a.py").resolve()
            assert payloads[2] == (tmp_path / "c.py")
            assert len(set(payloads)) == len(payloads)
            text = _results_text(screen)
            assert "Recent files" in text
            assert "Files" in text

    asyncio.run(scenario())


def test_recent_group_capped_at_min_mru_size_10(tmp_path: Path) -> None:
    """The recent group shows at most RECENT_GROUP_CAP rows; rows fit MAX_VISIBLE."""
    for i in range(12):
        (tmp_path / f"f{i:02d}.py").write_text("x\n", encoding="utf-8")
    (tmp_path / "g1.txt").write_text("x\n", encoding="utf-8")
    (tmp_path / "g2.txt").write_text("x\n", encoding="utf-8")
    recent = RecentFiles()
    for i in range(12):
        recent.record(tmp_path / f"f{i:02d}.py", cap=12)

    async def scenario() -> None:
        screen = _palette(tmp_path, "files", recent)
        app = _Host(screen)
        async with app.run_test(size=(100, 30)) as pilot:
            assert await wait_until(pilot, lambda: len(screen._entries) > 0)
            screen.refilter("")
            assert screen._recent_rows == RECENT_GROUP_CAP
            assert len(screen._filtered) <= MAX_VISIBLE
            recent_paths = set(recent.items())
            group = _filtered_payloads(screen)[:RECENT_GROUP_CAP]
            assert all(p in recent_paths for p in group)

    asyncio.run(scenario())


def test_mru_size_zero_no_recent_group_and_order_unchanged(tmp_path: Path) -> None:
    """An empty MRU leaves no group headers and the plain workspace order."""
    (tmp_path / "a.py").write_text("a\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("b\n", encoding="utf-8")
    recent = RecentFiles()
    recent.record(tmp_path / "a.py", cap=0)

    async def scenario() -> None:
        screen = _palette(tmp_path, "files", recent)
        app = _Host(screen)
        async with app.run_test(size=(100, 30)) as pilot:
            assert await wait_until(pilot, lambda: len(screen._entries) == 2)
            screen.refilter("")
            assert _filtered_payloads(screen) == [
                (tmp_path / "a.py"),
                (tmp_path / "b.py"),
            ]
            assert screen._recent_rows == 0
            assert "Recent files" not in _results_text(screen)

    asyncio.run(scenario())


def test_nonempty_query_sorts_by_score_then_recency_then_display(tmp_path: Path) -> None:
    """Equal-score candidates order by recency rank, then display string."""
    for name in ("xa.py", "ya.py", "ra.py", "rb.py"):
        (tmp_path / name).write_text("x\n", encoding="utf-8")
    recent = RecentFiles()
    recent.record(tmp_path / "ra.py", cap=10)
    recent.record(tmp_path / "rb.py", cap=10)
    recent.record(tmp_path / "xa.py", cap=10)

    async def scenario() -> None:
        screen = _palette(tmp_path, "files", recent)
        app = _Host(screen)
        async with app.run_test(size=(100, 30)) as pilot:
            assert await wait_until(pilot, lambda: len(screen._entries) == 4)
            # xa.py (recent) and ya.py (workspace) tie on score: the recent
            # hit ranks first; ra.py is also recent but older than xa.py
            screen.refilter("a")
            assert _filtered_displays(screen) == ["xa.py", "ra.py", "ya.py"]
            # both candidates are recent here; the smaller rank wins even
            # though the display string would put ra.py first
            screen.refilter("r")
            assert _filtered_displays(screen) == ["rb.py", "ra.py"]

    asyncio.run(scenario())


def test_recent_entries_skip_missing_paths(tmp_path: Path) -> None:
    """Vanished MRU paths produce no row and no empty payloads."""
    (tmp_path / "a.py").write_text("a\n", encoding="utf-8")
    recent = RecentFiles()
    recent.record(tmp_path / "a.py", cap=10)
    recent.record(tmp_path / "gone.py", cap=10)

    async def scenario() -> None:
        screen = _palette(tmp_path, "files", recent)
        app = _Host(screen)
        async with app.run_test(size=(100, 30)) as pilot:
            assert await wait_until(pilot, lambda: len(screen._entries) == 1)
            screen.refilter("")
            payloads = _filtered_payloads(screen)
            assert payloads == [(tmp_path / "a.py").resolve()]
            assert all(p for p in payloads)
            assert screen._recent_rows == 1

    asyncio.run(scenario())


def test_choose_recent_entry_opens_path(tmp_path: Path) -> None:
    """Enter on the highlighted recent row opens its path."""
    (tmp_path / "a.py").write_text("a\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("b\n", encoding="utf-8")
    recent = RecentFiles()
    recent.record(tmp_path / "a.py", cap=10)
    recent.record(tmp_path / "b.py", cap=10)
    open_calls: list[Path] = []

    async def scenario() -> None:
        screen = _palette(tmp_path, "files", recent, open_calls=open_calls)
        app = _Host(screen)
        async with app.run_test(size=(100, 30)) as pilot:
            assert await wait_until(pilot, lambda: len(screen._entries) == 2)
            screen.refilter("")
            assert screen.cursor_index == 0
            screen._choose()
            await pilot.pause()
            assert open_calls == [(tmp_path / "b.py").resolve()]

    asyncio.run(scenario())


def test_recent_mode_lists_only_recent_files(tmp_path: Path) -> None:
    """``recent`` mode lists MRU entries only; an empty MRU shows the note."""
    (tmp_path / "a.py").write_text("a\n", encoding="utf-8")
    (tmp_path / "c.py").write_text("c\n", encoding="utf-8")
    recent = RecentFiles()
    recent.record(tmp_path / "a.py", cap=10)

    async def scenario() -> None:
        screen = _palette(tmp_path, "recent", recent)
        app = _Host(screen)
        async with app.run_test(size=(100, 30)) as pilot:
            assert await wait_until(pilot, lambda: len(screen._entries) == 1)
            screen.refilter("")
            payloads = [entry[2] for entry in screen._entries]
            assert payloads == [(tmp_path / "a.py").resolve()]
            assert (tmp_path / "c.py") not in payloads
        # empty MRU: the results pane carries the dedicated status note
        empty_screen = _palette(tmp_path, "recent", RecentFiles())
        empty_app = _Host(empty_screen)
        async with empty_app.run_test(size=(100, 30)) as pilot:
            assert await wait_until(
                pilot, lambda: empty_screen._status_message == " no recent files"
            )
            assert empty_screen._entries == []

    asyncio.run(scenario())


def test_commands_mode_empty_query_order_unchanged(tmp_path: Path) -> None:
    """Commands mode keeps the name-sorted empty-query order (no grouping)."""
    commands = CommandRegistry()
    commands.register("zzarg", lambda _args: None, "arg command")
    commands.register("zzplain", lambda _args: None, "plain command")
    recent = RecentFiles()
    recent.record(tmp_path / "whatever.py", cap=10)

    async def scenario() -> None:
        screen = _palette(tmp_path, "commands", recent, commands=commands)
        app = _Host(screen)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            displays = _filtered_displays(screen)
            assert displays == sorted(displays)
            assert screen._recent_rows == 0
            assert "Recent files" not in _results_text(screen)

    asyncio.run(scenario())


def test_palette_without_recent_keeps_legacy_behavior(tmp_path: Path) -> None:
    """``recent=None`` keeps the legacy empty/nonempty-query behavior."""
    (tmp_path / "a.py").write_text("a\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("b\n", encoding="utf-8")

    async def scenario() -> None:
        screen = _palette(tmp_path, "files", None)
        app = _Host(screen)
        async with app.run_test(size=(100, 30)) as pilot:
            assert await wait_until(pilot, lambda: len(screen._entries) == 2)
            screen.refilter("")
            assert _filtered_displays(screen) == ["a.py", "b.py"]
            assert "Recent files" not in _results_text(screen)
            screen.refilter("x")
            assert screen.filtered_count == 0
            assert "no matches" in _results_text(screen)

    asyncio.run(scenario())


def test_recent_mode_skips_workspace_walk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """:recent never walks the workspace -- its rows would be discarded (m3)."""
    (tmp_path / "a.py").write_text("a\n", encoding="utf-8")
    recent = RecentFiles()
    recent.record(tmp_path / "a.py", cap=10)

    def _boom() -> list[tuple[str, str, Any]]:
        raise AssertionError("workspace walk must not run in recent mode")

    async def scenario() -> None:
        screen = _palette(tmp_path, "recent", recent)
        monkeypatch.setattr(screen, "_collect_file_entries", _boom)
        app = _Host(screen)
        async with app.run_test(size=(100, 30)) as pilot:
            assert await wait_until(pilot, lambda: len(screen._entries) == 1)
            screen.refilter("")
            assert _filtered_payloads(screen) == [(tmp_path / "a.py").resolve()]
            assert screen._status_message is None

    asyncio.run(scenario())


def test_grouped_view_files_section_is_lexicographic(tmp_path: Path) -> None:
    """The empty-query Files section follows the legacy display order (m4)."""
    for name in ("m.py", "a.py", "z.py", "b.py"):
        (tmp_path / name).write_text("x\n", encoding="utf-8")
    recent = RecentFiles()
    recent.record(tmp_path / "z.py", cap=10)

    async def scenario() -> None:
        screen = _palette(tmp_path, "files", recent)
        app = _Host(screen)
        async with app.run_test(size=(100, 30)) as pilot:
            # 4 entries: z.py (recent, also in the workspace) + 3 others.
            assert await wait_until(pilot, lambda: len(screen._entries) == 4)
            screen.refilter("")
            displays = _filtered_displays(screen)
            # The recent group leads with its MRU order; the Files section
            # behind it is lexicographic regardless of the walk order.
            assert displays == ["z.py", "a.py", "b.py", "m.py"]

    asyncio.run(scenario())
