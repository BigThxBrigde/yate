"""Manual / markdown doc headless Textual UI tests (run via pilot, no real terminal)."""

# tests legitimately poke at internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import Any, cast
from unittest.mock import patch
import pytest
from yate.app import YateApp
from yate.editor_components.manual import DocBody, MarkdownDocScreen
from tests.conftest import wait_until
from tests.manual_doc_fixture import MANUAL_DOC_FIXTURE

# ------------------------------------------------------ manual / markdown doc


def test_f8_opens_manual_and_esc_closes() -> None:
    from textual.widgets import Static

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
                assert isinstance(app.screen, MarkdownDocScreen)
                md = app.screen.query_one("#doc-md", DocBody)
                loading = app.screen.query_one("#doc-loading", Static)
                # the markdown worker reads/parses off the loop; poll until the
                # load completes before asserting content -- a loaded CI box can
                # still be mid-read after the first pause (asserting the source
                # immediately once raced as '' != manual there)
                assert await wait_until(
                    pilot, lambda: not loading.display, timeout=15.0
                )
                # F8 loads the injected fixture document
                assert md.source == MANUAL_DOC_FIXTURE
                # the viewer follows the active yate theme via the bridge -- no
                # per-screen theme switch happens
                assert app.theme == "yate-mocha"
                # f8 again must not stack a second viewer
                await pilot.press("f8")
                await pilot.pause()
                assert len(app.screen_stack) == 2
                await pilot.press("escape")
                await pilot.pause()
                assert not isinstance(app.screen, MarkdownDocScreen)
                # ... and the theme is still yate-mocha afterwards (no restore)
                assert app.theme == "yate-mocha"

    asyncio.run(scenario())


def test_startup_selects_yate_bridge_theme() -> None:
    async def scenario() -> None:
        app = YateApp()
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            # startup defaults to the mocha yate theme -> yate-mocha bridge
            assert app.theme == "yate-mocha"
            assert app.get_theme("yate-mocha") is not None

    asyncio.run(scenario())


def test_set_theme_switches_textual_theme_and_overlay_border() -> None:
    async def scenario() -> None:
        from textual.color import Color

        from yate.editor_components import theme as yate_theme

        app = YateApp()
        try:
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                # switch to latte -> app.theme becomes yate-latte; the
                # overlay border no longer follows the accent color -- it is
                # the theme foreground at 15% alpha, resolved through the
                # textual theme bridge
                app.editor.run_command("set theme=latte")
                await pilot.pause()
                await pilot.pause()
                assert app.theme == "yate-latte"
                # open the help overlay and inspect its border color -- it
                # must be the latte foreground tint, not the accent2 mauve.
                # The border shorthand returns an Edges NamedTuple of
                # (type, Color) per side.
                await pilot.press("f1")
                await pilot.pause()
                overlay = app.screen.query_one("#overlay")
                border_color = overlay.styles.border.top[1]
                latte = app.get_theme(app.theme)
                assert latte is not None
                expected = Color.parse(latte.foreground).with_alpha(0.15)
                assert border_color.hex == expected.hex
                await pilot.press("escape")
                await pilot.pause()

                # one non-Mocha dark theme proves the border follows each
                # bridged theme's foreground
                app.editor.run_command("set theme=onedark")
                await pilot.pause()
                await pilot.pause()
                assert app.theme == "yate-onedark"
                await pilot.press("f1")
                await pilot.pause()
                overlay = app.screen.query_one("#overlay")
                border_color = overlay.styles.border.top[1]
                onedark = app.get_theme(app.theme)
                assert onedark is not None
                expected = Color.parse(onedark.foreground).with_alpha(0.15)
                assert border_color.hex == expected.hex
        finally:
            # restore the default theme even on failure: a leaked latte /
            # onedark would cascade into every later theme-sensitive test
            yate_theme.set_theme("mocha")

    asyncio.run(scenario())


def test_startup_falls_back_to_mocha_when_selected_theme_bridge_fails() -> None:
    """A yate theme with an unusable bridge must not crash startup."""
    from dataclasses import fields as dc_fields

    from yate.editor_components.theme import THEMES, Theme, set_theme

    async def scenario() -> None:
        base = THEMES["mocha"]
        d = {
            f.name: getattr(base, f.name)
            for f in dc_fields(base)
            if f.init  # skip init=False memo fields like _style_cache
        }
        d["name"] = "broken-bridge"
        d["bg"] = "#gggggg"  # invalid -> to_textual_theme raises
        # d re-uses Theme's real field names; pyright only sees dict[str, object].
        broken = Theme(**d)  # type: ignore[arg-type]
        THEMES["broken-bridge"] = broken
        try:
            app = YateApp(theme_name="broken-bridge")
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                # bridge failed for 'broken-bridge'; startup fell back to mocha
                assert app.theme == "yate-mocha"
                assert any("broken-bridge" in e for e in app.editor.config.errors)
        finally:
            THEMES.pop("broken-bridge", None)
            set_theme("mocha")

    asyncio.run(scenario())


def test_valid_custom_yate_theme_gets_working_bridge() -> None:
    from dataclasses import fields as dc_fields

    from textual.color import Color

    from yate.editor_components.theme import THEMES, Theme, set_theme

    async def scenario() -> None:
        base = THEMES["mocha"]
        d = {
            f.name: getattr(base, f.name)
            for f in dc_fields(base)
            if f.init  # skip init=False memo fields like _style_cache
        }
        d["name"] = "custom-ok"
        d["accent2"] = "#ff00ff"  # distinct: must NOT leak into overlay border
        # d re-uses Theme's real field names; pyright only sees dict[str, object].
        custom = Theme(**d)  # type: ignore[arg-type]
        THEMES["custom-ok"] = custom
        try:
            app = YateApp(theme_name="custom-ok")
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                assert app.theme == "yate-custom-ok"
                assert app.get_theme("yate-custom-ok") is not None
                # the overlay border resolves through the custom theme's
                # bridge (foreground at 15% alpha) and no longer follows
                # accent2
                await pilot.press("f1")
                await pilot.pause()
                overlay = app.screen.query_one("#overlay")
                border_color = overlay.styles.border.top[1]
                bridged = app.get_theme(app.theme)
                assert bridged is not None
                expected = Color.parse(bridged.foreground).with_alpha(0.15)
                assert border_color.hex == expected.hex
                assert border_color.hex != Color.parse("#ff00ff").hex
        finally:
            THEMES.pop("custom-ok", None)
            set_theme("mocha")

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "cmd_arg,expected_lang",
    [("zh", "zh"), ("en", "en"), ("bogus", "bogus")],
    ids=["zh", "en", "bogus-passed-through"],
)
def test_manual_command_selects_language(cmd_arg: str, expected_lang: str) -> None:
    """``:manual <arg>`` routes the requested language to the loader.

    The loader stub records ``(kind, lang)`` -- a fixed ``return_value``
    used to hide exactly this routing (PR !64 review improvement): the
    command must forward its argument (or the ``en`` default) as the
    language.  The bogus-to-en normalization lives inside the real
    ``load_doc_markdown``, which is stubbed here for render speed.
    """
    async def scenario() -> None:
        from textual.widgets import Static

        calls: list[tuple[str, str]] = []

        def fake_load(kind: str, lang: str = "en") -> str:
            calls.append((kind, lang))
            return MANUAL_DOC_FIXTURE

        app = YateApp()
        with patch(
            "yate.editor_components.manual.load_doc_markdown", side_effect=fake_load
        ):
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                app.editor.run_command(f"manual {cmd_arg}".strip())
                await pilot.pause()
                assert isinstance(app.screen, MarkdownDocScreen)
                loading = app.screen.query_one("#doc-loading", Static)
                # the document loads in a background worker; a loaded CI box can
                # still be mid-read after the first pause (pipeline #82 raced
                # '' != manual there) -- poll until the load lands first
                assert await wait_until(
                    pilot, lambda: not loading.display, timeout=15.0
                )
                md = app.screen.query_one("#doc-md", DocBody)
                assert md.source == MANUAL_DOC_FIXTURE
                assert calls == [("manual", expected_lang)]

    asyncio.run(scenario())


@pytest.mark.parametrize("lang", ["en", "zh"])
def test_both_language_files_bundled(lang: str) -> None:
    from yate.editor_components.manual import load_manual_markdown

    text = load_manual_markdown(lang)
    assert len(text) > 1000
    assert text.lstrip().startswith("# yate")


def test_manual_search_filters_and_cycles_matches() -> None:
    from textual.containers import Horizontal
    from textual.widgets import Input, Static

    def plain_text(widget: Static) -> str:
        """Visible text of a plain Static (the footer / status lines)."""
        rendered = widget.render()
        plain = getattr(rendered, "plain", rendered)
        return plain if isinstance(plain, str) else str(plain)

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
                bar = screen.query_one("#doc-search-bar", Horizontal)
                field = screen.query_one("#doc-search-input", Input)
                status = screen.query_one("#doc-search-status", Static)
                md = screen.query_one("#doc-md", DocBody)
                # same worker-race guard as test_manual_command_selects_language:
                # searching an unloaded document would race 0 hits
                loading = screen.query_one("#doc-loading", Static)
                assert await wait_until(
                    pilot, lambda: not loading.display, timeout=15.0
                )

                def footer_text() -> str:
                    return plain_text(screen.query_one("#doc-footer", Static))

                assert not bar.display
                # bar hidden: footer advertises n/N to repeat a search
                assert "n/N" in footer_text()
                # ctrl+f reveals the search bar and focuses it
                await pilot.press("ctrl+f")
                await pilot.pause()
                assert bar.display
                assert screen.focused is field
                # bar open: footer must advertise Enter / Shift+Enter (typing
                # n/N there are search characters, not navigation)
                search_footer = footer_text()
                assert "enter" in search_footer.lower()
                assert "shift+enter" in search_footer.lower()
                assert "repeat last match" not in search_footer
                # typing live-marks every block containing the query; the
                # trailing pause spans the debounce window (plus scheduling
                # slack), which the tiny fixture no longer covers as a side
                # effect of slow big-document processing
                await pilot.press("y", "a", "t", "e")
                await pilot.pause(MarkdownDocScreen._SEARCH_DEBOUNCE_S + 0.05)
                private = cast(Any, screen)
                assert len(private._hits) >= 2
                assert private._hit_index == 0
                # one row carries the stronger tint, and it is one of the hits
                assert md.current_row is not None
                assert md.current_row in md.hit_rows
                assert md.hit_rows
                assert "1/" in str(status.content)
                # enter advances to the next match, shift+enter goes back
                await pilot.press("enter")
                await pilot.pause()
                assert private._hit_index == 1
                assert "2/" in str(status.content)
                await pilot.press("shift+enter")
                await pilot.pause()
                assert private._hit_index == 0
                # escape while typing closes only the bar (manual stays open)…
                await pilot.press("escape")
                await pilot.pause()
                assert not bar.display
                assert isinstance(app.screen, MarkdownDocScreen)
                # footer switches back to the browse hints (n/N repeat)
                assert "n/N" in footer_text()
                assert "repeat last match" in footer_text()
                # …and n/N repeat the last search with highlights still present
                await pilot.press("n")
                await pilot.pause()
                assert private._hit_index == 1
                await pilot.press("N")
                await pilot.pause()
                assert private._hit_index == 0
                # escape with the bar closed dismisses the manual itself
                await pilot.press("escape")
                await pilot.pause()
                assert not isinstance(app.screen, MarkdownDocScreen)

    asyncio.run(scenario())


def test_manual_search_step_lands_on_exact_rendered_row() -> None:
    """Regression: n/N stepped the counter but did not scroll.

    The rows are pre-wrapped, so every hit knows the exact rendered row it
    sits on and stepping between two hits must move the viewport by that row
    delta -- the historical bug was a widget-level scroll that left several
    matches inside one wrapped paragraph on the same line.  Table cells are
    rows like any other, so they stay searchable.
    """
    from textual.containers import VerticalScroll
    from textual.widgets import Static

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
                md = screen.query_one("#doc-md", DocBody)
                loading = screen.query_one("#doc-loading", Static)
                # rows exist only once the loader finished; searching before
                # that would race 0 hits
                assert await wait_until(
                    pilot,
                    lambda: not loading.display and md.row_count > 0,
                    timeout=15.0,
                )
                private = cast(Any, screen)
                scroll = screen.query_one("#doc-scroll", VerticalScroll)

                # table cell content is searched like every other row
                private._run_search("item")
                assert private._hits
                assert any(
                    "item" in md.row_text(row).lower()
                    for row, _col, _length in private._hits
                )
                # the (row, col, length) triple is exact: slicing the row at
                # the recorded span must yield the query itself, not merely a
                # row that contains it somewhere
                assert all(
                    md.row_text(row)[col:col + length].lower() == "item"
                    for row, col, length in private._hits
                )

                # consecutive hits on different rows move the viewport by
                # exactly the row delta
                private._run_search("ctrl")
                assert len(private._hits) > 10
                moved = 0
                for i in range(1, len(private._hits)):
                    r0 = private._hits[i - 1][0]
                    r1 = private._hits[i][0]
                    if r0 == r1:
                        continue
                    scroll.scroll_to(y=0, animate=False, immediate=True)
                    private._hit_index = i - 1
                    private._goto_current_hit()
                    y0 = float(scroll.scroll_target_y)
                    scroll.scroll_to(y=0, animate=False, immediate=True)
                    private._hit_index = i
                    private._goto_current_hit()
                    y1 = float(scroll.scroll_target_y)
                    if y0 == y1 == float(scroll.max_scroll_y):
                        continue  # bottom clamp: both rows already visible
                    assert y0 != y1, f"rows {r0}/{r1} share a scroll target"
                    assert abs((y1 - y0) - (r1 - r0)) <= 1
                    moved += 1
                assert moved > 0

    asyncio.run(scenario())


def test_manual_search_no_matches_then_slash_reopens() -> None:
    from textual.containers import Horizontal
    from textual.widgets import Input, Static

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
                # "/" (textual key name "slash") also opens the search bar
                await pilot.press("slash")
                await pilot.pause()
                bar = screen.query_one("#doc-search-bar", Horizontal)
                field = screen.query_one("#doc-search-input", Input)
                status = screen.query_one("#doc-search-status", Static)
                md = screen.query_one("#doc-md", DocBody)
                assert bar.display
                assert screen.focused is field
                # a query present nowhere reports "no matches" and tints
                # nothing; the debounce window is 0.12 s and a fixed pause
                # can race it under coverage instrumentation, so poll for
                # the status instead of sleeping a fixed span (the filters
                # test documents the same debounce contract)
                await pilot.press("z", "q", "z", "q", "w", "x")
                assert await wait_until(
                    pilot,
                    lambda: "no matches" in str(status.content),
                    timeout=5.0,
                )
                private = cast(Any, screen)
                assert private._hits == []
                assert private._hit_index == -1
                assert md.hit_rows == frozenset()
                # clearing the query removes the error state; the debounced
                # flush needs the same window as above -- poll, don't race
                await pilot.press(*(("backspace",) * 10))
                assert field.value == ""
                assert await wait_until(
                    pilot,
                    lambda: "type to search" in str(status.content),
                    timeout=5.0,
                )
                assert private._hits == []
                assert isinstance(app.screen, MarkdownDocScreen)

    asyncio.run(scenario())


def test_manual_hit_rows_paint_a_tinted_background() -> None:
    """The hit bookkeeping really reaches the painted rows (not just a set)."""
    from textual.color import Color
    from textual.widgets import Static

    from yate.editor_components import theme as yate_theme

    # The expected tint is derived here from the palette, not read back from
    # the viewer, so a mapping change that silently drops the tint fails.
    active = yate_theme.active()
    expected = Color.parse(active.surface).blend(
        Color.parse(active.yellow), 0.40
    ).rich_color
    hit_tint = Color.parse(active.surface).blend(
        Color.parse(active.yellow), 0.12
    ).rich_color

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
                body = screen.query_one("#doc-md", DocBody)
                loading = screen.query_one("#doc-loading", Static)
                assert await wait_until(
                    pilot,
                    lambda: not loading.display and body.row_count > 0,
                    timeout=15.0,
                )

                screen._run_search("ctrl")
                row = body.current_row
                assert row is not None

                def backgrounds(render_row: int) -> set[object]:
                    return {
                        segment.style.bgcolor
                        for segment in body.render_line(render_row)
                        if segment.style is not None
                    }

                assert expected in backgrounds(row)
                # exactly one row carries the stronger "current" tint, and the
                # other hits carry the lighter one
                current_rows = [
                    candidate for candidate in range(body.row_count)
                    if expected in backgrounds(candidate)
                ]
                assert current_rows == [row]
                others = [r for r in body.hit_rows if r != row]
                assert others
                assert all(hit_tint in backgrounds(r) for r in others[:5])
                assert all(expected not in backgrounds(r) for r in others[:5])

    asyncio.run(scenario())


def test_manual_renders_at_the_laid_out_body_width() -> None:
    """Every row fits the body: a wider row would be cropped by render_line.

    Regression: the first render raced the layout and used the screen width
    minus a guess, so 71% of the manual's rows were cut off on the right until
    the user happened to resize the window.
    """
    from textual.widgets import Static

    async def scenario() -> None:
        app = YateApp()
        with patch(
            "yate.editor_components.manual.load_doc_markdown",
            return_value=MANUAL_DOC_FIXTURE,
        ):
            async with app.run_test(size=(120, 40)) as pilot:
                await pilot.pause()
                await pilot.press("f8")
                await pilot.pause()
                screen = app.screen
                assert isinstance(screen, MarkdownDocScreen)
                body = screen.query_one("#doc-md", DocBody)
                loading = screen.query_one("#doc-loading", Static)
                assert await wait_until(
                    pilot,
                    lambda: not loading.display and body.row_count > 0,
                    timeout=15.0,
                )

                assert body.render_width == body.size.width
                widest = max(
                    len(body.row_text(row)) for row in range(body.row_count)
                )
                assert widest <= body.size.width

    asyncio.run(scenario())


def test_manual_resize_rerenders_rows_and_keeps_the_current_hit() -> None:
    """A narrower window re-wraps the rows without losing the search position."""
    from textual.widgets import Static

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
                body = screen.query_one("#doc-md", DocBody)
                loading = screen.query_one("#doc-loading", Static)
                assert await wait_until(
                    pilot,
                    lambda: not loading.display and body.row_count > 0,
                    timeout=15.0,
                )

                screen._run_search("ctrl")
                assert len(screen._hits) > 3
                for _ in range(2):
                    screen.search_step(1)
                await pilot.pause()
                before_row = screen._hits[screen._hit_index][0]
                before_width = body.render_width

                await pilot.resize_terminal(78, 30)
                assert await wait_until(
                    pilot,
                    lambda: not loading.display
                    and body.render_width == body.size.width
                    and body.render_width != before_width,
                    timeout=20.0,
                )
                # the reader stays on the same place in the document
                assert screen._hits
                current = screen._hits[screen._hit_index][0]
                assert abs(current - before_row) <= 6
                assert body.current_row == current
                widest = max(
                    len(body.row_text(row)) for row in range(body.row_count)
                )
                assert widest <= body.size.width

    asyncio.run(scenario())


def test_manual_theme_switch_rerenders_the_row_colors() -> None:
    """The rows bake their colors in, so a theme switch must re-render them."""
    from textual.widgets import Static

    from yate.editor_components import theme as yate_theme

    before_theme = yate_theme.active().name

    async def scenario() -> None:
        app = YateApp()
        try:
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
                    body = screen.query_one("#doc-md", DocBody)
                    loading = screen.query_one("#doc-loading", Static)
                    assert await wait_until(
                        pilot,
                        lambda: not loading.display and body.row_count > 0,
                        timeout=15.0,
                    )
                    screen._run_search("key")
                    before = body._hit_style.bgcolor
                    rows_before = body.row_count

                    app.editor.run_command("set theme=latte")
                    assert await wait_until(
                        pilot,
                        lambda: body._hit_style.bgcolor != before,
                        timeout=20.0,
                    )
                    assert body.row_count == rows_before
                    # the new tint follows the new palette, not a stale one
                    from textual.color import Color

                    active = yate_theme.active()
                    expected = Color.parse(active.surface).blend(
                        Color.parse(active.yellow), 0.12
                    ).rich_color
                    assert body._hit_style.bgcolor == expected
        finally:
            yate_theme.set_theme(before_theme)

    asyncio.run(scenario())


def test_manual_render_failure_degrades_to_an_error_row() -> None:
    """A broken render shows an error row instead of hanging on the loader."""
    from textual.widgets import Static

    async def scenario() -> None:
        app = YateApp()
        with patch(
            "yate.editor_components.manual.render_doc_lines",
            side_effect=RuntimeError("boom"),
        ):
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                await pilot.press("f8")
                await pilot.pause()
                screen = app.screen
                assert isinstance(screen, MarkdownDocScreen)
                body = screen.query_one("#doc-md", DocBody)
                loading = screen.query_one("#doc-loading", Static)
                assert await wait_until(
                    pilot, lambda: not loading.display, timeout=15.0
                )
                assert body.row_count == 1
                assert "failed to render" in body.row_text(0)

    asyncio.run(scenario())


# ----------------------------------------------------- async background workers


def test_manual_paints_before_content_loads() -> None:
    from textual.widgets import Static

    gate = threading.Event()

    def slow_load(kind: str, lang: str = "en") -> str:
        gate.wait(timeout=10.0)
        return MANUAL_DOC_FIXTURE

    async def scenario() -> None:
        app = YateApp()
        with patch(
            "yate.editor_components.manual.load_doc_markdown", side_effect=slow_load
        ):
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                await pilot.press("f8")
                # while the worker thread is still reading: screen + loading
                # line are already on screen, the markdown itself is empty
                await pilot.pause(0.15)
                assert isinstance(app.screen, MarkdownDocScreen)
                md = app.screen.query_one("#doc-md", DocBody)
                loading = app.screen.query_one("#doc-loading", Static)
                assert md.source == ""
                assert loading.display
                # responsiveness proven: release the parked reader thread so
                # the content arrives without a fixed sleep
                gate.set()
                # content then arrives without dismissing the screen
                loaded = await wait_until(
                    pilot,
                    lambda: bool(md.source) and not loading.display,
                    timeout=30.0,
                )
                assert loaded
                assert md.source == MANUAL_DOC_FIXTURE
                assert not loading.display
                assert isinstance(app.screen, MarkdownDocScreen)

    asyncio.run(scenario())


def test_shell_command_runs_without_freezing_ui() -> None:
    from unittest.mock import patch

    from yate.editor_components.modals import OutputScreen
    from yate.services.shell import ShellResult

    gate = threading.Event()

    def slow_shell(command: str, cwd: object = None,
                   timeout: float = 60.0) -> ShellResult:
        # parked until the test has proven the UI stays responsive, so
        # headless message-pump slowness cannot let it finish too early
        gate.wait(timeout=10.0)
        return ShellResult(command, 0, "yate-async-marker", Path.cwd())

    async def scenario() -> None:
        app = YateApp()
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            prompt_bar = app.editor.prompt_bar
            assert prompt_bar is not None
            with patch("yate.flows.shell_flows.run_shell", side_effect=slow_shell):
                # F2 opens the shell prompt in vsc mode (":" is vim-only)
                await pilot.press("f2")
                assert prompt_bar.active_mode == "shell"
                # pin the activation literals the compose closure passes
                # (review S-1: the verb lost the literals to the wiring)
                assert prompt_bar.input.placeholder == "shell command"
                for ch in "echo hi":
                    await pilot.press(ch)
                await pilot.press("enter")
                # command dispatched: prompt closed, no output screen yet,
                # focus back in the editor while the thread is running
                await pilot.pause(0.15)
                assert len(app.screen_stack) == 1
                assert app.focused is app.editor.panes.active_view
                # the TUI stays responsive: F1 help opens over the running job
                await pilot.press("f1")
                await pilot.pause(0.1)
                assert len(app.screen_stack) == 2
                await pilot.press("escape")
                await pilot.pause(0.1)
                # responsiveness proven: release the parked shell thread so
                # the output screen arrives without a fixed sleep
                gate.set()
            # the output screen appears when the worker finishes
            shown = await wait_until(
                pilot, lambda: isinstance(app.screen, OutputScreen),
                timeout=10.0,
            )
            assert shown
            out = cast(OutputScreen, app.screen)
            assert "yate-async-marker" in out.output_text
            assert out.exit_code == 0

    asyncio.run(scenario())
