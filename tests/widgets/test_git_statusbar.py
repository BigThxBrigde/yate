"""L2 status-bar git segment (git-integration wave-2 plan-c).

The bar pulls its git chip payload from an injected ``git_segment``
callable (the same pull-model precedent as ``recording_label``).  Tests
construct a fresh, unmounted ``StatusBar`` over the concrete collaborators
of a running ``YateApp`` status bar (the pattern
``tests/widgets/test_macro_statusbar.py`` uses); the rendered content is read
through ``bar.render()`` (a Textual :class:`~textual.content.Content`,
whose spans carry rich styles), so the dirty dot's color is asserted as a
hex string.
"""

# tests legitimately poke at bar internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import pytest
from rich.console import RenderableType
from textual.color import Color as TextualColor
from textual.content import Content
from textual.style import Style as TextualStyle

from yate.app import YateApp
from yate.editor_components import theme
from yate.editor_components.icons import BRANCH, DOT
from yate.editor_components.statusbar import StatusBar
from yate.services.git import GitSegment


def _target(tmp_path: Path, name: str) -> Path:
    """A single-line scratch file for a ``YateApp`` target."""
    path = tmp_path / name
    path.write_text("x\n", encoding="utf-8")
    return path


def _render(bar: StatusBar) -> Content:
    """Render the bar and narrow the result to a Textual Content."""
    rendered = bar.render()
    assert isinstance(rendered, Content)
    return rendered


def _span_color_hex(span_style: object) -> str:
    """The foreground hex of one span style (``""`` when absent).

    Textual renders into its own :class:`~textual.style.Style` whose
    foreground is a :class:`~textual.color.Color` (``.hex`` is uppercase).
    """
    if not isinstance(span_style, TextualStyle):
        return ""
    fg = span_style.foreground
    if not isinstance(fg, TextualColor):
        return ""
    return str(fg.hex).lower()


def _dot_hexes(rendered: Content) -> list[str]:
    """Foreground hexes of every `` {DOT}`` span in the rendered bar."""
    return [
        _span_color_hex(span.style)
        for span in rendered.spans
        if rendered.plain[span.start : span.end] == f" {DOT}"
    ]


def test_statusbar_git_segment_renders_branch_and_dirty(
    tmp_path: Path,
) -> None:
    """A dirty ``GitSegment`` paints ``BRANCH main`` plus a yellow dot."""
    t = theme.active()

    async def scenario() -> None:
        target = _target(tmp_path, "dirty.txt")
        app = YateApp(target=target)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            real = app.editor.status_bar
            bar = StatusBar(
                real.session, real.lsp, real.keymaps, real.prompt,
                git_segment=lambda: GitSegment("main", True),
            )
            bar.refresh_status()
            rendered = _render(bar)
            assert BRANCH in rendered.plain
            assert "main" in rendered.plain
            assert DOT in rendered.plain
            branch_start = rendered.plain.find(f" {BRANCH} main")
            assert branch_start >= 0
            branch_hexes = [
                _span_color_hex(span.style)
                for span in rendered.spans
                if span.start <= branch_start < span.end
            ]
            assert branch_hexes
            assert t.on_accent in branch_hexes
            dot_hexes = _dot_hexes(rendered)
            assert dot_hexes, "dirty dot missing"
            assert t.yellow in dot_hexes

    asyncio.run(scenario())


def test_statusbar_git_segment_clean_uses_green(tmp_path: Path) -> None:
    """A clean ``GitSegment`` paints the dot green instead of yellow."""
    t = theme.active()

    async def scenario() -> None:
        target = _target(tmp_path, "clean.txt")
        app = YateApp(target=target)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            real = app.editor.status_bar
            bar = StatusBar(
                real.session, real.lsp, real.keymaps, real.prompt,
                git_segment=lambda: GitSegment("dev", False),
            )
            bar.refresh_status()
            rendered = _render(bar)
            assert "dev" in rendered.plain
            dot_hexes = _dot_hexes(rendered)
            assert dot_hexes, "clean dot missing"
            assert t.green in dot_hexes
            assert t.yellow not in dot_hexes

    asyncio.run(scenario())


def test_statusbar_no_git_segment_renders_unchanged(tmp_path: Path) -> None:
    """A ``None`` provider matches a bar built with no provider at all."""

    async def scenario() -> None:
        target = _target(tmp_path, "none.txt")
        app = YateApp(target=target)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            real = app.editor.status_bar
            with_none = StatusBar(
                real.session, real.lsp, real.keymaps, real.prompt,
                git_segment=lambda: None,
            )
            bare = StatusBar(real.session, real.lsp, real.keymaps, real.prompt)
            with_none.refresh_status()
            bare.refresh_status()
            assert _render(with_none).plain == str(bare.render())

    asyncio.run(scenario())


def test_statusbar_git_provider_raises_degrades_silently(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A raising provider is logged, hidden, and never crashes the bar."""

    def boom() -> GitSegment | None:
        raise RuntimeError("boom")

    # The yate logger tree sets propagate = False; re-enable it for caplog.
    monkeypatch.setattr(logging.getLogger("yate"), "propagate", True)
    caplog.set_level(logging.DEBUG, logger="yate")

    async def scenario() -> None:
        target = _target(tmp_path, "boom.txt")
        app = YateApp(target=target)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            real = app.editor.status_bar
            bar = StatusBar(
                real.session, real.lsp, real.keymaps, real.prompt,
                git_segment=boom,
            )
            bar.refresh_status()
            rendered = _render(bar)
            assert BRANCH not in rendered.plain
            assert DOT not in rendered.plain
            # a healthy provider still repaints after a failed pull
            bar.git_segment = lambda: GitSegment("main", True)
            bar.refresh_status()
            assert "main" in _render(bar).plain

    asyncio.run(scenario())
    assert "status git segment provider failed" in caplog.text


def test_statusbar_git_fingerprint_skips_rebuild(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unchanged git segment keeps the fingerprint and skips the update."""

    async def scenario() -> None:
        target = _target(tmp_path, "frozen.txt")
        app = YateApp(target=target)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            real = app.editor.status_bar
            bar = StatusBar(
                real.session, real.lsp, real.keymaps, real.prompt,
                git_segment=lambda: GitSegment("main", True),
            )
            bar.refresh_status()
            fingerprint = bar._last_fingerprint
            assert fingerprint is not None
            counts = {"n": 0}
            real_update = bar.update

            def counting(renderable: RenderableType) -> None:
                counts["n"] += 1
                real_update(renderable)

            monkeypatch.setattr(bar, "update", counting)
            bar.refresh_status()
            assert bar._last_fingerprint == fingerprint
            assert counts["n"] == 0

    asyncio.run(scenario())


def test_statusbar_git_colors_follow_theme_switch(tmp_path: Path) -> None:
    """A mounted bar repaints the git dot with the new theme's colors."""

    async def scenario() -> None:
        target = _target(tmp_path, "theme.txt")
        app = YateApp(target=target)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            bar = app.editor.status_bar
            bar.git_segment = lambda: GitSegment("main", True)
            bar.refresh_status()
            before = theme.active().yellow
            try:
                theme.set_theme("latte")
                await pilot.pause()
                rendered = _render(bar)
                assert DOT in rendered.plain
                dot_hexes = _dot_hexes(rendered)
                assert dot_hexes, "dirty dot missing after theme switch"
                assert theme.active().yellow in dot_hexes
                assert before not in dot_hexes
            finally:
                theme.set_theme("mocha")

    asyncio.run(scenario())
