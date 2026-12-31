"""Tests for the external file-change polling flow (yate.flows.file_watch_flows).

Every case runs against a real :class:`~yate.session.EditorSession` holding
real :class:`~yate.editor_core.Document` objects over tmp_path files and a
spawn recorder that captures worker coroutines without running them (the
tests/flows/test_git_flows.py shape), so no Textual app is mounted in the unit
cases.  Guard cases assert on the spawn log; decision cases drive the
captured coroutine with ``asyncio.run`` (test_git_flows.py precedent) so
the stat sweep and the triage fan-out run for real.  No case sleeps: the
only timing seam is the poll tick, which the tests call directly.
"""

# tests legitimately poke at flow internals (_in_flight, _notified):
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import inspect
import os
import pytest
from collections.abc import Coroutine
from dataclasses import dataclass
from pathlib import Path
from typing import cast, override

from yate.config import YateConfig
from yate.editor_core import Document, TextBuffer
from yate.flows import SpawnFn
from yate.flows.file_watch_flows import FileWatchFlows
from yate.services.events import (
    DocumentReloaded,
    EditorEvent,
    EventHub,
)
from yate.session import EditorSession


class _SpawnLog:
    """FakeSpawn: records worker coroutines without running them."""

    def __init__(self) -> None:
        self.coros: list[Coroutine[object, object, None]] = []
        self.groups: list[str] = []

    def __call__(self, worker: object, **kwargs: object) -> object:
        if inspect.iscoroutine(worker):
            self.coros.append(worker)
        group = kwargs.get("group")
        self.groups.append(str(group))
        return None

    def close_all(self) -> None:
        """Close the captured coroutines (never awaited in these tests)."""
        for coro in self.coros:
            coro.close()
        self.coros.clear()


class _FakeWorker:
    """Worker stand-in: records cancel(), mirrors the is_finished seam."""

    def __init__(self) -> None:
        self.cancelled = 0
        self.finished = False

    @property
    def is_finished(self) -> bool:
        return self.finished

    def cancel(self) -> None:
        self.cancelled += 1


class _RecordingSpawn(_SpawnLog):
    """Spawn fake that also hands back a Worker stand-in (plan-g shape)."""

    def __init__(self) -> None:
        super().__init__()
        self.workers: list[_FakeWorker] = []

    @override
    def __call__(self, worker: object, **kwargs: object) -> object:
        super().__call__(worker, **kwargs)
        fake = _FakeWorker()
        self.workers.append(fake)
        return fake


class _Counters:
    """Recording closures for the injected message / refresh callbacks."""

    def __init__(self) -> None:
        self.messages: list[tuple[str, str]] = []
        self.refreshes = 0
        self.reloaded: list[DocumentReloaded] = []

    def message(self, text: str, kind: str) -> None:
        self.messages.append((text, kind))

    def refresh(self) -> None:
        self.refreshes += 1

    def on_reloaded(self, payload: DocumentReloaded) -> None:
        self.reloaded.append(payload)


@dataclass
class _Harness:
    """Everything one case needs: the flow plus every observed seam."""

    flows: FileWatchFlows
    session: EditorSession
    spawn: _SpawnLog
    counters: _Counters
    events: EventHub
    config: YateConfig


def make_harness(
    *,
    config: YateConfig | None = None,
    mounted: bool = True,
    spawn: _SpawnLog | None = None,
) -> _Harness:
    """Build a real FileWatchFlows wired to the fakes (casts only here).

    *mounted* (default ``True``) feeds the harness's mounted query; the
    pre-mount cases pass ``False``.  *spawn* (default ``None``) injects a
    caller-owned spawn recorder -- the close cases hand in a
    :class:`_RecordingSpawn` to observe the worker handle the close chain
    finalizes.  The hub gets a recorder subscribed to DOCUMENT_RELOADED so
    the event contract is observable.
    """
    cfg = config if config is not None else YateConfig()
    spawner = spawn if spawn is not None else _SpawnLog()
    counters = _Counters()
    events = EventHub()
    session = EditorSession(cfg)
    flows = FileWatchFlows(
        cfg,
        session,
        events,
        spawn=cast(SpawnFn, spawner),
        mounted=lambda: mounted,
        message=counters.message,
        refresh_ui=counters.refresh,
    )
    events.subscribe(EditorEvent.DOCUMENT_RELOADED, counters.on_reloaded)
    return _Harness(
        flows=flows,
        session=session,
        spawn=spawner,
        counters=counters,
        events=events,
        config=cfg,
    )


def _write(tmp_path: Path, name: str, text: str) -> Path:
    """Create (or rewrite) *name* under *tmp_path* and return the path."""
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _add(
    harness: _Harness, path: Path, *, active: bool = False
) -> Document:
    """Open *path* and hang the document into the harness session."""
    doc = Document.open(path)
    harness.session.docs.append(doc)
    if active:
        harness.session.activate(doc)
    return doc


def drive_once(harness: _Harness) -> None:
    """Run the single captured worker coroutine to completion."""
    asyncio.run(harness.spawn.coros.pop(0))


def test_poll_skips_when_file_watch_disabled(tmp_path: Path) -> None:
    """``file_watch = False``: the tick never spawns a worker."""
    harness = make_harness(config=YateConfig(file_watch=False))
    _add(harness, _write(tmp_path, "a.txt", "v1\n"))
    harness.flows.poll()
    assert harness.spawn.coros == []
    assert harness.flows._in_flight is False


def test_poll_skips_before_mount(tmp_path: Path) -> None:
    """An unmounted flow drops the tick before arming the in-flight flag."""
    harness = make_harness(mounted=False)
    _add(harness, _write(tmp_path, "a.txt", "v1\n"))
    harness.flows.poll()
    assert harness.spawn.coros == []
    assert harness.flows._in_flight is False


def test_poll_skips_while_in_flight(tmp_path: Path) -> None:
    """A pending stat sweep drops the tick (no worker stacking)."""
    harness = make_harness()
    _add(harness, _write(tmp_path, "a.txt", "v1\n"))
    harness.flows._in_flight = True
    harness.flows.poll()
    assert harness.spawn.coros == []


def test_poll_skips_when_no_document_has_baseline(tmp_path: Path) -> None:
    """Documents without a fingerprint (unnamed buffers) are not watched."""
    harness = make_harness()
    harness.session.docs.append(Document(None, TextBuffer()))
    harness.flows.poll()
    assert harness.spawn.coros == []


def test_unchanged_fingerprint_produces_no_message(tmp_path: Path) -> None:
    """A clean sweep (disk untouched) costs zero messages and zero events."""
    harness = make_harness()
    _add(harness, _write(tmp_path, "a.txt", "v1\n"))
    harness.flows.poll()
    drive_once(harness)
    assert harness.counters.messages == []
    assert harness.counters.refreshes == 0
    assert harness.counters.reloaded == []


def test_own_save_between_snapshot_and_stat_produces_no_message(
    tmp_path: Path,
) -> None:
    """An own save inside the stat window is not misread as an external drift.

    poll() snapshots (uid, path, baseline); a save before the worker's stat
    lands advances fingerprint and mtime, so the stale snapshot baseline
    alone would flag a fake reload.  The live-baseline comparison (the
    fingerprint the save just wrote) judges the sweep silent.
    """
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    doc.buffer.insert_text("local")
    harness.flows.poll()
    doc.save()
    drive_once(harness)
    assert harness.counters.messages == []
    assert harness.counters.reloaded == []
    assert harness.counters.refreshes == 0
    assert doc.modified is False
    assert doc.buffer.get_text() == "localv1\n"
    assert doc.fingerprint == (path.stat().st_mtime, path.stat().st_size)


def test_saveas_retarget_between_snapshot_and_stat_judges_nothing(
    tmp_path: Path,
) -> None:
    """A :saveas retarget inside the stat window judges nothing off the old path.

    The snapshot row still carries the old path; when the sweep lands the
    document is already bound to the new one, so the old path's drift must
    not reload or warn the retargeted document.
    """
    old = _write(tmp_path, "a.txt", "v1\n")
    new = tmp_path / "b.txt"
    harness = make_harness()
    doc = _add(harness, old)
    harness.flows.poll()
    # Inside the stat window: the old path drifts externally while the
    # document retargets to the new one (:saveas).
    _write(tmp_path, "a.txt", "v1 external change\n")
    doc.save(new)
    drive_once(harness)
    assert harness.counters.messages == []
    assert harness.counters.reloaded == []
    assert harness.counters.refreshes == 0
    assert doc.path == new
    assert doc.buffer.get_text() == "v1\n"


def test_background_reload_keeps_session_search_state(tmp_path: Path) -> None:
    """A background tab's auto-reload leaves the session search state alone.

    The session-level search state (query + live matches) belongs to the
    active tab's highlight; clearing it because a background document
    reloaded would drop it for nothing.
    """
    active_path = _write(tmp_path, "a.txt", "alpha\n")
    background_path = _write(tmp_path, "b.txt", "seed\n")
    harness = make_harness()
    _add(harness, active_path, active=True)
    background = _add(harness, background_path)
    # Public search API (prompt_flows precedent): prime the live state on
    # the active document's buffer.
    harness.session.search.update("alpha", harness.session.buffer)
    _write(tmp_path, "b.txt", "seed changed\n")
    harness.flows.poll()
    drive_once(harness)
    assert background.buffer.get_text() == "seed changed\n"
    assert len(harness.counters.messages) == 1
    assert harness.session.search.query == "alpha"
    assert len(harness.session.search.matches) == 1


def test_active_reload_clears_session_search_state(tmp_path: Path) -> None:
    """The active document's auto-reload still clears the search state.

    The reloaded content invalidates the live match spans, so the
    pre-existing reset semantics must keep applying to the active tab.
    """
    path = _write(tmp_path, "a.txt", "alpha\n")
    harness = make_harness()
    doc = _add(harness, path, active=True)
    harness.session.search.update("alpha", harness.session.buffer)
    _write(tmp_path, "a.txt", "alpha changed\n")
    harness.flows.poll()
    drive_once(harness)
    assert doc.buffer.get_text() == "alpha changed\n"
    assert harness.session.search.query == ""
    assert harness.session.search.matches == []


def test_external_change_without_edits_auto_reloads_and_emits_event(
    tmp_path: Path,
) -> None:
    """A drifted unedited buffer auto-reloads, emits the event, repaints."""
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    _write(tmp_path, "a.txt", "v2 external\n")
    harness.flows.poll()
    drive_once(harness)
    assert doc.buffer.get_text() == "v2 external\n"
    assert doc.modified is False
    assert doc.fingerprint == (path.stat().st_mtime, path.stat().st_size)
    assert len(harness.counters.messages) == 1
    text, kind = harness.counters.messages[0]
    assert kind == "info"
    assert text.startswith("reloaded")
    assert len(harness.counters.reloaded) == 1
    assert harness.counters.reloaded[0].doc is doc
    assert harness.counters.refreshes == 1


def test_external_change_with_edits_conflict_notice_keeps_buffer(
    tmp_path: Path,
) -> None:
    """A drifted buffer with unsaved edits gets one warn, buffer untouched."""
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    doc.buffer.insert_text("local")
    _write(tmp_path, "a.txt", "v2 external\n")
    harness.flows.poll()
    drive_once(harness)
    assert "local" in doc.buffer.get_text()
    assert doc.modified is True
    assert len(harness.counters.messages) == 1
    text, kind = harness.counters.messages[0]
    assert kind == "warn"
    assert "changed on disk" in text
    assert ":reload" in text
    assert harness.counters.reloaded == []
    assert harness.counters.refreshes == 0


def test_same_external_state_is_not_renotified(tmp_path: Path) -> None:
    """The same external state on a later tick stays silent (one-shot)."""
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    doc.buffer.insert_text("local")
    _write(tmp_path, "a.txt", "v2 external\n")
    harness.flows.poll()
    drive_once(harness)
    assert len(harness.counters.messages) == 1
    harness.flows.poll()
    drive_once(harness)
    assert len(harness.counters.messages) == 1


def test_new_external_state_renotifies(tmp_path: Path) -> None:
    """A second, different external state notifies again."""
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    doc.buffer.insert_text("local")
    _write(tmp_path, "a.txt", "v2 external\n")
    harness.flows.poll()
    drive_once(harness)
    assert len(harness.counters.messages) == 1
    # Distinguishable size, so the new state cannot alias the reported one.
    _write(tmp_path, "a.txt", "v3 external content\n")
    harness.flows.poll()
    drive_once(harness)
    assert len(harness.counters.messages) == 2
    text, kind = harness.counters.messages[1]
    assert kind == "warn"
    assert "changed on disk" in text


def test_save_re_arms_conflict_document(tmp_path: Path) -> None:
    """After a save advances the baseline, a fresh drift notifies again."""
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    doc.buffer.insert_text("local")
    _write(tmp_path, "a.txt", "v2 external\n")
    harness.flows.poll()
    drive_once(harness)
    assert len(harness.counters.messages) == 1
    doc.save()
    _write(tmp_path, "a.txt", "v3 external content\n")
    harness.flows.poll()
    drive_once(harness)
    assert len(harness.counters.messages) == 2


def test_deleted_file_reported_once_and_survives(tmp_path: Path) -> None:
    """A vanished file warns once; further ticks stay silent and safe."""
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    path.unlink()
    harness.flows.poll()
    drive_once(harness)
    assert len(harness.counters.messages) == 1
    text, kind = harness.counters.messages[0]
    assert kind == "warn"
    assert "file deleted on disk" in text
    assert doc.name in text
    assert doc.buffer.get_text() == "v1\n"
    harness.flows.poll()
    drive_once(harness)
    assert len(harness.counters.messages) == 1


def test_deleted_file_reappearing_renotifies(tmp_path: Path) -> None:
    """A deleted-then-rebuilt file notifies again and reloads cleanly."""
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    path.unlink()
    harness.flows.poll()
    drive_once(harness)
    assert len(harness.counters.messages) == 1
    _write(tmp_path, "a.txt", "back\n")
    harness.flows.poll()
    drive_once(harness)
    assert len(harness.counters.messages) == 2
    assert doc.buffer.get_text() == "back\n"


def test_chunked_document_gets_prompt_only(tmp_path: Path) -> None:
    """A drifted chunked document gets one warn; zero refills, zero baseline."""
    path = _write(tmp_path, "big.txt", "v1\n")
    harness = make_harness()
    doc = Document.open_chunked(path)
    harness.session.docs.append(doc)
    chunked = doc.chunked
    assert chunked is not None
    total_before = chunked.total_bytes
    fingerprint_before = doc.fingerprint
    _write(tmp_path, "big.txt", "v1 chunked external content\n")
    harness.flows.poll()
    drive_once(harness)
    assert len(harness.counters.messages) == 1
    text, kind = harness.counters.messages[0]
    assert kind == "warn"
    assert ":fullload" in text
    assert doc.buffer.locked is True
    assert chunked.total_bytes == total_before
    assert doc.fingerprint == fingerprint_before
    assert harness.counters.reloaded == []


def test_reload_active_reloads_plain_document(tmp_path: Path) -> None:
    """``reload_active`` discards local edits and re-reads the active file."""
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path, active=True)
    doc.buffer.insert_text("local")
    harness.flows.reload_active()
    assert doc.buffer.get_text() == "v1\n"
    assert doc.modified is False
    assert len(harness.counters.messages) == 1
    text, kind = harness.counters.messages[0]
    assert kind == "ok"
    assert text == "reloaded a.txt"
    assert len(harness.counters.reloaded) == 1
    assert harness.counters.reloaded[0].doc is doc
    assert harness.counters.refreshes == 1


def test_reload_active_chunked_points_to_fullload(tmp_path: Path) -> None:
    """``reload_active`` on a chunked document names ``:fullload`` instead."""
    path = _write(tmp_path, "big.txt", "v1\n")
    harness = make_harness()
    doc = Document.open_chunked(path)
    harness.session.docs.append(doc)
    harness.session.activate(doc)
    harness.flows.reload_active()
    assert len(harness.counters.messages) == 1
    text, kind = harness.counters.messages[0]
    assert kind == "warn"
    assert ":fullload" in text
    assert doc.chunked is not None


def test_reload_active_pathless_refuses(tmp_path: Path) -> None:
    """``reload_active`` on an unnamed buffer refuses with a warn."""
    harness = make_harness()
    doc = Document(None, TextBuffer())
    harness.session.docs.append(doc)
    harness.session.activate(doc)
    harness.flows.reload_active()
    assert len(harness.counters.messages) == 1
    text, kind = harness.counters.messages[0]
    assert kind == "warn"
    assert "no file to reload" in text


def test_worker_close_cancels_inflight_worker(tmp_path: Path) -> None:
    """``close()`` cancels the pending worker; a finished one survives."""
    path = _write(tmp_path, "a.txt", "v1\n")
    recorder = _RecordingSpawn()
    harness = make_harness(spawn=recorder)
    _add(harness, path)
    harness.flows.poll()
    harness.flows.close()
    assert recorder.workers[0].cancelled == 1
    # A finished worker is not cancelled again (the is_finished seam).
    # The first coroutine was closed by close() without ever running, so
    # the in-flight flag it never got to reset is cleared by hand here.
    harness.flows._in_flight = False
    harness.flows.poll()
    asyncio.run(recorder.coros[1])
    recorder.workers[1].finished = True
    harness.flows.close()
    assert recorder.workers[1].cancelled == 0
    harness.spawn.close_all()


def test_closed_document_notification_state_is_pruned(tmp_path: Path) -> None:
    """Closing a reported document prunes its notice state on the next tick."""
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    doc.buffer.insert_text("local")
    _write(tmp_path, "a.txt", "v2 external\n")
    harness.flows.poll()
    drive_once(harness)
    assert doc.uid in harness.flows._notified
    # Simulate the close: another baseline-carrying document must remain,
    # otherwise the tick sees an empty snapshot and returns before the
    # tail prune in _apply runs.
    _add(harness, _write(tmp_path, "b.txt", "seed\n"))
    harness.session.docs.remove(doc)
    harness.flows.poll()
    drive_once(harness)
    assert doc.uid not in harness.flows._notified


def test_mtime_only_drift_triggers_reload(tmp_path: Path) -> None:
    """An equal-size external replacement (mtime-only drift) auto-reloads.

    Same byte length on disk but different content: the drift must be
    picked up by mtime alone.  utime pins a clearly newer mtime so the
    case stays deterministic on every filesystem granularity.
    """
    path = _write(tmp_path, "a.txt", "aa\n")
    harness = make_harness()
    doc = _add(harness, path)
    baseline = doc.fingerprint
    assert baseline is not None
    path.write_text("bb\n", encoding="utf-8")
    os.utime(path, (baseline[0] + 10, baseline[0] + 10))
    harness.flows.poll()
    drive_once(harness)
    assert doc.buffer.get_text() == "bb\n"
    assert doc.modified is False
    assert doc.fingerprint == (path.stat().st_mtime, path.stat().st_size)
    assert doc.fingerprint != baseline
    assert len(harness.counters.messages) == 1
    text, kind = harness.counters.messages[0]
    assert kind == "info"
    assert text.startswith("reloaded")


def test_two_docs_drift_same_tick_yield_single_aggregated_message(
    tmp_path: Path,
) -> None:
    """Two documents drifting in one tick collapse into one aggregate line."""
    _write(tmp_path, "a.txt", "v1\n")
    _write(tmp_path, "b.txt", "w1\n")
    harness = make_harness()
    doc_a = _add(harness, tmp_path / "a.txt")
    doc_b = _add(harness, tmp_path / "b.txt")
    _write(tmp_path, "a.txt", "v2 external\n")
    _write(tmp_path, "b.txt", "w2 external\n")
    harness.flows.poll()
    drive_once(harness)
    assert doc_a.buffer.get_text() == "v2 external\n"
    assert doc_b.buffer.get_text() == "w2 external\n"
    assert len(harness.counters.messages) == 1
    text, kind = harness.counters.messages[0]
    assert kind == "info"
    assert text.startswith("reloaded")
    assert doc_a.name in text
    assert doc_b.name in text


def test_unmounted_after_stat_applies_nothing(tmp_path: Path) -> None:
    """A sweep landing after unmount fans nothing out (post-stat guard)."""
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    _write(tmp_path, "a.txt", "v2 external\n")
    harness.flows.poll()
    # The unmount lands while the stat is in flight: after the sweep the
    # mounted query is already False, so the verdict fan-out never runs.
    harness.flows._mounted = lambda: False
    drive_once(harness)
    assert harness.counters.messages == []
    assert harness.counters.reloaded == []
    assert harness.counters.refreshes == 0
    assert doc.buffer.get_text() == "v1\n"
    assert harness.flows._notified == {}


def test_doc_closed_during_stat_is_skipped(tmp_path: Path) -> None:
    """A document closed inside the stat window is skipped, not judged."""
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    _write(tmp_path, "a.txt", "v2 external\n")
    harness.flows.poll()
    harness.session.docs.remove(doc)
    drive_once(harness)
    assert harness.counters.messages == []
    assert harness.counters.reloaded == []
    assert harness.counters.refreshes == 0
    assert harness.flows._notified == {}


def test_reload_oserror_reports_warn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A reload racing a vanished file degrades to one warn line.

    stat and reload are separate steps: an external delete landing between
    them makes Document.reload raise OSError.  The flow reports a single
    warning and leaves the event stream, the refresh and the buffer
    untouched (the message already carries the failed document's name).
    """
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    _write(tmp_path, "a.txt", "v2 external\n")

    def boom() -> None:
        raise OSError(2, "gone mid-flight")

    monkeypatch.setattr(doc, "reload", boom)
    harness.flows.poll()
    drive_once(harness)
    assert len(harness.counters.messages) == 1
    text, kind = harness.counters.messages[0]
    assert kind == "warn"
    assert text.startswith(f"reload failed: {doc.name}")
    assert harness.counters.reloaded == []
    assert harness.counters.refreshes == 0
    assert doc.buffer.get_text() == "v1\n"


def test_reload_runtimeerror_safety_net_stays_silent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A RuntimeError escaping to _reload is a logged no-op, not user noise.

    By construction chunked documents take the notice branch before the
    reload, so the except RuntimeError safety net must never reach the
    user: no message, no event, no refresh, buffer untouched.  Poking the
    seam keeps the net observable if a future branch reorder breaks the
    construction.
    """
    path = _write(tmp_path, "a.txt", "v1\n")
    harness = make_harness()
    doc = _add(harness, path)
    _write(tmp_path, "a.txt", "v2 external\n")

    def boom() -> None:
        raise RuntimeError("chunked race")

    monkeypatch.setattr(doc, "reload", boom)
    harness.flows.poll()
    drive_once(harness)
    assert harness.counters.messages == []
    assert harness.counters.reloaded == []
    assert harness.counters.refreshes == 0
    assert doc.buffer.get_text() == "v1\n"
