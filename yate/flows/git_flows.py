"""Git status polling flow: drives the L0 GitService from the event loop.

Passive visualization only (issue IKZ3YP): never writes the repo, never
touches buffer content.  The blocking subprocess work runs inside an async
worker via ``asyncio.to_thread`` (chunked_flows precedent), so the input
thread is never blocked; the interval timer is owned by ``Editor`` (L3,
IdleTracker shape) and cancelled on unmount.

State fan-out: a refresh that changed the cached snapshot repaints the
status bar, the editor views, the explorer tree and the file manager screen
through injected callbacks -- this module never names a widget (no ``editor_components``
import, so R11 needs no ``UI_FROZEN_FILES`` key).  DOCUMENT_SAVED /
DOCUMENT_ACTIVATED ride the same :meth:`poll` entry point for an instant
refresh after a save or a tab switch; poll self-guards (enabled / mounted /
rooted / not already in flight), so a burst of events cannot stack spawns
on top of a pending tick.

Render path: the view's per-row gutter callback goes through
:meth:`line_marks_read_only`, which reads the marks cache only (never a
subprocess) and queues any dirty-but-uncached path in ``_preheat_pending``
for the next worker refresh to drain asynchronously.  :meth:`line_marks`
stays as the synchronous variant -- the worker's own preheat and tests
use it.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable, Coroutine
from pathlib import Path

from textual.worker import Worker

from yate.config import YateConfig
from yate.editor_core import Document
from yate.flows import SpawnFn, StateQuery
from yate.logs import tracing
from yate.services.events import (
    DocumentActivated,
    DocumentSaved,
    EditorEvent,
    EventHub,
)
from yate.services.git import (
    GitFileKind,
    GitSegment,
    GitService,
    LineMarks,
    RepoState,
)

log = tracing.get_logger(__name__)


class GitFlows:
    """Polls git, fans state changes out through injected repaint callbacks."""

    def __init__(
        self,
        git: GitService,
        config: YateConfig,
        events: EventHub,
        spawn: SpawnFn,
        mounted: StateQuery,
        *,
        refresh_status: Callable[[], None],
        refresh_views: Callable[[], None],
        refresh_explorer: Callable[[], None],
        workspace_root: Callable[[], Path | None],
        active_path: Callable[[], Path | None],
        refresh_file_manager: Callable[[], None] | None = None,
    ) -> None:
        self._git = git
        self._config = config
        self._spawn = spawn
        self._mounted = mounted
        self._refresh_status = refresh_status
        self._refresh_views = refresh_views
        self._refresh_explorer = refresh_explorer
        self._refresh_file_manager = refresh_file_manager
        # The workspace root provider mirrors the GitService's own lambda:
        # the service keeps its provider private, so the "no folder open"
        # guard reads the same editor-owned callable.
        self._workspace_root = workspace_root
        # Provider of the file the user is currently editing (``None`` for
        # a pathless buffer).  The worker preheats this path's line marks
        # after every refresh, so the diff subprocess completes inside the
        # worker thread and the render path reads the cache only.
        self._active_path = active_path
        # One async worker ceiling: a tick while the previous refresh is
        # still running is dropped (issue IKZ3YP hard constraint 3).
        self._in_flight = False
        # A save/activation may change git diff HEAD without changing the
        # porcelain snapshot; force one repaint even when the states compare
        # equal.  Cleared after the matching apply, survives a dropped tick.
        self._force_repaint = False
        # Paths whose read-only render lookup missed the marks cache; the
        # worker drains them after every refresh so a non-active pane's
        # dirty file gets its diff off the render path too.  Mutated on the
        # UI thread, drained on the worker thread: set ops are GIL-atomic
        # and the drain re-removes exactly the snapshot it processed, so a
        # path re-added mid-drain survives for the next refresh.
        self._preheat_pending: set[Path] = set()
        # Handles for the one in-flight refresh: close() (the unmount chain)
        # cancels the worker and finalizes the coroutine object.  A worker
        # spawned in the same message batch as app.exit() has its task
        # cancelled by Textual before its first step; the task dies cleanly
        # but the coroutine handed to run_worker is never awaited, which
        # surfaces as a never-awaited RuntimeWarning at GC (plan-g).
        self._worker: Worker[object] | None = None
        self._worker_coro: Coroutine[None, None, None] | None = None
        # Last snapshot applied to the chrome; value-compared (the service
        # re-parses every refresh, so two identical polls never share an
        # object -- identity would never short-circuit).
        self._last_state: RepoState | None = None
        # subscribe here; keep both unsubscribe thunks for close()
        self._unsubs: tuple[Callable[[], None], Callable[[], None]] = (
            events.subscribe(EditorEvent.DOCUMENT_SAVED, self._on_saved),
            events.subscribe(EditorEvent.DOCUMENT_ACTIVATED, self._on_activated),
        )

    def poll(self) -> None:
        """Interval tick: skip unless enabled, mounted, rooted and idle."""
        if not self._config.git_enable or self._in_flight:
            return
        if not self._mounted():
            # Pre-mount spawns can never run: App.run_worker needs a running
            # loop, and the worker body repaints nothing while unmounted.
            # The startup-target activation rides this path (plan-f MINOR-2).
            return
        if self._workspace_root() is None:
            return
        self._in_flight = True
        coro = self._refresh_and_apply()
        self._worker_coro = coro
        self._worker = self._spawn(
            coro,
            group="git",
            exclusive=True,
            exit_on_error=False,
        )

    def _refresh_worker(self) -> RepoState | None:
        """Blocking half of the worker: refresh, then preheat marks.

        Runs inside ``asyncio.to_thread``.  After the status refresh, the
        currently active file's line marks are preheated here: the diff
        subprocess (if any) completes in this worker thread, so the render
        path's :meth:`line_marks` call is a pure cache read.  Clean files,
        untracked files and a pathless buffer are cheap short-circuits in
        the service (no subprocess).
        """
        state = self._git.refresh()
        path = self._active_path()
        if path is not None:
            self._git.line_marks(path)
        pending = sorted(self._preheat_pending)
        for preheat_path in pending:
            self._git.line_marks(preheat_path)
        self._preheat_pending.difference_update(pending)
        return state

    async def _refresh_and_apply(self) -> None:
        """Worker body: blocking refresh off-loop, repaint on-loop."""
        try:
            state = await asyncio.to_thread(self._refresh_worker)
        finally:
            self._in_flight = False
        if not self._mounted():
            return
        if state == self._last_state and not self._force_repaint:
            # Identical snapshot (both ``None`` included): zero repaint cost,
            # unless a save/activation invalidated worktree-derived marks.
            return
        self._force_repaint = False
        self._last_state = state
        log.debug("git snapshot changed; repainting chrome")
        self._refresh_status()
        self._refresh_views()
        self._refresh_explorer()
        if self._refresh_file_manager is not None:
            self._refresh_file_manager()

    def status_segment(self) -> GitSegment | None:
        """Status-bar chip (``None`` when disabled or no repo state)."""
        return self._git.segment() if self._config.git_enable else None

    def line_marks(self, doc: Document) -> LineMarks | None:
        """Gutter marks for *doc* (``None`` for a pathless / disabled doc)."""
        if not self._config.git_enable or doc.path is None:
            return None
        return self._git.line_marks(doc.path)

    def line_marks_read_only(self, doc: Document) -> LineMarks | None:
        """Gutter marks for *doc*, cache reads only -- never a subprocess.

        The render path calls this per visible row per frame.  A
        preheatable miss queues the path for the next worker refresh, arms
        one forced repaint, and kicks :meth:`poll` (self-guarded, so a
        burst of misses in one frame spawns at most one worker); the gutter
        draws without git marks until the async preheat lands.
        """
        if not self._config.git_enable or doc.path is None:
            return None
        marks = self._git.line_marks_cached(doc.path)
        if marks is None:
            self._preheat_pending.add(doc.path)
            self._force_repaint = True
            self.poll()
        return marks

    def kind_for(self, path: Path) -> GitFileKind | None:
        """Tree coloring lookup (``None`` when disabled / outside a repo)."""
        return self._git.kind_for(path) if self._config.git_enable else None

    def close(self) -> None:
        """Unsubscribe event hooks and finish the in-flight worker.

        Called from the editor's unmount chain while the loop still runs.
        A refresh spawned in the same batch as the exit has its task
        cancelled before its first step, so Textual never awaits the
        coroutine handed to run_worker: close that never-started coroutine
        here (a started worker is cancelled and unwinds itself), which
        zeroes the never-awaited RuntimeWarning at GC.
        """
        for unsub in self._unsubs:
            unsub()
        worker = self._worker
        if worker is not None and not worker.is_finished:
            worker.cancel()
        coro = self._worker_coro
        if coro is not None and inspect.getcoroutinestate(coro) is inspect.CORO_CREATED:
            coro.close()

    def _on_saved(self, payload: DocumentSaved) -> None:
        """Save hook: invalidate marks and refresh now.

        A save can change ``git diff HEAD`` while porcelain stays identical,
        so the cached row marks must be dropped and one repaint forced.
        """
        if self._config.git_enable:
            self._git.invalidate(payload.doc.path)
            self._force_repaint = True
        self.poll()

    def _on_activated(self, payload: DocumentActivated) -> None:
        """Activation hook: refresh the newly shown file's marks and status."""
        if self._config.git_enable:
            self._git.invalidate(payload.doc.path)
            self._force_repaint = True
        self.poll()
