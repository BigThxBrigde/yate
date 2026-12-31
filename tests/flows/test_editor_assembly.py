"""Assembly-layer regression pins for plan-g (compose entry + step table).

Covers the behaviour-preserving refactor of the editor assembly: the
single :func:`~yate.editor_compose.compose_editor` entry populates every
flow attribute, the early factories keep their lazy-dereference contract
(no widgets needed), the bundled frozen injection records
(:class:`~yate.flows.ScreenStackUi` / :class:`~yate.flows.overlay_flows.OverlayVerbs`)
hold the M1 constructor shapes, and the migrated overlay push still
clears the stale bottom message (recorded against the pre-migration
implementation: ``prompt.idle`` first, then ``push_screen(screen, callback)``).
"""

# tests legitimately poke at assembly internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import dataclasses
import inspect
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, cast

import pytest
from textual.app import App
from textual.screen import Screen

import yate.editor_compose as compose
from yate.app import YateApp
from yate.config import YateConfig
from yate.editor import Editor
from yate.editor_components.commandline import PromptBar
from yate.flows import ScreenStackUi
from yate.flows.chunked_flows import ChunkedFlows
from yate.flows.completion_flows import CompletionFlows
from yate.flows.document_flows import DocumentFlows
from yate.flows.extension_flows import ExtensionFlows
from yate.flows.file_manager_flows import FileManagerFlows
from yate.flows.file_watch_flows import FileWatchFlows
from yate.flows.git_flows import GitFlows
from yate.flows.hover_flows import HoverFlows
from yate.flows.lsp_navigation_flows import LspNavigationFlows
from yate.flows.lsp_sync import LspSync
from yate.flows.macro_flows import MacroFlows
from yate.flows.mouse_flows import MouseFlows
from yate.flows.navigation_flows import NavigationFlows
from yate.flows.overlay_flows import OverlayFlows, OverlayVerbs
from yate.flows.prompt_flows import PromptFlows
from yate.flows.quickfix_flows import QuickFixFlows
from yate.flows.session_flows import SessionFlows
from yate.flows.shell_flows import ShellFlows
from yate.flows.whichkey_flows import WhichKeyFlows
from yate.flows.window_flows import WindowFlows
from yate.keymaps.registry import KeymapSet
from yate.registries import ActionRegistry, CommandRegistry
from yate.services.workspace import Workspace
from yate.session import EditorSession

#: The 20 flow attributes ``compose_editor`` must leave populated
#: (hardcoded per audit IL3XKW M1: a new flow adds a row here and one
#: ``ASSEMBLY_STEPS`` entry, and forgetting either side fails a test).
FLOW_ATTRIBUTES: tuple[tuple[str, type[object]], ...] = (
    ("chunked_flows", ChunkedFlows),
    ("completion", CompletionFlows),
    ("document_flows", DocumentFlows),
    ("extension_flows", ExtensionFlows),
    ("file_manager_flows", FileManagerFlows),
    ("file_watch_flows", FileWatchFlows),
    ("git_flows", GitFlows),
    ("hover", HoverFlows),
    ("lsp_navigation", LspNavigationFlows),
    ("lsp_sync", LspSync),
    ("macro_flows", MacroFlows),
    ("mouse_flows", MouseFlows),
    ("navigation_flows", NavigationFlows),
    ("overlays", OverlayFlows),
    ("prompt_flows", PromptFlows),
    ("quickfix_flows", QuickFixFlows),
    ("session_flows", SessionFlows),
    ("shell", ShellFlows),
    ("whichkey", WhichKeyFlows),
    ("window_flows", WindowFlows),
)


def _inert(*args: object, **kwargs: object) -> object:
    """An inert injected callable: accepts anything, returns ``None``."""
    return None


def _inert_verbs() -> OverlayVerbs:
    """An :class:`OverlayVerbs` whose every verb is an inert recorder-free stub."""
    return OverlayVerbs(
        message=lambda text, kind: None,
        mounted=lambda: True,
        refresh=lambda: None,
        readonly_notice=lambda: None,
        focus_editor=lambda: None,
        open_path=lambda path: None,
        reveal_match=lambda path, row, col: True,
        execute_action=lambda name: True,
        run_command=lambda text: None,
    )


def test_compose_editor_populates_every_flow_attribute(tmp_path: Path) -> None:
    """The single compose entry leaves all 20 flow attributes in place."""

    async def scenario() -> None:
        app = YateApp(target=tmp_path)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            for attr, flow_type in FLOW_ATTRIBUTES:
                flow = getattr(app.editor, attr)
                assert isinstance(flow, flow_type), attr

    asyncio.run(scenario())


def test_assembly_survives_without_widgets() -> None:
    """The early factories build on a widget-less editor (lazy dereference).

    Arranges the front half of ``ASSEMBLY_STEPS`` directly against a bare
    editor: constructing the git / file-watch / macro flows must succeed
    while no widget exists yet -- their repaint callbacks are lambdas
    that dereference ``ed.status_bar`` etc. only when fired, so the very
    success of construction (no ``AttributeError``) pins the contract.
    """
    ed = object.__new__(Editor)
    ed.app = cast(App[None], SimpleNamespace(run_worker=_inert))
    ed.config = YateConfig()
    ed.ext_files = []
    ed.ext_dirs = []
    ed._mounted = False

    compose._build_models(ed, None)
    compose._build_git_flows(ed)
    compose._build_file_watch_flows(ed)
    compose._build_macro_flows(ed)

    assert isinstance(ed.git_flows, GitFlows)
    assert isinstance(ed.file_watch_flows, FileWatchFlows)
    assert isinstance(ed.macro_flows, MacroFlows)
    # The widgets segment never ran: nothing dereferenced these attributes.
    assert not hasattr(ed, "status_bar")
    assert not hasattr(ed, "prompt_bar")
    assert not hasattr(ed, "explorer_tree")


def test_overlay_ctor_takes_stack_and_verbs() -> None:
    """``OverlayFlows.__init__`` is the bundled M1 shape + spawn factory."""
    params = list(inspect.signature(OverlayFlows.__init__).parameters)
    assert set(params) == {
        "self",
        "stack",
        "verbs",
        "config",
        "keymaps",
        "commands",
        "actions",
        "session",
        "workspace",
        "prompt",
        "make_spawn",
        "on_search_results",
    }
    assert len(params) == 12


def test_screen_stack_ui_is_frozen() -> None:
    """``ScreenStackUi`` bundles exactly the three screen-stack verbs, frozen."""
    field_names = [field.name for field in dataclasses.fields(ScreenStackUi)]
    assert field_names == ["push", "pop", "current"]
    ui = ScreenStackUi(
        push=_inert,
        pop=lambda: None,
        current=lambda: cast(Screen[None], None),
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(ui, "push", _inert)


def test_overlay_push_still_clears_stale_message() -> None:
    """The migrated push keeps the pre-clear semantics (behaviour record).

    Pre-migration baseline (recorded on the old 20-parameter constructor
    with the same fakes): ``prompt.idle`` fires first, then
    ``push_screen(screen, callback)`` -- exactly two calls, arguments
    passed through untouched.
    """
    calls: list[object] = []

    class _FakePromptBar:
        def idle(self) -> None:
            calls.append("prompt.idle")

    def push(screen: object, callback: object = None) -> None:
        calls.append(("push", screen, callback))

    flows = OverlayFlows(
        stack=ScreenStackUi(
            push=push,
            pop=lambda: None,
            current=lambda: cast(Screen[None], None),
        ),
        verbs=_inert_verbs(),
        config=cast(YateConfig, None),
        keymaps=cast(KeymapSet, None),
        commands=cast(CommandRegistry, None),
        actions=cast(ActionRegistry, None),
        session=cast(EditorSession, None),
        workspace=cast(Workspace, None),
        prompt=cast(PromptBar, _FakePromptBar()),
    )
    screen = cast(Screen[None], object())
    callback = cast(Callable[[None], object], object())

    flows.push(screen, callback=callback)

    assert calls == ["prompt.idle", ("push", screen, callback)]
