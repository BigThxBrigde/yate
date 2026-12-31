"""L2 gutter git change marks (git-integration wave-2 plan-c).

The view takes an injected ``git_marks`` callable (pull model, called only
when the diagnostic mark cell is blank).  Tests drive a real ``EditorView``
through ``YateApp`` (the ``tests/widgets/test_app_render.py`` precedent) and inject
the marks onto the view instance; segments are asserted from the returned
:class:`~textual.strip.Strip` (the mark is the 4th gutter segment).
"""

# tests legitimately poke at view internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
from pathlib import Path

from rich.segment import Segment
from rich.style import Style
from textual.strip import Strip

from yate.app import YateApp
from yate.editor_core.document import Document
from yate.editor_components import theme
from yate.editor_components.view import EditorView
from yate.services.git import LineMarks

_GIT_MARK = "\u2503"


def _target(tmp_path: Path, content: str) -> Path:
    """A scratch file for a ``YateApp`` target (non-empty: no welcome page)."""
    path = tmp_path / "marks.py"
    path.write_text(content, encoding="utf-8")
    return path


def _segments(strip: Strip) -> list[Segment]:
    """Materialize one strip into segments for positional assertions."""
    return list(strip)


def _mark_color_hex(segment: Segment) -> str:
    """The foreground hex of the mark segment (``""`` when unstyled).

    Rich styles carry their color as a :class:`rich.color.Color`; the hex
    is rebuilt from its RGB triplet (rich Color has no ``.hex`` attribute).
    """
    style = segment.style
    if (
        not isinstance(style, Style)
        or style.color is None
        or style.color.triplet is None
    ):
        return ""
    triplet = style.color.triplet
    return f"#{triplet.red:02x}{triplet.green:02x}{triplet.blue:02x}"


def test_gutter_git_mark_renders_when_no_diagnostic(tmp_path: Path) -> None:
    """A modified row paints the single-cell bar mark in the theme yellow."""
    t = theme.active()

    async def scenario() -> None:
        app = YateApp(target=_target(tmp_path, "a\nb\nc"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            def marks(doc: Document) -> LineMarks:
                return LineMarks(frozenset(), frozenset({0}), frozenset())

            view._git_marks = marks
            segments = _segments(view.render_line(0))
            assert segments[3].text == _GIT_MARK
            assert _mark_color_hex(segments[3]) == t.yellow

    asyncio.run(scenario())


def test_gutter_diagnostic_wins_over_git_mark(tmp_path: Path) -> None:
    """An error diagnostic keeps its mark; the git mark does not override."""

    async def scenario() -> None:
        target = _target(tmp_path, "x = 1\ny = 2\nz = 3")
        app = YateApp(target=target)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            def marks(doc: Document) -> LineMarks:
                return LineMarks(frozenset({0}), frozenset(), frozenset())

            view._git_marks = marks
            from yate.editor_lsp import protocol

            app.editor.lsp.handle_notification(
                "textDocument/publishDiagnostics",
                {
                    "uri": protocol.path_to_uri(target.resolve()),
                    "diagnostics": [
                        {
                            "range": {
                                "start": {"line": 0, "character": 0},
                                "end": {"line": 0, "character": 1},
                            },
                            "severity": 1,
                            "message": "boom",
                            "source": "test",
                        },
                    ],
                },
            )
            await pilot.pause()
            segments = _segments(view.render_line(0))
            # diagnostics win: the git mark never reaches the cell, and the
            # cell stays one mark wide (no double mark)
            assert segments[3].text == "\u2716"
            assert len(segments[3].text) == 1

    asyncio.run(scenario())


def test_gutter_no_double_mark(tmp_path: Path) -> None:
    """Every rendered row keeps the mark cell exactly one character wide."""

    async def scenario() -> None:
        app = YateApp(target=_target(tmp_path, "a\nb\nc"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            def marks(doc: Document) -> LineMarks:
                return LineMarks(frozenset({0, 1, 2}), frozenset({1}), frozenset())

            view._git_marks = marks
            for row in range(3):
                segments = _segments(view.render_line(row))
                assert len(segments[3].text) == 1

    asyncio.run(scenario())


def test_gutter_deleted_mark_clamps_to_last_row(tmp_path: Path) -> None:
    """A deletion past EOF lands on the clamped last row (view-side clamp)."""
    t = theme.active()

    async def scenario() -> None:
        app = YateApp(target=_target(tmp_path, "a\nb\nc"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            def marks(doc: Document) -> LineMarks:
                return LineMarks(frozenset(), frozenset(), frozenset({999}))

            view._git_marks = marks
            for row in range(2):
                segments = _segments(view.render_line(row))
                assert segments[3].text == " "
            segments = _segments(view.render_line(2))
            assert segments[3].text == _GIT_MARK
            assert _mark_color_hex(segments[3]) == t.orange

    asyncio.run(scenario())


def test_gutter_git_marks_none_keeps_blank_mark(tmp_path: Path) -> None:
    """A ``None`` marks payload keeps the blank mark (zero-overhead path).

    Two facets, replacing the old ``view._git_marks is None`` probe on the
    editor-wired view (plan-d wires ``git_flows.line_marks`` into every
    constructed view, so a wired view never carries ``None`` there):
    (a) a wired view whose provider returns ``None`` (disabled git, no
    repo, pathless buffer) paints the blank mark cell; (b) the
    construction-time default is ``None`` -- an explicitly unwired
    ``EditorView`` carries ``None`` and stays on the zero-overhead path.
    """

    async def scenario() -> None:
        app = YateApp(target=_target(tmp_path, "a\nb\nc"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            def no_marks(doc: Document) -> LineMarks | None:
                return None

            view._git_marks = no_marks
            segments = _segments(view.render_line(0))
            assert segments[3].text == " "
            # (b) construction-time default: unwired means None (asserted
            # on a bare EditorView, not mounted -- nothing renders here).
            unwired = EditorView(
                0,
                panes=app.editor.panes,
                session=app.editor.session,
                lsp=app.editor.lsp,
                keymaps=app.editor.keymaps,
                handle_key=app.editor.handle_key,
                git_marks=None,
            )
            assert unwired._git_marks is None

    asyncio.run(scenario())


def test_gutter_added_mark_green(tmp_path: Path) -> None:
    """An added row paints the bar mark in the theme green."""
    t = theme.active()

    async def scenario() -> None:
        app = YateApp(target=_target(tmp_path, "a\nb\nc"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            def marks(doc: Document) -> LineMarks:
                return LineMarks(frozenset({1}), frozenset(), frozenset())

            view._git_marks = marks
            segments = _segments(view.render_line(1))
            assert segments[3].text == _GIT_MARK
            assert _mark_color_hex(segments[3]) == t.green

    asyncio.run(scenario())


def test_clamped_deleted_memoizes_per_marks_identity(tmp_path: Path) -> None:
    """The clamped set is memoized per ``LineMarks`` identity, not equality.

    The cache must return the identical frozenset for repeated calls on one
    marks object, and re-compute (an equal-valued but distinct frozenset)
    when the service swaps in a fresh ``LineMarks`` object.
    """

    async def scenario() -> None:
        app = YateApp(target=_target(tmp_path, "a\nb\nc"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            m1 = LineMarks(frozenset(), frozenset(), frozenset({999}))
            first = view._clamped_deleted(m1, 3)
            second = view._clamped_deleted(m1, 3)
            assert first is second
            m2 = LineMarks(frozenset(), frozenset(), frozenset({999}))
            third = view._clamped_deleted(m2, 3)
            assert third == second
            assert third is not second

    asyncio.run(scenario())


def test_clamped_deleted_recomputes_when_line_count_changes(tmp_path: Path) -> None:
    """A ``line_count`` change re-keys the cache and re-clamps the rows."""

    async def scenario() -> None:
        app = YateApp(target=_target(tmp_path, "a\nb\nc"))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            marks = LineMarks(frozenset(), frozenset(), frozenset({999}))
            small = view._clamped_deleted(marks, 3)
            large = view._clamped_deleted(marks, 10)
            assert 2 in small  # min(999, 3 - 1)
            assert 9 in large  # min(999, 10 - 1)
            assert small is not large

    asyncio.run(scenario())
