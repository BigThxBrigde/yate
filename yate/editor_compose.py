"""Assembly factories for the Editor widget tree.

Module-level factories (review 20260926 #5) run by the single entry
:func:`compose_editor` (audit IL3XKW M1): ``Editor.__init__`` stays one
call and the build order is data (:data:`ASSEMBLY_STEPS`).  Callbacks are
bound methods of the not-yet-fully-initialized editor; they only fire
after construction, so the half-built state is never observed.

The factories are editor-private: ``__all__`` names only the public entry
:func:`compose_editor`, and the assembly order is pinned through the public
:data:`ASSEMBLY_STEPS` surface (guard #56) rather than factory imports.  One
scoped regression file (``tests/flows/test_editor_assembly.py``) legitimately pokes
the factory internals under a file-level ``reportPrivateUsage=false``; every
other consumer goes through the public surface only.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Literal

from textual.containers import Vertical

from yate.cmdline_completions import cmdline_completions
from yate.editor_components.chrome import Breadcrumbs, SidebarHead, TabBar
from yate.editor_components.commandline import PromptBar
from yate.editor_components.completion import CompletionPopup
from yate.editor_components.explorer import ExplorerTree
from yate.editor_components.hover_popup import HoverPopup
from yate.editor_components.lsp_chooser import LspChooserScreen, LspRow
from yate.editor_components.modals import OutputScreen
from yate.editor_components.panes import PaneHost, PaneManager
from yate.editor_components.quickfix_panel import QuickFixPanel
from yate.editor_components.statusbar import StatusBar
from yate.editor_components.terminal import TerminalPanel
from yate.editor_components.whichkey import EditorColumn, WhichKeyPanel
from yate.editor_components.worker_spawn import gated_widget_spawn
from yate.editor_core import Document
from yate.editor_lsp.manager import LspManager
from yate.flows import ScreenStackUi
from yate.flows.chunked_flows import ChunkedFlows
from yate.flows.completion_flows import CompletionFlows
from yate.flows.document_flows import DocumentFlows, ExplorerUi
from yate.flows.extension_flows import ExtensionFlows
from yate.flows.file_manager_flows import FileManagerFlows
from yate.flows.file_watch_flows import FileWatchFlows
from yate.flows.git_flows import GitFlows
from yate.flows.hover_flows import HoverFlows
from yate.flows.lsp_navigation_flows import LspNavigationFlows, NavRow
from yate.flows.lsp_sync import LspSync
from yate.flows.macro_flows import MacroFlows
from yate.flows.mouse_flows import MouseFlows
from yate.flows.navigation_flows import NavigationFlows
from yate.flows.overlay_flows import OverlayFlows, OverlayVerbs
from yate.flows.prompt_flows import PromptFlows
from yate.flows.quickfix_flows import QuickFixFlows
from yate.flows.session_flows import PaneVerbs, SessionFlows
from yate.flows.shell_flows import ShellFlows
from yate.flows.whichkey_flows import WhichKeyFlows
from yate.flows.window_flows import WindowFlows
from yate.keymaps.base import KeyUi
from yate.keymaps.registry import KeymapSet
from yate.keymaps.vim import VimKeymap
from yate.keymaps.vsc import VscKeymap
from yate.registries import ActionRegistry, CommandRegistry
from yate.services.events import EditorEvent, EventHub
from yate.services.extensions import ExtensionAPI, ExtensionLoader
from yate.services.git import GitService
from yate.services.workspace import Workspace
from yate.session import EditorSession, QuickFixList

__all__ = ["compose_editor"]


def _build_models(ed: yate.editor.Editor, keymap: str | None) -> None:
    """Create the models and services the editor operations work on.

    Module-level factory (review 20260926 #5): keeps :meth:`Editor.__init__`
    a readable sequence of build steps.  Callbacks are bound methods of the
    not-yet-fully-initialized *ed*; they only fire after construction, so
    the half-built state is never observed.
    """
    ed.session = EditorSession(
        ed.config,
        on_closed=lambda docs: ed.documents_closed(docs),
        on_opened=lambda doc: ed.chunked_flows.attach(doc),
    )
    # Chunked loading flows: built with the models so the session's
    # on_opened hook (firing for the startup document during
    # _open_startup_target) already finds them.
    ed.chunked_flows = ChunkedFlows(
        ensure_view_refresh=ed.refresh_ui,
        message=ed.message,
        spawn=ed.app.run_worker,
        active_doc=lambda: ed.session.doc,
        mounted=lambda: ed.mounted,
        # panes does not exist yet at this build step: resolve lazily
        leaf_for=lambda leaf_id: ed.panes.leaf_for(leaf_id),
    )
    ed.workspace = Workspace()
    # propagate the yaterc show_hidden default to the workspace
    ed.workspace.show_hidden = ed.config.show_hidden
    ed.explorer_visible = True
    # Extension event hub: one instance shared by the extension API
    # (``api.events``) and every emitter below; failures report through the
    # message line.  Created before the extension API, which wraps it.
    ed.events = EventHub(report_failure=lambda text: ed.message(text))
    # Language Server Protocol: registered servers come from extensions
    # and the yaterc ``language_servers`` option; the manager is UI
    # independent and safe to keep even with no server.  It is created
    # before the extension API, which wires ``api.lsp`` straight to it.
    # The event callback defers through lsp_sync, which is built with the
    # pane stack (it needs the widgets); both callbacks only fire later.
    ed.lsp = LspManager(
        workspace_root=lambda: ed.workspace.root,
        on_event=lambda event, doc=None: ed.lsp_sync.on_event(event, doc),
    )
    ed.keymaps = KeymapSet(
        {"vsc": VscKeymap(), "vim": VimKeymap()},
        keymap if keymap is not None else ed.config.keymap,
    )
    # Empty tables: the built-in action / command modules import the
    # editor, so only the shell may load them (R5/R7 -- see YateApp).
    ed.actions = ActionRegistry()
    ed.commands = CommandRegistry()
    ed.extension_api = ExtensionAPI(ed.extension_context(), ed.events)
    ed.extension_loader = ExtensionLoader(ed.extension_api)
    ed.extension_flows = ExtensionFlows(
        ed.extension_loader,
        ed.extension_api,
        ed.config,
        ed.ext_dirs,
        ed.ext_files,
        message=ed.message,
    )


def _build_macro_flows(ed: yate.editor.Editor) -> None:
    """Build the macro recorder/replayer with editor capabilities injected.

    Built after the models (it reads ``session.macro``) and before the
    widgets (StatusBar takes the recording-label callback); ``key_ui``
    actions reach it later through the editor attribute (m8).
    """
    ed.macro_flows = MacroFlows(
        ed.session,
        dispatch_raw=ed.handle_raw_key,
        notify=ed.message,
    )


def _build_git_flows(ed: yate.editor.Editor) -> None:
    """Build the passive git service and its polling flow (L0 + L3 pair).

    The repaint callbacks are lambdas that dereference the widgets lazily:
    the flows are built before ``_build_widgets``, and the callbacks only
    fire after mount (chunked_flows injection shape in :func:`_build_models`).
    The poll timer arms in ``on_mount`` and stops first in the ``on_unmount``
    teardown chain (m8).
    """
    git = GitService(workspace_root=lambda: ed.workspace.root)
    ed.git_flows = GitFlows(
        git,
        ed.config,
        ed.events,
        spawn=ed.app.run_worker,
        mounted=lambda: ed.mounted,
        refresh_status=lambda: ed.status_bar.refresh_status(),
        refresh_views=ed.refresh_ui,
        refresh_explorer=lambda: ed.explorer_tree.refresh_git_colors(),
        refresh_file_manager=lambda: ed.file_manager_flows.refresh_git_colors(),
        # The "no folder open" guard mirrors the service's own provider: the
        # service keeps its lambda private, so the flow reads the same
        # editor-owned callable (see GitFlows.__init__).
        workspace_root=lambda: ed.workspace.root,
        # The worker preheats this path's gutter marks after each refresh
        # (diff runs inside the worker thread).  ``session.doc`` is the
        # non-optional active document (safe after the docs-empty fallback,
        # overlay_flows.py precedent); a pathless buffer (welcome page)
        # yields ``Document.path is None`` and skips the preheat.
        active_path=lambda: ed.session.doc.path,
    )


def _build_file_watch_flows(ed: yate.editor.Editor) -> None:
    """Build the external file-change watcher flow (L3; git_flows shape).

    The message / refresh callbacks are editor-owned callables; the spawn
    verb is the bound ``App.run_worker`` (no App handle is held here).
    Built right after the git flows (same L3 shape); the poll timer arms in
    ``on_mount`` and stops right after the git timer in the ``on_unmount``
    teardown chain (m8).
    """
    ed.file_watch_flows = FileWatchFlows(
        ed.config,
        ed.session,
        ed.events,
        spawn=ed.app.run_worker,
        mounted=lambda: ed.mounted,
        message=ed.message,
        refresh_ui=ed.refresh_ui,
    )


def _build_widgets(ed: yate.editor.Editor) -> None:
    """Create the widget tree members and keep the references ops need."""
    ed.prompt_bar = PromptBar(
        partial(
            cmdline_completions,
            commands=ed.commands,
            workspace=ed.workspace,
        ),
        cancel_hook=ed.cancel_prompt,
        focus_editor=ed.focus_editor,
        refresh=ed.refresh_ui,
    )
    ed.breadcrumbs = Breadcrumbs(ed.session, ed.workspace, id="breadcrumbs")
    ed.completion_popup = CompletionPopup()
    ed.hover_popup = HoverPopup(id="hover-docs")
    # Quickfix dock: the shared L1 result set is created here and handed to
    # both the panel and the flow (single source of truth); the panel is
    # built first -- its pick / close callbacks resolve the flow lazily
    # because ``ed.quickfix_flows`` does not exist yet.
    ed.quickfix = QuickFixList()
    ed.quickfix_panel = QuickFixPanel(
        ed.quickfix,
        on_pick=lambda index: ed.quickfix_flows.jump_to(index),
        on_close=lambda: ed.quickfix_flows.close(),
        id="quickfix-panel",
    )
    ed.terminal_panel = TerminalPanel(
        ed.config, ed.workspace, ed.prompt_bar,
        focus_editor=ed.focus_editor,
        make_spawn=partial(gated_widget_spawn, ed.is_shutting_down),
        id="terminal-dock",
    )
    ed.explorer_tree = ExplorerTree(
        ed.session,
        ed.workspace,
        ed.prompt_bar,
        focus_editor=ed.focus_editor,
        status_of=lambda path: ed.git_flows.kind_for(path),
        id="explorer",
    )
    def _extension_segment_rows(
        align: Literal["left", "right"],
    ) -> list[tuple[str, Callable[[], str | None]]]:
        # Adapt the L3 bridge objects into plain (id, provider) rows so the
        # status bar needs no import from the extension machinery.
        return [
            (segment.id, segment.provider)
            for segment in ed.extension_api.ui.segments(align)
        ]

    ed.status_bar = StatusBar(
        ed.session, ed.lsp, ed.keymaps, ed.prompt_bar,
        extension_segments=_extension_segment_rows,
        loaded_extensions=lambda: len(ed.extension_loader.loaded),
        recording_label=lambda: ed.session.macro.recording_label(),
        git_segment=ed.git_flows.status_segment,
        id="statusbar",
    )
    ed.which_key_panel = WhichKeyPanel(id="which-key")
    ed.sidebar = Vertical(id="sidebar")
    ed.sidebar_head = SidebarHead(id="sidebar-head")
    # EditorColumn forwards its resizes to the floating which-key panel
    # (the absolute-positioned panel never sees its own region change).
    ed.editor_col = EditorColumn(id="editor-col")
    # Document flows need the widgets above; the tab bar needs the flows
    # (tab clicks activate documents), so it is built right after them.
    # The pane stack does not exist yet -- the first pane leaf seeds from
    # the startup document -- so those collaborators arrive via
    # ``attach_pane_stack`` in ``_build_shell_flows_and_late_bindings``.
    def _activate_prompt(
        mode: str,
        initial: str,
        placeholder: str,
        on_submit: Callable[[str], None],
    ) -> None:
        """Bridge the flows' prompt verb onto the mounted prompt bar.

        The keyword-only seam of ``PromptBar.activate`` collapses to
        positional primitives here, so the flow module keeps no widget
        import (arch-audit plan-h verb injection).
        """
        ed.prompt_bar.activate(
            mode, initial=initial, placeholder=placeholder, on_submit=on_submit
        )

    def _focus_explorer() -> None:
        # Textual's focus returns the widget (or an awaitable when
        # deferred); the flow verb is fire-and-forget, hence the
        # discarding wrapper.
        ed.explorer_tree.focus()

    ed.document_flows = DocumentFlows(
        spawn=ed.app.run_worker,
        session=ed.session,
        workspace=ed.workspace,
        lsp=ed.lsp,
        explorer=ExplorerUi(
            refresh=ed.explorer_tree.refresh_tree,
            focus=_focus_explorer,
        ),
        activate_prompt=_activate_prompt,
        events=ed.events,
        message=ed.message,
        report=ed.report,
        refresh_ui=ed.refresh_ui,
        mounted=lambda: ed.mounted,
        reveal_explorer=ed.reveal_explorer,
        startup_readonly=ed.startup_readonly,
        open_hex_view=None,  # Bound late in _build_pane_flows (overlays not yet built)
    )
    ed.tabbar = TabBar(ed.session, ed.document_flows.activate_doc, id="tabbar")
    # The explorer is built before the flows; its open callback (fire only
    # on user interaction, never during this synchronous construction) and
    # the ctrl+w prefix hook are bound late in ``_build_pane_stack``.
    ed.explorer_tree.open_path = ed.document_flows.open_path_later


def _open_startup_target(ed: yate.editor.Editor, target: str | Path | None) -> None:
    """Open the startup target (file or directory) and seed an empty buffer."""
    if target is not None:
        kind = ed.document_flows.open_target(Path(target))
        # A directory argument opens in browse mode (explorer visible);
        # a file argument opens in edit mode (explorer hidden; Ctrl+B /
        # :explorer reveals it later). With no argument the workspace
        # root is None and the explorer stays hidden regardless.
        ed.explorer_visible = kind == "dir"
    else:
        # Plain startup: hidden until a workspace root exists. Leaving the
        # compose-time ``True`` here would desync the flag from the mount
        # sync (root is still None -> display False) and a session restore
        # then needs two :explorer presses to recover.
        ed.explorer_visible = False
    if not ed.session.docs:
        ed.session.new_buffer()


def _build_pane_tree(ed: yate.editor.Editor) -> None:
    """Build the pane tree and its host widget (pane-stack segment 1, M1).

    The pane tree owns editor windows; it starts with one leaf on the
    startup document and grows with :split / :vsplit.
    """
    ed.panes = PaneManager(
        ed.session,
        ed.session.doc,
        is_mounted=lambda: ed.mounted,
        after_pane_focus=ed.after_pane_focus,
        focus_explorer=ed.focus_explorer,
    )
    ed.pane_host = PaneHost(ed.panes, ed.make_view)


def _build_pane_flows(ed: yate.editor.Editor) -> None:
    """Build the pane-coupled flows (pane-stack segment 2, M1 split).

    Hover flows come first: MouseFlows receives their ``on_mouse_move``
    callback (plan h).  Overlays precede their consumers -- the late
    ``bind_hex_opener`` and the shared push verb ride into NavigationFlows
    (built right after overlays) and LspNavigationFlows (right after
    navigation_flows, quickfix provider ready from the block above).
    """
    ed.hover = HoverFlows(
        spawn=ed.app.run_worker,
        lsp=ed.lsp,
        session=ed.session,
        panes=ed.panes,
        popup=ed.hover_popup,
        has_modal_screen=ed.has_modal_screen,
    )
    ed.mouse_flows = MouseFlows(
        keymaps=ed.keymaps,
        config=ed.config,
        refresh=ed.refresh_ui,
        # Drag moves coalesce through the deferred variant (plan P4); the
        # down/up/click interaction endpoints keep the synchronous repaint.
        refresh_soon=ed.refresh_ui_soon,
        on_hover_move=ed.hover.on_mouse_move,
    )
    ed.prompt_flows = PromptFlows(
        ed.session,
        ed.panes,
        ed.prompt_bar,
        message=ed.message,
        readonly_notice=ed.readonly_notice,
        refresh=ed.refresh_ui,
    )
    # Overlays is built before its consumers: LspSync / ShellFlows receive
    # ``push_overlay`` (the shared pre-clear-prompt-then-push verb).
    ed.overlays = OverlayFlows(
        stack=ScreenStackUi(
            push=ed.app.push_screen,
            pop=ed.app.pop_screen,
            current=ed.current_screen,
        ),
        verbs=OverlayVerbs(
            message=ed.message,
            mounted=lambda: ed.mounted,
            refresh=ed.refresh_ui,
            readonly_notice=ed.readonly_notice,
            focus_editor=ed.focus_editor,
            open_path=ed.document_flows.open_path_later,
            reveal_match=ed.reveal_match,
            execute_action=ed.execute_action,
            run_command=ed.run_command,
        ),
        config=ed.config,
        keymaps=ed.keymaps,
        commands=ed.commands,
        actions=ed.actions,
        session=ed.session,
        workspace=ed.workspace,
        prompt=ed.prompt_bar,
        make_spawn=partial(gated_widget_spawn, ed.is_shutting_down),
        # Find & replace results mirror into the quickfix list (wave d):
        # ``ed.quickfix_flows`` is built further down, so the callback
        # resolves the flow lazily (same shape as the panel callbacks).
        # Empty batches still clear the previous search slice; the flow
        # stays silent so a replace report on the message line survives.
        on_search_results=lambda matches: ed.quickfix_flows.set_search_results(matches),
    )
    # The hex opener rides DocumentFlows' binary-open branch; the overlays
    # exist only from the line above, so the callback is bound here (the
    # DocumentFlows construction happened earlier, without it).
    ed.document_flows.bind_hex_opener(ed.overlays.open_hex_view)
    # Navigation flows: overlays exist from the block above, so the marks /
    # jumps screens ride the same shared push verb (quick_open shape, D5).
    ed.navigation_flows = NavigationFlows(
        session=ed.session,
        panes=ed.panes,
        activate_doc=ed.document_flows.activate_doc,
        push_overlay=ed.overlays.push,
        message=ed.message,
        refresh=ed.refresh_ui,
    )
    # Quickfix flows: built after the panel (share the one QuickFixList
    # created in _build_widgets); provider callbacks above and below use
    # this flow by name through late-bound adapters.
    ed.quickfix_flows = QuickFixFlows(
        ed.session,
        ed.quickfix_panel.repaint,
        entries=ed.quickfix,
        reveal=ed.reveal_match,
        show=ed.show_quickfix,
        hide=ed.hide_quickfix,
        message=ed.message,
        refresh=ed.refresh_ui,
    )
    # LSP navigation flows: the pane / popup / prompt / chooser seams all
    # arrive as verbs (arch-audit plan-h); the geometry and the chooser
    # screen construction live in the closures below, so the flow module
    # imports no editor_components type.
    def _reveal_doc_views(doc: Document) -> None:
        """Reveal the cursor in every mounted view showing *doc*."""
        for view in ed.panes.views_for(doc):
            view.reveal_cursor()

    def _popup_show(text: str, row: int, col: int) -> None:
        """Show the hover popup at the logical position of the active view.

        The active-view geometry (anchor, inner size, gutter, origin row)
        is an L2 concern: a missing view degrades to a silent no-op, the
        same branch the flow used to inline.
        """
        view = ed.panes.active_view
        if view is None:
            return
        ed.hover_popup.show(
            text,
            view.screen_anchor(row, col),
            (view.size.width or 80, view.size.height or 20),
            view.gutter_width(),
            origin_y=2,
        )

    def _show_chooser(
        rows: list[NavRow], title: str, on_pick: Callable[[NavRow], None]
    ) -> None:
        """Map the flow's primitive rows onto the chooser screen.

        The pick callback receives the original flow row back by identity
        (the code-action path keys its action map by ``id``; value-equal
        rows must stay individually addressable).
        """
        chooser_rows = [
            LspRow(
                label=row.label,
                detail=row.detail,
                uri=row.uri,
                row=row.row,
                col=row.col,
                end_row=row.end_row,
                end_col=row.end_col,
                kind=row.kind,
            )
            for row in rows
        ]
        flow_row_for = {id(chooser): row for chooser, row in zip(chooser_rows, rows)}
        ed.overlays.push(
            LspChooserScreen(
                chooser_rows,
                title,
                lambda picked: on_pick(flow_row_for[id(picked)]),
            )
        )

    def _activate_prompt(
        mode: str,
        initial: str,
        placeholder: str,
        on_submit: Callable[[str], None],
    ) -> None:
        """Bridge the flow's prompt verb onto the mounted prompt bar."""
        ed.prompt_bar.activate(
            mode, initial=initial, placeholder=placeholder, on_submit=on_submit
        )

    ed.lsp_navigation = LspNavigationFlows(
        spawn=ed.app.run_worker,
        lsp=ed.lsp,
        session=ed.session,
        reveal_doc_views=_reveal_doc_views,
        popup_open=lambda: ed.hover_popup.is_open,
        popup_close=ed.hover_popup.close,
        popup_show=_popup_show,
        open_path=ed.document_flows.open_path,
        show_chooser=_show_chooser,
        message=ed.message,
        refresh=ed.refresh_ui,
        activate_prompt=_activate_prompt,
        has_modal_screen=ed.has_modal_screen,
        # References mirror into the quickfix list (wave d): same concrete
        # publisher as LspSync below.
        set_quickfix=ed.quickfix_flows.set_results,
    )


def _build_shell_flows_and_late_bindings(ed: yate.editor.Editor) -> None:
    """Build the shell-level flows and wire the late-bound hooks (segment 3).

    Session flows run inside, right after ``attach_pane_stack`` made the
    pane collaborators live; WhichKeyFlows needs keymaps / window_flows /
    the which-key panel ready, and the window chord observer binds right
    after the flow exists (m8).
    """
    # The file manager flows: overlay/fullscreen open points plus the
    # workspace-switch orchestration.  Its fullscreen exit verb is bound
    # later by the app shell (Editor.bind_file_manager_exit -> flows.bind_exit,
    # on_mount): the editor itself never holds App.exit (App handle boundary).
    ed.file_manager_flows = FileManagerFlows(
        stack=ScreenStackUi(
            push=ed.app.push_screen,
            pop=ed.app.pop_screen,
            current=ed.current_screen,
        ),
        session=ed.session,
        workspace=ed.workspace,
        explorer_refresh=ed.explorer_tree.refresh_tree,
        documents=ed.document_flows,
        prompt_idle=ed.prompt_bar.idle,
        message=ed.message,
        report=ed.report,
        refresh_ui=ed.refresh_ui,
        mounted=lambda: ed.mounted,
        focus_editor=ed.focus_editor,
        config=ed.config,
        git_kind=lambda path: ed.git_flows.kind_for(path),
        make_spawn=partial(gated_widget_spawn, ed.is_shutting_down),
    )
    ed.lsp_sync = LspSync(
        spawn=ed.app.run_worker,
        lsp=ed.lsp,
        session=ed.session,
        panes=ed.panes,
        status_bar=ed.status_bar,
        prompt=ed.prompt_bar,
        events=ed.events,
        message=ed.message,
        mounted=lambda: ed.mounted,
        # ``:diagnostics`` publishes its result set into the quickfix list
        # (wave d); the overlay output screen is gone.
        set_quickfix=ed.quickfix_flows.set_results,
    )
    def _activate_shell_prompt(on_submit: Callable[[str], None]) -> None:
        # PromptBar.activate returns bool (False when unmounted); the verb
        # is fire-and-forget, so the result is discarded here.
        ed.prompt_bar.activate(
            "shell", placeholder="shell command", on_submit=on_submit
        )

    ed.shell = ShellFlows(
        spawn=ed.app.run_worker,
        session=ed.session,
        workspace=ed.workspace,
        prompt_active_mode=lambda: ed.prompt_bar.active_mode,
        prompt_idle=ed.prompt_bar.idle,
        prompt_activate_shell=_activate_shell_prompt,
        output_screen=OutputScreen,
        message=ed.message,
        mounted=lambda: ed.mounted,
        focus_editor=ed.focus_editor,
        refresh=ed.refresh_ui,
        push_overlay=ed.overlays.push,
    )
    ed.completion = CompletionFlows(
        spawn=ed.app.run_worker,
        session=ed.session,
        lsp=ed.lsp,
        workspace=ed.workspace,
        keymaps=ed.keymaps,
        panes=ed.panes,
        popup=ed.completion_popup,
        prompt=ed.prompt_bar,
        refresh=ed.refresh_ui,
        readonly_notice=ed.readonly_notice,
        has_modal_screen=ed.has_modal_screen,
    )
    ed.document_flows.attach_pane_stack(
        ed.panes.show_doc,
        lambda: ed.panes.active,
        ed.panes.document_closed,
        ed.completion,
    )
    # Session persistence flows: document_flows / panes / pane_host are all
    # ready from the line above (it opens documents through the flows' side
    # door and reconciles through the pane host).  Subscribing the MRU hook
    # here keeps the whole wiring inside one factory (plan-b decision).
    _build_session_flows(ed)
    # Window flows need the pane stack, the document flows (``:sp <dir>``
    # opens a directory) and the widgets; the explorer's ctrl+w prefix hook
    # is late-bound here for the same construction-order reason.
    ed.window_flows = WindowFlows(
        spawn=ed.app.run_worker,
        session=ed.session,
        panes=ed.panes,
        keymaps=ed.keymaps,
        document_flows=ed.document_flows,
        prompt_bar=ed.prompt_bar,
        message=ed.message,
        has_modal_screen=ed.has_modal_screen,
        focus_editor=ed.focus_editor,
        focus_explorer=ed.focus_explorer,
        after_pane_focus=ed.after_pane_focus,
        explorer_focused=ed.explorer_focused,
    )
    ed.explorer_tree.window_prefix = ed.window_flows.try_window_prefix
    ed.whichkey = WhichKeyFlows(
        keymaps=ed.keymaps,
        window_pending=lambda: ed.window_flows.window_pending,
        window_chord_hints=ed.window_flows.window_chord_hints,  # IKQ3IT
        panel_show=ed.which_key_panel.show_entries,
        panel_clear=ed.which_key_panel.clear,
        message=ed.message,
        which_key_enabled=lambda: ed.config.which_key,
        which_key_auto_enabled=lambda: ed.config.which_key_auto,
    )
    # Late chord observer (same binding pattern as window_prefix above):
    # WindowFlows notifies on every ctrl+w flip, covering the explorer path
    # whose on_key never reaches Editor.handle_key.
    ed.window_flows.on_chord_change = ed.whichkey.refresh


def _build_pane_stack(ed: yate.editor.Editor) -> None:
    """Build the pane tree, its host widget and the flow controllers.

    Three sub-factories in the original strict statement order (audit
    IL3XKW M1): the pane tree, the pane-coupled flows, then the shell
    flows and the late-bound hooks.  The controllers (:class:`LspSync` /
    :class:`OverlayFlows` / :class:`ShellFlows` / :class:`CompletionFlows` /
    :class:`HoverFlows` / :class:`MouseFlows`) own the multi-step flows;
    callers invoke them directly.  DocumentFlows (built earlier, without
    the pane stack) receives its pane-stack collaborators in the last
    segment, and WindowFlows is constructed once the stack exists.
    """
    _build_pane_tree(ed)
    _build_pane_flows(ed)
    _build_shell_flows_and_late_bindings(ed)


def _build_session_flows(ed: yate.editor.Editor) -> None:
    """Build the session persistence flows and subscribe the MRU hook."""
    ed.session_flows = SessionFlows(
        ed.config,
        ed.session,
        ed.workspace,
        ed.events,
        open_for_restore=ed.document_flows.open_for_restore,
        pane_verbs=PaneVerbs(
            active_leaf=lambda: ed.panes.active,
            apply_doc=ed.panes.apply_doc,
            capture=ed.panes.capture_active,
            snapshot=ed.panes.snapshot,
            restore=ed.panes.restore,
        ),
        reconcile=ed.pane_host.reconcile,
        close_documents=ed.documents_closed,
        refresh_explorer=ed.refresh_explorer_chrome,
        read_explorer_visible=lambda: ed.explorer_visible,
        set_explorer_visible=ed.set_explorer_visible,
        message=ed.message,
    )
    # The subscribe thunk rides the flow so the unmount teardown chain can
    # drop the MRU hook again (same shape as the git flows' close()).
    ed.session_flows.bind_event_subscription(
        ed.events.subscribe(EditorEvent.DOCUMENT_ACTIVATED, ed.session_flows.record_document)
    )


def _build_key_ui(ed: yate.editor.Editor) -> None:
    """Build the keymap UI record once the flow modules exist.

    ``find_prompt`` / ``goto_prompt`` bind straight to
    :class:`PromptFlows` (the editor keeps no delegates), so this runs
    last -- after :func:`_build_pane_stack` has created them.
    """
    ed.key_ui = KeyUi(
        execute_action=ed.execute_action,
        message=ed.message,
        command_prompt=ed.command_prompt,
        find_prompt=ed.prompt_flows.find_prompt,
        goto_prompt=ed.prompt_flows.goto_prompt,
        toggle_keymap=ed.toggle_keymap,
        move_display_line=ed.move_display_line,
    )


#: Ordered assembly steps (audit IL3XKW M1): the tuple *is* the order;
#: per-step dependency notes live in each factory's docstring (m8).  The
#: guard ``test_assembly_order_matches_steps`` pins this sequence against
#: the call order inside :func:`compose_editor`.  This tuple is pinned
#: mirror data (guard #56), not the executor: :func:`compose_editor` calls
#: the factories directly.
@dataclass(frozen=True)
class AssemblyStep:
    """One named entry of the editor assembly sequence (order is data)."""

    name: str
    build: Callable[..., None]


ASSEMBLY_STEPS: tuple[AssemblyStep, ...] = (
    AssemblyStep("models", _build_models),
    AssemblyStep("git-flows", _build_git_flows),
    AssemblyStep("file-watch-flows", _build_file_watch_flows),
    AssemblyStep("macro-flows", _build_macro_flows),
    AssemblyStep("widgets", _build_widgets),
    AssemblyStep("startup-target", _open_startup_target),
    AssemblyStep("pane-stack", _build_pane_stack),
    AssemblyStep("key-ui", _build_key_ui),
)


def compose_editor(
    ed: yate.editor.Editor,
    keymap: str | None,
    target: str | Path | None,
) -> None:
    """Run the ordered assembly steps against a bare editor (single entry).

    The call sequence below is pinned against :data:`ASSEMBLY_STEPS` by
    ``test_assembly_order_matches_steps``: a new flow module adds one
    factory here and one tuple entry (rules section 3.8).  ``_open_startup_target``
    keeps its explicit slot between the widgets and the pane stack (the
    startup document must exist before the pane tree seeds its first leaf).
    """
    _build_models(ed, keymap)
    _build_git_flows(ed)
    _build_file_watch_flows(ed)
    _build_macro_flows(ed)
    _build_widgets(ed)
    _open_startup_target(ed, target)
    _build_pane_stack(ed)
    _build_key_ui(ed)


# Placed after the factories on purpose: editor.py imports this module at
# its top, so a direct `import yate.editor_compose` must not re-enter
# editor.py before the compose entry and its step table exist (import-
# cycle order safety).  The annotation references are lazy strings, so no
# earlier runtime binding is needed.
import yate.editor
