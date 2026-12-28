"""Unit tests for the L0 EditorConfig parser, glob engine and value mapping."""

from __future__ import annotations

import os
import warnings
from collections.abc import Iterator
from pathlib import Path

import pytest

from yate.editorconfig import (
    MAX_CACHED_DIRS,
    EditorConfigSection,
    cache_size,
    clear_cache,
    glob_match,
    parse_editorconfig,
    resolve_editorconfig,
    resolve_editorconfig_values,
    section_matches,
)


@pytest.fixture(autouse=True)
def _isolate_parser_cache() -> Iterator[None]:
    """Keep the module-level directory cache clean across tests."""
    clear_cache()
    yield
    clear_cache()


def _write_config(directory: Path, text: str) -> Path:
    """Write ``.editorconfig`` in *directory* and invalidate the cache."""
    config = directory / ".editorconfig"
    config.write_text(text, encoding="utf-8")
    clear_cache()
    return config


def test_directory_cache_is_bounded_after_many_configs(tmp_path: Path) -> None:
    """Visiting more than ``_MAX_CACHED_DIRS`` directories evicts old entries."""
    limit = MAX_CACHED_DIRS
    for index in range(limit + 5):
        directory = tmp_path / f"dir_{index}"
        directory.mkdir()
        _write_config(directory, "root = true\n[*]\nindent_size = 2\n")
        assert resolve_editorconfig_values(directory / "a.py").tab_width == 2
    assert cache_size() <= limit


def test_load_config_strips_utf8_bom_before_root_detection(tmp_path: Path) -> None:
    """A UTF-8 BOM does not hide the first ``root`` line or section header."""
    outer = tmp_path / "outer"
    inner = outer / "inner"
    inner.mkdir(parents=True)
    _write_config(outer, "root = true\n[*]\nindent_size = 8\n")
    (inner / ".editorconfig").write_bytes(
        b"\xef\xbb\xbfroot = true\n[*]\nindent_size = 2\n"
    )
    clear_cache()
    resolved = resolve_editorconfig(inner / "a.py")
    assert resolved.files == (inner / ".editorconfig",)
    assert resolved.sections[0][1].properties == (("indent_size", "2"),)


def test_parse_editorconfig_case_insensitive_keys_sections_preserve_value_case() -> None:
    """Comments and case-insensitive keys/sections parse while value case stays."""
    text = "# c\n; c2\nRoot = TRUE\n[*.PY]\nIndent_Style = SPACE\nEnd_Of_Line = CRLF\n"
    parsed = parse_editorconfig(text)
    assert parsed.root is True
    assert parsed.sections == (
        EditorConfigSection(
            "*.py",
            (("indent_style", "SPACE"), ("end_of_line", "CRLF")),
        ),
    )


def test_parse_editorconfig_ignores_malformed_lines_and_preamble_properties() -> None:
    """Malformed lines and preamble properties do not raise or create sections."""
    text = (
        "indent_style = tab\n"
        "no-equals\n"
        "= orphan\n"
        "[unclosed\n"
        "foo = 1\n"
        "[*.py]\n"
        "indent_size = 4\n"
    )
    parsed = parse_editorconfig(text)
    assert parsed.root is False
    assert parsed.sections == (
        EditorConfigSection("*.py", (("indent_size", "4"),)),
    )


def test_map_editorconfig_values_are_case_sensitive(tmp_path: Path) -> None:
    """Uppercase property values are ignored rather than normalized."""
    _write_config(
        tmp_path,
        "root = true\n[*]\nend_of_line = CRLF\nindent_style = Space\ncharset = UTF-8\n",
    )
    values = resolve_editorconfig_values(tmp_path / "a.txt")
    assert values.eol is None
    assert values.use_spaces is None
    assert values.encoding is None


def test_resolve_editorconfig_stops_at_root_true(tmp_path: Path) -> None:
    """A ``root = true`` config stops the upward walk."""
    outer = tmp_path / "outer"
    inner = outer / "inner"
    inner.mkdir(parents=True)
    _write_config(tmp_path, "root = true\n[*]\nindent_size = 8\n")
    outer_config = _write_config(outer, "root = true\n[*]\nindent_size = 2\n")
    resolved = resolve_editorconfig(inner / "a.py")
    assert resolved.files == (outer_config,)
    assert resolved.properties["indent_size"] == "2"
    assert "8" not in resolved.properties.values()


def test_resolve_editorconfig_without_root_walks_to_filesystem_root(tmp_path: Path) -> None:
    """Without ``root = true``, configs from all ancestor directories apply."""
    outer_config = _write_config(tmp_path, "[*.py]\nindent_size = 2\n")
    sub = tmp_path / "sub"
    sub.mkdir()
    inner_config = _write_config(sub, "[*.py]\nindent_style = space\n")
    deep = sub / "deep"
    deep.mkdir()
    resolved = resolve_editorconfig(deep / "a.py")
    assert resolved.files[:2] == (inner_config, outer_config)
    assert resolved.properties["indent_size"] == "2"
    assert resolved.properties["indent_style"] == "space"


def test_resolve_editorconfig_deleting_root_true_restores_upper_section(tmp_path: Path) -> None:
    """Removing ``root = true`` lets the upper config's properties apply again."""
    _write_config(tmp_path, "root = true\n[*]\nindent_size = 8\n")
    inner = tmp_path / "inner"
    inner.mkdir()
    inner_config = _write_config(inner, "root = true\n[*]\nindent_size = 2\n")
    path = inner / "a.py"
    assert resolve_editorconfig_values(path).tab_width == 2
    _write_config(inner, "[*]\ntrim_trailing_whitespace = true\n")
    resolved = resolve_editorconfig(path)
    assert resolved.files == (inner_config, tmp_path / ".editorconfig")
    assert resolve_editorconfig_values(path).tab_width == 8


def test_resolve_editorconfig_cache_reuses_parsed_directory_until_mtime_changes(
    tmp_path: Path,
) -> None:
    """Directory cache serves equal values until the file timestamp changes."""
    config = _write_config(tmp_path, "[*]\nindent_size = 2\n")
    path = tmp_path / "a.py"
    first = resolve_editorconfig_values(path)
    second = resolve_editorconfig_values(path)
    assert first.tab_width == 2
    assert first == second
    config.write_text("[*]\nindent_size = 6\n", encoding="utf-8")
    stat = config.stat()
    os.utime(config, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    assert resolve_editorconfig_values(path).tab_width == 6


def test_glob_match_star_and_question_and_doublestar() -> None:
    """``*``, ``?`` and ``**`` match EditorConfig path segments."""
    cases: tuple[tuple[str, str, bool], ...] = (
        ("*.py", "a.py", True),
        ("*.py", "dir/a.py", False),
        ("a?.py", "ab.py", True),
        ("a?.py", "a.py", False),
        ("src/**/*.py", "src/a/b.py", True),
        ("src/**/*.py", "src/a.py", True),
        ("**/test_*.py", "test_x.py", True),
    )
    for pattern, rel_path, expected in cases:
        assert glob_match(pattern, rel_path, case_sensitive=True) is expected, (
            pattern,
            rel_path,
        )


def test_glob_match_char_classes_and_negation() -> None:
    """Character classes, ranges and ``[!...]`` negation exclude ``/``."""
    cases: tuple[tuple[str, str, bool], ...] = (
        ("[abc].py", "b.py", True),
        ("[abc].py", "d.py", False),
        ("[!abc].py", "d.py", True),
        ("[!abc].py", "a.py", False),
        ("[!abc].py", "/.py", False),
        ("[a-c].py", "b.py", True),
    )
    for pattern, rel_path, expected in cases:
        assert glob_match(pattern, rel_path, case_sensitive=True) is expected, (
            pattern,
            rel_path,
        )


def test_glob_match_posix_leading_bracket_in_character_class() -> None:
    """A leading ``]`` in a character class is a literal member, not a terminator."""
    cases: tuple[tuple[str, str, bool], ...] = (
        ("[]]", "]", True),
        ("[]]", "a", False),
        ("[]-]", "]", True),
        ("[]-]", "-", True),
        ("[]-]", "a", False),
        ("[!]]", "]", False),
        ("[!]]", "a", True),
        ("[!]]", "/", False),
    )
    for pattern, rel_path, expected in cases:
        assert glob_match(pattern, rel_path, case_sensitive=True) is expected, (
            pattern,
            rel_path,
        )


def test_glob_match_malformed_character_classes_do_not_crash() -> None:
    """Unterminated or reversed character classes never raise ``re.error``."""
    cases: tuple[tuple[str, str, bool], ...] = (
        ("[]", "[]", True),
        ("[]", "a", False),
        ("[!]", "[!]", True),
        ("[!]", "a", False),
        ("[z-a]", "a", False),
        ("[z-a]", "z", False),
    )
    for pattern, rel_path, expected in cases:
        assert glob_match(pattern, rel_path, case_sensitive=True) is expected, (
            pattern,
            rel_path,
        )


def test_glob_match_class_metacharacters_do_not_emit_regex_warnings() -> None:
    """Literal ``[`` and ``&`` inside a class compile without FutureWarning."""
    cases: tuple[tuple[str, str, bool], ...] = (
        ("[[]", "[", True),
        ("[[]", "a", False),
        ("[a&&b]", "&", True),
        ("[a&&b]", "a", True),
        ("[a&&b]", "c", False),
        ("[--]", "-", True),
        ("[a--b]", "a", True),
        ("[a--b]", "-", True),
        ("[a--b]", "z", False),
    )
    for pattern, rel_path, expected in cases:
        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)
            assert glob_match(pattern, rel_path, case_sensitive=True) is expected, (
                pattern,
                rel_path,
            )


def test_glob_match_pathological_brace_nesting_returns_no_match(
    tmp_path: Path,
) -> None:
    """Deep brace nesting yields no match instead of ``RecursionError``."""
    moderate = "{" * 20 + "a" + "}" * 20
    assert glob_match(moderate, "a", case_sensitive=True) is True
    pattern = "{" * 900 + "a" + "}" * 900
    assert glob_match(pattern, "a", case_sensitive=True) is False
    _write_config(tmp_path, f"root = true\n[{pattern}]\nindent_size = 2\n")
    assert resolve_editorconfig_values(tmp_path / "a.py").tab_width is None


def test_resolve_editorconfig_accepts_posix_bracket_section(tmp_path: Path) -> None:
    """A spec-valid ``[]]`` section resolves without crashing the open path."""
    _write_config(tmp_path, "root = true\n[[]]*.py]\nindent_size = 2\n")
    assert resolve_editorconfig_values(tmp_path / "]a.py").tab_width == 2


def test_parse_editorconfig_ignores_root_inside_sections(tmp_path: Path) -> None:
    """``root`` is a preamble-only flag and never alters section properties."""
    parsed = parse_editorconfig("root = true\n[*.py]\nroot = false\nindent_size = 2\n")
    assert parsed.root is True
    assert parsed.sections == (
        EditorConfigSection("*.py", (("indent_size", "2"),)),
    )
    section_only = parse_editorconfig("[*.py]\nroot = true\nindent_size = 2\n")
    assert section_only.root is False
    assert section_only.sections == (
        EditorConfigSection("*.py", (("indent_size", "2"),)),
    )
    outer = tmp_path / "outer"
    inner = outer / "inner"
    inner.mkdir(parents=True)
    _write_config(outer, "root = true\n[*]\nindent_size = 8\n")
    _write_config(inner, "[*]\nroot = true\nindent_size = 2\n")
    resolved = resolve_editorconfig(inner / "a.py")
    assert len(resolved.files) == 2
    assert resolve_editorconfig_values(inner / "a.py").tab_width == 2


def test_glob_match_brace_expansion_including_nested() -> None:
    """Brace alternatives expand recursively, including nested braces."""
    cases: tuple[tuple[str, str, bool], ...] = (
        ("*.{py,pyi,spec,example}", "a.pyi", True),
        ("*.{js,py}", "a.rs", False),
        ("{a,{b,c}}*.py", "c_test.py", True),
        ("{*.{js,ts},Makefile}", "app.ts", True),
        ("{*.{js,ts},Makefile}", "Makefile", True),
    )
    for pattern, rel_path, expected in cases:
        assert glob_match(pattern, rel_path, case_sensitive=True) is expected, (
            pattern,
            rel_path,
        )


def test_glob_match_escaped_metacharacters() -> None:
    """Backslash escapes turn glob metacharacters into literals."""
    cases: tuple[tuple[str, str, bool], ...] = (
        (r"\*.py", "*.py", True),
        (r"\*.py", "a.py", False),
        (r"a\{b\}.py", "a{b}.py", True),
        (r"a\?b.py", "a?b.py", True),
    )
    for pattern, rel_path, expected in cases:
        assert glob_match(pattern, rel_path, case_sensitive=True) is expected, (
            pattern,
            rel_path,
        )


def test_glob_match_casefold_on_windows_semantics() -> None:
    """Explicit casefold-insensitive matching ignores case on both sides."""
    assert glob_match("*.PY", "a.py", case_sensitive=False) is True
    assert glob_match("*.PY", "a.py", case_sensitive=True) is False
    assert section_matches("src/*.PY", "src/a.py", case_sensitive=False) is True


def test_section_matches_basename_only_without_slash() -> None:
    """Patterns without ``/`` match only the basename of the target path."""
    assert section_matches("*.py", "a/b/c.py", case_sensitive=True) is True
    assert section_matches("src/*.py", "a/src/c.py", case_sensitive=True) is False


def test_section_matches_leading_slash_anchors_to_config_directory() -> None:
    """A leading ``/`` anchors the section to the config file's directory."""
    assert section_matches("/a.py", "a.py", case_sensitive=True) is True
    assert section_matches("/a.py", "sub/a.py", case_sensitive=True) is False
    assert section_matches("/build/**", "build/x.py", case_sensitive=True) is True
    assert section_matches("/build/**", "sub/build/x.py", case_sensitive=True) is False


def test_section_order_later_section_wins_matching_repo_convention(tmp_path: Path) -> None:
    """A later matching section overrides an earlier one."""
    _write_config(
        tmp_path,
        "root = true\n[*.{py,example}]\nindent_size = 4\n[lua.example]\nindent_size = 2\n",
    )
    values = resolve_editorconfig_values(tmp_path / "lua.example")
    assert values.tab_width == 2


def test_resolve_editorconfig_leading_slash_anchors_section(tmp_path: Path) -> None:
    """An anchored section applies under the config directory only."""
    _write_config(tmp_path, "root = true\n[/build/**]\nindent_size = 2\n")
    (tmp_path / "build").mkdir()
    (tmp_path / "nested" / "build").mkdir(parents=True)
    assert resolve_editorconfig_values(tmp_path / "build" / "a.py").tab_width == 2
    assert resolve_editorconfig_values(tmp_path / "nested" / "build" / "a.py").tab_width is None


def test_indent_size_tab_uses_same_section_tab_width_or_four(tmp_path: Path) -> None:
    """``indent_size = tab`` uses same-section ``tab_width`` or defaults to 4."""
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()
    _write_config(
        dir_a,
        "[*]\nindent_style = tab\nindent_size = tab\ntab_width = 3\n",
    )
    _write_config(dir_b, "[*]\nindent_size = tab\n")
    values_a = resolve_editorconfig_values(dir_a / "a.py")
    values_b = resolve_editorconfig_values(dir_b / "b.py")
    assert values_a.use_spaces is False
    assert values_a.tab_width == 3
    assert values_b.tab_width == 4


def test_tab_width_wins_when_both_numeric_in_same_section(tmp_path: Path) -> None:
    """An explicit numeric ``tab_width`` wins over ``indent_size`` in one section."""
    _write_config(tmp_path, "[*]\nindent_size = 2\ntab_width = 8\n")
    values = resolve_editorconfig_values(tmp_path / "a.py")
    assert values.tab_width == 8


def test_invalid_indent_eol_charset_and_policy_values_are_ignored(tmp_path: Path) -> None:
    """Out-of-domain or wrongly cased values leave every field unset."""
    _write_config(
        tmp_path,
        "root = true\n[*]\nindent_size = 17\ntab_width = 0\nindent_style = SPACE\n"
        "end_of_line = cr\ncharset = latin1\ntrim_trailing_whitespace = TRUE\n"
        "insert_final_newline = yes\nmax_line_length = -10\n",
    )
    values = resolve_editorconfig_values(tmp_path / "a.py")
    assert values.use_spaces is None
    assert values.tab_width is None
    assert values.eol is None
    assert values.encoding is None
    assert values.trim_trailing_whitespace is None
    assert values.insert_final_newline is None
    assert values.max_line_length is None


def test_valid_charset_eol_and_save_policy_mapping(tmp_path: Path) -> None:
    """Supported charsets, EOLs, save policies and line length map correctly."""
    cases: tuple[tuple[str, str], ...] = (
        ("utf-8-bom", "utf-8-sig"),
        ("utf-16le", "utf-16-le"),
        ("utf-16be", "utf-16-be"),
        ("utf-8", "utf-8"),
    )
    for index, (declared, expected) in enumerate(cases):
        folder = tmp_path / f"case{index}"
        folder.mkdir()
        _write_config(
            folder,
            "root = true\n[*]\n"
            f"charset = {declared}\n"
            "end_of_line = crlf\n"
            "trim_trailing_whitespace = true\n"
            "insert_final_newline = false\n"
            "max_line_length = 100\n",
        )
        values = resolve_editorconfig_values(folder / "a.txt")
        assert values.encoding == expected
        assert values.eol == "\r\n"
        assert values.trim_trailing_whitespace is True
        assert values.insert_final_newline is False
        assert values.max_line_length == 100


def test_max_line_length_off_clears_earlier_section_value(tmp_path: Path) -> None:
    """An ``off`` value explicitly clears a remote section's line length."""
    _write_config(tmp_path, "[*]\nmax_line_length = 100\n")
    inner = tmp_path / "inner"
    inner.mkdir()
    _write_config(inner, "[*.md]\nmax_line_length = off\n")
    values = resolve_editorconfig_values(inner / "a.md")
    assert values.max_line_length is None


def test_unknown_editorconfig_properties_are_ignored(tmp_path: Path) -> None:
    """Unknown editor-specific properties never fail parsing or mapping."""
    _write_config(
        tmp_path,
        "[*]\nij_python_indent_style = space\nspelling_exclusion_words = foo\n"
        "indent_size = 2\n",
    )
    values = resolve_editorconfig_values(tmp_path / "a.py")
    assert values.tab_width == 2
    assert values.use_spaces is None
    assert values.eol is None
    assert values.encoding is None
    assert values.trim_trailing_whitespace is None
    assert values.insert_final_newline is None
    assert values.max_line_length is None
