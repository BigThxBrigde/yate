"""Guards for the single ``:set`` option table (audit A8).

The table in :mod:`yate.config` is the one source of option knowledge:
``commands._set`` dispatches through it and the ``:set`` arg completer
registered in :mod:`yate.commands` derives its candidates from it.
These tests pin the table <-> dispatch and table <-> completion
contracts so a new option cannot drift apart between the three sides.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pytest

from yate.commands import SET_APPLY, SET_OPTION_INDEX, register_commands
from yate.config import SET_OPTION_SPECS, OptionParser, YateConfig, set_option_names
from yate.registries import CommandRegistry
from yate.session import EditorSession


def test_set_option_specs_cover_all_dispatched_options() -> None:
    """Every spec's canonical name has an apply entry, and vice versa."""
    spec_names = {spec.name for spec in SET_OPTION_SPECS}
    apply_names = set(SET_APPLY)
    assert spec_names == apply_names, (sorted(spec_names), sorted(apply_names))


def test_set_option_aliases_are_unique_across_specs() -> None:
    """A spelling (name or alias) must belong to exactly one option."""
    spellings = [
        spelling for spec in SET_OPTION_SPECS for spelling in (spec.name, *spec.aliases)
    ]
    assert len(spellings) == len(set(spellings)), sorted(spellings)
    assert set(SET_OPTION_INDEX) == set(spellings)


def test_terminal_height_parser_rejects_out_of_range() -> None:
    """``terminal_height`` shares the config loader's 3..40 range."""
    spec = next(spec for spec in SET_OPTION_SPECS if spec.name == "terminal_height")
    parse: OptionParser = spec.parse
    assert parse("41") is None
    assert parse("2") is None
    assert parse("abc") is None
    assert parse("12") == 12


def test_set_option_names_feed_cmdline_completions() -> None:
    """The ``:set`` completer candidates are exactly the table's spellings."""
    registry, _editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None
    completer = entry.arg_completer
    assert completer is not None
    assert completer("") == list(set_option_names())


def test_set_completer_static_candidate_comes_from_spec_domain() -> None:
    """The keymap value candidates come from the shared domain, not a copy."""
    registry, _editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None
    completer = entry.arg_completer
    assert completer is not None
    assert completer("keymap=") == ["keymap=vsc", "keymap=vim"]
    assert completer("keymap=vs") == ["keymap=vsc"]


def test_set_completer_preserves_distinct_bool_spellings() -> None:
    """readonly keeps true|false, show_hidden keeps on|off, others have none."""
    registry, _editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None
    completer = entry.arg_completer
    assert completer is not None
    assert completer("readonly=") == ["readonly=true", "readonly=false"]
    assert completer("show_hidden=") == ["show_hidden=on", "show_hidden=off"]
    assert completer("support_mouse=") == []
    assert completer("which_key_auto=") == []


def test_set_completer_returns_nothing_for_unknown_key() -> None:
    """An option with no static or dynamic candidates completes to nothing."""
    registry, _editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None
    completer = entry.arg_completer
    assert completer is not None
    assert completer("tab_width=") == []
    assert completer("nope=") == []


def test_set_dispatch_survives_a_missing_apply(
    monkeypatch: Any,
) -> None:
    """A forgotten apply entry degrades to a warning, not a KeyError (PR !61).

    Deletes one handler through the public dispatch surface: the command
    must report the internal error on the message line instead of crashing.
    """
    notes: list[tuple[str, str]] = []

    class _RecordingEditor:
        """Editor stand-in recording every message call."""

        def message(self, text: str, kind: str = "") -> None:
            """Record one message-line output."""
            notes.append((text, kind))

    registry = CommandRegistry()
    register_commands(registry, cast(Any, _RecordingEditor()))
    entry = registry.get("set")
    assert entry is not None

    monkeypatch.delitem(SET_APPLY, "keymap")
    entry.func("keymap=vsc")

    assert ("internal error: no handler for keymap", "warn") in notes


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("keymap=lua", "keymap must be one of ('vsc', 'vim')"),
        ("theme=", "theme must be a non-empty string"),
    ],
)
def test_set_invalid_value_reports_derived_message(line: str, expected: str) -> None:
    """The ``:set`` warning text is derived from the shared spec (m1).

    The command layer shows ``OptionSpec.invalid_message`` (the yaterc
    template minus its ``got`` tail) whenever ``parse`` rejects a value, so
    the enum and free-text options stay pinned against message drift just
    like the bool spellings covered by the round-trip tests below.
    """
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func(line)
    assert any(expected in text for text, _ in editor.notes)


def test_set_shell_empty_value_accepted_and_message_pinned() -> None:
    """``:set shell=`` accepts the empty spelling by design (m1).

    ``shell`` carries ``set_text_any``: ``parse`` returns the empty string,
    so its ``invalid_message`` is defensive on the ``:set`` surface (only
    the yaterc loader fires it, via ``native_strip``).  Pin both the
    accepted-empty behaviour and the derived text so neither side drifts
    silently.
    """
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("shell=")
    assert editor.config.shell == ""
    assert not any("shell must be a non-empty string" in text for text, _ in editor.notes)
    spec = next(s for s in SET_OPTION_SPECS if s.name == "shell")
    assert spec.invalid_message == "shell must be a non-empty string"


# --- support_mouse dispatch -------------------------------------------------


class _WhichKeyStub:
    """Stand-in which-key flow whose ``clear`` counts the hide calls."""

    def __init__(self) -> None:
        self.clears = 0

    def clear(self) -> None:
        """Record one panel hide (fired on which_key off)."""
        self.clears += 1


class _ConfigEditor:
    """Editor stand-in with a real config plus message recording."""

    def __init__(self) -> None:
        self.config = YateConfig()
        self.session = EditorSession(self.config)
        self.notes: list[tuple[str, str]] = []
        self.mouse_state_canceled = 0
        self.whichkey = _WhichKeyStub()
        self.refresh_calls = 0
        self.soft_wrap_calls: list[bool] = []

    def message(self, text: str, kind: str = "") -> None:
        """Record one message-line output."""
        self.notes.append((text, kind))

    def cancel_mouse_state(self) -> None:
        """Record a mid-drag state sweep (fired on support_mouse off)."""
        self.mouse_state_canceled += 1

    def refresh_ui(self) -> None:
        """Record one repaint (fired on every which_key apply)."""
        self.refresh_calls += 1

    def set_soft_wrap(self, enabled: bool) -> None:
        """Record one soft-wrap flip (fired on wrap apply).

        Mirrors the real editor duty: the flip owns the confirmation
        message, so the note is recorded here rather than by the apply
        mapping.
        """
        self.config.wrap = enabled
        self.soft_wrap_calls.append(enabled)
        self.notes.append((f"soft wrap {'on' if enabled else 'off'}", "ok"))


def _set_driver() -> tuple[CommandRegistry, _ConfigEditor]:
    """Register the built-in commands against a :class:`_ConfigEditor`."""
    editor = _ConfigEditor()
    registry = CommandRegistry()
    register_commands(registry, cast(Any, editor))
    return registry, editor


def test_set_support_mouse_on_off_roundtrip() -> None:
    """``:set support_mouse=off/on`` flips the config master switch."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("support_mouse=off")
    assert editor.config.support_mouse is False
    assert editor.mouse_state_canceled == 1
    entry.func("support_mouse=on")
    assert editor.config.support_mouse is True
    # the sweep only fires on disable: enabling drops no in-flight state
    assert editor.mouse_state_canceled == 1


def test_set_support_mouse_invalid_value_reports() -> None:
    """An unrecognised value warns on the message line, value unchanged."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("support_mouse=maybe")
    assert any(
        "support_mouse must be True or False" in text for text, _ in editor.notes
    )
    assert editor.config.support_mouse is True


# --- which_key dispatch -----------------------------------------------------


def test_set_which_key_on_off_roundtrip() -> None:
    """``:set which_key=off/on`` flips the config master switch."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("which_key=off")
    assert editor.config.which_key is False
    assert editor.whichkey.clears == 1
    assert editor.refresh_calls == 1

    entry.func("which_key=on")
    assert editor.config.which_key is True
    # only the disable path hides the panel; enabling repaints instead
    assert editor.whichkey.clears == 1
    assert editor.refresh_calls == 2


def test_set_which_key_invalid_value_reports() -> None:
    """An unrecognised value warns on the message line, value unchanged."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("which_key=maybe")
    assert any(
        "which_key must be True or False" in text for text, _ in editor.notes
    )
    assert editor.config.which_key is True
    assert editor.whichkey.clears == 0


# --- which_key_auto dispatch -------------------------------------------------


def test_set_which_key_auto_on_off_roundtrip() -> None:
    """``:set which_key_auto=off/on`` flips the auto gate, never clears."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("which_key_auto=off")
    assert editor.config.which_key_auto is False
    assert editor.refresh_calls == 1
    # the auto gate never wipes the panel (a pinned sheet must survive)
    assert editor.whichkey.clears == 0
    assert any("auto trigger off" in text for text, _ in editor.notes)

    entry.func("which_key_auto=on")
    assert editor.config.which_key_auto is True
    assert editor.refresh_calls == 2
    assert editor.whichkey.clears == 0


def test_set_which_key_auto_invalid_value_reports() -> None:
    """An unrecognised value warns on the message line, value unchanged."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("which_key_auto=maybe")
    assert any(
        "which_key_auto must be True or False" in text for text, _ in editor.notes
    )
    assert editor.config.which_key_auto is True
    assert editor.refresh_calls == 0
    assert editor.whichkey.clears == 0


# --- wrap dispatch ------------------------------------------------------------


def test_set_wrap_on_off_roundtrip() -> None:
    """``:set wrap=on/off`` flips the soft-wrap switch via the editor."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("wrap=on")
    assert editor.config.wrap is True
    assert editor.soft_wrap_calls == [True]
    assert any("soft wrap on" in text for text, _ in editor.notes)

    entry.func("wrap=off")
    assert editor.config.wrap is False
    assert editor.soft_wrap_calls == [True, False]


def test_set_wrap_invalid_value_reports() -> None:
    """An unrecognised value warns on the message line, value unchanged."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("wrap=maybe")
    assert any("wrap must be True or False" in text for text, _ in editor.notes)
    assert editor.config.wrap is False
    assert editor.soft_wrap_calls == []


# --- session_persist / mru_size dispatch -------------------------------------


def test_set_mru_size_trims_recent_immediately(tmp_path: Path) -> None:
    """``:set mru_size=`` lowers the cap and trims the MRU list at once."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None
    for index in range(5):
        editor.session.recent.record(
            tmp_path / f"f{index}.py", cap=editor.config.mru_size
        )
    assert len(editor.session.recent.items()) == 5

    entry.func("mru_size=2")
    assert editor.config.mru_size == 2
    # Newest first: f4 was recorded last, so it survives the trim with f3.
    assert editor.session.recent.items() == (
        (tmp_path / "f4.py").resolve(),
        (tmp_path / "f3.py").resolve(),
    )
    assert any("mru size: 2" in text for text, _ in editor.notes)


def test_set_mru_size_zero_clears_recent(tmp_path: Path) -> None:
    """``:set mru_size=0`` clears the in-memory MRU immediately."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None
    editor.session.recent.record(tmp_path / "f0.py", cap=editor.config.mru_size)
    assert editor.session.recent.items() != ()

    entry.func("mru_size=0")
    assert editor.config.mru_size == 0
    assert editor.session.recent.items() == ()


def test_set_mru_size_rejects_out_of_domain() -> None:
    """``mru_size`` outside 0..500 warns with the domain, value unchanged."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("mru_size=999")
    assert any("between 0 and 500" in text for text, _ in editor.notes)
    assert editor.config.mru_size == 100


def test_set_session_persist_off_and_on() -> None:
    """``:set session_persist=`` flips the persistence master switch."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("session_persist=off")
    assert editor.config.session_persist is False
    assert any("session persistence off" in text for text, _ in editor.notes)

    entry.func("session_persist=on")
    assert editor.config.session_persist is True
    assert any("session persistence on" in text for text, _ in editor.notes)


def test_set_session_persist_invalid_value_warns() -> None:
    """An unrecognised value warns on the message line, value unchanged."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("session_persist=maybe")
    assert any("session_persist must be True or False" in text for text, _ in editor.notes)
    assert editor.config.session_persist is True


def test_set_session_restore_off_and_on() -> None:
    """``:set session_restore=`` flips the startup-restore opt-in."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("session_restore=on")
    assert editor.config.session_restore is True
    assert any("startup session restore on" in text for text, _ in editor.notes)

    entry.func("session_restore=off")
    assert editor.config.session_restore is False
    assert any("startup session restore off" in text for text, _ in editor.notes)


def test_set_usage_lists_new_options() -> None:
    """The bare ``:set`` usage line includes the two session options."""
    registry, editor = _set_driver()
    entry = registry.get("set")
    assert entry is not None

    entry.func("")
    usage = " ".join(text for text, _ in editor.notes)
    assert "session_persist=on|off" in usage
    assert "mru_size=100" in usage
