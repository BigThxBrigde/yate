"""L3 flow modules: single-purpose orchestration split out of the editor.

Each module here is constructed by :class:`yate.editor.Editor` with explicit
collaborators and callbacks; none of them imports upward (no ``yate.editor``
/ ``yate.app``) and none holds the App handle (architecture-boundaries
section 1 L3, R11).  The package ``__init__`` stays lazy (architecture-boundaries
rule 3.5): no re-exports, import every module by its full path, e.g.
``from yate.flows.completion_flows import CompletionFlows``.

What this module *does* declare is the shared vocabulary **and helpers** of
the capabilities the editor injects into the flows -- it builds those
callables once and hands the same ones to every flow (issue IKJUWP), and it
owns the async primitives the flow modules used to hand-roll one by one
(audit IL3XKW m2): :func:`arm_debounce` / :func:`cancel_debounce` and
:class:`StaleToken`.  No flows submodule is imported here -- the helpers are
plain functions plus one small state class -- so the laziness promise above
still holds; the single ``yate`` import is ``yate.session`` (an L1 module,
so a downward -- never upward -- edge) purely for the ``QuickFixEntry``
alias of ``SetQuickFixFn``, and the two Textual module imports it also
makes are cheap and every flow submodule needs them anyway.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from textual.screen import Screen
from textual.widget import Widget
from textual.worker import Worker

from yate.session import QuickFixEntry

#: ``message(text, kind)`` -- write one line on the message line (*kind* is a
#: :data:`yate.editor_components.commandline.MESSAGE_COLORS` key: ``"info"`` /
#: ``"error"`` / ``"warn"`` / ``"ok"``); the editor owns the callable.
type MessageFn = Callable[[str, str], None]

#: Bound ``App.run_worker``: the background-work verb injected by the editor.
#: Flows never hold the App handle themselves (R11 / capability injection).
type SpawnFn = Callable[..., Worker[object]]

#: Builds the teardown-gated widget spawn for one widget (mirror of
#: ``editor_components.worker_spawn.WidgetSpawnFactory``, spelled here so
#: the pass-through flow parameters need no editor_components import).
type WidgetSpawnFactory = Callable[[Widget], Callable[..., Worker[object]]]

#: ``push_overlay(screen)`` -- mount a modal overlay on the screen stack
#: (every yate overlay is a ``ModalScreen[None]``, hence the precise result
#: type rather than a vague ``object`` / ``Any``).
type OverlayPusher = Callable[[Screen[None]], None]

#: Query a state flag a flow must respect before acting -- ``mounted``,
#: ``has_modal_screen``, ``explorer_focused``.  Evaluated at call time, so the
#: answer follows the shell instead of the construction moment.
type StateQuery = Callable[[], bool]

#: Open the selected path set handed over by the file manager screen
#: (files vs directories are resolved by the flows layer, Q2 semantics).
type OpenSelectedFn = Callable[[list[Path]], None]

#: ``set_quickfix(provider, entries, label)`` -- publish one provider's
#: quickfix batch to the shared L1 result set (the LspSync diagnostics
#: publisher and the LspNavigationFlows references publisher share it).
type SetQuickFixFn = Callable[[str, list[QuickFixEntry], str], None]


@dataclass(frozen=True)
class ScreenStackUi:
    """The screen-stack verbs an overlay-driving flow receives (no App handle).

    Bundles what :class:`OverlayFlows` and :class:`FileManagerFlows` used to
    take as three separate ``push_screen`` / ``pop_screen`` / ``current_screen``
    parameters (audit IL3XKW M1); the editor injects bound methods, so the
    record holds callables, never the App itself (R11 / capability injection).
    """

    push: Callable[..., object]
    pop: Callable[[], object]
    current: Callable[[], Screen[None]]


def arm_debounce(
    pending: asyncio.TimerHandle | None,
    delay: float,
    callback: Callable[[], object],
    *,
    loop: asyncio.AbstractEventLoop | None = None,
) -> asyncio.TimerHandle:
    """Cancel *pending* (if armed) and (re)arm one single-shot debounce timer.

    The flows' shared debounce shape (audit IL3XKW m2): every re-arm cancels
    the previous handle first, so a burst collapses into one late callback.
    *loop* is injectable for tests; ``None`` resolves the running loop, same
    as the call sites it replaces.
    """
    if pending is not None:
        pending.cancel()
    active = asyncio.get_running_loop() if loop is None else loop
    return active.call_later(delay, callback)


def cancel_debounce(pending: asyncio.TimerHandle | None) -> None:
    """Drop a pending debounce handle if armed; ``None`` is a no-op."""
    if pending is not None:
        pending.cancel()


@dataclass
class StaleToken:
    """Monotonic request-generation guard for injected-worker flows.

    Bump on invalidation (new target / dismissal), snapshot at dispatch,
    and let the worker check :meth:`is_stale` before applying its result --
    the shape the hover / completion / lsp-navigation flows hand-rolled
    (audit IL3XKW m2).  Stateful, hence a dataclass rather than functions
    (coding-style 3.6: classes only when state demands it).
    """

    value: int = 0

    def bump(self) -> int:
        """Invalidate outstanding results; return the new generation."""
        self.value += 1
        return self.value

    def snapshot(self) -> int:
        """The current generation, to capture alongside a dispatch."""
        return self.value

    def is_stale(self, token: int) -> bool:
        """Whether a captured *token* predates the latest bump."""
        return token != self.value
