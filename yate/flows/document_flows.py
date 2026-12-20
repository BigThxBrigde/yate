"""Document lifecycle flows: open, save, close and tab cycling.

Extracted from :mod:`yate.editor`.  Everything that turns a path into an
active document (startup target, ``:e``, splits, the explorer, the
extension API), keeps it on disk (``:w`` / ``:saveas``) and moves between
tab documents (``:bn`` / ``:bp`` / ``:bd``) lives here.  Like
:class:`~yate.flows.prompt_flows.PromptFlows` the module is constructed by the
editor and never imports upward: collaborators are concrete objects, and
editor-owned state (mount flag, sidebar visibility, message buffering) is
reached through injected callables.

The pane stack is assembled *after* the startup document opens (the first
pane leaf seeds from it), so the pane verbs (show / active / rebind) and
:class:`~yate.flows.completion_flows.CompletionFlows` arrive in a second phase via
:meth:`attach_pane_stack` -- verb injection per arch-audit plan-h: no
L2 widget type crosses this module's boundary.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from yate.flows import MessageFn, SpawnFn, StateQuery
from yate.flows.completion_flows import CompletionFlows
from yate.editor_core import Document
from yate.editor_lsp.manager import LspManager
from yate.logs import tracing
from yate.services.events import (
    DocumentActivated,
    DocumentOpened,
    DocumentSaved,
    EditorEvent,
    EventHub,
)
from yate.services.workspace import Workspace
from yate.session import EditorSession, Leaf

log = tracing.get_logger(__name__)

#: Prompt-activation verb ``activate_prompt(mode, initial, placeholder,
#: on_submit)`` -- exactly the arguments the two prompt seams of this module
#: pass to ``PromptBar.activate`` (arch-audit plan-h verb injection; the
#: remaining keyword parameters have no call site here).
type ActivatePromptFn = Callable[[str, str, str, Callable[[str], None]], None]

#: Bind *doc* into the pane leaf (file open / tab cycle / new buffer).
type ShowDocFn = Callable[[Leaf, Document], None]

#: The currently active pane leaf.
type ActiveLeafFn = Callable[[], Leaf]

#: Rebind every leaf showing the closed document to the fallback (``:bd``).
type DocumentClosedFn = Callable[[Document, Document], None]


@dataclass(frozen=True)
class ExplorerUi:
    """The two explorer verbs this flow drives (no L2 handle).

    Bundled because the flat replacement parameters would push the
    constructor past the M1 budget (guard
    ``test_flow_constructors_within_param_budget``); the editor factory
    injects the ``ExplorerTree`` bound methods (arch-audit plan-h).
    """

    refresh: Callable[[], None]
    focus: Callable[[], None]


def _probe_is_dir(path: Path) -> bool:
    """Directory probe that degrades ``OSError`` to ``False``.

    A racing delete or an unreadable ACL must read as "not a directory"
    (falling through to the file branch or the warning), never surface as
    a crash from a keystroke handler.
    """
    try:
        return path.is_dir()
    except OSError:
        return False


class DocumentFlows:
    """Owns the open / save / close / cycle lifecycle of documents."""

    #: Bound only in :meth:`attach_pane_stack` (the pane tree seeds its
    #: first leaf from the startup document, so neither collaborator can
    #: exist at construction time); every use happens post-mount.
    show_doc: ShowDocFn
    active_leaf: ActiveLeafFn
    document_closed: DocumentClosedFn
    completion: CompletionFlows

    def __init__(
        self,
        spawn: SpawnFn,
        session: EditorSession,
        workspace: Workspace,
        lsp: LspManager,
        explorer: ExplorerUi,
        activate_prompt: ActivatePromptFn,
        events: EventHub,
        message: MessageFn,
        report: MessageFn,
        refresh_ui: Callable[[], None],
        mounted: StateQuery,
        reveal_explorer: Callable[[], None],
        startup_readonly: bool,
        open_hex_view: Callable[[Path], None] | None = None,
    ) -> None:
        self._spawn = spawn
        self.session = session
        self.workspace = workspace
        self.lsp = lsp
        self._explorer = explorer
        self._activate_prompt = activate_prompt
        self._events = events
        self._message = message
        self._report = report
        self._refresh_ui = refresh_ui
        self._mounted = mounted
        self._reveal_explorer = reveal_explorer
        self.startup_readonly = startup_readonly
        #: Overlay-flow hex opener; ``None`` until :meth:`bind_hex_opener`
        #: (the overlays are built after this module -- see the module
        #: docstring's construction-order note).
        self._open_hex_view: Callable[[Path], None] | None = open_hex_view
        #: Binary startup target seen before the opener was bound; flushed
        #: post-mount via :meth:`take_pending_hex` (Editor.on_mount tail).
        self._pending_hex_path: Path | None = None

    def bind_hex_opener(self, opener: Callable[[Path], None]) -> None:
        """Bind the overlay-flow hex opener (overlays are built later)."""
        self._open_hex_view = opener

    def take_pending_hex(self) -> Path | None:
        """Return and clear the deferred binary startup target (post-mount)."""
        pending = self._pending_hex_path
        self._pending_hex_path = None
        return pending

    def attach_pane_stack(
        self,
        show_doc: ShowDocFn,
        active_leaf: ActiveLeafFn,
        document_closed: DocumentClosedFn,
        completion: CompletionFlows,
    ) -> None:
        """Bind the collaborators built with the pane stack.

        The pane tree seeds its first leaf from the startup document, so it
        cannot exist when this module is constructed (see the module
        docstring); every use of either collaborator happens post-mount,
        which is always after the editor finished assembling.  The pane
        handle arrives as verbs, never as the widget manager itself
        (arch-audit plan-h).
        """
        self.show_doc = show_doc
        self.active_leaf = active_leaf
        self.document_closed = document_closed
        self.completion = completion

    # ================================================================ target

    def resolve_input_path(self, path: Path) -> Path:
        """Normalize a user-typed path before it reaches the open flows.

        ``~`` is expanded (Windows shells pass it through literally) and a
        relative path resolves against the workspace root -- the same base
        the path-completion candidates use -- not the process cwd (yate
        never chdirs, so the two differ whenever yate was launched from
        another directory).  Absolute paths pass through unchanged; with no
        workspace root a relative path keeps its cwd-relative meaning (the
        startup target, which *defines* the root).
        """
        expanded = Path(path).expanduser()
        if not expanded.is_absolute() and self.workspace.root is not None:
            return self.workspace.root / expanded
        return expanded

    def open_target(self, path: Path) -> str:
        """Open the startup target and return ``"dir"`` or ``"file"``."""
        if not path.exists():
            # treat as a not-yet-created file
            self.workspace.set_root(path.parent)
            self._open_document(path)
            return "file"
        kind = self.workspace.open_target(path)
        if kind == "file":
            self._open_document(path)
        return kind

    def _apply_session_readonly(self, doc: Document | None) -> None:
        """Apply the ``--readonly`` session flag to a freshly opened document.

        Called from the document-open paths so every file opened during the
        session (``:e``, splits, the explorer, ...) starts read-only, not
        just the startup argument.  A no-op without the flag, for a failed
        open (binary files), and for already-open documents being re-activated
        (a user who unlocked one keeps it unlocked).
        """
        if doc is not None and self.startup_readonly:
            doc.buffer.read_only = True
            doc.read_only_pinned = True
            log.info("opened read-only: %s", doc.path)

    # =============================================================== documents

    def activate_doc(self, doc: Document, target_leaf: Leaf | None = None) -> None:
        """Show *doc* in a pane leaf (default: the active one)."""
        if not self._mounted():
            self.session.activate(doc)
            self._events.emit(
                EditorEvent.DOCUMENT_ACTIVATED, DocumentActivated(doc)
            )
            return
        leaf = target_leaf if target_leaf is not None else self.active_leaf()
        self.show_doc(leaf, doc)
        self._events.emit(EditorEvent.DOCUMENT_ACTIVATED, DocumentActivated(doc))
        self._after_activate()

    def _after_activate(self) -> None:
        """Shared tail of every document switch (tab click, ``:bn``, reveal).

        The previous document's search matches are (row, start, end) spans of
        *its* buffer: keeping them would paint stale highlights on the new
        document and send ``n`` to out-of-range coordinates; the completion
        popup belongs to the old prompt context; and without the UI refresh
        the switch never repaints -- the tab-click regression showed the
        model switching while the frame kept the old document.
        """
        self.session.reset_search()
        self.completion.close()
        self._refresh_ui()

    def _open_document(
        self, path: Path, *, target_leaf: Leaf | None = None
    ) -> Document | None:
        """Open/reuse *path*; ``None`` when it is not a text file."""
        reused = self.session.is_open(path) is not None
        try:
            doc = self.session.open(path)
        except OSError as exc:
            self._report(f"cannot open {path.name}: {exc}", "warn")
            log.warning("open failed: %s (%s)", path, exc)
            return None
        if doc is None:
            if self._open_hex_view is not None:
                self._open_hex_view(path)
            else:
                # Overlays not yet built (startup target): defer to the
                # post-mount flush (Editor.on_mount tail).
                self._pending_hex_path = path
            log.info("open skipped (binary): %s", path)
            return None
        if not reused:
            self._apply_session_readonly(doc)
            # lifecycle order: the document is *opened* first, then it
            # becomes the *active* one (see _open_document_async sibling).
            self._events.emit(EditorEvent.DOCUMENT_OPENED, DocumentOpened(doc))
        self.activate_doc(doc, target_leaf)
        log.info("opened: %s", path)
        return doc

    def open_for_restore(self, path: Path) -> Document | None:
        """Open *path* for session restore without user-facing side effects.

        Reuses the :meth:`_open_document` open lifecycle (readonly flag,
        ``DOCUMENT_OPENED`` emission for LSP didOpen) but skips the message
        line, the explorer refresh and -- crucially -- the activation event,
        so the restored tab order never rewrites the persisted MRU order.
        Returns ``None`` when the path is gone, unreadable or binary.
        """
        reused = self.session.is_open(path) is not None
        try:
            doc = self.session.open(path)
        except OSError as exc:
            log.warning("restore open failed: %s (%s)", path, exc)
            return None
        if doc is None:
            log.info("restore skipped (binary): %s", path)
            return None
        if not reused:
            self._apply_session_readonly(doc)
            self._events.emit(EditorEvent.DOCUMENT_OPENED, DocumentOpened(doc))
        return doc

    async def _open_document_async(
        self, path: Path, *, target_leaf: Leaf | None = None
    ) -> Document | None:
        """Like :meth:`_open_document`, but the disk read runs off the loop."""
        reused = self.session.is_open(path) is not None
        try:
            doc = await self.session.open_async(path)
        except OSError as exc:
            self._report(f"cannot open {path.name}: {exc}", "warn")
            log.warning("open failed (async): %s (%s)", path, exc)
            return None
        if doc is None:
            if self._open_hex_view is not None:
                self._open_hex_view(path)
            else:
                # Overlays not yet built (startup target): defer to the
                # post-mount flush (Editor.on_mount tail).
                self._pending_hex_path = path
            return None
        if not reused:
            self._apply_session_readonly(doc)
            # lifecycle order: opened first, then active (mirrors the
            # _open_document sibling above).
            self._events.emit(EditorEvent.DOCUMENT_OPENED, DocumentOpened(doc))
        self.activate_doc(doc, target_leaf)
        log.info("opened (async): %s", path)
        return doc

    def open_document(self, path: Path) -> Document | None:
        """Open/reuse *path* in the active pane (explorer create flow)."""
        return self._open_document(path)

    def _after_open(self) -> None:
        """Shared post-open bookkeeping (tree, search, popup, message).

        The tail of both :meth:`open_path` and :meth:`open_path_async` --
        any future open side effect belongs here so the two entry points
        cannot drift apart.
        """
        self._explorer.refresh()
        self.session.reset_search()
        self.completion.close()
        self._message(f"opened {self.session.doc.name}", "info")
        self._refresh_ui()

    def open_path(self, path: Path) -> None:
        """Open a file or switch the workspace to a directory (sync)."""
        path = self.resolve_input_path(path)
        if _probe_is_dir(path):
            log.info("opened folder: %s", path)
            # OSError past the probe surfaces to the caller (fail loudly)
            # instead of masquerading below as a failed file open
            self.workspace.set_root(path)
            self._explorer.refresh()
            self._reveal_explorer()
            # focus the tree so keyboard nav works immediately
            self._explorer.focus()
            self._message(f"opened folder {path}", "info")
            return
        if self._open_document(path) is None:
            return
        self._after_open()

    def open_directory(self, path: Path) -> None:
        """``:cd``: switch the workspace root to *path* (directories only).

        A thin gate in front of :meth:`open_path`'s directory branch: a
        non-directory (a file, a missing path, an unprobeable entry) is
        reported and leaves the root untouched -- unlike ``:e``, which
        would fall through to a file open.  A bare drive reference
        (``D:``) is normalized to that drive's root (``D:\\``): pathlib
        would otherwise resolve it to the drive's *current* directory,
        not the root the completion candidates point at.
        """
        # A bare drive reference (``C:``) must be normalized *before*
        # resolution: joining it onto the workspace root is a no-op when
        # the root sits on the same drive (pathlib keeps the root as-is),
        # and ``Path("C:").anchor`` is ``"C:"`` (anchor is drive+root and
        # the root is empty), so the root is built explicitly.
        if path.drive and not path.root:
            path = Path(path.drive + "/")
        resolved = self.resolve_input_path(path)
        if not _probe_is_dir(resolved):
            self._report(f"not a directory: {resolved}", "warn")
            return
        self.open_path(resolved)

    async def open_path_async(self, path: Path) -> bool:
        """Open a file without blocking the UI; ``False`` when it failed.

        Directory opens stay sync (the tree only lists the bounded root
        level) and report success.  The boolean result lets the split flow
        roll a failed open back (see
        :meth:`~yate.flows.window_flows.WindowFlows._split_pane_worker`).
        """
        path = self.resolve_input_path(path)
        if _probe_is_dir(path):
            self.open_path(path)
            return True
        if await self._open_document_async(path) is None:
            return False
        self._after_open()
        return True

    def open_path_later(self, path: Path) -> None:
        """Schedule a non-blocking file open from a synchronous handler."""
        self._spawn(
            partial(self.open_path_async, path),
            group="open", exclusive=True, exit_on_error=False,
        )

    def new_buffer(self, show: bool = True) -> None:
        """``:enew`` / new tab: append an empty buffer and make it active.

        ``show=False`` is for internal replacements (the startup seed, the
        fallback after closing the last tab): they must not dismiss the
        welcome page or print a message.
        """
        doc = self.session.new_buffer()
        if self._mounted():
            self.show_doc(self.active_leaf(), doc)
        self.session.reset_search()
        self.completion.close()
        if show:
            # A user-requested buffer (:enew / new tab) dismisses the
            # one-time welcome page for the rest of the session. Internal
            # replacements (startup seed, close-last-tab fallback) pass
            # show=False and leave the flag untouched.
            self.session.welcome_visible = False
            self._message("new buffer", "info")
        self._refresh_ui()

    def show_welcome(self) -> None:
        """``:welcome``: show the welcome page, switching buffers if needed.

        The page renders on an empty unnamed buffer only; with a file (or
        edited buffer) active the bare flag enable would print the message
        and change nothing on screen, so land on a fresh empty buffer first
        (``show=False``: the internal replacement must not dismiss the page
        or print the ``:enew`` message -- the explicit enable below owns
        both).
        """
        doc = self.session.doc
        buf = doc.buffer
        eligible = (
            doc.path is None
            and not doc.modified
            and buf.line_count == 1
            and buf.lines[0] == ""
        )
        if not eligible:
            self.new_buffer(show=False)
        self.session.welcome_visible = True
        self._refresh_ui()
        self._message("welcome page enabled", "info")

    def close_tab(self) -> None:
        """``:bd``: close the active tab (LSP didClose is reported)."""
        if not self.session.docs:
            return
        closed, fallback = self.session.close_active()
        log.info("closing tab: %s", closed.path)
        if self._mounted():
            # Every pane showing the closed document rebinds to the fallback;
            # other panes keep their documents and independent view states.
            self.document_closed(closed, fallback)
        self.session.reset_search()
        self.completion.close()
        self._message("closed tab", "info")
        self._refresh_ui()

    def cycle_tab(self, delta: int) -> None:
        """``:bn`` / ``:bp``: activate the next/previous tab.

        With a single tab this is a silent no-op: cycling cannot move
        anywhere, so repeating the command must not spam the message
        line.
        """
        if len(self.session.docs) <= 1:
            return
        self.session.cycle(delta)
        if self._mounted():
            self.show_doc(self.active_leaf(), self.session.doc)
        # The previous tab's matches are (row, start, end) spans of *its*
        # buffer: keeping them would paint stale highlights on the new
        # document and send ``n`` to out-of-range coordinates.
        self._after_activate()

    def save_document(self) -> None:
        """``:w``: write the active document to disk."""
        doc = self.session.doc
        if doc.chunked is not None:
            # Distinct from the read-only notice below: ``:saveas`` (which
            # that message points at) refuses chunked documents too, so a
            # chunked buffer must be pointed at ``:fullload`` instead.
            self._message(
                "chunked document is read-only: run :fullload first", "warn"
            )
            return
        if doc.buffer.read_only:
            self._message(
                "cannot save a read-only buffer; use :saveas to write elsewhere",
                "warn",
            )
            return
        if doc.path is None:
            log.info("save: unnamed buffer, prompting for a path")
            self.prompt_save_as()
            return
        try:
            doc.save()
            self._explorer.refresh()
            self._spawn(
                partial(self.lsp.notify_saved, doc),
                group="lsp-sync", exclusive=False, exit_on_error=False,
            )
            self._message(f"saved {doc.path}", "ok")
            self._events.emit(EditorEvent.DOCUMENT_SAVED, DocumentSaved(doc))
            log.info("saved: %s", doc.path)
        except (OSError, UnicodeError) as exc:
            self._message(f"save failed: {exc}", "error")
            log.warning("save failed: %s: %s", doc.path, exc)
        self._refresh_ui()

    def prompt_save_as(self) -> None:
        """Prompt for the path of an unnamed buffer."""
        current = str(self.session.doc.path) if self.session.doc.path else ""
        self._activate_prompt("save", current, "", self._submit_save_as)

    def save_as(self, path: str | None = None) -> None:
        """``:saveas``: persist the buffer to *path* (prompt without one).

        The sanctioned escape hatch for a read-only buffer: writing to an
        explicitly chosen path lifts the flag (vim ``:sav`` semantics) while
        the original file stays untouched.
        """
        if path is not None and path.strip():
            self._submit_save_as(path)
            return
        self.prompt_save_as()

    def _submit_save_as(self, text: str) -> None:
        """Persist the buffer under *text* (the ``:saveas`` submit path).

        A locked buffer is lifted for the write (vim ``:sav`` semantics) and
        the lift survives a successful save; any failure -- caught
        (``OSError`` / ``UnicodeError``) or not -- restores the lock in the
        ``finally`` below, so the buffer never stays silently writable.
        On a successful write the LSP manager is asked to rebind the
        document, which sends didOpen for the newly acquired URI (and
        didClose for a replaced one).
        """
        text = text.strip()
        if not text:
            self._message("save cancelled", "info")
            return
        doc = self.session.doc
        previous_path = doc.path
        if doc.chunked is not None:
            # A chunked document is a read-only viewport over partially
            # loaded content: writing it out would persist placeholder rows
            # for every not-yet-loaded chunk.  The sanctioned path is
            # ``:fullload`` first, then ``:saveas``.
            self._message(
                "chunked document is read-only: run :fullload first", "warn"
            )
            return
        buf = doc.buffer
        locked = buf.read_only
        if locked:
            # ``:saveas`` is deliberate persistence: lift the flag so the
            # L0 ``Document.save`` guard lets the write through (vim ``:sav``
            # clears 'readonly' too).  Restored on any failure (finally).
            buf.read_only = False
        path = self.resolve_input_path(Path(text))
        saved = False
        try:
            doc.save(path)
            # ``saved`` flips right after the write (review 2026-10-02 #43.1):
            # once the file is on disk the lift survives, even if the
            # workspace/explorer bookkeeping below were to raise.
            saved = True
            if locked:
                # vim ``:sav`` clears 'readonly': the lift survives, so the
                # intent bit must follow it -- otherwise a later :fullload
                # would re-lock a document the user deliberately unlocked.
                doc.read_only_pinned = False
            self.workspace.set_root(path.parent)
            self._explorer.refresh()
            self._message(f"saved {path}", "ok")
            self._events.emit(
                EditorEvent.DOCUMENT_SAVED, DocumentSaved(self.session.doc)
            )
            self._spawn(
                partial(self.lsp.on_document_retargeted, doc, previous_path),
                group="lsp-sync", exclusive=False, exit_on_error=False,
            )
        except (OSError, UnicodeError) as exc:
            self._message(f"save failed: {exc}", "error")
        finally:
            if locked and not saved:
                buf.read_only = True
        self._refresh_ui()

    # ============================================================== prompts

    def prompt_open(self) -> None:
        """``:e`` (no argument): ask for a path."""
        self._activate_prompt(
            "open", "", "path to a file or directory", self._submit_open
        )

    def _submit_open(self, text: str) -> None:
        text = text.strip()
        if text:
            self.open_path_later(Path(text))
