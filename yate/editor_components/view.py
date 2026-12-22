"""The main text editing widget (Textual widget, Rich segments)."""

from __future__ import annotations

from collections.abc import Callable
from time import monotonic
from typing import Protocol, override

from rich.segment import Segment
from rich.style import Style
from textual.events import (
    Click,
    Key,
    MouseDown,
    MouseMove,
    MouseEvent,
    MouseUp,
)
from textual.geometry import Size
from textual.scroll_view import ScrollView
from textual.strip import Strip

from yate.editor_core.buffer import Pos, TextBuffer
from yate.editor_core.document import Document
from yate.editor_core.search import Match, SearchEngine
from yate.editor_lsp import Diagnostic
from yate.editor_lsp.manager import LspManager
from yate.keymaps.registry import KeymapSet
from yate.paths import load_tcss
from yate.services.git import LineMarks
from yate.session import EditorSession, Leaf

from yate.editor_components import theme
from yate.editor_components.highlighting import HighlightMixin
from yate.editor_components.scrollbars import apply_scrollbar_theme, apply_slim_scrollbars
from yate.editor_components.welcome import (
    WelcomeData,
    WelcomeRow,
    render_welcome_row,
    welcome_rows,
)
from yate.editor_components.wrap_layout import WrapLayout
from yate.editor_components.worker_spawn import (
    WidgetSpawnFactory,
    WorkerSpawn,
    plain_widget_spawn,
)

#: Textual mouse button index for the primary (left) button, shared by the
#: mouse-aware views in this package and the L3 mouse dispatch.
LEFT_BUTTON: int = 1

#: Welcome snapshot re-probe interval in seconds; tests set this to 0.
_WELCOME_SNAPSHOT_INTERVAL: float = 1.0

# per-cell overlay ids (stacked on top of syntax foreground colors)
S_NORMAL: int = 0
S_MATCH: int = 1
S_SELECTION: int = 2
S_MATCH_ACTIVE: int = 3
S_CURSOR: int = 4


class PaneRegistry(Protocol):
    """The pane-manager lookups a view needs (implemented by ``PaneManager``).

    This is deliberately the only protocol of the widget layer: ``panes.py``
    imports :class:`EditorView` (it builds one view per leaf) while the view
    needs the manager's leaf lookups, so the consumer-owned interface lives
    here and both sides import this module.
    """

    @property
    def active_view(self) -> object | None:
        """The active pane's mounted view, or ``None`` before it is built."""

    def leaf_by_id(self, leaf_id: int) -> Leaf:
        """Return the pane-tree leaf with *leaf_id*; it must still exist."""
        ...

    def leaf_for(self, leaf_id: int) -> Leaf | None:
        """Return the leaf with *leaf_id*, or ``None`` when it left the tree."""

    def notify_focus(self, leaf_id: int) -> None:
        """EditorView focus hook: switch the active pane to *leaf_id*."""


class EditorView(ScrollView, HighlightMixin):
    """Renders one pane's document: gutter, syntax, selection, matches, cursor.

    A pure renderer: it owns geometry, highlighting and the per-pane view
    state, and forwards every key to the editor (``handle_key``), which does
    the dispatch (keymap, completion, terminal, window chords).  Its
    collaborators are concrete -- the pane registry, the document session,
    the language servers and the keymap set.
    """

    can_focus = True

    #: unsubscribe hook from :func:`yate.editor_components.theme.subscribe`;
    #: ``None`` while not mounted.
    _theme_unsubscribe: theme.Unsubscribe | None = None

    DEFAULT_CSS = load_tcss("editor-view.tcss")

    def __init__(
        self,
        leaf_id: int,
        *,
        panes: PaneRegistry,
        session: EditorSession,
        lsp: LspManager,
        keymaps: KeymapSet,
        handle_key: Callable[[Key], bool],
        handle_mouse: Callable[[MouseEvent], bool] | None = None,
        ensure_row: Callable[[int], None] | None = None,
        wrap_enabled: Callable[[], bool] | None = None,
        git_marks: Callable[[Document], LineMarks | None] | None = None,
        welcome_data: Callable[[], WelcomeData] | None = None,
        make_spawn: WidgetSpawnFactory | None = None,
        # Named widget params (mirrors textual.scroll_view.ScrollView.__init__
        # as of 8.2.8); construction sites pass only ``id=`` through here
        # (plan R9).
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
        disabled: bool = False,
    ) -> None:
        super().__init__(name=name, id=id, classes=classes, disabled=disabled)
        self.leaf_id = leaf_id
        self.panes = panes
        self.session = session
        self.lsp = lsp
        self.keymaps = keymaps
        #: Render-path hook for chunked documents: called with the buffer
        #: row about to be painted (``None`` = plain documents, no hook).
        self._ensure_row = ensure_row
        #: Runs the editor's key dispatch (keymap, completion, terminal, ...);
        #: returns True when the key was consumed.  Named apart from
        #: ``Widget.handle_key`` (Textual's own async hook).
        self.dispatch_key = handle_key
        #: Mouse analogue of ``dispatch_key``: runs the editor's mouse
        #: dispatch (cursor moves, drag & click-chain selection); returns
        #: True when the event was consumed.  ``None`` = no mouse handling
        #: (headless / legacy tests construct the view without it).
        self.handle_mouse = handle_mouse
        #: Soft-wrap switch injected by the editor (``config.wrap``);
        #: ``None`` (headless / legacy tests construct without it) behaves
        #: as permanently off.
        self._wrap_enabled: Callable[[], bool] = (
            (lambda: False) if wrap_enabled is None else wrap_enabled
        )
        #: Git line marks for the gutter (pull model); ``None`` (unwired /
        #: outside a repo / untracked) keeps the zero-overhead plain render.
        self._git_marks = git_marks
        #: Welcome-page data provider (named session slots + MRU paths);
        #: ``None`` (headless / legacy tests) keeps the hint-only page.  The
        #: snapshot is probed at most 1 Hz -- ``list_sessions()`` walks a
        #: directory and the welcome page re-renders every frame.
        self._welcome_data = welcome_data
        self._welcome_snap: WelcomeData | None = None
        self._welcome_at: float = 0.0
        #: Display-line geometry for soft wrap (:class:`WrapLayout`, plan A):
        #: identity mapping while off, refreshed per frame against its
        #: ``(content_version, text_w, enabled, document)`` cache key.
        self._wrap = WrapLayout()
        self.scroll_col = 0
        self._init_highlight_state()
        # Teardown-gated widget spawn (worker_spawn.py) for the highlight
        # mixin; production wiring injects the app-scoped factory, headless
        # tests keep the plain verb.
        self._spawn: WorkerSpawn = (
            plain_widget_spawn(self) if make_spawn is None else make_spawn(self)
        )
        # Welcome rows cached by (theme name, vim_keys, data snapshot): the
        # rows embed theme colors, keymap-dependent hints and the recent
        # sessions/files sections, so any of those changing the key forces a
        # rebuild. The welcome page re-renders every frame while visible,
        # which used to rebuild the rows each time.
        self._welcome_cache: dict[
            tuple[str, bool, WelcomeData | None], list[WelcomeRow]
        ] = {}
        # Expanded logical-line cells/offsets cached for the current frame's
        # line.  With soft wrap one logical line paints many display rows in
        # the same frame; cell_offsets/expand_char are pure functions of the
        # line text and tab width, so rebuilding them per display row made a
        # long line O(visible_rows x line_len) per frame (pr-review AC8).
        # Keyed by (document, content_version, logical_row, tab_width) so an
        # edit, a row switch, or a tab switch invalidates it; cells is copied
        # before the EOL padding append so the cached base stays pristine.
        self._line_expand_cache: tuple[
            object, int, int, int, list[str], list[int]
        ] | None = None
        # Repaint stamps: the document identity and buffer content version
        # last painted by :meth:`content_changed`.  :attr:`content_stale`
        # compares against them so the scheduler can skip unchanged panes.
        self._painted_doc: Document | None = None
        self._painted_version: int = -1
        # Git deletion rows clamped to the buffer's last row, cached by
        # (LineMarks identity, line_count): render_line used to rebuild the
        # set comprehension for every visible row of every frame.  LineMarks
        # is a frozen dataclass of frozensets, so identity keying cannot go
        # stale within one refresh generation (the service swaps in a new
        # object whenever the marks change).
        self._git_clamp_cache: tuple[LineMarks, int, frozenset[int]] | None = None

    # ------------------------------------------------------------ helpers

    @property
    def leaf(self) -> Leaf:
        """The pane-tree leaf rendered by this view."""
        return self.panes.leaf_by_id(self.leaf_id)

    @property
    @override
    def doc(self) -> Document:
        """The document bound to this pane (may differ from the active doc)."""
        return self.leaf.doc

    @property
    def buffer(self) -> TextBuffer:
        """The buffer of this pane's document."""
        return self.leaf.doc.buffer

    @property
    def is_active_view(self) -> bool:
        """Whether this view is the currently focused pane."""
        return self.panes.active_view is self

    def _cursor_anchor(self) -> tuple[Pos, Pos | None]:
        """Cursor/anchor to render: the live buffer for the active pane, the
        stored view state for inactive panes (independent cursors)."""
        buf = self.buffer
        if self.is_active_view:
            return buf.cursor, buf.anchor
        state = self.leaf.state_for(self.doc)
        return state.cursor, state.anchor

    def _selection(
        self, cursor: Pos, anchor: Pos | None
    ) -> tuple[Pos, Pos] | None:
        """Normalized (start, end) pair between *cursor* and *anchor*."""
        if anchor is None or anchor == cursor:
            return None
        return (min(anchor, cursor), max(anchor, cursor))

    def on_focus(self) -> None:
        """Report pane activation to the pane manager."""
        self.panes.notify_focus(self.leaf_id)

    def content_changed(self) -> None:
        """Call after any buffer mutation / document switch / theme change.

        Geometry and repaint only: syntax tokens are invalidated lazily by
        the document's content version in :meth:`_tokens_for`, so this is
        cheap for keys that merely move the cursor or scroll the view.
        """
        self._update_virtual_size()
        self.reveal_cursor()
        self.refresh()
        self._painted_doc = self.leaf.doc
        self._painted_version = self.buffer.content_version

    @property
    def content_stale(self) -> bool:
        """Whether this pane's content changed since its last repaint.

        Read-only query used by the scheduler (:meth:`Editor._refresh_views`)
        to gate inactive panes: ``True`` when the bound document identity
        changed (rebind / close) or the buffer's ``content_version`` moved
        past the version painted by the last :meth:`content_changed`.
        """
        return (
            self.leaf.doc is not self._painted_doc
            or self.buffer.content_version != self._painted_version
        )

    @override
    def on_mount(self) -> None:
        """Apply the active theme and register for theme-change updates."""
        # ScrollView.on_mount refreshes scrollbar visibility; skipping it
        # would defer the initial show/hide decision to the first resize.
        super().on_mount()
        # A structural reconcile (:only) can drop this leaf before its Mount
        # event is dispatched; painting then would assert in leaf_by_id.
        if self.panes.leaf_for(self.leaf_id) is None:
            return
        apply_slim_scrollbars(self)
        self._apply_theme()
        theme.attach(self, self._apply_theme)

    def on_unmount(self) -> None:
        """Detach from the theme broadcast (widgets own their painting)."""
        theme.detach(self)

    def _apply_theme(self) -> None:
        """Paint this view with the active theme (bg + scrollbar palette)."""
        self.styles.background = theme.active().bg
        apply_scrollbar_theme(self)
        self.content_changed()

    def _sync_wrap(self, text_w: int) -> tuple[bool, int]:
        """Refresh the wrap layout for the current buffer state and width.

        Reads the injected soft-wrap switch and hands the buffer's content
        version, *text_w*, the logical lines and the tab width to
        :meth:`WrapLayout.update`, which rebuilds its span table only when
        that cache key changed.  Returns ``(on, text_w)`` so callers branch
        on the effective switch state without a second callback call.
        """
        on = self._wrap_enabled()
        buf = self.buffer
        self._wrap.update(
            buf.content_version, text_w, buf.lines, buf.tab_width, on, self.doc
        )
        return (on, text_w)

    def _update_virtual_size(self) -> None:
        buf = self.buffer
        # Width tracks the scrollable content area so max_scroll_x stays 0:
        # horizontal movement is manual (scroll_col), not Textual scrolling.
        width = self.scrollable_content_region.width or self.size.width or 80
        on, _ = self._sync_wrap(self._text_width())
        # With soft wrap on, one logical line may paint as several display
        # rows, so the scrollable height is the display-row total; off
        # keeps one display row per logical line.
        height = self._wrap.display_count() if on else max(1, buf.line_count)
        self.virtual_size = Size(width, max(1, height))

    def on_resize(self) -> None:
        """Recompute the virtual (scrollable) size when the widget resizes."""
        self._update_virtual_size()

    def on_key(self, event: Key) -> None:
        """Forward the key to the editor's dispatcher while focused.

        The editor view is the end of the line for keyboard input: the event
        is stopped whether or not the key was consumed, so it never bubbles
        up to the application shell and gets dispatched a second time.
        """
        self.dispatch_key(event)
        event.stop()
        event.prevent_default()

    def buffer_pos_from_mouse(self, event: MouseEvent) -> Pos | None:
        """Map a mouse event over this view to a clamped buffer position.

        Same geometry the renderer uses in reverse: the widget-relative y is
        translated by the scroll offset into a display row, mapped through
        the wrap layout to the owning logical row (identity while soft wrap
        is off), the x by the gutter width and the manual horizontal scroll,
        then ``cell_to_char`` resolves the character column (tab /
        wide-glyph aware).  Gutter clicks clamp to column 0.  ``None`` for
        an empty buffer.
        """
        buf = self.buffer
        if buf.line_count == 0:
            return None
        on, text_w = self._sync_wrap(self._text_width())
        if not on:
            row = max(0, min(event.y + self.scroll_offset.y, buf.line_count - 1))
            cell = event.x - self.gutter_width() + self.scroll_col
            col = theme.cell_to_char(buf.lines[row], max(0, cell), buf.tab_width)
            return (row, col)
        display_row = max(
            0, min(event.y + self.scroll_offset.y, self._wrap.display_count() - 1)
        )
        span = self._wrap.display_to_logical(display_row)
        if span is None:
            return None
        if self._ensure_row is not None:
            version = buf.content_version
            self._ensure_row(span.logical_row)
            if buf.content_version != version:
                # Loading the chunk replaced placeholder rows and bumped the
                # content version: re-sync the span table and re-map this
                # display row before resolving the cell.
                self._sync_wrap(text_w)
                span = self._wrap.display_to_logical(display_row) or span
        cell = span.cell_start + (event.x - self.gutter_width())
        col = theme.cell_to_char(
            buf.lines[span.logical_row], max(0, cell), buf.tab_width
        )
        return (span.logical_row, col)

    def _is_pane_border(self, event: MouseEvent) -> bool:
        """True when the press lands on this view's pane-separator border
        (plan-b contract: the border cell belongs to PaneHost's drag)."""
        # Widget.classes is a frozenset: membership is exact-token, no
        # substring collisions (verified on Textual 8.2.8).
        return (
            ("pane-sep-v" in self.classes and event.x >= self.size.width - 1)
            or ("pane-sep-h" in self.classes and event.y >= self.size.height - 1)
        )

    def _forward_mouse(self, event: MouseEvent) -> None:
        """R10 analogue: stop only the events the dispatcher consumed."""
        if self.handle_mouse is not None and self.handle_mouse(event):
            event.stop()
            event.prevent_default()

    def on_mouse_down(self, event: MouseDown) -> None:
        if self._is_pane_border(event):
            return  # bubbles to PaneHost: separator drag owns this cell
        if event.button == LEFT_BUTTON:
            self.focus()  # on_focus -> notify_focus activates the pane
            if self.handle_mouse is not None and self.handle_mouse(event):
                self.capture_mouse()  # drags continue outside the bounds
                event.stop()
                event.prevent_default()
            # unconsumed: a bare return lets the MouseDown bubble to PaneHost
            # (MouseDown bubble=True, Textual 8.2.8) -- _forward_mouse here
            # would re-dispatch the same event to MouseFlows a second time
            return
        self._forward_mouse(event)

    def on_mouse_move(self, event: MouseMove) -> None:
        self._forward_mouse(event)

    def on_mouse_up(self, event: MouseUp) -> None:
        if event.button == LEFT_BUTTON:
            self.release_mouse()  # chording: other buttons keep the capture
        self._forward_mouse(event)

    def on_click(self, event: Click) -> None:
        """Double/triple click arrive as Click events with chain >= 2."""
        self._forward_mouse(event)

    def reveal_cursor(self) -> None:
        """Scroll the view so the cursor stays inside the visible area.

        Repaint is left to the calling path (``content_changed`` or
        ``refresh_ui``); this method only adjusts scroll offsets.  With
        soft wrap on, the cursor's logical row is mapped to its display row
        and only the vertical offset follows it (horizontal scrolling is
        disabled: ``scroll_col`` stays pinned to 0); with soft wrap off the
        manual horizontal scroll follows the cursor's cell as before.
        """
        buf = self.buffer
        row, col = self._cursor_anchor()[0]
        if not self.is_active_view:
            # the shared buffer may have shrunk since this pane's view state
            # was last captured -- clamp without mutating the stored state
            row = min(row, buf.line_count - 1)
            col = min(col, len(buf.lines[row]))
        on, text_w = self._sync_wrap(self._text_width())
        line = buf.lines[row]
        cell = theme.char_to_cell(line, col, buf.tab_width)
        # Follow the cursor only once it leaves the visible row window;
        # unconditionally scrolling here would pin it to the top row.
        view_h = max(1, self.size.height or 20)
        top = self.scroll_offset.y
        if on:
            self.scroll_col = 0
            display_row, _ = self._wrap.logical_to_display(row, cell)
            if display_row < top:
                self.scroll_to(y=display_row, animate=False)
            elif display_row >= top + view_h:
                self.scroll_to(y=display_row - view_h + 1, animate=False)
            return
        if cell < self.scroll_col:
            self.scroll_col = cell
        elif cell >= self.scroll_col + text_w:
            self.scroll_col = cell - text_w + 1
        self.scroll_col = max(0, self.scroll_col)
        if row < top:
            self.scroll_to(y=row, animate=False)
        elif row >= top + view_h:
            self.scroll_to(y=row - view_h + 1, animate=False)
        # No repaint here: every caller repaints afterwards (via
        # content_changed or refresh_ui), so refreshing twice would be a
        # redundant dirty mark.

    def move_display_line(
        self, direction: int, count: int = 1, select: bool = False
    ) -> None:
        """Move the cursor by *count* display rows in *direction* (vim gj/gk).

        With soft wrap on, the cursor's logical (row, cell) is mapped through
        :class:`WrapLayout` to a display row, shifted, then mapped back to a
        logical row plus a cell offset, so a motion can land on a continuation
        row (AC4).  The landing column preserves the cell offset inside the
        source span (clamped to the target span), mirroring vim's screen-column
        behavior across wrapped lines.  With wrap off the motion degenerates
        to a plain logical-row move, which is exactly vim's fallback when
        there is nothing to wrap.

        The active pane's live buffer cursor is moved; selection is handled
        by :meth:`TextBuffer.set_cursor`.  *select* keeps the anchor for a
        visual-mode motion (vim ``v`` followed by ``gj`` / ``gk``), matching
        the headless logical-row fallback's ``select`` flag.  Inactive panes
        are left untouched (a keymap motion always targets the focused view).
        """
        buf = self.buffer
        on, _ = self._sync_wrap(self._text_width())
        row, col = buf.cursor
        if not on:
            target = max(0, min(row + direction * count, buf.line_count - 1))
            buf.set_cursor((target, min(col, len(buf.lines[target]))), select=select)
            return
        line = buf.lines[row]
        cell = theme.char_to_cell(line, col, buf.tab_width)
        display_row, cell_in_span = self._wrap.logical_to_display(row, cell)
        total = self._wrap.display_count()
        target = max(0, min(display_row + direction * count, max(0, total - 1)))
        span = self._wrap.display_to_logical(target)
        if span is None:
            return
        target_line = buf.lines[span.logical_row]
        # Preserve the in-span cell offset (vim screen column), clamped to the
        # target span's window so a shorter continuation row never overshoots.
        target_cell = min(span.cell_start + cell_in_span, span.cell_end)
        target_col = theme.cell_to_char(target_line, target_cell, buf.tab_width)
        buf.set_cursor(
            (span.logical_row, min(target_col, len(target_line))), select=select
        )

    def page_delta(self, half: bool = False) -> int:
        """Rows per full page (or half page when *half* is set)."""
        return max(1, ((self.size.height or 20) // 2) if half else (self.size.height or 20))

    def screen_anchor(self, row: int, col: int) -> tuple[int, int]:
        """Return the viewport-relative ``(cell, display_row)`` of a logical
        buffer position, for anchoring popups (completion / hover).

        Both coordinates must be in the same units the renderer uses: with
        soft wrap on, vertical scroll offsets are display rows and a logical
        row may span many of them, so mapping must go through
        :meth:`WrapLayout.logical_to_display` (the cell column becomes the
        offset inside the owning span).  With wrap off this reduces to the
        legacy ``char_to_cell - scroll_col`` / ``row - scroll_offset.y``.
        """
        buf = self.buffer
        on, _ = self._sync_wrap(self._text_width())
        line = buf.lines[row] if row < buf.line_count else ""
        cell = theme.char_to_cell(line, col, buf.tab_width)
        if on:
            display_row, span_cell = self._wrap.logical_to_display(row, cell)
            return (span_cell, display_row - self.scroll_offset.y)
        return (cell - self.scroll_col, row - self.scroll_offset.y)

    def gutter_width(self) -> int:
        """Total gutter width: line number column + LSP diagnostic mark."""
        return max(3, len(str(self.buffer.line_count))) + 3

    def _text_width(self) -> int:
        """Text-area width in cells: widget width minus the gutter.

        Single source for the width handed to :meth:`_sync_wrap` and used
        by the render window, so every consumer feeds the wrap layout the
        same cache key component.
        """
        return max(1, (self.size.width or 80) - self.gutter_width())

    def _syntax_kinds(self, row: int, cell_count: int, offsets: list[int]) -> list[str | None]:
        """Per-cell syntax token kind (char ranges mapped to display cells).

        *offsets* is the char->cell prefix table built once by the caller
        (:meth:`render_line`), so each token boundary is an O(1) lookup.
        Indices are clamped to the line because the degraded stale-token
        reuse path (``_tokens_for``) can hand back boundaries past the end
        of the current text; ``char_to_cell`` clamped the same way.
        """
        last = len(offsets) - 1
        kinds: list[str | None] = [None] * cell_count
        for tok in self._tokens_for(row):
            cs = offsets[min(tok.start, last)]
            ce = offsets[min(tok.end, last)]
            for c in range(max(0, cs), min(ce, cell_count)):
                kinds[c] = tok.kind
        return kinds

    # -------------------------------------------------------------- render

    @override
    def render_line(self, y: int) -> Strip:
        """Render one visible row (welcome page, gutter, syntax, selection, cursor)."""
        t = theme.active()
        view_w = self.size.width or 80
        # Textual may schedule one final compositor render for an EditorView
        # whose leaf was already dropped by a structural reconcile (``:only``)
        # or app teardown -- between ``self.root`` being replaced and the old
        # widget actually unmounting, a timer tick can still reach
        # render_line. The pane tree no longer holds this leaf, so paint a
        # blank strip instead of tripping the leaf-lookup assertion.
        if self.panes.leaf_for(self.leaf_id) is None:
            return Strip([Segment(" " * view_w, Style(bgcolor=t.bg))])
        buf = self.buffer
        gutter_w = self.gutter_width()
        text_w = max(1, view_w - gutter_w)

        digits = gutter_w - 3
        segments: list[Segment] = []

        def fill_line(bg: str | None) -> None:
            segments.append(Segment(" " * view_w, Style(bgcolor=bg)))

        if self._welcome_active():
            return render_welcome_row(
                y, view_w, gutter_w, t,
                vim_keys=self.keymaps.name == "vim",
                cache=self._welcome_cache,
                data=self._welcome_snapshot(),
            )

        # Textual hands us the row relative to the visible widget region;
        # translate it into a display row via the scroll offset, then map
        # it through the wrap layout to the owning logical row and its
        # cell window (identity while soft wrap is off).
        y += self.scroll_offset.y
        on, _ = self._sync_wrap(text_w)
        span = self._wrap.display_to_logical(y)
        if span is None:
            fill_line(t.bg)
            return Strip(segments)
        logical_y = span.logical_row
        # Chunked documents: load the owning chunk before the row is read,
        # so a not-yet-filled row paints real content instead of blank.
        # The hook takes the LOGICAL row (AC7); loading it replaces
        # placeholder rows and bumps the content version, so the span
        # table is re-synced and this display row re-mapped before paint.
        if self._ensure_row is not None:
            version = buf.content_version
            self._ensure_row(logical_y)
            if buf.content_version != version:
                self._sync_wrap(text_w)
                span = self._wrap.display_to_logical(y)
                if span is None:
                    fill_line(t.bg)
                    return Strip(segments)
                logical_y = span.logical_row
        if logical_y >= buf.line_count:
            fill_line(t.bg)
            return Strip(segments)

        line = buf.lines[logical_y]
        # one cursor/anchor lookup and one diagnostics lookup per rendered
        # row: both used to be repeated per consumer (3x pane-tree walks and
        # 2x full diagnostic scans per row) and are now computed once here
        # and passed down to the gutter, underline and style passes.  The
        # char->cell prefix table is built once for the same reason: the
        # token/selection/diagnostic passes used to rescan the line prefix
        # per token via char_to_cell (O(tokens x len) per row per frame).
        cached = self._line_expand_cache
        if (
            cached is not None
            and cached[0] is self.doc
            and cached[1] == buf.content_version
            and cached[2] == logical_y
            and cached[3] == buf.tab_width
        ):
            cells_base, offsets = cached[4], cached[5]
        else:
            offsets = theme.cell_offsets(line, buf.tab_width)
            cells_base: list[str] = []
            for ch in line:
                theme.expand_char(ch, cells_base, buf.tab_width)
            self._line_expand_cache = (
                self.doc, buf.content_version, logical_y, buf.tab_width,
                cells_base, offsets,
            )
        cursor, anchor = self._cursor_anchor()
        cursor_row, cursor_col = cursor
        cells = list(cells_base)
        if logical_y == cursor_row and cursor_col == len(line):
            cells.append(" ")  # block cursor at end of line
        # extra multi-cursor points need the same padding: a point resting
        # on (y, len(line)) must own one visible block cell (issue IKKJHH)
        for point in buf.extra_cursors:
            if point[0] == logical_y and point[1] == len(line):
                cells.append(" ")
                break

        n_cells = len(cells)
        styles = [S_NORMAL] * (n_cells + 1)
        kinds = self._syntax_kinds(logical_y, n_cells + 1, offsets)
        line_diags = self.lsp.diagnostics_on_line(self.doc, logical_y)
        underlines = self._diagnostic_underlines(
            logical_y, line, n_cells + 1, line_diags, offsets
        )

        for start, end, sid in self._row_style_ranges(logical_y, line, cursor, anchor, offsets):
            for c in range(max(0, start), min(end, n_cells + 1)):
                if sid > styles[c]:
                    styles[c] = sid

        is_current = logical_y == cursor_row
        line_bg = t.surface if is_current else None

        # gutter
        line_error = any(d.is_error for d in line_diags)
        line_warn = any(d.is_warning for d in line_diags)
        if line_error:
            num_color, mark = t.red, "✖"
        elif line_warn:
            num_color, mark = t.yellow, "▲"
        else:
            mark = " "
            num_color = t.accent if is_current else t.fg_dim
        # the git change mark fills the blank diagnostic cell only (the
        # gutter is one mark cell wide: diagnostics win, never two marks).
        # A deleted line is gone from the buffer, so the service reports
        # the row after the gap; clamp it to the last row (EOF deletions).
        git_color = num_color
        if mark == " " and self._git_marks is not None:
            marks = self._git_marks(self.doc)
            if marks is not None:
                clamped = self._clamped_deleted(marks, buf.line_count)
                if logical_y in marks.added:
                    mark, git_color = "\u2503", t.green
                elif logical_y in marks.modified:
                    mark, git_color = "\u2503", t.yellow
                elif logical_y in clamped:
                    mark, git_color = "\u2503", t.orange
        # the line number only on the logical row's first display row;
        # continuation rows keep the number column blank (same width)
        if span.continuation == 0:
            num = str(logical_y + 1).rjust(digits)
        else:
            num = " " * digits
        num_style = Style(
            color=num_color, bold=is_current, bgcolor=line_bg or t.bg,
        )
        mark_style = Style(
            color=t.red if line_error else (t.yellow if line_warn else git_color),
            bgcolor=line_bg or t.bg, bold=True,
        )
        segments.append(Segment(" ", Style(bgcolor=line_bg or t.bg)))
        segments.append(Segment(num, num_style))
        segments.append(Segment(" ", Style(bgcolor=line_bg or t.bg)))
        segments.append(Segment(mark, mark_style))

        # text window: the span's cell window.  With soft wrap on each
        # display row paints its own span (scroll_col is pinned to 0);
        # with soft wrap off the span covers the whole line and the manual
        # horizontal scroll (scroll_col) windows it exactly as before.
        if on:
            start = span.cell_start
            end = span.cell_end
            if end == offsets[-1] and n_cells > end:
                # a block cursor resting on the line end appends one
                # padding cell; it rides the line's last display row.
                # Compare against the line's total CELL width (offsets[-1]),
                # not len(offsets)-1 (the character count): the two differ
                # for tabs and wide glyphs, and using the latter drops the
                # EOL block cursor whenever the line contains either.
                end = min(start + text_w, n_cells)
        else:
            start = self.scroll_col
            end = min(self.scroll_col + text_w, n_cells)
        used = 0
        for cell_idx in range(start, end):
            sid = styles[cell_idx]
            kind = kinds[cell_idx]
            ch = cells[cell_idx] if cell_idx < n_cells else " "
            style = self._cell_style(t, sid, kind, line_bg)
            if underlines[cell_idx] and sid != S_CURSOR:
                style += Style(underline=True)
            if ch:
                if (
                    cell_idx + 1 >= end
                    and cell_idx + 1 < n_cells
                    and not cells[cell_idx + 1]
                ):
                    # a wide glyph whose second column fell beyond the
                    # window's far edge: the glyph's Segment would paint
                    # 2 columns and overflow the Strip by one, so draw a
                    # blank replacement cell (the far-edge twin of the
                    # start-side handling below)
                    segments.append(Segment(" ", style))
                else:
                    # an empty cell is the second column of a wide glyph
                    # (expand_char): Rich already advanced 2 cells for the
                    # glyph itself, so emitting a space here would add a
                    # visible blank after every CJK/fullwidth character.
                    # The one exception is a wide glyph clipped by
                    # horizontal scroll at its first half: draw a blank
                    # replacement cell.
                    segments.append(Segment(ch, style))
            elif cell_idx == start and cell_idx > 0:
                segments.append(Segment(" ", style))
            used += 1
        # pad remainder
        pad = view_w - gutter_w - used
        if pad > 0:
            segments.append(Segment(" " * pad, Style(bgcolor=line_bg if is_current else t.bg)))
        return Strip(segments)

    # ------------------------------------------------------------- welcome

    def _welcome_active(self) -> bool:
        """Show the VS Code-style welcome page for an empty unnamed buffer.

        Besides the pristine-buffer condition the session-level
        ``welcome_visible`` flag must be set: it is on at startup only and is
        dismissed once the user creates a new buffer (``:enew``); ``:welcome``
        turns it back on.
        """
        doc = self.doc
        buf = self.buffer
        return (
            self.session.welcome_visible
            and doc.path is None
            and not doc.modified
            and buf.line_count == 1
            and buf.lines[0] == ""
        )

    def _welcome_snapshot(self) -> WelcomeData | None:
        """Current welcome data snapshot, probed at most once per second.

        The provider (sessions directory + MRU) is cheap enough for 1 Hz
        but not for the per-frame render; between probes the last snapshot
        is reused verbatim.  ``None`` when the view was built without a
        provider (hint-only page, legacy tests).
        """
        if self._welcome_data is None:
            return None
        now = monotonic()
        if self._welcome_snap is None or now - self._welcome_at >= _WELCOME_SNAPSHOT_INTERVAL:
            self._welcome_snap = self._welcome_data()
            self._welcome_at = now
        return self._welcome_snap

    def _welcome_lines(
        self, t: theme.Theme, *, vim_keys: bool = False
    ) -> list[WelcomeRow]:
        """Thin delegate to :func:`yate.editor_components.welcome.welcome_rows`.

        Kept as a method so the frozen test surface
        (:meth:`tests.test_app_render` welcome-cache assertions) keeps
        calling the widget; the cache dict object is this view's
        ``_welcome_cache``, so the identity semantics are unchanged.
        """
        return welcome_rows(
            t, vim_keys=vim_keys, cache=self._welcome_cache,
            data=self._welcome_snapshot(),
        )

    def _diagnostic_underlines(
        self,
        row: int,
        line: str,
        cell_count: int,
        diags: list[Diagnostic],
        offsets: list[int],
    ) -> list[bool]:
        """Per-cell underline flags contributed by *diags* on *row*.

        *diags* is the row's diagnostics as looked up once by the caller
        (:meth:`render_line` shares one lookup between this pass and the
        gutter marks); *offsets* is the shared char->cell prefix table.
        """
        flags = [False] * cell_count
        for d in diags:
            if d.start_row == d.end_row:
                cs, ce = d.start_col, d.end_col
            elif row == d.start_row:
                cs, ce = d.start_col, len(line)
            elif row == d.end_row:
                cs, ce = 0, d.end_col
            else:
                cs, ce = 0, len(line)
            start = offsets[max(0, min(cs, len(line)))]
            finish = offsets[max(0, min(ce, len(line)))]
            for c in range(max(0, start), min(finish, cell_count)):
                flags[c] = True
        return flags

    def _row_style_ranges(
        self,
        row: int,
        line: str,
        cursor: Pos,
        anchor: Pos | None,
        offsets: list[int],
    ) -> list[tuple[int, int, int]]:
        """Overlay style ranges (selection / matches / cursor) for *row*.

        *cursor* / *anchor* are the pane's cursor and anchor as looked up
        once by the caller (:meth:`render_line` shares one pane-tree walk
        between this pass and the cursor painting); *offsets* is the shared
        char->cell prefix table.
        """
        buf = self.buffer
        cursor_row, cursor_col = cursor
        ranges: list[tuple[int, int, int]] = []
        line_len = len(line)

        sel = self._selection(cursor, anchor)
        if sel is not None:
            (r1, c1), (r2, c2) = sel
            cs: int | None = None
            ce: int | None = None
            if r1 < row < r2:
                cs, ce = 0, line_len
            elif r1 == row == r2:
                cs, ce = c1, c2
            elif row == r1:
                cs, ce = c1, line_len
            elif row == r2:
                cs, ce = 0, c2
            if cs is not None and ce is not None and ce > cs:
                start = offsets[min(cs, line_len)]
                end = offsets[min(ce, line_len)]
                ranges.append((start, end, S_SELECTION))

        # Search state belongs to the active document; other panes showing
        # the same file would otherwise paint matches on wrong rows anyway.
        search = self.session.search
        if search.query and self.doc is self.session.doc:
            for i, match in self._matches_for_row(row, search):
                sid = S_MATCH_ACTIVE if i == search.index else S_MATCH
                ranges.append((
                    offsets[min(match.start, line_len)],
                    offsets[min(match.end, line_len)],
                    sid,
                ))

        if row == cursor_row:
            cell = offsets[min(cursor_col, line_len)]
            ranges.append((cell, cell + 1, S_CURSOR))

        # extra multi-cursor points paint their own block cursor on this
        # row; S_CURSOR is the highest overlay id, so the existing max
        # merge above wins over selection/match overlaps (issue IKKJHH)
        for point in buf.extra_cursors:
            if point[0] == row:
                cell = offsets[min(point[1], line_len)]
                ranges.append((cell, cell + 1, S_CURSOR))

        ranges.sort()
        return ranges

    def _matches_for_row(
        self, row: int, search: SearchEngine
    ) -> list[tuple[int, Match]]:
        """The search matches on *row*, from a per-row bucket cache.

        ``render_line`` asks for matches once per visible row per frame;
        scanning the full match list for every row is O(visible x total
        matches).  The buckets are rebuilt only when the match list object
        changes (:meth:`SearchEngine.update` assigns a fresh list), so an
        incremental-search keystroke pays one O(matches) pass per repaint.
        """
        cached = self._match_buckets
        if cached is None or cached[0] is not search.matches:
            buckets: dict[int, list[tuple[int, Match]]] = {}
            for i, match in enumerate(search.matches):
                buckets.setdefault(match.row, []).append((i, match))
            cached = (search.matches, buckets)
            self._match_buckets = cached
        return cached[1].get(row, [])

    def _clamped_deleted(self, marks: LineMarks, line_count: int) -> frozenset[int]:
        """Deletion rows clamped to the buffer's last row, memoized per marks.

        The gutter check is one membership probe per rendered row; the clamp
        (successor-row anchors fold onto the last row, EOF deletions) runs
        once per marks object instead of once per row per frame.
        """
        cached = self._git_clamp_cache
        if cached is not None and cached[0] is marks and cached[1] == line_count:
            return cached[2]
        clamped = frozenset(min(row, line_count - 1) for row in marks.deleted)
        self._git_clamp_cache = (marks, line_count, clamped)
        return clamped

    @staticmethod
    def _cell_style(t: theme.Theme, sid: int, kind: str | None, line_bg: str | None) -> Style:
        """Merge a syntax token kind with an overlay (selection/match/cursor)."""
        if sid == S_MATCH:
            return Style(bgcolor=t.match_bg, color=t.on_accent)
        if sid == S_MATCH_ACTIVE:
            return Style(bgcolor=t.match_active_bg, color=t.on_accent, bold=True)
        if sid == S_SELECTION:
            fg = t.syntax_color(kind) if kind is not None else t.fg
            return Style(bgcolor=t.selection_bg, color=fg)
        if sid == S_CURSOR:
            # explicit base bg keeps reverse video inside the theme palette
            # (None would swap with the terminal's own background)
            return Style(reverse=True, bold=True, bgcolor=t.bg)
        if kind is not None:
            # always fill with an explicit theme color: a None bgcolor would
            # let the terminal's own background bleed through, which clashes
            # with the gutter/padding painted in theme.bg when the terminal
            # profile uses a different background color
            return t.syntax_style(kind, bgcolor=line_bg or t.bg)
        return Style(color=t.fg, bgcolor=line_bg or t.bg)
