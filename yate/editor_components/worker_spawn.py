"""The widget-level worker spawn module: the teardown-gated spawn.

``YateApp.run_worker`` gates app-level spawns during teardown, but
``Widget.run_worker`` builds its ``Worker`` directly via
``workers._new_worker(work, self, ...)`` -- ``node`` is the widget and no
app-level gate is consulted.  A debounced spawn firing mid-teardown would
therefore start a real task on a closing event loop (arch-review A1, the
defect class that recurred five times before the spawn gate existed).

The repayment shape keeps gate and ownership where they belong:

* the gate is the shutdown query bound onto the editor by the shell
  (``Editor.is_shutting_down``), injected as a bound method by the
  composer (L2 must not import ``yate.app``, R3, and must not read
  private L4 state, rules section 4);
* the worker stays owned by its widget -- both closures below delegate to
  ``widget.run_worker``, so ``Worker.node``, widget-scoped ``exclusive``
  groups and per-widget auto-cancel on unmount are preserved verbatim.

This module hosts the ONLY widget-level ``.run_worker`` call sites in the
codebase (frozen by ``WORKER_SPAWN_LEGACY_SITES`` in
``tests/test_architecture.py``).  Components never call it directly: their
constructors take an optional :obj:`WidgetSpawnFactory` and bind the
resulting spawn once; production wiring always injects a factory built
with ``functools.partial(gated_widget_spawn, app)`` (constructor
injection, R3/R8 -- components never reach for the App themselves).
"""

from __future__ import annotations

from collections.abc import Callable

from textual.widget import Widget
from textual.worker import Worker, WorkType

from yate.logs import tracing

log = tracing.get_logger(__name__)

#: A bound spawn for one widget -- same signature as ``Widget.run_worker``.
type WorkerSpawn = Callable[..., Worker[object]]

#: Builds the gated spawn for a widget at construction time; production
#: wiring passes ``functools.partial(gated_widget_spawn, ed.is_shutting_down)``
#: (the editor-owned shutdown query, injected as a bound method).
type WidgetSpawnFactory = Callable[[Widget], WorkerSpawn]


def gated_widget_spawn(gate: Callable[[], bool], widget: Widget) -> WorkerSpawn:
    """Bind a teardown-gated spawn for *widget* behind *gate*.

    *gate* is the shutdown query bound onto the editor by the shell
    (``Editor.is_shutting_down``, wrapping ``YateApp.is_shutting_down``):
    L2 must not import ``yate.app`` (R3) and must not read private L4
    state, so the semantic callable is injected instead.  The returned
    callable mirrors ``Widget.run_worker``: once teardown has begun,
    spawns force ``start=False`` so they are registered but never started
    (no task can outlive the worker drain or the loop close); before the
    flag they run normally.  The inner call resolves ``run_worker`` on the
    widget at call time, so test patches of the class-level verb stay
    effective.
    """

    def spawn[ResultType](
        work: WorkType[ResultType],
        name: str | None = "",
        group: str = "default",
        description: str = "",
        exit_on_error: bool = True,
        start: bool = True,
        exclusive: bool = False,
        thread: bool = False,
    ) -> Worker[ResultType]:
        if gate():
            start = False
            # teardown forensics: the worker is registered but never starts
            log.debug("gated widget spawn held unstarted: group=%s", group)
        return widget.run_worker(
            work,
            name=name,
            group=group,
            description=description,
            exit_on_error=exit_on_error,
            start=start,
            exclusive=exclusive,
            thread=thread,
        )

    return spawn


def plain_widget_spawn(widget: Widget) -> WorkerSpawn:
    """Bind the plain widget verb for *widget* -- the unwired fallback.

    Production wiring always injects a :obj:`WidgetSpawnFactory`; the
    ``None`` default (headless / legacy test constructions, same pattern
    as the optional collaborators on ``EditorView``) has no app and hence
    no teardown window to gate, so it binds the ungated widget verb.  The
    inner call still resolves ``run_worker`` per call, keeping class-level
    test patches effective.
    """

    def spawn[ResultType](
        work: WorkType[ResultType],
        name: str | None = "",
        group: str = "default",
        description: str = "",
        exit_on_error: bool = True,
        start: bool = True,
        exclusive: bool = False,
        thread: bool = False,
    ) -> Worker[ResultType]:
        return widget.run_worker(
            work,
            name=name,
            group=group,
            description=description,
            exit_on_error=exit_on_error,
            start=start,
            exclusive=exclusive,
            thread=thread,
        )

    return spawn
