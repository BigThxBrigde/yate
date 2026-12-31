"""Display integration for ``max_line_length`` (EditorConfig wave-3 plan-c).

Covers the status-bar ``Col <n>`` segment, the reference-column guide painted
by :meth:`EditorView.render_line`, and the isolation of ``config.wrap`` from
the visual guide.  All scenarios use ``tmp_path`` and ``YateApp.run_test``.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from tests.conftest import wait_until

from yate.app import YateApp
from yate.editor_components.view import EditorView
from yate.yaterc import load_config


def _config(tmp_path: Path, body: str) -> Path:
    """Write a rooted ``.editorconfig`` in *tmp_path* and return its path."""
    path = tmp_path / ".editorconfig"
    path.write_text(f"root = true\n[*]\n{body}", encoding="utf-8")
    return path


def _target(tmp_path: Path, name: str, text: str) -> Path:
    """Write a target file with exact text and return its path."""
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _row(view: EditorView, y: int = 0) -> str:
    """Flatten one rendered strip into its visible text."""
    return "".join(seg.text for seg in view.render_line(y))


def test_statusbar_shows_reference_column_when_set(tmp_path: Path) -> None:
    """A matching ``max_line_length`` paints ``Col <n>`` with EOL and encoding."""
    _config(tmp_path, "max_line_length = 100\n")
    target = _target(tmp_path, "a.py", "x = 1\n")

    async def scenario() -> None:
        app = YateApp(target=target)
        async with app.run_test(size=(160, 24)) as pilot:
            await pilot.pause()
            bar = app.editor.status_bar
            bar.refresh_status()
            rendered = str(bar.render())
            assert "Col 100" in rendered
            assert "LF" in rendered
            assert "utf-8" in rendered

    asyncio.run(scenario())


def test_statusbar_hides_reference_column_when_off_or_absent(tmp_path: Path) -> None:
    """No matching positive value leaves out the `` · Col `` meta segment."""
    plain = tmp_path / "absent"
    plain.mkdir()
    absent = _target(plain, "a.py", "x = 1\n")
    off_dir = tmp_path / "off"
    off_dir.mkdir()
    _config(off_dir, "max_line_length = off\n")
    off = _target(off_dir, "a.py", "x = 1\n")
    zero_dir = tmp_path / "zero"
    zero_dir.mkdir()
    _config(zero_dir, "max_line_length = 0\n")
    zero = _target(zero_dir, "a.py", "x = 1\n")

    async def scenario() -> None:
        for target in (absent, off, zero):
            app = YateApp(target=target)
            async with app.run_test(size=(160, 24)) as pilot:
                await pilot.pause()
                bar = app.editor.status_bar
                bar.refresh_status()
                assert " · Col " not in str(bar.render())

    asyncio.run(scenario())


def test_statusbar_refresh_invalidates_cache_when_max_line_length_changes(
    tmp_path: Path,
) -> None:
    """A changed ``max_line_length`` enters the short-route fingerprint."""
    _config(tmp_path, "")
    target = _target(tmp_path, "switch.py", "x = 1\n")

    async def scenario() -> None:
        app = YateApp(target=target)
        async with app.run_test(size=(160, 24)) as pilot:
            await pilot.pause()
            bar = app.editor.status_bar
            bar.refresh_status()
            assert " · Col " not in str(bar.render())
            app.editor.session.doc.max_line_length = 80
            bar.refresh_status()
            assert " · Col 80" in str(bar.render())

    asyncio.run(scenario())


def test_view_renders_reference_guide_at_exact_column(tmp_path: Path) -> None:
    """The guide sits at ``gutter_w + max_line_length`` on a blank cell."""
    _config(tmp_path, "max_line_length = 10\n")
    target = _target(tmp_path, "guide.py", "abc\n")

    async def scenario() -> None:
        app = YateApp(target=target)
        async with app.run_test(size=(80, 10)) as pilot:
            await pilot.pause()
            view = app.query_one(EditorView)
            gutter_w = view.gutter_width()
            row = _row(view, 0)
            assert row[gutter_w + 10] == "│"
            assert "│" not in row[:gutter_w + 10]
            assert row.count("│") == 1

    asyncio.run(scenario())


def test_view_does_not_overwrite_content_at_guide_column(tmp_path: Path) -> None:
    """A character resting on the guide column keeps its glyph and style."""
    _config(tmp_path, "max_line_length = 3\n")
    target = _target(tmp_path, "content.py", "abcdef\n")

    async def scenario() -> None:
        app = YateApp(target=target)
        async with app.run_test(size=(80, 10)) as pilot:
            await pilot.pause()
            view = app.query_one(EditorView)
            gutter_w = view.gutter_width()
            row = _row(view, 0)
            assert row[gutter_w:gutter_w + 6] == "abcdef"
            assert row[gutter_w + 5] == "f"

    asyncio.run(scenario())


def test_view_reference_guide_absent_when_off(tmp_path: Path) -> None:
    """``max_line_length = off`` paints no guide at all."""
    _config(tmp_path, "max_line_length = off\n")
    target = _target(tmp_path, "off.py", "abc\n")

    async def scenario() -> None:
        app = YateApp(target=target)
        async with app.run_test(size=(80, 10)) as pilot:
            await pilot.pause()
            view = app.query_one(EditorView)
            assert "│" not in _row(view, 0)

    asyncio.run(scenario())


def test_max_line_length_does_not_change_wrap_layout(tmp_path: Path) -> None:
    """Soft-wrap toggles and ``config.wrap`` stay independent of the guide."""
    cfg_dir = tmp_path / "with_config"
    cfg_dir.mkdir()
    _config(cfg_dir, "max_line_length = 10\n")
    target = _target(cfg_dir, "long.py", "x" * 60 + "\n")
    plain_dir = tmp_path / "baseline"
    plain_dir.mkdir()
    baseline = _target(plain_dir, "long.py", "x" * 60 + "\n")

    async def heights(path: Path, col: str | None) -> list[int]:
        app = YateApp(target=path, config=load_config([]))
        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.pause()
            view = app.query_one(EditorView)
            line_count = view.buffer.line_count
            assert line_count == 2
            observed: list[int] = []
            for enable in (False, True, False):
                app.editor.set_soft_wrap(enable)
                await pilot.pause()
                assert app.editor.config.wrap is enable
                height = view.virtual_size.height
                if enable:
                    assert height > line_count
                else:
                    assert height == line_count
                assert "x" in _row(view, 0)
                if enable:
                    assert "x" in _row(view, 1)
                observed.append(height)

            app.editor.execute_action("toggle_soft_wrap")
            await pilot.pause()
            assert app.editor.config.wrap is True
            assert view.virtual_size.height > line_count
            app.editor.execute_action("toggle_soft_wrap")
            await pilot.pause()
            assert app.editor.config.wrap is False
            assert view.virtual_size.height == line_count

            # The right block is hidden on narrow terminals; widen so the
            # reference-column segment is part of the rendered bar.  Poll
            # until the resized layout settles instead of one fixed pause.
            await pilot.resize_terminal(160, 10)
            bar = app.editor.status_bar

            def _bar_ready() -> bool:
                bar.refresh_status()
                rendered = str(bar.render())
                if col is None:
                    return " · Col " not in rendered
                return f" · Col {col}" in rendered

            assert await wait_until(pilot, _bar_ready)
            return observed

    async def scenario() -> None:
        configured = await heights(target, "10")
        baseline_heights = await heights(baseline, None)
        assert configured == baseline_heights

    asyncio.run(scenario())


def test_view_reference_guide_stays_screen_anchored_on_wrapped_rows(
    tmp_path: Path,
) -> None:
    """The guide paints the same screen column on soft-wrap continuation rows."""
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    _config(cfg_dir, "max_line_length = 10\n")
    chars = ["x"] * 50
    chars[10] = " "
    chars[44] = " "
    target = _target(cfg_dir, "wrap.py", "".join(chars) + "\n")

    async def scenario() -> None:
        app = YateApp(target=target, config=load_config([]))
        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.pause()
            view = app.query_one(EditorView)
            col = view.gutter_width() + 10
            first = _row(view, 0)
            second = _row(view, 1)
            assert first[col] == "│"
            assert second[col] == "│"
            assert "│" not in first[:col]
            assert "│" not in second[:col]

    asyncio.run(scenario())
