"""UI-side LSP glue: keeps the servers in sync with the documents.

Extracted from :mod:`yate.editor` (review 20260926 #5).  The worker
dispatch (didClose / didOpen), the repaint-on-manager-event callback, the
diagnostic echo on the message line and the ``:diagnostics`` quickfix
publication are one flow that only needs the collaborators given to
:class:`LspSync` -- no editor state beyond them.  Like
:class:`~yate.flows.completion_flows.CompletionFlows` this module is
constructed by the editor and never imports upward.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path

from yate.editor_components.commandline import PromptBar
from yate.editor_components.panes import PaneManager
from yate.editor_components.statusbar import StatusBar
from yate.editor_core import Document
from yate.editor_lsp.manager import LspManager
from yate.flows import MessageFn, SetQuickFixFn, SpawnFn, StateQuery
from yate.services.events import DiagnosticsUpdated, EditorEvent, EventHub
from yate.session import EditorSession, QuickFixEntry

#: LSP severity code -> quickfix severity label (the ``:diagnostics``
#: entries' ``severity`` field; unknown codes fall back to ``"unknown"``).
_SEVERITY_LABELS: dict[int, str] = {1: "error", 2: "warning", 3: "info", 4: "hint"}


class LspSync:
    """Drives the LSP manager from editor events and reports diagnostics."""

    def __init__(
        self,
        spawn: SpawnFn,
        lsp: LspManager,
        session: EditorSession,
        panes: PaneManager,
        status_bar: StatusBar,
        prompt: PromptBar,
        events: EventHub,
        message: MessageFn,
        mounted: StateQuery,
        *,
        set_quickfix: SetQuickFixFn,
    ) -> None:
        # Bound ``App.run_worker``: the background-work verb injected by the
        # editor (this module never holds the App handle itself).
        self._spawn = spawn
        self.lsp = lsp
        self.session = session
        self.panes = panes
        self.status_bar = status_bar
        self.prompt = prompt
        self._events = events
        self._message = message
        self._mounted = mounted
        # Quickfix publisher (quickfix-nav wave d): receives
        # (provider, entries, label) batches for the ``diagnostics`` slice.
        self._set_quickfix = set_quickfix

    def documents_closed(self, closed: list[Document]) -> None:
        """Session hook: tell the servers the documents were closed.

        Hand the worker the *bound coroutine function*, never the coroutine:
        an eagerly built coroutine lives outside the worker's lifecycle, so a
        worker that never starts (quit cancels the "lsp-sync" group) drops
        the didClose and leaks "coroutine was never awaited".
        """
        for doc in closed:
            self._spawn(
                partial(self.lsp.on_document_closed, doc),
                group="lsp-sync", exclusive=False, exit_on_error=False,
            )

    def doc_shown_later(self) -> None:
        """Open the active document on its server once a server is registered."""
        doc = self.session.doc
        if not self.lsp.supports(doc) or self.lsp.is_open(doc):
            return
        self._spawn(
            partial(self.lsp.on_document_shown, doc),
            group="lsp-sync", exclusive=False, exit_on_error=False,
        )

    def on_event(self, event: str, doc: Document | None = None) -> None:
        """Manager callback (event loop thread): repaint after LSP updates.

        *doc* is the document the published diagnostics belong to (any open
        document -- a background pane's file gets publishes too); ``None``
        for the ``"state"`` event and for a publish about an unknown uri.
        """
        if not self._mounted():
            return
        for view in self.panes.all_views():
            view.refresh()
        self.status_bar.refresh_status()
        if event == "diagnostics" and doc is not None:
            self.update_echo()
            self._events.emit(EditorEvent.DIAGNOSTICS_UPDATED, DiagnosticsUpdated(doc))

    def update_echo(self) -> None:
        """Show the diagnostic under the cursor on the message line."""
        prompt = self.prompt
        if prompt.active_mode is not None:
            return
        buf = self.session.buffer
        diag = self.lsp.diagnostic_at(self.session.doc, buf.row, buf.col)
        if diag is not None:
            glyph = "✖" if diag.is_error else ("▲" if diag.is_warning else "●")
            source = f"{diag.source}: " if diag.source else ""
            prompt.write(
                f"{glyph} {source}{diag.message}",
                kind="error" if diag.is_error else "warn",
                owner="lsp",
            )
        elif prompt.owner == "lsp":
            prompt.idle()

    def show_diagnostics(self) -> None:
        """``:diagnostics`` -- publish the active document's LSP diagnostics.

        The diagnostics become ``diagnostics`` quickfix entries (row/col,
        severity label, ``[source]`` detail); the empty case publishes an
        explicit empty set plus the ``no diagnostics`` message.  The old
        ``OutputScreen`` overlay path is gone (quickfix-nav wave d).
        """
        doc = self.session.doc
        diags = self.lsp.diagnostics_for(doc)
        if not diags:
            self._message("no diagnostics", "ok")
            self._set_quickfix("diagnostics", [], "no diagnostics")
            return
        # loop invariant: one fallback path for the whole batch, not one
        # Path() per entry
        doc_path = doc.path if doc.path is not None else Path(doc.name)
        entries = [
            QuickFixEntry(
                provider="diagnostics",
                path=doc_path,
                row=d.start_row,
                col=d.start_col,
                label=d.message,
                detail=f"[{d.source}]" if d.source else "",
                severity=_SEVERITY_LABELS.get(d.severity, "unknown"),
            )
            for d in diags
        ]
        # counts_for would copy and rescan the table again; diags is it.
        errors = sum(1 for d in diags if d.is_error)
        warnings = sum(1 for d in diags if d.is_warning)
        title = f"diagnostics — {errors} error(s), {warnings} warning(s)"
        self._set_quickfix("diagnostics", entries, title)
