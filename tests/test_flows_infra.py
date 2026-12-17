"""Shared flows-infrastructure guards (audit IL3XKW m2, plan-e).

Three layers, none of which sleeps on a real debounce window
(coding-style 4.7): the package-root laziness promise is checked at AST
level, the two helpers and :class:`StaleToken` are exercised against a
fake loop, and the migrated hover / live-search call sites are pinned to
re-arm through the shared helper (first handle cancelled, newest kept).
"""

from __future__ import annotations

import ast
import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

from yate.editor_components.commandline import PromptBar
from yate.editor_components.hover_popup import HoverPopup
from yate.editor_components.panes import PaneManager
from yate.editor_lsp.manager import LspManager
from yate.flows import SpawnFn, StaleToken, arm_debounce, cancel_debounce
from yate.flows import hover_flows, prompt_flows
from yate.flows.hover_flows import HoverFlows
from yate.flows.prompt_flows import PromptFlows
from yate.session import EditorSession

_FLOWS_ROOT = Path(__file__).resolve().parents[1] / "yate" / "flows" / "__init__.py"


# ------------------------------------------------------------------- fakes


class _FakeHandle:
    """Stand-in for ``asyncio.TimerHandle``: counts ``cancel`` calls."""

    def __init__(self) -> None:
        self.cancels = 0

    def cancel(self) -> None:
        self.cancels += 1


class _FakeLoop:
    """Records ``call_later`` arming; hands out one sentinel per arming."""

    def __init__(self) -> None:
        self.armed: list[tuple[float, object]] = []
        self.handles: list[_FakeHandle] = []

    def call_later(
        self, delay: float, callback: Callable[[], object], *_args: object
    ) -> _FakeHandle:
        self.armed.append((delay, callback))
        handle = _FakeHandle()
        self.handles.append(handle)
        return handle


def _noop(*_args: object, **_kwargs: object) -> None:
    """Typed no-op standing in for the injected spawn / message callables."""
    return None


class _FakePopup:
    """The ``HoverPopup`` surface ``on_mouse_move`` touches."""

    def __init__(self) -> None:
        self.is_open = False

    def close(self) -> None:
        self.is_open = False


# ------------------------------------------------------- package-root guards


def _flows_root_import_names() -> list[str]:
    """Module names imported by the package root, read from its AST."""
    tree = ast.parse(_FLOWS_ROOT.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            names.append(node.module)
    return names


def test_flows_root_imports_no_flow_submodules() -> None:
    """The lazy package root must never import a ``yate.flows.*`` module."""
    assert not [
        name for name in _flows_root_import_names()
        if name.startswith("yate.flows")
    ]


def test_flows_root_only_downward_imports() -> None:
    """The only ``yate`` import is ``yate.session`` (the registered edge)."""
    yate_names = {
        name for name in _flows_root_import_names()
        if name.startswith("yate.")
    }
    assert yate_names == {"yate.session"}


# --------------------------------------------------------------- debounce


def test_arm_debounce_cancels_previous_handle() -> None:
    """A re-arm cancels the pending handle and forwards delay/callback."""
    loop = _FakeLoop()
    previous = _FakeHandle()
    callback: Callable[[], object] = lambda: None

    handle = arm_debounce(
        cast(asyncio.TimerHandle, previous),
        0.5,
        callback,
        loop=cast(asyncio.AbstractEventLoop, loop),
    )

    assert previous.cancels == 1
    assert isinstance(handle, _FakeHandle)
    assert handle is not previous
    assert handle.cancels == 0
    assert loop.armed == [(0.5, callback)]


def test_arm_debounce_none_pending_just_arms() -> None:
    """With nothing armed the helper only arms the new single-shot timer."""
    loop = _FakeLoop()
    callback: Callable[[], object] = lambda: None

    handle = arm_debounce(
        None,
        0.25,
        callback,
        loop=cast(asyncio.AbstractEventLoop, loop),
    )

    assert isinstance(handle, _FakeHandle)
    assert loop.handles == [handle]
    assert handle.cancels == 0
    assert loop.armed == [(0.25, callback)]


def test_cancel_debounce_none_is_noop() -> None:
    """``None`` passes silently; an armed handle is cancelled exactly once."""
    cancel_debounce(None)

    handle = _FakeHandle()
    cancel_debounce(cast(asyncio.TimerHandle, handle))
    assert handle.cancels == 1


# ------------------------------------------------------------- StaleToken


def test_stale_token_bump_invalidates_snapshot() -> None:
    """A bump invalidates every earlier snapshot; generations are monotonic."""
    token = StaleToken()
    snap = token.snapshot()

    assert token.bump() == 1
    assert token.is_stale(snap) is True
    assert token.is_stale(token.snapshot()) is False
    assert token.bump() == 2
    assert token.bump() == 3


# ------------------------------------------------- migrated call-site pins


def test_hover_debounce_rearms_through_shared_helper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two moves to different positions leave exactly the newest handle."""
    monkeypatch.setattr(hover_flows, "HOVER_DEBOUNCE_S", 60.0)
    loop = _FakeLoop()
    monkeypatch.setattr(asyncio, "get_running_loop", lambda: loop)

    flows = HoverFlows(
        spawn=cast(SpawnFn, _noop),
        lsp=cast(LspManager, object()),
        session=cast(EditorSession, object()),
        panes=cast(PaneManager, object()),
        popup=cast(HoverPopup, _FakePopup()),
        has_modal_screen=lambda: False,
    )
    flows.on_mouse_move((0, 2))
    flows.on_mouse_move((1, 0))

    assert len(loop.handles) == 2
    assert loop.handles[0].cancels == 1
    assert loop.handles[1].cancels == 0
    assert cast(object, getattr(flows, "_timer")) is loop.handles[1]


def test_prompt_live_search_debounce_uses_helper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rapid keystrokes re-arm the live sweep; cancel drops the handle."""
    monkeypatch.setattr(prompt_flows, "LIVE_SEARCH_DEBOUNCE_S", 60.0)
    loop = _FakeLoop()
    monkeypatch.setattr(asyncio, "get_running_loop", lambda: loop)

    flows = PromptFlows(
        session=cast(EditorSession, object()),
        panes=cast(PaneManager, object()),
        prompt=cast(PromptBar, object()),
        message=_noop,
        readonly_notice=lambda: None,
        refresh=lambda: None,
    )
    live_search = cast(Callable[[str], None], getattr(flows, "_live_search"))
    live_search("a")
    live_search("a")

    assert len(loop.handles) == 2
    assert loop.handles[0].cancels == 1
    assert cast(object, getattr(flows, "_live_timer")) is loop.handles[1]

    flows.cancel_live_search()
    assert loop.handles[1].cancels == 1
    assert getattr(flows, "_live_timer") is None
