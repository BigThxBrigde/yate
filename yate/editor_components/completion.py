"""The LSP completion popup: a small non-focusable floating widget.

The popup never takes focus -- the editor keeps receiving keys while it is
open and :class:`~yate.editor_components.view.EditorView` interprets
Tab/Enter/Up/Down/Esc against it.  Rendering is hand-drawn (Rich segments and
a manual box) so the size/position stay under exact control; positioning is
computed by the application and pushed in via :meth:`CompletionPopup.show`.

The same popup also shows buffer-based completions (words collected from the
open buffers plus filesystem paths) when no language server is active for the
current document -- see :func:`buffer_completions`.
"""

from __future__ import annotations

import heapq
import re
import weakref
from dataclasses import dataclass
from pathlib import Path
from typing import override

from rich.segment import Segment
from rich.style import Style
from textual.css.scalar import ScalarOffset
from textual.strip import Strip
from textual.widget import Widget

from yate.editor_core.buffer import TextBuffer
from yate.editor_lsp.client import Completion
from yate.paths import load_tcss

from yate.editor_components import theme

#: Maximum number of completion rows visible at once.
MAX_VISIBLE: int = 8

#: Hard cap on returned items; only this many are materialised per request.
MAX_ITEMS: int = 64

#: Completion item kinds reused from the LSP item kind table.
_KIND_TEXT: int = 0          # plain word / unknown
_KIND_FILE: int = 17         # "D" glyph, used for path entries here

#: Characters that count as part of an identifier prefix when completing.
_IDENT_RE: re.Pattern[str] = re.compile(r"[A-Za-z0-9_]")

#: A "word" in the buffer is a run of identifier characters; shorter runs are
#: noise and skipped.
_WORD_RE: re.Pattern[str] = re.compile(r"[A-Za-z_]\w{1,}")

#: Kind -> (letter, theme color attribute), mirroring the VS Code item kinds.
_KIND_GLYPHS: dict[int, tuple[str, str]] = {
    1: ("T", "fg"),
    2: ("m", "syn_function"),
    3: ("f", "syn_function"),
    4: ("c", "syn_type"),
    5: ("F", "syn_property"),
    6: ("v", "syn_property"),
    7: ("C", "syn_type"),
    8: ("I", "syn_type"),
    9: ("M", "syn_keyword"),
    10: ("p", "syn_property"),
    11: ("u", "syn_constant"),
    12: ("v", "syn_property"),
    13: ("E", "syn_type"),
    14: ("k", "syn_keyword"),
    15: ("s", "syn_string"),
    16: ("#", "syn_constant"),
    17: ("D", "syn_constant"),
    18: ("R", "syn_constant"),
    19: ("d", "syn_constant"),
    20: ("e", "syn_type"),
    21: ("N", "syn_constant"),
    22: ("S", "syn_type"),
    23: ("x", "syn_keyword"),
    24: ("o", "syn_operator"),
    25: ("t", "syn_type"),
}


class CompletionPopup(Widget):
    """Floating completion list rendered above the editor (no focus grab)."""

    can_focus = False

    DEFAULT_CSS = load_tcss("completion-popup.tcss")

    def __init__(
        self,
        *,
        # Named widget params (mirrors textual.widget.Widget.__init__ as of
        # 8.2.8); construction sites pass only ``id=`` through here (plan R9).
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
        disabled: bool = False,
    ) -> None:
        super().__init__(name=name, id=id, classes=classes, disabled=disabled)
        self.items: list[Completion] = []
        self.index = 0
        self.prefix = ""
        self._anchor: tuple[int, int] | None = None

    def on_mount(self) -> None:
        """Start hidden; :meth:`show` makes the popup visible."""
        self.display = False

    # -------------------------------------------------------------- state

    @property
    def is_open(self) -> bool:
        """Whether the popup is visible and holds at least one item."""
        return bool(self.display) and bool(self.items)

    @property
    def item_count(self) -> int:
        """Number of completion items currently held."""
        return len(self.items)

    def selected(self) -> Completion | None:
        """Return the currently highlighted item, or ``None`` when empty."""
        if not self.items:
            return None
        return self.items[self.index]

    def show(
        self,
        items: list[Completion],
        prefix: str,
        anchor: tuple[int, int],
        inner_size: tuple[int, int],
        gutter: int,
        origin_y: int = 0,
    ) -> None:
        """Display *items* near the cursor.

        *anchor* is the cursor cell (col, row) relative to the editor's text
        area; *inner_size* is the editor's (width, height) in cells; *gutter*
        is the gutter width in cells; *origin_y* is the offset of the editor
        inside the popup's parent (tab bar + breadcrumbs rows).
        """
        if not items:
            self.close()
            return
        self.items = items
        self.index = 0
        self.prefix = prefix
        self._anchor = anchor

        visible = min(len(items), MAX_VISIBLE)
        box_w = self._compute_width()
        box_h = visible + 2

        # Horizontal: prefer starting at the cursor column, flip left if it
        # would overflow the editor's right edge.
        x = min(gutter + anchor[0], max(0, inner_size[0] - box_w))
        x = max(0, x)
        # Vertical: open below the cursor unless there is not enough room;
        # then open above it.
        top_limit = origin_y + inner_size[1]
        below = origin_y + anchor[1] + 1
        if below + box_h <= top_limit:
            y = below
        else:
            y = max(origin_y, origin_y + anchor[1] - box_h + 1)

        self.styles.width = box_w
        self.styles.height = box_h
        self.styles.offset = ScalarOffset.from_offset((x, y))
        self.display = True
        self.refresh()

    def close(self) -> None:
        """Hide the popup and drop all completion state."""
        self.items = []
        self.index = 0
        self.prefix = ""
        self._anchor = None
        self.display = False

    def select_next(self) -> None:
        """Advance the highlight to the next item (wrapping around)."""
        if self.items:
            self.index = (self.index + 1) % len(self.items)
            self.refresh()

    def select_prev(self) -> None:
        """Move the highlight to the previous item (wrapping around)."""
        if self.items:
            self.index = (self.index - 1) % len(self.items)
            self.refresh()

    # ------------------------------------------------------------- render

    def _compute_width(self) -> int:
        widest = 0
        for item in self.items:
            label_cells = theme.cell_len(item.label)
            detail_cells = theme.cell_len(item.detail) if item.detail else 0
            total = 1 + 1 + 1 + label_cells + (2 + detail_cells if detail_cells else 0) + 1
            widest = max(widest, total)
        return max(24, min(60, widest))

    @override
    def render_line(self, y: int) -> Strip:
        """Render one popup row: border, item (glyph, label, detail) or filler."""
        t = theme.active()
        width = int(self.styles.width.value) if self.styles.width is not None else 40
        height = int(self.styles.height.value) if self.styles.height is not None else 0
        segments: list[Segment] = []
        if y == 0:
            segments.append(Segment(" " + " " * (width - 2) + " ",
                                    Style(bgcolor=t.panel)))
            return Strip(segments)
        if y == height - 1:
            segments.append(Segment(" " + " " * (width - 2) + " ",
                                    Style(bgcolor=t.panel)))
            return Strip(segments)

        idx = y - 1
        if idx >= len(self.items):
            return Strip([Segment(" " * width, Style(bgcolor=t.panel))])
        item = self.items[idx]
        selected = idx == self.index
        bg = t.selection_bg if selected else t.panel
        glyph, color_attr = _KIND_GLYPHS.get(item.kind, (" ", "fg_dim"))
        glyph_color = getattr(t, color_attr, t.fg)

        cells = 1  # leading space
        segments.append(Segment(" ", Style(bgcolor=bg)))
        segments.append(Segment(glyph, Style(color=glyph_color, bgcolor=bg, bold=True)))
        segments.append(Segment(" ", Style(bgcolor=bg)))
        cells += 2

        label_budget = width - cells - 1
        if item.detail:
            label_budget -= min(26, theme.cell_len(item.detail) + 2)
        label = item.label
        if theme.cell_len(label) > label_budget:
            label = theme.truncate_to_cells(label, max(4, label_budget - 1)) + "…"
        label_style = Style(
            color=t.fg_bright if selected else t.fg,
            bgcolor=bg,
            bold=selected,
        )
        segments.append(Segment(label, label_style))
        cells += theme.cell_len(label)

        if item.detail:
            gap = max(1, width - cells - theme.cell_len(item.detail) - 2)
            segments.append(Segment(" " * gap, Style(bgcolor=bg)))
            cells += gap
            detail_budget = width - cells - 1
            detail = item.detail
            if theme.cell_len(detail) > detail_budget:
                detail = theme.truncate_to_cells(detail, max(4, detail_budget - 1)) + "…"
            segments.append(Segment(detail, Style(color=t.fg_dim, bgcolor=bg)))
            cells += theme.cell_len(detail)

        if cells < width:
            segments.append(Segment(" " * (width - cells), Style(bgcolor=bg)))
        return Strip(segments)


# ------------------------------------------------------- buffer completion

def _ident_prefix(line: str, col: int) -> tuple[str, int]:
    """Identifier prefix ending at *col* and its start column.

    A prefix is a run of ``[A-Za-z0-9_]`` immediately left of the cursor.
    Paths containing ``/``, ``\\`` or ``~`` are also treated as a prefix so
    filesystem completions can kick in.
    """
    col = min(col, len(line))
    i = col
    while i > 0:
        ch = line[i - 1]
        if _IDENT_RE.match(ch) or ch in "/\\~":
            i -= 1
        else:
            break
    return line[i:col], i


def _words_from_buffer(buf: TextBuffer, exclude_row: int) -> set[str]:
    """All identifier-like words in *buf* (skipping the cursor row).

    Reads the per-version aggregate counts maintained by
    :func:`_buffer_row_words` instead of re-unioning every cached row on
    each request.  Occurrence counts keep a word that also appears on the
    excluded row (union semantics, not subtraction).
    """
    rows = _buffer_row_words(buf)
    cached = _row_word_cache.get(buf)
    if cached is None:  # unreachable: _buffer_row_words always stores a slot
        return set()
    counts = cached.counts
    if exclude_row < 0:
        return set(counts)
    excluded = rows.get(exclude_row)
    if not excluded:
        return set(counts)
    return {
        word for word, count in counts.items() if count > (1 if word in excluded else 0)
    }


@dataclass
class _RowWords:
    """Cached per-row word sets of one buffer at one content version.

    ``rows`` maps a row index to its identifier word set; on a version
    mismatch only the rows inside the buffer's pending dirty range are
    recomputed and the rest are carried over (plan P7), so an edit on one
    line no longer re-scans the whole document.
    """

    content_version: int
    rows: dict[int, frozenset[str]]
    #: Row count of the buffer at the cached version; a mismatch means a
    #: structural add/remove shifted rows, forcing a recompute down to the
    #: end of the document (defence in depth beside the buffer's own
    #: dirty-range contract).
    row_count: int
    #: Word -> occurrence count across all rows.  Updated in place with the
    #: dirty rows so a completion request reads O(unique words) instead of
    #: unioning every row of a large buffer.
    counts: dict[str, int]


#: Per-row word sets cached per buffer (one slot each, weakly keyed).
#: Scanning every open buffer per keystroke dominated completion latency on
#: large files; each buffer holds its last computed :class:`_RowWords` and a
#: version mismatch triggers an incremental (dirty-range limited) recompute
#: that overwrites the slot.  The weak key tracks the buffer itself, so a
#: closed buffer's entry disappears with it and the cache size is naturally
#: bounded by the number of live buffers.
_row_word_cache: weakref.WeakKeyDictionary[TextBuffer, _RowWords] = (
    weakref.WeakKeyDictionary()
)


def scan_row_words(line: str) -> frozenset[str]:
    """Word set of one line (single scan point, also the test seam)."""
    return frozenset(_WORD_RE.findall(line))


def _buffer_row_words(buf: TextBuffer) -> dict[int, frozenset[str]]:
    """Per-row identifier words of *buf*, cached per content version.

    A version match returns the cached rows untouched.  Otherwise the
    buffer's *non-consuming* dirty-range peek
    (:attr:`TextBuffer.dirty_range`) limits the recompute to the edited
    rows -- the completion path must never call the consuming
    ``take_dirty_range``, which is reserved for the highlight diff.
    Without a pending dirty range (nothing tracked, or already consumed
    elsewhere) the conservative fallback recomputes every row once.
    """
    cached = _row_word_cache.get(buf)
    version = buf.content_version
    if cached is not None and cached.content_version == version:
        return cached.rows
    dirty = buf.dirty_range
    if cached is None or dirty is None:
        rows = {
            r: scan_row_words(line) for r, line in enumerate(buf.lines)
        }
        counts: dict[str, int] = {}
        for words in rows.values():
            for word in words:
                counts[word] = counts.get(word, 0) + 1
        _row_word_cache[buf] = _RowWords(version, rows, len(buf.lines), counts)
        return rows

    # Incremental update: mutate the cached rows and aggregate counts in
    # place, touching only the dirty rows (plus rows past a truncated end).
    top, bottom = dirty
    if cached.row_count != len(buf.lines):
        bottom = len(buf.lines) - 1
    for r in range(max(0, top), min(bottom, len(buf.lines) - 1) + 1):
        new_words = scan_row_words(buf.lines[r])
        for word in cached.rows.get(r, ()):
            cached.counts[word] -= 1
            if cached.counts[word] == 0:
                del cached.counts[word]
        for word in new_words:
            cached.counts[word] = cached.counts.get(word, 0) + 1
        cached.rows[r] = new_words
    for r in [row for row in cached.rows if row >= len(buf.lines)]:
        for word in cached.rows.pop(r):
            cached.counts[word] -= 1
            if cached.counts[word] == 0:
                del cached.counts[word]
    cached.content_version = version
    cached.row_count = len(buf.lines)
    return cached.rows


def clear_row_word_cache() -> None:
    """Public test/tool seam: drop every cached row-word entry.

    The cache is keyed weakly by buffer, so production code never needs to
    clear it; this exists so tests can isolate runs without reaching for
    the private mapping (the ``highlight_probe`` precedent).
    """
    _row_word_cache.clear()


def row_words(buf: TextBuffer) -> dict[int, frozenset[str]]:
    """Public read-only view of the per-row word cache (test/tool seam).

    Same computation the candidate builder uses internally; exists so
    tests can exercise the cache without private-name access (the
    ``highlight_probe`` precedent).
    """
    return _buffer_row_words(buf)


def _path_completions(prefix: str, base_dir: Path | None = None) -> list[str]:
    """Filesystem entries matching a path *prefix*.

    Relative prefixes resolve against *base_dir* (the workspace root) when
    given, otherwise against the process cwd.  A prefix that ends in a
    separator names a directory and completes that directory's children;
    otherwise its last component is the needle to match -- except a bare
    ``~``/``~user`` stem, which ``expanduser`` maps to a real directory:
    there the prefix itself is the completed directory and all of its
    children are offered, keeping the typed stem so the accepted path
    still expands back to the same place.  Returns candidate strings that
    extend the prefix; directories get a trailing slash.
    """
    try:
        expanded = Path(prefix).expanduser()
    except RuntimeError:
        # POSIX raises for "~unknown-user"; fall back to the literal path
        # (which will not exist, so the completion below returns empty).
        expanded = Path(prefix)
    ends_with_separator = prefix.endswith(("/", "\\"))
    # ``Path`` drops a trailing separator, so for separator-ended prefixes
    # the directory itself is the target ("pkg/" -> children of pkg) and
    # the needle is empty.  A tilde stem only takes the whole-directory
    # path when expanduser actually rewrote it: a plain "~"-prefixed name
    # deeper in the path ("pkg/~tmp") is an ordinary needle, not a tilde
    # expression.
    tilde_dir = (
        not ends_with_separator
        and expanded != Path(prefix)
        and prefix.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].startswith("~")
    )
    try:
        parent = expanded if (ends_with_separator or tilde_dir) else expanded.parent
        if ends_with_separator or tilde_dir:
            needle = ""
            dir_part = prefix if ends_with_separator else prefix + "/"
        else:
            cut = max(prefix.rfind("/"), prefix.rfind("\\")) + 1
            needle = prefix[cut:].lower()
            dir_part = prefix[:cut]
    except ValueError:
        return []
    if not parent.is_absolute() and base_dir is not None:
        parent = base_dir / parent
    if not parent.exists() or not parent.is_dir():
        return []
    try:
        entries = sorted(parent.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return []
    results: list[str] = []
    for entry in entries:
        name = entry.name
        if not name.lower().startswith(needle):
            continue
        candidate = dir_part + name
        if entry.is_dir():
            candidate += "/"
        results.append(candidate)
    return results


def buffer_completions(
    buf: TextBuffer,
    row: int,
    col: int,
    extra_buffers: list[TextBuffer] | None = None,
    base_dir: Path | None = None,
) -> tuple[list[Completion], str, int]:
    """Build completion items from the open buffers (+ filesystem paths).

    Returns ``(items, prefix, prefix_start_col)``.  The popup caller uses
    *prefix* and the start column to position and (on accept) replace the
    typed prefix.  Words are taken from every open buffer (the current row
    excluded so the half-typed word itself does not compete); when the
    prefix contains a path separator, filesystem entries are offered too.
    """
    line = buf.lines[row] if row < buf.line_count else ""
    prefix, start_col = _ident_prefix(line, col)
    items: list[Completion] = []

    if not prefix:
        return items, prefix, start_col

    is_path = any(ch in prefix for ch in "/\\~")
    needle = prefix.lower()

    # 1) words from the current buffer and any extra open buffers
    seen: set[str] = set()
    candidates = _words_from_buffer(buf, row)
    for other in extra_buffers or []:
        candidates |= _words_from_buffer(other, -1)
    for word in candidates:
        if word.lower().startswith(needle) and word != prefix:
            seen.add(word)
    # 2) filesystem entries (only when the prefix looks like a path).
    # Built before the words so they claim their slots first: a path-looking
    # prefix means the user is typing a path, and a word set that fills
    # MAX_ITEMS would otherwise push every path candidate out of the final
    # trim (review M2).
    path_items: list[Completion] = []
    if is_path:
        for candidate in _path_completions(prefix, base_dir):
            if candidate == prefix:
                continue
            path_items.append(
                Completion(
                    label=Path(candidate).name + ("/" if candidate.endswith("/") else ""),
                    insert_text=candidate,
                    detail="path",
                    kind=_KIND_FILE,
                    range_start_row=row,
                    range_start_col=start_col,
                    range_end_row=row,
                    range_end_col=col,
                )
            )
        path_items = path_items[:MAX_ITEMS]

    # Materialise only the visible top-k: sorting every matching word and
    # building a Completion for each was O(matches) on every refresh.  The
    # budget is what the reserved path items leave, so the total stays
    # within MAX_ITEMS without a post-hoc trim.
    for word in heapq.nsmallest(MAX_ITEMS - len(path_items), seen):
        items.append(
            Completion(
                label=word,
                insert_text=word,
                detail="word",
                kind=_KIND_TEXT,
                range_start_row=row,
                range_start_col=start_col,
                range_end_row=row,
                range_end_col=col,
            )
        )
    items.extend(path_items)
    return items, prefix, start_col
