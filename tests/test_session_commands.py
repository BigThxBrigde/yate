"""Registrations for :loadsession keep the worker payload lazy (finding 1)."""

# tests legitimately poke at stub collaborators:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Coroutine
from functools import partial
from typing import cast

from yate.commands import register_commands
from yate.editor import Editor
from yate.flows.session_flows import DEFAULT_SLOT
from yate.registries import CommandRegistry


class _StubApp:
    def __init__(self) -> None:
        self.calls: list[tuple[object, dict[str, object]]] = []

    def run_worker(self, work: object, **kwargs: object) -> None:
        self.calls.append((work, kwargs))


class _StubSessionFlows:
    def __init__(self) -> None:
        self.names: list[str] = []

    async def load_named_session(self, name: str) -> None:
        self.names.append(name)


class _StubEditor:
    def __init__(self) -> None:
        self.app = _StubApp()
        self.session_flows = _StubSessionFlows()

    def message(self, text: str, kind: str = "info") -> None:  # pragma: no cover
        pass


def _env() -> tuple[CommandRegistry, _StubEditor]:
    editor = _StubEditor()
    registry = CommandRegistry()
    register_commands(registry, cast(Editor, editor))
    return registry, editor


def test_loadsession_passes_partial_callable_not_eager_coroutine() -> None:
    """:loadsession hands run_worker a callable, not an already-built coroutine."""
    registry, editor = _env()
    entry = registry.get("loadsession")
    assert entry is not None

    entry.func("  demo  ")

    assert len(editor.app.calls) == 1
    work, kwargs = editor.app.calls[0]
    assert callable(work) is True
    assert inspect.iscoroutine(work) is False
    assert isinstance(work, partial) is True
    bound = cast(partial[Coroutine[object, object, None]], work)
    assert bound.func == editor.session_flows.load_named_session
    assert bound.args == ("demo",)
    assert kwargs == {
        "group": "session-restore",
        "exclusive": True,
        "exit_on_error": False,
    }
    asyncio.run(bound())
    assert editor.session_flows.names == ["demo"]


def test_loadsession_empty_args_uses_default_slot_in_partial() -> None:
    """:loadsession with blank args binds the default slot into the partial."""
    registry, editor = _env()
    entry = registry.get("loadsession")
    assert entry is not None

    entry.func("   ")

    assert len(editor.app.calls) == 1
    work, _kwargs = editor.app.calls[0]
    assert isinstance(work, partial) is True
    bound = cast(partial[Coroutine[object, object, None]], work)
    assert bound.args == (DEFAULT_SLOT,)
    asyncio.run(bound())
    assert editor.session_flows.names == [DEFAULT_SLOT]
