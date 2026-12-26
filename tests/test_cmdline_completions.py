"""Tab-completion candidates for the bottom prompt line.

Covers the ``cmdline_completions`` dispatch, the metadata-driven argument
completion (``arg_completer`` registered by the built-in command table)
and the filesystem matching behind the path modes -- all through the
public entry point.
"""

# tests legitimately poke at command-table privates:
# pyright: reportPrivateUsage=false

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pytest

from yate.cmdline_completions import cmdline_completions
from yate.commands import (
    _filetype_completer,
    _make_path_completer,
    _make_set_completer,
    _make_theme_completer,
    _manual_completer,
)
from yate.editor_components import theme
from yate.registries import CommandRegistry
from yate.services.workspace import Workspace


class _EditorStub:
    """Minimal editor surface the built-in completers close over."""

    def __init__(self, workspace: Workspace) -> None:
        self.workspace = workspace

    def theme_names(self) -> list[str]:
        """Same data the L3 semantic method returns."""
        return list(theme.available())


def _inert(_args: str) -> None:
    """No-op command handler for registry fixtures."""


def _commands(workspace: Workspace) -> CommandRegistry:
    registry = CommandRegistry()
    editor = cast(Any, _EditorStub(workspace))
    registry.register("write", _inert, "test command")
    registry.register("wipe", _inert, "test command")
    registry.register("quit", _inert, "test command")
    registry.register("set", _inert, "test command",
                      arg_completer=_make_set_completer(editor))
    registry.register("e", _inert, "test command",
                      arg_completer=_make_path_completer(editor))
    registry.register("theme", _inert, "test command",
                      arg_completer=_make_theme_completer(editor))
    registry.register("filetype", _inert, "test command",
                      arg_completer=_filetype_completer)
    registry.register("manual", _inert, "test command",
                      arg_completer=_manual_completer)
    return registry


def _prompt(text: str, mode: str = "command", root: Path | None = None) -> list[str]:
    workspace = Workspace()
    if root is not None:
        workspace.set_root(root)
    return cmdline_completions(
        text,
        mode,
        commands=_commands(workspace),
        workspace=workspace,
    )


# --- dispatch ---------------------------------------------------------------


def test_command_mode_lists_names_with_the_prefix() -> None:
    """A bare prefix completes against the registered command names."""
    assert _prompt("w") == ["wipe", "write"]


def test_unknown_prompt_mode_offers_nothing() -> None:
    """Modes without a completion source return an empty list."""
    assert _prompt("w", mode="find") == []


# --- path modes -------------------------------------------------------------


def test_path_mode_lists_entries_under_the_workspace_root(tmp_path: Path) -> None:
    """Relative prefixes resolve against the workspace root."""
    (tmp_path / "alpha.txt").write_text("x", encoding="utf-8")
    (tmp_path / "beta").mkdir()
    assert _prompt("al", mode="open", root=tmp_path) == ["alpha.txt"]
    assert _prompt("be", mode="save", root=tmp_path) == ["beta/"]


def test_path_mode_excludes_the_exact_name(tmp_path: Path) -> None:
    """A name that already matches the prefix exactly is not offered."""
    (tmp_path / "alpha.txt").write_text("x", encoding="utf-8")
    assert _prompt("alpha.txt", mode="open", root=tmp_path) == []


def test_path_mode_returns_nothing_for_a_missing_directory(tmp_path: Path) -> None:
    """A prefix whose parent does not exist yields no candidates."""
    assert _prompt("nope/deep", mode="open", root=tmp_path) == []


def test_path_mode_returns_nothing_when_the_parent_is_a_file(tmp_path: Path) -> None:
    """A prefix that walks *through* a file yields no candidates."""
    (tmp_path / "file.txt").write_text("x", encoding="utf-8")
    assert _prompt("file.txt/inner", mode="open", root=tmp_path) == []


def test_path_mode_expands_the_home_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``~`` is expanded before matching entries."""
    home = tmp_path / "home"
    (home / "notes").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    assert _prompt("~/no", mode="open") == ["~/notes/"]


# --- command arguments (registry metadata) ----------------------------------


def test_command_completions_uses_registered_arg_completer() -> None:
    """Argument candidates come from the command's registered completer."""
    registry = CommandRegistry()
    registry.register("demo", lambda _args: None, "test command",
                      arg_completer=lambda prefix: [prefix + "v"])
    workspace = Workspace()
    assert cmdline_completions(
        "demo pre", "command", commands=registry,
        workspace=workspace,
    ) == ["demo prev"]


def test_command_completions_returns_empty_when_no_arg_completer() -> None:
    """A registered command without a completer offers no arguments."""
    registry = CommandRegistry()
    registry.register("plain", lambda _args: None, "test command")
    workspace = Workspace()
    assert cmdline_completions(
        "plain foo", "command", commands=registry,
        workspace=workspace,
    ) == []


def test_path_command_appends_candidates(tmp_path: Path) -> None:
    """``:e`` keeps the command name in front of every candidate."""
    (tmp_path / "notes.md").write_text("x", encoding="utf-8")
    assert _prompt("e no", root=tmp_path) == ["e notes.md"]


def test_set_option_completion_lists_matching_keys() -> None:
    """``:set`` without a value completes the option names."""
    assert _prompt("set the") == ["set theme"]
    assert "set keymap" in _prompt("set k")


def test_set_option_completion_excludes_an_exact_option() -> None:
    """An option that already matches exactly is not offered again."""
    assert _prompt("set shell") == []


def test_set_keymap_values() -> None:
    """``keymap`` offers the two built-in maps."""
    assert _prompt("set keymap=") == ["set keymap=vsc", "set keymap=vim"]


def test_set_theme_values_come_from_the_registry() -> None:
    """``theme`` offers the registered theme names."""
    assert "set theme=latte" in _prompt("set theme=l")
    assert "set theme=mocha" not in _prompt("set theme=l")


def test_set_filetype_values_include_auto() -> None:
    """``filetype`` completes from the syntax registry, prefixed by auto."""
    assert "set filetype=auto" in _prompt("set filetype=")
    assert "set filetype=python" in _prompt("set filetype=py")


def test_set_fileformat_values_come_from_the_spec_domain() -> None:
    """``fileformat`` offers CRLF and LF from OPTION_SPECS."""
    assert _prompt("set fileformat=") == [
        "set fileformat=CRLF", "set fileformat=LF",
    ]
    assert _prompt("set fileformat=C") == ["set fileformat=CRLF"]


def test_set_fileencoding_values_come_from_the_spec_domain() -> None:
    """``fileencoding`` offers the six supported codecs from OPTION_SPECS."""
    assert _prompt("set fileencoding=") == [
        "set fileencoding=utf-8",
        "set fileencoding=utf-8-sig",
        "set fileencoding=utf-16-le",
        "set fileencoding=utf-16-be",
        "set fileencoding=gbk",
        "set fileencoding=gb18030",
    ]
    assert _prompt("set fileencoding=gb") == [
        "set fileencoding=gbk", "set fileencoding=gb18030",
    ]


def test_set_show_hidden_values() -> None:
    """``show_hidden`` offers on / off."""
    assert _prompt("set show_hidden=") == ["set show_hidden=on", "set show_hidden=off"]


def test_set_readonly_values() -> None:
    """``readonly`` offers true / false."""
    assert _prompt("set readonly=") == [
        "set readonly=true",
        "set readonly=false",
    ]


def test_set_unknown_key_offers_nothing() -> None:
    """An option without a value source offers no candidates."""
    assert _prompt("set nope=") == []


def test_filetype_command_values() -> None:
    """``:filetype`` completes filetypes without the ``key=`` form."""
    assert "filetype python" in _prompt("filetype py")


def test_theme_command_values() -> None:
    """``:theme`` completes the registered theme names."""
    assert "theme latte" in _prompt("theme l")
    assert "theme mocha" not in _prompt("theme l")


def test_manual_command_values() -> None:
    """``:manual`` offers the shipped languages."""
    assert _prompt("manual ") == ["manual en", "manual zh"]


def test_unknown_command_with_arguments_offers_nothing() -> None:
    """A command with no argument completion returns an empty list."""
    assert _prompt("write foo") == []
