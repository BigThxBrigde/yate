"""Tests for the Document stat fingerprint baseline and reload (plan-a).

Every case drives :class:`~yate.editor_core.document.Document` headlessly
against files under pytest's ``tmp_path``: the fingerprint lifecycle
(captured *before* every disk read, advanced *after* every successful
write) plus the full :meth:`~yate.editor_core.document.Document.reload`
behaviour set (buffer replacement, cursor clamping, read-only pinning,
error paths that must leave the document untouched).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from yate.editor_core import Document, TextBuffer


def test_open_captures_fingerprint_for_existing_file(tmp_path: Path) -> None:
    """Opening an existing file records its pre-read (mtime, size) stat."""
    p = tmp_path / "a.txt"
    p.write_text("v1\n", encoding="utf-8")
    doc = Document.open(p)
    assert doc.fingerprint is not None
    assert doc.fingerprint == (p.stat().st_mtime, p.stat().st_size)


def test_unnamed_buffer_has_no_fingerprint() -> None:
    """A document without a path carries no disk fingerprint."""
    doc = Document(None, TextBuffer())
    assert doc.fingerprint is None
    assert doc.path is None


def test_open_chunked_captures_fingerprint(tmp_path: Path) -> None:
    """Chunked open records the pre-read stat and locks the buffer."""
    p = tmp_path / "big.txt"
    p.write_text("row0\nrow1\nrow2\n", encoding="utf-8")
    doc = Document.open_chunked(p)
    assert doc.fingerprint == (p.stat().st_mtime, p.stat().st_size)
    assert doc.buffer.locked is True


def test_save_advances_fingerprint_to_written_state(tmp_path: Path) -> None:
    """Saving advances the fingerprint to the just-written on-disk state."""
    p = tmp_path / "a.txt"
    # Raw bytes keep the expected size platform-independent: text mode adds
    # CRLF on Windows, which would make the saved file one byte larger.
    p.write_bytes(b"v1\n")
    doc = Document.open(p)
    before = doc.fingerprint
    assert before is not None
    doc.buffer.insert_text("x")
    doc.save()
    assert doc.fingerprint is not None
    assert doc.fingerprint[1] == 4
    assert p.read_bytes() == b"xv1\n"
    assert doc.fingerprint == (p.stat().st_mtime, p.stat().st_size)
    assert doc.fingerprint != before
    assert doc.modified is False


def test_saveas_retargets_fingerprint_to_new_path(tmp_path: Path) -> None:
    """Saving under a new path retargets both path and fingerprint."""
    p1 = tmp_path / "a.txt"
    p1.write_text("v1\n", encoding="utf-8")
    p2 = tmp_path / "b.txt"
    doc = Document.open(p1)
    doc.save(p2)
    assert doc.path == p2
    assert doc.fingerprint == (p2.stat().st_mtime, p2.stat().st_size)


def test_promote_to_full_carries_fingerprint(tmp_path: Path) -> None:
    """Promotion carries the chunked-open fingerprint to the full document."""
    p = tmp_path / "big.txt"
    p.write_text("row0\nrow1\nrow2\n", encoding="utf-8")
    doc = Document.open_chunked(p)
    doc.promote_to_full()
    assert doc.chunked is None
    assert doc.fingerprint == (p.stat().st_mtime, p.stat().st_size)


def test_reload_replaces_buffer_with_disk_content(tmp_path: Path) -> None:
    """Reload swaps in the on-disk content and clears the modified flag."""
    p = tmp_path / "a.txt"
    p.write_text("v1\n", encoding="utf-8")
    doc = Document.open(p)
    doc.buffer.insert_text("local edits")
    assert doc.modified is True
    p.write_text("v2 changed content\n", encoding="utf-8")
    doc.reload()
    assert doc.buffer.get_text() == "v2 changed content\n"
    assert doc.modified is False
    assert doc.fingerprint == (p.stat().st_mtime, p.stat().st_size)


def test_reload_clamps_cursor_when_file_shrank(tmp_path: Path) -> None:
    """Reload clamps the cursor into the re-read buffer's bounds."""
    p = tmp_path / "a.txt"
    p.write_text("\n".join(f"line{i}" for i in range(10)), encoding="utf-8")
    doc = Document.open(p)
    doc.buffer.set_cursor((9, 0))
    p.write_text("only\nleft", encoding="utf-8")
    doc.reload()
    assert doc.buffer.row == 1
    assert doc.buffer.col == 0


def test_reload_keeps_cursor_within_bounds_when_unchanged(
    tmp_path: Path,
) -> None:
    """Reload keeps a still-valid cursor position unchanged."""
    p = tmp_path / "a.txt"
    p.write_text("aaa\nbbb\nccc\n", encoding="utf-8")
    doc = Document.open(p)
    doc.buffer.set_cursor((1, 2))
    p.write_text("xxx\nyyy\nzzz\n", encoding="utf-8")
    doc.reload()
    assert doc.buffer.row == 1
    assert doc.buffer.col == 2
    assert doc.buffer.get_text() == "xxx\nyyy\nzzz\n"


def test_reload_preserves_read_only_pinned_state(tmp_path: Path) -> None:
    """A pinned read-only document stays read-only after reload."""
    p = tmp_path / "a.txt"
    p.write_text("v1\n", encoding="utf-8")
    doc = Document.open(p)
    doc.read_only_pinned = True
    doc.buffer.read_only = True
    p.write_text("v2\n", encoding="utf-8")
    doc.reload()
    assert doc.buffer.read_only is True


def test_reload_preserves_indent_options(tmp_path: Path) -> None:
    """Reload carries tab_width and use_spaces onto the re-read buffer."""
    p = tmp_path / "a.txt"
    p.write_text("v1\n", encoding="utf-8")
    doc = Document.open(p)
    doc.buffer.tab_width = 3
    doc.buffer.use_spaces = True
    p.write_text("v2 changed content\n", encoding="utf-8")
    doc.reload()
    assert doc.buffer.tab_width == 3
    assert doc.buffer.use_spaces is True


def test_reload_unlocked_stays_editable(tmp_path: Path) -> None:
    """An unpinned document stays editable after reload."""
    p = tmp_path / "a.txt"
    p.write_text("v1\n", encoding="utf-8")
    doc = Document.open(p)
    p.write_text("v2\n", encoding="utf-8")
    doc.reload()
    assert doc.buffer.read_only is False


def test_reload_raises_oserror_on_missing_file_and_keeps_buffer(
    tmp_path: Path,
) -> None:
    """Reload on a vanished file raises OSError, leaving the buffer alone."""
    p = tmp_path / "a.txt"
    p.write_text("v1\n", encoding="utf-8")
    doc = Document.open(p)
    text_before = doc.buffer.get_text()
    modified_before = doc.modified
    p.unlink()
    with pytest.raises(OSError):
        doc.reload()
    assert doc.buffer.get_text() == text_before
    assert doc.modified is modified_before


def test_reload_rejects_chunked_document(tmp_path: Path) -> None:
    """Reload refuses chunked documents without touching their buffer."""
    p = tmp_path / "big.txt"
    p.write_text("row0\nrow1\nrow2\n", encoding="utf-8")
    doc = Document.open_chunked(p)
    with pytest.raises(RuntimeError):
        doc.reload()
    assert doc.chunked is not None
    assert doc.buffer.locked is True


def test_reload_without_path_raises_value_error() -> None:
    """A pathless document refuses to reload with ``ValueError``."""
    doc = Document(None, TextBuffer())
    with pytest.raises(ValueError):
        doc.reload()
