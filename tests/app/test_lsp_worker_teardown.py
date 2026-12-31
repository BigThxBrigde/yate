"""Regression tests for draining Textual workers during app unmount."""

# tests legitimately poke at internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
from typing import Any, cast

import pytest
from textual.worker import WorkerCancelled, WorkerFailed

from yate import app as app_module
from yate.app import YateApp


class _FakeWorker:
    """Small Worker stand-in that records cancel/wait calls."""

    def __init__(
        self,
        error: BaseException | None = None,
        hang: bool = False,
    ) -> None:
        self.cancel_count = 0
        self.wait_count = 0
        self._error = error
        self._hang = hang

    def cancel(self) -> None:
        """Record the cancellation request."""
        self.cancel_count += 1

    async def wait(self) -> None:
        """Record the wait, then optionally hang or raise."""
        self.wait_count += 1
        if self._hang:
            await asyncio.Event().wait()
        if self._error is not None:
            raise self._error


def _install_workers(app: YateApp, workers: list[_FakeWorker]) -> None:
    """Swap the app's worker manager for a plain list of fakes."""
    setattr(app, "_workers", cast(Any, workers))  # noqa: Any - swap WorkerManager with a test double


def test_on_unmount_drain_cancels_and_awaits_workers() -> None:
    """Every registered worker is cancelled once and then awaited once."""
    app = YateApp()
    workers = [_FakeWorker(), _FakeWorker()]
    _install_workers(app, workers)

    asyncio.run(app._drain_workers())

    assert [w.cancel_count for w in workers] == [1, 1]
    assert [w.wait_count for w in workers] == [1, 1]


def test_on_unmount_drain_swallows_worker_cancelled_and_failed() -> None:
    """Cancelled and failed workers do not abort the remaining teardown."""
    app = YateApp()
    workers = [
        _FakeWorker(WorkerCancelled("cancelled")),
        _FakeWorker(WorkerFailed(RuntimeError("boom"))),
        _FakeWorker(),
    ]
    _install_workers(app, workers)

    asyncio.run(app._drain_workers())

    assert [w.cancel_count for w in workers] == [1, 1, 1]
    assert [w.wait_count for w in workers] == [1, 1, 1]


def test_on_unmount_drain_times_out_without_raising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A hung worker is reported and the drain returns without raising."""
    app = YateApp()
    workers = [_FakeWorker(hang=True)]
    _install_workers(app, workers)
    monkeypatch.setattr(app_module, "_WORKER_DRAIN_TIMEOUT_S", 0.01)
    warnings: list[tuple[str, tuple[object, ...]]] = []

    def warning(message: str, *args: object) -> None:
        warnings.append((message, args))

    monkeypatch.setattr(app_module.log, "warning", warning)

    asyncio.run(app._drain_workers())

    assert warnings == [("timed out draining %d worker(s)", (1,))]
    assert workers[0].cancel_count == 1
    assert workers[0].wait_count == 1


def test_on_unmount_runs_drain_after_editor_teardown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The editor is torn down before workers are drained."""
    app = YateApp()
    order: list[str] = []

    async def editor_teardown() -> None:
        order.append("editor")

    async def drain() -> None:
        order.append("drain")

    monkeypatch.setattr(app.editor, "on_unmount", editor_teardown)
    monkeypatch.setattr(app, "_drain_workers", drain)

    asyncio.run(app.on_unmount())

    assert order == ["editor", "drain"]


def test_on_unmount_drains_lsp_sync_worker_before_loop_close() -> None:
    """A real lsp-sync worker is done by the time on_unmount returns."""

    async def pending_work() -> None:
        await asyncio.Event().wait()

    async def scenario() -> None:
        app = YateApp()
        async with app.run_test(size=(100, 30)) as pilot:
            worker = app.run_worker(
                pending_work, group="lsp-sync", exit_on_error=False,
            )
            await pilot.pause()
            await app.on_unmount()
            task = cast(asyncio.Task[None] | None, getattr(worker, "_task"))
            assert task is not None
            assert task.done() is True
            assert worker not in list(app.workers)

    asyncio.run(scenario())


def test_teardown_emits_no_pending_worker_or_contextvar_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Unmounting an app with a live worker keeps stderr free of teardown warnings."""

    async def pending_work() -> None:
        await asyncio.Event().wait()

    async def scenario() -> None:
        app = YateApp()
        async with app.run_test(size=(100, 30)) as pilot:
            app.run_worker(pending_work, group="lsp-sync", exit_on_error=False)
            await pilot.pause()

    asyncio.run(scenario())
    stderr = capsys.readouterr().err
    assert "Task was destroyed but it is pending" not in stderr
    assert "was created in a different Context" not in stderr


def test_run_worker_never_starts_after_shutdown_begins() -> None:
    """A worker spawned once teardown began is registered but never started.

    The spawn gate (``YateApp.run_worker`` flipping to ``start=False``) is
    what keeps a late debounced spawn from creating a task that would be
    missed by the drain snapshot and die pending at loop close.
    """

    async def pending_work() -> None:
        await asyncio.Event().wait()

    async def scenario() -> None:
        app = YateApp()
        async with app.run_test(size=(100, 30)) as pilot:
            live = app.run_worker(
                pending_work, group="lsp-sync", exit_on_error=False,
            )
            await pilot.pause()
            live_task = cast(asyncio.Task[None] | None, getattr(live, "_task"))
            assert live_task is not None
            app._shutdown_started = True
            frozen = app.run_worker(
                pending_work, group="lsp-sync", exit_on_error=False,
            )
            assert getattr(frozen, "_task") is None

    asyncio.run(scenario())


def test_on_unmount_flags_shutdown_before_editor_teardown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both teardown flags flip before the editor teardown chain begins.

    ``YateApp.on_unmount`` sets ``_shutdown_started`` and the editor flips
    ``_mounted`` before any teardown step runs, so every flow-side gate
    (git repaints, completion queries, LSP spawn sites) is already inert.
    """

    async def scenario() -> None:
        app = YateApp()
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            editor = app.editor
            observed: list[tuple[bool, bool]] = []

            async def spy_shutdown() -> None:
                observed.append((app._shutdown_started, editor.mounted))

            monkeypatch.setattr(editor.lsp, "shutdown_all", spy_shutdown)
            await app.on_unmount()
            assert observed
            assert all(entry == (True, False) for entry in observed)

    asyncio.run(scenario())
