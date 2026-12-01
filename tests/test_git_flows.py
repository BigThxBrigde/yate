"""Tests for the git polling flow (yate.flows.git_flows).

Every case runs against the plan-a fake runner (no real git subprocess) and
a spawn recorder that captures worker callables without running them, so
no Textual app is mounted in the unit cases; the App-level lifecycle case
follows the tests/test_app_idle.py ``asyncio.run`` precedent and rides the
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
from typing import cast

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


class _Counters:
    """Counting closures for the three repaint callbacks."""

    def __init__(self) -> None:
        self.status = 0
        self.views = 0
        self.explorer = 0

    def bump_status(self) -> None:
        self.status += 1

    def bump_views(self) -> None:
        self.views += 1

    def bump_explorer(self) -> None:
        self.explorer += 1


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
) -> _Harness:
    """Build a real GitFlows wired to the fakes (casts only here).

    *records* / *status_code* mirror the plan-a ``make_service`` fixture:
    the fake runner answers every status poll with the NUL-joined records
    (or the failing returncode with empty output) and every diff poll with
    *diff_output*.  *mounted* (default ``True``) feeds the harness's
    mounted query; the pre-mount cases pass ``False``.  *active_path*
    wires the worker's marks-preheat provider (``None`` -- the default --
    keeps the preheat off, i.e. a pathless buffer).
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
    spawn = _SpawnLog()
    counters = _Counters()
    events = EventHub()
    flows = GitFlows(
        git,
        cfg,
        events,
        spawn=cast(SpawnFn, spawn),
        mounted=lambda: mounted,
        refresh_status=counters.bump_status,
        refresh_views=counters.bump_views,
        refresh_explorer=counters.bump_explorer,
        workspace_root=lambda: root,
        active_path=active_path if active_path is not None else lambda: None,
    )
    return _Harness(
        flows=flows,
        git=git,
        spawn=spawn,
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
