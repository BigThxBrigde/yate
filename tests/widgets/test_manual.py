"""Debounce-timer lifecycle of the manual / changelog doc screen.

``MarkdownDocScreen._schedule_search`` arms an ``asyncio.TimerHandle`` whose
callback closes over the screen itself.  A query typed inside the debounce
window and then dismissed used to leave that armed handle -- and with it the
reference to the unmounted screen -- alive until it fired on its own;
``on_unmount`` now cancels it and drops the pending query.

The cases drive a real headless app through pilot and arm the timer with a
real ``Input.Changed`` message, so nothing about Textual's message pump is
stubbed.  Only the hit-rebuild itself is replaced: what is under test is *when*
the search runs, not what it paints.
"""

# tests legitimately poke at internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
from functools import partial
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch

import pytest
from textual.widgets import Input, Static

from tests.conftest import wait_until
from tests.manual_doc_fixture import MANUAL_DOC_FIXTURE
from yate.app import YateApp
from yate.editor_components import theme as yate_theme
from yate.editor_components.manual import (
    DocBody,
    MarkdownDocScreen,
    _strip_text,
    doc_rich_theme,
    render_doc_lines,
)


def test_resize_rerender_debounce_cancels_previous_timer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rapid resize events leave exactly one armed rerender timer."""

    class FakeTimer:
        def __init__(self) -> None:
            self.stopped = False

        def stop(self) -> None:
            self.stopped = True

    timers: list[FakeTimer] = []

    def fake_set_timer(*_args: object) -> FakeTimer:
        timer = FakeTimer()
        timers.append(timer)
        return timer

    def fake_body(_self: MarkdownDocScreen) -> SimpleNamespace:
        return SimpleNamespace(source="x", render_width=10)

    def fake_width(_self: MarkdownDocScreen) -> int:
        return 24

    screen = MarkdownDocScreen(kind="manual", lang="en", title="t")
    monkeypatch.setattr(MarkdownDocScreen, "_doc_body", fake_body)
    monkeypatch.setattr(MarkdownDocScreen, "_body_width", fake_width)
    monkeypatch.setattr(MarkdownDocScreen, "set_timer", fake_set_timer)

    screen._schedule_rerender()
    screen._schedule_rerender()
    assert len(timers) == 2
    assert timers[0].stopped and not timers[1].stopped


def test_theme_change_claims_the_freshest_width(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A theme repaint during a pending resize claims the newest width.

    The M9 freshness guard discards a finished render whose width no
    longer matches ``_pending_width``.  The theme path used to render at
    the stale cached width, so an in-flight resize made the guard drop
    the repaint and neither colors nor wrapping refreshed until the next
    resize (post-merge review MAJOR-1).
    """
    widths: list[int] = []

    def fake_body(_self: MarkdownDocScreen) -> SimpleNamespace:
        return SimpleNamespace(source="x", render_width=10)

    def fake_width(_self: MarkdownDocScreen) -> int:
        return 24

    def fake_worker(_self: MarkdownDocScreen, work: object, **_kw: object) -> None:
        widths.append(cast("partial[object]", work).args[0])

    screen = MarkdownDocScreen(kind="manual", lang="en", title="t")
    screen._pending_width = 40  # a resize request is in flight
    monkeypatch.setattr(MarkdownDocScreen, "_doc_body", fake_body)
    monkeypatch.setattr(MarkdownDocScreen, "_body_width", fake_width)
    monkeypatch.setattr(MarkdownDocScreen, "run_worker", fake_worker)

    screen._on_theme_change()

    assert widths == [24]  # rendered at the freshest laid-out width
    assert screen._pending_width == 24  # and claimed, so the guard keeps it


def _install_search_spy(
    monkeypatch: pytest.MonkeyPatch, calls: list[str]
) -> None:
    """Replace the hit rebuild with a recorder of the queries it received."""

    def _run_search(_screen: MarkdownDocScreen, query: str) -> None:
        calls.append(query)

    monkeypatch.setattr(MarkdownDocScreen, "_run_search", _run_search)


def test_dismiss_within_debounce_window_leaves_no_pending_timer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """escape inside the debounce window cancels the armed timer.

    Without ``on_unmount`` the handle stayed on the loop and kept the
    dismissed screen reachable; the ``is_attached`` guard inside the flush
    made the late callback harmless but the reference outlived it anyway.
    """
    calls: list[str] = []
    _install_search_spy(monkeypatch, calls)

    async def scenario() -> None:
        app = YateApp()
        with patch(
            "yate.editor_components.manual.load_doc_markdown",
            return_value=MANUAL_DOC_FIXTURE,
        ):
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                await pilot.press("f8")
                await pilot.pause()
                screen = app.screen
                assert isinstance(screen, MarkdownDocScreen)
                loading = screen.query_one("#doc-loading", Static)
                # same worker-race guard as the sibling manual tests: the
                # document is read and parsed in a background thread
                assert await wait_until(
                    pilot, lambda: not loading.display, timeout=15.0
                )

                # Arm the debounce far beyond this test's lifetime (the same
                # determinism trick as tests/widgets/test_app_render.py): with 0.12s a
                # loaded runner can spend longer than that between the escape
                # key and on_unmount, so the timer legitimately fires while the
                # screen is still mounted and the silent-callback assertion
                # below fails for a scheduling reason, not a product one.
                monkeypatch.setattr(screen, "_SEARCH_DEBOUNCE_S", 30.0)

                field = screen.query_one("#doc-search-input", Input)
                # one Input.Changed arms the debounce exactly like a
                # keystroke does -- the field is deliberately left unfocused
                screen.post_message(Input.Changed(field, "exit"))
                await pilot.pause()
                assert screen._search_timer is not None

                # with the bar unfocused, escape reaches the screen's own
                # dismiss binding and closes the viewer itself
                await pilot.press("escape")
                # Textual retires the popped screen in a background task: poll
                # for the full retirement instead of assuming one pause is
                # enough, then let any in-flight messages settle while the
                # screen is already popped -- a straggler Input.Changed that
                # lands after the cancel must not re-arm the timer
                assert await wait_until(
                    pilot, lambda: screen not in app.screen_stack, timeout=5.0
                )
                await pilot.pause()
                assert await wait_until(
                    pilot, lambda: screen._search_timer is None, timeout=5.0
                )
                assert screen._pending_query is None
                # ... and the cancelled callback never runs.  The arm is 30s,
                # so a straggler cannot fire the timer by itself: only a lost
                # cancel can make this fail.
                await pilot.pause(MarkdownDocScreen._SEARCH_DEBOUNCE_S * 5)
                assert calls == []
                assert screen._search_timer is None  # nothing re-armed it

    asyncio.run(scenario())


def test_search_within_debounce_window_runs_when_screen_stays_mounted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reverse path: the teardown must not kill a live debounce timer."""
    calls: list[str] = []
    _install_search_spy(monkeypatch, calls)

    async def scenario() -> None:
        app = YateApp()
        with patch(
            "yate.editor_components.manual.load_doc_markdown",
            return_value=MANUAL_DOC_FIXTURE,
        ):
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                await pilot.press("f8")
                await pilot.pause()
                screen = app.screen
                assert isinstance(screen, MarkdownDocScreen)
                loading = screen.query_one("#doc-loading", Static)
                assert await wait_until(
                    pilot, lambda: not loading.display, timeout=15.0
                )

                field = screen.query_one("#doc-search-input", Input)
                # A single pilot.pause() races the message pump on a loaded
                # runner, and the default 0.12 s window can fire before the
                # assertion sees the armed handle.  Widen the window and poll
                # both transitions instead of betting on one pause.
                monkeypatch.setattr(screen, "_SEARCH_DEBOUNCE_S", 2.0)
                screen.post_message(Input.Changed(field, "exit"))
                assert await wait_until(
                    pilot, lambda: screen._search_timer is not None, timeout=5.0
                )

                # the live timer must fire while the screen stays mounted
                assert await wait_until(
                    pilot, lambda: calls == ["exit"], timeout=5.0
                )
                assert screen in app.screen_stack
                # the callback clears its own handle before flushing
                assert screen._search_timer is None

    asyncio.run(scenario())


def test_fire_search_flushed_immediately_still_works(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """enter flushes the pending query synchronously and still runs it once."""
    calls: list[str] = []
    _install_search_spy(monkeypatch, calls)

    async def scenario() -> None:
        app = YateApp()
        with patch(
            "yate.editor_components.manual.load_doc_markdown",
            return_value=MANUAL_DOC_FIXTURE,
        ):
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                await pilot.press("f8")
                await pilot.pause()
                screen = app.screen
                assert isinstance(screen, MarkdownDocScreen)
                loading = screen.query_one("#doc-loading", Static)
                assert await wait_until(
                    pilot, lambda: not loading.display, timeout=15.0
                )

                field = screen.query_one("#doc-search-input", Input)
                # typing and enter are posted back to back so the submit is
                # guaranteed to land inside the debounce window: four real
                # pilot key presses already overrun the 0.12 s window on a
                # loaded box, which would silently exercise the timer path
                screen.post_message(Input.Changed(field, "exit"))
                screen.post_message(Input.Submitted(field, "exit"))
                await pilot.pause()

                # the submit flushed the armed timer instead of waiting it out
                assert calls == ["exit"]
                assert screen._search_timer is None
                await pilot.pause(MarkdownDocScreen._SEARCH_DEBOUNCE_S * 5)
                assert calls == ["exit"]

    asyncio.run(scenario())


# --- loading fallback ----------------------------------------------------------


def test_unreadable_manual_degrades_to_an_error_row() -> None:
    """A read error of any kind degrades to an error row, never a hang.

    The loader worker runs with ``exit_on_error=False``: an exception
    escaping ``_load_doc`` would silently retire the worker and leave the
    loading line up forever -- a non-OSError like ``UnicodeDecodeError``
    used to do exactly that.
    """
    async def scenario() -> None:
        app = YateApp()
        with patch(
            "yate.editor_components.manual.load_doc_markdown",
            side_effect=UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad"),
        ):
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                await pilot.press("f8")
                await pilot.pause()
                screen = app.screen
                assert isinstance(screen, MarkdownDocScreen)
                loading = screen.query_one("#doc-loading", Static)
                assert await wait_until(
                    pilot, lambda: not loading.display, timeout=15.0
                )
                body = screen.query_one("#doc-md", DocBody)
                assert "failed to load" in body.source
                # the viewer is still up: no crash, no stuck loading line
                assert screen in app.screen_stack

    asyncio.run(scenario())


# --- rendering (pure, no app) -------------------------------------------------


def test_render_doc_lines_keeps_the_markdown_structure() -> None:
    """Headings, emphasis and table borders survive the one-shot render."""
    source = (
        "# Title\n\n"
        "plain **bold** text\n\n"
        "| a | b |\n| - | - |\n| 1 | 2 |\n"
    )
    rows = render_doc_lines(source, 40, active=yate_theme.active())

    text = "\n".join(_strip_text(row) for row in rows)
    assert "Title" in text
    assert "bold" in text
    # box-drawing borders: any glyph past the ASCII range (the exact code point
    # depends on Rich's table style, so pin the presence, not the glyph)
    assert any(ord(char) > 0x2000 for char in text)
    # every row fits the width it was rendered for: search hits are indexed
    # per row, so a row wider than the body would re-wrap and move them
    assert all(row.cell_length <= 40 for row in rows)


def test_render_doc_lines_wraps_to_the_requested_width() -> None:
    """A paragraph longer than the width occupies more than one row."""
    source = "word " * 40
    narrow = render_doc_lines(source, 20, active=yate_theme.active())
    wide = render_doc_lines(source, 80, active=yate_theme.active())
    assert len(narrow) > len(wide)
    assert all(row.cell_length <= 20 for row in narrow)


def test_doc_rich_theme_colors_headings_from_the_active_palette() -> None:
    """The Rich theme binds Rich's markdown style names to yate colors."""
    active = yate_theme.active()
    rich_theme = doc_rich_theme(active)

    heading = rich_theme.styles["markdown.h1"]
    assert heading.color is not None
    assert heading.color.get_truecolor().hex.lower() == active.accent2.lower()
    assert heading.bold
    code = rich_theme.styles["markdown.code_block"]
    assert code.bgcolor is not None
    assert code.bgcolor.get_truecolor().hex.lower() == active.panel.lower()
