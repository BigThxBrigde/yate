"""Headless tests for chunked documents (buffer locking, fills, promotion).

Covers the plan-b wiring of :mod:`yate.editor_core.chunked` into
:class:`~yate.editor_core.document.Document` /
:class:`~yate.editor_core.buffer.TextBuffer` /
:class:`~yate.flows.chunked_flows.ChunkedFlows`: locked buffers reject
every user-facing edit, fills mark loaded intervals without counting
edits, promotion restores a fully editable buffer and the EditorView render
path asks the flows for visible rows.
"""

# tests legitimately poke at widget internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest
from textual.worker import Worker

from yate.app import YateApp
from yate.editor_core.buffer import TextBuffer
from yate.editor_core.chunked import ChunkedFallback, ChunkedTextFile
from yate.editor_core.document import Document
from yate.flows.chunked_flows import ChunkedFlows
from yate.session import Leaf


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def _lines(count: int) -> str:
    return "\n".join(f"line {i}" for i in range(count))


def _run_inline(fn: Callable[..., object]) -> object:
    """Drive a spawned callable inline (awaiting an async worker body)."""
    result = fn()
    if asyncio.iscoroutine(result):
        asyncio.run(result)
    return result


def _stub_flows(doc: Document) -> ChunkedFlows:
    """A ChunkedFlows wired to inert stubs (the scan worker runs inline)."""

    def _spawn(fn: Callable[..., object], **kwargs: object) -> object:
        return _run_inline(fn)

    return ChunkedFlows(
        ensure_view_refresh=lambda: None,
        message=lambda text, kind="info": None,
        spawn=cast(Callable[..., Worker[object]], _spawn),
        active_doc=lambda: doc,
        mounted=lambda: True,
    )


# --- Document.open_chunked / ChunkedFlows ------------------------------------


def test_open_chunked_fills_first_chunk_and_locks(tmp_path: Path) -> None:
    """A chunked document opens locked and its first chunk is filled."""
    path = _write(tmp_path / "big.txt", _lines(400))
    doc = Document.open_chunked(path, chunk_size=64)
    assert doc.chunked is not None
    assert doc.buffer.locked is True
    _stub_flows(doc).attach(doc)
    assert doc.chunked is not None
    chunked = doc.chunked
    first_chunk_rows = (
        chunked.chunk_start_rows[1]
        if len(chunked.chunk_start_rows) > 1
        else chunked.total_lines
    )
    assert first_chunk_rows > 0
    assert doc.buffer.rows_loaded(0, first_chunk_rows)
    assert not doc.buffer.rows_loaded(first_chunk_rows, 1)
    assert doc.buffer.get_text().split("\n")[0] == "line 0"


def test_fill_lines_marks_intervals_without_counting_edits(tmp_path: Path) -> None:
    """Chunked fills never count as user edits and mark exactly their rows."""
    path = _write(tmp_path / "big.txt", _lines(200))
    doc = Document.open_chunked(path, chunk_size=64)
    buf = doc.buffer
    assert buf.content_edits == 0
    edits = buf.content_edits
    for start in range(0, 200, 50):
        assert not buf.rows_loaded(start, 1)
        buf.fill_lines(start, [f"line {i}" for i in range(start, start + 50)])
        assert buf.rows_loaded(start, 50)
        assert buf.rows_loaded(0, start + 50)
    assert buf.content_edits == edits
    assert doc.modified is False
    assert buf.get_text() == _lines(200)


def test_rows_loaded_bounds() -> None:
    """Zero-count probes are vacuously loaded; negative starts are not."""
    buf = TextBuffer("a\nb\nc")
    buf.fill_lines(1, ["b"])
    assert buf.rows_loaded(5, 0)
    assert not buf.rows_loaded(-1, 1)
    assert not buf.rows_loaded(2, 1)


def test_mark_loaded_rejects_zero_width_interval() -> None:
    """A zero-width fill marks nothing (``starts[i] < ends[i]`` holds)."""
    buf = TextBuffer("a\nb")
    buf.fill_lines(1, [])
    assert (buf._loaded_starts, buf._loaded_ends) == ([], [])
    assert not buf.rows_loaded(1, 1)


def test_fill_lines_bridges_and_contains_intervals() -> None:
    """A bridging fill merges three intervals; a contained fill is a no-op."""
    buf = TextBuffer("\n" * 30)
    buf.fill_lines(0, [f"a{i}" for i in range(10)])
    buf.fill_lines(20, [f"b{i}" for i in range(20, 30)])
    assert (buf._loaded_starts, buf._loaded_ends) == ([0, 20], [10, 30])
    buf.fill_lines(10, [f"c{i}" for i in range(10, 20)])
    assert (buf._loaded_starts, buf._loaded_ends) == ([0], [30])
    assert buf.rows_loaded(0, 30)
    assert not buf.rows_loaded(0, 31)
    buf.fill_lines(5, ["x"] * 3)  # fully contained: no new interval
    assert (buf._loaded_starts, buf._loaded_ends) == ([0], [30])


def test_locked_buffer_rejects_all_edits() -> None:
    """Every user-facing mutation on a locked buffer is a silent no-op."""
    buf = TextBuffer("alpha\nbeta\ngamma")
    buf.locked = True
    buf.set_text("nope")
    buf.type_char("x")
    buf.insert_newline()
    buf.delete_lines()
    buf.insert_at_points("nope")
    buf.delete_at_points()
    buf.delete_forward_at_points()
    assert buf.lines == ["alpha", "beta", "gamma"]
    assert buf.cursor == (0, 0)
    assert buf.content_edits == 0


def test_promote_to_full_restores_editing(tmp_path: Path) -> None:
    """Promotion re-reads the file whole and unlocks the buffer."""
    text = _lines(300)
    path = _write(tmp_path / "big.txt", text)
    doc = Document.open_chunked(path, chunk_size=64)
    _stub_flows(doc).attach(doc)
    doc.promote_to_full()
    assert doc.chunked is None
    assert doc.buffer.locked is False
    assert doc.buffer.get_text() == text
    assert doc.modified is False
    doc.buffer.move_line_end()
    doc.buffer.type_char("!")
    assert doc.buffer.lines[0] == "line 0!"
    assert doc.modified is True


def test_fullload_of_default_session_is_editable(tmp_path: Path) -> None:
    """Without an explicit lock, :fullload restores an editable buffer.

    The read-only flag of a chunked buffer is a structural guard set by
    :meth:`open_chunked`, not user intent: promotion must lift it, and
    only an explicit session pin (``-R`` / ``:set readonly=``) survives.
    """
    path = _write(tmp_path / "big.txt", _lines(50))
    doc = Document.open_chunked(path, chunk_size=32)
    assert doc.buffer.read_only is True  # structural guard only
    assert doc.read_only_pinned is False
    doc.promote_to_full()
    assert doc.chunked is None
    assert doc.buffer.read_only is False
    doc.buffer.move_line_end()
    doc.buffer.type_char("!")
    assert doc.buffer.lines[0].endswith("!")


def test_promote_to_full_keeps_indentation_options(tmp_path: Path) -> None:
    """The locked buffer's indentation options carry over to the full one."""
    path = _write(tmp_path / "big.txt", _lines(50))
    doc = Document.open_chunked(path, chunk_size=32)
    doc.buffer.tab_width = 2
    doc.buffer.use_spaces = False
    doc.promote_to_full()
    assert doc.buffer.tab_width == 2
    assert doc.buffer.use_spaces is False


def test_promote_to_full_preserves_read_only(tmp_path: Path) -> None:
    """An explicit session lock (``-R``) stays read-only after :fullload."""
    path = _write(tmp_path / "big.txt", _lines(50))
    doc = Document.open_chunked(path, chunk_size=32)
    # Simulate the session/intent path: the buffer flag alone is the
    # structural guard and is deliberately ignored by promotion.
    doc.buffer.read_only = True
    doc.read_only_pinned = True
    doc.promote_to_full()
    assert doc.chunked is None
    assert doc.buffer.read_only is True
    assert doc.buffer.locked is False


def test_save_raises_on_chunked_document(tmp_path: Path) -> None:
    """A chunked document must never reach the writer."""
    path = _write(tmp_path / "big.txt", _lines(50))
    doc = Document.open_chunked(path, chunk_size=32)
    with pytest.raises(RuntimeError):
        doc.save()


def test_open_chunked_fallback_on_cr_only(tmp_path: Path) -> None:
    """CR-only files cannot be chunk-aligned and raise ChunkedFallback."""
    path = tmp_path / "cr.txt"
    path.write_bytes(b"alpha\rbeta\rgamma")
    with pytest.raises(ChunkedFallback):
        Document.open_chunked(path, chunk_size=32)


def test_chunked_flows_ensure_row_fills_requested_chunk(tmp_path: Path) -> None:
    """ensure_row loads the chunk owning the row and leaves the gap unloaded."""
    path = _write(tmp_path / "big.txt", _lines(400))
    doc = Document.open_chunked(path, chunk_size=64)
    flows = _stub_flows(doc)
    flows.attach(doc)
    chunked = cast(ChunkedTextFile, doc.chunked)
    last_row = chunked.row_count() - 1
    assert doc.buffer.line_count == chunked.row_count()
    assert not doc.buffer.rows_loaded(last_row, 1)
    flows.ensure_row(doc, last_row)
    assert doc.buffer.rows_loaded(last_row, 1)
    assert doc.buffer.line(last_row) == "line 399"
    # already-loaded rows are a cheap no-op
    flows.ensure_row(doc, last_row)
    assert doc.buffer.line(last_row) == "line 399"


def test_ensure_row_for_leaf_guard_branches(tmp_path: Path) -> None:
    """The leaf-routing wrapper no-ops on unwired / missing leaves.

    Direct coverage of the two guard branches (S-3, review 2026-12-22);
    the wired happy path is covered by the real-app chunked view tests.
    """
    path = _write(tmp_path / "big.txt", _lines(40))
    doc = Document.open_chunked(path, chunk_size=16)
    chunked = cast(ChunkedTextFile, doc.chunked)
    last_row = chunked.row_count() - 1

    def _routed(leaf_for: Callable[[int], Leaf | None]) -> ChunkedFlows:
        def _spawn(fn: Callable[..., object], **kwargs: object) -> object:
            return _run_inline(fn)

        flows = ChunkedFlows(
            ensure_view_refresh=lambda: None,
            message=lambda text, kind="info": None,
            spawn=cast(Callable[..., Worker[object]], _spawn),
            active_doc=lambda: doc,
            mounted=lambda: True,
            leaf_for=leaf_for,
        )
        flows.attach(doc)
        return flows

    # unwired pane registry (``leaf_for=None``, the test seam): no-op
    unwired = _routed(lambda _leaf_id: None)
    unwired.ensure_row_for_leaf(0, last_row)
    assert not doc.buffer.rows_loaded(last_row, 1)

    # wired registry reporting a leaf that has left the tree: no-op
    def _missing_leaf(_leaf_id: int) -> Leaf | None:
        return None

    missing = _routed(_missing_leaf)
    missing.ensure_row_for_leaf(3, last_row)
    assert not doc.buffer.rows_loaded(last_row, 1)


def test_ensure_row_fills_only_the_owning_chunk(tmp_path: Path) -> None:
    """A far jump fills only the target chunk; gap chunks load on demand."""
    path = _write(tmp_path / "big.txt", _lines(400))
    doc = Document.open_chunked(path, chunk_size=64)
    flows = _stub_flows(doc)
    flows.attach(doc)
    chunked = cast(ChunkedTextFile, doc.chunked)
    starts = chunked.chunk_start_rows
    assert len(starts) > 3
    last_row = chunked.row_count() - 1
    mid = starts[1]  # first row of a gap chunk the scan has already reached
    flows.ensure_row(doc, last_row)
    assert doc.buffer.rows_loaded(last_row, 1)
    assert not doc.buffer.rows_loaded(mid, 1)
    assert doc.buffer.line(mid) == ""
    flows.ensure_row(doc, mid)
    assert doc.buffer.rows_loaded(mid, 1)
    assert doc.buffer.line(mid) == f"line {mid}"


def test_chunked_flows_promote_to_full_messages(tmp_path: Path) -> None:
    """The :fullload handler promotes and reports; plain docs just notice."""
    messages: list[str] = []
    refreshed: list[int] = []

    def _spawn(fn: Callable[..., object], **kwargs: object) -> object:
        return _run_inline(fn)

    plain = Document()
    flows = ChunkedFlows(
        ensure_view_refresh=lambda: refreshed.append(1),
        message=lambda text, kind="info": messages.append(text),
        spawn=cast(Callable[..., Worker[object]], _spawn),
        active_doc=lambda: plain,
        mounted=lambda: True,
    )
    flows.promote_to_full()
    assert messages == ["buffer is fully loaded already"]
    assert refreshed == []

    path = _write(tmp_path / "big.txt", _lines(50))
    doc = Document.open_chunked(path, chunk_size=32)
    flows2 = ChunkedFlows(
        ensure_view_refresh=lambda: refreshed.append(1),
        message=lambda text, kind="info": messages.append(text),
        spawn=cast(Callable[..., Worker[object]], _spawn),
        active_doc=lambda: doc,
        mounted=lambda: True,
    )
    flows2.attach(doc)
    refreshed.clear()
    flows2.promote_to_full()
    assert messages[-1] == "buffer fully loaded"
    assert doc.chunked is None
    assert refreshed == [1]


# --- EditorView render path --------------------------------------------------


def test_editor_components_ensure_row_called_for_visible_rows(tmp_path: Path) -> None:
    """render_line probes ensure_row exactly for the visible buffer rows."""

    async def scenario() -> None:
        target = _write(tmp_path / "notes.txt", _lines(200))
        app = YateApp(target=target)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            seen: list[int] = []
            view._ensure_row = seen.append
            height = view.size.height or 20
            for row in range(height):
                view.render_line(row)
            top = view.scroll_offset.y
            assert seen
            assert all(top <= row < top + height for row in seen)

    asyncio.run(scenario())


def test_scan_worker_stops_mid_scan_after_promotion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A promotion landing between scan batches stops the loop early."""
    path = _write(tmp_path / "big.txt", _lines(400))
    doc = Document.open_chunked(path, chunk_size=64)
    # an unmounted flows keeps attach from spawning (and inline-running)
    # the scan worker, so this test drives it by hand
    def _inline_spawn(fn: Callable[..., object], **kwargs: object) -> object:
        return fn()

    flows = ChunkedFlows(
        ensure_view_refresh=lambda: None,
        message=lambda text, kind="info": None,
        spawn=cast(Callable[..., Worker[object]], _inline_spawn),
        active_doc=lambda: doc,
        mounted=lambda: False,
    )
    flows.attach(doc)
    chunked = cast(ChunkedTextFile, doc.chunked)
    calls = 0
    real_scan = chunked.scan_next_batch

    def spy_scan() -> bool:
        nonlocal calls
        calls += 1
        if calls == 2:
            doc.chunked = None  # the promotion lands between batches
        return real_scan()

    monkeypatch.setattr(chunked, "scan_next_batch", spy_scan)

    asyncio.run(flows._scan_to_completion(doc))

    assert calls == 2  # stopped at the guard, not at scan completion


def test_background_scan_advances_line_count(tmp_path: Path) -> None:
    """The spawned scan worker grows the placeholder rows off-loop."""

    async def scenario() -> None:
        from tests.conftest import wait_until
        from yate.config import LargeFileConfig, YateConfig

        target = _write(tmp_path / "big.log", _lines(80_000))
        config = YateConfig()
        config.large_file = LargeFileConfig(threshold=64)
        app = YateApp(target=target, config=config)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            doc = app.editor.session.doc
            chunked = doc.chunked
            assert chunked is not None
            first_chunk_rows = (
                chunked.chunk_start_rows[1]
                if len(chunked.chunk_start_rows) > 1
                else chunked.total_lines
            )
            # the scan worker must push the placeholder rows past the first
            # chunk (the silent-death bug kept line_count frozen there)
            assert await wait_until(
                pilot,
                lambda: doc.buffer.line_count == chunked.row_count(),
            )
            assert doc.buffer.line_count > first_chunk_rows

    asyncio.run(scenario())


def test_open_chunked_records_same_eol_and_encoding_as_full_open(
    tmp_path: Path,
) -> None:
    """Chunked and full opens agree on encoding, dominant EOL and mixed flag."""
    text = "中文\r\n第二行\n第三行\r\n"
    path = tmp_path / "utf16-mixed.txt"
    path.write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))

    chunked_doc = Document.open_chunked(path, chunk_size=16)
    full_doc = Document.open(path)

    assert chunked_doc.encoding == full_doc.encoding
    assert chunked_doc.eol == full_doc.eol
    assert chunked_doc.eol_mixed == full_doc.eol_mixed
