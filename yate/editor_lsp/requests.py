"""textDocument request orchestration for the LSP manager.

Split out of :mod:`yate.editor_lsp.manager` (arch-audit plan-i, IL3XKW M4;
same precedent as :mod:`yate.editor_lsp.document_sync`): this module owns
the wire round-trips and payload post-processing of the ``textDocument/*``
requests -- completion, hover and the navigation methods -- while the
manager keeps every state gate (ready-client lookup, ``_shutting_down``,
per-uri change timers / locks, the pending-didChange flush and the
"no ready server" early exits) and delegates here once a client is in
hand.  The error / empty-value semantics of each branch are the manager's
pre-split ones, moved verbatim.

No I/O ownership and no Textual imports: ``editor_lsp`` is an L0 leaf
package.  Everything the orchestration needs is injected by
:mod:`yate.editor_lsp.manager` as plain arguments (client, document,
canonical uri, open-document table); no protocol types, no callback
registries, no class hierarchy.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from yate.editor_core.document import Document

from yate.editor_lsp import navigation, parsing
from yate.editor_lsp.client import Completion, Diagnostic, LspClient, LspError
from yate.editor_lsp.document_sync import OpenDocState
from yate.editor_lsp.navigation import (
    LspCodeAction,
    LspFeatureUnavailable,
    LspLocation,
    LspSignature,
    LspSymbol,
    WorkspaceEdit,
    parse_code_actions,
    parse_locations,
    parse_signature_help,
    parse_symbols,
    parse_workspace_edit,
    request as navigation_request,
)
from yate.editor_lsp.parsing import _from_utf16, _to_utf16
from yate.logs import tracing

#: Trace logger ("yate.editor_lsp.requests"); silent unless yate_trace is on.
log = tracing.get_logger(__name__)

#: ``unwrap(raw)`` -- the completion-payload unwrap seam, injected by
#: :meth:`yate.editor_lsp.manager.LspManager.request_completion` so the
#: test-pinned ``LspManager._unwrap_completion`` override stays observable
#: through the delegation.
type UnwrapFn = Callable[[object], tuple[list[dict[str, object]], dict[str, object]]]


# ------------------------------------------------------------------ completion


async def request_completion(
    client: LspClient,
    doc: Document,
    uri: str,
    row: int,
    col: int,
    prefix_start_col: int,
    trigger_kind: int,
    trigger_character: str | None,
    unwrap: UnwrapFn,
) -> list[Completion]:
    """Fetch completions at the cursor; empty list when unavailable.

    The manager has already resolved a client and flushed the pending
    debounced didChange; this is the round-trip and the payload decoding.
    *unwrap* is the manager's test-pinned seam (see :data:`UnwrapFn`).
    """
    context: dict[str, object] = {"triggerKind": trigger_kind}
    if trigger_character is not None:
        context["triggerCharacter"] = trigger_character
    cursor_line = (
        doc.buffer.lines[row] if row < doc.buffer.line_count else ""
    )
    params: dict[str, object] = {
        "textDocument": {"uri": uri},
        "position": {"line": row, "character": _to_utf16(cursor_line, col)},
        "context": context,
    }
    try:
        request_id, future = await client.start_request(
            "textDocument/completion", params
        )
        try:
            raw = await future
        finally:
            # Mirror ``LspClient.request``: drop the pending entry once
            # the future settles (success, error or cancellation) so the
            # response payload does not stay referenced until teardown.
            client.settle_request(request_id)
    except asyncio.CancelledError:
        # Cancellation is control flow, not "no completions": the
        # awaiting caller (Task.cancel / wait_for) must observe it.
        raise
    except (LspError, OSError) as exc:
        log.debug("completion request failed: %s", exc)
        return []
    # A malformed server response must not kill the completion worker:
    # it runs with exit_on_error=False, so an exception here would be
    # swallowed silently.  Degrade to "no completions" instead, like a
    # failed request does above.
    try:
        items, item_defaults = unwrap(raw)
        completions: list[Completion] = []
        for item in items:
            parsed = parsing._parse_completion_item(
                item, item_defaults, doc, row, col, prefix_start_col
            )
            if parsed is not None:
                completions.append(parsed)
        completions.sort(key=lambda c: (c.sort_text or c.label.lower(), c.label))
    except Exception:  # noqa: BLE001 - rationale in the comment above
        log.exception("failed to parse completion response for %s", uri)
        return []
    return completions


# ----------------------------------------------------------------------- hover


async def request_hover(
    client: LspClient,
    doc: Document,
    uri: str,
    row: int,
    col: int,
    timeout_s: float,
) -> str:
    """Fetch normalized hover Markdown; "" when unavailable or empty.

    The manager only reaches this with a READY client that has *doc*
    open, so the lookup itself never starts a server, never sends
    didOpen and never flushes a debounced didChange.  Failures --
    request error, timeout, malformed payload -- degrade to ``""``
    without surfacing to the UI; :class:`asyncio.CancelledError` is
    re-raised as control flow.  *timeout_s* is the manager's
    ``HOVER_TIMEOUT_S`` (mandatory because :meth:`LspClient.start_request`
    futures have no built-in timeout; a hung server must degrade to
    "no hover" instead of stalling the popup).
    """
    cursor_line = (
        doc.buffer.lines[row] if row < doc.buffer.line_count else ""
    )
    params: dict[str, object] = {
        "textDocument": {"uri": uri},
        "position": {"line": row, "character": _to_utf16(cursor_line, col)},
    }
    try:
        request_id, future = await client.start_request(
            "textDocument/hover", params
        )
        try:
            raw = await asyncio.wait_for(future, timeout_s)
        finally:
            # Mirror ``request_completion``: drop the pending entry once
            # the future settles (success, error, timeout or
            # cancellation) so the payload does not stay referenced.
            client.settle_request(request_id)
    except asyncio.CancelledError:
        # Cancellation is control flow, not "no hover": the awaiting
        # caller must observe it.
        raise
    except (LspError, OSError, TimeoutError):
        log.debug("hover request failed for %s", uri)
        return ""
    # A hostile server payload must not reach the UI worker: degrade to
    # "no hover" like a failed request does above.
    try:
        return parsing.parse_hover_contents(raw)
    except Exception:  # noqa: BLE001 - rationale in the comment above
        log.debug("failed to parse hover response for %s", uri)
        return ""


# ------------------------------------------------------------- navigation core


def _position_params(
    doc: Document, uri: str, row: int, col: int
) -> dict[str, object]:
    """LSP ``textDocument``/``position`` params for *doc*.

    Columns are converted to UTF-16 code units via the shared
    ``_to_utf16`` helper, like every other outgoing request.
    """
    cursor_line = (
        doc.buffer.lines[row] if row < doc.buffer.line_count else ""
    )
    return {
        "textDocument": {"uri": uri},
        "position": {"line": row, "character": _to_utf16(cursor_line, col)},
    }


async def _send(
    client: LspClient, feature: str, method: str, params: dict[str, object]
) -> object:
    """Capability gate + bounded navigation round-trip.

    The manager has already produced a READY client; this raises
    :class:`LspFeatureUnavailable` (``reason="unsupported"``) when the
    server's capabilities do not declare *feature*; request failures
    propagate as :class:`navigation.LspFeatureFailed`.
    """
    if not navigation.supports_feature(client.server_capabilities, feature):
        raise LspFeatureUnavailable(feature)
    return await navigation_request(client, method, params)


def _clamp_range(
    doc: Document, rng: tuple[int, int, int, int]
) -> tuple[int, int, int, int]:
    """Clamp a server UTF-16 range onto the buffer (rows and columns).

    Rows outside the document clamp to the nearest real line and
    columns clamp to the line length, mirroring
    ``parsing._range_to_buffer_cols`` without needing a Document
    subclass seam.
    """
    r0, c0, r1, c1 = rng
    lines = doc.buffer.lines
    last = len(lines) - 1
    r0 = max(0, min(r0, last))
    r1 = max(0, min(r1, last))
    line0 = lines[r0]
    line1 = lines[r1]
    return (
        r0,
        min(max(0, _from_utf16(line0, c0)), len(line0)),
        r1,
        min(max(0, _from_utf16(line1, c1)), len(line1)),
    )


def _clamp_range_for(
    open_docs: dict[str, OpenDocState], uri: str, rng: tuple[int, int, int, int]
) -> tuple[int, int, int, int]:
    """Clamp a UTF-16 range onto the document *uri* belongs to (M4 m2).

    The clamp target is ``open_docs[uri].doc`` -- the document the server
    is actually editing -- never the requesting (source) document:
    a location in another file must not be clamped against the
    source buffer's bounds.  URIs that are not open pass through
    with only the 0-floor applied (no source document is available
    to translate or bound the UTF-16 columns).
    """
    state = open_docs.get(uri)
    if state is None:
        r0, c0, r1, c1 = rng
        return (max(0, r0), max(0, c0), max(0, r1), max(0, c1))
    return _clamp_range(state.doc, rng)


def _location_rows(
    open_docs: dict[str, OpenDocState], raw: object
) -> list[LspLocation]:
    """Convert parsed server locations into buffer-row LspLocations."""
    locations: list[LspLocation] = []
    for loc in parse_locations(raw):
        r0, c0, r1, c1 = _clamp_range_for(
            open_docs, loc.uri, (loc.row, loc.col, loc.end_row, loc.end_col)
        )
        locations.append(LspLocation(
            uri=loc.uri, row=r0, col=c0, end_row=r1, end_col=c1,
        ))
    return locations


async def request_definition(
    client: LspClient,
    open_docs: dict[str, OpenDocState],
    doc: Document,
    uri: str,
    row: int,
    col: int,
) -> list[LspLocation]:
    """Jump targets of textDocument/definition at the cursor."""
    raw = await _send(
        client, "definitionProvider", "textDocument/definition",
        _position_params(doc, uri, row, col),
    )
    return _location_rows(open_docs, raw)


async def request_references(
    client: LspClient,
    open_docs: dict[str, OpenDocState],
    doc: Document,
    uri: str,
    row: int,
    col: int,
) -> list[LspLocation]:
    """Jump targets of textDocument/references (declarations included)."""
    position_params = _position_params(doc, uri, row, col)
    params: dict[str, object] = {
        "textDocument": {"uri": uri},
        "position": position_params["position"],
        "context": {"includeDeclaration": True},
    }
    raw = await _send(
        client, "referencesProvider", "textDocument/references", params
    )
    return _location_rows(open_docs, raw)


async def request_document_symbols(
    client: LspClient,
    open_docs: dict[str, OpenDocState],
    uri: str,
) -> list[LspSymbol]:
    """Flattened document outline of the document *uri* names."""
    raw = await _send(
        client, "documentSymbolProvider", "textDocument/documentSymbol",
        {"textDocument": {"uri": uri}},
    )
    result: list[LspSymbol] = []
    for sym in parse_symbols(raw):
        # Hierarchical DocumentSymbol entries belong to the requested
        # document (LSP spec) and carry no ``location``, so the parser
        # leaves their uri empty -- default them here or every outline
        # row would be unjumpable (uri_to_path("") -> Path("")).
        sym_uri = sym.uri if sym.uri else uri
        r0, c0, r1, c1 = _clamp_range_for(
            open_docs, sym_uri, (sym.row, sym.col, sym.end_row, sym.end_col)
        )
        result.append(LspSymbol(
            name=sym.name,
            kind=sym.kind,
            detail=sym.detail,
            uri=sym_uri,
            row=r0,
            col=c0,
            end_row=r1,
            end_col=c1,
            depth=sym.depth,
        ))
    return result


async def request_rename(
    client: LspClient,
    open_docs: dict[str, OpenDocState],
    doc: Document,
    uri: str,
    row: int,
    col: int,
    new_name: str,
) -> WorkspaceEdit:
    """WorkspaceEdit of a rename to *new_name* at the cursor."""
    position_params = _position_params(doc, uri, row, col)
    params: dict[str, object] = {
        "textDocument": {"uri": uri},
        "position": position_params["position"],
        "newName": new_name,
    }
    raw = await _send(client, "renameProvider", "textDocument/rename", params)
    edit = parse_workspace_edit(raw)
    if edit.unsupported:
        return edit
    # Convert UTF-16 columns to buffer columns for this document's
    # ranges (the same document the cursor sits in).
    changes: dict[str, tuple[navigation.LspTextEdit, ...]] = {}
    for edit_uri, edits in edit.changes.items():
        converted: list[navigation.LspTextEdit] = []
        for text_edit in edits:
            r0, c0, r1, c1 = _clamp_range_for(open_docs, edit_uri, (
                text_edit.start_row, text_edit.start_col,
                text_edit.end_row, text_edit.end_col,
            ))
            converted.append(navigation.LspTextEdit(
                start_row=r0, start_col=c0, end_row=r1, end_col=c1,
                text=text_edit.text,
            ))
        changes[edit_uri] = tuple(converted)
    return WorkspaceEdit(changes=changes, unsupported=False)


def _utf16_diag(doc: Document, d: Diagnostic) -> dict[str, object]:
    """One stored diagnostic re-encoded into UTF-16 wire coordinates."""
    line_start = (
        doc.buffer.lines[d.start_row]
        if d.start_row < doc.buffer.line_count else ""
    )
    line_end = (
        doc.buffer.lines[d.end_row]
        if d.end_row < doc.buffer.line_count else ""
    )
    return {
        "range": {
            "start": {
                "line": d.start_row,
                "character": _to_utf16(line_start, d.start_col),
            },
            "end": {
                "line": d.end_row,
                "character": _to_utf16(line_end, d.end_col),
            },
        },
        "severity": d.severity,
        "message": d.message,
        "source": d.source,
    }


async def request_code_actions(
    client: LspClient,
    doc: Document,
    uri: str,
    row: int,
    col: int,
    diagnostics: list[Diagnostic],
) -> list[LspCodeAction]:
    """Quickfix / refactor / source actions for the cursor's diagnostic."""
    position_params = _position_params(doc, uri, row, col)
    params: dict[str, object] = {
        "textDocument": {"uri": uri},
        "range": {
            "start": position_params["position"],
            "end": position_params["position"],
        },
        "context": {
            "diagnostics": [_utf16_diag(doc, d) for d in diagnostics],
            "only": ["quickfix", "refactor", "source"],
        },
    }
    raw = await _send(
        client, "codeActionProvider", "textDocument/codeAction", params
    )
    return parse_code_actions(raw)


async def request_signature_help(
    client: LspClient,
    doc: Document,
    uri: str,
    row: int,
    col: int,
) -> LspSignature | None:
    """Signature help card at the cursor (``None`` when unavailable)."""
    raw = await _send(
        client, "signatureHelpProvider", "textDocument/signatureHelp",
        _position_params(doc, uri, row, col),
    )
    return parse_signature_help(raw)
