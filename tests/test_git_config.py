"""Guards for the yaterc git options: ``git_enable`` / ``git_poll_interval``.

Both options live in the shared :data:`yate.config.OPTION_SPECS` table
(guard #42 single source), so the yaterc loader, ``:set`` and the derived
views all read one definition.  These tests pin the defaults, the table
rows, the native/``:set`` validation behavior and one end-to-end yaterc
load (a ``git_enable = False`` rc file resolves to a ``False`` config).
"""

from __future__ import annotations

from pathlib import Path

from yate import yaterc
from yate.config import (
    KNOWN_OPTIONS,
    OPTION_SPECS,
    SET_OPTION_SPECS,
    OptionSpec,
    YateConfig,
)

_GIT_NAMES: frozenset[str] = frozenset({"git_enable", "git_poll_interval"})


def _spec(name: str) -> OptionSpec:
    """Return the OPTION_SPECS row for *name* (must exist)."""
    return next(spec for spec in OPTION_SPECS if spec.name == name)


def test_git_enable_defaults_true() -> None:
    """Git integration is on by default with a 3-second poll interval."""
    config = YateConfig()
    assert config.git_enable is True
    assert config.git_poll_interval == 3


def test_option_specs_contain_git_rows() -> None:
    """Both git rows are declared rc-visible and ``:set``-table."""
    names = {spec.name for spec in OPTION_SPECS}
    assert _GIT_NAMES <= names
    for name in _GIT_NAMES:
        spec = _spec(name)
        assert spec.rc_visible is True
        assert spec.settable is True


def test_git_poll_interval_native_rejects_out_of_range() -> None:
    """yaterc-native ints outside 1..300 are rejected; the bounds pass."""
    spec = _spec("git_poll_interval")
    assert spec.validate_native(0) is None
    assert spec.validate_native(301) is None
    assert spec.validate_native(1) == 1
    assert spec.validate_native(300) == 300


def test_git_poll_interval_set_text_parses_int() -> None:
    """``:set`` text parses in-range ints and rejects the rest."""
    spec = _spec("git_poll_interval")
    assert spec.parse_set_text("5") == 5
    assert spec.parse_set_text("abc") is None


def test_git_enable_set_text_accepts_bool_spellings() -> None:
    """``:set git_enable`` keeps the shared on/off spelling rule."""
    spec = _spec("git_enable")
    assert spec.parse_set_text("on") is True
    assert spec.parse_set_text("off") is False
    assert spec.parse_set_text("maybe") is None


def test_known_options_include_git_rows() -> None:
    """The yaterc loader recognizes both git option names."""
    assert "git_enable" in KNOWN_OPTIONS
    assert "git_poll_interval" in KNOWN_OPTIONS


def test_set_option_specs_expose_git_summaries() -> None:
    """Both git rows appear in the ``:set`` view with a usage summary."""
    summaries = {spec.name: spec.summary for spec in SET_OPTION_SPECS}
    assert _GIT_NAMES <= set(summaries)
    assert summaries["git_enable"]
    assert summaries["git_poll_interval"]


def test_yaterc_git_enable_false_loads(tmp_path: Path) -> None:
    """A rc file declaring ``git_enable = False`` resolves to False, clean."""
    rc = tmp_path / "yaterc"
    rc.write_text("git_enable = False\n", encoding="utf-8")

    config = yaterc.load_config([rc])

    assert config.git_enable is False
    assert config.errors == []
