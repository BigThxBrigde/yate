"""Runtime ``:set fileformat`` / ``:set fileencoding`` dispatch (IL678W)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from yate.commands import SET_APPLY, SET_OPTION_INDEX, register_commands
from yate.config import OPTION_SPECS, set_option_value_candidates
from yate.editor import Editor
from yate.editor_core import Document
from yate.editor_core.encoding import encode_text
from yate.registries import CommandRegistry


class _DocEditor:
    """Minimal editor stand-in exercising the real L3 setter methods."""

    def __init__(self, doc: Document) -> None:
        self.session = SimpleNamespace(doc=doc)
        self.notes: list[tuple[str, str]] = []
        self.ui_refreshes: int = 0

    def message(self, text: str, kind: str = "") -> None:
        """Record one message-line output."""
        self.notes.append((text, kind))

    def refresh_ui(self) -> None:
        """Count UI refresh requests."""
        self.ui_refreshes += 1

    def set_fileformat(self, value: str) -> None:
        """Delegate to the real Editor method."""
        Editor.set_fileformat(cast(Any, self), value)

    def set_fileencoding(self, value: str) -> None:
        """Delegate to the real Editor method."""
        Editor.set_fileencoding(cast(Any, self), value)


def _dispatch(doc: Document) -> tuple[CommandRegistry, _DocEditor]:
    """Register the built-in commands against a document-bound stand-in."""
    editor = _DocEditor(doc)
    registry = CommandRegistry()
    register_commands(registry, cast(Any, editor))
    return registry, editor


@pytest.mark.parametrize(("value", "expected"), [("CRLF", "\r\n"), ("LF", "\n")])
def test_set_fileformat_switches_eol_and_save_bytes(
    tmp_path: Path, value: str, expected: str
) -> None:
    """``:set fileformat`` selects the EOL used by the next save."""
    path = tmp_path / "format.txt"
    path.write_bytes(b"a\nb\n")
    doc = Document.open(path)
    registry, editor = _dispatch(doc)
    entry = registry.get("set")
    assert entry is not None

    entry.func(f"fileformat={value}")
    assert doc.eol == expected
    assert doc.eol_mixed is False
    assert editor.ui_refreshes == 1
    doc.save()
    assert path.read_bytes() == f"a{expected}b{expected}".encode("utf-8")


@pytest.mark.parametrize("encoding", [
    "utf-8", "utf-8-sig", "utf-16-le", "utf-16-be", "gbk", "gb18030",
])
def test_set_fileencoding_switches_encoding_and_save_bytes(
    tmp_path: Path, encoding: str
) -> None:
    """``:set fileencoding`` selects the codec and BOM written on save."""
    text = "中文\U00020000\n" if encoding == "gb18030" else "中文测试\n"
    path = tmp_path / "encoded.txt"
    path.write_bytes(encode_text(text, "utf-8"))
    doc = Document.open(path)
    registry, editor = _dispatch(doc)
    entry = registry.get("set")
    assert entry is not None

    entry.func(f"fileencoding={encoding}")
    assert doc.encoding == encoding
    assert editor.ui_refreshes == 1
    doc.save()
    assert path.read_bytes() == encode_text(text, encoding)


def test_set_fileencoding_gbk_rejects_emoji_and_keeps_file_untouched(
    tmp_path: Path,
) -> None:
    """An unencodable character leaves the original bytes and mtime intact."""
    path = tmp_path / "gbk.txt"
    raw = encode_text("中文\n", "gbk")
    path.write_bytes(raw)
    before = path.stat().st_mtime_ns
    doc = Document.open(path)
    registry, _editor = _dispatch(doc)
    entry = registry.get("set")
    assert entry is not None

    entry.func("fileencoding=gbk")
    doc.buffer.insert_text("\U0001f600")
    with pytest.raises(UnicodeEncodeError):
        doc.save()
    assert path.read_bytes() == raw
    assert path.stat().st_mtime_ns == before
    assert list(tmp_path.iterdir()) == [path]


def test_set_invalid_fileformat_reports_error_and_keeps_state() -> None:
    """An illegal fileformat warns with the spec-derived message."""
    doc = Document()
    doc.set_eol("\r\n")
    registry, editor = _dispatch(doc)
    entry = registry.get("set")
    assert entry is not None

    entry.func("fileformat=CR")
    assert any("fileformat must be one of ('CRLF', 'LF')" in text
               for text, _ in editor.notes)
    assert doc.eol == "\r\n"
    assert editor.ui_refreshes == 0


def test_set_invalid_fileencoding_reports_error_and_keeps_state() -> None:
    """An illegal fileencoding warns with the spec-derived message."""
    doc = Document()
    doc.encoding = "utf-8"
    registry, editor = _dispatch(doc)
    entry = registry.get("set")
    assert entry is not None

    entry.func("fileencoding=shift_jis")
    assert any("fileencoding must be one of" in text for text, _ in editor.notes)
    assert doc.encoding == "utf-8"
    assert editor.ui_refreshes == 0


def test_set_fileformat_clears_mixed_indicator(tmp_path: Path) -> None:
    """An explicit format choice replaces the MIXED indicator."""
    path = tmp_path / "mixed.txt"
    path.write_bytes(b"a\r\nb\nc\r\n")
    doc = Document.open(path)
    assert doc.eol_mixed is True
    registry, _editor = _dispatch(doc)
    entry = registry.get("set")
    assert entry is not None

    entry.func("fileformat=LF")
    assert doc.eol_mixed is False
    assert doc.eol == "\n"


def test_set_encoding_options_come_from_single_spec_table() -> None:
    """Both options derive validation, candidates and apply from OPTION_SPECS."""
    assert set_option_value_candidates("fileformat") == ("CRLF", "LF")
    assert set_option_value_candidates("fileencoding") == (
        "utf-8", "utf-8-sig", "utf-16-le", "utf-16-be", "gbk", "gb18030",
    )
    assert set(SET_APPLY) >= {"fileformat", "fileencoding"}
    assert set(SET_OPTION_INDEX) >= {"fileformat", "fileencoding"}
    specs = {spec.name: spec for spec in OPTION_SPECS}
    assert specs["fileformat"].kind == "enum"
    assert specs["fileencoding"].kind == "enum"
    assert not specs["fileformat"].rc_visible
    assert not specs["fileencoding"].rc_visible


def test_set_fileencoding_then_save_as_writes_new_bom(tmp_path: Path) -> None:
    """Saving to another path after :set fileencoding writes the new codec/BOM."""
    source = tmp_path / "source.txt"
    raw = "中文\n".encode("utf-8")
    source.write_bytes(raw)
    doc = Document.open(source)
    registry, _editor = _dispatch(doc)
    entry = registry.get("set")
    assert entry is not None

    entry.func("fileencoding=utf-16-be")
    target = tmp_path / "target.txt"
    doc.save(target)

    assert target.read_bytes() == encode_text("中文\n", "utf-16-be")
    assert source.read_bytes() == raw
