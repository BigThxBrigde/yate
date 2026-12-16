"""External file-change polling flow: fingerprint drift detection and triage.

Polling shape mirrors :mod:`yate.flows.git_flows` (issue IL1YIP): the editor
arms a ``set_interval`` timer (``file_watch_interval``, plan-d) that calls
:meth:`poll`, and the tick self-guards (``file_watch`` on / not in flight /
mounted) so a burst of ticks never stacks spawns on top of a pending one.
Every ``path.stat()`` runs inside the async worker via ``asyncio.to_thread``:
a dead network mount (disconnected UNC) can block a stat for seconds and the
input thread must never wait on that -- the same reason git_flows uses
``to_thread``.  The worker thread only touches ``Path`` values snapshot on
the UI thread; the session's document list is never read off the main thread.

Triage (one-shot semantics; the dedup key is ``uid -> the fresh fingerprint
already reported``, so the *same* external state stays silent, a *new*
external state re-notifies, and a file deleted and rebuilt notifies again):

- drifted, no local edits, not chunked -> ``Document.reload()`` auto-reload
  + ``DOCUMENT_RELOADED`` event + aggregate info line + ``refresh_ui``;
- drifted with unsaved edits -> one-shot warn naming ``:reload`` (the buffer
  is never touched);
- drifted chunked (locked) document -> one-shot warn naming ``:fullload`` or
  reopen; zero automatic placeholder refills;
- stat ``OSError`` (file deleted / moved) -> one-shot warn.

No ``editor_components`` import (R11 needs no ``UI_FROZEN_FILES`` key), no
App handle (the spawn / message / refresh verbs are injected by the plan-d
factory), and no event subscriptions: a save advances the baseline in L0
(``Document``), so a post-save drift is a *new* external state by value and
re-notifies without any hook.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable, Coroutine
from pathlib import Path

from textual.worker import Worker

from yate.config import YateConfig
from yate.editor_core import Document
from yate.flows import MessageFn, SpawnFn, StateQuery
from yate.logs import tracing
from yate.session import EditorSession
from yate.services.events import (
    DocumentReloaded,
    EditorEvent,
    EventHub,
)

log = tracing.get_logger(__name__)


class FileWatchFlows:
    """Polls open documents' disk fingerprints and fans the verdicts out."""

    def __init__(
        self,
        config: YateConfig,
        session: EditorSession,
        events: EventHub,
        spawn: SpawnFn,
        mounted: StateQuery,
        *,
        message: MessageFn,
        refresh_ui: Callable[[], None],
    ) -> None:
        self._config = config
        self._session = session
        self._spawn = spawn
        self._mounted = mounted
        self._message = message
        self._refresh_ui = refresh_ui
        self._events = events
        # One async worker ceiling: a tick while the previous stat sweep is
        # still running is dropped (the git_flows hard constraint shape).
        self._in_flight = False
        # Handles for the one in-flight sweep: close() (the unmount chain)
        # cancels the worker and finalizes the coroutine object (the
        # never-awaited RuntimeWarning guard, git_flows.close same shape).
        self._worker: Worker[object] | None = None
        self._worker_coro: Coroutine[None, None, None] | None = None
        #: uid -> fresh fingerprint already reported (one-shot per distinct
        #: external state; a ``None`` value = the deleted notice was told).
        self._notified: dict[int, tuple[float, int] | None] = {}

    def poll(self) -> None:
        """Interval tick: skip unless enabled, mounted, idle and watchable."""
        if not self._config.file_watch or self._in_flight:
            return
        if not self._mounted():
            # Pre-mount spawns can never run: App.run_worker needs a running
            # loop (the git_flows guard, same placement and reasoning).
            return
        # Snapshot on the UI thread: the worker must not read the session's
        # mutable document list, only the immutable (uid, path, baseline)
        # rows captured here.  Documents without a baseline (unnamed
        # buffers, files not yet stat-able) have nothing to watch.
        targets: list[tuple[int, Path, tuple[float, int]]] = []
        for doc in self._session.docs:
            if doc.path is None or doc.fingerprint is None:
                continue
            targets.append((doc.uid, doc.path, doc.fingerprint))
        if not targets:
            return
        self._in_flight = True
        coro = self._check_and_apply(targets)
        self._worker_coro = coro
        self._worker = self._spawn(
            coro,
            group="file-watch",
            exclusive=True,
            exit_on_error=False,
        )

    async def _check_and_apply(
        self, targets: list[tuple[int, Path, tuple[float, int]]]
    ) -> None:
        """Worker body: stat off-loop, then fan the verdicts out on-loop."""
        try:
            fresh = await asyncio.to_thread(
                self._stat_paths, [path for _, path, _ in targets]
            )
        finally:
            self._in_flight = False
        if not self._mounted():
            return
        self._apply(targets, fresh)

    @staticmethod
    def _stat_paths(paths: list[Path]) -> list[tuple[float, int] | None]:
        """Stat each *path* inside the worker thread; ``None`` on ``OSError``.

        A vanished or unreadable file reads as ``None`` -- the deleted /
        moved verdict -- instead of raising: one dead path must not kill
        the sweep of the remaining open documents.
        """
        result: list[tuple[float, int] | None] = []
        for path in paths:
            try:
                stat = path.stat()
            except OSError:
                result.append(None)
            else:
                result.append((stat.st_mtime, stat.st_size))
        return result

    def _apply(
        self,
        targets: list[tuple[int, Path, tuple[float, int]]],
        fresh: list[tuple[float, int] | None],
    ) -> None:
        """Classify each drifted document; one aggregate message per kind.

        Multiple documents drifting in the same tick collapse into at most
        four message lines (deleted / chunked / conflicted / reloaded), so
        a burst never scrolls the message line away.
        """
        deleted: list[str] = []
        chunked: list[str] = []
        conflicted: list[str] = []
        reloaded: list[str] = []
        for (uid, path, baseline), current in zip(targets, fresh, strict=True):
            doc = self._session.doc_by_uid(uid)
            if doc is None:
                # Closed while the stat was in flight: nothing to judge.
                continue
            if doc.path != path:
                # Retargeted since the snapshot (its own :saveas): this stat
                # belongs to the snapshot path, and judging the document now
                # bound elsewhere would reload or warn the wrong file.
                continue
            if current == baseline or current == doc.fingerprint:
                # Unchanged against the snapshot baseline, or back at the
                # live one.  An own save (:w / :saveas) between the snapshot
                # and the stat advances fingerprint and mtime, which the
                # stale snapshot baseline alone misreads as an external
                # drift; the live baseline only ever moves through save /
                # saveas / reload / promote, so a real external change can
                # never alias it.  Drop any pending notice for this
                # document.
                self._notified.pop(uid, None)
                continue
            if uid in self._notified and self._notified[uid] == current:
                # Same external state already reported: stay silent.
                continue
            self._notified[uid] = current
            if current is None:
                deleted.append(doc.name)
            elif doc.chunked is not None:
                chunked.append(doc.name)
            elif doc.modified:
                conflicted.append(doc.name)
            elif self._reload(doc):
                reloaded.append(doc.name)
        if deleted:
            self._message(f"file deleted on disk: {', '.join(deleted)}", "warn")
        if chunked:
            self._message(
                f"file changed on disk: {', '.join(chunked)}"
                " (:fullload or reopen to refresh)",
                "warn",
            )
        if conflicted:
            self._message(
                f"file changed on disk: {', '.join(conflicted)}"
                " -- buffer has unsaved edits; :reload discards them,"
                " keep editing to preserve",
                "warn",
            )
        if reloaded:
            self._message(
                f"reloaded (changed on disk): {', '.join(reloaded)}", "info"
            )
            self._refresh_ui()
        # Prune the notice state of documents closed since the last sweep
        # so a future reopen of the same path starts clean.
        self._notified = {
            uid: fp
            for uid, fp in self._notified.items()
            if self._session.doc_by_uid(uid) is not None
        }

    def _reload(self, doc: Document) -> bool:
        """Re-read *doc* from disk; emit ``DOCUMENT_RELOADED`` on success."""
        try:
            doc.reload()
        except OSError as exc:
            log.warning("watch reload failed: %s: %s", doc.path, exc)
            self._message(f"reload failed: {doc.name}: {exc}", "warn")
            return False
        except RuntimeError:
            # Unreachable by construction: a chunked document always takes
            # the notice branch in _apply (Document.reload raises
            # RuntimeError for chunked docs).  Kept as a logged safety net
            # so a future branch reordering surfaces instead of passing
            # silently.
            log.warning("unexpected chunked reload: %s", doc.name)
            return False
        self._events.emit(EditorEvent.DOCUMENT_RELOADED, DocumentReloaded(doc))
        # Stale match spans point into the replaced content; drop the
        # search state -- but only when the reloaded document is the
        # active one.  A background tab's auto-reload must not clear the
        # session-level search state (the active tab's live highlight
        # would lose it for nothing).
        if self._session.doc is doc:
            self._session.reset_search()
        log.info("watch reloaded: %s", doc.path)
        return True

    def reload_active(self) -> None:
        """``:reload`` entry point: re-read the active document from disk."""
        doc = self._session.doc
        if doc.path is None:
            self._message("buffer has no file to reload", "warn")
            return
        if doc.chunked is not None:
            self._message("chunked document: run :fullload instead", "warn")
            return
        if self._reload(doc):
            self._message(f"reloaded {doc.name}", "ok")
            self._refresh_ui()

    def close(self) -> None:
        """Cancel the in-flight worker and finalize a never-started coroutine.

        Called from the editor's unmount chain while the loop still runs.
        A sweep spawned in the same batch as the exit has its task
        cancelled before its first step, so Textual never awaits the
        coroutine handed to run_worker: close that never-started coroutine
        here (a started worker is cancelled and unwinds itself), which
        zeroes the never-awaited RuntimeWarning at GC.
        """
        worker = self._worker
        if worker is not None and not worker.is_finished:
            worker.cancel()
        coro = self._worker_coro
        if coro is not None and inspect.getcoroutinestate(coro) is inspect.CORO_CREATED:
            coro.close()
