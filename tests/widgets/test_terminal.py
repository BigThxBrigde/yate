"""Tests for the integrated terminal: emulator, shell resolution, PTY lifecycle."""

# tests legitimately poke at view internals (snapshot cache invalidation):
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import os
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
from rich.style import Style
from textual.geometry import Size

from yate.editor_term import (
    PtyProcess,
    PtyProcessError,
    TerminalEmulator,
    key_to_terminal,
    resolve_shell,
    shell_label,
)
from yate.editor_term import pty_proc
from yate.editor_components.theme.themes import THEMES
from yate.editor_components.terminal import TerminalView


def _text(emu: TerminalEmulator) -> str:
    return "\n".join(
        "".join(cell.char for cell in line).rstrip()
        for line in emu.view_lines(0)
    )


async def _wait_for(predicate: Callable[[], bool], timeout: float = 5.0) -> bool:
    """Poll *predicate* until it holds; ``False`` on timeout, never raising.

    Local copy of the helper from :mod:`test_pty_proc` -- importing across
    test modules would couple their collection order.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        await asyncio.sleep(0.02)
    return predicate()


# --- key encoding -----------------------------------------------------------


def test_printable_and_named() -> None:
    assert key_to_terminal("a", "a") == "a"
    assert key_to_terminal("enter") == "\r"
    assert key_to_terminal("backspace") == "\x7f"
    assert key_to_terminal("up") == "\x1b[A"
    assert key_to_terminal("f1") == "\x1bOP"
    assert key_to_terminal("tab") == "\t"


def test_ctrl_letters() -> None:
    assert key_to_terminal("ctrl+c") == "\x03"
    assert key_to_terminal("ctrl+z") == "\x1a"
    assert key_to_terminal("ctrl+space") == "\x00"
    assert key_to_terminal("ctrl+]") == "\x1d"


def test_alt_prefix() -> None:
    assert key_to_terminal("alt+x") == "\x1bx"


def test_shift_tab() -> None:
    assert key_to_terminal("shift+tab") == "\x1b[Z"


def test_unknown() -> None:
    assert key_to_terminal("super+x") is None


# --- emulator basics --------------------------------------------------------


def test_print_cr_lf_and_wrap() -> None:
    emu = TerminalEmulator(5, 3)
    emu.feed(b"abcde\r\nf")
    screen = _text(emu)
    assert screen.startswith("abcde\n")
    assert "f" in screen.splitlines()[1]


def test_backspace_and_tab() -> None:
    emu = TerminalEmulator(20, 2)
    emu.feed(b"ab\x08c")
    assert _text(emu).splitlines()[0] == "ac"
    emu = TerminalEmulator(20, 2)
    emu.feed(b"1\tx")
    line = _text(emu).splitlines()[0]
    assert line.index("x") == 8


def test_cursor_movement() -> None:
    emu = TerminalEmulator(10, 2)
    emu.feed(b"abcde\x1b[2Dx\x1b[1;4Hy")
    line = _text(emu).splitlines()[0]
    # CSI 2D from col 5 lands on col 3 (x); CSI 1;4H places y on col 3
    assert line == "abcye"
    assert line[3] == "y"
    rows = emu.view_lines(0)
    assert len(rows) == 2
    assert all(cell.char in (" ", "") for cell in rows[1])


def test_erase_line_and_display() -> None:
    emu = TerminalEmulator(6, 2)
    emu.feed(b"hello\r\x1b[0K")
    assert _text(emu).splitlines()[0] == ""
    emu.feed(b"abc")
    emu.feed(b"\r\n\x1b[1A\x1b[2K")  # back up, erase the whole line
    assert _text(emu).splitlines()[0] == ""


def test_scrollback() -> None:
    emu = TerminalEmulator(4, 2)
    emu.feed(b"aaaa\r\nbbbb\r\ncccc\r\ndddd\r\n")
    assert emu.max_scroll() >= 2
    back = emu.view_lines(emu.max_scroll())
    joined = "".join(cell.char for line in back for cell in line)
    assert "aaaa" in joined


def test_scroll_region_keeps_history() -> None:
    emu = TerminalEmulator(6, 4)
    emu.feed(b"top")
    emu.feed(b"\x1b[2;3r")  # DECSTBM rows 2..3
    for _ in range(3):
        emu.feed(b"\r\n\x1b[2Hx")
    emu.feed(b"\x1b[r")
    line0 = _text(emu).splitlines()[0]
    assert "top" in line0


def test_alt_screen_1049_restores_primary() -> None:
    emu = TerminalEmulator(10, 3)
    emu.feed(b"primary")
    emu.feed(b"\x1b[?1049h")
    emu.feed(b"alt-content")
    assert emu.in_alt
    assert "primary" not in _text(emu)
    emu.feed(b"\x1b[?1049l")
    assert not emu.in_alt
    assert "primary" in _text(emu)


def test_sgr_colors() -> None:
    emu = TerminalEmulator(4, 1)
    emu.feed(b"\x1b[31mA\x1b[38;5;196mB\x1b[38;2;1;2;3mC\x1b[0mD")
    line = emu.view_lines(0)[0]
    assert line[0].fg == (204, 0, 0)
    assert line[1].fg == (255, 0, 0)
    assert line[2].fg == (1, 2, 3)
    assert line[3].fg is None


def test_attributes_and_reverse() -> None:
    emu = TerminalEmulator(4, 1)
    emu.feed(b"\x1b[1;4;7mA\x1b[0mB")
    cell = emu.view_lines(0)[0][0]
    assert cell.bold and cell.underline and cell.reverse
    assert not emu.view_lines(0)[0][1].bold


def test_dsr_and_da_responses() -> None:
    replies: list[bytes] = []
    emu = TerminalEmulator(10, 3, on_response=replies.append)
    emu.feed(b"\x1b[6n")
    assert replies[-1].endswith(b"R")
    emu.feed(b"\x1b[c")
    assert replies[-1] == b"\x1b[?1;2c"
    emu.feed(b"\x1b[5n")
    assert replies[-1] == b"\x1b[0n"


def test_osc_title() -> None:
    emu = TerminalEmulator(10, 2)
    emu.feed(b"\x1b]2;my shell\x07")
    assert emu.title == "my shell"
    emu.feed(b"\x1b]0;other\x1b\\")
    assert emu.title == "other"


def test_resize_keeps_bottom() -> None:
    emu = TerminalEmulator(10, 3)
    emu.feed(b"one\r\ntwo\r\nthree")
    emu.resize(10, 2)
    screen = _text(emu)
    assert "two" in screen
    assert "three" in screen
    assert "one" not in screen


def test_resize_shrink_moves_top_rows_to_scrollback() -> None:
    emu = TerminalEmulator(10, 3)
    emu.feed(b"one\r\ntwo\r\nthree")
    emu.resize(10, 2)
    # bottom rows stay on screen ...
    screen = _text(emu)
    assert "two" in screen
    assert "one" not in screen
    # ... and the dropped top row is reachable as history
    history = "".join(
        cell.char for row in emu.view_lines(1) for cell in row
    )
    assert "one" in history


def test_resize_alt_screen_does_not_add_scrollback() -> None:
    emu = TerminalEmulator(10, 3)
    emu.feed(b"one\r\ntwo\r\nthree")
    emu.feed(b"\x1b[?1049h")
    emu.resize(10, 2)
    assert emu.scrollback == []


def test_wide_character() -> None:
    emu = TerminalEmulator(6, 1)
    emu.feed("中x".encode())
    line = emu.view_lines(0)[0]
    assert line[0].char == "中"
    assert line[1].char == ""  # continuation column
    assert line[2].char == "x"


def test_hide_cursor() -> None:
    emu = TerminalEmulator(4, 1)
    assert emu.cursor_visible
    emu.feed(b"\x1b[?25l")
    assert not emu.cursor_visible
    emu.feed(b"\x1b[?25h")
    assert emu.cursor_visible


def test_bracketed_paste_mode() -> None:
    emu = TerminalEmulator(4, 1)
    emu.feed(b"\x1b[?2004h")
    assert emu.bracketed_paste
    emu.feed(b"\x1b[?2004l")
    assert not emu.bracketed_paste


# --- shell resolution -------------------------------------------------------


def test_configured_command_is_split() -> None:
    argv = resolve_shell("zsh -l")
    assert argv[0] == "zsh"
    assert "-l" in argv


def test_configured_existing_windows_path_verbatim() -> None:
    if not sys.platform.startswith("win"):
        pytest.skip("windows path semantics")
    argv = resolve_shell(sys.executable)
    assert argv == [sys.executable]


def test_default_shell_is_usable() -> None:
    argv = resolve_shell("")
    assert argv
    assert argv[0]
    if sys.platform.startswith("win"):
        joined = " ".join(argv).lower()
        assert "powershell" in joined or "cmd" in joined


def test_label() -> None:
    assert shell_label(["/usr/bin/bash", "-l"]) == "bash"
    if sys.platform.startswith("win"):
        assert shell_label([r"C:\x\pwsh.exe"]) == "pwsh.exe"
    assert shell_label([]) == "shell"


# --- PTY process lifecycle --------------------------------------------------


class _FakePtyImpl:
    """Stand-in for the platform PTY backend used by PtyProcess."""

    instances: list[_FakePtyImpl] = []

    def __init__(self, owner: PtyProcess) -> None:
        self.owner = owner
        self.spawned = False
        self.sent: list[bytes] = []
        self.resizes: list[tuple[int, int]] = []
        self.terminated = False
        self.closed = False
        self.proceed = threading.Event()
        _FakePtyImpl.instances.append(self)

    def spawn(self) -> None:
        """Record that the backend spawned."""
        self.spawned = True

    def read_loop(self) -> None:
        """Emit a banner, wait for termination, then report an exit code."""
        self.owner.emit_output(b"welcome\r\n")
        self.proceed.wait(timeout=2)
        self.owner.process_finished(0 if self.terminated else 7)

    def write(self, data: bytes) -> None:
        """Record the bytes the process would have received."""
        self.sent.append(data)

    def resize(self, cols: int, rows: int) -> None:
        """Record the resize request."""
        self.resizes.append((cols, rows))

    def terminate(self) -> None:
        """Flag termination and release the blocked read loop."""
        self.terminated = True
        self.proceed.set()

    def close(self) -> None:
        """Record that the process was closed."""
        self.closed = True


@pytest.fixture
def fake_pty(monkeypatch: pytest.MonkeyPatch) -> type[_FakePtyImpl]:
    """Swap in the fake PTY backend and reset its instance log."""
    _FakePtyImpl.instances = []
    attr = "_ConPty" if os.name == "nt" else "_UnixPty"
    monkeypatch.setattr(pty_proc, attr, _FakePtyImpl)
    return _FakePtyImpl


def test_start_write_resize_terminate(fake_pty: type[_FakePtyImpl]) -> None:
    async def _scenario() -> None:
        outputs: list[bytes] = []
        exits: list[int | None] = []
        proc = PtyProcess(["shell"], Path.cwd(), 80, 24)
        await proc.start(outputs.append, exits.append)
        proc.write(b"ls\r")
        proc.resize(100, 30)
        # the reader thread delivers the banner asynchronously: poll for it
        # instead of a fixed sleep that CI cannot guarantee
        assert await _wait_for(lambda: any(b"welcome" in c for c in outputs))
        proc.terminate()
        code = await asyncio.wait_for(proc.wait_closed(), 3)
        impl = fake_pty.instances[0]
        assert impl.spawned
        assert impl.sent == [b"ls\r"]
        assert (100, 30) in impl.resizes
        assert impl.terminated
        assert code == 0
        assert exits == [0]
        assert any(b"welcome" in chunk for chunk in outputs)

    asyncio.run(_scenario())


def test_natural_exit_code(fake_pty: type[_FakePtyImpl]) -> None:
    async def _scenario() -> None:
        exits: list[int | None] = []
        proc = PtyProcess(["shell"], Path.cwd(), 80, 24)
        await proc.start(lambda _b: None, exits.append)
        fake_pty.instances[0].proceed.set()
        code = await asyncio.wait_for(proc.wait_closed(), 3)
        assert code == 7
        assert exits == [7]

    asyncio.run(_scenario())


def test_empty_argv_rejected(fake_pty: type[_FakePtyImpl]) -> None:
    with pytest.raises(PtyProcessError):
        PtyProcess([], Path.cwd(), 80, 24)


def test_write_after_terminate_is_noop(fake_pty: type[_FakePtyImpl]) -> None:
    async def _scenario() -> None:
        proc = PtyProcess(["shell"], Path.cwd(), 80, 24)
        await proc.start(lambda _b: None, lambda _c: None)
        proc.terminate()
        await asyncio.wait_for(proc.wait_closed(), 3)
        proc.write(b"x")  # must not raise
        assert fake_pty.instances[0].sent == []

    asyncio.run(_scenario())


def test_detach_drops_late_thread_events(fake_pty: type[_FakePtyImpl]) -> None:
    """A reader thread outliving teardown must neither call UI callbacks
    nor raise when the event loop is already closed."""

    async def _scenario() -> None:
        outputs: list[bytes] = []
        exits: list[int | None] = []
        proc = PtyProcess(["shell"], Path.cwd(), 80, 24)
        await proc.start(outputs.append, exits.append)
        await asyncio.sleep(0.05)
        proc.detach()
        # late events after detach touch neither callback ...
        proc.emit_output(b"late\r\n")
        proc.process_finished(9)
        await asyncio.sleep(0.05)
        assert not any(b"late" in chunk for chunk in outputs)
        assert 9 not in exits
        # ... and a closed loop cannot raise into the reader thread
        closed_loop = asyncio.new_event_loop()
        closed_loop.close()
        cast(Any, proc)._loop = closed_loop
        proc.emit_output(b"later\r\n")
        proc.process_finished(10)

    asyncio.run(_scenario())


# --- view spawn failure ------------------------------------------------------


class _FailingProc:
    """PtyProcess stand-in whose start always fails, like a dead ConPTY."""

    def __init__(self, argv: list[str], cwd: Path, cols: int, rows: int) -> None:
        self.argv = argv

    async def start(
        self,
        on_output: pty_proc.OutputFn,
        on_exit: pty_proc.ExitFn,
    ) -> None:
        """Always fail: the fake ConPTY backend is dead."""
        raise PtyProcessError("no ConPTY here")


class _WorkingProc:
    """PtyProcess stand-in that starts fine and stays quiet."""

    def __init__(self, argv: list[str], cwd: Path, cols: int, rows: int) -> None:
        self.argv = argv

    async def start(
        self,
        on_output: pty_proc.OutputFn,
        on_exit: pty_proc.ExitFn,
    ) -> None:
        """Start successfully, then stay silent (no output, no exit)."""
        return None


def test_spawn_failure_marks_the_view_dead_and_revivable() -> None:
    """A failed spawn resets the view, so the revive path can fire again."""

    async def _scenario() -> None:
        view = TerminalView(cast(Any, None))
        with pytest.raises(PtyProcessError):
            await view.start(["shell"], Path.cwd(), factory=_FailingProc)
        assert view.proc is None
        assert view.dead
        assert not view.started  # open() / any key will spawn again

        # The revive path itself: a fresh start with a working process wins.
        await view.start(["shell"], Path.cwd(), factory=_WorkingProc)
        assert view.proc is not None
        assert not view.dead
        assert view.started

    asyncio.run(_scenario())


# --- grid snapshot cache (plan-b M-4) ----------------------------------------


def _snapshot_view() -> tuple[
    TerminalView, list[int], Callable[[int], object],
]:
    """A headless view whose emulator counts every ``view_lines`` call."""
    view = TerminalView(cast(Any, None))
    view.emulator.feed(b"alpha\r\nbeta\r\ngamma")
    calls: list[int] = []
    original = view.emulator.view_lines

    def counting(scroll: int) -> object:
        calls.append(scroll)
        return original(scroll)

    return view, calls, counting


def test_render_line_reuses_one_grid_snapshot_per_frame(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One frame (all rows rendered) snapshots the grid exactly once."""
    view, calls, counting = _snapshot_view()
    monkeypatch.setattr(view.emulator, "view_lines", counting)
    for y in range(view.emulator.rows):
        view.render_line(y)
    assert len(calls) == 1


def test_grid_snapshot_invalidates_after_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """New shell output shows up in the render despite the snapshot."""
    view, calls, counting = _snapshot_view()
    monkeypatch.setattr(view.emulator, "view_lines", counting)
    view.render_line(0)
    assert len(calls) == 1
    view._on_output(b"\r\nfresh line")
    view.render_line(3)
    assert len(calls) == 2
    assert "fresh line" in view.render_line(3).text


def test_grid_snapshot_invalidates_after_scroll(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Scrolling repaints from a fresh snapshot of the scrolled window."""
    view, calls, counting = _snapshot_view()
    view.emulator.feed(b"".join(b"row%02d\r\n" % i for i in range(30)))
    monkeypatch.setattr(view.emulator, "view_lines", counting)
    view.render_line(0)
    # 30 CRLF-terminated lines into a 24-row screen: row29 sits one row
    # above the trailing (blank) cursor line
    assert "row29" in view.render_line(22).text
    assert len(calls) == 1
    view.scroll_by(1)
    view.render_line(22)
    assert len(calls) == 2
    assert "row28" in view.render_line(22).text


def test_grid_snapshot_invalidates_after_resize(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A grid resize drops the cached snapshot (new geometry, new rows)."""
    view, calls, counting = _snapshot_view()
    view.emulator = TerminalEmulator(40, 10)
    view.emulator.feed(b"alpha\r\nbeta")
    monkeypatch.setattr(view.emulator, "view_lines", counting)
    view.render_line(0)
    assert len(calls) == 1
    # Unmounted widget: the 80x24 fallback size applies, differing from
    # the 40x10 emulator, so on_resize actually resizes the grid.
    view.on_resize()
    view.render_line(0)
    assert len(calls) == 2
    assert (view.emulator.cols, view.emulator.rows) == (80, 24)


def test_grid_snapshot_invalidates_after_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Shell exit refreshes the grid (dead message paints on fresh data)."""
    view, calls, counting = _snapshot_view()
    monkeypatch.setattr(view.emulator, "view_lines", counting)
    view.render_line(0)
    assert len(calls) == 1
    view._on_exit(3)
    view.render_line(0)
    assert len(calls) == 2
    # the dead message paints on the last row of the grid
    assert "exit code 3" in view.render_line(23).text


# --- output coalescing (plan-b P9) -------------------------------------------


def _coalescing_view(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[TerminalView, list[Callable[[], None]]]:
    """A view whose ``call_after_refresh`` captures callbacks without running.

    ``is_attached`` is patched to ``True`` so ``_on_output`` takes the
    scheduling path instead of the synchronous unmounted fallback.
    """
    view = TerminalView(cast(Any, None))
    scheduled: list[Callable[[], None]] = []
    monkeypatch.setattr(
        TerminalView, "is_attached", property(lambda self: True)
    )
    monkeypatch.setattr(
        view, "call_after_refresh", scheduled.append, raising=False
    )
    return view, scheduled


def test_output_chunks_coalesce_into_one_drain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Multiple chunks buffer up, then one drain parses their concatenation."""
    view, scheduled = _coalescing_view(monkeypatch)
    view._on_output(b"alpha\r\n")
    view._on_output(b"beta\r\n")
    view._on_output(b"gamma")
    # Nothing reached the emulator while the drain is still pending.
    assert "alpha" not in _text(view.emulator)
    assert len(scheduled) == 1
    scheduled[0]()
    assert "alpha\nbeta\ngamma" in _text(view.emulator)
    assert not view._output_buffer
    assert not view._drain_scheduled


def test_coalesced_result_matches_per_chunk_feeding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The coalesced parse equals feeding each chunk separately."""
    chunks = [b"one\r\ntwo\r\n", b"\x1b[31mred\x1b[0m\r\n", b"tail"]
    view, scheduled = _coalescing_view(monkeypatch)
    for chunk in chunks:
        view._on_output(chunk)
    scheduled[0]()
    reference = TerminalEmulator(80, 24)
    for chunk in chunks:
        reference.feed(chunk)
    assert _text(view.emulator) == _text(reference)
    assert view.emulator.cursor == reference.cursor


def test_output_buffer_overflow_drains_synchronously_without_loss(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exceeding the limit drains at once; no byte is dropped or re-fed."""
    # Shrink the limit so the test runs in milliseconds instead of seconds.
    # OUTPUT_BUFFER_LIMIT is read at runtime from the module attribute
    # (yate/editor_components/terminal.py:207), so monkeypatch works.
    small_limit = 1024
    monkeypatch.setattr("yate.editor_components.terminal.OUTPUT_BUFFER_LIMIT", small_limit)
    view, scheduled = _coalescing_view(monkeypatch)
    big = b"x" * (small_limit + 1)
    view._on_output(big)
    # The drain ran inline: nothing pending, buffer empty, all bytes parsed.
    assert not scheduled
    assert not view._output_buffer
    assert _text(view.emulator).startswith("x" * 64)
    # A following small chunk schedules normally again.
    view._on_output(b"\r\nafter")
    assert len(scheduled) == 1
    scheduled[0]()
    assert "after" in _text(view.emulator)


def test_unmounted_view_drains_output_immediately() -> None:
    """Without an attachment there is no frame to wait for: drain inline."""
    view = TerminalView(cast(Any, None))
    view._on_output(b"direct\r\nlines")
    assert "direct\nlines" in _text(view.emulator)
    assert not view._output_buffer
    assert not view._drain_scheduled


# --- render-path Style memo ---------------------------------------------------


def test_render_line_style_cache_reuses_one_object_per_cell_state() -> None:
    """Two renders of the same row hit the memo: no growth, shared objects."""
    view = TerminalView(cast(Any, None))
    view.emulator.feed(b"\x1b[31mabc\x1b[0mabc")
    first = view.render_line(0)
    size_after_first = len(view._style_cache)
    # Two cell states on the row (red / default); the cursor cell's style
    # is rebuilt per render and never enters the memo.
    assert size_after_first == 2
    second = view.render_line(0)
    assert len(view._style_cache) == size_after_first
    # Segments with the same foreground across the two strips share one
    # Style object straight from the memo.
    first_styles = [seg.style for seg in first if seg.text.strip()]
    second_styles = [seg.style for seg in second if seg.text.strip()]
    assert len(first_styles) == 2
    assert first_styles[0] is not first_styles[1]
    assert all(a is b for a, b in zip(first_styles, second_styles))


def test_render_line_style_cache_grows_once_for_uniform_row() -> None:
    """Every cell of a uniform row maps to one key: exactly one memo entry."""
    view = TerminalView(cast(Any, None))
    view.emulator.feed(b"plain\r\n")
    assert len(view._style_cache) == 0
    view.render_line(0)
    assert len(view._style_cache) == 1


def test_style_cache_invalidates_when_theme_identity_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A distinct theme object wipes the memo; styles rebuild in its palette."""
    view = TerminalView(cast(Any, None))
    view.emulator.feed(b"plain\r\n")
    view.render_line(0)
    old_theme = view._style_cache_theme
    old_styles = list(view._style_cache.values())
    assert old_theme is not None
    assert old_styles
    # The memo is keyed on theme object identity: any theme instance other
    # than the currently active one must trigger the wholesale rebuild.
    new_theme = (
        THEMES["latte"] if old_theme is not THEMES["latte"] else THEMES["mocha"]
    )
    monkeypatch.setattr("yate.editor_components.theme.active", lambda: new_theme)
    view.render_line(0)
    assert view._style_cache_theme is new_theme
    new_styles = list(view._style_cache.values())
    assert len(new_styles) == len(old_styles)  # cleared, then refilled
    assert all(new is not old for old, new in zip(old_styles, new_styles))
    # The rebuilt style carries the new palette, not stale theme colors.
    # _cell_style passes bold/italic/underline explicitly, so the expected
    # Style must spell them out too (rich compares None vs False as unequal).
    rebuilt = next(iter(new_styles))
    assert rebuilt == Style(
        color=new_theme.fg,
        bgcolor=new_theme.bg,
        bold=False,
        italic=False,
        underline=False,
    )


def test_style_cache_stays_bounded_under_truecolor_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The memo clears at the limit: long truecolor sessions stay bounded.

    Distinct 24-bit colors mint distinct memo keys and the cache is only
    wiped on a theme change, so the size cap is what keeps an unbounded
    stream of truecolor output from growing the memo forever.
    """
    monkeypatch.setattr(
        "yate.editor_components.terminal._STYLE_CACHE_LIMIT", 4
    )
    view = TerminalView(cast(Any, None))
    view.emulator.feed(
        b"".join(f"\x1b[38;2;{r};0;0mX".encode() for r in range(8)) + b"\r\n"
    )
    view.render_line(0)
    # 8 distinct fg colors crossed the cap of 4: the memo cleared mid-row
    # and stayed small while still memoizing (not empty).
    assert 0 < len(view._style_cache) <= 4


def test_render_line_uniform_row_yields_single_text_segment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The identity run-compare keeps a uniform row in one unbroken run."""
    # Viewport wider than the 80-column grid: the row paints one text
    # segment plus one background pad -- the grid row's blank trail shares
    # the text cells' style, so nothing may split the run.
    monkeypatch.setattr(
        TerminalView, "size", property(lambda self: Size(100, 24))
    )
    view = TerminalView(cast(Any, None))
    view.emulator.feed(b"plain\r\n")
    segments = list(view.render_line(0))
    assert len(segments) == 2
    assert segments[0].text == "plain" + " " * 75
    assert segments[1].text == " " * 20

