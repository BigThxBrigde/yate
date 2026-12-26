"""Headless tests for the chunked file access helpers (L0 editor_core).

Covers :mod:`yate.editor_core.chunked`: multi-chunk row reads, scan
progression, LRU eviction, CRLF / BOM / CR-only handling, bisect row lookup
and the block-cached binary reader with dirty edits.
"""

# tests legitimately poke at internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pytest

from yate.editor_core.chunked import (
    MAX_CACHED_CHUNKS,
    ChunkedBinaryFile,
    ChunkedFallback,
    ChunkedTextFile,
    _decode_probe,
)
from yate.editor_core.document import Document


def _write_bytes(tmp_path: Path, name: str, data: bytes) -> Path:
    """Write *data* under *tmp_path* and return the file path."""
    path = tmp_path / name
    path.write_bytes(data)
    return path


def _sample_lines(count: int) -> list[str]:
    """Deterministic row content: ``line 0`` .. ``line <count - 1>``."""
    return [f"line {i}" for i in range(count)]


def _sample_text(count: int) -> str:
    """The sample rows joined by newlines (no trailing newline)."""
    return "\n".join(_sample_lines(count))


def test_chunked_text_cache_hit_reuses_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Re-reading a loaded row range does not touch the disk again."""
    path = _write_bytes(tmp_path, "rows.txt", _sample_text(200).encode())
    chunked = ChunkedTextFile(path, chunk_size=64)
    disk_reads = 0
    real = ChunkedTextFile._read_raw_chunk

    def spy(self: ChunkedTextFile, start: int) -> bytes:
        nonlocal disk_reads
        disk_reads += 1
        return real(self, start)

    monkeypatch.setattr(ChunkedTextFile, "_read_raw_chunk", spy)

    chunked.read_rows(0, 5)
    after_first = disk_reads
    chunked.read_rows(0, 5)

    assert after_first == 1  # one chunk was read from disk
    assert disk_reads == after_first  # the second read hit the cache only


def test_chunked_text_scan_terminates_after_external_truncation(
    tmp_path: Path,
) -> None:
    """A file truncated mid-scan ends the scan instead of spinning forever."""
    path = _write_bytes(tmp_path, "big.log", _sample_text(400).encode() + b"\n")
    chunked = ChunkedTextFile(path, chunk_size=64)
    chunked.scan_next_batch()
    path.write_bytes(b"abc")  # external truncation below the scanned prefix

    batches = 0
    while chunked.scan_next_batch():
        batches += 1
        assert batches < 200  # no-progress guard: the scan must terminate

    assert chunked.scanned_chunks < 200


def test_chunked_binary_lru_evicts_blocks(tmp_path: Path) -> None:
    """Block reads beyond the cache cap evict and re-read from disk."""
    payload = bytes(range(256)) * 40  # 40 blocks of 256 bytes
    path = _write_bytes(tmp_path, "blocks.bin", payload)
    source = ChunkedBinaryFile(path, len(payload), 0.0, block_size=256)

    for index in range(40):
        assert source.read(index * 256, 256) == payload[index * 256 : (index + 1) * 256]
    assert source.blocks_loaded() == 40

    # the first block was evicted long ago: re-reading it hits the disk again
    source.read(0, 256)
    assert source.blocks_loaded() == 41
    assert source.read(0, 256) == payload[0:256]


def test_chunked_binary_apply_edit_out_of_range(tmp_path: Path) -> None:
    """Editing past the file size raises ValueError."""
    path = _write_bytes(tmp_path, "tiny.bin", b"ABCDEFGH")
    source = ChunkedBinaryFile(path, 8, 0.0, block_size=64)

    with pytest.raises(ValueError):
        source.apply_edit(8, 0x41)


def test_chunked_binary_clear_edits_evicts_cached_blocks(tmp_path: Path) -> None:
    """After a save clears the edits, reads show the freshly written bytes."""
    path = _write_bytes(tmp_path, "saved.bin", b"ABCDEFGH")
    source = ChunkedBinaryFile(path, 8, 0.0, block_size=64)

    assert source.read(0, 8) == b"ABCDEFGH"
    source.apply_edit(0, ord("Z"))
    assert source.read(0, 8) == b"ZBCDEFGH"

    # simulate the save landing on disk, then the post-save clear_edits
    with open(path, "r+b") as handle:
        handle.seek(0)
        handle.write(b"ZBCDEFGH")
    source.clear_edits([0])

    # regression lock: the eviction must not serve the stale cached block
    assert source.read(0, 8) == b"ZBCDEFGH"


# --- ChunkedTextFile ---------------------------------------------------------


def test_chunked_text_reads_rows_across_chunks(tmp_path: Path) -> None:
    """A multi-chunk read reproduces ``text.split("\\n")`` exactly."""
    text = _sample_text(1000)
    path = _write_bytes(tmp_path, "sample.txt", text.encode("utf-8"))
    chunked = ChunkedTextFile(path, chunk_size=64)
    rows = chunked.read_rows(0, chunked.row_count())
    assert rows == text.split("\n")


def test_chunked_text_scan_progression(tmp_path: Path) -> None:
    """scan_next_batch grows scanned_chunks monotonically to the chunk count."""
    text = _sample_text(1000)
    path = _write_bytes(tmp_path, "sample.txt", text.encode("utf-8"))
    chunked = ChunkedTextFile(path, chunk_size=64)
    seen: list[int] = []
    while chunked.scan_next_batch():
        seen.append(chunked.scanned_chunks)
    seen.append(chunked.scanned_chunks)
    assert seen == sorted(seen)
    assert chunked.scanned_chunks > 1
    assert chunked.total_lines == 1000
    assert chunked.chunk_start_rows[0] == 0


def test_chunked_text_lru_evicts_old_chunks(tmp_path: Path) -> None:
    """Reading more chunks than the cache holds evicts, and re-reads stay right."""
    text = _sample_text(1000)
    path = _write_bytes(tmp_path, "sample.txt", text.encode("utf-8"))
    chunked = ChunkedTextFile(path, chunk_size=64)
    rows = chunked.read_rows(0, chunked.row_count())
    assert rows == text.split("\n")
    cache = cast(Any, chunked)._cache
    assert len(cache) <= MAX_CACHED_CHUNKS
    # The first chunks were evicted by the later ones; re-reading reloads
    # them from disk with correct content.
    assert chunked.read_rows(0, 10) == text.split("\n")[:10]


def test_chunked_text_handles_crlf(tmp_path: Path) -> None:
    """CRLF rows come back without carriage returns, boundaries intact."""
    lines = _sample_lines(200)
    text = "\r\n".join(lines)
    path = _write_bytes(tmp_path, "crlf.txt", text.encode("utf-8"))
    chunked = ChunkedTextFile(path, chunk_size=64)
    rows = chunked.read_rows(0, chunked.row_count())
    assert all("\r" not in row for row in rows)
    assert rows == lines


def test_chunked_text_strips_utf8_bom(tmp_path: Path) -> None:
    """A UTF-8 BOM is skipped: the first row has no U+FEFF."""
    text = _sample_text(50)
    path = _write_bytes(tmp_path, "bom.txt", b"\xef\xbb\xbf" + text.encode("utf-8"))
    chunked = ChunkedTextFile(path, chunk_size=64)
    first = chunked.read_rows(0, 1)
    assert first == ["line 0"]
    assert "\ufeff" not in first[0]
    assert chunked.encoding == "utf-8-sig"


def test_chunked_text_falls_back_on_cr_only(tmp_path: Path) -> None:
    """A CR-only file raises ChunkedFallback at construction."""
    path = _write_bytes(tmp_path, "cr.txt", b"alpha\rbeta\rgamma")
    with pytest.raises(ChunkedFallback):
        ChunkedTextFile(path, chunk_size=64)


def test_chunked_text_chunk_for_row_bisect(tmp_path: Path) -> None:
    """chunk_for_row bisects correctly and clamps out-of-range rows."""
    text = _sample_text(1000)
    path = _write_bytes(tmp_path, "sample.txt", text.encode("utf-8"))
    chunked = ChunkedTextFile(path, chunk_size=64)
    assert chunked.row_count() == 1000
    starts = chunked.chunk_start_rows
    assert chunked.chunk_for_row(0) == 0
    assert chunked.chunk_for_row(-5) == 0
    indices = [chunked.chunk_for_row(row) for row in (0, 1, 250, 500, 999, 1000)]
    assert indices == sorted(indices)
    for row in (250, 500, 999):
        index = chunked.chunk_for_row(row)
        assert starts[index] <= row
        assert index + 1 >= len(starts) or starts[index + 1] > row
    last = len(starts) - 1
    assert chunked.chunk_for_row(1000) == last
    assert chunked.chunk_for_row(5000) == last


def test_chunked_text_partial_final_chunk(tmp_path: Path) -> None:
    """A final chunk without a trailing newline keeps its last row intact."""
    lines = _sample_lines(37)
    text = "\n".join(lines)
    path = _write_bytes(tmp_path, "partial.txt", text.encode("utf-8"))
    chunked = ChunkedTextFile(path, chunk_size=64)
    assert chunked.row_count() == 37
    rows = chunked.read_rows(0, chunked.row_count())
    assert rows == lines
    assert rows[-1] == lines[-1]


# --- ChunkedBinaryFile -------------------------------------------------------


def test_chunked_binary_read_random_offsets(tmp_path: Path) -> None:
    """Random-offset reads across blocks match the original bytes."""
    data = bytes(range(256)) * 4
    path = _write_bytes(tmp_path, "blob.bin", data)
    binary = ChunkedBinaryFile(path, size=len(data), mtime=0.0, block_size=256)
    for offset, length in (
        (0, 1),
        (0, 1024),
        (100, 300),
        (255, 10),
        (512, 512),
        (767, 257),
        (1023, 1),
    ):
        assert binary.read(offset, length) == data[offset : offset + length]


def test_chunked_binary_dirty_edits_applied_on_read(tmp_path: Path) -> None:
    """Dirty byte edits are reflected in reads and reported by dirty_edits."""
    data = bytes(range(256)) * 4
    path = _write_bytes(tmp_path, "blob.bin", data)
    binary = ChunkedBinaryFile(path, size=len(data), mtime=0.0, block_size=256)
    binary.apply_edit(5, 0xFF)
    binary.apply_edit(300, 0x00)
    assert binary.dirty_edits() == {5: 0xFF, 300: 0x00}
    assert binary.read(0, 16) == data[:5] + b"\xff" + data[6:16]
    assert binary.read(295, 10) == data[295:300] + b"\x00" + data[301:305]


def test_chunked_binary_block_cache_limits_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A repeated read of the same region hits the cache: zero disk reads."""
    data = bytes(range(256)) * 4
    path = _write_bytes(tmp_path, "blob.bin", data)
    binary = ChunkedBinaryFile(path, size=len(data), mtime=0.0, block_size=256)
    original = cast(Any, binary)._read_block_from_disk
    calls: list[int] = []

    def counting(index: int) -> bytes:
        calls.append(index)
        return original(index)

    monkeypatch.setattr(binary, "_read_block_from_disk", counting)
    first = binary.read(100, 400)
    second = binary.read(100, 400)
    assert first == data[100:500]
    assert second == first
    # Blocks 0 and 1 were loaded once each; the second read was all hits.
    assert len(calls) == 2


def test_chunked_binary_out_of_range_raises(tmp_path: Path) -> None:
    """Reading past the end of the file raises ValueError."""
    data = bytes(range(256)) * 4
    path = _write_bytes(tmp_path, "blob.bin", data)
    binary = ChunkedBinaryFile(path, size=len(data), mtime=0.0, block_size=256)
    with pytest.raises(ValueError):
        binary.read(len(data) + 1, 1)


def test_chunked_binary_dirty_edits_span_multiple_blocks(tmp_path: Path) -> None:
    """Edits in several blocks read back correctly across block seams."""
    data = bytes(range(256)) * 4
    path = _write_bytes(tmp_path, "blob.bin", data)
    binary = ChunkedBinaryFile(path, size=len(data), mtime=0.0, block_size=64)
    binary.apply_edit(0, 0xAA)  # block 0
    binary.apply_edit(63, 0xBB)  # block 0 tail
    binary.apply_edit(64, 0xCC)  # block 1 head
    binary.apply_edit(200, 0xDD)  # block 3
    assert binary.dirty_edits() == {0: 0xAA, 63: 0xBB, 64: 0xCC, 200: 0xDD}
    assert binary.read(0, 128) == b"\xaa" + data[1:63] + b"\xbb\xcc" + data[65:128]
    assert binary.read(190, 20) == data[190:200] + b"\xdd" + data[201:210]
    # untouched blocks read straight from the payload
    assert binary.read(128, 64) == data[128:192]


def test_chunked_binary_clear_edits_drops_emptied_buckets(tmp_path: Path) -> None:
    """Clearing every edit of a block removes that block's dirty bucket."""
    data = bytes(range(256)) * 4
    path = _write_bytes(tmp_path, "blob.bin", data)
    binary = ChunkedBinaryFile(path, size=len(data), mtime=0.0, block_size=64)
    binary.apply_edit(0, 0xAA)  # block 0
    binary.apply_edit(64, 0xCC)  # block 1
    assert binary.dirty_edits() == {0: 0xAA, 64: 0xCC}
    binary.clear_edits([0])
    assert binary.dirty_edits() == {64: 0xCC}
    binary.clear_edits([64])
    assert binary.dirty_edits() == {}
    # with the buckets empty the reads serve the on-disk bytes again
    assert binary.read(0, 128) == data[:128]


def test_chunked_binary_partial_clear_keeps_surviving_edits(tmp_path: Path) -> None:
    """Clearing one edit of a block keeps the block's remaining edits."""
    data = bytes(range(256)) * 4
    path = _write_bytes(tmp_path, "blob.bin", data)
    binary = ChunkedBinaryFile(path, size=len(data), mtime=0.0, block_size=64)
    binary.apply_edit(1, 0xAA)
    binary.apply_edit(2, 0xBB)
    binary.clear_edits([1])
    assert binary.dirty_edits() == {2: 0xBB}
    # clear_edits evicts the block, so byte 1 comes back from disk unchanged
    assert binary.read(0, 4) == data[0:2] + b"\xbb" + data[3:4]


# --- Encoding parity with full-file decode ----------------------------------


def test_chunked_text_matches_full_decode_for_utf16_le_bom(tmp_path: Path) -> None:
    """UTF-16 LE BOM rows match a full-file decode across multiple chunks."""
    raw = b"\xff\xfe" + "中文\r\n第二行\n第三行\n".encode("utf-16-le")
    path = _write_bytes(tmp_path, "utf16le.txt", raw)
    chunked = ChunkedTextFile(path, chunk_size=16)

    rows = chunked.read_rows(0, chunked.row_count())
    expected = Document.open(path).buffer.lines

    assert chunked.encoding == "utf-16-le"
    assert chunked.scanned_chunks > 1
    assert rows == expected
    assert all("\ufffd" not in row for row in rows)


def test_chunked_text_matches_full_decode_for_utf16_be_bom(tmp_path: Path) -> None:
    """UTF-16 BE BOM rows match a full-file decode across multiple chunks."""
    raw = b"\xfe\xff" + "中文\r\n第二行\n第三行\n".encode("utf-16-be")
    path = _write_bytes(tmp_path, "utf16be.txt", raw)
    chunked = ChunkedTextFile(path, chunk_size=16)

    rows = chunked.read_rows(0, chunked.row_count())
    expected = Document.open(path).buffer.lines

    assert chunked.encoding == "utf-16-be"
    assert chunked.scanned_chunks > 1
    assert rows == expected
    assert all("\ufffd" not in row for row in rows)


def test_chunked_text_matches_full_decode_for_gbk_under_cp1252_locale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A GBK file wins over cp1252 under an English locale in both paths."""
    monkeypatch.setattr(
        "yate.editor_core.encoding.locale.getpreferredencoding",
        lambda _encoding=False: "cp1252",
    )
    path = _write_bytes(tmp_path, "gbk.txt", "中文测试\n第二行\n".encode("gbk"))
    chunked = ChunkedTextFile(path, chunk_size=16)

    full = Document.open(path)
    rows = chunked.read_rows(0, chunked.row_count())

    assert chunked.encoding == "gbk"
    assert full.encoding == "gbk"
    assert rows == full.buffer.lines
    assert all("\ufffd" not in row for row in rows)


def test_chunked_text_matches_full_decode_for_gb18030(tmp_path: Path) -> None:
    """Four-byte GB18030 sequences decode consistently in both paths."""
    text = "中文\n𠀀𠁀\n第二行\n"
    path = _write_bytes(tmp_path, "gb18030.txt", text.encode("gb18030"))
    chunked = ChunkedTextFile(path, chunk_size=16)

    full = Document.open(path)
    rows = chunked.read_rows(0, chunked.row_count())

    assert chunked.encoding == "gb18030"
    assert full.encoding == "gb18030"
    assert rows == full.buffer.lines
    assert all("\ufffd" not in row for row in rows)


@pytest.mark.parametrize(
    ("encoding", "bom"),
    [("utf-16-le", b"\xff\xfe"), ("utf-16-be", b"\xfe\xff")],
)
def test_chunked_probe_returns_utf16_bom_offset(
    tmp_path: Path, encoding: str, bom: bytes
) -> None:
    """Both UTF-16 BOMs yield a two-byte offset and a BOM-free first row."""
    raw = bom + "中文\r\n第二行\n".encode(encoding)
    path = _write_bytes(tmp_path, f"utf16-{encoding}.txt", raw)
    assert _decode_probe(raw) == (encoding, 2)

    chunked = ChunkedTextFile(path, chunk_size=16)
    first = chunked.read_rows(0, 1)

    assert chunked.encoding == encoding
    assert chunked._bom_offset == 2
    assert first == ["中文"]
    assert "\ufeff" not in first[0]


@pytest.mark.parametrize(
    ("encoding", "bom"),
    [("utf-16-le", b"\xff\xfe"), ("utf-16-be", b"\xfe\xff")],
)
def test_chunked_utf16_long_line_without_lf_matches_full_decode(
    tmp_path: Path, encoding: str, bom: bytes
) -> None:
    """An oversized UTF-16 line spanning many chunks decodes without loss."""
    long_row = "中文" * 400
    text = f"{long_row}\ntail\n"
    path = _write_bytes(tmp_path, f"long-{encoding}.txt", bom + text.encode(encoding))
    chunked = ChunkedTextFile(path, chunk_size=64)

    full = Document.open(path)
    rows = chunked.read_rows(0, chunked.row_count())

    assert chunked.encoding == encoding
    assert rows == full.buffer.lines
    assert rows[:2] == [long_row, "tail"]
    assert all("\ufffd" not in row for row in rows)
