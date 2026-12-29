"""Search & replace engine operating on :class:`TextBuffer` lines."""

from __future__ import annotations

import re
from bisect import bisect_left
from dataclasses import dataclass

from yate.editor_core import project_search
from yate.editor_core.buffer import BufferReadOnlyError, Pos, TextBuffer
from yate.logs import tracing

log = tracing.get_logger(__name__)


@dataclass
class Match:
    """One search hit: row plus start/end columns on that line."""

    row: int
    start: int
    end: int

    @property
    def pos(self) -> Pos:
        """Return the match start as a (row, col) position."""
        return (self.row, self.start)


class SearchEngine:
    """Holds the current query, options, matches and the active index."""

    def __init__(self) -> None:
        self.query: str = ""
        self.case_sensitive: bool = False
        self.use_regex: bool = False
        self.whole_word: bool = False
        # Kept sorted by (row, start); _nearest_index's bisect_left relies on it.
        self.matches: list[Match] = []
        self.index: int = -1

    # ---------------------------------------------------------------- query

    def _compile(self, query: str) -> re.Pattern[str] | None:
        return project_search.compile_query(
            query,
            case_sensitive=self.case_sensitive,
            use_regex=self.use_regex,
            whole_word=self.whole_word,
        )

    def update(self, query: str, buffer: TextBuffer) -> list[Match]:
        """Recompute all matches for *query* and reset the active index."""
        self.query = query
        self.matches = []
        self.index = -1
        pattern = self._compile(query)
        if pattern is None:
            return self.matches
        for row, line in enumerate(buffer.lines):
            for found in pattern.finditer(line):
                if found.start() == found.end():
                    continue
                self.matches.append(Match(row, found.start(), found.end()))
        log.debug("search %r: %d match(es)", query, len(self.matches))
        return self.matches

    # ------------------------------------------------------------- navigate

    def _nearest_index(self, pos: Pos, forward: bool) -> int:
        if not self.matches:
            return -1
        row, col = pos
        cursor = bisect_left(
            self.matches, (row, col), key=lambda m: (m.row, m.start)
        )
        if forward:
            return cursor if cursor < len(self.matches) else 0
        return cursor - 1 if cursor else len(self.matches) - 1

    def next(
        self, buffer: TextBuffer, *, forward: bool = True, from_pos: Pos | None = None
    ) -> Match | None:
        """Select the next (or previous) match in the buffer and return it.

        The first call after :meth:`update` starts from the match nearest
        the cursor (or *from_pos*); later calls step through the list.
        """
        if not self.matches:
            return None
        pos = from_pos if from_pos is not None else buffer.cursor
        if self.index < 0:
            self.index = self._nearest_index(pos, forward)
        else:
            step = 1 if forward else -1
            self.index = (self.index + step) % len(self.matches)
        match = self.matches[self.index]
        # set_cursor clears the vertical goal column (a stale pre-jump goal
        # would steer the next vertical motion); the selection anchor is
        # re-applied afterwards because set_cursor(None-select) drops it.
        buffer.set_cursor((match.row, match.end))
        buffer.anchor = (match.row, match.start)
        return match

    def current(self) -> Match | None:
        """Return the currently active match, or ``None`` when none is active."""
        if 0 <= self.index < len(self.matches):
            return self.matches[self.index]
        return None

    # -------------------------------------------------------------- replace

    def replace_current(self, buffer: TextBuffer, replacement: str) -> bool:
        """Replace the active match and refresh the match list; return success."""
        # Guarded here (not only in ``replace_range``) so the match rework
        # below never runs on a buffer the edit was refused for.
        if buffer.read_only:
            raise BufferReadOnlyError("buffer is read-only")
        match = self.current()
        if match is None:
            return False
        # Compile once: the backreference expansion and the row rescan below
        # share the same pattern, so the same query is never compiled twice.
        pattern = self._compile(self.query)
        if self.use_regex:
            text = buffer.lines[match.row][match.start : match.end]
            if pattern is not None:
                replacement = pattern.sub(replacement, text)
        buffer.replace_range((match.row, match.start), (match.row, match.end), replacement)
        # Rework matches incrementally: only the edited row can change, so
        # rescan just that row and keep every other row's matches untouched.
        row_matches: list[Match] = []
        if pattern is not None:
            for found in pattern.finditer(buffer.lines[match.row]):
                if found.start() == found.end():
                    continue
                row_matches.append(Match(match.row, found.start(), found.end()))
        matches: list[Match] = []
        spliced = False
        for other in self.matches:
            if other.row == match.row:
                if not spliced:
                    matches.extend(row_matches)
                    spliced = True
                continue
            matches.append(other)
        if not spliced:
            # Defensive: the active match always came from this row, but a
            # missing bucket must not silently drop the rescan result.
            matches.extend(row_matches)
        self.matches = matches
        # Same contract as ``update``: the caller re-anchors via ``next()``
        # from the cursor (which now sits at the end of the inserted text).
        self.index = -1
        return True

    def replace_all(self, buffer: TextBuffer, replacement: str) -> int:
        """Replace every match in one undoable step and return the count."""
        # Guarded before the bulk edit: the direct ``buffer.lines`` writes
        # below bypass the per-method guards, and failing midway through the
        # loop would leave the buffer half-replaced.
        if buffer.read_only:
            raise BufferReadOnlyError("buffer is read-only")
        matches = self.update(self.query, buffer)
        if not matches:
            return 0
        pattern = self._compile(self.query) if self.use_regex else None
        by_row: dict[int, list[Match]] = {}
        for match in matches:
            by_row.setdefault(match.row, []).append(match)
        count = 0
        # Build the new line texts first, then pick the write-back path: a
        # replacement containing newlines re-rows the buffer, which per-line
        # writes cannot express.
        new_lines = list(buffer.lines)
        for row, row_matches in by_row.items():
            line = buffer.lines[row]
            out: list[str] = []
            last = 0
            for match in sorted(row_matches, key=lambda m: m.start):
                out.append(line[last : match.start])
                text = line[match.start : match.end]
                repl = pattern.sub(replacement, text) if pattern is not None else replacement
                out.append(repl)
                last = match.end
                count += 1
            out.append(line[last:])
            new_lines[row] = "".join(out)
        # Only touched rows can carry a newline: untouched rows are verbatim
        # buffer lines, which per the buffer's line model never contain "\n".
        if any("\n" in new_lines[r] for r in by_row):
            # The replacement spans rows: replay the whole buffer through one
            # ``replace_range`` edit (it records its own single undo step),
            # skipping the manual commit below.
            last = len(buffer.lines) - 1
            buffer.replace_range(
                (0, 0), (last, len(buffer.lines[last])), "\n".join(new_lines)
            )
        else:
            # Bracket the bulk edit as one undoable history entry.
            before = buffer.snapshot()
            for row in by_row:
                buffer.lines[row] = new_lines[row]
            buffer.anchor = None
            # A replacement can be shorter than the match, which would leave the
            # cursor past the end of its line.  Views, the status bar and the
            # smoke harness' ``cursor_col`` invariant all assume a valid position,
            # so clamp it before the edit is recorded (undo restores the original
            # cursor via ``before``).
            row, col = buffer.cursor
            buffer.cursor = (row, min(col, len(buffer.lines[row])))
            buffer.commit(before, "step")
        self.update(self.query, buffer)
        return count
