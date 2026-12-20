"""Runtime display of the bundled changelog: loader, editor wiring, commands.

Covers ``load_changelog_markdown`` / ``load_doc_markdown`` (degradation,
language fallback), the ``Editor`` overlay wiring (``show_changelog`` /
``show_manual`` push guards) and the ``:changelog`` command registration.
"""

# pyright: reportPrivateUsage=false, reportArgumentType=false

from __future__ import annotations

from typing import Any, cast

import pytest

from textual.screen import Screen

from yate.editor import Editor
from yate.editor_components.manual import (
    MarkdownDocScreen,
    load_changelog_markdown,
    load_doc_markdown,
    load_manual_markdown,
)
from yate.flows import ScreenStackUi
from yate.flows.overlay_flows import OverlayFlows, OverlayVerbs
from yate.registries import CommandRegistry


class _FakeScreen:
    """Stand-in for whatever screen the app currently shows."""


class _FakePromptBar:
    """Minimal PromptBar stand-in: Editor.push_overlay idles it."""

    def idle(self) -> None:
        """Accept the editor's push-overlay idle notification (no-op)."""
        pass


class _FakeApp:
    """Screen-stack stand-in injected into OverlayFlows by the editor."""

    def __init__(self, *, screen: object | None = None):
        self.screen: object = _FakeScreen() if screen is None else screen
        self.theme = "yate-mocha"
        self.pushed: list[tuple[MarkdownDocScreen, object]] = []

    def push_screen(
        self, screen: MarkdownDocScreen, callback: object = None
    ) -> None:
        """Record the pushed screen and its callback like the real app."""
        self.pushed.append((screen, callback))


def _make_editor(app: _FakeApp, *, mounted: bool = True) -> Editor:
    """An Editor bound to *app* without running __init__ (overlay path only).

    Attaches a real :class:`OverlayFlows`: the push guards under test
    live there since the overlay-flow extraction; the collaborators it does
    not touch on this path are stubbed with ``None``.  The screen-stack
    verbs/query are injected the same way :mod:`yate.editor` wires them.
    """
    editor = object.__new__(Editor)
    editor._mounted = mounted
    editor.prompt_bar = cast(Any, _FakePromptBar())
    editor.overlays = OverlayFlows(
        stack=ScreenStackUi(
            push=app.push_screen,
            pop=lambda: None,
            current=lambda: cast(Screen[None], app.screen),
        ),
        verbs=OverlayVerbs(
            message=lambda text, kind: None,
            mounted=lambda: mounted,
            refresh=lambda: None,
            readonly_notice=lambda: None,
            focus_editor=lambda: None,
            open_path=lambda path: None,
            reveal_match=lambda path, row, col: True,
            execute_action=lambda name: True,
            run_command=lambda text: None,
        ),
        config=cast(Any, None),  # config: only the screensaver flow reads it
        keymaps=cast(Any, None),  # keymaps / commands / actions / workspace
        commands=cast(Any, None),
        actions=cast(Any, None),
        session=cast(Any, None),  # session: only project replace reads it
        workspace=cast(Any, None),
        prompt=cast(Any, _FakePromptBar()),
    )
    return editor


class _Missing:
    """Resource stand-in where nothing exists."""

    def is_file(self) -> bool:
        """The resource never exists on disk."""
        return False

    def read_text(self, encoding: str = "utf-8") -> str:
        """Raise like reading a missing bundled resource would."""
        raise FileNotFoundError("changelog.<lang>.md")


class _MissingFiles:
    """Resource-container stand-in whose every entry is missing."""

    def joinpath(self, *_parts: str) -> Any:
        """Every child of this container is missing too."""
        return _Missing()


def _fake_files(*_parts: str) -> Any:
    """Callable stand-in for importlib.resources.files()."""
    return _MissingFiles()


# --- markdown loaders -------------------------------------------------------


def test_changelog_resources_are_bundled() -> None:
    en = load_changelog_markdown("en")
    zh = load_changelog_markdown("zh")
    assert en.startswith("# Changelog")
    assert zh.startswith("# 变更日志")
    # shipped copies are end-user documents: no maintainer wording
    assert "do not edit" not in en
    assert "请勿手工编辑" not in zh


def test_unknown_lang_falls_back_to_en() -> None:
    assert load_changelog_markdown("fr") == load_changelog_markdown("en")


@pytest.mark.parametrize(
    "lang,expected",
    [
        pytest.param("en", "No changelog is shipped", id="en"),
        pytest.param("zh", "此构建未包含变更日志", id="zh"),
    ],
)
def test_missing_changelog_resource_returns_placeholder_without_raising(
    lang: str, expected: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("yate.editor_components.manual.files", _fake_files)
    assert expected in load_changelog_markdown(lang)


def test_missing_manual_resource_returns_placeholder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("yate.editor_components.manual.files", _fake_files)
    assert "No manual" in load_doc_markdown("manual", "en")


def test_load_manual_markdown_keeps_behaviour() -> None:
    # thin wrapper: identical output to the generalized loader
    for lang in ("en", "zh"):
        assert load_manual_markdown(lang) == load_doc_markdown("manual", lang)


# --- editor overlay wiring --------------------------------------------------


def test_show_changelog_pushes_doc_screen_without_changing_theme() -> None:
    app = _FakeApp()
    editor = _make_editor(app)
    editor.overlays.show_changelog("zh")
    assert len(app.pushed) == 1
    screen, callback = app.pushed[0]
    assert isinstance(screen, MarkdownDocScreen)
    assert screen._kind == "changelog"
    assert screen._lang == "zh"
    assert screen._title == "changelog"
    # the viewer follows the active theme via the Textual bridge, so no
    # theme switch happens on push and no restore callback is installed
    assert callback is None
    assert app.theme == "yate-mocha"


def test_show_manual_pushes_manual_screen() -> None:
    app = _FakeApp()
    editor = _make_editor(app)
    editor.overlays.show_manual("en")
    screen, _callback = app.pushed[0]
    assert isinstance(screen, MarkdownDocScreen)
    assert screen._kind == "manual"
    assert screen._title == "user manual"


def test_not_mounted_does_not_push() -> None:
    app = _FakeApp()
    editor = _make_editor(app, mounted=False)
    editor.overlays.show_changelog()
    assert app.pushed == []
    assert app.theme == "yate-mocha"


def test_already_on_doc_screen_does_not_stack() -> None:
    app = _FakeApp(screen=MarkdownDocScreen(kind="manual", lang="en",
                                            title="user manual"))
    editor = _make_editor(app)
    editor.overlays.show_changelog()
    assert app.pushed == []


# --- command registration ---------------------------------------------------


def test_changelog_command_registered() -> None:
    from yate.commands import register_commands

    registry = CommandRegistry()
    forwarded: list[str] = []

    class StubOverlays:
        """Overlay-flow stand-in recording each show_changelog call."""

        @staticmethod
        def show_changelog(lang: str = "en") -> None:
            """Record the language the command forwarded."""
            forwarded.append(lang)

    class StubEditor:
        """Editor stand-in exposing only the overlays collaborator."""

        overlays = StubOverlays()

    register_commands(registry, cast(Any, StubEditor()))
    assert "changelog" in registry.names()
    entry = registry.get("changelog")
    assert entry is not None
    assert "changelog" in entry.description
    entry.func("zh")
    assert forwarded == ["zh"]
