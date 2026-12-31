"""Lifecycle tests for the gated widget spawn (arch-review A1 repayment).

``Widget.run_worker`` builds its ``Worker`` directly (``node`` = widget)
and never consults the app-level teardown gate, so the widget-level spawns
repaid onto ``editor_components.worker_spawn.gated_widget_spawn`` get
their own lifecycle coverage here:

* ownership: a spawn produced by the gated factory keeps the widget as
  ``Worker.node`` (per-widget cancellation and widget-scoped groups are
  preserved verbatim);
* gate: once teardown has begun, a widget-level spawn is registered but
  never started (no task), mirroring the app-level gate in
  ``test_lsp_worker_teardown.py``;
* guard: the counting behind ``WORKER_SPAWN_LEGACY_SITES`` tells a bare
  ``.run_worker`` call from an injected verb reference (negative drill).
"""

from __future__ import annotations

import ast
import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import cast

from textual.widgets import Static

from tests.architecture import _support as arch
from yate.app import YateApp
from yate.editor_components.worker_spawn import gated_widget_spawn

#: The guard's AST counter, reached through ``getattr`` like the shared
#: assertions in ``test_macro_wiring.py`` (it is a test-support helper).
bare_run_worker_calls = cast(
    "Callable[[Path], int]", getattr(arch, "bare_run_worker_calls")
)

_PROJECT: Path = Path(__file__).resolve().parent.parent.parent
_YATE: Path = _PROJECT / "yate"

#: The widgets that spawn through the injected gated factory (the six
#: components of the 2026-12-22 repayment plus the per-pane view).
_SPAWN_OWNERS: frozenset[str] = frozenset({
    "EditorView",
    "MarkdownDocScreen",
    "PaletteScreen",
    "FindReplaceScreen",
    "TerminalPanel",
    "FileManagerScreen",
})


def test_production_constructions_wire_the_gated_spawn() -> None:
    """Every production construction of the spawn owners injects make_spawn.

    Guard for review S-2: ``make_spawn`` is optional (the unwired fallback
    serves headless test constructions), so the frozen ``.run_worker``
    registry cannot catch a *future production construction site* that
    forgets the factory -- it would silently bypass the teardown gate.
    This AST scan can: every constructor call of the six spawn-owning
    widgets under ``yate/`` must pass a ``make_spawn`` keyword.
    """
    missing: list[str] = []
    for path in sorted(_YATE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in _SPAWN_OWNERS
                and not any(kw.arg == "make_spawn" for kw in node.keywords)
            ):
                missing.append(f"{path.relative_to(_PROJECT)}:{node.lineno}")
    assert not missing, f"production constructions missing make_spawn: {missing}"


def test_gated_widget_spawn_keeps_widget_ownership() -> None:
    """The spawn closure delegates to the widget: the Worker node is the widget."""

    async def pending_work() -> None:
        await asyncio.Event().wait()

    async def scenario() -> None:
        app = YateApp()
        async with app.run_test(size=(100, 30)) as pilot:
            widget = Static()
            await app.mount(widget)
            spawn = gated_widget_spawn(app.is_shutting_down, widget)
            worker = spawn(pending_work, group="spawn-gate", exit_on_error=False)
            await pilot.pause()
            assert worker.node is widget
            task = getattr(worker, "_task")
            assert task is not None
            assert not task.done()

    asyncio.run(scenario())


def test_gated_widget_spawn_never_starts_after_shutdown_begins() -> None:
    """Once teardown began, a widget-level spawn registers without a task.

    This is the repayment's whole point: the debounced spawn paths of the
    six components (highlight / palette / find-replace / manual / terminal
    / file-manager preview) used to bypass ``YateApp.run_worker`` entirely,
    so a spawn firing mid-teardown started a real task on a closing loop.
    """

    async def pending_work() -> None:
        await asyncio.Event().wait()

    async def scenario() -> None:
        app = YateApp()
        async with app.run_test(size=(100, 30)) as pilot:
            widget = Static()
            await app.mount(widget)
            spawn = gated_widget_spawn(app.is_shutting_down, widget)
            await pilot.pause()
            # Arm the gate through the real teardown path (on_unmount sets
            # the flag before any teardown step; test_lsp_worker_teardown
            # precedent for driving it inside run_test).
            await app.on_unmount()
            assert app.is_shutting_down()
            frozen = spawn(
                pending_work, group="spawn-gate-shutdown", exit_on_error=False,
            )
            assert frozen.node is widget
            assert getattr(frozen, "_task") is None

    asyncio.run(scenario())


def test_worker_spawn_guard_counting_tells_calls_from_references(
    tmp_path: Path,
) -> None:
    """The registry counting catches new bare calls, not injected verbs.

    Negative drill for ``WORKER_SPAWN_LEGACY_SITES``: a widget-level
    ``self.run_worker(...)`` call counts (and would fail the frozen
    registry), while passing the verb as a reference
    (``spawn=ed.app.run_worker`` / ``make_spawn=partial(...)``) does not.
    """

    def write(name: str, source: str) -> Path:
        path = tmp_path / name
        path.write_text(source, encoding="utf-8")
        return path

    bare = write(
        "bare.py", "def f(self):\n    self.run_worker(work)\n",
    )
    assert bare_run_worker_calls(bare) == 1

    verb_reference = write(
        "verb.py",
        "def w(ed):\n"
        "    return partial(gated_widget_spawn, ed.app)\n"
        "spawn=ed.app.run_worker\n",
    )
    assert bare_run_worker_calls(verb_reference) == 0
