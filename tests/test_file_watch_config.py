"""Guards for the yaterc file-watch options: ``file_watch`` /
``file_watch_interval``.

Both options live in the shared :data:`yate.config.OPTION_SPECS` table
(guard #42 single source), so the yaterc loader, ``:set`` and the derived
views all read one definition.  These tests pin the defaults, the table
rows, the native/``:set`` validation behavior and one end-to-end yaterc
load (a ``file_watch = False`` rc file resolves to a ``False`` config).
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

_FILE_WATCH_NAMES: frozenset[str] = frozenset(
    {"file_watch", "file_watch_interval"}
)


def _spec(name: str) -> OptionSpec:
    """Return the OPTION_SPECS row for *name* (must exist)."""
    return next(spec for spec in OPTION_SPECS if spec.name == name)


def test_file_watch_defaults_enabled_with_two_second_interval() -> None:
    """The file watcher is on by default with a 2-second poll interval."""
    config = YateConfig()
    assert config.file_watch is True
    assert config.file_watch_interval == 2


def test_option_specs_contain_file_watch_rows() -> None:
    """Both file-watch rows are declared rc-visible and ``:set``-table."""
    names = {spec.name for spec in OPTION_SPECS}
    assert _FILE_WATCH_NAMES <= names
    for name in _FILE_WATCH_NAMES:
        spec = _spec(name)
        assert spec.rc_visible is True
        assert spec.settable is True


def test_file_watch_interval_native_rejects_out_of_range() -> None:
    """yaterc-native ints outside 1..300 are rejected; the bounds pass."""
    spec = _spec("file_watch_interval")
    assert spec.validate_native(0) is None
    assert spec.validate_native(301) is None
    assert spec.validate_native(1) == 1
    assert spec.validate_native(300) == 300
    assert spec.validate_native(True) is None


def test_file_watch_interval_set_text_parses_int() -> None:
    """``:set`` text parses in-range ints and rejects the rest."""
    spec = _spec("file_watch_interval")
    assert spec.parse_set_text("5") == 5
    assert spec.parse_set_text("abc") is None
    assert spec.parse_set_text("0") is None


def test_file_watch_set_text_accepts_bool_spellings() -> None:
    """``:set file_watch`` keeps the shared on/off spelling rule."""
    spec = _spec("file_watch")
    assert spec.parse_set_text("on") is True
    assert spec.parse_set_text("off") is False
    assert spec.parse_set_text("yes") is True
    assert spec.parse_set_text("0") is False
    assert spec.parse_set_text("maybe") is None


def test_known_options_include_file_watch_rows() -> None:
    """The yaterc loader recognizes both file-watch option names."""
    assert "file_watch" in KNOWN_OPTIONS
    assert "file_watch_interval" in KNOWN_OPTIONS


def test_set_option_specs_expose_file_watch_summaries() -> None:
    """Both file-watch rows appear in the ``:set`` view with usage summaries."""
    summaries = {spec.name: spec.summary for spec in SET_OPTION_SPECS}
    assert _FILE_WATCH_NAMES <= set(summaries)
    assert summaries["file_watch"] == "file_watch=on|off"
    assert summaries["file_watch_interval"] == "file_watch_interval=2"


def test_yaterc_loads_file_watch_options_end_to_end(tmp_path: Path) -> None:
    """A rc file declaring both file-watch options resolves to its values."""
    rc = tmp_path / "yaterc"
    rc.write_text(
        "file_watch = False\nfile_watch_interval = 5\n", encoding="utf-8"
    )

    config = yaterc.load_config([rc])

    assert config.file_watch is False
    assert config.file_watch_interval == 5
    assert config.errors == []


def test_yaterc_invalid_file_watch_interval_keeps_default_with_error(
    tmp_path: Path,
) -> None:
    """An out-of-range native value keeps the default and records an error."""
    rc = tmp_path / "yaterc"
    rc.write_text("file_watch_interval = 0\n", encoding="utf-8")

    config = yaterc.load_config([rc])

    assert config.file_watch_interval == 2
    assert config.errors
