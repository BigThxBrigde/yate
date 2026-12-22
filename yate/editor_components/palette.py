"""VS Code-style command palette and quick file open (fuzzy filtered modal).

Three modes share one widget:

* ``"files"`` (ctrl+p): fuzzy search over the workspace files, enter opens.
* ``"commands"`` (alt+shift+p): fuzzy search over
  ``:`` commands, enter runs.
* ``"recent"`` (:recent): files-style list over the session MRU entries
  only; the ``files`` mode additionally leads with a recent group when an
  MRU snapshot is injected.

The fuzzy matcher is a plain subsequence scorer (fzf-style): every query
character must appear in order; matches at word starts / path boundaries
score better than gap matches.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import NamedTuple, cast, override

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.events import Key
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from yate.config import FilePreviewConfig
from yate.keymaps.base import ActionRunner
from yate.logs import tracing
from yate.paths import load_tcss
from yate.registries import ActionRegistry, Command, CommandRegistry
from yate.services.workspace import Workspace
from yate.session import RecentFiles

from yate.editor_components import theme
from yate.editor_components.icons import GEAR, KEYBOARD, icon_for_path
from yate.editor_components.preview import (
    PreviewCache,
    PreviewData,
    PreviewLog,
    load_preview_worker,
    preview_text,
)
from yate.editor_components.worker_spawn import (
    WidgetSpawnFactory,
    WorkerSpawn,
    plain_widget_spawn,
)

#: maximum number of result rows rendered under the input
MAX_VISIBLE: int = 12

#: row cap of the recent-files group: the Ctrl+P group shows
#: ``min(mru_size, RECENT_GROUP_CAP)`` entries (overview AC6)
RECENT_GROUP_CAP: int = 10

#: placeholder of the commands-mode query input; shared by ``compose`` and
#: :meth:`PaletteScreen._exit_argument_mode` so the wording cannot drift.
_COMMANDS_PLACEHOLDER: str = "search commands and actions by name…"

log = tracing.get_logger(__name__)


class CommandPayload(NamedTuple):
    """``:`` command row: run *name* through the command runner."""

    name: str


class ActionPayload(NamedTuple):
    """Keymap action row: dispatch *name* through the action registry."""

    name: str


class ArgPayload(NamedTuple):
    """Argument-mode row: submit the full ``cmd value`` line *full*."""

    full: str


#: Palette row payload (plan R10): files/recent rows carry a :class:`Path`,
#: commands rows a tagged command / action, argument rows the full line.
#: A discriminated union beats ``Any``: every consumer narrows by ``isinstance``
#: instead of trusting arbitrary wire values.
type PalettePayload = Path | CommandPayload | ActionPayload | ArgPayload


def fuzzy_match(query: str, target: str) -> tuple[int, list[int]] | None:
    """Subsequence-match *query* against *target* (case insensitive).

    Returns ``(score, matched_indices)`` (lower score = better) or ``None``
    when the query is not a subsequence of the target.
    """
    return _match_lowered(query.lower(), target.lower(), query, target)


def _match_lowered(
    q: str, t: str, query: str, target: str
) -> tuple[int, list[int]] | None:
    """Core of :func:`fuzzy_match` with the case-folding already done.

    *q* is the lowered query and *t* the lowered *target* (matched indices
    point into the original *target*, whose and *query*'s raw case only
    feed the exact-case bonus).  Palette refiltering calls this directly
    with pre-lowered entries so a keystroke does not re-``lower()`` every
    candidate string.
    """
    matched: list[int] = []
    score = 0
    ti = 0
    for qi, qch in enumerate(q):
        # skip whitespace in the query (typing "ctrlp" matches "ctrl p")
        if qch.isspace():
            continue
        idx = t.find(qch, ti)
        if idx == -1:
            return None
        matched.append(idx)
        if idx == ti and qi > 0:
            penalty = 0  # consecutive characters: best score
        elif idx == 0 or t[idx - 1] in "/\\._- ":
            penalty = 1  # word / path boundary start
        else:
            penalty = 2 + (idx - ti)  # gap penalty
        score += penalty
        # exact-case bonus
        if target[idx] == query[qi]:
            score -= 1
        ti = idx + 1
    return (score, matched)


def _fold_name(name: str) -> str:
    """Collapse ``-`` / ``_`` so one verb cannot be listed twice.

    ``:`` commands are kebab-case (``file-manager``) while keymap actions are
    snake_case (``file_manager``); both tables feed this palette.  Folding is
    length-preserving, so matched indices from :func:`_match_lowered` still
    address the original display string.
    """
    return name.lower().replace("-", "_")


class PaletteScreen(ModalScreen[None]):
    """Fuzzy palette overlay for files (quick open) or commands."""

    BINDINGS = [
        ("escape", "dismiss", "close"),
        ("ctrl+c", "dismiss", "close"),
    ]

    DEFAULT_CSS = load_tcss("palette-screen.tcss")

    def __init__(
        self,
        mode: str,
        *,
        workspace: Workspace,
        commands: CommandRegistry,
        actions: ActionRegistry,
        open_path: Callable[[Path], None],
        focus_editor: Callable[[], None],
        execute_action: ActionRunner,
        run_command: Callable[[str], None],
        refresh: Callable[[], None],
        preview: FilePreviewConfig,
        recent: RecentFiles | None = None,
        make_spawn: WidgetSpawnFactory | None = None,
        # Named screen params (mirrors textual.screen.Screen.__init__ as of
        # 8.2.8); construction sites pass only ``id=`` through here (plan R9).
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        """Store collaborators; *preview* configures the ctrl+p preview pane.

        ``enable`` / ``position`` / ``size`` gate the pane's existence, side
        and width (files mode only); ``max_lines`` / ``max_size`` cap the
        worker's read.  Commands mode and ``enable = False`` keep the legacy
        DOM exactly.  *recent* injects the session MRU: a non-empty snapshot
        leads the files-mode list with a recent group and enables the
        ``recent`` mode; ``None`` keeps the legacy behavior untouched.
        """
        super().__init__(name=name, id=id, classes=classes)
        self.workspace = workspace
        self.commands = commands
        self.actions = actions
        self.open_path = open_path
        self.focus_editor = focus_editor
        self.execute_action = execute_action
        self.run_command = run_command
        #: Editor repaint hook (named apart from ``Widget.refresh``).
        self.refresh_ui = refresh
        self.preview = preview
        self.recent = recent
        self.mode = mode  # "files" | "commands" | "recent"
        # Teardown-gated widget spawn (worker_spawn.py); production wiring
        # injects the app-scoped factory, headless tests keep the plain verb.
        self._spawn: WorkerSpawn = (
            plain_widget_spawn(self) if make_spawn is None else make_spawn(self)
        )
        #: files-like modes share the file-entry pipeline (worker index,
        #: path payloads, file icons, preview pane); commands mode does not
        self._files_like: bool = self.mode in ("files", "recent")
        self._entries: list[tuple[str, str, PalettePayload]] = []
        #: lower-cased mirrors of ``_entries`` columns, rebuilt together with
        #: them: refilter runs per keystroke and must not re-``lower()`` every
        #: candidate string each time (issue IKKSHY profiling)
        self._entries_lower: list[str] = []
        self._hints_lower: list[str] = []
        self._filtered: list[tuple[int, list[int], int]] = []  # (score, hits, idx)
        self._cursor = 0
        # shown in the results pane while the file index builds in a thread
        self._status_message: str | None = None
        # preview payloads keyed by path; validity is judged per probe via
        # the entry's mtime_ns/size pair (see PreviewCache.get)
        self._preview_cache = PreviewCache()
        #: ``None`` = command list mode; the command name = argument mode for
        #: that command (entered from a command whose ``arg_completer`` runs).
        self._arg_mode: str | None = None
        #: recency rank per listed recent path (0 = newest); a snapshot
        #: parallel to ``_entries`` so the sort key can order by recency
        #: without changing the entry payload shape (plan B6)
        self._recent_ranks: dict[Path, int] = {}
        #: length of the recent group inside ``_entries``; drives the group
        #: headers in ``_render_results``
        self._recent_rows: int = 0
        #: True while ``refilter`` shows the empty-query grouped view
        #: (recent rows first, then workspace files); group headers render
        #: only in this view -- with a query the rows are score-ordered and
        #: no longer grouped
        self._grouped_view: bool = False

    @property
    def filtered_count(self) -> int:
        """Number of rows currently visible after filtering."""
        return len(self._filtered)

    @property
    def cursor_index(self) -> int:
        """Index of the highlighted row within the filtered results."""
        return self._cursor

    # --------------------------------------------------------------- data

    def _collect_file_entries(self) -> list[tuple[str, str, PalettePayload]]:
        """Walk the workspace and build ``(label, hint, path)`` rows.

        Pure data prep (filesystem traversal + ``resolve`` per file), safe
        to run in a worker thread; it must not touch Textual widgets.
        """
        entries: list[tuple[str, str, PalettePayload]] = []
        if self.workspace.root is not None:
            root = self.workspace.root
            paths = self.workspace.walk_files()
        else:
            root = Path.cwd()
            paths = _walk(root)
        for path in paths:
            try:
                label = str(path.resolve().relative_to(root.resolve()))
            except ValueError:
                label = path.name
            entries.append((label.replace("\\", "/"), "", path))
        return entries

    def _recent_entries(self) -> list[tuple[str, str, PalettePayload]]:
        """Build ``(label, hint, path)`` rows from the MRU snapshot (newest first).

        Missing paths are skipped (a vanished file must not surface as an
        unopenable row) and the group is capped at :data:`RECENT_GROUP_CAP`
        rows, so the Ctrl+P group shows ``min(mru_size, RECENT_GROUP_CAP)``
        entries.  Each listed path also records its recency rank in
        ``_recent_ranks`` (0 = newest) for the sort key; the snapshot is
        rebuilt on every call so a stale rank can never survive.  Pure data
        prep on the UI thread: ``RecentFiles.items()`` returns an immutable
        tuple snapshot, and the ``exists()`` probes are bounded by the group
        cap plus skipped entries.
        """
        rows: list[tuple[str, str, PalettePayload]] = []
        self._recent_ranks = {}
        self._recent_rows = 0
        if self.recent is None:
            return rows
        root = self.workspace.root if self.workspace.root is not None else Path.cwd()
        for rank, path in enumerate(self.recent.items()):
            if not path.exists():
                continue
            try:
                label = str(path.resolve().relative_to(root.resolve()))
            except ValueError:
                # outside the workspace root: keep the absolute posix path
                label = str(path.resolve())
            rows.append((label.replace("\\", "/"), "recent", path))
            self._recent_ranks[path] = rank
            if len(rows) >= RECENT_GROUP_CAP:
                break
        self._recent_rows = len(rows)
        return rows

    def _build_command_entries(self) -> None:
        """Merge the ``:`` command table and the action registry.

        Every entry carries its full name plus a description, so both
        commands (``w``, ``theme`` ...) and keymap actions (``save``,
        ``move_left`` ...) -- including ones registered by extensions --
        are reachable from the palette.  A name present in both tables
        resolves to the ``:`` command (the same spelling typed on the ex
        line) and the raw action duplicate is dropped.  ``:`` commands use
        kebab-case while actions use snake_case, so deduplication folds
        ``-`` / ``_``; otherwise ``file-manager`` and ``file_manager``
        both show up for the same verb (issue: command palette duplicate).
        """
        entries: list[tuple[str, str, PalettePayload]] = []
        for name in self.commands.names():
            # hide "palette" itself — opening the palette from inside the
            # palette would be a no-op and feels like recursion
            if name == "palette":
                continue
            entries.append((name, self.commands.describe(name), CommandPayload(name)))
        command_names = {_fold_name(name) for name, _h, _p in entries}
        for name, description in self.actions.describe():
            if _fold_name(name) in command_names:
                continue
            entries.append((name, description, ActionPayload(name)))
        entries.sort(key=lambda entry: entry[0])
        self._set_entries(entries)

    def _set_entries(self, entries: list[tuple[str, str, PalettePayload]]) -> None:
        """Store *entries* and the lower-cased mirrors :meth:`refilter` scores against.

        Commands mode folds ``-`` / ``_`` in the mirrors so the surviving
        ``:`` command stays reachable under either spelling; files mode keeps
        paths verbatim (a filename's hyphen must not match an underscore).
        """
        self._entries = entries
        fold = self.mode == "commands"
        self._entries_lower = [
            _fold_name(display) if fold else display.lower()
            for display, _hint, _payload in entries
        ]
        self._hints_lower = [
            _fold_name(hint) if fold else hint.lower()
            for _display, hint, _payload in entries
        ]

    async def _index_files(self) -> None:
        """Build the file list in a thread so large workspaces do not
        freeze the UI when the palette opens.  The ``is_attached`` guard
        below is defensive redundancy: unmount cancels the worker, so it
        is not reachable in normal flow.

        The workspace walk stays in the worker thread; the recent rows are
        merged on the UI thread afterwards (``RecentFiles.items()`` is a
        cheap tuple snapshot).  Files mode leads with the recent group and
        drops workspace duplicates of already-listed recent paths; recent
        mode lists the MRU only and skips the walk entirely -- its rows
        would be computed and discarded, so ``:recent`` opens instantly
        regardless of workspace size (review round 1, m3).
        """
        if self.mode == "recent":
            workspace_entries: list[tuple[str, str, PalettePayload]] = []
        else:
            try:
                workspace_entries = await asyncio.to_thread(
                    self._collect_file_entries
                )
            except OSError as exc:
                log.warning("palette file index failed: %s", exc)
                workspace_entries = []
        # is_mounted never resets on unmount; is_attached mirrors Textual's
        # own mount check.
        if not self.is_attached:
            return
        recent_rows = self._recent_entries()
        if self.mode == "recent":
            entries = recent_rows
        else:
            listed = {payload for _d, _h, payload in recent_rows}
            entries = recent_rows + [
                e for e in workspace_entries if e[2] not in listed
            ]
        if self.mode == "recent" and not entries:
            self._status_message = " no recent files"
        else:
            self._status_message = None
        self._set_entries(entries)
        query = self.query_one("#palette-input", Input).value
        self.refilter(query)

    def refilter(self, query: str) -> None:
        """Rescore entries against *query* and re-render the result list.

        Scores against the pre-lowered entry mirrors (``_entries_lower`` /
        ``_hints_lower``) with the query lowered once per keystroke; the
        per-candidate ``str.lower()`` allocations used to dominate large
        workspaces (issue IKKSHY profiling).

        With an empty query on files-like modes, a non-empty recent group
        short-circuits scoring: ``_entries`` is built recent-first, so the
        visible window already shows the Recent files group followed by the
        workspace files.  Non-empty queries score every entry and sort by
        ``(score, recency rank, display)`` -- equally-scoring candidates
        order most-recent-first (issue 4.5).
        """
        commands_mode = self.mode == "commands"
        q = _fold_name(query) if commands_mode else query.lower()
        self._grouped_view = bool(
            self._files_like and not q and self.recent is not None and self._recent_rows
        )
        if self._grouped_view:
            # Recent rows keep their MRU order; the workspace tail follows
            # the legacy empty-query display order (lexicographic), so both
            # empty states of files mode look the same (review round 1, m4).
            recent = list(range(min(self._recent_rows, len(self._entries))))
            tail = list(range(self._recent_rows, len(self._entries)))
            tail.sort(key=lambda i: self._entries_lower[i])
            self._filtered = [
                (0, [], i) for i in (recent + tail)[:MAX_VISIBLE]
            ]
            self._cursor = 0
            self._render_results()
            self._update_preview()
            return
        scored: list[tuple[int, list[int], int]] = []
        for i, (display, hint, _payload) in enumerate(self._entries):
            match = _match_lowered(q, self._entries_lower[i], query, display)
            hits: list[int] = []
            if match is not None:
                score, hits = match
            elif commands_mode and hint:
                # description-only matches (e.g. "save" finds :w) rank
                # below every name match
                desc_match = _match_lowered(q, self._hints_lower[i], query, hint)
                if desc_match is None:
                    continue
                score = desc_match[0] + 1000
            else:
                continue
            scored.append((score, hits, i))
        scored.sort(
            key=lambda item: (
                item[0], self._recency_of(item[2]), self._entries_lower[item[2]]
            )
        )
        self._filtered = scored[:MAX_VISIBLE]
        self._cursor = 0
        self._render_results()
        self._update_preview()

    def _recency_of(self, idx: int) -> int:
        """Recency rank of entry *idx* (lower = more recent).

        Entries whose payload is a path listed in ``_recent_ranks`` return
        their MRU rank; every other entry -- workspace-only files, command
        / action tuples -- returns ``10**9`` so it sorts after all recent
        files at equal score.
        """
        payload = self._entries[idx][2]
        if isinstance(payload, Path):
            rank = self._recent_ranks.get(payload)
            if rank is not None:
                return rank
        return 10**9

    # -------------------------------------------------------------- render

    def _render_results(self) -> None:
        t = theme.active()
        results = self.query_one("#palette-results", Static)
        text = Text()
        if self._status_message is not None:
            text.append(self._status_message, style=t.fg_dim)
            results.update(text)
            return
        if not self._filtered:
            text.append("  no matches", style=t.fg_dim)
            results.update(text)
            return
        for row, (_score, hits, idx) in enumerate(self._filtered):
            # group headers are render-only: they never occupy a _filtered
            # slot, so _cursor semantics are unchanged.  They render only in
            # the empty-query grouped view (with a query the rows are
            # score-ordered and no longer grouped).  row == _recent_rows is
            # only reached when a workspace row is visible.
            if self._grouped_view and row == 0:
                text.append("  Recent files\n", style=t.fg_dim)
            if self._grouped_view and row == self._recent_rows:
                text.append("  Files\n", style=t.fg_dim)
            display, hint, payload = self._entries[idx]
            selected = row == self._cursor
            bg = t.accent if selected else None
            base = f"bold {t.on_accent}" if selected else t.fg
            if self._files_like:
                icon = icon_for_path(display.rsplit("/", 1)[-1], False)
            elif self.mode == "commands" and isinstance(payload, ActionPayload):
                icon = KEYBOARD
            else:
                icon = GEAR
            text.append(" ", style=f"on {bg}" if bg else "")
            text.append(icon + " ", style=(f"{t.on_accent} on {bg}") if selected else t.fg_dim)
            hit_set = set(hits)
            for ci, ch in enumerate(display):
                style = (
                    f"bold {t.on_accent} on {bg}"
                    if selected
                    else (f"bold {t.accent}" if ci in hit_set else base)
                )
                text.append(ch, style=style)
            if hint:
                # cell count, not codepoints: a CJK filename occupies two
                # cells per glyph and would otherwise shift the hint column
                pad = max(1, 30 - theme.cell_len(display))
                text.append(" " * pad, style=f"on {bg}" if bg else "")
                text.append(hint, style=(f"{t.panel} on {bg}") if selected else t.fg_dim)
            text.append("\n")
        results.update(text)

    # ------------------------------------------------------------- preview

    def _preview_pane(self) -> PreviewLog:
        """Build the preview pane widget with its configured percent width."""
        pane = PreviewLog(id="palette-preview")
        # geometry is component-owned (theme rule): the width comes from the
        # config; colors stay in palette-screen.tcss / theme.active()
        pane.styles.width = f"{self.preview.size}%"
        return pane

    def _selected_path(self) -> Path | None:
        """Path payload of the highlighted entry, or ``None`` without one."""
        if (
            not self._files_like
            or self._status_message is not None
            or not self._filtered
        ):
            return None
        _score, _hits, idx = self._filtered[self._cursor]
        # files-like modes only build Path payloads (plan R10 union)
        path: Path = cast(Path, self._entries[idx][2])
        return path

    def _update_preview(self) -> None:
        """Refresh the preview pane for the highlighted file (files-like modes).

        Cache hits (validated by mtime/size) re-render at once; misses show
        a loading note and spawn the exclusive read+tokenize worker, whose
        completion re-checks the cursor and only repaints when still current.
        """
        if not self._files_like or not self.preview.enable:
            return
        path = self._selected_path()
        if path is None:
            self._clear_preview()
            return
        try:
            st = path.stat()
        except OSError:
            st = None
        if st is not None:
            cached = self._preview_cache.get(path, st.st_mtime_ns, st.st_size)
            if cached is not None:
                self._render_preview(cached)
                return
        self._show_loading()
        self._spawn(
            # coroutine *function*: an eager coroutine would leak if
            # the worker never starts (closing pump)
            partial(self._load_preview_worker, path), group="palette-preview",
            exclusive=True, exit_on_error=False,
        )

    def _clear_preview(self) -> None:
        """Empty the preview pane (no highlighted entry to preview)."""
        self.query_one("#palette-preview", PreviewLog).clear()

    def _show_loading(self) -> None:
        """Dim loading note while the worker reads+tokenizes the file."""
        pane = self.query_one("#palette-preview", PreviewLog)
        pane.clear()
        pane.write(Text("loading…", style=theme.active().fg_dim))

    async def _load_preview_worker(self, path: Path) -> None:
        """Run the shared preview worker, then paint when still selected.

        The thread part (IO + tokenize) lives in the shared
        :func:`load_preview_worker`; the cache store and the Rich Text
        assembly / widget write stay on the UI thread (same split as the
        editor's highlight worker).  When the cursor moved on while the
        worker ran, the payload is cached but not painted.  The
        ``is_attached`` guard below is defensive redundancy: unmount
        cancels the worker outright, so the ``return`` is not reachable
        in normal flow and needs no direct test coverage.
        """
        data = await load_preview_worker(path, self.preview)
        if not self.is_attached:
            return
        self._preview_cache.store(data)
        if self._selected_path() != path:
            return
        self._render_preview(data)

    def _render_preview(self, data: PreviewData) -> None:
        """Paint *data* into the preview pane (UI thread)."""
        t = theme.active()
        pane = self.query_one("#palette-preview", PreviewLog)
        pane.clear()
        if data.note is not None:
            pane.write(Text(data.note, style=t.fg_dim))
            return
        pane.write(preview_text(data, theme.active(), self.preview.max_lines))

    # ------------------------------------------------------------- textual

    @override
    def compose(self) -> ComposeResult:
        """Compose the query input, results list and optional preview pane."""
        with Vertical(id="palette"):
            placeholder = (
                "search files by name…" if self._files_like
                else _COMMANDS_PLACEHOLDER
            )
            yield Input(placeholder=placeholder, id="palette-input")
            if self._files_like and self.preview.enable:
                # scopes the wider #palette layout in palette-screen.tcss
                self.add_class("with-preview")
                with Horizontal(id="palette-body"):
                    if self.preview.position == "left":
                        yield self._preview_pane()
                    yield Static(id="palette-results")
                    if self.preview.position != "left":
                        yield self._preview_pane()
            else:
                # legacy DOM: the results list sits directly under #palette
                yield Static(id="palette-results")

    def on_mount(self) -> None:
        """Index files (worker) or build command entries, then focus the input."""
        # Colors come from the DEFAULT_CSS design tokens ($surface/$primary),
        # which track Textual's dark/light mode; result rows use the active
        # Catppuccin palette via Rich styles.
        if self._files_like:
            # walking a big workspace would freeze the modal on open; build
            # the file index in a worker thread with a status line.  Recent
            # mode skips the walk (its rows would be discarded), so it shows
            # its snapshot at once instead of the indexing status line.
            if self.mode == "files":
                self._status_message = " indexing workspace…"
            self._render_results()
            if self.preview.enable:
                self._update_preview()
            self._spawn(
                # coroutine *function*: an eager coroutine would leak if
                # the worker never starts (closing pump)
                self._index_files, group="palette-index",
                exclusive=True, exit_on_error=False,
            )
        else:
            self._build_command_entries()
            self.refilter("")
        self.query_one("#palette-input", Input).focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        """Refilter the entries as the query changes."""
        if event.input.id == "palette-input":
            self.refilter(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Enter picks the highlighted entry."""
        if event.input.id != "palette-input":
            return
        self._choose()

    def on_key(self, event: Key) -> None:
        """Move the selection (a unique Tab match is chosen at once)."""
        if event.key == "escape" and self._arg_mode is not None:
            # In argument mode escape steps back to the command list instead
            # of dismissing the palette; stopping the event keeps the
            # screen's escape -> dismiss binding out of the way.
            event.stop()
            event.prevent_default()
            self._exit_argument_mode()
            return
        if event.key in ("up", "ctrl+p", "shift+tab"):
            event.stop()
            event.prevent_default()
            if self._filtered:
                self._cursor = (self._cursor - 1) % len(self._filtered)
                self._render_results()
                self._update_preview()
        elif event.key in ("down", "ctrl+n", "tab"):
            event.stop()
            event.prevent_default()
            if self._filtered:
                self._cursor = (self._cursor + 1) % len(self._filtered)
                self._render_results()
                self._update_preview()
                # A single match is unambiguous: let Tab choose it immediately
                # (bash-style: unique completion is applied at once).  Plain
                # cursor movement (down / ctrl+n) must never execute anything.
                if event.key == "tab" and len(self._filtered) == 1:
                    self._choose()

    # ------------------------------------------------------------- actions

    def _choose(self) -> None:
        if not self._filtered:
            return
        _score, _hits, idx = self._filtered[self._cursor]
        _display, _hint, payload = self._entries[idx]
        if self._arg_mode is not None:
            # Argument mode: payload is an ArgPayload; submit the full
            # command string at once.
            self.dismiss()
            full = cast(ArgPayload, payload).full
            self.run_command(full)
            return
        if self._files_like:
            self.dismiss()
            # files-like modes only build Path payloads (plan R10 union)
            self.open_path(cast(Path, payload))
            self.focus_editor()
        elif isinstance(payload, ActionPayload):
            self.dismiss()
            self.execute_action(payload.name)
            # key dispatch refreshes the editor after an action; the
            # palette bypasses the key path, so do it here too
            self.refresh_ui()
        else:
            # commands mode: the only remaining payload shape (plan R10)
            cmd_name = cast(CommandPayload, payload).name
            cmd_entry = self.commands.get(cmd_name)
            if cmd_entry is not None and cmd_entry.arg_completer is not None:
                # A parameterized command: pick its argument inside the
                # palette instead of running it bare.
                self._enter_argument_mode(cmd_entry)
                return
            self.dismiss()
            self.run_command(cmd_name)

    def _enter_argument_mode(self, cmd_entry: Command) -> None:
        """Switch the palette to argument selection for *cmd_entry*.

        The query input is cleared and repurposed as an argument filter; the
        entry list is replaced with the values the command's ``arg_completer``
        offers for an empty prefix, each carrying the full ``"cmd value"``
        payload for the final submission.
        """
        self._arg_mode = cmd_entry.name
        completer = cmd_entry.arg_completer
        if completer is None:  # pragma: no cover - guarded by _choose
            return
        values = completer("")
        self._set_entries(
            [
                (value, "", ArgPayload(f"{cmd_entry.name} {value}"))
                for value in values
            ]
        )
        input_widget = self.query_one("#palette-input", Input)
        input_widget.placeholder = f"argument for :{cmd_entry.name}"
        input_widget.value = ""
        self.refilter(input_widget.value)

    def _exit_argument_mode(self) -> None:
        """Leave argument mode: restore the command list (Esc, not dismiss)."""
        self._arg_mode = None
        input_widget = self.query_one("#palette-input", Input)
        input_widget.placeholder = _COMMANDS_PLACEHOLDER
        self._build_command_entries()
        input_widget.value = ""
        self.refilter(input_widget.value)


def _walk(root: Path) -> list[Path]:
    """Fallback file walk (no workspace root set); mirrors Workspace logic.

    Uses :meth:`Workspace.walk_files`' own default limit so the two entry
    points cannot drift apart.
    """
    return Workspace(root).walk_files()
