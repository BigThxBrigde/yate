"""The text buffer: lines, cursor, selection, mutations and undo/redo.

The buffer is deliberately free of any terminal/UI code.  Positions are
``(row, col)`` tuples where *col* is a character index on the row (the view
layer is responsible for turning tabs and wide characters into cells).

Chunked documents carry a *locked* buffer: every user-facing mutation is a
silent no-op while the chunked flows fill real content on demand and track
it as merged loaded-row intervals (see :meth:`fill_lines` /
:meth:`rows_loaded`).
"""

from __future__ import annotations

import bisect
import threading
from dataclasses import dataclass, field

from yate.editor_core.indentation import (
    CLOSERS,
    indent_unit,
    is_pair_of,
    opens_block,
    pair_for,
    rules_for,
)
from yate.editor_core.words import next_word_start, prev_word_start, word_end
from yate.logs import tracing

Pos = tuple[int, int]

log = tracing.get_logger(__name__)


class BufferReadOnlyError(Exception):
    """Raised when a mutation is attempted on a read-only :class:`TextBuffer`.

    The read-only flag lives on the buffer (``read_only``) so every write
    path -- typing, vim operators, actions, completion acceptance, search
    replace, extensions -- funnels through the same guarded public mutation
    methods and fails with this single exception type.
    """


#: Maximum undo steps kept in memory.  Each step stores only the changed
#: row intervals, so an unbounded stack would still grow without limit on
#: large documents; oldest steps are dropped once the cap is reached (like
#: most editors).
MAX_UNDO_STEPS: int = 1000


@dataclass
class _Snapshot:
    lines: tuple[str, ...]
    cursor: Pos
    anchor: Pos | None
    #: Multi-cursor points captured with the lines (empty = single cursor).
    extra_cursors: tuple[Pos, ...] = ()


@dataclass
class _Delta:
    """One row-interval replacement: the ``old`` rows at ``top`` became ``new``.

    ``top`` is a row index in the document state the delta was recorded in;
    undo/redo apply deltas in reverse/forward order respectively, so the
    indices always line up with the document being rewound/replayed.
    """

    top: int
    old: list[str]
    new: list[str]


@dataclass
class _Edit:
    """One undo step: a list of row-interval deltas plus cursor states.

    Coalesced typing folds several deltas into one step (all applied or
    reverted together).  :attr:`weight` is the number of line-change commits
    folded into the step; :attr:`content_edits` is adjusted by that amount
    on undo/redo so the counter stays aligned with the actual number of
    reverted changes even across coalescing.
    """

    kind: str  # "char" coalesces with adjacent typing/deletion, "step" does not
    weight: int = 1
    deltas: list[_Delta] = field(default_factory=list[_Delta])
    cursor_before: Pos = (0, 0)
    cursor_after: Pos = (0, 0)
    anchor_before: Pos | None = None
    anchor_after: Pos | None = None
    extra_before: tuple[Pos, ...] = ()
    extra_after: tuple[Pos, ...] = ()


@dataclass
class _Pending:
    """Accumulator for the logical edit currently being recorded.

    Invariant while it is open: the current line list equals the line list
    at :meth:`TextBuffer._begin` time with rows ``[top, old-end)`` replaced
    by rows ``[top, bot]`` (all indices in *current* coordinates; ``bot``
    may sit below ``top`` for a pure row deletion).  ``old`` holds the
    original content of the replaced rows.  Primitives extend the region
    outward; rows between extensions were never mutated, so their current
    content *is* their original content.
    """

    cursor: Pos
    anchor: Pos | None
    extra: tuple[Pos, ...]
    #: Region top row in current coordinates.
    top: int = 0
    #: Region bottom row in current coordinates (inclusive; ``< top`` = empty).
    bot: int = -1
    #: Original content of the replaced rows.
    old: list[str] = field(default_factory=list[str])


class TextBuffer:
    """A mutable, undoable multi-line text buffer.

    A *locked* buffer (``locked = True``) is the structural write lock for
    chunked read-only documents: user-facing mutations return silently
    without touching lines or cursors, while the chunked flows fill real
    content through :meth:`fill_lines` / :meth:`extend_placeholders`
    (which ignore the lock).  The one exception is :meth:`paste`, which
    raises through the read-only guard instead -- for a chunked document
    (always ``read_only`` too) the effect for the user is the same: the
    mutation is refused either way.
    """

    def __init__(
        self,
        text: str = "",
        *,
        tab_width: int = 4,
        use_spaces: bool = True,
        read_only: bool = False,
    ) -> None:
        self.lines: list[str] = text.split("\n") if text else [""]
        self.cursor: Pos = (0, 0)
        self.anchor: Pos | None = None
        #: Additional multi-cursor points (issue IKKJHH).  Empty list = the
        #: regular single-cursor behaviour everywhere.  Points are bare
        #: ``(row, col)`` cursors without anchors -- multi-cursor selections
        #: are a non-goal -- and the primary cursor stays :attr:`cursor`, so
        #: every existing consumer keeps working unchanged.
        self.extra_cursors: list[Pos] = []
        self.tab_width = tab_width
        self.use_spaces = use_spaces
        # When True every public mutation raises ``BufferReadOnlyError``;
        # cursor/selection movement stays allowed (browsing a read-only
        # buffer must keep working).
        self.read_only = read_only
        # Structural write lock for chunked read-only documents: when True
        # every user-facing mutation is a silent no-op (no exception) --
        # only the chunked fill primitives below may touch the lines.
        self.locked: bool = False
        # Loaded-row interval table for chunked documents: parallel arrays
        # ``[s0, s1, ...)`` / ``[e0, e1, ...)`` of merged, disjoint, ordered
        # half-open intervals of rows holding real (non-placeholder)
        # content.  :meth:`rows_loaded` probes them with one bisect
        # (O(log k)), so a far jump into a chunked document costs a lookup
        # instead of reading every chunk between the fill watermark and
        # the target row.
        self._loaded_starts: list[int] = []
        self._loaded_ends: list[int] = []
        # Guards the loaded-interval table: fills mutate it and
        # :meth:`rows_loaded` reads it under the same reentrant lock, so a
        # probe never sees a half-spliced table.  The line list itself is
        # *not* covered -- every ``lines`` mutation and every render must
        # stay on the event loop thread (the scan worker only touches the
        # chunked index off-loop).
        self._fill_lock = threading.RLock()
        self.register: str = ""  # internal yank/clipboard register
        #: Explicit ``"a``-``"z`` registers (vim named registers).  Purely
        #: internal storage -- they never mirror the system clipboard.
        self.named_registers: dict[str, str] = {}
        self._undo: list[_Edit] = []
        self._redo: list[_Edit] = []
        # Accumulator for the logical edit in progress (see :meth:`_begin`).
        self._pend: _Pending | None = None
        # Inclusive row range edited since the last :meth:`take_dirty_range`
        # call (None = nothing pending).  Multiple edits merge by union; the
        # range feeds the highlight diff (plan P2-API) so re-tokenization
        # can be limited to the rows that actually changed.
        self._dirty_top: int | None = None
        self._dirty_bottom: int = 0
        # Bumped whenever the textual content (not just the cursor or
        # selection) changes; the view uses it to invalidate highlight
        # tokens without re-tokenizing on every cursor-movement key.
        self.content_version: int = 0
        # Number of content-changing commits since buffer creation (undo
        # decrements, redo increments).  ``Document.modified`` compares this
        # against the value recorded at the last save: O(1) dirty tracking
        # that stays exact across undo/redo, unlike a full-text diff.
        self.content_edits: int = 0
        # Desired column for vertical movement (vim/VS Code semantics):
        # consecutive up/down motions remember the column the cursor started
        # from, so crossing a shorter line does not permanently pull the
        # cursor to that line's end.  Cleared by any horizontal move, edit
        # or explicit cursor positioning (see :meth:`set_cursor`).
        self._goal_col: int | None = None

    # ------------------------------------------------------------------ state

    def _ensure_writable(self) -> None:
        """Raise :class:`BufferReadOnlyError` unless the buffer is writable."""
        if self.read_only:
            raise BufferReadOnlyError("buffer is read-only")

    @property
    def row(self) -> int:
        """Return the cursor's row index (0-based)."""
        return self.cursor[0]

    @property
    def col(self) -> int:
        """Return the cursor's column index (character offset on the row)."""
        return self.cursor[1]

    @property
    def line_count(self) -> int:
        """Return the number of lines in the buffer."""
        return len(self.lines)

    def line(self, row: int) -> str:
        """Return the text of *row*, clamped to the valid row range."""
        return self.lines[max(0, min(row, len(self.lines) - 1))]

    def get_text(self) -> str:
        """Return the buffer content as a single string joined by newlines."""
        return "\n".join(self.lines)

    def set_text(self, text: str) -> None:
        """Replace the whole content, resetting cursor, selection and history."""
        if self.locked:
            return
        self._ensure_writable()
        self.lines = text.split("\n") if text else [""]
        self.cursor = (0, 0)
        self.anchor = None
        self.extra_cursors = []
        self._loaded_starts.clear()
        self._loaded_ends.clear()
        self._undo.clear()
        self._redo.clear()
        self._pend = None
        self._goal_col = None
        self.content_version += 1
        self.content_edits += 1
        self._note_dirty(0, len(self.lines) - 1)

    def mark_content_changed(self) -> None:
        """Bump :attr:`content_version` after an out-of-band mutation.

        Extensions that replace ``buffer.lines`` entries directly (instead
        of going through an undoable edit) call this so syntax highlight
        caches are re-synchronized on the next repaint.  Also counts one
        content edit: out-of-band mutations cannot be undone, so the only
        way back to a clean state is saving again.  The vertical goal
        column is cleared because the lines may have changed shape.
        """
        log.debug("out-of-band buffer change: lines=%d", len(self.lines))
        self._goal_col = None
        self.content_version += 1
        self.content_edits += 1
        self._note_dirty(0, len(self.lines) - 1)

    # ------------------------------------------------------------ chunked fill
    #
    # Structural fill primitives for chunked documents: they ignore the
    # ``locked`` flag, never snapshot and never count a user edit (so
    # ``modified`` stays False), but they do bump ``content_version`` so
    # highlight caches re-synchronize.

    def rows_loaded(self, start: int, count: int) -> bool:
        """Whether every row in ``[start, start + count)`` holds real content.

        Loaded rows are tracked as merged, disjoint, ordered intervals (the
        parallel ``_loaded_starts`` / ``_loaded_ends`` arrays), so the check
        is a single bisect into the table -- neither a per-row scan nor a
        walk across the chunks between a fill watermark and *start*.  Reads
        take :attr:`_fill_lock` so a probe is atomic with respect to
        concurrent fills.
        """
        with self._fill_lock:
            if count <= 0:
                return True
            if start < 0:
                return False
            index = bisect.bisect_right(self._loaded_starts, start) - 1
            return index >= 0 and self._loaded_ends[index] >= start + count

    def _mark_loaded(self, start: int, end: int) -> None:
        """Merge the half-open interval ``[start, end)`` into the loaded table.

        Overlapping or adjacent intervals are folded into one so the table
        keeps its merged / disjoint / ordered invariant: the insertion
        point comes from one bisect and the splice touches only the
        intervals the fill overlaps (O(1) neighbours for chunk fills in
        practice).  Zero-width intervals (``end <= start``) are rejected so
        the ``starts[i] < ends[i]`` invariant holds unconditionally.
        Callers hold :attr:`_fill_lock`.
        """
        if end <= start:
            return
        first = bisect.bisect_right(self._loaded_starts, start) - 1
        low = first if first >= 0 and self._loaded_ends[first] >= start else first + 1
        high = low
        while high < len(self._loaded_starts) and self._loaded_starts[high] <= end:
            high += 1
        if high == low:
            self._loaded_starts.insert(low, start)
            self._loaded_ends.insert(low, end)
            return
        self._loaded_starts[low:high] = [min(start, self._loaded_starts[low])]
        self._loaded_ends[low:high] = [max(end, self._loaded_ends[high - 1])]

    def fill_lines(self, start: int, rows: list[str]) -> None:
        """Fill the real content *rows* into the buffer at *start*.

        Chunked-fill primitive for the chunked flows.  Rows may land in the
        middle of the placeholder region (a far jump straight into a chunk
        the scan has already reached), so there is no contiguous-advancement
        contract: the line list is extended with placeholder rows when
        *start + len(rows)* reaches past its end and the filled interval is
        recorded into the loaded-row table.  Not blocked by
        :attr:`locked`, no snapshot and no ``content_edits`` bump (this is
        not a user edit), but ``content_version`` advances so views
        invalidate their caches.
        """
        with self._fill_lock:
            end = start + len(rows)
            if end > len(self.lines):
                self.lines.extend([""] * (end - len(self.lines)))
            self.lines[start:end] = rows
            self._mark_loaded(start, end)
            self.content_version += 1
            if rows:
                self._note_dirty(start, end - 1)

    def extend_placeholders(self, count: int) -> None:
        """Append *count* empty placeholder rows (background scan bookkeeping).

        Called by the chunked scan worker so ``line_count`` (and therefore
        the virtual scroll size) tracks the scanned prefix without loading
        content.  Placeholder rows never touch the loaded-row interval
        table -- only :meth:`fill_lines` does.
        """
        with self._fill_lock:
            if count > 0:
                self.lines.extend([""] * count)
                self.content_version += 1
                self._note_dirty(len(self.lines) - count, len(self.lines) - 1)

    # ------------------------------------------------------- undo recording

    def _note_dirty(self, top: int, bottom: int) -> None:
        """Fold the inclusive row range into the pending dirty range (union).

        Contract: any edit that structurally adds or removes rows must
        extend its dirty range through the last row of the document --
        rows below the edit keep their content but shift to new indices,
        so line-numbered caches (completion words, highlight states) must
        recompute them to stay aligned.
        """
        if self._dirty_top is None:
            self._dirty_top = top
            self._dirty_bottom = bottom
        else:
            self._dirty_top = min(self._dirty_top, top)
            self._dirty_bottom = max(self._dirty_bottom, bottom)

    def take_dirty_range(self) -> tuple[int, int] | None:
        """Return the inclusive row range edited since the last call, or None."""
        top = self._dirty_top
        if top is None:
            return None
        self._dirty_top = None
        return (top, self._dirty_bottom)

    @property
    def dirty_range(self) -> tuple[int, int] | None:
        """Peek at the pending dirty range without consuming it.

        The completion worker uses this to rescore only the rows an edit
        touched while leaving the range for the highlight diff, which
        consumes it via :meth:`take_dirty_range`.
        """
        top = self._dirty_top
        if top is None:
            return None
        return (top, self._dirty_bottom)

    def _begin(self) -> None:
        """Open the pending-edit accumulator (no-op when already open)."""
        if self._pend is None:
            self._pend = _Pending(
                cursor=self.cursor,
                anchor=self.anchor,
                extra=tuple(self.extra_cursors),
            )

    def _capture(self, top: int, bottom: int) -> None:
        """Record the original content of rows ``[top, bottom]`` (pre-mutation).

        Called by the line primitives right before they consume the rows:
        the region grows outward to cover the consumed span, reading the
        still-unmutated gap rows from the current line list (their content
        equals the original one by the :class:`_Pending` invariant).
        """
        self._begin()
        pend = self._pend
        assert pend is not None
        if pend.bot >= pend.top:
            new_top = min(top, pend.top)
            new_bot = max(bottom, pend.bot)
            old: list[str] = []
            for r in range(new_top, pend.top):
                old.append(self.lines[r])
            old.extend(pend.old)
            for r in range(pend.bot + 1, bottom + 1):
                old.append(self.lines[r])
            pend.top = new_top
            pend.bot = new_bot
            pend.old = old
        else:
            pend.top = top
            pend.bot = bottom
            pend.old = self.lines[top : bottom + 1]

    def _record(
        self,
        kind: str,
        weight: int,
        deltas: list[_Delta],
        cursor_before: Pos,
        anchor_before: Pos | None,
        extra_before: tuple[Pos, ...],
        cursor_after: Pos,
        anchor_after: Pos | None,
        extra_after: tuple[Pos, ...],
    ) -> None:
        """Append (or coalesce into) one undo step from recorded deltas."""
        if weight:
            # content changed: the remembered vertical column may be past the
            # end of the mutated line, so vertical tracking restarts
            self._goal_col = None
            self.content_version += 1
            self.content_edits += 1
            for d in deltas:
                self._note_dirty(d.top, d.top + max(len(d.old), len(d.new)) - 1)
        if kind == "char" and weight and self._undo:
            top = self._undo[-1]
            last = top.deltas[-1] if top.deltas else None
            if (
                last is not None
                and top.kind == "char"
                # the new edit's before-state must equal the previous
                # keystroke's after-state (contiguous typing), and the edit
                # must touch the rows that keystroke left behind (a disjoint
                # edit starts a fresh step)
                and cursor_before == top.cursor_after
                and anchor_before == top.anchor_after
                and extra_before == top.extra_after
                and deltas
                and deltas[0].top <= last.top + max(len(last.new) - 1, 0)
                and deltas[0].top + max(len(deltas[0].new) - 1, 0) >= last.top
            ):
                top.deltas.extend(deltas)
                top.weight += weight
                top.cursor_after = cursor_after
                top.anchor_after = anchor_after
                top.extra_after = extra_after
                self._redo.clear()
                return
        self._undo.append(
            _Edit(
                kind,
                weight,
                deltas,
                cursor_before,
                cursor_after,
                anchor_before,
                anchor_after,
                extra_before,
                extra_after,
            )
        )
        if len(self._undo) > MAX_UNDO_STEPS:
            del self._undo[0]
        self._redo.clear()

    def _commit(self, kind: str = "step") -> None:
        """Close the pending edit and record history for it."""
        pend = self._pend
        self._pend = None
        if pend is None:
            return
        new = self.lines[pend.top : pend.bot + 1]
        lines_changed = pend.old != new
        cursor_after = self.cursor
        anchor_after = self.anchor
        extra_after = tuple(self.extra_cursors)
        state_changed = (
            cursor_after != pend.cursor
            or anchor_after != pend.anchor
            or extra_after != pend.extra
        )
        if not lines_changed and not state_changed:
            return
        weight = 1 if lines_changed else 0
        deltas = [_Delta(pend.top, pend.old, new)] if lines_changed else []
        self._record(
            kind,
            weight,
            deltas,
            pend.cursor,
            pend.anchor,
            pend.extra,
            cursor_after,
            anchor_after,
            extra_after,
        )

    # ------------------------------------------------- bulk-edit transactions
    #
    # Cooperating editor_core engines (SearchEngine.replace_all) perform many
    # line edits as one logical operation; they bracket the edits with a
    # public snapshot/commit pair instead of touching undo internals.  The
    # changed interval is recovered by a common prefix/suffix scan -- this
    # path runs once per bulk command, not per keystroke.

    def snapshot(self) -> _Snapshot:
        """Capture undo state before a bulk edit (pair with :meth:`commit`)."""
        self._pend = None
        return _Snapshot(
            tuple(self.lines), self.cursor, self.anchor, tuple(self.extra_cursors)
        )

    def commit(self, before: _Snapshot, kind: str = "step") -> None:
        """Record history for a bulk edit started with :meth:`snapshot`."""
        self._pend = None
        cursor_after = self.cursor
        anchor_after = self.anchor
        extra_after = tuple(self.extra_cursors)
        old_lines = before.lines
        n = min(len(old_lines), len(self.lines))
        prefix = 0
        while prefix < n and old_lines[prefix] == self.lines[prefix]:
            prefix += 1
        suffix = 0
        while (
            suffix < n - prefix
            and old_lines[len(old_lines) - 1 - suffix]
            == self.lines[len(self.lines) - 1 - suffix]
        ):
            suffix += 1
        old = list(old_lines[prefix : len(old_lines) - suffix])
        new = list(self.lines[prefix : len(self.lines) - suffix])
        lines_changed = bool(old) or bool(new)
        state_changed = (
            cursor_after != before.cursor
            or anchor_after != before.anchor
            or extra_after != before.extra_cursors
        )
        if not lines_changed and not state_changed:
            return
        weight = 1 if lines_changed else 0
        deltas = [_Delta(prefix, old, new)] if lines_changed else []
        self._record(
            kind,
            weight,
            deltas,
            before.cursor,
            before.anchor,
            before.extra_cursors,
            cursor_after,
            anchor_after,
            extra_after,
        )
        if lines_changed and len(old) != len(new):
            # Structural change: rows below the replaced interval shifted, so
            # the dirty range extends to the end -- the same rule
            # ``_apply_deltas`` applies on undo/redo replay, keeping the two
            # delta-recording primitives on one dirty-marking contract.
            self._note_dirty(prefix, len(self.lines) - 1)

    def _set_cursor_state(
        self, cursor: Pos, anchor: Pos | None, extra: tuple[Pos, ...]
    ) -> None:
        """Restore cursor state, clamping extra points like the old full restore."""
        self.cursor = cursor
        self.anchor = anchor
        # Out-of-range points are clamped, not dropped: undo may have
        # rewound the document below a point's row, and keeping the point
        # at the nearest legal position matches the VS Code behaviour.
        self.extra_cursors = []
        for pos in extra:
            r = max(0, min(pos[0], len(self.lines) - 1))
            self.extra_cursors.append((r, max(0, min(pos[1], len(self.lines[r])))))
        self._goal_col = None

    def _apply_deltas(self, deltas: list[_Delta], undo: bool) -> None:
        """Rewind (undo) or replay (redo) a step's row-interval deltas."""
        changed = False
        for d in reversed(deltas) if undo else deltas:
            if undo:
                self.lines[d.top : d.top + len(d.new)] = d.old
            else:
                self.lines[d.top : d.top + len(d.old)] = d.new
            if d.old != d.new:
                changed = True
                self._note_dirty(d.top, d.top + max(len(d.old), len(d.new)) - 1)
                if len(d.old) != len(d.new):
                    # Structural add/remove shifts every row below the
                    # delta, so the dirty range must reach the last row.
                    self._note_dirty(d.top, len(self.lines) - 1)
        if changed:
            self.content_version += 1

    def undo(self) -> bool:
        """Undo the most recent edit; return ``False`` when history is empty."""
        self._ensure_writable()
        if not self._undo:
            return False
        self._pend = None
        edit = self._undo.pop()
        self.content_edits -= edit.weight
        self._apply_deltas(edit.deltas, undo=True)
        self._set_cursor_state(edit.cursor_before, edit.anchor_before, edit.extra_before)
        self._redo.append(edit)
        return True

    def redo(self) -> bool:
        """Redo the most recently undone edit; return ``False`` when none is pending."""
        self._ensure_writable()
        if not self._redo:
            return False
        self._pend = None
        edit = self._redo.pop()
        self.content_edits += edit.weight
        self._apply_deltas(edit.deltas, undo=False)
        self._set_cursor_state(edit.cursor_after, edit.anchor_after, edit.extra_after)
        self._undo.append(edit)
        return True

    # -------------------------------------------------------------- selection

    def has_selection(self) -> bool:
        """Return whether an active selection spans at least one character."""
        return self.anchor is not None and self.anchor != self.cursor

    def selection(self) -> tuple[Pos, Pos] | None:
        """Return the selection as ordered (start, end) positions, or ``None``."""
        if not self.has_selection():
            return None
        assert self.anchor is not None
        return (min(self.anchor, self.cursor), max(self.anchor, self.cursor))

    def selected_text(self) -> str | None:
        """Return the selected text (possibly spanning rows), or ``None``."""
        sel = self.selection()
        if sel is None:
            return None
        (r1, c1), (r2, c2) = sel
        if r1 == r2:
            return self.lines[r1][c1:c2]
        parts = [self.lines[r1][c1:]]
        parts.extend(self.lines[r1 + 1 : r2])
        parts.append(self.lines[r2][:c2])
        return "\n".join(parts)

    def selected_rows(self) -> tuple[int, int] | None:
        """Return the (first, last) rows covered by the selection, or ``None``."""
        sel = self.selection()
        if sel is None:
            return None
        return sel[0][0], sel[1][0]

    def clear_selection(self) -> None:
        """Drop the selection anchor, keeping the cursor where it is."""
        self.anchor = None

    # ------------------------------------------------------- multi-cursor

    def add_cursor_at(self, pos: Pos) -> bool:
        """Add a multi-cursor point at *pos*; ``False`` when it already exists.

        Entering multi-cursor mode clears the primary selection (the anchor),
        keeping the two state axes (selection vs extra cursors) exclusive.
        *pos* is clamped exactly like :meth:`set_cursor`.
        """
        r = max(0, min(pos[0], len(self.lines) - 1))
        c = max(0, min(pos[1], len(self.lines[r])))
        point = (r, c)
        self.anchor = None
        if point in self.extra_cursors:
            return False
        self.extra_cursors.append(point)
        return True

    def add_cursor_below(self) -> bool:
        """Add a cursor on the next row at the last point's column.

        The "last point" is the bottom-most of the primary cursor and the
        extra cursors, so repeated ``ALT+C`` walks downward one point per
        press.  ``False`` (no-op) when there is no next row.  Like
        :meth:`add_cursor_at`, entering multi-cursor mode clears the
        primary selection.  No duplicate check is needed: the target row
        (bottom-most row + 1) is strictly below every existing point, so
        it can never collide with one.
        """
        bottom = max(self._multi_points())
        row, col = bottom
        if row >= len(self.lines) - 1:
            return False
        self.anchor = None
        self.extra_cursors.append((row + 1, min(col, len(self.lines[row + 1]))))
        return True

    def clear_extra_cursors(self) -> None:
        """Drop every extra multi-cursor point (back to single cursor)."""
        self.extra_cursors = []

    def has_extra_cursors(self) -> bool:
        """Whether multi-cursor mode is active (any extra point exists)."""
        return bool(self.extra_cursors)

    def set_cursor(self, pos: Pos, select: bool = False) -> None:
        """Move the cursor to *pos*, clamped to the text, handling selection.

        Public so stateful keymaps (vim motions) can position the cursor
        without re-implementing the clamp/anchor semantics.  Explicit
        positioning ends vertical goal-column tracking.
        """
        r, c = pos
        r = max(0, min(r, len(self.lines) - 1))
        c = max(0, min(c, len(self.lines[r])))
        if select and self.anchor is None:
            self.anchor = self.cursor
        elif not select:
            self.anchor = None
        self.cursor = (r, c)
        self._goal_col = None

    def select_all(self) -> None:
        """Select the whole document from (0, 0) to the end of the last line."""
        self.anchor = (0, 0)
        self.cursor = (len(self.lines) - 1, len(self.lines[-1]))
        self._goal_col = None

    # ------------------------------------------------------------ mutations

    def _delete_range(self, start: Pos, end: Pos) -> None:
        """Delete the half-open range [start, end).

        Purely a line-structure primitive: it does *not* move the cursor.
        Callers that used to rely on the old cursor side effect position
        the cursor (or a multi-cursor point) themselves -- the multi-point
        primitives drive this method once per point with the primary
        cursor's new position written back explicitly.

        Raises :class:`ValueError` when *start* sorts after *end*: callers
        pass ordered half-open ranges (tuple comparison is row-major, then
        column), and silently swapping an inverted range would corrupt the
        line structure.
        """
        (r1, c1), (r2, c2) = start, end
        if self.locked:
            return
        if (r1, c1) > (r2, c2):
            raise ValueError(f"invalid delete range: start={start!r} > end={end!r}")
        self._capture(r1, r2)
        if r1 == r2:
            self.lines[r1] = self.lines[r1][:c1] + self.lines[r1][c2:]
        else:
            self.lines[r1] = self.lines[r1][:c1] + self.lines[r2][c2:]
            del self.lines[r1 + 1 : r2 + 1]
            # Structural deletion (r2 - r1 rows removed): rows below shift
            # up, so the dirty range must reach the last row of the document.
            self._note_dirty(r1, len(self.lines) - 1)
        # rows r1+1..r2 collapsed into r1: the region's bottom in current
        # coordinates moves up with them (rows already inside the region
        # below r2 shift up by the same amount)
        pend = self._pend
        if pend is not None and pend.bot >= r1:
            pend.bot = max(r1, pend.bot - (r2 - r1))

    def insert_text(self, text: str, kind: str = "char") -> None:
        """Insert ``text`` (may contain newlines) at the cursor."""
        if self.locked:
            return
        self._ensure_writable()
        if text == "":
            return
        self._begin()
        if self.has_selection():
            sel = self.selection()
            assert sel is not None
            self._delete_range(*sel)
            self.cursor = sel[0]
        self.cursor = self._apply_text(text, self.cursor)
        self.anchor = None
        self._commit(kind)

    def _apply_text(self, text: str, pos: Pos) -> Pos:
        """Insert ``text`` at *pos* without undo bookkeeping beyond the region.

        Returns the position following the inserted text; the caller owns
        every cursor bookkeeping (single cursor or multi-cursor points).
        """
        if self.locked:
            return pos
        r, c = pos
        parts = text.split("\n")
        line = self.lines[r]
        self._capture(r, r)
        if len(parts) == 1:
            self.lines[r] = line[:c] + parts[0] + line[c:]
            return (r, c + len(parts[0]))
        self.lines[r] = line[:c] + parts[0]
        tail = line[c:]
        new_lines = list(parts[1:-1])
        new_lines.append(parts[-1] + tail)
        self.lines[r + 1 : r + 1] = new_lines
        # the k = len(parts) - 1 new rows join the region: rows already in
        # the region at or below r shift down with them
        k = len(parts) - 1
        if k > 0:
            # Structural insertion: rows below shift down, so the dirty
            # range must reach the last row of the document.
            self._note_dirty(r, len(self.lines) - 1)
        pend = self._pend
        if pend is not None:
            if r <= pend.bot:
                pend.bot += k
            else:
                pend.bot = max(pend.bot, r + k)
        return (r + k, len(parts[-1]))

    def replace_range(self, start: Pos, end: Pos, text: str) -> None:
        """Replace the half-open range [start, end) with ``text``.

        One undo step; used for LSP completion acceptance (text may contain
        newlines).
        """
        if self.locked:
            return
        self._ensure_writable()
        self._begin()
        self.cursor = start
        self.anchor = None
        self._delete_range(start, end)
        self.cursor = self._apply_text(text, self.cursor)
        self.anchor = None
        self._commit("step")

    def type_char(self, ch: str) -> None:
        """Insert a typed character, auto-completing and skipping bracket pairs.

        This is the single entry point the keymaps use for printable keys, so
        every editor mode shares one behaviour.  Branches, in priority order:
        anything that is not a single printable character falls back to
        :meth:`insert_text`; a selection wraps (``(sel) -> (sel)`` with the
        cursor left before the closing symbol) or, for any other key, is
        replaced as usual; **without** a selection a closing symbol typed in
        front of its twin only moves right instead of doubling it -- that test
        runs before the completion branch on purpose, so the quotes (whose
        left and right halves are the same character) skip too; otherwise a
        left symbol inserts both halves and parks the cursor between them.
        Both halves of an auto-completed pair land in one undo step
        (``"char"`` kind), so a single Ctrl+Z never leaves an orphan bracket
        behind.
        """
        if self.locked:
            return
        # Explicit guard, not a redundant one: the "closing symbol in front of
        # its twin" branch further down returns without touching the text, so
        # nothing it calls would ever raise on a read-only buffer.  Delegating
        # the check to ``insert_text`` alone would let that path type happily
        # on a buffer that must refuse every mutation.
        self._ensure_writable()
        if len(ch) != 1 or not ch.isprintable():
            self.insert_text(ch)
            return
        right = pair_for(ch)
        sel = self.selection()
        if sel is not None:
            if right is None:
                self.insert_text(ch)
                return
            (r1, c1), (r2, c2) = sel
            inner = self.selected_text() or ""
            self._begin()
            # Deliberately not :meth:`replace_range`: it hard-codes
            # ``kind="step"``, and the wrap has to stay a ``"char"`` edit so
            # that the auto-completed pair merges with the keystrokes around
            # it into one undo entry.  Under ``"step"`` the closing symbol
            # would survive a Ctrl+Z that takes back the opening one, leaving
            # an orphan bracket behind (issue G8).
            self.set_cursor((r1, c1))
            self._delete_range((r1, c1), (r2, c2))
            self.cursor = self._apply_text(f"{ch}{inner}{right}", self.cursor)
            self.move_left()  # park before the closing symbol, not after it
            self._commit("char")
            return
        r, c = self.cursor
        line = self.lines[r]
        # Ahead of the completion branch: for the quotes ``pair_for`` returns
        # the character itself, so a completion-first order would make the
        # skip unreachable and turn `""` + `"` into `""""`.
        if ch in CLOSERS and c < len(line) and line[c] == ch:
            self.move_right()
            return
        if right is not None:
            self._begin()
            self.cursor = self._apply_text(ch + right, self.cursor)
            self.move_left()
            self._commit("char")
            return
        self.insert_text(ch)

    def insert_newline(self, *, language: str = "plaintext") -> None:
        """Insert a newline carrying (or opening) the current line's indentation.

        The new line starts with the current line's leading whitespace, plus one
        :func:`~yate.editor_core.indentation.indent_unit` when that line opens a
        block for *language* (in Python: a trailing ``:``).  Blank lines and
        block-closing statements such as ``return`` keep the current level --
        undoing a level on ``else:`` / ``elif:`` is a syntax-level feature V1
        leaves out.
        """
        self._ensure_writable()
        r, _ = self.cursor
        line = self.lines[r]
        # Two scans where the old code made three.  ``strip`` answers both the
        # blank test and the block test at once, and ``opens_block`` rstrips
        # internally anyway, so handing it the stripped text means that third
        # scan now walks no characters.  The indent keeps its own left-only
        # strip: slicing ``line[: len(line) - len(stripped)]`` would be shorter
        # code but wrong whenever the line has trailing whitespace, because
        # ``strip`` eats both ends and the slice would then reach past the
        # indent into the line's own text (``"if x:  "`` -> ``"if"``).
        stripped = line.strip()
        indent = line[: len(line) - len(line.lstrip(" \t"))]
        rules = rules_for(language)
        if stripped and opens_block(rules, stripped):
            indent += indent_unit(self.tab_width, self.use_spaces)
        self.insert_text("\n" + indent, kind="char")

    def insert_tab(self) -> None:
        """Indent the selected rows, or insert a tab / spaces to the next tab stop."""
        if self.has_selection():
            self.indent_selection()
            return
        _, c = self.cursor
        if self.use_spaces:
            width = self.tab_width - (c % self.tab_width)
            self.insert_text(" " * width, kind="char")
        else:
            self.insert_text("\t", kind="char")

    def delete_selection(self) -> str | None:
        """Delete the selection and return the removed text, or ``None``."""
        if self.locked:
            return None
        self._ensure_writable()
        sel = self.selection()
        if sel is None:
            return None
        self._begin()
        text = self.selected_text()
        self._delete_range(*sel)
        self.cursor = sel[0]
        self.anchor = None
        self._commit("step")
        return text

    def delete_backward(self, word: bool = False) -> None:
        """Delete backward one character (or *word*), joining rows at column 0.

        With the cursor between the two halves of an emptied bracket pair,
        Backspace removes both of them at once (unless *word* asks for a whole
        word) -- they go as a single ``"char"`` undo step, so one Ctrl+Z undoes
        the pair-typed and the pair-deleted keystroke together.
        """
        if self.locked:
            return
        self._ensure_writable()
        if self.has_selection():
            self.delete_selection()
            return
        r, c = self.cursor
        if r == 0 and c == 0:
            return
        line = self.lines[r]
        self._begin()
        if not word and 0 < c < len(line) and is_pair_of(line[c - 1], line[c]):
            self._delete_range((r, c - 1), (r, c + 1))
            # set_cursor, not a bare assignment: the row just lost two
            # characters, and the buffer's invariant ends vertical goal-column
            # tracking only when the cursor is placed through here.  Same
            # rationale as the selection-wrapping branch in ``type_char``.
            self.set_cursor((r, c - 1))
            self._commit("char")
            return
        if c == 0:
            prev_len = len(self.lines[r - 1])
            self._delete_range((r - 1, prev_len), (r, 0))
            self.cursor = (r - 1, prev_len)
        else:
            nc = prev_word_start(self.lines[r], c) if word else c - 1
            self._delete_range((r, nc), (r, c))
            self.cursor = (r, nc)
        self._commit("step" if word else "char")

    def delete_forward(self, word: bool = False) -> None:
        """Delete forward one character (or *word*), joining rows at end of line."""
        if self.locked:
            return
        self._ensure_writable()
        if self.has_selection():
            self.delete_selection()
            return
        r, c = self.cursor
        line = self.lines[r]
        if c >= len(line) and r == len(self.lines) - 1:
            return
        self._begin()
        if c >= len(line):
            self._delete_range((r, c), (r + 1, 0))
        else:
            nc = word_end(line, c) if word else c + 1
            self._delete_range((r, c), (r, nc))
        self.cursor = (r, c)
        self._commit("step" if word else "char")

    # ------------------------------------------------- multi-point primitives

    def _multi_points(self) -> list[Pos]:
        """Return all active points, primary first, deduplicated and clamped.

        The primary cursor always comes first; extras equal to the primary
        (or to each other) are dropped so one physical location never edits
        twice.  Every point is clamped exactly like :meth:`set_cursor`, so
        stale points surviving an undo or an external rewrite stay legal.
        """
        points: list[Pos] = [self.cursor]
        seen: set[Pos] = {self.cursor}
        last = len(self.lines) - 1
        for pos in self.extra_cursors:
            r = max(0, min(pos[0], last))
            c = max(0, min(pos[1], len(self.lines[r])))
            if (r, c) not in seen:
                seen.add((r, c))
                points.append((r, c))
        return points

    def insert_at_points(self, text: str, kind: str = "char") -> None:
        """Insert *text* at every active point as ONE undo step.

        Points are processed in descending (row, col) order so an insertion
        containing newlines never invalidates a not-yet-processed point's
        position; the primary cursor ends at its own post-insert position
        and every extra point follows its own insertion.  Positions already
        recorded for earlier points are remapped through each later edit
        (rows below shift down, same-row columns shift with the text), so
        no point drifts off its own insertion.  No bracket auto-completion
        (a single-cursor :meth:`type_char` affordance) and no per-point
        auto-indent: a ``"\\n"`` inserts a bare newline at each point
        (known limitation).          Read-only buffers raise
        :class:`BufferReadOnlyError`; locked buffers (chunked documents)
        treat every point edit as a silent no-op.  Any multi-point edit
        drops the primary selection anchor first: the selection and
        multi-cursor axes stay exclusive for the whole edit, not just at
        entry.
        """
        if self.locked:
            return
        self._ensure_writable()
        if text == "":
            return
        self.anchor = None
        points = self._multi_points()
        self._begin()
        log.debug("multi-cursor insert: points=%d", len(points))
        parts = text.split("\n")
        # Record each point's own post-insert position, then remap every
        # point through the LATER inserts in one pass: an edit's row list
        # is non-increasing (points are processed in descending order), so
        # a suffix-sum + binary search per point replaces the old
        # full-dictionary rescan per insert (O(k^2) -> O(k log k)).
        edits: list[tuple[int, int, int]] = []  # (row, first-part len, new rows)
        recorded: list[tuple[Pos, Pos]] = []
        for pos in sorted(points, reverse=True):
            end = self._apply_text(text, pos)
            recorded.append((pos, end))
            edits.append((pos[0], len(parts[0]), len(parts) - 1))
        m = len(edits)
        # suffix_k[i] = total new rows added by edits[i:]
        suffix_k = [0] * (m + 1)
        for i in range(m - 1, -1, -1):
            suffix_k[i] = suffix_k[i + 1] + edits[i][2]
        # ascending mirror of the non-increasing edit-row list, for bisect
        asc_rows = [e[0] for e in reversed(edits)]
        # prefix_len[i] = sum of first-part lengths of edits[:i]
        prefix_len = [0] * (m + 1)
        for i in range(m):
            prefix_len[i + 1] = prefix_len[i] + edits[i][1]
        new_pos: dict[Pos, Pos] = {}
        for i, (pos, end) in enumerate(recorded):
            r, c = end
            if i + 1 < m:
                # later edits with row < r shift this point's row down by
                # their inserted row count (rows == r only shift the column)
                ge = m - bisect.bisect_left(asc_rows, r)
                first_below = max(i + 1, ge)
                row_add = suffix_k[first_below]
                # later edits on r's own row shift the column by their
                # first-part length; they form the tail of the >= r prefix
                col_start = max(i + 1, m - bisect.bisect_right(asc_rows, r))
                col_add = max(0, prefix_len[ge] - prefix_len[col_start])
            else:
                row_add = 0
                col_add = 0
            new_pos[pos] = (r + row_add, c + col_add)
        self.cursor = new_pos[points[0]]
        self.extra_cursors = [new_pos[pos] for pos in points[1:]]
        self._goal_col = None
        self._commit(kind)

    def delete_at_points(self) -> None:
        """Delete one character before every active point as ONE undo step.

        At column 0 the point joins the previous row (newline deletion);
        (0, 0) is a no-op for that point.  Descending order, deduplicated.
        Positions already recorded for earlier points are remapped through
        each later deletion (same-row columns shift left; a joined row
        folds onto the seam with the rows below shifting up).  The remap
        buckets recorded points by current row instead of rescanning every
        recorded position per edit (the asymmetry audit r4 flagged against
        :meth:`insert_at_points`' suffix-sum + bisect form).  Read-only
        buffers raise :class:`BufferReadOnlyError`; locked buffers
        (chunked documents) treat every point edit as a silent no-op.  Any
        multi-point edit drops the primary selection anchor first: the
        selection and multi-cursor axes stay exclusive for the whole edit,
        not just at entry.
        """
        if self.locked:
            return
        self._ensure_writable()
        self.anchor = None
        points = self._multi_points()
        self._begin()
        log.debug("multi-cursor delete: points=%d", len(points))
        # Descending order leaves every recorded point on the current row
        # or below, so each column-0 join shifts ALL recorded points up one
        # row: the joined row folds onto the seam and the rows below move
        # up.  Row bookkeeping therefore reduces to one running join counter
        # (a point recorded when ``joins`` joins had happened ends at row
        # ``record_row - joins_total``), and only column remaps need a
        # per-row scan -- confined to the one bucket sharing the edited row.
        # This replaces the old full-dictionary rescan per edit
        # (O(k^2) -> O(k * bucket), matching insert_at_points' direction).
        rows: dict[int, list[tuple[Pos, int]]] = {}
        joins = 0
        for pos in sorted(points, reverse=True):
            r, c = pos
            if r == 0 and c == 0:
                rows.setdefault(joins, []).append((pos, 0))
            elif c == 0:
                seam = len(self.lines[r - 1])
                self._delete_range((r - 1, seam), pos)
                # The row-r bucket folds into row r - 1 at the seam; the
                # buckets below keep their key while the counter shifts
                # their actual row up one.
                key = r + joins
                rows[key] = [(p, seam + pc) for p, pc in rows.get(key, ())]
                rows[key].append((pos, seam))
                joins += 1
            else:
                self._delete_range((r, c - 1), (r, c))
                key = r + joins
                rows[key] = [
                    (p, pc - 1 if pc >= c else pc) for p, pc in rows.get(key, ())
                ]
                rows[key].append((pos, c - 1))
        new_pos: dict[Pos, Pos] = {}
        for key, bucket in rows.items():
            row = key - joins
            for point, col in bucket:
                new_pos[point] = (row, col)
        self.cursor = new_pos[points[0]]
        self.extra_cursors = [new_pos[pos] for pos in points[1:]]
        self._goal_col = None
        self._commit("char")

    def delete_forward_at_points(self) -> None:
        """Delete one character after every active point as ONE undo step.

        At end-of-row the point joins the next row; end of document is a
        no-op for that point.  Descending order, deduplicated.  Positions
        already recorded for earlier points are remapped
        through each later deletion (same-row columns shift left; a joined
        next row folds onto the seam with the rows below shifting up).  The
        remap buckets recorded points by current row (see
        :meth:`delete_at_points`) instead of rescanning every recorded
        position per edit.  Read-only
        buffers raise :class:`BufferReadOnlyError`; locked buffers
        (chunked documents) treat every point edit as a silent no-op.  Any
        multi-point edit drops the primary selection anchor first: the
        selection and multi-cursor axes stay exclusive for the whole edit,
        not just at entry.
        """
        if self.locked:
            return
        self._ensure_writable()
        self.anchor = None
        points = self._multi_points()
        self._begin()
        log.debug("multi-cursor delete forward: points=%d", len(points))
        rows: dict[int, list[tuple[Pos, int]]] = {}
        joins = 0
        for pos in sorted(points, reverse=True):
            r, c = pos
            line = self.lines[r]
            if c >= len(line) and r >= len(self.lines) - 1:
                rows.setdefault(r + joins, []).append((pos, c))
            elif c >= len(line):
                self._delete_range(pos, (r + 1, 0))
                # Descending order leaves every recorded point on row r + 1
                # or below: the row r + 1 bucket folds into row r at the
                # seam, the buckets below keep their key while the counter
                # shifts their actual row up one.
                key = r + 1 + joins
                rows[key] = [(p, c + pc) for p, pc in rows.get(key, ())]
                rows[key].append((pos, c))
                joins += 1
            else:
                self._delete_range(pos, (r, c + 1))
                key = r + joins
                rows[key] = [
                    (p, pc - 1 if pc > c else pc) for p, pc in rows.get(key, ())
                ]
                rows[key].append((pos, c))
        new_pos: dict[Pos, Pos] = {}
        for key, bucket in rows.items():
            row = key - joins
            for point, col in bucket:
                new_pos[point] = (row, col)
        self.cursor = new_pos[points[0]]
        self.extra_cursors = [new_pos[pos] for pos in points[1:]]
        self._goal_col = None
        self._commit("char")

    # ------------------------------------------------------------- movements

    def move_left(self, select: bool = False, word: bool = False) -> None:
        """Move left one character (or *word*), wrapping to the previous row."""
        r, c = self.cursor
        if word and c > 0:
            c = prev_word_start(self.lines[r], c)
        else:
            c -= 1
        if c < 0:
            if r > 0:
                r -= 1
                c = len(self.lines[r])
            else:
                c = 0
        self.set_cursor((r, c), select)

    def move_right(self, select: bool = False, word: bool = False) -> None:
        """Move right one character (or *word*), wrapping to the next row."""
        r, c = self.cursor
        line = self.lines[r]
        if word:
            nc = next_word_start(line, c)
            if nc == c and r < len(self.lines) - 1:
                r += 1
                nc = 0
            c = nc
        else:
            c += 1
            if c > len(line):
                if r < len(self.lines) - 1:
                    r += 1
                    c = 0
                else:
                    c = len(line)
        self.set_cursor((r, c), select)

    def move_up(self, select: bool = False) -> None:
        """Move up one row, keeping the vertical goal column."""
        r, c = self.cursor
        goal = self._goal_col if self._goal_col is not None else c
        if r > 0:
            r -= 1
        self.set_cursor((r, goal), select)
        # set_cursor cleared the goal; restore it so consecutive vertical
        # motions keep aiming at the column the run started from
        self._goal_col = goal

    def move_down(self, select: bool = False) -> None:
        """Move down one row, keeping the vertical goal column."""
        r, c = self.cursor
        goal = self._goal_col if self._goal_col is not None else c
        if r < len(self.lines) - 1:
            r += 1
        self.set_cursor((r, goal), select)
        self._goal_col = goal

    def move_line_start(self, select: bool = False, toggle: bool = True) -> None:
        """Move to the first non-blank column, toggling to column 0 when already there."""
        r, c = self.cursor
        line = self.lines[r]
        first_non_ws = len(line) - len(line.lstrip(" \t"))
        if toggle and c == first_non_ws and first_non_ws != 0:
            target = 0
        else:
            target = first_non_ws
        self.set_cursor((r, target), select)

    def move_line_end(self, select: bool = False) -> None:
        """Move the cursor to the end of the current row."""
        r, _ = self.cursor
        self.set_cursor((r, len(self.lines[r])), select)

    def move_doc_start(self, select: bool = False) -> None:
        """Move the cursor to the start of the document."""
        self.set_cursor((0, 0), select)

    def move_doc_end(self, select: bool = False) -> None:
        """Move the cursor to the end of the last row."""
        r = len(self.lines) - 1
        self.set_cursor((r, len(self.lines[r])), select)

    # --------------------------------------------------------- line commands

    def indent_selection(self) -> None:
        """Indent the selected rows by one unit (a lone cursor inserts a tab)."""
        if self.locked:
            return
        self._ensure_writable()
        sel = self.selection()
        if sel is None:
            self.insert_tab()
            return
        self._begin()
        (r1, _), (r2, _) = sel
        unit = "\t" if not self.use_spaces else " " * self.tab_width
        self._capture(r1, r2)
        for r in range(r1, r2 + 1):
            self.lines[r] = unit + self.lines[r]
        self.anchor = (r1, 0)
        self.cursor = (r2, len(self.lines[r2]))
        self._commit("step")

    def outdent_selection(self) -> None:
        """Outdent the selected rows (or the cursor row) by one tab stop."""
        if self.locked:
            return
        self._ensure_writable()
        sel = self.selection()
        if sel is None:
            r = self.cursor[0]
            r1 = r2 = r
        else:
            (r1, _), (r2, _) = sel
        self._begin()
        self._capture(r1, r2)
        for r in range(r1, r2 + 1):
            line = self.lines[r]
            if line.startswith("\t"):
                self.lines[r] = line[1:]
            elif line.startswith(" "):
                # Space indents outdent to the previous tab stop, not a full
                # width: 3 spaces with tab_width=4 all go, 8 spaces lose 4.
                stripped = line.lstrip(" ")
                removed = len(line) - len(stripped)
                rrem = removed % self.tab_width
                self.lines[r] = " " * (removed - (rrem or self.tab_width)) + stripped
        if sel is not None:
            self.anchor = (r1, 0)
            self.cursor = (r2, len(self.lines[r2]))
        else:
            # Outdenting shortens the line; the cursor must stay inside it
            # (shift+tab on a 4-space indented line at col 4 would otherwise
            # leave the cursor one column past the end of the text).
            row = self.cursor[0]
            self.cursor = (row, min(self.col, len(self.lines[row])))
        self._commit("step")

    def yank_lines(self, *, named: str | None = None) -> str:
        """Yank the selected lines, or the current line (line-wise).

        With *named* the text goes to that explicit ``"`` register instead
        of the unnamed one (and never touches the system clipboard).
        """
        rows = self.selected_rows()
        if rows is None:
            r1 = r2 = self.cursor[0]
        else:
            r1, r2 = rows
        text = "\n".join(self.lines[r1 : r2 + 1]) + "\n"
        if named is None:
            self.register = text
        else:
            self.named_registers[named] = text
        return text

    def yank_selection(self, *, named: str | None = None) -> str:
        """Yank the selection, or the current line if there is none.

        With *named* the text goes to that explicit ``"`` register instead
        of the unnamed one (and never touches the system clipboard).
        """
        if self.has_selection():
            text = self.selected_text() or ""
        else:
            text = self.lines[self.cursor[0]]
        if named is None:
            self.register = text
        else:
            self.named_registers[named] = text
        return text

    def delete_lines(self, *, named: str | None = None) -> str:
        """Delete selected lines (or the current line) and yank them.

        With *named* the deleted text goes to that explicit ``"`` register
        instead of the unnamed one (and never touches the system clipboard).
        """
        if self.locked:
            return ""
        self._ensure_writable()
        rows = self.selected_rows()
        if rows is None:
            r1 = r2 = self.cursor[0]
        else:
            r1, r2 = rows
        self._begin()
        text = "\n".join(self.lines[r1 : r2 + 1]) + "\n"
        if named is None:
            self.register = text
        else:
            self.named_registers[named] = text
        self._capture(r1, r2)
        del self.lines[r1 : r2 + 1]
        pend = self._pend
        assert pend is not None
        if not self.lines:
            # last row(s) removed: the guaranteed empty row is the region's
            # whole replacement
            self.lines = [""]
            pend.bot = r1
        else:
            # rows r1..r2 removed entirely: the region's replacement is empty
            pend.bot = r1 - 1
        # Structural deletion: every row below shifts up one per removed
        # row, so the dirty range must reach the last row of the document.
        self._note_dirty(r1, len(self.lines) - 1)
        r = min(r1, len(self.lines) - 1)
        self.cursor = (r, 0)
        self.anchor = None
        self._commit("step")
        return text

    def duplicate_line(self) -> None:
        """Duplicate the selected rows (or the current row) directly below them."""
        if self.locked:
            return
        self._ensure_writable()
        rows = self.selected_rows()
        r1, r2 = rows if rows is not None else (self.row, self.row)
        self._begin()
        self._capture(r1, r2)
        block = list(self.lines[r1 : r2 + 1])
        self.lines[r2 + 1 : r2 + 1] = block
        pend = self._pend
        assert pend is not None
        # the duplicated block joins the region as new rows below r2
        pend.bot = max(pend.bot, r2 + len(block))
        # Structural insertion: rows below shift down, so the dirty range
        # must reach the last row of the document.
        self._note_dirty(r2 + 1, len(self.lines) - 1)
        self.cursor = (r2 + len(block), min(self.col, len(self.lines[r2 + len(block)])))
        self.anchor = None
        self._commit("step")

    def move_line(self, delta: int) -> None:
        """Move the current row by *delta* rows; no-op when the target is out of range."""
        if self.locked:
            return
        self._ensure_writable()
        r = self.cursor[0]
        target = r + delta
        if target < 0 or target >= len(self.lines):
            return
        self._begin()
        self._capture(min(r, target), max(r, target))
        line = self.lines.pop(r)
        self.lines.insert(target, line)
        self.cursor = (target, min(self.col, len(line)))
        self.anchor = None
        self._commit("step")

    def join_lines(self) -> None:
        """Join the current line with the next one (vim ``J``)."""
        if self.locked:
            return
        self._ensure_writable()
        r, c = self.cursor
        if r >= len(self.lines) - 1:
            return
        self._begin()
        cur = self.lines[r]
        nxt = self.lines[r + 1]
        if cur and not cur.endswith((" ", "\t")) and nxt and not nxt.startswith((" ", "\t")):
            # ``nxt`` is non-empty here (guarded above), so a single join
            # with a separating space is all that is needed.
            joined = cur + " " + nxt.lstrip(" \t")
        else:
            joined = cur + nxt
        self._capture(r, r + 1)
        self.lines[r] = joined
        del self.lines[r + 1]
        # Structural deletion (one row removed): rows below shift up, so
        # the dirty range must reach the last row of the document.
        self._note_dirty(r, len(self.lines) - 1)
        self.cursor = (r, min(c, len(joined)))
        self.anchor = None
        pend = self._pend
        assert pend is not None
        # rows r..r+1 collapsed into r
        pend.bot = r
        self._commit("step")

    def delete_to_line_start(self) -> None:
        """Delete from the start of the line up to the cursor (vim ctrl-u)."""
        if self.locked:
            return
        self._ensure_writable()
        r, c = self.cursor
        if c == 0:
            return
        self._begin()
        self._delete_range((r, 0), (r, c))
        self.cursor = (r, 0)
        self.anchor = None
        self._commit("step")

    def paste(self, below: bool = True, *, named: str | None = None) -> None:
        """Paste a register at the cursor (below it when *below*).

        With *named* the text comes from that explicit ``"`` register
        instead of the unnamed one; a missing named register is a no-op.
        """
        self._ensure_writable()
        text = (
            self.named_registers.get(named, "") if named is not None else self.register
        )
        if not text:
            return
        if text.endswith("\n"):
            # line-wise paste
            r = self.cursor[0]
            if below and r >= len(self.lines) - 1:
                # Pasting below the last line: set_cursor would clamp the
                # target row back onto r and split the current line, so the
                # pasted lines would land *above* the cursor's line.  Append
                # from the end of the last line instead (vim ``p`` inserts
                # after the current line).
                self.set_cursor((r, len(self.lines[r])))
                self.insert_text("\n" + text[:-1], kind="step")
                if text[:-1]:
                    self.move_line_end()
                    self.move_left()
                return
            target = r + 1 if below else r
            self.set_cursor((target, 0))
            self.insert_text(text[:-1] + "\n", kind="step")
            block = text[:-1].split("\n")
            last_row = target + len(block) - 1
            self.set_cursor((last_row, max(0, len(self.lines[last_row]) - 1)))
        else:
            self.insert_text(text, kind="step")
