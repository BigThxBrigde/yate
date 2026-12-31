"""Tests for the git polling flow (yate.flows.git_flows).

Every case runs against the plan-a fake runner (no real git subprocess) and
a spawn recorder that captures worker callables without running them, so
no Textual app is mounted in the unit cases; the App-level lifecycle case
follows the tests/app/test_app_idle.py ``asyncio.run`` precedent and rides the
degraded variant from plan-d section 4 (timer armed on mount, stopped on
unmount -- the GitService runner is not injectable through the pilot
construction, so the visual chrome path stays with the manual smoke test).
"""

# tests legitimately poke at flow internals (_in_flight, _refresh_and_apply):
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import gc
import inspect
import warnings
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from pathlib import Path
from typing import cast, override

from yate.app import YateApp
from yate.config import YateConfig
from yate.editor_core import Document
from yate.flows import SpawnFn
from yate.flows.git_flows import GitFlows
from yate.services.events import (
    DocumentActivated,
    DocumentSaved,
    EditorEvent,
    EventHub,
)
from yate.services.git import GitFileKind, GitService

#: Synthetic workspace root; the fake runner never touches the filesystem.
ROOT = Path("/repo")


class _SpawnLog:
    """FakeSpawn (plan-d fixture): records workers without running them."""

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
    """Spawn fake that also hands back a Worker stand-in (plan-g)."""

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
    """Counting closures for the four repaint callbacks."""

    def __init__(self) -> None:
        self.status = 0
        self.views = 0
        self.explorer = 0
        self.file_manager = 0

    def bump_status(self) -> None:
        self.status += 1

    def bump_views(self) -> None:
        self.views += 1

    def bump_explorer(self) -> None:
        self.explorer += 1

    def bump_file_manager(self) -> None:
        self.file_manager += 1


@dataclass
class _Harness:
    """Everything one case needs: the flow plus every observed seam."""

    flows: GitFlows
    git: GitService
    spawn: _SpawnLog
    counters: _Counters
    events: EventHub
    config: YateConfig
    calls: list[tuple[list[str], Path]]


def make_flows(
    records: list[str],
    *,
    status_code: int = 0,
    config: YateConfig | None = None,
    root: Path | None = ROOT,
    diff_output: str = "",
    mounted: bool = True,
    active_path: Callable[[], Path | None] | None = None,
    spawn: _SpawnLog | None = None,
) -> _Harness:
    """Build a real GitFlows wired to the fakes (casts only here).

    *records* / *status_code* mirror the plan-a ``make_service`` fixture:
    the fake runner answers every status poll with the NUL-joined records
    (or the failing returncode with empty output) and every diff poll with
    *diff_output*.  *mounted* (default ``True``) feeds the harness's
    mounted query; the pre-mount cases pass ``False``.  *active_path*
    wires the worker's marks-preheat provider (``None`` -- the default --
    keeps the preheat off, i.e. a pathless buffer).  *spawn* (default
    ``None``) injects a caller-owned spawn recorder -- the plan-g cases
    hand in a :class:`_RecordingSpawn` to observe the worker handle the
    close chain finalizes.
    """
    cfg = config if config is not None else YateConfig()
    calls: list[tuple[list[str], Path]] = []

    def fake_runner(argv: list[str], cwd: Path) -> tuple[int, str]:
        calls.append((list(argv), cwd))
        if "status" in argv:
            if status_code != 0:
                return (status_code, "")
            return (0, "\x00".join(records) + "\x00")
        if "diff" in argv:
            return (0, diff_output)
        return (0, "")

    git = GitService(workspace_root=lambda: root, runner=fake_runner)
    spawner = spawn if spawn is not None else _SpawnLog()
    counters = _Counters()
    events = EventHub()
    flows = GitFlows(
        git,
        cfg,
        events,
        spawn=cast(SpawnFn, spawner),
        mounted=lambda: mounted,
        refresh_status=counters.bump_status,
        refresh_views=counters.bump_views,
        refresh_explorer=counters.bump_explorer,
        refresh_file_manager=counters.bump_file_manager,
        workspace_root=lambda: root,
        active_path=active_path if active_path is not None else lambda: None,
    )
    return _Harness(
        flows=flows,
        git=git,
        spawn=spawner,
        counters=counters,
        events=events,
        config=cfg,
        calls=calls,
    )


def test_poll_skips_when_git_disabled() -> None:
    """``git_enable = False``: the tick never spawns a worker."""
    harness = make_flows(
        ["# branch.head main"], config=YateConfig(git_enable=False)
    )
    harness.flows.poll()
    assert harness.spawn.coros == []


def test_poll_skips_without_workspace_root() -> None:
    """No folder open (root provider ``None``): the tick is a no-op."""
    harness = make_flows(["# branch.head main"], root=None)
    harness.flows.poll()
    assert harness.spawn.coros == []


def test_poll_skips_while_in_flight() -> None:
    """A pending refresh drops the tick (no worker stacking)."""
    harness = make_flows(["# branch.head main"])
    harness.flows._in_flight = True
    harness.flows.poll()
    assert harness.spawn.coros == []


def test_poll_skips_before_mount() -> None:
    """An unmounted flow drops the tick before arming the in-flight flag.

    The guard sits after the in-flight check but before the flag is set,
    so a pre-mount tick leaves no trace: no spawn and no stuck ``True``.
    """
    harness = make_flows(["# branch.head main"], mounted=False)
    harness.flows.poll()
    assert harness.spawn.coros == []
    assert harness.flows._in_flight is False


def test_document_activated_before_mount_does_not_spawn() -> None:
    """The activation hook rides the same guard: no spawn while unmounted."""
    harness = make_flows(["# branch.head main"], mounted=False)
    harness.events.emit(
        EditorEvent.DOCUMENT_ACTIVATED, DocumentActivated(Document())
    )
    assert harness.spawn.coros == []
    assert harness.flows._in_flight is False


def test_app_construction_with_file_target_leaks_no_coroutine(
    tmp_path: Path,
) -> None:
    """Constructing ``YateApp(target=<file>)`` leaks no un-awaited coroutine.

    Before the plan-f guard the constructor's startup-target activation
    reached ``poll()`` while unmounted, spawned a doomed worker and leaked
    the coroutine pair (deterministic: pure construction reproduced it on
    every try).  With the guard the spawn never happens, so collecting
    the garbage surfaces zero ``never awaited`` RuntimeWarnings.
    """
    target = tmp_path / "a.py"
    target.write_text("", encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        app = YateApp(target=target)
        del app
        gc.collect()
    never_awaited = [
        warning
        for warning in caught
        if isinstance(warning.message, RuntimeWarning)
        and "never awaited" in str(warning.message)
    ]
    assert never_awaited == []


def test_poll_spawns_async_worker_coroutine() -> None:
    """A normal tick spawns an async worker coroutine in group ``git``.

    Handing ``run_worker`` a coroutine object (not a thread worker) is the
    structural evidence that the input thread is never blocked: the
    blocking subprocess call runs off-loop via ``asyncio.to_thread``.
    """
    harness = make_flows(["# branch.head main"])
    harness.flows.poll()
    assert harness.spawn.groups == ["git"]
    assert len(harness.spawn.coros) == 1
    assert inspect.iscoroutine(harness.spawn.coros[0])
    harness.spawn.close_all()


def test_refresh_applies_callbacks_on_state_change() -> None:
    """A changed snapshot repaints status bar, views and explorer once."""
    harness = make_flows(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"]
    )
    asyncio.run(harness.flows._refresh_and_apply())
    assert harness.counters.status == 1
    assert harness.counters.views == 1
    assert harness.counters.explorer == 1


def test_refresh_also_repaints_file_manager() -> None:
    """A changed snapshot repaints the file manager exactly once (plan-h)."""
    harness = make_flows(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"]
    )
    asyncio.run(harness.flows._refresh_and_apply())
    assert harness.counters.file_manager == 1


def test_worker_preheats_active_path_marks() -> None:
    """A wired ``active_path`` preheats its marks inside the worker.

    One ``_refresh_and_apply`` run performs the status refresh AND the
    active file's diff subprocess (the runner log shows the diff argv), so
    the render path's ``line_marks`` call is a pure cache read.
    """
    harness = make_flows(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"],
        diff_output="@@ -1,1 +1,2 @@\n",
        active_path=lambda: ROOT / "a.py",
    )
    asyncio.run(harness.flows._refresh_and_apply())
    diff_calls = [argv for argv, _cwd in harness.calls if "diff" in argv]
    assert len(diff_calls) == 1


def test_worker_skips_preheat_without_active_path() -> None:
    """A ``None`` active path (pathless buffer) skips the preheat."""
    harness = make_flows(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"],
        diff_output="@@ -1,1 +1,2 @@\n",
    )
    asyncio.run(harness.flows._refresh_and_apply())
    assert all("diff" not in argv for argv, _cwd in harness.calls)


def test_refresh_skips_repaint_on_identical_state() -> None:
    """Two polls over identical output: the second costs zero repaints.

    The service re-parses every refresh, so two identical snapshots are
    *equal* (frozen-dataclass value equality) but never the same object --
    the flow must therefore compare by value, not identity.
    """
    harness = make_flows(["# branch.head main"])
    asyncio.run(harness.flows._refresh_and_apply())
    assert harness.counters.status == 1
    asyncio.run(harness.flows._refresh_and_apply())
    assert harness.counters.status == 1
    assert harness.counters.views == 1
    assert harness.counters.explorer == 1


def test_refresh_survives_runner_failure() -> None:
    """A failing runner degrades (state ``None``) without raising."""
    harness = make_flows(["# branch.head main"], status_code=128)
    asyncio.run(harness.flows._refresh_and_apply())
    assert harness.git.state is None
    assert harness.counters.status == 0
    assert harness.flows._in_flight is False


def test_in_flight_flag_reset_after_failure() -> None:
    """After a failed refresh the flow can spawn again."""
    harness = make_flows(["# branch.head main"], status_code=128)
    asyncio.run(harness.flows._refresh_and_apply())
    assert harness.flows._in_flight is False
    harness.flows.poll()
    assert len(harness.spawn.coros) == 1
    harness.spawn.close_all()


def test_document_saved_event_triggers_poll() -> None:
    """DOCUMENT_SAVED rides the poll entry point for an instant refresh."""
    harness = make_flows(["# branch.head main"])
    harness.events.emit(EditorEvent.DOCUMENT_SAVED, DocumentSaved(Document()))
    assert len(harness.spawn.coros) == 1
    harness.spawn.close_all()


def test_saved_event_forces_repaint_on_equal_snapshot() -> None:
    """A save repaints once even when the porcelain snapshot is unchanged."""
    harness = make_flows(["# branch.head main"])
    asyncio.run(harness.flows._refresh_and_apply())
    assert harness.counters.status == 1
    assert harness.counters.file_manager == 1

    harness.events.emit(EditorEvent.DOCUMENT_SAVED, DocumentSaved(Document()))
    harness.spawn.close_all()
    asyncio.run(harness.flows._refresh_and_apply())
    assert harness.counters.status == 2
    assert harness.counters.file_manager == 2

    asyncio.run(harness.flows._refresh_and_apply())
    assert harness.counters.status == 2
    assert harness.counters.file_manager == 2


def test_close_unsubscribes_events() -> None:
    """After close() neither event spawns again; the listeners are gone."""
    harness = make_flows(["# branch.head main"])
    harness.flows.close()
    harness.events.emit(EditorEvent.DOCUMENT_SAVED, DocumentSaved(Document()))
    harness.events.emit(
        EditorEvent.DOCUMENT_ACTIVATED, DocumentActivated(Document())
    )
    assert harness.spawn.coros == []
    assert harness.events.listener_count(EditorEvent.DOCUMENT_SAVED) == 0
    assert harness.events.listener_count(EditorEvent.DOCUMENT_ACTIVATED) == 0


def test_status_segment_none_when_disabled() -> None:
    """``git_enable = False`` hides the whole status-bar segment."""
    harness = make_flows(["# branch.head main"])
    harness.git.refresh()
    harness.config.git_enable = False
    assert harness.flows.status_segment() is None
    harness.config.git_enable = True
    assert harness.flows.status_segment() is not None


def test_line_marks_none_for_unnamed_buffer() -> None:
    """A pathless buffer yields no marks and never consults the service."""
    harness = make_flows(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"]
    )
    harness.git.refresh()
    calls_before = len(harness.calls)
    assert harness.flows.line_marks(Document()) is None
    assert len(harness.calls) == calls_before


def test_line_marks_read_only_returns_cached_marks() -> None:
    """A warmed cache returns the exact marks object without a spawn.

    The synchronous ``line_marks`` variant preheats the service cache; the
    read-only endpoint must hand back that very object and leave the spawn
    log untouched.
    """
    harness = make_flows(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"],
        diff_output="@@ -10,2 +10,2 @@\n",
    )
    harness.git.refresh()
    doc = Document(ROOT / "a.py")
    warmed = harness.flows.line_marks(doc)
    assert warmed is not None
    assert harness.flows.line_marks_read_only(doc) is warmed
    assert harness.spawn.coros == []


def test_line_marks_read_only_miss_queues_preheat_and_spawns_poll() -> None:
    """A preheatable miss queues the path and spawns exactly one worker.

    The miss returns ``None`` (the gutter draws bare for this frame) and
    records the path in ``_preheat_pending``; the kicked ``poll`` arms the
    in-flight guard, so repeated calls in the same frame never stack
    spawns.
    """
    harness = make_flows(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"]
    )
    harness.git.refresh()
    doc = Document(ROOT / "a.py")
    assert harness.flows.line_marks_read_only(doc) is None
    assert harness.flows._preheat_pending == {ROOT / "a.py"}
    assert len(harness.spawn.coros) == 1
    harness.flows.line_marks_read_only(doc)
    assert len(harness.spawn.coros) == 1
    harness.spawn.close_all()


def test_refresh_worker_drains_pending_preheat_paths() -> None:
    """The worker drains the pending set: the diff runs off the render path.

    After one read-only miss, the blocking worker refresh performs the
    queued path's diff subprocess, empties the pending set, and the next
    read-only lookup hits the cache without a spawn.
    """
    harness = make_flows(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"],
        diff_output="@@ -1,1 +1,2 @@\n",
    )
    harness.git.refresh()
    doc = Document(ROOT / "a.py")
    assert harness.flows.line_marks_read_only(doc) is None
    harness.spawn.close_all()
    state = harness.flows._refresh_worker()
    assert state is not None
    diff_calls = [argv for argv, _cwd in harness.calls if "diff" in argv]
    assert len(diff_calls) == 1
    assert harness.flows._preheat_pending == set()
    assert harness.flows.line_marks_read_only(doc) is not None


def test_read_only_miss_forces_repaint_on_equal_snapshot() -> None:
    """A read-only miss forces one repaint even on an equal snapshot.

    The miss arms ``_force_repaint``; the next ``_refresh_and_apply`` over
    an unchanged porcelain snapshot must still repaint the views once (the
    async preheat landing has to reach the chrome through a repaint).
    """
    harness = make_flows(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"]
    )
    asyncio.run(harness.flows._refresh_and_apply())
    assert harness.counters.views == 1
    doc = Document(ROOT / "a.py")
    assert harness.flows.line_marks_read_only(doc) is None
    harness.spawn.close_all()
    asyncio.run(harness.flows._refresh_and_apply())
    assert harness.counters.views == 2


def test_line_marks_read_only_none_for_unnamed_buffer() -> None:
    """A pathless buffer yields ``None`` without touching git at all."""
    harness = make_flows(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"]
    )
    calls_before = len(harness.calls)
    assert harness.flows.line_marks_read_only(Document()) is None
    assert len(harness.calls) == calls_before
    assert harness.spawn.coros == []


def test_kind_for_delegates_to_service() -> None:
    """Tree coloring lookup delegates to the cached snapshot."""
    harness = make_flows(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"]
    )
    harness.git.refresh()
    assert harness.flows.kind_for(ROOT / "a.py") is GitFileKind.MODIFIED


def test_editor_mount_starts_git_timer() -> None:
    """The editor arms the git poll interval on mount, stops it on unmount.

    Degraded variant (plan-d section 4): the pilot construction cannot
    inject a fake runner into the GitService, so the case asserts the
    lifecycle only -- the timer is armed while ``git_enable`` is on, then
    dropped and the event hooks unsubscribed after unmount.  No workspace
    root is open here, so no real git subprocess runs; the visual chrome
    path stays with the manual smoke verification (plan-d section 5).
    """

    async def scenario() -> None:
        app = YateApp()
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            editor = app.editor
            assert editor.config.git_enable is True
            assert editor._git_timer is not None
        assert editor._git_timer is None
        assert editor.events.listener_count(EditorEvent.DOCUMENT_SAVED) == 0
        assert editor.events.listener_count(EditorEvent.DOCUMENT_ACTIVATED) == 0

    asyncio.run(scenario())


def test_close_closes_never_started_coroutine_without_warning() -> None:
    """``close()`` finalizes a never-started refresh coroutine (plan-g T1).

    ``poll()`` creates the coroutine object at spawn time and the unmount
    chain may run ``close()`` before the worker ever steps (the smoke
    ``quit_guard_wq`` race).  Without the close-if-CREATED branch the
    object would die unawaited and warn at GC; here the fake never runs
    the coroutine, so ``close()`` is the only thing that finalizes it.
    """
    harness = make_flows(["# branch.head main"])
    harness.flows.poll()
    coro = harness.spawn.coros[0]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        harness.flows.close()
        assert inspect.getcoroutinestate(coro) is inspect.CORO_CLOSED
        # Drop every reference so GC collects the closed coroutine while
        # the "always" filter above is still armed.
        del harness
        del coro
        gc.collect()
    never_awaited = [
        warning
        for warning in caught
        if isinstance(warning.message, RuntimeWarning)
        and "never awaited" in str(warning.message)
    ]
    assert never_awaited == []


def test_close_cancels_in_flight_worker_handle() -> None:
    """``close()`` cancels the in-flight worker handle exactly once (T2).

    The cancellation must come from the flow's own close chain, not only
    from the App-level ``cancel_all`` teardown fallback.
    """
    recorder = _RecordingSpawn()
    harness = make_flows(["# branch.head main"], spawn=recorder)
    harness.flows.poll()
    harness.flows.close()
    assert recorder.workers[0].cancelled == 1


def test_close_skips_finished_worker() -> None:
    """A finished worker is not cancelled again by ``close()`` (T3).

    The spawned coroutine first runs to completion (``_in_flight`` resets
    in its ``finally``); a worker that already finished must survive the
    close chain untouched and leave no residual in-flight state.
    """
    recorder = _RecordingSpawn()
    harness = make_flows(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"],
        spawn=recorder,
    )
    harness.flows.poll()
    asyncio.run(harness.spawn.coros[0])
    recorder.workers[0].finished = True
    harness.flows.close()
    assert recorder.workers[0].cancelled == 0
    assert harness.flows._in_flight is False


def test_close_without_poll_leaves_no_trace() -> None:
    """``close()`` without any poll leaves no trace beyond unsubscribing (T4).

    The empty-handle path (normal exit with no in-flight refresh) must not
    raise and must leave both event hooks unsubscribed.
    """
    harness = make_flows(["# branch.head main"])
    harness.flows.close()
    assert harness.spawn.coros == []
    assert harness.events.listener_count(EditorEvent.DOCUMENT_SAVED) == 0
    assert harness.events.listener_count(EditorEvent.DOCUMENT_ACTIVATED) == 0


def test_app_wq_quit_batch_leaks_no_coroutine(tmp_path: Path) -> None:
    """The ``:wq`` quit batch leaks no never-awaited coroutine (T5).

    App-level lock for the smoke ``quit_guard_wq`` race: ``:wq`` saves and
    quits inside one message batch, so the refresh spawned by the
    DOCUMENT_SAVED hook is cancelled by the loop teardown before its first
    step.  The unmount chain's ``close()`` closes the never-started
    coroutine, so GC surfaces zero ``never awaited`` RuntimeWarnings (the
    pre-fix form measured [1, 1, 1, 1, 1] over five runs, plan-g exp3).
    """
    target = tmp_path / "quit.txt"
    target.write_text("", encoding="utf-8")

    async def scenario() -> None:
        app = YateApp(target=target)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await pilot.press("h", "e", "l", "l", "o")
            await pilot.pause()
            await pilot.press("f5")
            await pilot.pause()
            await pilot.press("w", "q")
            await pilot.press("enter")
            await pilot.pause()

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        asyncio.run(scenario())
        gc.collect()
    never_awaited = [
        warning
        for warning in caught
        if isinstance(warning.message, RuntimeWarning)
        and "never awaited" in str(warning.message)
    ]
    assert never_awaited == []
