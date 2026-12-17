"""The running editor: session, services, widgets and the operations on them.

:class:`Editor` is the layer everything below the application talks to:

* it owns the document session, the workspace, the language servers, the
  keymaps and the two registries (actions / commands);
* it builds the widget tree (returned by :meth:`Editor.compose`) and keeps
  the references the operations need;
* it implements the editor-level operations -- open / save / close, panes,
  prompts, key dispatch, shell, themes, overlays, completion, extensions.

Widgets and the built-in tables only ever call these operations; the
``YateApp`` shell mounts the widgets and forwards app-level events, and is
the only module behind ``cli.py``.  No host protocol is involved: every
collaborator is a concrete object or a plain callable.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from functools import partial
from pathlib import Path
from typing import cast

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.events import Key, MouseEvent
from textual.screen import Screen
from textual.timer import Timer

from yate import __version__
from yate.editor_compose import (
    _build_file_watch_flows as _build_file_watch_flows,
    _build_git_flows as _build_git_flows,
    _build_key_ui as _build_key_ui,
    _build_macro_flows as _build_macro_flows,
    _build_models as _build_models,
    _build_pane_stack as _build_pane_stack,
    _build_session_flows as _build_session_flows,
    _build_widgets as _build_widgets,
    _open_startup_target as _open_startup_target,
)
from yate.editor_dispatch import (
    _cancel_mouse_state as _cancel_mouse_state,
    _execute_action as _execute_action,
    _handle_key as _handle_key,
    _handle_raw_key as _handle_raw_key,
    _insert_char as _insert_char,
    _on_view_mouse as _on_view_mouse,
    _readonly_notice as _readonly_notice,
)
from yate.config import YateConfig
from yate.editor_core import Document
from yate.editor_lsp.manager import LspManager
from yate.editor_syntax import (
    format_filetype_candidates,
    language_name,
    resolve_filetype,
)
from yate.editor_components import theme
from yate.editor_components.canvas_screen import CanvasScreen
from yate.editor_components.chrome import Breadcrumbs, SidebarHead, TabBar
from yate.editor_components.commandline import PromptBar
from yate.editor_components.completion import CompletionPopup
from yate.editor_components.explorer import ExplorerTree
from yate.editor_components.hover_popup import HoverPopup
from yate.editor_components.panes import PaneHost, PaneManager
from yate.editor_components.quickfix_panel import QuickFixPanel
from yate.editor_components.statusbar import StatusBar, mode_chip
from yate.editor_components.terminal import TerminalPanel
from yate.editor_components.view import EditorView
from yate.editor_components.welcome import WelcomeData
from yate.editor_components.whichkey import EditorColumn, WhichKeyPanel
from yate.flows.chunked_flows import ChunkedFlows
from yate.flows.completion_flows import CompletionFlows
from yate.flows.document_flows import DocumentFlows
from yate.flows.extension_flows import ExtensionFlows
from yate.flows.file_manager_flows import FileManagerFlows
from yate.flows.file_watch_flows import FileWatchFlows
from yate.flows.git_flows import GitFlows
from yate.flows.hover_flows import HoverFlows
from yate.flows.lsp_navigation_flows import LspNavigationFlows
from yate.flows.lsp_sync import LspSync
from yate.flows.macro_flows import MacroFlows
from yate.flows.mouse_flows import MouseFlows
from yate.flows.navigation_flows import NavigationFlows
from yate.flows.overlay_flows import OverlayFlows
from yate.flows.prompt_flows import PromptFlows
from yate.flows.quickfix_flows import QuickFixFlows
from yate.flows.session_flows import SessionFlows
from yate.flows.shell_flows import ShellFlows
from yate.flows.whichkey_flows import WhichKeyFlows
from yate.flows.window_flows import WindowFlows
from yate.keymaps.base import KeyUi
from yate.keymaps.registry import KeymapSet
from yate.logs import tracing
from yate.registries import ActionRegistry, CommandRegistry
from yate.services.events import (
    DocumentClosed,
    EditorEvent,
    EventHub,
    KeymapChanged,
    ThemeChanged,
)
from yate.services.extensions import ExtensionAPI, ExtensionContext, ExtensionLoader
from yate.services.workspace import Workspace
from yate.session import EditorSession, QuickFixList

#: Trace logger ("yate.editor"); silent unless yate_trace is on.
log = tracing.get_logger(__name__)


class Editor:
    """The running editor: models, widgets and the operations that tie them."""

    # Attributes assembled by the module-level _build_* factories above;
    # declared here because pyright strict cannot infer instance attributes
    # assigned outside the class methods.
    session: EditorSession
    workspace: Workspace
    lsp: LspManager
    keymaps: KeymapSet
    actions: ActionRegistry
    commands: CommandRegistry
    events: EventHub
    extension_api: ExtensionAPI
    extension_loader: ExtensionLoader
    key_ui: KeyUi
    prompt_bar: PromptBar
    tabbar: TabBar
    breadcrumbs: Breadcrumbs
    completion_popup: CompletionPopup
    hover_popup: HoverPopup
    terminal_panel: TerminalPanel
    quickfix_panel: QuickFixPanel
    quickfix: QuickFixList
    explorer_tree: ExplorerTree
    status_bar: StatusBar
    which_key_panel: WhichKeyPanel
    whichkey: WhichKeyFlows
    sidebar: Vertical
    sidebar_head: SidebarHead
    editor_col: EditorColumn
    explorer_visible: bool
    panes: PaneManager
    pane_host: PaneHost
    lsp_sync: LspSync
    overlays: OverlayFlows
    shell: ShellFlows
    completion: CompletionFlows
    prompt_flows: PromptFlows
    document_flows: DocumentFlows
    file_manager_flows: FileManagerFlows
    window_flows: WindowFlows
    extension_flows: ExtensionFlows
    hover: HoverFlows
    lsp_navigation: LspNavigationFlows
    mouse_flows: MouseFlows
    chunked_flows: ChunkedFlows
    macro_flows: MacroFlows
    navigation_flows: NavigationFlows
    quickfix_flows: QuickFixFlows
    git_flows: GitFlows
    file_watch_flows: FileWatchFlows
    session_flows: SessionFlows

    def __init__(
        self,
        app: App[None],
        config: YateConfig,
        *,
        target: str | Path | None = None,
        keymap: str | None = None,
        readonly: bool = False,
        ext_files: list[str | Path] | None = None,
        ext_dirs: list[str | Path] | None = None,
        restore_session: bool = True,
    ) -> None:
        self.app = app
        self.config = config
        # Issue goal 2: an explicit startup target or CLI mode (--diff/--hex/
        # --file-manager) wins over the default-slot auto-restore; the shell
        # decides (it owns the CLI modes) and the mount hook just obeys.
        self.restore_session_on_mount = restore_session
        self.ext_files = [Path(p) for p in (ext_files or [])]
        self.ext_dirs = [Path(p) for p in (ext_dirs or [])]
        self._mounted = False
        # Pending flag for refresh_ui_soon (coalesced refresh scheduling).
        self._refresh_pending = False
        # Interval timer for the git poll (armed in on_mount, stopped first in
        # the on_unmount teardown chain); ``None`` while unmounted.
        self._git_timer: Timer | None = None
        # Interval timer for the file-watch poll (armed in on_mount, stopped
        # right after the git timer in the on_unmount teardown chain).
        self._file_watch_timer: Timer | None = None
        # ``--readonly``: only the *file* argument opens read-only (dirs normal).
        self.startup_readonly = readonly
        self._ext_messages: list[str] = [
            f"yaterc: {err}" for err in self.config.errors
        ]
        # Assembly order: chunked_flows is built with the models (the session's
        # on_opened attach hook fires for the startup document in
        # _open_startup_target); whichkey needs keymaps / window_flows /
        # which_key_panel ready; the window chord observer is bound right after
        # WhichKeyFlows exists (see _build_pane_stack).  The file manager flows
        # are built with the pane stack (overlays precedent); their fullscreen
        # exit verb is bound by the app shell on mount (bind_file_manager_exit).
        # Hover flows: built after panes, before mouse_flows (which receives
        # their on_mouse_move callback, plan h).
        # LSP navigation flows: built with the pane stack, right after
        # navigation_flows (shared overlay push verb + hover popup).
        # Macro flows: built after the models (it reads session.macro) and
        # before the widgets (StatusBar takes the recording label callback);
        # key_ui actions reach it later through the editor attribute.
        # Navigation flows: built in _build_pane_stack, right after overlays
        # (it needs the shared push verb and the document flows' activate).
        # Quickfix flows: built in _build_pane_stack after navigation_flows;
        # they share the QuickFixList created with the widgets (the panel
        # is built first, its callbacks resolve the flow lazily).
        # Git flows: built right after the models (they subscribe the
        # DOCUMENT_SAVED / DOCUMENT_ACTIVATED events and read the workspace
        # root through a provider); the repaint callbacks dereference the
        # widgets lazily, they only fire once mounted.
        # Session flows: built inside _build_pane_stack, right after panes /
        # document_flows / pane_host are ready (attach_pane_stack tail); they
        # own the default-slot save/restore and the MRU orchestration, and
        # subscribe DOCUMENT_ACTIVATED themselves.
        # File-watch flows: built right after the git flows (same L3 shape);
        # the poll timer arms in on_mount and stops first in on_unmount.
        _build_models(self, keymap)
        _build_git_flows(self)
        _build_file_watch_flows(self)
        _build_macro_flows(self)
        _build_widgets(self)
        _open_startup_target(self, target)
        _build_pane_stack(self)
        _build_key_ui(self)

    # ================================================================ wiring

    def bind_file_manager_exit(self, exit_app: Callable[[], None]) -> None:
        """Forward the app-exit verb to the file manager flows (L4 on_mount)."""
        self.file_manager_flows.bind_exit(exit_app)

    def extension_context(self) -> ExtensionContext:
        """Build the :class:`ExtensionContext` handed to extensions."""
        # ``theme.set_theme`` returns the new Theme, but the context wants a
        # plain switch (Callable[[str], None]): adapt here, since pyright
        # strict rejects a value-returning lambda in a None slot.
        def _set_theme(name: str) -> None:
            theme.set_theme(name)

        return ExtensionContext(
            session=self.session,
            workspace=self.workspace,
            lsp=self.lsp,
            keymaps=self.keymaps,
            actions=self.actions,
            commands=self.commands,
            message=self.message,
            # document_flows is built with the widgets (after this factory
            # runs); resolve it on first call like the shell callback above
            run_shell=lambda command, show_output=True: self.shell.run(
                command, show_output
            ),
            open_path=lambda path: self.document_flows.open_path_later(path),
            save=lambda: self.document_flows.save_document(),
            run_action=lambda name: self.key_ui.execute_action(name),
            set_theme=_set_theme,
            active_theme_name=lambda: theme.active().name,
            open_canvas=self._open_canvas,
        )

    def _open_canvas(
        self,
        cols: int,
        rows: int,
        on_key: Callable[[str], None],
        on_tick: Callable[[], None],
        on_close: Callable[[], None],
    ) -> tuple[
        Callable[[str, Mapping[str, str]], None],
        Callable[[str], None],
        Callable[[], None],
    ]:
        """Push the extension canvas screen and hand back its controls.

        Returns the raw ``(draw, set_status, close)`` callback triple; the
        UI bridge wraps it into the extension-facing handle, so this method
        never names a type from the extension machinery (R14: the editor
        imports the facade only).  The screen (L2) owns rendering, the tick
        clock and key consumption.  The close callback rides the push
        callback, so both a self ``dismiss()`` and an external pop reach
        *on_close*.  The thunks flip a local ``closed`` flag first: a tick
        that races the dismissal then finds a dead handle instead of a dead
        widget.
        """
        closed = False

        def mark_closed() -> None:
            nonlocal closed
            if closed:
                return
            closed = True
            on_close()

        screen = CanvasScreen(cols, rows, on_key, on_tick, mark_closed)
        self.app.push_screen(screen, callback=lambda _result: mark_closed())

        def draw(grid: str, palette: Mapping[str, str]) -> None:
            if not closed:
                screen.draw(grid, palette)

        def set_status(text: str) -> None:
            if not closed:
                screen.set_status(text)

        def close() -> None:
            if not closed:
                # mark_closed flips the flag synchronously and fires on_close
                # once, so a script closing its own canvas cannot race a
                # pending tick against an already-popped screen.
                mark_closed()
                screen.dismiss()

        return draw, set_status, close

    def documents_closed(self, docs: list[Document]) -> None:
        """Session hook for closed documents: emit, then notify the servers.

        The DOCUMENT_CLOSED event fires before the LSP didClose dispatch --
        listeners observe a consistent "just left the session" state either
        way, and the LSP call is only deferred to a worker.
        """
        self.events.emit(EditorEvent.DOCUMENT_CLOSED, DocumentClosed(tuple(docs)))
        self.lsp_sync.documents_closed(docs)

    def make_view(self, leaf_id: int) -> EditorView:
        """Build the :class:`EditorView` widget for one pane leaf."""
        return EditorView(
            leaf_id,
            panes=self.panes,
            session=self.session,
            lsp=self.lsp,
            keymaps=self.keymaps,
            handle_key=self.handle_key,
            handle_mouse=partial(self._on_view_mouse, leaf_id),
            ensure_row=partial(self._ensure_chunked_row, leaf_id),
            wrap_enabled=lambda: self.config.wrap,
            git_marks=self.git_flows.line_marks_read_only,
            welcome_data=self._welcome_data,
        )

    def _welcome_data(self) -> WelcomeData:
        """Snapshot the welcome-page data: named slots + MRU order.

        Called by every visible welcome view at most 1 Hz (the view
        throttles the probe); the directory walk lives in
        ``SessionFlows.list_sessions`` and stays off the render hot path.
        """
        return WelcomeData(
            sessions=tuple(self.session_flows.list_sessions()),
            files=self.session.recent.items(),
        )

    def _ensure_chunked_row(self, leaf_id: int, row: int) -> None:
        """Route a rendered row of leaf *leaf_id* to the chunked flows.

        Installed as every view's ``ensure_row`` callback; a no-op unless
        the leaf's document is a chunked one (the O(1) document check keeps
        the per-row render cost flat for plain documents).
        """
        leaf = self.panes.leaf_for(leaf_id)
        if leaf is None:
            return
        doc = leaf.doc
        if doc.chunked is not None:
            self.chunked_flows.ensure_row(doc, row)

    def compose(self) -> ComposeResult:
        """The widget tree the application mounts."""
        with Horizontal(id="body"):
            with self.sidebar:
                yield self.sidebar_head
                yield self.explorer_tree
            with self.editor_col:
                yield self.tabbar
                yield self.breadcrumbs
                yield self.pane_host
                # The which-key panel is absolutely positioned inside #editor-col
                # (see resources/which-key.tcss): yielding it here keeps it on the
                # layer above pane_host while #bottom (statusbar / prompt) no longer
                # competes for vertical space -- the bug fix for "always shows VIM".
                yield self.which_key_panel
        # One docked container: the quickfix panel and the terminal sit
        # directly above status/prompt.
        with Vertical(id="bottom-dock"):
            yield self.quickfix_panel
            yield self.terminal_panel
            with Vertical(id="bottom"):
                yield self.status_bar
                yield self.prompt_bar

    async def on_mount(self) -> None:
        """Load services, mount the popup and apply the initial state."""
        self._mounted = True
        self.terminal_panel.styles.height = self.config.terminal_height
        self.terminal_panel.display = False
        # The quickfix dock starts hidden (no results yet; providers open it).
        self.quickfix_panel.display = False
        # buffer the loader warnings BEFORE registering the servers, so a
        # registration failure cannot lose them (baseline on_mount ordering)
        self._ext_messages.extend(self.extension_flows.load_extensions())
        self.extension_flows.register_configured_servers()
        await self.editor_col.mount(self.completion_popup)
        await self.editor_col.mount(self.hover_popup)
        self.explorer_tree.refresh_tree()
        self.sync_explorer_visibility()
        # Session restore runs before the chunked-scan loop below so restored
        # chunked documents start their scans with the rest (issue IL0UVG).
        # Skipped restores still load the MRU list, so the exit-time save
        # never loses persisted entries behind an explicit startup target.
        restored = False
        if self.restore_session_on_mount:
            restored = self.session_flows.restore_last_session()
        else:
            self.session_flows.load_recent()
        await self._reconcile_restored_session(restored)
        view = self.panes.active_view
        if view is not None:
            view.focus()

        # Chunked documents opened before mount (the startup target) start their
        # background scan workers here; post-mount opens spawn from ChunkedFlows.
        for opened in self.session.docs:
            if opened.chunked is not None:
                self.chunked_flows.start_scan(opened)

        if self._ext_messages:
            self.prompt_bar.write("; ".join(self._ext_messages), kind="warn")
        elif self.keymaps.name == "vim":
            self.prompt_bar.idle("-- NORMAL --  (F1 help, : commands)")
        else:
            self.prompt_bar.idle(
                f"yate {__version__} — F1 help, Ctrl+P quick open, "
                "Alt+Shift+P command palette"
            )
        if self.config.git_enable:
            # Git polling follows the IdleTracker shape (app.py:214): the
            # interval is the spawn-rate ceiling; poll() self-guards.
            self._git_timer = self.app.set_interval(
                float(self.config.git_poll_interval), self.git_flows.poll
            )
        if self.config.file_watch:
            # File-watch polling follows the same IdleTracker shape as the
            # git poll: the interval is the detection-latency ceiling;
            # poll() self-guards.
            self._file_watch_timer = self.app.set_interval(
                float(self.config.file_watch_interval),
                self.file_watch_flows.poll,
            )
        self.refresh_ui()
        # A binary startup target opened before the overlays existed defers to
        # here (take_pending_hex); call_after_refresh lets the base screen
        # finish its layout pass before the modal push (like the --diff handoff).
        pending_hex = self.document_flows.take_pending_hex()
        if pending_hex is not None:
            self.app.call_after_refresh(self.overlays.open_hex_view, pending_hex)

    async def _reconcile_restored_session(self, restored: bool) -> None:
        """Rebuild the pane widgets after a session restore swapped the tree.

        ``False`` (nothing restored, or the seed session was kept) is a
        no-op: the compose()-built tree is already live.  Otherwise the
        sequence mirrors :meth:`~yate.editor_components.panes.PaneManager.split_active`:
        reconcile rebuilds the widget subtree from the model tree,
        ``apply_doc`` lands the active leaf's cursor/scroll, and the
        pane-focus sync repaints the chrome around the restored active tab.
        """
        if not restored:
            return
        await self.pane_host.reconcile(self.panes.active)
        self.panes.apply_doc(self.panes.active)
        self.after_pane_focus()

    async def on_unmount(self) -> None:
        """Tear the extension hooks, terminal and LSP services down in order."""
        # Flip the mounted flag before anything tears down: every
        # ``self._mounted()`` gate (git repaint, shell output echo,
        # completion popup refresh) must go inert for the rest of the
        # teardown, and no flow may treat the editor as live again.
        self._mounted = False
        # Git polling goes first: stop the interval timer before the event
        # hooks are unsubscribed, so a racing tick cannot spawn onto the
        # teardown path (in-flight workers die with the App lifecycle).
        if self._git_timer is not None:
            self._git_timer.stop()
            self._git_timer = None
        self.git_flows.close()
        # File-watch polling goes next: same "stop the timer before any
        # further teardown" reasoning as the git timer above.
        if self._file_watch_timer is not None:
            self._file_watch_timer.stop()
            self._file_watch_timer = None
        self.file_watch_flows.close()
        # Session save runs while the editor state is still intact (before
        # the extension/terminal/LSP teardown): pure model reads plus one
        # atomic write, and it never raises.  The MRU event hook is
        # unsubscribed right after, so no listener outlives the editor.
        self.session_flows.save_default_session()
        self.session_flows.close()
        # Each teardown is isolated: a failing terminal/LSP shutdown must not
        # leave the other background service (and its threads) untouched.
        # Extension hooks run first (sync, while editor state is still intact);
        # they release resources the extension owns (spawned subprocesses,
        # timers). teardown_all isolates per extension, but even a broken
        # loader state must not block the terminal/LSP cleanup below.
        try:
            self.extension_loader.teardown_all()
        except Exception:  # noqa: BLE001 - teardown must reach terminal/LSP
            log.exception("extension teardown failed")
        try:
            await self.terminal_panel.view.shutdown()
        except Exception:  # noqa: BLE001 - teardown must reach the LSP manager
            log.exception("terminal panel shutdown failed")
        try:
            await self.lsp.shutdown_all()
        except Exception:  # noqa: BLE001 - last teardown step, nothing to defer to
            log.exception("LSP shutdown failed")

    @property
    def mounted(self) -> bool:
        """True once the widgets exist and the editor is on screen."""
        return self._mounted

    def has_modal_screen(self) -> bool:
        """True while an overlay screen (help, palette, output, ...) owns input."""
        return len(self.app.screen_stack) > 1

    def explorer_focused(self) -> bool:
        """True while the explorer tree widget holds the focus."""
        return self.app.focused is self.explorer_tree

    def current_screen(self) -> Screen[None]:
        """The screen currently on top of the shell's screen stack."""
        # Every screen yate pushes is a ModalScreen[None]; App.screen is
        # declared Screen[object] upstream, so the narrower type is asserted
        # here at that third-party boundary (cast over ignore).
        return cast(Screen[None], self.app.screen)

    def report(self, text: str, kind: str = "info") -> None:
        """Report *text* on the message line (buffered before the first mount).

        The buffered variant handed to :class:`~yate.flows.document_flows.DocumentFlows`
        so pre-mount warnings (binary files, ...) surface on first mount.
        """
        if self.mounted:
            self.message(text, kind)
        else:
            self._ext_messages.append(text)

    def message(self, text: str, kind: str = "info") -> None:
        """Write *text* on the message line and refresh the status chip.

        Dropped before the first mount (nothing is composed yet); callers that
        must not lose a pre-mount message go through :meth:`report`, which
        buffers them.
        """
        if not self.mounted:
            return
        self.prompt_bar.write(text, kind=kind)
        self.status_bar.refresh_status()

    def refresh_ui(self) -> None:
        """Repaint the editor: views, status bar, chrome and LSP state."""
        if not self.mounted:
            return
        self._refresh_views()
        self._refresh_chrome()
        self._refresh_lsp()

    def refresh_ui_soon(self) -> None:
        """Coalesce a :meth:`refresh_ui` onto the next refresh cycle.

        High-frequency producers (mouse drag moves fire hundreds of
        MouseMove per second) schedule through here instead of repainting
        synchronously: a pending schedule short-circuits, so a burst of N
        moves costs at most one full repaint per frame.  The flag clears
        when the scheduled callback runs, re-arming for the next burst.
        """
        if self._refresh_pending or not self.mounted:
            return
        self._refresh_pending = True
        self.app.call_after_refresh(self._flush_refresh_soon)

    def _flush_refresh_soon(self) -> None:
        """Scheduled :meth:`refresh_ui_soon` callback: clear, then repaint."""
        self._refresh_pending = False
        self.refresh_ui()

    def _refresh_views(self) -> None:
        """Repaint the active pane always, stale inactive panes on demand.

        The active view is unconditionally repainted (cursor movement and
        rendering state are not versioned).  Inactive panes only repaint
        when :attr:`EditorView.content_stale` holds -- their document
        binding changed (rebind / close) or the buffer's ``content_version``
        moved -- so multi-pane sessions skip repainting panes whose content
        did not change.  Explicit paths (LSP events, highlight worker,
        mouse flows, theme broadcast) do not go through this gate.
        """
        active = self.panes.active_view
        if active is not None:
            active.content_changed()
        for view in self.panes.all_views():
            if view is not active and view.content_stale:
                view.content_changed()

    def _refresh_chrome(self) -> None:
        """Refresh the chrome widgets: status bar, tab bar, breadcrumbs, which-key."""
        self.status_bar.refresh_status()
        self.tabbar.refresh_tabs()
        self.breadcrumbs.refresh_crumbs()
        self.whichkey.refresh()

    def _refresh_lsp(self) -> None:
        """Push debounced edits and update the LSP echo."""
        self.lsp_sync.doc_shown_later()
        self.lsp.notify_edit(self.session.doc)
        self.lsp_sync.update_echo()

    # ============================================================== key routing

    def handle_key(self, event: Key) -> bool:
        """Dispatch one key event; returns True when consumed."""
        return _handle_key(self, event)

    def handle_raw_key(self, raw: str) -> bool:
        """Dispatch one raw key to the active keymap."""
        return _handle_raw_key(self, raw)

    def _on_view_mouse(self, leaf_id: int, event: MouseEvent) -> bool:
        """Dispatch one mouse event for the view of leaf_id."""
        return _on_view_mouse(self, leaf_id, event)

    def cancel_mouse_state(self) -> None:
        """Drop every in-flight mouse interaction."""
        _cancel_mouse_state(self)

    def execute_action(self, name: str) -> bool:
        """Run a registered action by name; ``False`` when it is unknown."""
        return _execute_action(self, name)

    def show_quickfix(self) -> None:
        """Reveal the docked quickfix panel (display switch only, R13)."""
        self.quickfix_panel.display = True

    def hide_quickfix(self) -> None:
        """Hide the docked quickfix panel (display switch only, R13)."""
        self.quickfix_panel.display = False

    def readonly_notice(self) -> None:
        """User feedback for an edit refused on a read-only buffer."""
        _readonly_notice(self)

    def reveal_match(self, path: Path, row: int, col: int) -> bool:
        """Open *path* if needed and put the cursor on a project-search hit.

        The find & replace screen has already scheduled the async open
        worker (``open_path_later``) for *path* before calling this, so a
        deferred cursor write would race the worker and its ``apply_doc``
        would restore the pane's saved view state over the reveal.  A
        synchronous open here lands the document on screen first; the
        reveal result (cursor + scroll) is then written back into the
        leaf's view state, so that same worker ``apply_doc`` -- its
        ``is_open`` short-circuits -- restores exactly the revealed
        position instead of clobbering it.

        Returns ``True`` on success; ``False`` when the target is neither
        already open nor an existing path -- no buffer is created for a
        nonexistent file.
        """
        doc = self.session.is_open(path)
        if doc is None:
            if not path.is_file():
                return False
            self.document_flows.open_path(path)
            doc = self.session.is_open(path)
        if doc is None:
            return False
        if doc is not self.session.doc:
            self.document_flows.activate_doc(doc)
        buf = doc.buffer
        buf.anchor = None
        # the hit row comes from a disk scan; an open buffer with unsaved
        # line deletions may have fewer lines by now -- clamp before the
        # subscript, set_cursor's own clamp would come too late
        row = min(row, len(buf.lines) - 1)
        buf.set_cursor((row, min(col, len(buf.lines[row]))))
        view = self.panes.active_view
        if view is not None:
            view.reveal_cursor()
            state = self.panes.active.state_for(doc)
            state.cursor = buf.cursor
            state.anchor = None
            state.scroll_col = view.scroll_col
            state.scroll_row = view.scroll_offset.y
        self.refresh_ui()
        return True

    def insert_char(self, ch: str) -> None:
        """Insert one character at the cursor."""
        _insert_char(self, ch)

    # ================================================================== focus

    def focus_explorer(self) -> None:
        """Reveal and focus the explorer (``esc``/``ctrl+shift+e``)."""
        if self.workspace.root is None:
            self.message("no folder is open — use :e <path>", kind="warn")
            return
        if not self.explorer_visible:
            self.toggle_explorer()
        self.explorer_tree.focus()
        self.message(
            "explorer: j/k move, l open, h fold, a new file, "
            "A new folder, r rename, d delete, esc back"
        )

    def focus_editor(self) -> None:
        """Focus the active pane."""
        view = self.panes.active_view
        if view is not None:
            view.focus()

    def after_pane_focus(self) -> None:
        """Editor-level sync after the active pane changed."""
        self.completion.close()
        self.refresh_ui()

    # =============================================================== prompts

    def cancel_prompt(self) -> None:
        """Prompt cancelled (esc): drop the pending sweep, clear highlights."""
        self.prompt_flows.cancel_live_search()
        if self.session.search.query:
            self.session.search.update("", self.session.buffer)

    def command_prompt(self) -> None:
        """Open the ex command line (``:``)."""
        self.prompt_bar.activate(
            "command",
            placeholder="type a command, :help for list",
            on_submit=self.run_command,
        )

    def page(self, direction: int, half: bool = False) -> None:
        """Scroll the active view by (half) a page."""
        view = self.panes.active_view
        if view is None:
            return
        rows = view.page_delta(half) * direction
        buf = self.session.buffer
        target = max(0, min(buf.row + rows, buf.line_count - 1))
        buf.cursor = (target, min(buf.col, len(buf.lines[target])))

    # ================================================================ keymap

    def select_keymap(self, name: str) -> None:
        """Switch the active key map by name (``vsc`` / ``vim``)."""
        if not self.keymaps.select(name):
            self.message(f"unknown keymap: {name} (vsc|vim)", kind="error")
            return
        self.message(f"keymap: {self.keymaps.active.label}", kind="ok")
        self.events.emit(EditorEvent.KEYMAP_CHANGED, KeymapChanged(name))
        self.refresh_ui()

    def toggle_keymap(self) -> None:
        """Flip between the vsc and vim key maps."""
        self.select_keymap(self.keymaps.toggle())

    def mode_label(self) -> tuple[str, str]:
        """``(label, background color)`` for the status bar mode chip.

        Delegated to the status bar's pure helper so the widget and the
        smoke scripts share a single implementation.
        """
        return mode_chip(self.prompt_bar, self.keymaps, self.session.buffer)

    # ================================================================= theme

    def theme_label(self) -> str:
        """Current theme as ``label (name)`` for the ``:theme`` message."""
        current = theme.active()
        return f"{current.label} ({current.name})"

    def theme_names(self) -> list[str]:
        """Every registered theme name (``:theme`` listing)."""
        return list(theme.available())

    def set_theme(self, name: str) -> None:
        """Switch the active color theme (``mocha``, ``latte``, ...)."""
        # Normalization (strip / lower) is single-sourced in
        # editor_components.theme.set_theme; the shell forwards the raw input.
        # Capture before set_theme: afterwards active().name always equals
        # *selected.name*, so the re-select case is no longer distinguishable
        # there.
        previous = theme.active().name
        try:
            selected = theme.set_theme(name)
        except KeyError:
            self.message(f"unknown theme: {name!r} ({', '.join(theme.available())})", kind="error")
            return
        reselected = selected.name == previous
        # Lazily ensure the Textual bridge exists (an extension may have
        # registered a yate theme after startup); register_theme is
        # idempotent when the name already exists.
        textual_name = theme.textual_theme_name(selected.name)
        if self.app.get_theme(textual_name) is None:
            try:
                self.app.register_theme(theme.to_textual_theme(selected))
            except Exception as exc:  # noqa: BLE001 - report, never fatal
                self.message(
                    f"theme bridge for {name!r} failed: {exc}", kind="error"
                )
                return
        # The reactive watcher regenerates tokens and repaints every overlay.
        self.app.theme = textual_name
        # Re-selecting the active theme is a no-op at the Textual reactive
        # (the same-value repaint is skipped), so the event is guarded to
        # keep listeners in sync with what actually re-rendered; the
        # confirmation message is emitted either way (pre-branch behavior).
        if not reselected:
            self.events.emit(
                EditorEvent.THEME_CHANGED, ThemeChanged(selected.name)
            )
        self.message(f"theme: {selected.label}", kind="ok")

    def set_readonly(self, value: bool) -> None:
        """Set the active buffer's read-only flag (``:set readonly=``).

        The value is also recorded on the document as the explicit
        read-only intent (:attr:`Document.read_only_pinned`), so a later
        ``:fullload`` promotion keeps it.
        """
        doc = self.session.doc
        doc.buffer.read_only = value
        doc.read_only_pinned = value
        self.message(f"readonly: {'on' if value else 'off'}", kind="ok")
        self.refresh_ui()

    def set_filetype(self, value: str) -> None:
        """Force the current document's syntax type (``:set filetype=``)."""
        doc = self.session.doc
        raw = value.strip().lower().lstrip(".")
        if not raw or raw == "auto":
            doc.filetype_override = None
            self.message(
                f"filetype reset to {doc.filetype} (auto from path)", kind="ok"
            )
        else:
            resolved = resolve_filetype(raw)
            if resolved is None:
                doc.filetype_override = raw
                self.message(
                    f"filetype set to {raw!r} -- no built-in highlighter "
                    f"(available: {format_filetype_candidates()})",
                    kind="warn",
                )
            else:
                doc.filetype_override = resolved
                label = language_name(resolved) or resolved
                self.message(f"filetype set to {resolved} ({label})", kind="ok")
        # Rebind the LSP document (close on the old server, open on the new)
        # and force a repaint so highlighting and the status bar update.
        # The re-open rides in the same worker AFTER the close: the
        # synchronous refresh below reaches doc_shown_later() before this
        # worker pops the didOpen state, so scheduling the open alongside
        # the close would see is_open() still true and skip the rebind.
        async def _rebind() -> None:
            await self.lsp.on_document_closed(doc)
            self.lsp_sync.doc_shown_later()

        self.app.run_worker(
            _rebind, group="lsp-sync", exclusive=False, exit_on_error=False,
        )
        self.refresh_ui()

    # ============================================================= soft wrap

    def set_soft_wrap(self, enabled: bool) -> None:
        """Set the soft-wrap display mode (``:set wrap=`` / the toggle).

        The switch lives on ``self.config.wrap``; the views read it through
        the injected ``wrap_enabled`` predicate, so one :meth:`refresh_ui`
        repaint propagates the mode to every open pane.
        """
        self.config.wrap = enabled
        self.message(f"soft wrap {'on' if enabled else 'off'}", kind="ok")
        self.refresh_ui()

    def toggle_soft_wrap(self) -> None:
        """Flip the soft-wrap display mode (``toggle_soft_wrap`` action)."""
        self.set_soft_wrap(not self.config.wrap)

    # ================================================================== git

    def set_git_enabled(self, enabled: bool) -> None:
        """Set the git integration switch (``:set git_enable=``).

        Single owner of the whole switch, mirroring :meth:`set_soft_wrap`:
        the config flag, the poll timer (armed like :meth:`on_mount`, so
        unmounted editors never touch ``self.app``), one immediate
        :meth:`~yate.flows.git_flows.GitFlows.poll` (the worker refreshes
        the chrome right away), the repaint, the explorer re-color and the
        message all live here -- the ``:set`` applier only delegates.
        """
        self.config.git_enable = enabled
        if enabled:
            if self.mounted and self._git_timer is None:
                # Same shape as the on_mount arming: the interval is the
                # spawn-rate ceiling; poll() self-guards.
                self._git_timer = self.app.set_interval(
                    float(self.config.git_poll_interval), self.git_flows.poll
                )
            self.git_flows.poll()
        elif self._git_timer is not None:
            self._git_timer.stop()
            self._git_timer = None
        self.refresh_ui()
        self.explorer_tree.refresh_git_colors()
        self.message(f"git integration {'on' if enabled else 'off'}", kind="ok")

    def set_file_watch_enabled(self, enabled: bool) -> None:
        """Set the external file-change watcher switch (``:set file_watch=``).

        Single owner of the whole switch, mirroring :meth:`set_git_enabled`:
        the config flag, the poll timer (armed like :meth:`on_mount`, so
        unmounted editors never touch ``self.app``), one immediate
        :meth:`~yate.flows.file_watch_flows.FileWatchFlows.poll` and the
        message all live here -- the ``:set`` applier only delegates.  No
        repaint is needed: the watcher has no chrome, its notices ride the
        message line.
        """
        self.config.file_watch = enabled
        if enabled:
            if self.mounted and self._file_watch_timer is None:
                self._file_watch_timer = self.app.set_interval(
                    float(self.config.file_watch_interval),
                    self.file_watch_flows.poll,
                )
            self.file_watch_flows.poll()
        elif self._file_watch_timer is not None:
            self._file_watch_timer.stop()
            self._file_watch_timer = None
        self.message(f"file watch {'on' if enabled else 'off'}", kind="ok")

    def move_display_line(
        self, direction: int, count: int = 1, select: bool = False
    ) -> None:
        """Move the active cursor by *count* display rows (vim gj/gk).

        Thin delegation to the focused :class:`EditorView`, which owns the
        wrap layout and maps display rows back to logical positions.  Injected
        into :class:`KeyUi` so the vim keymap (L1) reaches the display geometry
        without importing an L2 component (architecture R4).  *select* is
        forwarded so visual-mode motions keep the anchor.
        """
        view = self.panes.active_view
        if view is not None:
            view.move_display_line(direction, count, select)

    # ================================================================= shell

    def run_command(self, text: str) -> None:
        """``:`` command line: dispatch one ex command."""
        text = text.strip()
        if not text:
            return
        if text.startswith("!"):
            self.shell.run_later(text[1:])
            return
        # A bare number is a line jump (vim's :42, same as VS Code's
        # Ctrl+G -> go to line). An optional sign makes it relative: :+5.
        if re.fullmatch(r"[+-]?\d+", text):
            self.prompt_flows.goto_line_command(text)
            return
        parts = text.split(maxsplit=1)
        name, args = parts[0], parts[1] if len(parts) > 1 else ""
        entry = self.commands.get(name)
        if entry is None:
            log.warning("command not found: %s", name)
            self.message(f"not an editor command: {name} (try :help)", kind="warn")
            return
        log.debug("command: %s (args=%r)", name, args)
        try:
            entry.func(args)
        except Exception as exc:  # noqa: BLE001 - one command must not kill the session
            log.exception("command %s failed", name)
            self.message(
                f"command {name} failed: {type(exc).__name__}: {exc}", kind="error"
            )

    def quit(self, force: bool = False) -> None:
        """``:q``: leave yate (blocked while a buffer is modified)."""
        if not force and any(doc.modified for doc in self.session.docs):
            self.message("unsaved changes — :q! to quit anyway", kind="warn")
            log.info("quit blocked: unsaved changes")
            return
        log.info("quit (force=%s)", force)
        if self.mounted:
            self.app.exit()

    # ============================================================== explorer

    def set_show_hidden(self, flag: bool) -> None:
        """Show/hide dotfiles in the explorer and refresh the tree."""
        self.workspace.show_hidden = flag
        self.explorer_tree.refresh_tree()

    def toggle_explorer(self) -> None:
        """``:explorer`` / ctrl+b: show or hide the sidebar."""
        self.explorer_visible = not self.explorer_visible
        self.sync_explorer_visibility()
        if self.explorer_visible and self.workspace.root is not None:
            # focus the tree so keyboard nav works immediately on show;
            # defer until after the next layout pass -- a freshly shown
            # widget still has a 0x0 region and Textual refuses focus
            self.explorer_tree.call_after_refresh(self.explorer_tree.focus)
            self.message("explorer: j/k move, l open, h fold, a new file, "
                         "A new folder, r rename, d delete, H toggle hidden, esc back")
        else:
            self.message(f"explorer {'shown' if self.explorer_visible else 'hidden'}")

    def reveal_explorer(self) -> None:
        """Show the sidebar (document flows reveal it on directory opens)."""
        self.explorer_visible = True
        self.sync_explorer_visibility()

    def refresh_explorer_chrome(self) -> None:
        """Refresh the tree AND re-sync the sidebar after a root change.

        The session restore swaps the workspace root without a toggle; a
        tree-only refresh would leave ``display`` trailing the flag and the
        next ``:explorer`` toggle would need two presses to recover.
        """
        self.explorer_tree.refresh_tree()
        self.sync_explorer_visibility()

    def set_explorer_visible(self, flag: bool) -> None:
        """Restore the snapshot's explorer state (flag + widgets in sync)."""
        self.explorer_visible = flag
        self.sync_explorer_visibility()

    def sync_explorer_visibility(self) -> None:
        """Apply the explorer visibility to the sidebar widgets."""
        visible = self.explorer_visible and self.workspace.root is not None
        self.explorer_tree.display = visible
        self.sidebar.display = visible
