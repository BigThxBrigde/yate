"""Keymap drift guards and shared key-table invariants."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import tests.architecture._support as support
from tests.architecture._support import (
    YATE,
    assert_shared_key_bindings,
)


def test_hover_key_is_shared_and_identical() -> None:
    """The hover key is named once (keymaps/keys.py) in both keymaps (AC2)."""
    from yate.keymaps.keys import HOVER_DOC_KEY

    assert_shared_key_bindings(
        required={"vsc.py": frozenset({"HOVER_DOC_KEY"}),
                  "vim.py": frozenset({"HOVER_DOC_KEY"})},
        forbidden=frozenset({"<f7>"}),
        runtime=(("vsc", HOVER_DOC_KEY, "show_hover_docs"),
                 ("vim", HOVER_DOC_KEY, "show_hover_docs")),
    )


def test_lsp_navigation_keys_are_shared_and_identical() -> None:
    """LSP navigation keys are named once (keymaps/keys.py) in both keymaps."""
    from yate.keymaps.keys import (
        FIND_REFS_KEY, FIND_REFS_VSC_KEY, GOTO_DEF_KEY, GOTO_DEF_VSC_KEY,
        HOVER_DOC_KEY, HOVER_POPUP_KEY,
    )

    assert_shared_key_bindings(
        required={
            "vsc.py": frozenset({"GOTO_DEF_VSC_KEY", "FIND_REFS_VSC_KEY", "HOVER_POPUP_KEY"}),
            "vim.py": frozenset({"GOTO_DEF_KEY", "FIND_REFS_KEY", "HOVER_POPUP_KEY"}),
        },
        forbidden=frozenset({"gd", "gr", "<alt-g>", "<alt-r>", "<shift-k>"}),
        runtime=(
            ("vsc", GOTO_DEF_VSC_KEY, "goto_definition"),
            ("vsc", FIND_REFS_VSC_KEY, "find_references"),
            ("vsc", HOVER_POPUP_KEY, "show_hover_docs"),
            ("vim", GOTO_DEF_KEY, "goto_definition"),
            ("vim", FIND_REFS_KEY, "find_references"),
            ("vim", HOVER_POPUP_KEY, "show_hover_docs"),
            # Dual-row coexistence: the retained ``<f7>`` and the vim-style
            # ``K`` each resolve to ``show_hover_docs`` in both tables.
            ("vsc", HOVER_DOC_KEY, "show_hover_docs"),
            ("vsc", HOVER_POPUP_KEY, "show_hover_docs"),
            ("vim", HOVER_DOC_KEY, "show_hover_docs"),
            ("vim", HOVER_POPUP_KEY, "show_hover_docs"),
        ),
    )


def test_quickfix_keys_are_shared_and_identical() -> None:
    """Quickfix keys are named once (keymaps/keys.py) in both keymaps."""
    from yate.keymaps.keys import (
        QUICKFIX_NEXT_KEY, QUICKFIX_PANEL_KEY, QUICKFIX_PREV_KEY,
    )

    shared = frozenset({"QUICKFIX_NEXT_KEY", "QUICKFIX_PREV_KEY", "QUICKFIX_PANEL_KEY"})
    assert_shared_key_bindings(
        required={"vsc.py": shared, "vim.py": shared},
        forbidden=frozenset({"<alt-j>", "<alt-k>", "<alt-q>"}),
        runtime=(
            ("vsc", QUICKFIX_NEXT_KEY, "quickfix_next"),
            ("vsc", QUICKFIX_PREV_KEY, "quickfix_prev"),
            ("vsc", QUICKFIX_PANEL_KEY, "quickfix_open"),
            ("vim", QUICKFIX_NEXT_KEY, "quickfix_next"),
            ("vim", QUICKFIX_PREV_KEY, "quickfix_prev"),
            ("vim", QUICKFIX_PANEL_KEY, "quickfix_open"),
        ),
    )


def test_macro_keys_are_shared_and_identical() -> None:
    """The three macro keys come from shared L0 constants in both keymaps (AC3)."""
    from yate.keymaps.keys import (
        MACRO_PLAY_KEY, MACRO_RECORD_KEY, MACRO_REPLAY_LAST_KEY,
    )

    shared = frozenset({"MACRO_RECORD_KEY", "MACRO_PLAY_KEY", "MACRO_REPLAY_LAST_KEY"})
    assert_shared_key_bindings(
        required={"vsc.py": shared, "vim.py": shared},
        forbidden=frozenset({"<f10>", "<f11>", "<f12>", "<f7>"}),
        runtime=(
            ("vsc", MACRO_RECORD_KEY, "macro_record"),
            ("vsc", MACRO_PLAY_KEY, "macro_play"),
            ("vsc", MACRO_REPLAY_LAST_KEY, "macro_replay_last"),
            ("vim", MACRO_RECORD_KEY, "macro_record"),
            ("vim", MACRO_PLAY_KEY, "macro_play"),
            ("vim", MACRO_REPLAY_LAST_KEY, "macro_replay_last"),
        ),
    )


def test_soft_wrap_key_is_shared_and_identical() -> None:
    """The soft-wrap key is named once (keymaps/keys.py) in both keymaps."""
    from yate.keymaps.keys import SOFT_WRAP_KEY

    assert_shared_key_bindings(
        required={"vsc.py": frozenset({"SOFT_WRAP_KEY"}),
                  "vim.py": frozenset({"SOFT_WRAP_KEY"})},
        forbidden=frozenset({"<alt-z>", "\x1bz"}),
        runtime=(("vsc", SOFT_WRAP_KEY, "toggle_soft_wrap"),
                 ("vim", SOFT_WRAP_KEY, "toggle_soft_wrap")),
    )


def test_jumplist_keys_are_shared_and_identical() -> None:
    """The jump-list / marks keys come from shared L0 constants (AC4)."""
    from yate.keymaps.keys import (
        JUMPLIST_BACK_KEY, JUMPLIST_FORWARD_KEY, MARKS_OVERLAY_KEY,
    )

    shared = frozenset({"JUMPLIST_BACK_KEY", "JUMPLIST_FORWARD_KEY", "MARKS_OVERLAY_KEY"})
    assert_shared_key_bindings(
        required={"vsc.py": shared, "vim.py": shared},
        forbidden=frozenset({"<alt-left>", "<alt-right>", "<alt-m>",
                             "\x1b[1;3D", "\x1b[1;3C", "\x1bm"}),
        runtime=(
            ("vsc", JUMPLIST_BACK_KEY, "jump_back"),
            ("vsc", JUMPLIST_FORWARD_KEY, "jump_forward"),
            ("vsc", MARKS_OVERLAY_KEY, "marks_overlay"),
            ("vim", JUMPLIST_BACK_KEY, "jump_back"),
            ("vim", JUMPLIST_FORWARD_KEY, "jump_forward"),
            ("vim", MARKS_OVERLAY_KEY, "marks_overlay"),
        ),
        labels=(
            ("vsc", JUMPLIST_BACK_KEY, "<alt-left>"),
            ("vsc", JUMPLIST_FORWARD_KEY, "<alt-right>"),
            ("vsc", MARKS_OVERLAY_KEY, "<alt-m>"),
            ("vim", JUMPLIST_BACK_KEY, "<alt-left>"),
            ("vim", JUMPLIST_FORWARD_KEY, "<alt-right>"),
            ("vim", MARKS_OVERLAY_KEY, "<alt-m>"),
        ),
        keys_owned=shared,
    )


def test_toggle_comment_keys_are_shared_and_identical() -> None:
    """Ctrl+/ and ctrl+shift+/ each have one L0 source in both keymaps."""
    from yate.keymaps.keys import TOGGLE_COMMENT_KEY, TOGGLE_KEYMAP_KEY

    shared = frozenset({"TOGGLE_COMMENT_KEY", "TOGGLE_KEYMAP_KEY"})
    assert_shared_key_bindings(
        required={"vsc.py": shared, "vim.py": shared},
        forbidden=frozenset({"\x1f", "<ctrl-/>", "ctrl+shift+/", "ctrl+shift+slash"}),
        runtime=(
            ("vsc", TOGGLE_COMMENT_KEY, "toggle_comment"),
            ("vsc", TOGGLE_KEYMAP_KEY, "toggle_keymap"),
            ("vim", TOGGLE_COMMENT_KEY, "toggle_comment"),
            ("vim", TOGGLE_KEYMAP_KEY, "toggle_keymap"),
        ),
        keys_owned=shared,
    )


def test_keyguard_helper_discriminates_one_sided_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The shared skeleton still catches every drift class (M2 negative drill).

    Stub ``keymaps/`` trees replace the module-level ``YATE`` root (the
    fixture restores it afterwards): a one-sided forbidden literal, a
    missing shared constant, and a runtime table bound to the wrong action
    must each fail the helper; the compliant stub must pass.  This pins the
    converged skeleton's discrimination power (audit IL3XKW M2).
    """
    keymaps_dir = tmp_path / "keymaps"
    keymaps_dir.mkdir()
    (keymaps_dir / "keys.py").write_text(
        '"""Stub key constants."""\n\nFOO_KEY: str = "<f9>"\n', encoding="utf-8"
    )
    monkeypatch.setattr(support, "YATE", tmp_path)

    def stub(which: str, *, refs_const: bool, literal: bool, action: str) -> None:
        row = (
            f'KeyBinding(parse_key(FOO_KEY), "{action}", "", "general")'
            if refs_const
            else f'KeyBinding(FOO_RAW, "{action}", "", "general")'
        )
        decoy = ', KeyBinding("<f9>", "decoy", "", "general")' if literal else ""
        (keymaps_dir / f"{which}.py").write_text(
            '"""Stub keymap."""\n'
            "from yate.keymaps.base import KeyBinding, Keymap, parse_key\n"
            "\n"
            'FOO_KEY: str = "<f9>"\n'
            'FOO_RAW: str = "\\x1b[20~"\n'
            "\n"
            f"class {which.capitalize()}Keymap(Keymap):\n"
            "    def build_bindings(self):\n"
            f"        return [{row}{decoy}]\n",
            encoding="utf-8",
        )

    def check() -> None:
        assert_shared_key_bindings(
            required={"vsc.py": frozenset({"FOO_KEY"}), "vim.py": frozenset({"FOO_KEY"})},
            forbidden=frozenset({"<f9>"}),
            runtime=(("vsc", "<f9>", "foo_action"), ("vim", "<f9>", "foo_action")),
            keys_owned=frozenset({"FOO_KEY"}),
        )

    # One-sided literal: vsc spells the raw spec, the forbidden leg must bite.
    stub("vsc", refs_const=True, literal=True, action="foo_action")
    stub("vim", refs_const=True, literal=False, action="foo_action")
    with pytest.raises(AssertionError):
        check()

    # Missing shared constant: vim binds its own raw row, the required leg bites.
    stub("vsc", refs_const=True, literal=False, action="foo_action")
    stub("vim", refs_const=False, literal=False, action="foo_action")
    with pytest.raises(AssertionError):
        check()

    # Runtime drift: both AST legs pass, the table answers with a wrong action.
    stub("vim", refs_const=True, literal=False, action="wrong_action")
    with pytest.raises(AssertionError):
        check()

    # Compliant stub: constants referenced, no literals, lookup hits the action.
    stub("vim", refs_const=True, literal=False, action="foo_action")
    check()


def test_macro_take_pending_count_is_defined_on_both_keymaps_and_vsc_is_one() -> None:
    """``take_pending_count`` lives on the base and vim keymaps, not vsc.

    AST part: the ``Keymap`` and ``VimKeymap`` class bodies both define the
    method, while ``VscKeymap`` inherits the base default and defines none.
    Runtime part: the base and vsc answers are both ``1``, and the vim
    override returns an ``int`` (its default of ``1`` on a fresh keymap).
    """
    from yate.keymaps.base import Keymap
    from yate.keymaps.vim import VimKeymap
    from yate.keymaps.vsc import VscKeymap

    def method_names(path: str, class_name: str) -> set[str]:
        tree = ast.parse((YATE / "keymaps" / path).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == class_name:
                return {
                    item.name for item in node.body
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                }
        raise AssertionError(f"class {class_name} not found in {path}")

    assert "take_pending_count" in method_names("base.py", "Keymap")
    assert "take_pending_count" in method_names("vim.py", "VimKeymap")
    assert "take_pending_count" not in method_names("vsc.py", "VscKeymap")

    assert Keymap().take_pending_count() == 1
    assert VscKeymap().take_pending_count() == 1
    assert isinstance(VimKeymap().take_pending_count(), int)


def test_option_definitions_have_single_source() -> None:
    """Legal ranges and candidate sets are declared only in OPTION_SPECS.

    The yaterc loader and the ``:set`` completer must read their values
    from the shared table: a reintroduced literal range in the loader or
    a hard-coded enum candidate in the completer fails here.
    """
    config_src = (YATE / "config.py").read_text(encoding="utf-8")
    assert "OPTION_SPECS: tuple[OptionSpec, ...]" in config_src
    assert "domain=(3, 40)" in config_src
    assert "VALID_KEYMAPS" in config_src

    loader_src = (YATE / "yaterc_options.py").read_text(encoding="utf-8")
    start = loader_src.index("def _extract_options(")
    end = loader_src.index("\n\ndef _", start + 1)
    body = loader_src[start:end]
    assert "OPTION_SPECS" in body
    assert "spec.dedicated" in body
    assert "3 <= terminal_height" not in body
    assert "isinstance(tab_width" not in body
    assert "must be an integer between" not in body

    commands_src = (YATE / "commands.py").read_text(encoding="utf-8")
    start = commands_src.index("def _make_set_completer(")
    end = commands_src.index("\n\ndef _", start + 1)
    body = commands_src[start:end]
    assert "set_option_value_candidates" in body
    assert "(\"vsc\", \"vim\")" not in body
    assert "_FILETYPE_KEYS" not in commands_src
    assert 'invalid_message="' not in config_src
