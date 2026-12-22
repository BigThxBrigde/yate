"""Full-screen overlay flows: help, manual, changelog, palettes, screensaver.

Extracted from :mod:`yate.editor` (review 20260926 #5).  Every overlay is
pushed through :meth:`OverlayFlows.push`, which also clears the stale
bottom message (the prompt line is hidden behind the overlay; a leftover
"saved ..." note would reappear on close and read like missing feedback).
Like :class:`~yate.flows.completion_flows.CompletionFlows` this module is
constructed by the editor and never imports upward.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from textual.screen import Screen

from yate.config import YateConfig
from yate.editor_core.chunked import ChunkedBinaryFile
from yate.editor_core.document import Document
from yate.editor_sprites.characters import character_names
from yate.editor_components.commandline import PromptBar
from yate.editor_components.diff.screen import MAX_DIFF_LINES, DiffScreen
from yate.editor_components.find_replace import (
    FindReplaceScreen,
    RevealFn,
    SearchResultsFn,
)
from yate.editor_components.hexview import HexScreen
from yate.editor_components.manual import MarkdownDocScreen
from yate.editor_components.modals import HelpScreen, OutputScreen
from yate.editor_components.palette import PaletteScreen
from yate.editor_components.screensaver import ScreensaverScreen
from yate.flows import MessageFn, ScreenStackUi, StateQuery, WidgetSpawnFactory
from yate.keymaps.base import ActionRunner
from yate.keymaps.registry import KeymapSet
from yate.registries import ActionRegistry, CommandRegistry
from yate.services.workspace import Workspace
from yate.session import EditorSession


@dataclass(frozen=True)
class OverlayVerbs:
    """Editor-owned verbs the overlay flow reaches back through (M1)."""

    message: MessageFn
    mounted: StateQuery
    refresh: Callable[[], None]
    readonly_notice: Callable[[], None]
    focus_editor: Callable[[], None]
    open_path: Callable[[Path], None]
    reveal_match: RevealFn
    execute_action: ActionRunner
    run_command: Callable[[str], None]


class OverlayFlows:
    """Pushes the editor's full-screen overlays and keeps them consistent."""

    def __init__(
        self,
        stack: ScreenStackUi,
        verbs: OverlayVerbs,
        config: YateConfig,
        keymaps: KeymapSet,
        commands: CommandRegistry,
        actions: ActionRegistry,
        session: EditorSession,
        workspace: Workspace,
        prompt: PromptBar,
        make_spawn: WidgetSpawnFactory | None = None,
        on_search_results: SearchResultsFn | None = None,
    ) -> None:
        # Screen-stack verbs and the top-screen query, injected as bound
        # methods / callables by the editor (no App handle is held here).
        self._push_screen = stack.push
        self._pop_screen = stack.pop
        self._current_screen = stack.current
        self.config = config
        self.keymaps = keymaps
        self.commands = commands
        self.actions = actions
        self.session = session
        self.workspace = workspace
        self.prompt = prompt
        # Gated widget-spawn factory for the overlay screens it builds
        # (markdown docs, find & replace, palette); injected by the shell
        # composer (worker_spawn.py), ``None`` keeps the plain verb in tests.
        self._make_spawn = make_spawn
        # Editor-owned verbs, unpacked from the frozen record (M1); the
        # attribute names are unchanged, so every method body stays verbatim.
        self._message = verbs.message
        self._mounted = verbs.mounted
        self._refresh = verbs.refresh
        self._readonly_notice = verbs.readonly_notice
        self._focus_editor = verbs.focus_editor
        self._open_path = verbs.open_path
        self._reveal_match = verbs.reveal_match
        self._execute_action = verbs.execute_action
        self._run_command = verbs.run_command
        # Quickfix mirror hook for the find & replace overlay (wave d):
        # fired with the flat result list on every successful scan/clear.
        self._on_search_results = on_search_results

    def push(
        self,
        screen: Screen[None],
        callback: Callable[[None], object] | None = None,
    ) -> None:
        """Push a full-screen overlay, clearing the stale bottom message first.

        The prompt/message line is hidden behind the overlay while it is up,
        so reset it to the idle hint now; otherwise the previous command's
        message (e.g. "saved …") would reappear, untouched, once the overlay
        closes -- looking like the overlay command itself had no feedback.
        """
        self.prompt.idle()
        self._push_screen(screen, callback=callback)

    def show_help(self) -> None:
        """Open the keybinding reference overlay."""
        if self._mounted():
            self.push(HelpScreen(self.keymaps, self.commands))

    def show_manual(self, lang: str = "en") -> None:
        """Open the bundled user manual, rendered as read-only markdown."""
        self._open_doc(kind="manual", lang=lang, title="user manual")

    def show_output(self, title: str, text: str) -> None:
        """Push a plain-text report overlay (e.g. ``:list-extensions``)."""
        if self._mounted():
            self.push(OutputScreen(title, text))

    def show_changelog(self, lang: str = "en") -> None:
        """Open the bundled bilingual changelog viewer."""
        self._open_doc(kind="changelog", lang=lang, title="changelog")

    def _open_doc(self, *, kind: str, lang: str, title: str) -> None:
        """Push a markdown document screen unless one is already up."""
        if not self._mounted() or isinstance(self._current_screen(), MarkdownDocScreen):
            return
        self.push(MarkdownDocScreen(
            kind=kind, lang=lang, title=title, make_spawn=self._make_spawn,
        ))

    def open_file_palette(self) -> None:
        """Quick file open: fuzzy palette over the workspace files (ctrl+p)."""
        if self._mounted():
            self.push(self._palette("files"))

    def open_command_palette(self) -> None:
        """Command palette: fuzzy search over commands (alt+shift+p)."""
        if self._mounted():
            self.push(self._palette("commands"))

    def open_recent(self) -> None:
        """``:recent``: files-style palette over the MRU list only."""
        if self._mounted():
            self.push(self._palette("recent"))

    def open_diff(self, paths: list[Path]) -> None:
        """Open the two- or three-way diff overlay for *paths*.

        Mode is derived from the count (2 -> 2way, 3 -> 3way with the
        base/local/remote order).  Missing, non-text, unreadable or
        oversized files are refused on the message line; the screen never
        opens half-configured.
        """
        if not self._mounted():
            return
        if isinstance(self._current_screen(), DiffScreen):
            self._message("diff view is already open", "info")
            return
        if len(paths) not in (2, 3):
            self._message("usage: :diff [--3way] FILE1 FILE2 [FILE3]", "warn")
            return
        for path in paths:
            # is_file(), not exists(): a directory wearing a text suffix
            # would pass the suffix check and crash Document.open with
            # IsADirectoryError (no try/except around command actions).
            if not path.is_file():
                self._message(f"no such file: {path}", "warn")
                return
            if not Workspace.is_text_file(path):
                self._message(f"not a text file: {path.name}", "warn")
                return
        try:
            docs = [Document.open(path) for path in paths]
        except OSError as exc:
            # the file vanished / was locked after the is_file() check
            self._message(f"cannot open file: {exc}", "warn")
            return
        for doc in docs:
            if doc.buffer.line_count > MAX_DIFF_LINES:
                self._message(
                    f"file too large for diff view: {doc.name}"
                    f" (>{MAX_DIFF_LINES} lines)",
                    "warn",
                )
                return
        labels = (
            ["base", "local", "remote"] if len(docs) == 3 else ["left", "right"]
        )
        self.push(
            DiffScreen(
                docs,
                mode="3way" if len(docs) == 3 else "2way",
                keymaps=self.keymaps,
                labels=labels,
            )
        )

    def open_hex_view(self, path: Path) -> None:
        """Open a file in the hex view (editable when the file is writable).

        If a HexScreen is already the top screen, pop it (toggle-off
        semantics).  The file is opened through a
        :class:`~yate.editor_core.chunked.ChunkedBinaryFile` -- O(1)
        construction, no content read, no size cap; unreadable paths are
        refused on the message line.  The load-time stat fingerprint
        (mtime + size) rides along inside the source for the write-back
        TOCTOU check.  A read-only file still opens for browsing but
        without the writer callback, so ``w`` cannot save it.  No editor
        document is created for the binary payload.
        """
        if isinstance(self._current_screen(), HexScreen):
            self._pop_screen()
            return
        try:
            stat = path.stat()
            size = stat.st_size
            mtime = stat.st_mtime
        except OSError as exc:
            self._message(f"cannot stat {path.name}: {exc}", "warn")
            return
        try:
            source = ChunkedBinaryFile(path, size, mtime)
            if size > 0:
                # The chunked source does no IO on construction; this probe
                # keeps the open-time "cannot read" report that the old
                # one-shot read provided (a vanished/unreadable file would
                # otherwise surface as raw errors in the render path).
                source.read(0, 1)
        except OSError as exc:
            self._message(f"cannot read {path.name}: {exc}", "warn")
            return
        # Read-only boundary: browsing stays available, editing does not
        # (no writer callback -> ``w`` is refused on the message line).
        writable = os.access(path, os.W_OK)
        if not writable:
            self._message(f"file read-only: {path.name}", "info")
        if self._mounted():
            self.push(HexScreen(
                path,
                source,
                message=self._message,
                write_bytes=self.write_hex_edits if writable else None,
            ))

    def write_hex_edits(
        self, path: Path, edits: dict[int, int], mtime: float, size: int
    ) -> tuple[float, int] | None:
        """Write dirty hex byte edits back to *path* (in-place, coalesced runs).

        Gates, in order: the conflict gate refuses while *path* is open in
        the text editor (two writers on one file must not race); the
        TOCTOU gate re-stats and refuses when the file changed on disk
        since the hex view loaded it (mtime + size fingerprint).  The
        write itself coalesces contiguous dirty offsets into runs and
        rewrites each run with one seek + one write in an ``r+b`` handle
        (contiguous runs coalesce so scattered edits cost one write per
        run, not one per byte) -- hex editing cannot insert or delete, so
        the size never changes.  An empty *edits* map is a no-op that
        returns the current fingerprint.  Returns the post-write stat
        fingerprint ``(mtime, size)`` on success so the caller can refresh
        its TOCTOU baseline (an immediate second save must not be refused
        by the file's own just-written state); ``None`` when a gate
        refused or the write failed -- the message line already carries
        the reason.
        """
        if not edits:
            fresh = path.stat()
            return (fresh.st_mtime, fresh.st_size)
        if self.session.is_open(path) is not None:
            self._message(f"file open in text editor: {path.name}", "warn")
            return None
        stat = path.stat()
        if stat.st_mtime != mtime or stat.st_size != size:
            self._message(f"file modified externally: {path.name}", "warn")
            return None
        try:
            with open(path, "r+b") as f:

                def write_run(run_start: int, run_end: int) -> None:
                    f.seek(run_start)
                    f.write(bytes(edits[o] for o in range(run_start, run_end + 1)))

                offsets = sorted(edits)
                run_start = run_end = offsets[0]
                for offset in offsets[1:]:
                    if offset == run_end + 1:
                        run_end = offset
                    else:
                        write_run(run_start, run_end)
                        run_start = run_end = offset
                write_run(run_start, run_end)
        except OSError as exc:
            self._message(f"save failed: {exc}", "warn")
            return None
        fresh = path.stat()
        return (fresh.st_mtime, fresh.st_size)

    def toggle_hex_view(self) -> None:
        """Toggle between text view and hex view for the active document."""
        if isinstance(self._current_screen(), HexScreen):
            self._pop_screen()
            return
        if not self.session.docs:
            self._message("no document open", "warn")
            return
        doc = self.session.doc
        # session.doc is a non-optional property (safe after the docs-empty
        # guard above); the only remaining guard is the unsaved-buffer one.
        if doc.resolved_path is None:
            self._message("cannot hex view an unsaved buffer", "warn")
            return
        self.open_hex_view(doc.resolved_path)

    def open_project_replace(self) -> None:
        """Open the project-wide find & replace overlay (ctrl+h)."""
        if not self._mounted():
            return
        if self.workspace.root is None:
            self._message("no workspace folder open", "warn")
            return
        self.push(FindReplaceScreen(
            workspace=self.workspace,
            session=self.session,
            open_path=self._open_path,
            reveal=self._reveal_match,
            message=self._message,
            readonly_notice=self._readonly_notice,
            refresh=self._refresh,
            on_results=self._on_search_results,
            make_spawn=self._make_spawn,
        ))

    def _palette(self, mode: str) -> PaletteScreen:
        """Build the palette screen for *mode* (``files`` / ``commands`` /
        ``recent``)."""
        return PaletteScreen(
            mode,
            workspace=self.workspace,
            commands=self.commands,
            actions=self.actions,
            open_path=self._open_path,
            focus_editor=self._focus_editor,
            execute_action=self._execute_action,
            run_command=self._run_command,
            refresh=self._refresh,
            preview=self.config.file_preview,
            recent=self.session.recent,
            make_spawn=self._make_spawn,
        )

    def toggle_screensaver(self) -> None:
        """Enter or leave the full-terminal idle screensaver.

        While the screensaver is up this pops it; otherwise ``enable =
        False`` only reports on the message line.  A configured
        ``characters`` whitelist that matches no roster entry refuses to
        start too (every name was already reported at startup) -- falling
        back to the whole roster would silently betray the explicit
        whitelist.  A real entry filters the rc names against the roster
        and pushes the overlay; an unconfigured whitelist (empty tuple)
        means the whole roster.  The idle poll re-checks the screen type
        before calling, so this pop branch only serves the direct action
        paths (palette, keys).
        """
        if isinstance(self._current_screen(), ScreensaverScreen):
            self._pop_screen()
            return
        if not self.config.screen_saver.enable:
            self._message("screensaver disabled (screen_saver.enable = False)",
                          "info")
            return
        configured = self.config.screen_saver.characters
        known = set(character_names())
        if configured:
            wanted = tuple(name for name in configured if name in known)
            if not wanted:
                self._message(
                    "screensaver: no valid screen_saver.characters entry", "info"
                )
                return
        else:
            wanted = ()
        self.push(
            ScreensaverScreen(
                wanted or character_names(),
                self.config.screen_saver.switch,
                self.config.screen_saver.dist_bounds,
            )
        )
