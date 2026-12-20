"""Tests for yate.editor_compose (assembly factories)."""

from __future__ import annotations

import ast
from pathlib import Path


def test_editor_compose_has_no_self_app() -> None:
    """editor_compose.py must not hold self.app (architecture guard).

    The module is top-level yate/; test_flow_modules_hold_no_app_handle
    scans such files. Functions take ed: Editor and never touch self.app.
    """
    src = Path("yate/editor_compose.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if (
                isinstance(node.value, ast.Name)
                and node.value.id == "self"
                and node.attr == "app"
            ):
                raise AssertionError(
                    "editor_compose.py must not contain self.app"
                )


def test_editor_compose_exports_assembly_functions() -> None:
    """The module defines exactly the assembly factories plus the entry.

    plan-g (audit IL3XKW M1): ``compose_editor`` is the single entry, the
    nine original factories stay, and ``_build_pane_stack`` delegates to
    three named sub-factories.
    """
    src = Path("yate/editor_compose.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    funcs = {
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }
    expected = {
        "_build_models",
        "_build_widgets",
        "_open_startup_target",
        "_build_pane_tree",
        "_build_pane_flows",
        "_build_shell_flows_and_late_bindings",
        "_build_pane_stack",
        "_build_key_ui",
        "_build_macro_flows",
        "_build_git_flows",
        "_build_file_watch_flows",
        "_build_session_flows",
        "compose_editor",
    }
    assert funcs == expected, f"expected {expected}, got {funcs}"


def test_editor_composes_via_single_entry() -> None:
    """editor.py imports only ``compose_editor`` (assembly is not inlined).

    plan-g (audit IL3XKW M1): the eight factory calls collapsed into the
    single compose entry; the order lives in ``ASSEMBLY_STEPS`` instead.
    """
    src = Path("yate/editor.py").read_text(encoding="utf-8")
    assert "from yate.editor_compose import compose_editor" in src
    assert "compose_editor(self, keymap, target)" in src
    for name in [
        "_build_models",
        "_build_widgets",
        "_open_startup_target",
        "_build_pane_stack",
        "_build_key_ui",
        "_build_macro_flows",
        "_build_git_flows",
        "_build_file_watch_flows",
        "_build_session_flows",
    ]:
        assert name not in src, f"stale factory reference: {name}"


def test_editor_compose_no_actions_no_commands_import() -> None:
    """editor_compose.py must not import actions/commands (R5 direction).

    The factories assemble widgets and flows; they never reference the
    built-in tables. R5 forbids editor -> actions/commands; the compose
    module is conceptually part of editor, so the same direction applies.
    """
    src = Path("yate/editor_compose.py").read_text(encoding="utf-8")
    assert "from yate.actions" not in src
    assert "from yate.commands" not in src
    assert "import yate.actions" not in src
    assert "import yate.commands" not in src
