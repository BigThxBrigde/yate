"""Split panes (vim ``:split`` / ``:vsplit``): window tree manager + host.

The pane system mirrors vim's window/buffer split:

* a :class:`Leaf` is one editor window bound to one :class:`Document`;
* a :class:`Split` is a horizontal (top/bottom, ``:split``) or vertical
  (left/right, ``:vsplit``) arrangement of child nodes with fractional sizes;
* the same Document may be bound to several leaves, each keeping its own
  :class:`ViewState` (cursor, selection anchor and scroll position), which is
  what makes the two windows' cursors independent;
* text/undo/LSP state stays shared in the Document/Buffer. While a leaf is
  active its view state is mirrored onto the buffer (all edit code keeps
  working unchanged); focus switches capture/restore through
  :meth:`PaneManager.capture_active` / :meth:`PaneManager.apply_doc`.

:class:`PaneHost` is the thin Textual side: it builds one widget subtree per
model tree (``Horizontal``/``Vertical`` boxes containing :class:`EditorView`
leaves) and fully reconciles it after structural changes. Editor views are
deliberately cheap and disposable -- every durable state lives in the model.

The pure data model (:class:`Leaf`, :class:`Split`, :class:`Node`,
:class:`ViewState`, and the tree utility functions) lives in
:mod:`yate.session` (L1) -- it is UI-free state, so both this module and
:mod:`yate.editor_components.view` import it directly and no intermediate
type-only module is needed.
"""

from __future__ import annotations

from collections.abc import Callable
from itertools import count
from typing import NamedTuple, override

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.events import MouseDown, MouseMove, MouseUp
from textual.widget import Widget

from yate.editor_core.document import Document
from yate.editor_components.view import LEFT_BUTTON, EditorView
from yate.logs import tracing
from yate.paths import load_tcss
from yate.session import (
    MIN_FRACTION,
    RESIZE_STEP,
    Axis,
    EditorSession,
    Leaf,
    Node,
    Split,
    ViewState,
    find_axis_split,
    find_leaf,
    leaves,
    remove_node,
    replace_node,
)
from yate.session_snapshot import (
    NodeSpec,
    ViewStateSpec,
    restore_tree,
    tree_to_spec,
)


# ================================================================ manager

log = tracing.get_logger(__name__)


class PaneManager:
    """Owns the pane tree and mediates between the session and the widgets.

    The manager only needs the document session plus three editor callbacks
    (mounted state, pane-focus sync, explorer focus) -- all concrete.
    """

    def __init__(
        self,
        session: EditorSession,
        doc: Document,
        *,
        is_mounted: Callable[[], bool],
        after_pane_focus: Callable[[], None],
        focus_explorer: Callable[[], None],
    ) -> None:
        self.session = session
        self.is_mounted = is_mounted
        self.after_pane_focus = after_pane_focus
        self.focus_explorer = focus_explorer
        self._ids = count(1)
        first = Leaf(next(self._ids), doc)
        self.root: Node = first
        self.active: Leaf = first
        self.host: PaneHost | None = None
        #: Mounted views keyed by leaf id; rebuilt on every reconcile.
        self.views: dict[int, EditorView] = {}
        #: Leaves whose widget has a scroll restore in flight (S17): the
        #: registered view still reads back scroll placeholders until the
        #: retried restore lands, so :meth:`capture_active` must not
        #: persist what it reads meanwhile.  Maps leaf id -> owning view;
        #: a rebuild replaces the entry with the fresh view.
        self.pending_restores: dict[int, EditorView] = {}

    # ------------------------------------------------------------- lookups

    def attach(self, host: PaneHost) -> None:
        """Register the Textual host that reconciles the widget tree."""
        self.host = host
        log.debug("pane host attached")

    @property
    def leaf_count(self) -> int:
        """Number of leaves (editor windows) in the pane tree."""
        return len(leaves(self.root))

    @property
    def active_view(self) -> EditorView | None:
        """The active pane's mounted view, or ``None`` before it is built."""
        return self.views.get(self.active.id)

    def all_views(self) -> list[EditorView]:
        """Every mounted view, in pane-tree order."""
        return [view for leaf in leaves(self.root)
                if (view := self.views.get(leaf.id)) is not None]

    def views_for(self, doc: Document) -> list[EditorView]:
        """All mounted views bound to *doc*."""
        return [view for leaf in leaves(self.root)
                if leaf.doc is doc
                and (view := self.views.get(leaf.id)) is not None]

    def leaf_for(self, leaf_id: int) -> Leaf | None:
        """Non-asserting leaf lookup for render paths that must tolerate a
        leaf already dropped from the tree (a structural reconcile such as
        ``:only`` while a framework timer still paints the removed widget).
        :meth:`leaf_by_id` stays strict for code owning the live-view
        invariant (focus, keypress, active-view logic)."""
        return find_leaf(self.root, leaf_id)

    def leaf_by_id(self, leaf_id: int) -> Leaf:
        """Return the pane-tree leaf with *leaf_id*, asserting it is live."""
        leaf = find_leaf(self.root, leaf_id)
        # the id always comes from a live EditorView built from this tree
        assert leaf is not None, f"pane leaf {leaf_id} not found"
        return leaf

    def make_leaf(
        self, doc: Document, *, inherit: Leaf | None = None
    ) -> Leaf:
        """Create a leaf; optionally clone one document's view state
        (``:split`` without arguments opens at the same cursor position)."""
        leaf = Leaf(next(self._ids), doc)
        if inherit is not None:
            state = inherit.states.get(doc.uid)
            if state is not None:
                leaf.states[doc.uid] = ViewState(
                    cursor=state.cursor,
                    anchor=state.anchor,
                    scroll_col=state.scroll_col,
                    scroll_row=state.scroll_row,
                )
        return leaf

    # ------------------------------------------------- active/state syncing

    def _clamp(self, doc: Document, pos: tuple[int, int]) -> tuple[int, int]:
        buf = doc.buffer
        row = max(0, min(pos[0], buf.line_count - 1))
        col = max(0, min(pos[1], len(buf.lines[row])))
        return (row, col)

    def capture_active(self) -> None:
        """Persist the buffer cursor/anchor and the widget scroll into the
        active leaf's view state (call before changing active document)."""
        leaf = self.active
        buf = leaf.doc.buffer
        state = leaf.state_for(leaf.doc)
        state.cursor = buf.cursor
        state.anchor = buf.anchor
        view = self.views.get(leaf.id)
        if view is not None and view.virtual_size.height > 0:
            # An unmeasured view (freshly rebuilt, layout not run yet) reads
            # back scroll origin placeholders while a pending restore still
            # holds the real position (S17); capturing them would clobber
            # the saved state with zeros.  The same placeholders linger one
            # refresh cycle past the first layout (the deferred _scroll_to
            # has not run yet), so a restore still registered for this leaf
            # blocks the capture too.
            if view.leaf_id in self.pending_restores:
                return
            state.scroll_col = view.scroll_col
            state.scroll_row = view.scroll_offset.y

    def apply_doc(self, leaf: Leaf) -> None:
        """Make *leaf*'s document the active one: index, buffer cursor and
        scroll all follow the leaf's stored view state."""
        doc = leaf.doc
        self.active = leaf
        state = leaf.state_for(doc)
        buf = doc.buffer
        buf.cursor = self._clamp(doc, state.cursor)
        state.cursor = buf.cursor
        buf.anchor = (
            self._clamp(doc, state.anchor) if state.anchor is not None else None
        )
        state.anchor = buf.anchor
        if doc in self.session.docs:
            self.session.index = self.session.docs.index(doc)
        view = self.views.get(leaf.id)
        if view is not None:
            if self.host is not None:
                # Layout-aware restore: retry until the (possibly rebuilt)
                # view has been measured, so the scroll survives (S17).
                self.host.restore_scroll(view, state)
            else:
                view.scroll_col = state.scroll_col
                view.scroll_to(y=state.scroll_row, animate=False)

    def notify_focus(self, leaf_id: int) -> None:
        """EditorView.on_focus hook: switch the active pane."""
        if not self.is_mounted():
            return
        leaf = find_leaf(self.root, leaf_id)
        if leaf is None:
            # A late focus event can arrive after its pane was closed.
            return
        if leaf is self.active:
            return
        log.debug("pane focus: leaf=%d", leaf_id)
        self.capture_active()
        self.apply_doc(leaf)
        self.after_pane_focus()

    def show_doc(self, leaf: Leaf, doc: Document) -> None:
        """Bind *doc* into *leaf* (file open / tab cycle), restoring the
        per-(leaf, doc) view state."""
        if leaf.doc is not doc:
            log.debug("pane shows doc: leaf=%d doc=%s", leaf.id, doc.path)
            if leaf is self.active:
                self.capture_active()
            leaf.doc = doc
        if leaf is self.active:
            self.apply_doc(leaf)

    def document_closed(self, closed: Document, fallback: Document) -> None:
        """Rebind every leaf showing *closed* to *fallback* (``:bd``)."""
        for leaf in leaves(self.root):
            if leaf.doc is closed:
                log.debug(
                    "pane rebound: leaf=%d %s -> %s",
                    leaf.id, closed.path, fallback.path,
                )
                leaf.doc = fallback
        if self.active.doc is fallback:
            self.apply_doc(self.active)

    # -------------------------------------------------------- structure ops

    async def split_active(
        self, axis: Axis, doc: Document | None = None
    ) -> Leaf:
        """Split the active leaf; focus moves to the new leaf (vim)."""
        self.capture_active()
        source = self.active
        if doc is None or doc is source.doc:
            new_leaf = self.make_leaf(source.doc, inherit=source)
        else:
            new_leaf = self.make_leaf(doc)
        split = Split(axis, [source, new_leaf], [0.5, 0.5])
        self.root = replace_node(self.root, source, split)
        self.active = new_leaf
        log.info("pane split (%s): new leaf=%d doc=%s", axis, new_leaf.id, new_leaf.doc.path)
        if self.host is not None:
            await self.host.reconcile(new_leaf)
        # Same document: cloned cursor state keeps the new pane at the same
        # position; another document: its stored (or fresh) state is applied.
        self.apply_doc(new_leaf)
        if self.host is not None:
            self.after_pane_focus()
        return new_leaf

    async def close_active(self) -> bool:
        """Close the active leaf. ``False`` when it is the only one (the
        caller then handles app quit / tab close)."""
        ordered = leaves(self.root)
        if len(ordered) == 1:
            return False
        index = ordered.index(self.active)
        following = (
            ordered[index + 1]
            if index + 1 < len(ordered)
            else ordered[index - 1]
        )
        new_root = remove_node(self.root, self.active)
        # not the last leaf (guarded above), so the tree still exists
        assert new_root is not None
        closed_id = self.active.id
        self.root = new_root
        self.active = following
        log.info(
            "pane closed: leaf=%d -> leaf=%d (remaining=%d)",
            closed_id, following.id, len(leaves(self.root)),
        )
        if self.host is not None:
            await self.host.reconcile(following)
        self.apply_doc(following)
        self.after_pane_focus()
        return True

    async def only_active(self) -> None:
        """Close every other leaf (``:only``); documents stay open."""
        if self.leaf_count == 1:
            return
        keep = self.active
        self.capture_active()
        self.root = keep
        log.info("panes reduced to leaf=%d (:only)", keep.id)
        if self.host is not None:
            await self.host.reconcile(keep)
        self.apply_doc(keep)
        self.after_pane_focus()

    # ---------------------------------------------------- session snapshot

    def snapshot(
        self, doc_index: Callable[[Document], int | None]
    ) -> tuple[NodeSpec, int] | None:
        """Capture the tree as a serializable spec; ``None`` prunes the save.

        Captures the active leaf's live cursor/scroll first (the same
        :meth:`capture_active` every pane switch uses), then walks the model
        tree through :func:`yate.session_snapshot.tree_to_spec`.  *doc_index*
        supplies the serializable doc index for each leaf document -- the
        caller owns the numbering, so its saved doc list and the tree
        indexes stay aligned even when pathless documents sit in the session
        list.  Any leaf whose ``doc_index`` is ``None`` (pathless welcome
        page, ``:enew``) prunes the whole snapshot -- the caller keeps its
        current session rather than persisting a shape the user never saw.
        The ordinal is the active leaf's position in ``leaves()`` order.
        """
        self.capture_active()
        spec = tree_to_spec(self.root, doc_index=doc_index, state_of=self._state_of)
        if spec is None:
            return None
        return (spec, leaves(self.root).index(self.active))

    def restore(
        self,
        spec: NodeSpec,
        active_ordinal: int,
        resolve_doc: Callable[[int], Document | None],
    ) -> bool:
        """Swap the model tree to the one *spec* describes; ``False`` degrades.

        Assembles through :func:`yate.session_snapshot.restore_tree`, minting
        leaf ids from this manager's allocator so restored ids never collide
        with the ones the live tree already handed out.  The active leaf is
        clamped onto *active_ordinal*; the caller rebuilds the widgets
        afterwards (``PaneHost.reconcile`` + ``apply_doc``, the same sequence
        :meth:`split_active` uses).  ``False`` (a doc the resolver cannot
        supply) leaves the current tree untouched.
        """
        restored = restore_tree(spec, resolve_doc, next_id=lambda: next(self._ids))
        if restored is None:
            return False
        tree, ordered = restored
        self.root = tree
        ordinal = min(max(active_ordinal, 0), len(ordered) - 1)
        self.active = ordered[ordinal]
        log.info(
            "pane tree restored: %d leaves, active leaf=%d",
            len(ordered), self.active.id,
        )
        return True

    def _state_of(self, leaf: Leaf, doc: Document) -> ViewStateSpec:
        """Serializable view state of *leaf* showing *doc* (read-only).

        Mirrors :meth:`yate.session.Leaf.state_for` semantics without
        writing: a leaf that never showed *doc* falls back to the buffer's
        live cursor/anchor instead of materializing a state entry.
        """
        state = leaf.states.get(doc.uid)
        if state is None:
            state = ViewState(cursor=doc.buffer.cursor, anchor=doc.buffer.anchor)
        return ViewStateSpec(
            cursor=state.cursor,
            anchor=state.anchor,
            scroll_col=state.scroll_col,
            scroll_row=state.scroll_row,
        )

    # ------------------------------------------------------------ movement

    def focus_direction(self, direction: str) -> bool:
        """Focus the geometrically nearest pane in h/j/k/l direction.

        ``False`` when no editor pane lies that way (the caller may focus
        the explorer for ``h``).
        """
        view = self.active_view
        if view is None:
            return False
        ordered = leaves(self.root)
        if len(ordered) == 1:
            return False
        ax_f, ay_f = view.region.center
        ax, ay = int(ax_f), int(ay_f)
        best: Leaf | None = None
        best_score: tuple[int, int] | None = None
        for leaf in ordered:
            if leaf is self.active:
                continue
            other = self.views.get(leaf.id)
            if other is None or not other.display:
                continue
            cx_f, cy_f = other.region.center
            cx, cy = int(cx_f), int(cy_f)
            along: int
            cross: int
            if direction == "h" and cx < ax:
                along, cross = ax - cx, abs(cy - ay)
            elif direction == "l" and cx > ax:
                along, cross = cx - ax, abs(cy - ay)
            elif direction == "j" and cy > ay:
                along, cross = cy - ay, abs(cx - ax)
            elif direction == "k" and cy < ay:
                along, cross = ay - cy, abs(cx - ax)
            else:
                continue
            score = (cross, along)
            if best_score is None or score < best_score:
                best_score, best = score, leaf
        if best is None:
            return False
        target = self.views.get(best.id)
        if target is None:
            return False
        target.focus()
        return True

    def cycle_focus(self, *, explorer_focused: bool) -> None:
        """``ctrl+w ctrl+w``: explorer -> active editor -> next pane -> ... ->
        explorer round-robin."""
        if explorer_focused:
            view = self.active_view
            if view is not None:
                view.focus()
            return
        ordered = leaves(self.root)
        index = ordered.index(self.active)
        if index + 1 < len(ordered):
            next_view = self.views.get(ordered[index + 1].id)
            if next_view is not None:
                next_view.focus()
                return
        self.focus_explorer()

    # -------------------------------------------------------------- sizing

    def resize(self, axis: Axis, sign: int) -> bool:
        """Grow (sign=1) / shrink (sign=-1) the active pane along *axis*."""
        found = find_axis_split(self.root, self.active, axis)
        if found is None:
            return False
        split, index = found
        neighbor = index + 1 if index + 1 < len(split.children) else index - 1
        if sign > 0:
            room = split.sizes[neighbor] - MIN_FRACTION
            if room <= 0:
                return False
            step = min(RESIZE_STEP, room)
            split.sizes[index] += step
            split.sizes[neighbor] -= step
        else:
            room = split.sizes[index] - MIN_FRACTION
            if room <= 0:
                return False
            step = min(RESIZE_STEP, room)
            split.sizes[index] -= step
            split.sizes[neighbor] += step
        if self.host is not None:
            self.host.apply_sizes()
        return True

    def resize_fractions(self, split: Split, index: int, delta: float) -> bool:
        """Transfer *delta* fraction between child *index* and its neighbor.

        Drag-resize primitive behind the separator gesture: *delta* is the
        pointer travel converted to fraction units.  The transfer is clamped
        so both slots keep at least MIN_FRACTION (pinned at the boundary
        instead of refusing, so a long drag parks at the limit); ``False``
        when nothing moved.
        """
        neighbor = index + 1 if index + 1 < len(split.children) else index - 1
        if delta > 0:
            delta = min(delta, split.sizes[neighbor] - MIN_FRACTION)
        else:
            delta = max(delta, -(split.sizes[index] - MIN_FRACTION))
        if delta == 0.0:
            return False
        split.sizes[index] += delta
        split.sizes[neighbor] -= delta
        if self.host is not None:
            self.host.apply_sizes()
        return True

    def equalize(self) -> None:
        """Reset every split to equal fractions (``ctrl+w =``)."""
        def _even(node: Node) -> None:
            if isinstance(node, Split):
                node.sizes = [1.0 / len(node.children)] * len(node.children)
                for child in node.children:
                    _even(child)

        _even(self.root)
        if self.host is not None:
            self.host.apply_sizes()


# ============================================================== Textual host


class _SepDrag(NamedTuple):
    """Active separator drag: everything one move event needs.

    The ``box`` from the ``_separator_hit`` four-tuple is kept here so
    ``on_mouse_move`` never re-walks ``_split_boxes`` (plan-b: one
    hit-test return, reused for the whole drag).
    """

    box: Widget
    split: Split
    #: Child position inside the split (``tuple.index`` would clash with
    #: a bare ``index`` field on a NamedTuple).
    child_index: int
    axis: str
    last: int


class PaneHost(Widget):
    """Renders the :class:`PaneManager` tree and reconciles on changes."""

    DEFAULT_CSS = load_tcss("pane-host.tcss")

    def __init__(self, manager: PaneManager, make_view: Callable[[int], EditorView]) -> None:
        super().__init__()
        self.manager = manager
        #: Builds the widget of one leaf (wired by the editor: it owns the
        #: view's collaborators).
        self.make_view = make_view
        #: (box widget, model Split) pairs recorded by _build; the separator
        #: hit-test walks this mapping (reconcile clears it on rebuild).
        self._split_boxes: list[tuple[Widget, Split]] = []
        #: Active separator drag record, ``None`` while idle.
        self._drag: _SepDrag | None = None
        manager.attach(self)

    #: Refresh cycles a scroll restore may take to land before giving up
    #: (unmeasured views read back scroll placeholders; see
    #: :meth:`restore_scroll`).
    _RESTORE_ATTEMPTS: int = 8

    def restore_scroll(
        self, view: EditorView, state: ViewState, attempts: int = 0
    ) -> None:
        """Apply a leaf's saved scroll to its widget (S17).

        A scroll issued before the widget's first layout is silently
        clamped to the origin by Textual: the deferred ``_scroll_to``
        still sees an empty ``virtual_size``, so a freshly rebuilt pane
        reads back 0 no matter what was requested.  The restore therefore
        retries on the next refresh cycle until the view has been measured
        *and* the scroll has actually landed (the offset matches the
        target, clamped to the scrollable range -- it lags one cycle
        behind :attr:`virtual_size` because ``scroll_to`` itself defers
        ``_scroll_to``).  While the restore is in flight the leaf stays in
        :attr:`PaneManager.pending_restores`, blocking scroll captures of
        the placeholder readings.  A later reconcile replaces the widget
        and the unmounted copy stops its message pump, which ends any
        pending retry.
        """
        self.manager.pending_restores[view.leaf_id] = view
        view.scroll_col = state.scroll_col
        view.scroll_to(y=state.scroll_row, animate=False)
        if view.is_mounted and view.virtual_size.height > 0:
            landed = view.scroll_offset.y == min(
                state.scroll_row, max(0, view.max_scroll_y)
            )
        else:
            landed = state.scroll_row == 0
        if (
            landed
            or attempts >= self._RESTORE_ATTEMPTS
            or not view.is_mounted
        ):
            if self.manager.pending_restores.get(view.leaf_id) is view:
                del self.manager.pending_restores[view.leaf_id]
            return
        self.call_after_refresh(self.restore_scroll, view, state, attempts + 1)

    def on_mount(self) -> None:
        """Re-apply fractional sizes now that the parent is mounted."""
        # compose() built the tree before mount; fractional sizes only
        # resolve correctly against a mounted parent, so re-apply them.
        self.apply_sizes()

    @override
    def compose(self) -> ComposeResult:
        """Build the widget tree mirroring the pane model root."""
        yield self._build(self.manager.root)

    def _build(self, node: Node) -> Widget:
        if isinstance(node, Leaf):
            view = self.make_view(node.id)
            self.manager.views[node.id] = view
            return view
        box_cls = Vertical if node.axis == "horizontal" else Horizontal
        children = [self._build(child) for child in node.children]
        sep = "pane-sep-h" if node.axis == "horizontal" else "pane-sep-v"
        for child in children[:-1]:
            child.add_class(sep)
        box = box_cls(*children, classes="pane-box")
        self._split_boxes.append((box, node))
        self._style_split(box, node)
        return box

    def _style_split(self, box: Widget, split: Split) -> None:
        """Apply fractional sizes to the immediate children of a split."""
        horizontal_box = split.axis == "horizontal"
        children = list(box.children)
        for child, fraction in zip(children, split.sizes):
            pct = f"{fraction * 100:.3f}%"
            if horizontal_box:
                child.styles.height = pct
            else:
                child.styles.width = pct

    async def reconcile(self, focus: Leaf) -> None:
        """Rebuild the whole widget subtree from the model tree.

        # TODO(perf): full rebuild destroys and recreates every widget on
        # structural changes (split/close/only).  A diff-based approach that
        # reuses unchanged :class:`EditorView` instances would avoid the
        # layout thrash for large pane trees.  Currently acceptable because
        # split operations are infrequent and EditorView construction is
        # cheap -- revisit once pane counts exceed ~8.
        """
        self.manager.views.clear()
        self._split_boxes.clear()
        for child in list(self.children):
            await child.remove()
        await self.mount(self._build(self.manager.root))
        # Fractional sizes assigned before mount resolve against an unknown
        # parent and come out wrong (panes end up off-screen), so re-apply
        # them now that the widgets are mounted.
        self.apply_sizes()
        # restore each pane's saved scroll before handing focus over.
        # The focus leaf is skipped on purpose: every caller applies the
        # focused document right after the reconcile (apply_doc restores
        # its scroll together with the buffer cursor), so restoring it here
        # too would redo the same work twice.  Non-focused leaves have no
        # such follow-up and keep their restore here.  Both paths go
        # through restore_scroll, which retries until the rebuilt views
        # have been laid out -- a plain scroll_to at this point would be
        # discarded by Textual (S17).
        for leaf in leaves(self.manager.root):
            if leaf is focus:
                continue
            view = self.manager.views.get(leaf.id)
            state = leaf.states.get(leaf.doc.uid)
            if view is not None and state is not None:
                self.restore_scroll(view, state)
        target = self.manager.views.get(focus.id)
        if target is not None:
            target.focus()

    def apply_sizes(self) -> None:
        """Re-apply fractional sizes without a structural rebuild."""
        root_child = next(iter(self.children), None)
        if root_child is not None:
            self._apply_sizes(self.manager.root, root_child)

    def _apply_sizes(self, node: Node, widget: Widget) -> None:
        if isinstance(node, Leaf):
            return
        for child, child_widget, fraction in zip(
            node.children, widget.children, node.sizes
        ):
            pct = f"{fraction * 100:.3f}%"
            if node.axis == "horizontal":
                child_widget.styles.height = pct
            else:
                child_widget.styles.width = pct
            self._apply_sizes(child, child_widget)

    # ------------------------------------------------- separator drag-resize

    def _separator_hit(self, x: int, y: int) -> tuple[Widget, Split, int, str] | None:
        """Hit-test separator border cells; (box, split, child index, axis)."""
        for box, split in self._split_boxes:
            children = list(box.children)
            for i in range(len(children) - 1):
                region = children[i].region
                if split.axis == "vertical":
                    if (
                        region.x + region.width - 1 == x
                        and region.y <= y < region.y + region.height
                    ):
                        return (box, split, i, "vertical")
                elif (
                    region.y + region.height - 1 == y
                    and region.x <= x < region.x + region.width
                ):
                    return (box, split, i, "horizontal")
        return None

    def on_mouse_down(self, event: MouseDown) -> None:
        """Start a separator drag when the press lands on a divider border."""
        if event.button != LEFT_BUTTON:
            return
        hit = self._separator_hit(event.screen_x, event.screen_y)
        if hit is None:
            return
        box, split, index, axis = hit
        self._drag = _SepDrag(
            box, split, index, axis,
            event.screen_x if axis == "vertical" else event.screen_y,
        )
        self.capture_mouse()
        event.stop()
        event.prevent_default()

    def on_mouse_move(self, event: MouseMove) -> None:
        """Convert pointer travel to a fraction transfer (live resize)."""
        if self._drag is None or event.button != LEFT_BUTTON:
            return
        drag = self._drag
        pos = event.screen_x if drag.axis == "vertical" else event.screen_y
        delta_cells = pos - drag.last
        self._drag = drag._replace(last=pos)
        if delta_cells == 0:
            return
        span = (
            drag.box.region.width if drag.axis == "vertical"
            else drag.box.region.height
        )
        if span <= 0:
            return
        if self.manager.resize_fractions(
            drag.split, drag.child_index, delta_cells / span
        ):
            event.stop()

    def on_mouse_up(self, event: MouseUp) -> None:
        """End the separator drag."""
        # Same button gate as on_mouse_move: releasing a different button
        # must not terminate an in-flight left-button separator drag.
        if self._drag is None or event.button != LEFT_BUTTON:
            return
        self._drag = None
        self.release_mouse()
        event.stop()

    def cancel_drag(self) -> None:
        """Forget an in-flight separator drag.

        ``:set support_mouse off`` mid-drag closes the app gate, so the
        MouseUp that would normally end the drag never arrives; the editor
        calls this from its ``cancel_mouse_state`` sweep instead.
        """
        self._drag = None
        self.release_mouse()  # guarded no-op unless this host holds it
