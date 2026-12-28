"""Deterministic encoding and line-ending detection for file I/O.

This L0 leaf is the single source of truth for the byte-level codec order
shared by :class:`~yate.editor_core.document.Document` (full-file open/save)
and :class:`~yate.editor_core.chunked.ChunkedTextFile` (head probe and
chunk decoding), so both paths agree on the encoding of a file.

Detection is deliberately deterministic: BOMs first, then strict standard
library codecs in a fixed order.  No probabilistic charset guessing or
third-party detector is used.  The canonical names returned here are also
the values accepted by ``:set fileencoding``.
"""

from __future__ import annotations

import locale

#: Ordered BOM table: leading bytes -> canonical codec name.
BOMS: tuple[tuple[bytes, str], ...] = (
    (b"\xef\xbb\xbf", "utf-8-sig"),
    (b"\xff\xfe", "utf-16-le"),
    (b"\xfe\xff", "utf-16-be"),
)

#: Fixed deterministic non-BOM candidate order (see the task plan).
CANDIDATE_CODECS: tuple[str, ...] = ("utf-8", "gbk", "gb18030")

#: Minimum number of high bytes (>= 0x80) required before a GBK/GB18030
#: candidate is accepted.  In a strict GBK/GB18030 decode every high byte
#: belongs to a multibyte sequence, so this is a deterministic evidence
#: threshold that keeps short binary junk on the legacy replacement path.
MIN_CJK_MULTIBYTE_BYTES: int = 4


def bom_for(encoding: str) -> bytes:
    """Return the leading BOM bytes written for *encoding*, or ``b""``."""
    for bom, codec in BOMS:
        if codec == encoding:
            return bom
    return b""


def _has_cjk_evidence(raw: bytes) -> bool:
    """Whether *raw* carries enough multibyte evidence for a GBK candidate."""
    return sum(1 for byte in raw if byte >= 0x80) >= MIN_CJK_MULTIBYTE_BYTES


def _try_candidates(raw: bytes, trimmed: bytes | None = None) -> str | None:
    """Return the first deterministic non-BOM codec that decodes *raw*.

    When *trimmed* is given (head-probe path) every candidate is tried on
    the boundary-trimmed window first, so a utf-8 window cut mid sequence
    still reports utf-8, and then retried on the full *raw* window, so a
    candidate rejected only because the trim cut a legacy codec's trailing
    byte (e.g. a GB18030 four-byte sequence) still wins over the locale
    fallback.  The CJK evidence threshold always counts the full *raw*
    window: the trim must not push a legacy candidate below the admission
    evidence, or a truncated head and a full-file decode would diverge.
    """
    attempts: tuple[bytes, ...] = (raw,)
    if (
        trimmed is not None
        and trimmed != raw
        # A rollback that removed the window's ONLY high bytes turns every
        # strict decode into a vacuous ASCII pass; the trimmed verdict is
        # then meaningless and only the untrimmed window may decide.
        and any(byte >= 0x80 for byte in trimmed)
    ):
        attempts = (trimmed, raw)
    for window in attempts:
        for codec in CANDIDATE_CODECS:
            if codec in ("gbk", "gb18030") and not _has_cjk_evidence(raw):
                continue
            try:
                window.decode(codec)
            except (UnicodeDecodeError, LookupError):
                continue
            return codec
    for codec in (locale.getpreferredencoding(False), "cp1252"):
        if not codec:
            continue
        try:
            raw.decode(codec)
        except (UnicodeDecodeError, LookupError):
            continue
        return codec
    return None


def decode_bytes(raw: bytes) -> tuple[str, str]:
    """Decode *raw* and return ``(text, canonical_encoding)``.

    BOMs take precedence: ``utf-8-sig`` strips the UTF-8 BOM, and
    ``utf-16-le`` / ``utf-16-be`` strip their two-byte BOM and decode the
    remainder with the indicated byte order.  A UTF-8 BOM followed by
    invalid UTF-8 falls through to the legacy candidate order (preserving
    the historical behaviour); a UTF-16 BOM wins and degrades with
    replacements rather than risking a GBK misdetection of binary data.
    """
    for bom, codec in BOMS:
        if not raw.startswith(bom):
            continue
        payload = raw if codec == "utf-8-sig" else raw[len(bom) :]
        try:
            return payload.decode(codec), codec
        except UnicodeDecodeError:
            if codec == "utf-8-sig":
                break
            return payload.decode(codec, errors="replace"), codec
    codec = _try_candidates(raw)
    if codec is not None:
        return raw.decode(codec), codec
    return raw.decode("utf-8", errors="replace"), "utf-8"


def _trim_partial_tail(raw: bytes) -> bytes:
    """Roll a truncated head probe back to a complete utf-8 boundary.

    A 64 KiB probe window can cut a multibyte sequence in half; the
    truncated probe would then fail strict utf-8 decoding and fall through
    to GBK, misdetecting the whole file.  The odd-length parity rollback
    first is a conservative tail cut (it only shortens by one byte); the
    utf-8 continuation-byte and dangling-lead rollbacks run afterwards, so
    the result always ends on a utf-8 character boundary regardless of the
    parity step.  Legacy codecs are not boundary-analyzable here; callers
    retry candidates on the untrimmed window (see :func:`_try_candidates`)
    so a trim that cuts a GBK/GB18030 trail byte cannot lose that
    candidate.
    """
    end = len(raw)
    if end % 2 == 1:
        end -= 1
    backs = 0
    while end > 0 and backs < 3 and 0x80 <= raw[end - 1] < 0xC0:
        end -= 1
        backs += 1
    if end > 0 and raw[end - 1] >= 0xC0:
        end -= 1
    return raw[:end]


def decode_probe(raw: bytes) -> tuple[str, int]:
    """Probe *raw* and return ``(canonical_encoding, bom_offset)``.

    Uses the same candidate order as :func:`decode_bytes` so a head probe
    and a full-file decode agree.  Candidates are tried on the window
    rolled back to a complete utf-8 boundary via :func:`_trim_partial_tail`
    first (a cut multibyte sequence would otherwise fail strict utf-8 and
    fall through to GBK) and on the untrimmed window second (the rollback
    can cut a legacy codec's trail byte), with the CJK evidence counted on
    the untrimmed window.  A UTF-8 BOM that still fails strict UTF-8 after
    the rollback falls through; a UTF-16 BOM wins with its two-byte offset.
    """
    trimmed = _trim_partial_tail(raw)
    for bom, codec in BOMS:
        if not raw.startswith(bom):
            continue
        if codec == "utf-8-sig":
            try:
                trimmed.decode("utf-8-sig")
            except UnicodeDecodeError:
                break
        return codec, len(bom)
    codec = _try_candidates(raw, trimmed)
    return (codec, 0) if codec is not None else ("utf-8", 0)


def encode_text(text: str, encoding: str) -> bytes:
    """Encode *text* in *encoding*, prefixing its BOM when required.

    ``UnicodeEncodeError`` is left uncaught so callers such as
    :meth:`~yate.editor_core.document.Document.save` can refuse the write
    before touching the file on disk.
    """
    codec = "utf-8" if encoding == "utf-8-sig" else encoding
    return bom_for(encoding) + text.encode(codec)


def analyze_eol(text: str) -> tuple[str, bool]:
    """Return ``(dominant_eol, mixed)`` for *text* as read from disk.

    Counts CRLF, lone LF and lone CR occurrences and returns the most
    frequent one; ties go to CRLF over the others and to LF over CR.  A
    text without any line ending counts as LF.  *mixed* is true when two
    or more ending kinds occur in the same text.
    """
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    if crlf > 0 and crlf >= lf and crlf >= cr:
        dominant = "\r\n"
    elif cr > lf:
        dominant = "\r"
    else:
        dominant = "\n"
    mixed = sum(1 for count in (crlf, lf, cr) if count > 0) >= 2
    return dominant, mixed


def line_endings(text: str) -> tuple[str, ...]:
    """Return the line ending terminating each line of *text*.

    Entries follow the LF-normalized line order (``text.replace("\\r\\n",
    "\\n").replace("\\r", "\\n").split("\\n")``): one entry per line, with
    the final entry empty when the text has no trailing newline.  The tuple
    lets :class:`~yate.editor_core.document.Document` reproduce an
    unmodified mixed-EOL file byte for byte without storing per-line EOLs in
    the text buffer.
    """
    endings: list[str] = []
    pos = 0
    while pos < len(text):
        if text.startswith("\r\n", pos):
            endings.append("\r\n")
            pos += 2
        elif text[pos] in ("\r", "\n"):
            endings.append(text[pos])
            pos += 1
        else:
            pos += 1
    endings.append("")
    return tuple(endings)
