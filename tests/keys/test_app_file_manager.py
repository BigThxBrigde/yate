"""App-level pilot tests for the file manager L4 wiring (plan-f).

Covers the three entry points end to end -- the ``alt+shift+f`` chord,
the ``:file-manager`` command and the ``--file-manager`` startup flag --
plus the fullscreen exit, the Q1 dirty gate and the CLI argument rules.
"""

# tests legitimately poke at internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path
from typing import override
from unittest.mock import MagicMock, patch

import pytest

from yate.app import YateApp
from yate.cli import build_parser, main
from yate.editor_components.commandline import MESSAGE_COLORS
from yate.editor_components.file_manager.screen import FileManagerScreen
from yate.keymaps.base import parse_key
from yate.keymaps.vim import VimKeymap
from yate.keymaps.vsc import VscKeymap
from yate.services.workspace import Entry
from tests.conftest import wait_until


class ProbeApp(YateApp):
    """Capture the last pre-first-paint state for the startup probe."""

    first_frame_welcome: bool | None = None
    first_frame_screens: list[str] | None = None

    @override
    async def on_mount(self) -> None:
        await super().on_mount()
        view = self.editor.panes.active_view
        self.first_frame_welcome = bool(view is not None and view._welcome_active())
        self.first_frame_screens = [s.__class__.__name__ for s in self.screen_stack]


def test_alt_shift_f_opens_overlay_and_esc_restores(tmp_path: Path) -> None:
    """The chord opens the overlay; esc closes it and refocuses the editor."""

    async def scenario() -> None:
        app = YateApp(target=tmp_path)
        async with app.run_test(size=(120, 36)) as pilot:
            view = app.editor.panes.active_view
            assert view is not None
            await pilot.press("alt+shift+f")
            assert await wait_until(
                pilot, lambda: isinstance(app.screen, FileManagerScreen)
            )
            await pilot.press("escape")
            assert await wait_until(pilot, lambda: len(app.screen_stack) == 1)
            assert await wait_until(pilot, lambda: app.focused is view)

    asyncio.run(scenario())


def test_command_file_manager_opens_overlay(tmp_path: Path) -> None:
    """The :file-manager command entry opens the same overlay."""

    async def scenario() -> None:
        app = YateApp(target=tmp_path)
        async with app.run_test(size=(120, 36)) as pilot:
            entry = app.editor.commands.get("file-manager")
            assert entry is not None
            entry.func("")
            assert await wait_until(
                pilot, lambda: isinstance(app.screen, FileManagerScreen)
            )
            await pilot.press("escape")
            assert await wait_until(pilot, lambda: len(app.screen_stack) == 1)

    asyncio.run(scenario())


def test_action_file_manager_registered_in_both_keymaps() -> None:
    """Both keymaps bind <alt-shift-f> to the file_manager action."""

    raw = parse_key("<alt-shift-f>")
    for keymap in (VscKeymap(), VimKeymap()):
        binding = keymap.lookup(raw)
        assert binding is not None
        assert binding.action == "file_manager"
    # the action itself resolves against the builtin table (R7 load)
    app = YateApp()
    assert app.editor.actions.get("file_manager") is not None


def test_fullscreen_startup_pushes_file_manager_screen(tmp_path: Path) -> None:
    """--file-manager startup pushes the fullscreen screen after mount."""

    async def scenario() -> None:
        app = YateApp(target=tmp_path, file_manager_dir=tmp_path)
        async with app.run_test(size=(120, 36)) as pilot:
            assert await wait_until(
                pilot, lambda: isinstance(app.screen, FileManagerScreen)
            )
            screen = app.screen
            assert isinstance(screen, FileManagerScreen)
            assert screen.has_class("fullscreen")

    asyncio.run(scenario())


def test_fullscreen_open_file_switches_workspace(tmp_path: Path) -> None:
    """Opening a file fullscreen pops the screen and switches the workspace."""

    async def scenario() -> None:
        # a root-level dir keeps the dirs-first listing two rows deep; the
        # opened file's parent (tmp_path) becomes the new workspace root
        sub = tmp_path / "sub"
        sub.mkdir()
        file = tmp_path / "a.txt"
        file.write_text("hi\n", encoding="utf-8")
        app = YateApp(target=tmp_path, file_manager_dir=tmp_path)
        async with app.run_test(size=(120, 36)) as pilot:
            assert await wait_until(
                pilot, lambda: isinstance(app.screen, FileManagerScreen)
            )
            screen = app.screen
            assert isinstance(screen, FileManagerScreen)

            def _listing_ready() -> bool:
                # query (not query_one): under load the predicate can run
                # between the screen push and the list composing, and
                # _cursor_path would raise NoMatches instead of None.
                if not screen.query("#file-manager-list"):
                    return False
                return screen._cursor_path() is not None

            # wait for the listing, then for the restored cursor row
            assert await wait_until(pilot, _listing_ready)
            # entries are sorted dirs-first: j moves onto a.txt, enter opens
            await pilot.press("j")
            assert await wait_until(pilot, lambda: screen._cursor_path() == file)
            await pilot.press("enter")
            assert await wait_until(
                pilot,
                lambda: len(app.screen_stack) == 1
                and app.editor.session.doc.path == file,
            )
            assert app.editor.workspace.root == tmp_path

    asyncio.run(scenario())


def test_restore_index_skips_removed_list_pane(tmp_path: Path) -> None:
    """A deferred restore bails when the list pane is pruned before the screen."""

    async def scenario() -> None:
        (tmp_path / "a.txt").write_text("hi\n", encoding="utf-8")
        app = YateApp(target=tmp_path, file_manager_dir=tmp_path)
        async with app.run_test(size=(120, 36)) as pilot:
            assert await wait_until(
                pilot, lambda: isinstance(app.screen, FileManagerScreen)
            )
            screen = app.screen
            assert isinstance(screen, FileManagerScreen)
            assert await wait_until(pilot, lambda: screen._cursor_path() is not None)
            list_view = screen.query_one("#file-manager-list")
            await list_view.remove()
            assert screen.is_attached
            screen._restore_index(0)

    asyncio.run(scenario())


def test_screen_refresh_git_colors_noop_after_pop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git repaints are no-ops after pop, at both the screen and flow layer."""

    async def scenario() -> None:
        a_file = tmp_path / "a.txt"
        a_file.write_text("hi\n", encoding="utf-8")
        app = YateApp(target=tmp_path, file_manager_dir=tmp_path)
        async with app.run_test(size=(120, 36)) as pilot:
            assert await wait_until(
                pilot, lambda: isinstance(app.screen, FileManagerScreen)
            )
            screen = app.screen
            assert isinstance(screen, FileManagerScreen)
            assert screen.is_attached is True
            # Non-empty entries make the skip attributable to the detached
            # guard rather than an empty listing.
            screen._entries = [Entry(a_file, "a.txt", False)]
            screen._stats = {}
            rows_before = list(screen._rows)

            await app.pop_screen()
            await pilot.pause()
            # Textual keeps is_mounted true after pop; only is_attached flips.
            assert screen.is_mounted is True and screen.is_attached is False

            # Install probes after detach: the pop's own pending Highlighted
            # events are legitimate DOM queries, not stale-screen repaints.
            def forbid_query(*args: object, **kwargs: object) -> None:
                raise AssertionError("detached screen must not query the DOM")

            monkeypatch.setattr(screen, "query_one", forbid_query)
            calls: list[str] = []

            def record_render(**kwargs: object) -> None:
                calls.append("render")

            monkeypatch.setattr(screen, "_render_list", record_render)
            monkeypatch.setattr(screen, "_refresh_status", lambda: calls.append("status"))

            screen.refresh_git_colors()
            app.editor.file_manager_flows._screen = screen
            app.editor.file_manager_flows.refresh_git_colors()

            assert calls == []
            assert screen._rows == rows_before

    asyncio.run(scenario())


def test_fullscreen_open_dir_sets_root(tmp_path: Path) -> None:
    """A marked directory handed to open_selected becomes the workspace root.

    A plain enter on a directory only navigates into it (lf semantics), so
    the entry is marked first to exercise the open_selected path.
    """

    async def scenario() -> None:
        sub = tmp_path / "sub"
        sub.mkdir()
        app = YateApp(target=tmp_path, file_manager_dir=tmp_path)
        async with app.run_test(size=(120, 36)) as pilot:
            assert await wait_until(
                pilot, lambda: isinstance(app.screen, FileManagerScreen)
            )
            screen = app.screen
            assert isinstance(screen, FileManagerScreen)
            # wait for the listing and the cursor on the lone directory
            assert await wait_until(pilot, lambda: screen._cursor_path() == sub)
            await pilot.press("space")
            await pilot.press("enter")
            assert await wait_until(
                pilot,
                lambda: app.editor.workspace.root == sub
                and app.editor.explorer_tree.root.data == sub,
            )
            assert len(app.screen_stack) == 1

    asyncio.run(scenario())


def test_fullscreen_q_exits_app(tmp_path: Path) -> None:
    """``q`` in the fullscreen form exits the app through the bound verb.

    Observable face (Textual 8.2.8): ``App.exit()`` records the quit
    synchronously (``app._exit`` / ``app.return_code``) and then the app
    shuts down, so the test pumps until ``app.is_running`` turns False.
    """

    async def scenario() -> None:
        app = YateApp(target=tmp_path, file_manager_dir=tmp_path)
        async with app.run_test(size=(120, 36)) as pilot:
            assert await wait_until(
                pilot, lambda: isinstance(app.screen, FileManagerScreen)
            )
            await pilot.press("q")
            assert app._exit is True
            for _ in range(5):
                with contextlib.suppress(Exception):
                    await pilot.pause()
                if not app.is_running:
                    break
            assert app._exception is None
        assert app.return_code == 0

    asyncio.run(scenario())


def test_dirty_blocks_switch_and_reports(tmp_path: Path) -> None:
    """A dirty buffer refuses the switch: warn on the message line, no root change."""

    async def scenario() -> None:
        file = tmp_path / "a.txt"
        file.write_text("x\n", encoding="utf-8")
        app = YateApp(target=tmp_path)
        async with app.run_test(size=(120, 36)) as pilot:
            app.editor.document_flows.open_path(file)
            await pilot.pause()
            assert app.editor.session.doc.path == file
            # dirty the buffer with one keystroke
            await pilot.press("x")
            assert app.editor.session.doc.modified
            root_before = app.editor.workspace.root
            await pilot.press("alt+shift+f")
            assert await wait_until(
                pilot, lambda: isinstance(app.screen, FileManagerScreen)
            )
            screen = app.screen
            assert isinstance(screen, FileManagerScreen)
            # wait for the listing: the file is the lone entry under the cursor
            assert await wait_until(pilot, lambda: screen._cursor_path() == file)
            await pilot.press("enter")
            # the screen dismisses itself first (Q1 fire-and-forget), then
            # the refused switch leaves its warning on the message line
            assert await wait_until(pilot, lambda: len(app.screen_stack) == 1)
            message = app.editor.prompt_bar._message
            assert message is not None
            assert "unsaved" in message[0]
            assert app.editor.workspace.root == root_before

    asyncio.run(scenario())


def test_cli_flag_mutually_exclusive_with_path(tmp_path: Path) -> None:
    """--file-manager and the positional PATH cannot be combined."""

    for argv in (
        ["--file-manager", "somewhere", "other"],
        ["other", "--file-manager", "somewhere"],
    ):
        with (
            patch("yate.logs.crash.install"),
            pytest.raises(SystemExit) as ctx,
        ):
            main(argv)
        assert ctx.value.code == 2


def test_cli_file_manager_defaults_to_cwd() -> None:
    """Bare --file-manager resolves to "." (cwd); a value passes through."""

    args = build_parser().parse_args(["--file-manager"])
    assert args.file_manager == "."
    args = build_parser().parse_args(["--file-manager", "some/dir"])
    assert args.file_manager == "some/dir"
    # the positional alone leaves the flag untouched
    args = build_parser().parse_args(["pos"])
    assert args.file_manager is None
    assert args.path == "pos"


def test_fullscreen_startup_rejects_non_directory(tmp_path: Path) -> None:
    """--file-manager on a file path reports the error and opens no screen."""

    async def scenario() -> None:
        file = tmp_path / "a.txt"
        file.write_text("x\n", encoding="utf-8")
        app = YateApp(target=tmp_path, file_manager_dir=file)
        async with app.run_test(size=(120, 36)) as pilot:
            assert await wait_until(
                pilot,
                lambda: app.editor.prompt_bar._message is not None
                and "not a directory" in app.editor.prompt_bar._message[0],
            )
            assert not isinstance(app.screen, FileManagerScreen)
            message = app.editor.prompt_bar._message
            assert message is not None
            assert str(file) in message[0]
            # the report rides the error level (red theme attr)
            assert message[1] == MESSAGE_COLORS["error"]

    asyncio.run(scenario())


def test_file_manager_startup_non_directory_first_frame_is_base_screen(
    tmp_path: Path,
) -> None:
    """A non-directory --file-manager path keeps the base screen first frame."""
    async def scenario() -> None:
        file = tmp_path / "a.txt"
        file.write_text("x\n", encoding="utf-8")
        app = ProbeApp(file_manager_dir=file)
        async with app.run_test(size=(120, 36)) as pilot:
            # the invalid path pushes no screen: the first visible frame is
            # still the base screen (welcome suppressed by the constructor).
            assert app.first_frame_screens == ["Screen"]
            assert app.first_frame_welcome is False
            assert await wait_until(
                pilot,
                lambda: app.editor.prompt_bar._message is not None
                and "not a directory" in app.editor.prompt_bar._message[0],
            )
            assert not isinstance(app.screen, FileManagerScreen)
            message = app.editor.prompt_bar._message
            assert message is not None
            assert str(file) in message[0]
            assert message[1] == MESSAGE_COLORS["error"]

    asyncio.run(scenario())


def test_cli_file_manager_rejects_diff_combination() -> None:
    """--file-manager cannot be combined with --diff."""

    _expect_file_manager_cli_error(
        ["-u", "NONE", "--file-manager", "--diff", "a", "b"]
    )


def test_cli_file_manager_rejects_hex_combination() -> None:
    """--file-manager cannot be combined with --hex."""

    _expect_file_manager_cli_error(["-u", "NONE", "--file-manager", "--hex", "x"])


def _expect_file_manager_cli_error(argv: list[str]) -> None:
    """main() rejects *argv* through ``parser.error`` (exit code 2).

    ``YateApp`` is replaced by a mock so the pre-fix (red) state -- where
    validation passes and ``main()`` would launch the TUI -- fails the
    assertion instead of opening a real terminal app.
    """
    with (
        patch("yate.app.YateApp", MagicMock()),
        patch("yate.logs.crash.install"),
        pytest.raises(SystemExit) as ctx,
    ):
        main(argv)
    assert ctx.value.code == 2


@pytest.mark.parametrize("form", ["bare", "with-path"])
def test_file_manager_startup_no_positional_target_has_no_welcome_first_frame(
    tmp_path: Path, form: str
) -> None:
    """The first visible frame is the fullscreen file manager, never the
    blank base screen or the welcome page.
    """
    async def scenario() -> None:
        fm_dir = Path.cwd() if form == "bare" else tmp_path / "fm"
        if form == "with-path":
            fm_dir.mkdir()
        app = ProbeApp(file_manager_dir=fm_dir)
        async with app.run_test(size=(120, 36)):
            assert app.first_frame_screens == ["Screen", "FileManagerScreen"]
            assert app.first_frame_welcome is False
            # the FM screen is already the stack top at first paint: no
            # wait_until needed here (the deferred handoff would still show
            # the bare Screen at this point).
            screen = app.screen
            assert isinstance(screen, FileManagerScreen)
            assert screen.has_class("fullscreen")
            assert app.editor.session.welcome_visible is False

    asyncio.run(scenario())


def test_normal_startup_keeps_welcome_active() -> None:
    """A plain startup keeps the welcome page active on the seeded buffer."""
    async def scenario() -> None:
        app = YateApp()
        assert app.editor.session.welcome_visible is True
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            assert view._welcome_active() is True
            assert len(app.screen_stack) == 1

    asyncio.run(scenario())


def test_file_manager_startup_welcome_verbs_still_work(tmp_path: Path) -> None:
    """Construct-time suppression leaves :welcome and :enew semantics intact."""
    async def scenario() -> None:
        app = YateApp(file_manager_dir=tmp_path)
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause()
            assert app.editor.session.welcome_visible is False
            app.editor.document_flows.show_welcome()
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            assert app.editor.session.welcome_visible is True
            assert view._welcome_active() is True
            app.editor.document_flows.new_buffer()
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            assert app.editor.session.welcome_visible is False
            assert view._welcome_active() is False

    asyncio.run(scenario())
