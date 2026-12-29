"""End-to-end tests for applying resolved EditorConfig values to documents."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest

from yate import session as session_module
from yate.config import YateConfig
from yate.editor_core import Document
from yate.editor_core.encoding import encode_text
from yate.editor_core.indentation import indent_unit
from yate.editorconfig import clear_cache
from yate.session import EditorSession


@pytest.fixture(autouse=True)
def _isolate_parser_cache() -> Iterator[None]:
    """Keep the module-level directory cache clean across tests."""
    clear_cache()
    yield
    clear_cache()


def _write_config(directory: Path, text: str) -> Path:
    """Write ``.editorconfig`` in *directory* and invalidate the cache."""
    config = directory / ".editorconfig"
    config.write_text(text, encoding="utf-8")
    clear_cache()
    return config


def _open(session: EditorSession, path: Path) -> Document:
    """Open *path* and assert a non-binary document was produced."""
    doc = session.open(path)
    assert doc is not None
    return doc


def test_open_applies_editorconfig_indent_over_yaterc(tmp_path: Path) -> None:
    """Explicit indent values from .editorconfig override yaterc defaults."""
    _write_config(tmp_path, "root = true\n[*.py]\nindent_style = tab\nindent_size = 2\n")
    path = tmp_path / "a.py"
    path.write_text("x = 1\n", encoding="utf-8")
    session = EditorSession(YateConfig())

    doc = _open(session, path)

    assert doc.buffer.use_spaces is False
    assert doc.buffer.tab_width == 2
    assert indent_unit(2, False) == "\t"


def test_open_async_applies_same_editorconfig_overrides(tmp_path: Path) -> None:
    """The async open path applies the same overrides."""
    _write_config(
        tmp_path, "root = true\n[*.py]\nindent_style = tab\nindent_size = 2\n"
    )
    path = tmp_path / "a.py"
    path.write_text("x = 1\n", encoding="utf-8")
    session = EditorSession(YateConfig())

    doc = asyncio.run(session.open_async(path))

    assert doc is not None
    assert doc.buffer.use_spaces is False
    assert doc.buffer.tab_width == 2


def test_open_without_editorconfig_matches_legacy_buffer_options(tmp_path: Path) -> None:
    """An unconfigured path leaves legacy options and policy fields untouched."""
    config = YateConfig()
    config.tab_width = 3
    config.use_spaces = False
    session = EditorSession(config)
    path = tmp_path / "a.py"

    doc = _open(session, path)

    assert doc.buffer.tab_width == 3
    assert doc.buffer.use_spaces is False
    assert doc.trim_trailing_whitespace is None
    assert doc.insert_final_newline is None
    assert doc.max_line_length is None
    assert doc.encoding == "utf-8"
    assert doc.eol == "\n"


def test_new_buffer_never_applies_editorconfig(tmp_path: Path) -> None:
    """An unnamed scratch buffer ignores .editorconfig in its directory."""
    _write_config(tmp_path, "root = true\n[*]\nindent_size = 2\nmax_line_length = 80\n")
    session = EditorSession(YateConfig())

    doc = session.new_buffer()

    assert doc.path is None
    assert doc.buffer.tab_width == 4
    assert doc.max_line_length is None


def test_existing_file_detected_encoding_and_eol_outrank_editorconfig(
    tmp_path: Path,
) -> None:
    """For existing files, probed encoding and EOL beat editorconfig values."""
    _write_config(
        tmp_path,
        "root = true\n[*]\ncharset = utf-16le\nend_of_line = crlf\nindent_size = 2\n",
    )
    path = tmp_path / "a.txt"
    path.write_bytes(encode_text("hello\r\n", "utf-8-sig"))
    session = EditorSession(YateConfig())

    doc = _open(session, path)

    assert doc.encoding == "utf-8-sig"
    assert doc.eol == "\r\n"
    assert doc.buffer.tab_width == 2


def test_new_file_uses_editorconfig_charset_and_end_of_line_then_saves(
    tmp_path: Path,
) -> None:
    """A new file adopts charset / end_of_line and writes them back."""
    _write_config(tmp_path, "root = true\n[*]\ncharset = utf-8-bom\nend_of_line = crlf\n")
    path = tmp_path / "new.txt"
    session = EditorSession(YateConfig())

    doc = _open(session, path)
    doc.buffer.insert_text("alpha\n")
    doc.save()

    assert doc.encoding == "utf-8-sig"
    assert doc.eol == "\r\n"
    assert path.read_bytes() == b"\xef\xbb\xbfalpha\r\n"


def test_invalid_indent_value_falls_back_to_yaterc(tmp_path: Path) -> None:
    """Out-of-domain or unknown indent values are ignored."""
    _write_config(tmp_path, "root = true\n[*]\nindent_size = 32\nindent_style = weird\n")
    config = YateConfig()
    config.tab_width = 6
    config.use_spaces = False
    session = EditorSession(config)

    doc = _open(session, tmp_path / "a.txt")

    assert doc.buffer.tab_width == 6
    assert doc.buffer.use_spaces is False


def test_open_async_existing_file_keeps_detected_encoding(tmp_path: Path) -> None:
    """The async open path also preserves detected encoding and EOL."""
    _write_config(
        tmp_path,
        "root = true\n[*]\ncharset = utf-16le\nend_of_line = crlf\nindent_size = 2\n",
    )
    path = tmp_path / "a.txt"
    path.write_bytes(encode_text("hello\r\n", "utf-8-sig"))
    session = EditorSession(YateConfig())

    doc = asyncio.run(session.open_async(path))

    assert doc is not None
    assert doc.encoding == "utf-8-sig"
    assert doc.eol == "\r\n"
    assert doc.buffer.tab_width == 2


def test_save_trims_trailing_spaces_and_tabs_only(tmp_path: Path) -> None:
    """Trailing whitespace trimming leaves indentation and buffer text intact."""
    _write_config(tmp_path, "root = true\n[*]\ntrim_trailing_whitespace = true\n")
    path = tmp_path / "a.txt"
    original = "  keep  \t\n\ttab end \nline\n"
    path.write_bytes(original.encode("utf-8"))
    session = EditorSession(YateConfig())

    doc = _open(session, path)
    doc.save()

    assert path.read_bytes() == b"  keep\n\ttab end\nline\n"
    assert doc.buffer.get_text() == original


def test_save_insert_final_newline_true_and_false_combinations(
    tmp_path: Path,
) -> None:
    """insert_final_newline normalizes a trailing newline run in both modes."""
    true_dir = tmp_path / "true_case"
    true_dir.mkdir()
    _write_config(
        true_dir,
        "root = true\n[*]\ntrim_trailing_whitespace = true\ninsert_final_newline = true\n",
    )
    false_dir = tmp_path / "false_case"
    false_dir.mkdir()
    _write_config(
        false_dir,
        "root = true\n[*]\ntrim_trailing_whitespace = true\ninsert_final_newline = false\n",
    )
    session = EditorSession(YateConfig())
    true_path = true_dir / "a.txt"
    false_path = false_dir / "a.txt"
    # Write exact LF bytes: Path.write_text translates \n to \r\n on Windows.
    true_path.write_bytes(b"a  \n\n")
    false_path.write_bytes(b"a  \n\n")

    _open(session, true_path).save()
    _open(session, false_path).save()

    assert true_path.read_bytes() == b"a\n"
    assert false_path.read_bytes() == b"a"


def test_save_policy_preserves_crlf_roundtrip(tmp_path: Path) -> None:
    """Save policies keep CRLF endings and the final CRLF intact."""
    _write_config(
        tmp_path,
        "root = true\n[*]\nend_of_line = crlf\n"
        "trim_trailing_whitespace = true\ninsert_final_newline = true\n",
    )
    path = tmp_path / "a.txt"
    path.write_bytes(b"one  \r\ntwo\r\n")
    session = EditorSession(YateConfig())

    doc = _open(session, path)
    doc.save()

    assert path.read_bytes() == b"one\r\ntwo\r\n"


def test_save_policy_replays_mixed_eol_when_line_count_unchanged(
    tmp_path: Path,
) -> None:
    """A policy-enabled save replays per-line EOLs on a mixed file with
    an unchanged line count."""
    _write_config(tmp_path, "root = true\n[*]\ntrim_trailing_whitespace = true\n")
    path = tmp_path / "mixed.txt"
    path.write_bytes(b"a \r\nb \nc\r\n")
    session = EditorSession(YateConfig())

    doc = _open(session, path)
    doc.save()

    assert path.read_bytes() == b"a\r\nb\nc\r\n"


def test_save_policy_preserves_bom_roundtrip(tmp_path: Path) -> None:
    """Save policies keep the UTF-8 BOM while trimming trailing whitespace."""
    _write_config(
        tmp_path,
        "root = true\n[*]\ntrim_trailing_whitespace = true\ninsert_final_newline = true\n",
    )
    path = tmp_path / "bom.txt"
    path.write_bytes(encode_text("中文  \n", "utf-8-sig"))
    session = EditorSession(YateConfig())

    doc = _open(session, path)
    doc.save()

    assert path.read_bytes() == encode_text("中文\n", "utf-8-sig")


def test_save_without_editorconfig_keeps_mixed_eol_noop_byte_identical(
    tmp_path: Path,
) -> None:
    """Without policies, an unmodified mixed-EOL save reproduces exact bytes."""
    path = tmp_path / "mixed.txt"
    path.write_bytes(b"a\r\nb\nc\r\n")
    session = EditorSession(YateConfig())

    doc = _open(session, path)
    doc.save()

    assert path.read_bytes() == b"a\r\nb\nc\r\n"


def test_save_as_uses_open_doc_policies(tmp_path: Path) -> None:
    """Saving to another path keeps the policies resolved at open time."""
    _write_config(tmp_path, "root = true\n[*]\ninsert_final_newline = true\n")
    path = tmp_path / "a.txt"
    path.write_bytes(b"x")
    session = EditorSession(YateConfig())

    doc = _open(session, path)
    target = tmp_path / "b.txt"
    doc.save(target)

    assert target.read_bytes() == b"x\n"
    assert doc.path == target


def test_set_fileformat_still_overrides_opened_document_eol(tmp_path: Path) -> None:
    """An explicit :set fileformat equivalent still wins on an open document."""
    _write_config(tmp_path, "root = true\n[*]\nend_of_line = crlf\n")
    path = tmp_path / "a.txt"
    session = EditorSession(YateConfig())

    doc = _open(session, path)
    assert doc.eol == "\r\n"
    doc.set_eol("\n")
    doc.buffer.insert_text("a\n")
    doc.save()

    assert path.read_bytes() == b"a\n"


def test_apply_editorconfig_logs_only_applied_indent_overrides(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Indent debug logging stays silent without overrides and records them."""
    calls: list[tuple[str, tuple[object, ...]]] = []

    def capture(msg: str, *args: object) -> None:
        calls.append((msg, args))

    monkeypatch.setattr(session_module.log, "debug", capture)
    session = EditorSession(YateConfig())
    plain = tmp_path / "plain.py"
    plain.write_text("x = 1\n", encoding="utf-8")
    _open(session, plain)

    assert [c for c in calls if c[0].startswith("editorconfig:")] == []

    _write_config(tmp_path, "root = true\n[*.py]\nindent_style = tab\nindent_size = 2\n")
    configured = tmp_path / "configured.py"
    configured.write_text("x = 1\n", encoding="utf-8")
    _open(session, configured)

    logged = [c for c in calls if c[0].startswith("editorconfig:")]
    assert logged == [
        (
            "editorconfig: %s -> tab_width=%s use_spaces=%s",
            (configured, 2, False),
        )
    ]
