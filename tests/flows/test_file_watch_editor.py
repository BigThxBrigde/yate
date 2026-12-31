"""Editor-level wiring tests for the file-watch flow (plan-d section 6).

The App-level lifecycle cases follow the tests/flows/test_git_flows.py
``asyncio.run`` precedent (``YateApp(...).run_test``): the poll timer is
armed on mount and dropped on unmount, and no case sleeps -- the
``set_interval`` tick (``file_watch_interval`` seconds) never fires inside
a test's lifetime, and the poll/triage behavior itself is pinned by
tests/flows/test_file_watch_flows.py.  The ``:set`` applier / ``:reload``
command cases follow the test_session_commands.py / test_set_options.py
stub-editor shape (a stub editor plus the real command registry; the flow
side is the real :class:`~yate.flows.file_watch_flows.FileWatchFlows`
over tmp_path files).
"""

# tests legitimately poke at editor/flow internals (_file_watch_timer,
# _worker):
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import gc
import warnings
from collections.abc import Coroutine
from pathlib import Path
from typing import cast

import pytest

from yate.app import YateApp
from yate.commands import SET_APPLY, register_commands
from yate.config import YateConfig
from yate.editor import Editor
from yate.editor_core import Document
from yate.flows import SpawnFn
from yate.flows.file_watch_flows import FileWatchFlows
from yate.registries import CommandRegistry
from yate.session import EditorSession
from yate.services.events import EventHub


class _SpawnLog:
    """FakeSpawn: records worker coroutines without running them."""

    def __init__(self) -> None:
        self.coros: list[Coroutine[object, object, None]] = []

    def __call__(self, worker: object, **kwargs: object) -> object:
        if asyncio.iscoroutine(worker):
            self.coros.append(cast(Coroutine[object, object, None], worker))
        return None

    def close_all(self) -> None:
        """Close the captured coroutines (never awaited in these tests)."""
        for coro in self.coros:
            coro.close()
        self.coros.clear()


class _ApplierEditor:
    """Editor stand-in with a real config plus message recording."""

    def __init__(self) -> None:
        self.config = YateConfig()
        self.notes: list[tuple[str, str]] = []

    def message(self, text: str, kind: str = "info") -> None:
        """Record one message-line output."""
        self.notes.append((text, kind))


class _ReloadEditor:
    """Editor stand-in wired to the real FileWatchFlows (for ``:reload``).

    The flow gets this stub's ``message`` / ``refresh_ui`` as the injected
    callbacks (the real editor drops them while unmounted, so a stub is
    the only way to observe the ``reloaded ...`` notice).
    """

    def __init__(self, spawn: _SpawnLog) -> None:
        self.config = YateConfig()
        self.session = EditorSession(self.config)
        self.events = EventHub()
        self.file_watch_flows = FileWatchFlows(
            self.config,
            self.session,
            self.events,
            spawn=cast(SpawnFn, spawn),
            mounted=lambda: False,
            message=self.message,
            refresh_ui=self.refresh_ui,
        )
        self.notes: list[tuple[str, str]] = []
        self.refreshes = 0

    def message(self, text: str, kind: str = "info") -> None:
        """Record one message-line output."""
        self.notes.append((text, kind))

    def refresh_ui(self) -> None:
        """Record one repaint request."""
        self.refreshes += 1


def _reload_driver() -> tuple[CommandRegistry, _ReloadEditor, _SpawnLog]:
    """Register the built-in commands against a :class:`_ReloadEditor`."""
    spawn = _SpawnLog()
    editor = _ReloadEditor(spawn)
    registry = CommandRegistry()
    register_commands(registry, cast(Editor, editor))
    return registry, editor, spawn


# --- App-level lifecycle (test_git_flows.py asyncio.run precedent) ---------


def test_on_mount_arms_file_watch_timer_when_enabled() -> None:
    """Mount arms the poll timer; unmount stops it and closes the flow.

    The unmount chain stops the timer first and then runs the flow's
    ``close()``, so a same-batch sweep is cancelled before its first step:
    zero ``never awaited`` RuntimeWarnings survive the app teardown.
    """

    async def scenario() -> None:
        app = YateApp()
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            editor = app.editor
            assert editor.config.file_watch is True
            assert editor._file_watch_timer is not None
        assert editor._file_watch_timer is None
        assert editor.file_watch_flows._worker is None

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        asyncio.run(scenario())
        gc.collect()
    never_awaited = [
        warning
        for warning in caught
        if isinstance(warning.message, RuntimeWarning)
        and "never awaited" in str(warning.message)
    ]
    assert never_awaited == []


def test_on_mount_skips_timer_when_disabled() -> None:
    """``file_watch = False``: mount never arms the poll timer."""

    async def scenario() -> None:
        app = YateApp(config=YateConfig(file_watch=False))
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            editor = app.editor
            assert editor._file_watch_timer is None
        assert editor._file_watch_timer is None

    asyncio.run(scenario())


def test_set_file_watch_enabled_toggles_timer_and_reports(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The switch owns config, timer, the immediate poll and the message.

    Mirrors ``set_git_enabled``: disabling stops the timer, re-enabling
    re-arms it and kicks exactly one immediate ``poll`` (spied through the
    flow instance), and both transitions report ``kind="ok"``.
    """

    async def scenario() -> None:
        app = YateApp()
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            editor = app.editor
            assert editor._file_watch_timer is not None
            notes: list[tuple[str, str]] = []
            polls: list[int] = []

            def _record_message(text: str, kind: str = "info") -> None:
                notes.append((text, kind))

            def _count_poll() -> None:
                polls.append(1)

            monkeypatch.setattr(editor, "message", _record_message)
            monkeypatch.setattr(editor.file_watch_flows, "poll", _count_poll)
            editor.set_file_watch_enabled(False)
            assert editor.config.file_watch is False
            assert editor._file_watch_timer is None
            editor.set_file_watch_enabled(True)
            assert editor.config.file_watch is True
            assert editor._file_watch_timer is not None
            assert polls == [1]
            assert notes == [("file watch off", "ok"), ("file watch on", "ok")]

    asyncio.run(scenario())


def test_set_file_watch_enabled_before_mount_never_touches_app() -> None:
    """The pre-mount switch only stores the flag (mounted-guard short-circuit).

    ``self.mounted`` is False on a constructed-but-unmounted editor, so the
    arming branch never reaches ``self.app.set_interval`` (the
    ``set_git_enabled`` shape): no exception and the timer stays ``None``.
    """
    editor = YateApp().editor
    editor.set_file_watch_enabled(True)
    assert editor._file_watch_timer is None


# --- ``:set`` appliers (test_set_options.py stub-editor shape) --------------


def test_apply_file_watch_delegates_to_editor_switch() -> None:
    """``SET_APPLY["file_watch"]`` delegates to Editor.set_file_watch_enabled.

    The applier only delegates: the real editor stores the flag through its
    own switch (which also drops the confirmation message on the unmounted
    ``message()`` path -- no error, no timer arming).
    """
    editor = YateApp().editor
    SET_APPLY["file_watch"](editor, True)
    assert editor.config.file_watch is True
    assert editor._file_watch_timer is None


def test_apply_file_watch_interval_stores_and_reports() -> None:
    """``SET_APPLY["file_watch_interval"]`` stores the value and reports.

    The interval follows the ``git_poll_interval`` precedent: stored now,
    applied on the next mount, and the message says so.
    """
    editor = _ApplierEditor()
    SET_APPLY["file_watch_interval"](cast(Editor, editor), 7)
    assert editor.config.file_watch_interval == 7
    assert editor.notes == [("file watch interval: 7s (next mount)", "ok")]


# --- ``:reload`` command surface --------------------------------------------


def test_reload_command_is_registered_and_dispatches(tmp_path: Path) -> None:
    """``:reload`` re-reads the active file; the chunked variant names ``:fullload``."""
    path = tmp_path / "a.txt"
    path.write_text("v1\n", encoding="utf-8")
    registry, editor, _spawn = _reload_driver()
    doc = editor.session.open(path)
    assert doc is not None
    doc.buffer.insert_text("local")

    entry = registry.get("reload")
    assert entry is not None
    entry.func("")
    assert doc.buffer.get_text() == "v1\n"
    assert doc.modified is False
    assert editor.notes == [("reloaded a.txt", "ok")]

    # The chunked variant refuses with the :fullload pointer (the plan-c
    # case-15 semantics; here the command surface reaches the same entry).
    big = tmp_path / "big.txt"
    big.write_text("v1\n", encoding="utf-8")
    chunked_doc = Document.open_chunked(big)
    editor.session.docs.append(chunked_doc)
    editor.session.activate(chunked_doc)
    entry.func("")
    assert editor.notes[-1] == ("chunked document: run :fullload instead", "warn")


# --- ``:set`` usage line -----------------------------------------------------


def test_usage_message_lists_file_watch_options() -> None:
    """The bare ``:set`` usage line names both file-watch options.

    The usage text is derived from ``SET_OPTION_SPECS`` (no hardcoded
    option list), so the two wave-1 options appear for free; this case
    pins the derivation against regressions.
    """
    editor = _ApplierEditor()
    registry = CommandRegistry()
    register_commands(registry, cast(Editor, editor))
    entry = registry.get("set")
    assert entry is not None
    entry.func("")
    usage = " ".join(text for text, _kind in editor.notes)
    assert "file_watch=on|off" in usage
    assert "file_watch_interval=2" in usage
