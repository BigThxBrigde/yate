"""Unit tests for yate.yaterc_options: yaterc option extraction/validation.

The ``_extract_*`` helpers pull recognized option variables out of an
exec'd yaterc namespace (a plain dict here stands in for the exec'd rc
globals) and fold them into a :class:`YateConfig`; malformed values are
appended to ``config.errors`` and that option keeps its default while the
rest still apply.  ``rc_dir`` is ``tmp_path`` and the autouse
``isolated_home`` fixture keeps ``~`` expansion away from the real user
home.
"""

# _-prefixed names are the module's __all__ surface (wave-a private-registry
# precedent, same as tests/app/test_diagnostics.py).
# pyright: reportPrivateUsage=false

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from yate.config import LanguageServerSpec, YateConfig
from yate.yaterc_options import (
    _extract_disabled_extensions,
    _extract_file_preview,
    _extract_language_servers,
    _extract_options,
    _extract_path_list,
    _extract_screen_saver,
    _parse_journey_fraction,
)


def test_bad_fraction_denominator_keeps_later_extractors_running(
    tmp_path: Path,
) -> None:
    """A doubled sign must report a friendly error, not abort rc loading."""
    from yate import yaterc

    rc = tmp_path / "yaterc"
    rc.write_text(
        'screen_saver = {"dist_lower_bound": "1/--5"}\n'
        'file_preview = {"enable": False}\n'
        'large_file = {"threshold": 2097152}\n',
        encoding="utf-8",
    )
    cfg = yaterc.load_config([rc])
    assert cfg.errors and "screen_saver" in cfg.errors[0]
    assert cfg.file_preview.enable is False
    assert cfg.large_file.threshold == 2097152


@pytest.fixture()
def config() -> YateConfig:
    """A fresh default config per test (errors accumulate on it)."""
    return YateConfig()


# --- path-list options (extensions / theme_dirs) -----------------------------


def test_extract_path_list_resolves_relative_entries_against_rc_dir(
    config: YateConfig, tmp_path: Path,
) -> None:
    """Relative entries resolve against *rc_dir*, not the process cwd."""
    script = tmp_path / "ext" / "a.py"
    script.parent.mkdir()
    script.write_text("# extension stub\n", encoding="utf-8")

    _extract_path_list(
        {"extensions": ["ext/a.py"]},
        config, tmp_path, "extensions", config.extension_paths,
    )

    assert config.extension_paths == [(tmp_path / "ext" / "a.py").resolve()]
    assert config.errors == []


def test_extract_path_list_expands_user_home_entry(
    config: YateConfig, tmp_path: Path,
) -> None:
    """A ``~`` entry expands to the (isolated) user home directory."""
    exts = Path.home() / "exts"
    exts.mkdir()

    _extract_path_list(
        {"theme_dirs": ["~/exts"]},
        config, tmp_path, "theme_dirs", config.theme_dirs,
    )

    assert config.theme_dirs == [exts.resolve()]


def test_extract_path_list_missing_entry_appends_error_and_keeps_default(
    config: YateConfig, tmp_path: Path,
) -> None:
    """A nonexistent path is reported and never enters the target list."""
    _extract_path_list(
        {"extensions": ["nope"]},
        config, tmp_path, "extensions", config.extension_paths,
    )

    assert any("path does not exist" in error for error in config.errors)
    assert config.extension_paths == []


def test_extract_path_list_rejects_non_string_entry(
    config: YateConfig, tmp_path: Path,
) -> None:
    _extract_path_list(
        {"extensions": [1]},
        config, tmp_path, "extensions", config.extension_paths,
    )

    assert any(
        "must be non-empty strings" in error for error in config.errors
    )
    assert config.extension_paths == []


def test_extract_path_list_rejects_scalar_value(
    config: YateConfig, tmp_path: Path,
) -> None:
    _extract_path_list(
        {"extensions": 5},
        config, tmp_path, "extensions", config.extension_paths,
    )

    assert any(
        "must be a path string or a list" in error for error in config.errors
    )
    assert config.extension_paths == []


def test_extract_path_list_dedupes_resolved_entries(
    config: YateConfig, tmp_path: Path,
) -> None:
    """The same file spelled relative and absolutely lands once."""
    script = tmp_path / "ext" / "a.py"
    script.parent.mkdir()
    script.write_text("# extension stub\n", encoding="utf-8")

    _extract_path_list(
        {"extensions": ["ext/a.py", str(script)]},
        config, tmp_path, "extensions", config.extension_paths,
    )

    assert len(config.extension_paths) == 1


def test_extract_disabled_extensions_accumulates_names(config: YateConfig) -> None:
    """Bundled-extension stems accumulate (and de-duplicate) into the config."""
    _extract_disabled_extensions({"disabled_extensions": ["x", "y"]}, config)

    assert config.disabled_extensions == ["x", "y"]
    assert config.errors == []


# --- scalar option table -----------------------------------------------------


def test_extract_options_assigns_known_scalar_and_rejects_bad_value(
    config: YateConfig,
) -> None:
    """A KNOWN_OPTIONS scalar lands on the config; an out-of-range value is
    reported and the option keeps its default (``_extract_options`` only
    reads KNOWN_OPTIONS names -- unknown rc variables are not its concern)."""
    _extract_options({"tab_width": 8}, config)
    assert config.tab_width == 8
    assert config.errors == []

    _extract_options({"tab_width": 99}, config)
    assert config.errors, "out-of-range value must be reported"
    assert config.tab_width == 8


def test_extract_options_keeps_existing_scalar_behavior(
    config: YateConfig,
) -> None:
    """All 13 native scalar options still write back with their old rules."""
    namespace: dict[str, object] = {
        "keymap": "vim",
        "theme": "latte",
        "tab_width": 8,
        "use_spaces": False,
        "shell": " pwsh ",
        "terminal_height": 20,
        "show_hidden": True,
        "support_mouse": False,
        "which_key": False,
        "which_key_auto": False,
        "key_protocol": "legacy",
        "yate_trace": True,
        "yate_trace_level": "info",
    }
    _extract_options(namespace, config)

    assert config.keymap == "vim"
    assert config.theme == "latte"
    assert config.tab_width == 8
    assert config.use_spaces is False
    assert config.shell == "pwsh"
    assert config.terminal_height == 20
    assert config.show_hidden is True
    assert config.support_mouse is False
    assert config.which_key is False
    assert config.which_key_auto is False
    assert config.key_protocol == "legacy"
    assert config.yate_trace is True
    assert config.yate_trace_level == "INFO"
    assert config.errors == []


def test_extract_options_treats_none_as_unset(config: YateConfig) -> None:
    """An explicit ``None`` in yaterc is silently ignored, not an error."""
    baseline = YateConfig()
    _extract_options(
        {
            "keymap": None,
            "terminal_height": None,
            "yate_trace_level": None,
            "support_mouse": None,
        },
        config,
    )

    assert config.errors == []
    assert config.keymap == baseline.keymap
    assert config.terminal_height == baseline.terminal_height
    assert config.yate_trace_level == baseline.yate_trace_level
    assert config.support_mouse == baseline.support_mouse


def test_extract_options_reports_invalid_scalars_and_keeps_defaults(
    config: YateConfig,
) -> None:
    """Each bad native value reports the original message and keeps default."""
    _extract_options(
        {
            "keymap": "emacs",
            "tab_width": 0,
            "terminal_height": 41,
            "use_spaces": "yes",
            "yate_trace_level": "NOPE",
        },
        config,
    )

    assert "keymap must be one of ('vsc', 'vim'), got 'emacs'" in config.errors
    assert "tab_width must be an integer between 1 and 16, got 0" in config.errors
    assert (
        "terminal_height must be an integer between 3 and 40, got 41"
        in config.errors
    )
    assert "use_spaces must be True or False, got 'yes'" in config.errors
    assert "yate_trace_level must be one of" in config.errors[-1]
    assert config.keymap == YateConfig().keymap
    assert config.tab_width == YateConfig().tab_width
    assert config.terminal_height == YateConfig().terminal_height
    assert config.use_spaces is YateConfig().use_spaces


def test_extract_options_ignores_unknown_variables(config: YateConfig) -> None:
    """Variables that are not rc-visible specs stay ignored."""
    _extract_options({"foobar": 42, "readonly": True}, config)

    assert config.errors == []
    assert config == YateConfig()


def test_extract_options_still_calls_dict_extractors_at_its_tail(
    config: YateConfig,
) -> None:
    """The scalar loop stays separate, but dict options still apply here."""
    _extract_options(
        {"screen_saver": {"interval": 30}, "large_file": {"threshold": 0}},
        config,
    )

    assert config.screen_saver.interval == 30
    assert config.large_file.threshold == 0
    assert config.errors == []


def test_extract_options_bool_rejects_native_string(config: YateConfig) -> None:
    """yaterc booleans are native bools; the on/off spellings are :set-only."""
    _extract_options({"support_mouse": "on"}, config)

    assert "support_mouse must be True or False, got 'on'" in config.errors
    assert config.support_mouse is True


# --- dict options ------------------------------------------------------------


def test_extract_screen_saver_maps_keys_and_reports_unknown(
    config: YateConfig,
) -> None:
    """Recognized keys land on ``config.screen_saver``; unknown keys are
    reported individually."""
    values: dict[str, Any] = {"enable": False, "interval": 60, "bogus": 1}

    _extract_screen_saver({"screen_saver": values}, config)

    assert config.screen_saver.enable is False
    assert config.screen_saver.interval == 60
    assert any(
        "unknown keys" in error and "bogus" in error for error in config.errors
    )


def test_mixed_key_types_in_screen_saver_are_reported_not_raised(
    tmp_path: Path,
) -> None:
    """A screen_saver dict mixing key types is an error, not a crash.

    The per-file extraction is wrapped in load_config: the exception is
    folded into ``config.errors`` and the loader returns normally.
    """
    from yate.yaterc import load_config

    rc = tmp_path / "yaterc"
    rc.write_text('screen_saver = {1: True, "x": 1}\n', encoding="utf-8")

    config = load_config([rc])

    assert config.sources == [rc]
    assert config.errors
    assert config.screen_saver == YateConfig().screen_saver  # default kept


def test_extract_file_preview_maps_keys_and_reports_unknown(
    config: YateConfig,
) -> None:
    """Same contract as ``screen_saver``: valid keys apply, unknown keys
    are reported."""
    values: dict[str, Any] = {"position": "left", "size": 40, "nope": True}

    _extract_file_preview({"file_preview": values}, config)

    assert config.file_preview.position == "left"
    assert config.file_preview.size == 40
    assert any(
        "unknown keys" in error and "nope" in error for error in config.errors
    )


# --- declarative language_servers --------------------------------------------


def test_extract_language_servers_builds_spec_and_reports_malformed(
    config: YateConfig,
) -> None:
    """Valid entries build LanguageServerSpec records; malformed ones are
    reported while the remaining entries of the same list still apply."""
    valid: dict[str, Any] = {
        "name": "pylsp",
        "command": "pylsp",
        "filetypes": [".py"],
        "args": ["-v"],
        "root_markers": ["pyproject.toml"],
        "language_ids": {"python": "python"},
        "env": {"X": "1"},
    }

    _extract_language_servers(
        {"language_servers": [{"name": 42}, valid]}, config
    )

    assert config.errors, "the malformed entry must be reported"
    assert [spec.name for spec in config.language_servers] == ["pylsp"]
    spec = config.language_servers[0]
    assert isinstance(spec, LanguageServerSpec)
    assert spec.filetypes == ["py"]  # the leading dot is stripped
    assert spec.root_markers == ["pyproject.toml"]


def test_extract_language_servers_strips_filetype_whitespace(
    config: YateConfig,
) -> None:
    """Whitespace around a filetype is stripped before the dot is removed."""
    _extract_language_servers(
        {
            "language_servers": [{
                "name": "rust-analyzer",
                "command": "rust-analyzer",
                "filetypes": [" py ", ".rs ", ". rs"],
            }]
        },
        config,
    )

    assert config.errors == []
    assert [spec.filetypes for spec in config.language_servers] == [
        ["py", "rs", "rs"]
    ]


# --- journey fraction parsing -------------------------------------------------


def test_parse_journey_fraction_accepts_fraction_rejects_rest(
    config: YateConfig,
) -> None:
    """Floats and ``"p/q"`` fraction strings in (0, 1) parse; everything
    else takes the error path and returns None."""
    assert _parse_journey_fraction(0.25, "dist_lower_bound", config) == 0.25
    assert _parse_journey_fraction("1/8", "dist_lower_bound", config) == 0.125
    assert config.errors == []

    assert _parse_journey_fraction(1.5, "dist_lower_bound", config) is None
    assert config.errors, "an out-of-range bound must be reported"


def test_parse_journey_fraction_rejects_superscript_digit_with_friendly_error(
    config: YateConfig,
) -> None:
    """A non-decimal Unicode digit (``'²'.isdigit()`` is True) fails
    validation with the friendly message instead of crashing on int()."""
    assert _parse_journey_fraction("²/8", "dist", config) is None
    assert len(config.errors) == 1
    assert "must be a float in (0, 1)" in config.errors[0]
    assert "'²/8'" in config.errors[0]


def test_parse_journey_fraction_rejects_doubled_sign_with_friendly_error(
    config: YateConfig,
) -> None:
    """A doubled sign (``"--5"`` strips to decimal ``"5"`` but ``int()``
    rejects it) takes the friendly error path instead of raising."""
    assert _parse_journey_fraction("--5/8", "dist", config) is None
    assert len(config.errors) == 1
    assert "must be a float in (0, 1)" in config.errors[0]
    assert "'--5/8'" in config.errors[0]


def test_extract_options_keeps_tail_extractors_after_unicode_fraction_error(
    config: YateConfig,
) -> None:
    """A bad fraction in screen_saver is reported, not raised: the tail
    dict extractors (file_preview, large_file) still run."""
    _extract_options(
        {
            "screen_saver": {"dist_lower_bound": "²/8"},
            "file_preview": {"enable": False, "size": 40},
            "large_file": {"threshold": 1048576},
        },
        config,
    )

    assert any(
        "must be a float in (0, 1)" in error and "'²/8'" in error
        for error in config.errors
    )
    assert config.file_preview.enable is False
    assert config.file_preview.size == 40
    assert config.large_file.threshold == 1048576
