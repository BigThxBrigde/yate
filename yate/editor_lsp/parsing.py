"""Wire-format to buffer-coordinate parsing for the LSP manager.

Pure functions converting LSP wire payloads (untyped JSON dicts with
UTF-16 code-unit columns) into buffer coordinates (code-point columns)
and the typed :class:`~yate.editor_lsp.client.Completion` /
:class:`~yate.editor_lsp.client.Diagnostic` records the editor consumes.
Split out of :mod:`yate.editor_lsp.manager` (big-module-split wave f):
the manager keeps the state orchestration, this module holds the parsing,
and neither imports anything above the ``editor_lsp`` leaf package.

The functions are package-private (consumed only by
:mod:`yate.editor_lsp.manager`, which re-exports the UTF-16 helpers);
they are listed in ``__all__`` so those imports read as deliberate
re-exports to pyright (wave-a private-registry precedent), not as
``reportPrivateUsage`` violations.
"""

from __future__ import annotations

import re
from typing import cast

from yate.editor_core.document import Document

from yate.editor_lsp.client import Completion, Diagnostic, DiagnosticSeverity
from yate.logs import tracing

#: Trace logger ("yate.editor_lsp.parsing"); WARNING surfaces on stderr via
#: lastResort when tracing is off, and is level-filtered by the trace file
#: handler when on.
log = tracing.get_logger(__name__)

#: Characters a MarkedString fence language tag may contain; a server
#: controlled tag with newlines or backticks could otherwise break out of
#: the code fence and inject arbitrary Markdown into the hover card.
_LANGUAGE_TAG_RE: re.Pattern[str] = re.compile(r"[A-Za-z0-9_+#.-]+")

__all__ = [
    "_from_utf16",
    "_parse_completion_item",
    "_parse_diagnostics",
    "_range_from",
    "_range_to_buffer_cols",
    "_to_utf16",
    "_unwrap_completion",
    "parse_hover_contents",
]


def _to_utf16(line: str, col: int) -> int:
    """Buffer column (code points) -> LSP UTF-16 code unit offset.

    The LSP spec measures ``character`` offsets in UTF-16 code units, so a
    non-BMP character (emoji, some CJK extension blocks) counts as two.
    ASCII-only lines -- the overwhelming majority -- are the fast path.
    """
    if line.isascii():
        return col
    return len(line[:col].encode("utf-16-le")) // 2


def _from_utf16(line: str, units: int) -> int:
    """LSP UTF-16 code unit offset -> buffer column (code points)."""
    if line.isascii():
        return units
    seen = 0
    for i, ch in enumerate(line):
        if seen >= units:
            return i
        seen += 2 if ord(ch) > 0xFFFF else 1
    return len(line)


def _hover_part(value: object) -> str:
    """Normalize a single ``Hover.contents`` element into display text.

    Strings pass through unchanged.  Dicts carry either a ``MarkedString``
    (a string ``language`` plus a string ``value`` -- a non-empty value is
    wrapped in a fenced code block so signatures render as code, and the
    fence tag is only used when the language is a plain safe token) or a
    ``MarkupContent`` (the string ``value`` is returned as-is).  Lists are
    normalized element-wise and non-empty parts are joined with a blank
    line.  Every other shape -- ``None``, numbers, booleans, unexpected
    objects, dicts without a string ``value`` -- collapses to ``""``.  The
    function never follows a dict's ``value`` back into nested structures,
    so recursion is bounded by the nesting depth of plain lists.
    """
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        payload = cast(dict[str, object], value)
        raw_value = payload.get("value")
        if not isinstance(raw_value, str):
            log.debug(
                "discarding hover part without string value: %r",
                cast(dict[str, object], value),
            )
            return ""
        if not raw_value.strip():
            # An empty MarkedString must not produce a bare code fence:
            # that would render as an empty box instead of "no hover".
            log.debug("discarding hover part with empty value")
            return ""
        language = payload.get("language")
        if (
            isinstance(language, str)
            and language
            and _LANGUAGE_TAG_RE.fullmatch(language)
        ):
            return f"```{language}\n{raw_value}\n```"
        return raw_value
    if isinstance(value, list):
        parts = [_hover_part(item) for item in cast(list[object], value)]
        return "\n\n".join(part for part in parts if part)
    log.debug("discarding malformed hover part: %r", value)
    return ""


def parse_hover_contents(raw: object) -> str:
    """Normalize an LSP Hover payload into Markdown text ("" when empty).

    *raw* is the untyped wire payload: either a full Hover dict (its
    ``contents`` field is used), a bare ``contents`` value, or ``None``.
    The result is a display string with empty and whitespace-only shapes
    collapsed to ``""``; the function is total and never raises.
    """
    contents: object = raw
    if isinstance(raw, dict):
        payload = cast(dict[str, object], raw)
        if "contents" in payload:
            contents = payload.get("contents")
    text = _hover_part(contents)
    return text if text.strip() else ""


def _unwrap_completion(
    raw: object,
) -> tuple[list[dict[str, object]], dict[str, object]]:
    if isinstance(raw, list):
        return (
            [cast(dict[str, object], x) for x in cast(list[object], raw)
             if isinstance(x, dict)],
            {},
        )
    if isinstance(raw, dict):
        payload = cast(dict[str, object], raw)
        raw_items = payload.get("items")
        raw_defaults = payload.get("itemDefaults")
        items = (
            [cast(dict[str, object], x) for x in cast(list[object], raw_items)
             if isinstance(x, dict)]
            if isinstance(raw_items, list) else []
        )
        defaults = (
            cast(dict[str, object], raw_defaults)
            if isinstance(raw_defaults, dict) else {}
        )
        return items, defaults
    return [], {}


def _range_from(
    value: object,
) -> tuple[int, int, int, int] | None:
    """Normalize Range | {insert,replace} into (r0,c0,r1,c1)."""
    if not isinstance(value, dict):
        return None
    candidate = cast(dict[str, object], value)
    target_raw = candidate.get("insert") if "insert" in candidate else candidate
    if not isinstance(target_raw, dict):
        return None
    target = cast(dict[str, object], target_raw)
    start_raw, end_raw = target.get("start"), target.get("end")
    if not isinstance(start_raw, dict) or not isinstance(end_raw, dict):
        return None
    start = cast(dict[str, object], start_raw)
    end = cast(dict[str, object], end_raw)
    # Wire positions arrive as JSON numbers (or numeric strings from
    # sloppy servers); int() coerces both, so the cast restates that.
    return (
        int(cast("int | str", start.get("line", 0))),
        int(cast("int | str", start.get("character", 0))),
        int(cast("int | str", end.get("line", 0))),
        int(cast("int | str", end.get("character", 0))),
    )


def _range_to_buffer_cols(
    rng: tuple[int, int, int, int], doc: Document
) -> tuple[int, int, int, int]:
    """Convert a server range's UTF-16 columns to buffer columns.

    Rows outside the document clamp to the nearest real line and columns
    clamp to the line length, so a stale or broken server range can never
    index past the buffer.
    """
    r0, c0, r1, c1 = rng
    lines = doc.buffer.lines
    last = len(lines) - 1
    r0 = max(0, min(r0, last))
    r1 = max(0, min(r1, last))
    line0 = lines[r0]
    line1 = lines[r1]
    col0 = min(max(0, _from_utf16(line0, c0)), len(line0))
    col1 = min(max(0, _from_utf16(line1, c1)), len(line1))
    return (r0, col0, r1, col1)


def _parse_completion_item(
    item: dict[str, object],
    defaults: dict[str, object],
    doc: Document,
    row: int,
    col: int,
    prefix_start_col: int,
) -> Completion | None:
    label_raw = item.get("label")
    if not isinstance(label_raw, str) or not label_raw:
        return None
    label = label_raw

    insert_text = label
    text_format = item.get("insertTextFormat")
    text_edit = item.get("textEdit")
    rng: tuple[int, int, int, int] | None = None

    if isinstance(text_edit, str):
        insert_text = text_edit
    elif isinstance(text_edit, dict) and "newText" in text_edit:
        edit = cast(dict[str, object], text_edit)
        insert_text = str(edit["newText"])
        rng = _range_from(edit.get("range"))
    else:
        raw_insert = item.get("insertText")
        if isinstance(raw_insert, str) and raw_insert:
            insert_text = raw_insert

    if rng is None:
        rng = _range_from(defaults.get("editRange"))
    if rng is not None:
        # Server columns are UTF-16 code units; the buffer counts code
        # points (ASCII lines, the fast path, are identical).
        rng = _range_to_buffer_cols(rng, doc)
    if rng is None:
        # No server range: replace the identifier prefix the UI computed.
        rng = (row, prefix_start_col, row, col)

    # Snippet items (format 2) use tab stops we don't support; fall back
    # to the plain label so accepting never inserts raw "$1" placeholders.
    if text_format == 2 and isinstance(text_edit, dict):
        insert_text = label
    elif text_format == 2 and not isinstance(item.get("insertText"), str):
        insert_text = label

    detail_raw = item.get("detail")
    kind_raw = item.get("kind")
    sort_raw = item.get("sortText")
    return Completion(
        label=label,
        insert_text=insert_text,
        detail=detail_raw if isinstance(detail_raw, str) else "",
        kind=kind_raw if isinstance(kind_raw, int) else 0,
        sort_text=sort_raw if isinstance(sort_raw, str) else "",
        range_start_row=rng[0],
        range_start_col=rng[1],
        range_end_row=rng[2],
        range_end_col=rng[3],
    )


def _parse_diagnostics(
    raw: object, lines: list[str] | None = None
) -> list[Diagnostic]:
    """Parse a publishDiagnostics payload, skipping malformed entries.

    Numeric coercion is defensive -- a single malformed notification
    must not kill the connection (the caller runs inside the read
    loop), so a non-integer coordinate degrades to 0 instead of
    crashing the session, warning once per batch (a broken server
    pushes diagnostics continuously; per-hit logs would flood the
    trace).  Server columns are UTF-16 code units; *lines* (the
    document's current lines) converts them to buffer columns.
    """

    warned = False

    def _coord(pos: dict[str, object], key: str) -> int:
        nonlocal warned
        value = pos.get(key, 0)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        if not warned:
            warned = True
            log.warning(
                "non-integer %r for %r from server; treating as 0", value, key
            )
        return 0

    if not isinstance(raw, list):
        log.warning("malformed diagnostics payload (%s); ignored", type(raw).__name__)
        return []

    result: list[Diagnostic] = []
    for entry_raw in cast(list[object], raw):
        if not isinstance(entry_raw, dict):
            continue
        entry = cast(dict[str, object], entry_raw)
        rng_raw = entry.get("range")
        if not isinstance(rng_raw, dict):
            continue
        rng = cast(dict[str, object], rng_raw)
        start: dict[str, object] = {}
        end: dict[str, object] = {}
        start_raw, end_raw = rng.get("start"), rng.get("end")
        if isinstance(start_raw, dict):
            start = cast(dict[str, object], start_raw)
        if isinstance(end_raw, dict):
            end = cast(dict[str, object], end_raw)
        if not start or not end:
            continue
        message = entry.get("message", "")
        source = entry.get("source", "")
        severity = entry.get("severity")
        start_row = max(0, _coord(start, "line"))
        end_row = max(0, _coord(end, "line"))
        if lines is not None:
            # A stale server range can point past the document; clamp rows
            # onto the nearest real line like _range_to_buffer_cols does.
            # An empty document clamps to row 0 and keeps the empty-line
            # fallback below.
            last = len(lines) - 1
            start_row = max(0, min(start_row, last))
            end_row = max(0, min(end_row, last))
        line0 = (
            lines[start_row]
            if lines is not None and start_row < len(lines)
            else ""
        )
        line1 = (
            lines[end_row]
            if lines is not None and end_row < len(lines)
            else ""
        )
        start_col = max(0, _from_utf16(line0, _coord(start, "character")))
        end_col = max(0, _from_utf16(line1, _coord(end, "character")))
        if lines is not None:
            # Columns clamp to their line's code-point length (the ASCII
            # fast path in _from_utf16 passes units through unclamped).
            start_col = min(start_col, len(line0))
            end_col = min(end_col, len(line1))
        result.append(Diagnostic(
            start_row=start_row,
            start_col=start_col,
            end_row=end_row,
            end_col=end_col,
            severity=int(severity) if isinstance(severity, int)
            else DiagnosticSeverity.ERROR,
            message=message if isinstance(message, str) else "",
            source=source if isinstance(source, str) else "",
        ))
    result.sort(key=lambda d: (d.start_row, d.start_col))
    return result
