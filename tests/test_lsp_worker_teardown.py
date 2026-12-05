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
    setattr(app, "_workers", cast(Any, workers))


def test_on_unmount_drain_cancels_and_awaits_workers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every registered worker is cancelled once and then awaited once."""
    app = YateApp()
    workers = [_FakeWorker(), _FakeWorker()]
    _install_workers(app, workers)

    asyncio.run(app._drain_workers())

    assert [w.cancel_count for w in workers] == [1, 1]
    assert [w.wait_count for w in workers] == [1, 1]


def test_on_unmount_drain_swallows_worker_cancelled_and_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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
