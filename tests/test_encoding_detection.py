"""Deterministic encoding detection and BOM/EOL helpers (issue IL678W)."""

from __future__ import annotations

import locale

import pytest

from yate.editor_core.encoding import (
    CANDIDATE_CODECS,
    analyze_eol,
    bom_for,
    decode_bytes,
    decode_probe,
    encode_text,
    line_endings,
)


def test_decode_bytes_round_trips_utf8_without_bom() -> None:
    """Plain UTF-8 decodes to the original text and re-encodes byte for byte."""
    raw = "hello 中文\n".encode("utf-8")
    text, encoding = decode_bytes(raw)
    assert encoding == "utf-8"
    assert text == "hello 中文\n"
    assert encode_text(text, encoding) == raw


def test_decode_bytes_round_trips_utf8_with_bom() -> None:
    """A UTF-8 BOM is stripped from the text and restored on encode."""
    raw = b"\xef\xbb\xbf" + "中文\n".encode("utf-8")
    text, encoding = decode_bytes(raw)
    assert encoding == "utf-8-sig"
    assert text == "中文\n"
    assert "\ufeff" not in text
    assert encode_text(text, encoding) == raw


def test_decode_bytes_round_trips_utf16_le_bom() -> None:
    """UTF-16 LE BOM selects the LE codec and preserves its byte order."""
    raw = b"\xff\xfe" + "中文\r\n".encode("utf-16-le")
    text, encoding = decode_bytes(raw)
    assert encoding == "utf-16-le"
    assert text == "中文\r\n"
    assert "\ufeff" not in text
    assert encode_text(text, encoding) == raw


def test_decode_bytes_round_trips_utf16_be_bom() -> None:
    """UTF-16 BE BOM selects the BE codec and preserves its byte order."""
    raw = b"\xfe\xff" + "中文\r\n".encode("utf-16-be")
    text, encoding = decode_bytes(raw)
    assert encoding == "utf-16-be"
    assert text == "中文\r\n"
    assert "\ufeff" not in text
    assert encode_text(text, encoding) == raw


def test_decode_bytes_detects_gbk_under_english_locale(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GBK Chinese bytes are recognised even when the locale is cp1252."""
    monkeypatch.setattr("yate.editor_core.encoding.locale.getpreferredencoding",
                        lambda do_setlocale=True: "cp1252")
    raw = "中文测试\r\n".encode("gbk")
    text, encoding = decode_bytes(raw)
    assert encoding == "gbk"
    assert text == "中文测试\r\n"
    assert "\ufffd" not in text
    assert encode_text(text, encoding) == raw


def test_decode_bytes_detects_gb18030_four_byte_sequence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A GB18030-only four-byte character selects gb18030 over gbk."""
    monkeypatch.setattr("yate.editor_core.encoding.locale.getpreferredencoding",
                        lambda do_setlocale=True: "UTF-8")
    raw = "中文\U00020000\n".encode("gb18030")
    text, encoding = decode_bytes(raw)
    assert encoding == "gb18030"
    assert text == "中文\U00020000\n"
    assert encode_text(text, encoding) == raw


def test_decode_bytes_prefers_gbk_over_cp1252_for_chinese_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """cp1252 never wins over a valid GBK Chinese sample."""
    monkeypatch.setattr("yate.editor_core.encoding.locale.getpreferredencoding",
                        lambda do_setlocale=True: "cp1252")
    raw = "中文测试".encode("gbk")
    text, encoding = decode_bytes(raw)
    assert encoding == "gbk"
    assert text == "中文测试"
    assert "\ufffd" not in text


def test_decode_bytes_keeps_cp1252_for_single_high_byte_latin() -> None:
    """A lone cp1252 high byte still decodes as Latin text, not CJK."""
    text, encoding = decode_bytes(b"caf\xe9")
    assert encoding == "cp1252"
    assert text == "café"


def test_decode_bytes_rejects_two_byte_binary_junk_as_gbk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two high bytes lack GBK evidence and stay on the replacement path."""
    monkeypatch.setattr("yate.editor_core.encoding.locale.getpreferredencoding",
                        lambda do_setlocale=True: "")
    raw = bytes([0x81, 0x8D])
    text, encoding = decode_bytes(raw)
    assert encoding == "utf-8"
    assert text == raw.decode("utf-8", errors="replace")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (b"\xef\xbb\xbfhi", ("utf-8-sig", 3)),
        (b"\xff\xfehi", ("utf-16-le", 2)),
        (b"\xfe\xffhi", ("utf-16-be", 2)),
        (b"plain", ("utf-8", 0)),
    ],
)
def test_decode_probe_returns_encoding_and_bom_offset(
    raw: bytes, expected: tuple[str, int]
) -> None:
    """The head probe reports the same codec and BOM offset as full decode."""
    assert decode_probe(raw) == expected


def test_candidate_codec_order_is_fixed() -> None:
    """The detection order is pinned against accidental reordering."""
    assert CANDIDATE_CODECS == ("utf-8", "gbk", "gb18030")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", ("\n", False)),
        ("a\r\nb\r\n", ("\r\n", False)),
        ("a\nb\n", ("\n", False)),
        ("a\rb\r", ("\r", False)),
        ("a\r\nb\n", ("\r\n", True)),
        ("a\rb\nc\r\n", ("\r\n", True)),
    ],
)
def test_analyze_eol_reports_dominant_and_mixed(
    text: str, expected: tuple[str, bool]
) -> None:
    """Dominant EOL keeps the CRLF tie-break and mixed endings are flagged."""
    assert analyze_eol(text) == expected


def test_bom_for_returns_expected_prefixes() -> None:
    """BOM emission follows the canonical encoding names."""
    assert bom_for("utf-8-sig") == b"\xef\xbb\xbf"
    assert bom_for("utf-16-le") == b"\xff\xfe"
    assert bom_for("utf-16-be") == b"\xfe\xff"
    assert bom_for("utf-8") == b""
    assert bom_for("gbk") == b""
    assert bom_for("gb18030") == b""


def test_encode_text_raises_on_unencodable_character() -> None:
    """An unrepresentable character raises instead of being replaced."""
    with pytest.raises(UnicodeEncodeError):
        encode_text("中文\U0001f600", "gbk")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a\r\nb\nc\r\n", ("\r\n", "\n", "\r\n", "")),
        ("a\r\nb\nc", ("\r\n", "\n", "")),
        ("a\rb\r", ("\r", "\r", "")),
        ("a\nb\n", ("\n", "\n", "")),
        ("plain", ("",)),
    ],
)
def test_line_endings_matches_lf_normalized_lines(
    text: str, expected: tuple[str, ...]
) -> None:
    """Per-line EOLs align one-to-one with the LF-normalized lines."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    assert len(line_endings(text)) == len(normalized.split("\n"))
    assert line_endings(text) == expected


def test_decode_bytes_utf8_bom_with_invalid_payload_falls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A UTF-8 BOM over invalid UTF-8 falls through to the legacy codecs."""
    def preferred(_do_setlocale: bool) -> str:
        return "cp1252"

    monkeypatch.setattr(locale, "getpreferredencoding", preferred)
    raw = b"\xef\xbb\xbf" + "中文".encode("gbk")

    text, encoding = decode_bytes(raw)

    assert encoding == "cp1252"
    assert text == raw.decode("cp1252")
    assert decode_probe(raw) == ("cp1252", 0)


def test_decode_bytes_utf16_bom_with_invalid_payload_degrades() -> None:
    """A UTF-16 BOM wins and degrades lone surrogates with U+FFFD."""
    raw = b"\xff\xfe" + b"\x00\xd8"

    text, encoding = decode_bytes(raw)

    assert encoding == "utf-16-le"
    assert text == "\ufffd"
    assert decode_probe(raw) == ("utf-16-le", 2)


def test_decode_probe_truncated_utf8_head_stays_utf8() -> None:
    """A 64 KiB probe window cut inside CJK text still reports utf-8."""
    raw = ("测试内容" * 20000).encode("utf-8")[:65536]
    assert decode_probe(raw) == ("utf-8", 0)


def test_decode_probe_utf8_sig_truncated_cjk_keeps_bom_offset() -> None:
    """A BOM over truncated CJK keeps utf-8-sig and its three-byte offset."""
    raw = b"\xef\xbb\xbf" + ("中文测试" * 3).encode("utf-8")[:20]
    assert decode_probe(raw) == ("utf-8-sig", 3)


def test_decode_probe_truncated_gbk_cjk_stays_gbk() -> None:
    """A GBK sample cut after a dangling lead byte still reports gbk."""
    raw = ("中文\n" * 13).encode("gbk")[:61]
    assert decode_probe(raw) == ("gbk", 0)


def test_decode_probe_utf16_le_truncated_code_unit_keeps_offset() -> None:
    """A UTF-16 LE BOM wins even when the probe ends mid code unit."""
    raw = b"\xff\xfe" + ("中文测试" * 3).encode("utf-16-le")[:9]
    assert decode_probe(raw) == ("utf-16-le", 2)


def test_decode_probe_small_odd_utf8_sample_stays_utf8() -> None:
    """A short odd-length utf-8 sample cut mid character stays utf-8."""
    raw = ("测试" * 100).encode("utf-8")[:199]
    assert decode_probe(raw) == ("utf-8", 0)


@pytest.mark.parametrize(
    ("whole", "head"),
    [
        pytest.param(
            ("测试内容" * 20000).encode("utf-8"),
            ("测试内容" * 20000).encode("utf-8")[:65536],
            id="utf-8-truncated-head",
        ),
        pytest.param(
            b"\xef\xbb\xbf" + ("中文测试" * 30).encode("utf-8"),
            b"\xef\xbb\xbf" + ("中文测试" * 30).encode("utf-8")[:20],
            id="utf-8-sig-truncated-cjk",
        ),
        pytest.param(
            ("中文\n" * 13).encode("gbk"),
            ("中文\n" * 13).encode("gbk")[:61],
            id="gbk-truncated-dangling-lead",
        ),
        pytest.param(
            b"\xff\xfe" + ("中文测试" * 3).encode("utf-16-le"),
            b"\xff\xfe" + ("中文测试" * 3).encode("utf-16-le")[:11],
            id="utf-16-le-truncated-code-unit",
        ),
        pytest.param(
            ("测试" * 100).encode("utf-8"),
            ("测试" * 100).encode("utf-8")[:199],
            id="utf-8-small-odd-sample",
        ),
        pytest.param(
            b"a" * 65531 + "中中中".encode("gbk"),
            (b"a" * 65531 + "中中中".encode("gbk"))[:65535],
            id="gbk-tail-odd-window",
        ),
    ],
)
def test_decode_probe_agrees_with_full_decode_bytes(
    whole: bytes, head: bytes
) -> None:
    """The head probe picks the same codec as a full-file decode."""
    assert decode_probe(head)[0] == decode_bytes(whole)[1]


def test_decode_probe_window_trimmed_to_pure_ascii_is_not_utf8() -> None:
    """A rollback removing the window's ONLY high bytes must not hand the
    candidates a vacuous ASCII pass; the untrimmed window decides, keeping
    the probe verdict identical to decoding the same window whole."""
    head = b"a" * 65533 + "中".encode("gbk")
    assert len(head) == 65535
    assert decode_probe(head)[0] != "utf-8"
    assert decode_probe(head)[0] == decode_bytes(head)[1]


def test_decode_probe_gbk_evidence_at_window_tail_stays_gbk() -> None:
    """GBK evidence concentrated in the last bytes survives the rollback.

    The review iteration for the truncation fix: an ASCII window whose few
    GBK bytes sit at the very tail must not lose the gbk candidate when the
    utf-8-oriented trim cuts a trail byte (evidence is counted on the full
    window and candidates are retried untrimmed).
    """
    head = b"a" * 65532 + "中中".encode("gbk")
    assert len(head) == 65536
    assert decode_probe(head) == ("gbk", 0)


def test_decode_probe_gbk_evidence_odd_window_stays_gbk() -> None:
    """The odd-length parity cut variant keeps the same gbk verdict.

    Four GBK bytes at the tail of an odd 65535-byte window: the parity
    step plus the dangling-lead rollback still leave two high bytes in the
    trimmed window, where gbk strict-decodes them.
    """
    head = b"a" * 65531 + "中中".encode("gbk")
    assert len(head) == 65535
    assert decode_probe(head) == ("gbk", 0)


def test_decode_probe_gb18030_tail_cut_by_parity_retry_stays_gb18030() -> None:
    """A four-byte GB18030 window ending on an odd length still reports it.

    The parity rollback shortens the odd window; whichever pass accepts
    the bytes, the verdict must stay gb18030 like the full-file decode.
    """
    whole = "中文\n𠀀𠁀\n第二行\n".encode("gb18030")
    assert len(whole) % 2 == 1
    assert decode_probe(whole) == ("gb18030", 0)
    assert decode_bytes(whole)[1] == "gb18030"
