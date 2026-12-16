"""Tests for the optional tree-sitter backend (skipped without the deps).

The backend itself degrades gracefully when ``tree_sitter`` is missing
(covered by the engine dispatch tests); the tests here only run when the
optional grammar packs are installed.
"""

# pyright: reportPrivateUsage=false

from __future__ import annotations

import importlib.util
import os
import random
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest import mock

import pytest

from yate.editor_syntax import available_filetypes, engine, langdefs, regex_backend, ts_backend
from yate.editor_syntax.tokens import SYNTAX_KINDS, Token
from yate.editor_syntax.ts_backend import backend as ts_runtime
from yate.editor_syntax.ts_backend import languages as ts_langs
from yate.editor_syntax.ts_backend.languages import Language
from yate.services.extensions import bridges as ext_bridges

has_bash = importlib.util.find_spec("tree_sitter_bash") is not None
has_python = importlib.util.find_spec("tree_sitter_python") is not None
has_tree_sitter = ts_langs.ts_available()

_python_skip = pytest.mark.skipif(
    not has_python, reason="tree_sitter_python is not installed"
)
_bash_skip = pytest.mark.skipif(
    not has_bash, reason="tree_sitter_bash is not installed"
)
_ts_skip = pytest.mark.skipif(
    not has_tree_sitter, reason="tree_sitter is not installed"
)


def _kinds(tokens: list[Token], line: str) -> list[tuple[str, str]]:
    """Flatten tokens to ``(kind, text)`` pairs for readable assertions."""
    return [(t.kind, line[t.start:t.end]) for t in tokens]


# --- python grammar ---------------------------------------------------------


@_python_skip
def test_keywords_numbers_strings() -> None:
    lines = ["# note", "def foo():", "    return 42", 'x = "s"']
    toks = ts_backend.tokenize_document(lines, "py")
    assert ("comment", "# note") in _kinds(toks[0], lines[0])
    assert ("keyword", "def") in _kinds(toks[1], lines[1])
    assert ("function", "foo") in _kinds(toks[1], lines[1])
    assert ("keyword", "return") in _kinds(toks[2], lines[2])
    assert ("number", "42") in _kinds(toks[2], lines[2])
    assert ("string", '"s"') in _kinds(toks[3], lines[3])


@_python_skip
def test_class_and_decorator_and_call() -> None:
    lines = ["class Bar:", "    pass", "@dec", "print(foo())"]
    toks = ts_backend.tokenize_document(lines, "py")
    assert ("type", "Bar") in _kinds(toks[0], lines[0])
    assert ("decorator", "@dec") in _kinds(toks[2], lines[2])
    kinds3 = _kinds(toks[3], lines[3])
    assert ("function", "print") in kinds3
    assert ("function", "foo") in kinds3


@_python_skip
def test_multiline_triple_string() -> None:
    lines = ["x = (", '    """', "    doc", '    """', ")"]
    toks = ts_backend.tokenize_document(lines, "py")
    # opening row: only the quotes are inside the string
    assert _kinds(toks[1], lines[1]) == [("string", '"""')]
    # middle and closing rows are entirely string content
    assert _kinds(toks[2], lines[2]) == [("string", "    doc")]
    assert _kinds(toks[3], lines[3]) == [("string", '    """')]
    assert toks[4] == []


@_python_skip
def test_unicode_columns_are_character_based() -> None:
    line = 'x = "é" + 1  # cömment'
    toks = ts_backend.tokenize_document([line], "py")
    pairs = _kinds(toks[0], line)
    assert ("number", "1") in pairs
    assert ("comment", "# cömment") in pairs


@_python_skip
def test_unknown_filetype_is_plain() -> None:
    assert ts_backend.tokenize_document(["x"], "nope") == [[]]


# --- shell grammar ----------------------------------------------------------


@_bash_skip
def test_comments_keywords_strings_commands() -> None:
    lines = [
        "# run",
        'echo "hello" $HOME',
        "if [ -f x ]; then ls; fi",
    ]
    toks = ts_backend.tokenize_document(lines, "sh")
    assert ("comment", "# run") in _kinds(toks[0], lines[0])
    pairs1 = _kinds(toks[1], lines[1])
    assert ("function", "echo") in pairs1
    assert ("string", '"hello"') in pairs1
    pairs2 = _kinds(toks[2], lines[2])
    assert ("keyword", "if") in pairs2
    assert ("keyword", "then") in pairs2
    assert ("function", "ls") in pairs2
    assert ("keyword", "fi") in pairs2


# --- built-in grammar packs -------------------------------------------------


@dataclass
class _PackCase:
    """One representative highlighting sample for a built-in grammar pack."""

    pack: str  # key in BUILTIN_PACKS
    filetype: str
    lines: list[str]
    expected: tuple[tuple[int, str, str], ...]  # (row, kind, text)


_PACK_CASES: list[_PackCase] = [
    _PackCase(
        "csharp", "cs",
        ["// note", "public class Foo {", '    string s = "x";'],
        (
            (0, "comment", "// note"),
            (1, "keyword", "public"), (1, "keyword", "class"),
            (2, "type", "string"), (2, "string", '"x"'),
        ),
    ),
    _PackCase(
        "rust", "rs",
        ["// note", "fn main() {", '    let s = "x";', "}"],
        (
            (0, "comment", "// note"),
            (1, "keyword", "fn"),
            (2, "keyword", "let"), (2, "string", '"x"'),
        ),
    ),
    _PackCase(
        "javascript", "js",
        ["// note", "function f() {", '    const s = "x";', "}"],
        (
            (0, "comment", "// note"),
            (1, "keyword", "function"),
            (2, "keyword", "const"), (2, "string", '"x"'),
        ),
    ),
    _PackCase(
        "typescript", "ts",
        ["// note", "const n: number = 1;"],
        (
            (0, "comment", "// note"),
            (1, "keyword", "const"), (1, "type", "number"),
            (1, "number", "1"),
        ),
    ),
    _PackCase(
        "c", "c",
        ["// note", "int main(void) {", "    return 0;"],
        (
            (0, "comment", "// note"),
            (1, "type", "int"), (1, "function", "main"), (1, "type", "void"),
            (2, "keyword", "return"), (2, "number", "0"),
        ),
    ),
    _PackCase(
        "cpp", "cpp",
        ["// note", "class Foo {", "};"],
        (
            (0, "comment", "// note"),
            (1, "keyword", "class"), (1, "type", "Foo"),
        ),
    ),
    _PackCase(
        "go", "go",
        ["// note", "func main() {", '    s := "x"'],
        (
            (0, "comment", "// note"),
            (1, "keyword", "func"), (1, "function", "main"),
            (2, "string", '"x"'),
        ),
    ),
    _PackCase(
        "java", "java",
        ["// note", "class Foo {", "    void f() {}"],
        (
            (0, "comment", "// note"),
            (1, "keyword", "class"), (1, "type", "Foo"),
            (2, "type", "void"), (2, "function", "f"),
        ),
    ),
    _PackCase(
        "html", "html",
        ["<!-- note -->", '<div class="x">hi</div>'],
        (
            (0, "comment", "<!-- note -->"),
            (1, "type", "div"), (1, "string", '"x"'),
        ),
    ),
    _PackCase(
        "css", "css",
        ["/* note */", "div {", "    color: red;", "a:hover {"],
        (
            (0, "comment", "/* note */"),
            (1, "type", "div"),
            (2, "property", "color"),
            # ':hover' is bound twice -- (class_name) @type and the narrower
            # (pseudo_class_selector (class_name) @property) -- and the kind
            # precedence table must settle it as a type.
            (3, "type", "a"), (3, "type", "hover"),
        ),
    ),
    _PackCase(
        "json", "json",
        ['{"k": 1, "s": "v"}'],
        (
            (0, "property", '"k"'), (0, "number", "1"),
            (0, "property", '"s"'), (0, "string", '"v"'),
        ),
    ),
    _PackCase(
        "toml", "toml",
        ['name = "yate" # note'],
        (
            (0, "property", "name"), (0, "string", '"yate"'),
            (0, "comment", "# note"),
        ),
    ),
    _PackCase(
        "yaml", "yaml",
        ["# note", "key: value"],
        ((0, "comment", "# note"), (1, "property", "key")),
    ),
    _PackCase(
        "sql", "sql",
        ["-- note", "select * from t where x = 1;"],
        (
            (0, "comment", "-- note"),
            (1, "keyword", "select"), (1, "keyword", "from"),
            (1, "keyword", "where"),
        ),
    ),
    _PackCase(
        "lua", "lua",
        ["-- note", "local function f()", '    print("x")', "end"],
        (
            (0, "comment", "-- note"),
            (1, "keyword", "local"), (1, "keyword", "function"),
            (2, "string", '"x"'),
        ),
    ),
    _PackCase(
        "make", "mak",
        ["# note", "all: build"],
        ((0, "comment", "# note"), (1, "function", "all")),
    ),
    _PackCase(
        "powershell", "ps1",
        ["# note", "if ($true) {", '    Write-Output "x"'],
        (
            (0, "comment", "# note"),
            (1, "keyword", "if"),
            (2, "function", "Write-Output"), (2, "string", '"x"'),
        ),
    ),
    _PackCase(
        "php", "php",
        ["<?php", "// note", "function f() {}"],
        (
            (1, "comment", "// note"),
            (2, "keyword", "function"), (2, "function", "f"),
        ),
    ),
    _PackCase(
        "ruby", "rb",
        ["# note", "def f", "  puts 'x'", "end"],
        (
            (0, "comment", "# note"),
            (1, "keyword", "def"), (1, "function", "f"),
            (2, "string", "'x'"), (3, "keyword", "end"),
        ),
    ),
    _PackCase(
        "markdown", "md",
        ["# Title", "```py", "code = 1"],
        # The heading marker is a ``heading`` capture (SYNTAX_KINDS paints it
        # like a keyword) and the fence's info string is ``builtin`` -- both
        # must be registered in DEFAULT_CAPTURE_MAP or they are dropped.
        ((0, "heading", "#"), (1, "builtin", "py"), (2, "string", "code = 1")),
    ),
    _PackCase(
        "xml", "xml",
        ["<!-- note -->", '<root attr="1">x</root>'],
        (
            (0, "comment", "<!-- note -->"),
            (1, "type", "root"), (1, "string", '"1"'),
        ),
    ),
    _PackCase(
        "xaml", "xaml",
        ["<!-- note -->", "<Grid>x</Grid>"],
        ((0, "comment", "<!-- note -->"), (1, "type", "Grid")),
    ),
    _PackCase(
        "zig", "zig",
        ["// note", "pub fn main() void {", '    const s = "x";', "}"],
        (
            (0, "comment", "// note"),
            (1, "keyword", "pub"), (1, "keyword", "fn"),
            (1, "type", "void"),
        ),
    ),
]

_PACK_PARAMS: list[object] = [
    pytest.param(
        case.filetype,
        case.lines,
        case.expected,
        id=case.pack,
        marks=[pytest.mark.skipif(
            importlib.util.find_spec(ts_langs.BUILTIN_PACKS[case.pack]) is None,
            reason=f"{ts_langs.BUILTIN_PACKS[case.pack]} is not installed",
        )],
    )
    for case in _PACK_CASES
]


@pytest.mark.parametrize(("filetype", "lines", "expected"), _PACK_PARAMS)
def test_builtin_pack_highlights_representative_tokens(
    filetype: str,
    lines: list[str],
    expected: tuple[tuple[int, str, str], ...],
) -> None:
    """Each built-in grammar pack paints its sample's representative tokens."""
    toks = ts_backend.tokenize_document(lines, filetype)
    for row, kind, text in expected:
        assert (kind, text) in _kinds(toks[row], lines[row])


# --- engine routing ---------------------------------------------------------


@_python_skip
def test_engine_uses_ts_for_python() -> None:
    lines = ["# note", "def foo(): pass"]
    assert engine.tokenize_document(lines, "py") == (
        ts_backend.tokenize_document(lines, "py")
    )


@_python_skip
def test_prefer_regex_still_overrides_ts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lines = ["# note"]
    monkeypatch.setattr(engine, "_REGEX_PINNED", set[str]())
    engine.prefer_regex("py")
    assert engine.tokenize_document(lines, "py") == (
        regex_backend.tokenize_document(lines, "py")
    )


# --- blocked-version guard --------------------------------------------------


def test_version_classifier(monkeypatch: pytest.MonkeyPatch) -> None:
    cases = [
        ("win32", "0.26.0", "0.26.0"),
        ("win32", "0.26.99", "0.26.99"),
        ("win32", "0.25.2", None),
        ("win32", "0.27.0", None),
        ("linux", "0.26.0", None),
    ]
    for platform_name, raw, expected in cases:
        monkeypatch.setattr(sys, "platform", platform_name)

        def fake_version(_name: str, raw: str = raw) -> str:
            return raw

        monkeypatch.setattr(ts_langs, "version", fake_version)
        assert ts_langs._blocked_ts_version() == expected, f"{platform_name} / {raw}"


def test_blocked_build_disables_ts_and_routes_to_regex(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lines = ["# note", "def foo(): pass"]
    # Isolate the registry caches: another test module may already have
    # loaded the python grammar into _LANGS in this process, which would
    # make resolve() return early before reaching the block check.
    monkeypatch.setattr(ts_langs, "_BLOCKED_TS", "0.26.0")
    monkeypatch.setattr(ts_langs, "_LANGS", {})
    monkeypatch.setattr(ts_langs, "_FAILED", set[str]())
    assert ts_runtime.tree_sitter_blocked()
    assert not ts_runtime.available_for("py")
    assert ts_langs.resolve("py") is None
    assert "python" in ts_langs._FAILED
    assert engine.tokenize_document(lines, "py") == (
        regex_backend.tokenize_document(lines, "py")
    )


# --- syntax extension bridge ------------------------------------------------


@_python_skip
def test_unknown_pack_raises_value_error() -> None:
    from yate.services.extensions.bridges import SyntaxExtensionBridge

    bridge = SyntaxExtensionBridge()
    with pytest.raises(ValueError):
        bridge.register_tree_sitter(
            "nope_lang",
            grammar="tree_sitter_definitely_missing_xyz",
            extensions=["npx"],
            query="(comment) @comment",
        )


@_python_skip
def test_pack_registration_and_query_file(tmp_path: Path) -> None:
    query_path = tmp_path / "highlights.scm"
    query_path.write_text(
        "(comment) @comment\n(string) @string\n", encoding="utf-8"
    )
    bridge = ext_bridges.SyntaxExtensionBridge()
    with (
        mock.patch.dict(ts_langs._LANGS),
        mock.patch.dict(ts_langs._EXT_TO_LANG),
        mock.patch.object(ts_langs, "_FAILED", set[str]()),
        mock.patch.dict(langdefs.languages()),
        mock.patch.dict(langdefs.name_to_key()),
    ):
        bridge.register_tree_sitter(
            "pytestlang",
            grammar="tree_sitter_python",
            extensions=["ptl"],
            query=str(query_path),  # file path variant
        )
        lines = ["# hi", 'x = "s"']
        assert ts_backend.available_for("ptl")
        toks = ts_backend.tokenize_document(lines, "ptl")
        assert ("comment", "# hi") in _kinds(toks[0], lines[0])
        assert ("string", '"s"') in _kinds(toks[1], lines[1])
        # routed through the engine, and visible in :set filetype
        assert engine.tokenize_document(lines, "ptl") == (
            ts_backend.tokenize_document(lines, "ptl")
        )
        assert "ptl" in available_filetypes()


# --- byte column conversion -------------------------------------------------


def test_ascii_passes_through() -> None:
    assert ts_runtime._to_char(b"hello", 0) == 0
    assert ts_runtime._to_char(b"hello", 3) == 3


def test_values_are_clamped_to_the_line() -> None:
    assert ts_runtime._to_char(b"abc", 99) == 3
    assert ts_runtime._to_char(b"abc", -5) == 0


def test_multibyte_utf8() -> None:
    line = "xé".encode("utf-8")  # b"x\xc3\xa9"
    assert ts_runtime._to_char(line, 1) == 1
    assert ts_runtime._to_char(line, 3) == 2


def test_column_inside_a_multibyte_sequence_drops_the_lone_lead() -> None:
    assert ts_runtime._to_char("xé".encode("utf-8"), 2) == 1


def test_row_mapper_table_path_matches_direct_decode() -> None:
    """The per-row offset table (built on the 3rd endpoint) is exact.

    Every lookup through :class:`ts_runtime._RowMapper` must agree with the
    direct :func:`ts_runtime._to_char` decode, including the lazy switch
    from decode to table after two distinct endpoints.
    """
    for line in ("hello world", "xé中😀 pad", "a", "", "tabs\tand spaces"):
        raw = line.encode("utf-8")
        mapper = ts_runtime._RowMapper(raw)
        for col in range(-1, len(raw) + 2):
            assert mapper.to_char(col) == ts_runtime._to_char(raw, col)


def test_row_mapper_invalid_utf8_line_stays_on_decode_path() -> None:
    raw = b"a\xffb"
    mapper = ts_runtime._RowMapper(raw)
    for col in range(0, len(raw) + 1):
        assert mapper.to_char(col) == ts_runtime._to_char(raw, col)


def test_row_mapper_memoizes_repeated_endpoints() -> None:
    mapper = ts_runtime._RowMapper("abcdef".encode("utf-8"))
    assert mapper.to_char(3) == 3
    assert mapper._seen == {3: 3}
    assert mapper.to_char(3) == 3
    assert mapper._seen == {3: 3}


@_python_skip
def test_parser_is_reused_across_tokenize_calls() -> None:
    """One Parser per loaded language, reused instead of rebuilt."""
    ts_runtime._PARSERS.clear()
    try:
        first = ts_runtime.tokenize_document(["x = 1\n"], "py")
        assert ts_runtime._PARSERS
        parser = next(iter(ts_runtime._PARSERS.values()))
        second = ts_runtime.tokenize_document(["y = 2\n"], "py")
        assert next(iter(ts_runtime._PARSERS.values())) is parser
        assert len(ts_runtime._PARSERS) == 1
        assert first and second  # both calls produced token lists
    finally:
        ts_runtime._PARSERS.clear()


# --- capture clipping -------------------------------------------------------


@dataclass
class _Point:
    row: int
    column: int


@dataclass
class _Node:
    """Minimal stand-in for a tree-sitter node's point geometry."""

    start_point: _Point
    end_point: _Point


def _clip(node: _Node, lines: list[str]) -> list[tuple[int, int, int]]:
    return list(
        ts_runtime._clip_to_rows(
            cast(ts_runtime._TsNode, node),
            lines,
            [line.encode("utf-8") for line in lines],
        )
    )


def test_single_line_node() -> None:
    assert _clip(_Node(_Point(0, 0), _Point(0, 3)), ["abc"]) == [(0, 0, 3)]


def test_multiline_node_fills_inner_rows() -> None:
    node = _Node(_Point(0, 1), _Point(2, 1))
    assert _clip(node, ["ab", "cd", "ef"]) == (
        [(0, 1, 2), (1, 0, 2), (2, 0, 1)]
    )


def test_node_starting_past_document_end_is_dropped() -> None:
    node = _Node(_Point(3, 0), _Point(4, 0))
    assert _clip(node, ["a", "b"]) == []


def test_node_ending_past_document_end_is_clamped() -> None:
    # Tree built before the document shrank: the tail clips to the last row.
    node = _Node(_Point(0, 0), _Point(5, 10))
    assert _clip(node, ["ab", "cd"]) == [(0, 0, 2), (1, 0, 2)]


# --- per-row token layout ---------------------------------------------------


def test_empty_intervals_produce_no_tokens() -> None:
    assert ts_runtime._tokens_for_row([], 5) == []


def test_single_span() -> None:
    assert ts_runtime._tokens_for_row([(0, 3, "keyword")], 5) == (
        [Token(0, 3, "keyword")]
    )


def test_nested_span_inner_wins_and_gaps_keep_outer_kind() -> None:
    tokens = ts_runtime._tokens_for_row(
        [(0, 6, "string"), (2, 4, "keyword")], 6
    )
    assert tokens == [
        Token(0, 2, "string"),
        Token(2, 4, "keyword"),
        Token(4, 6, "string"),
    ]


def test_adjacent_same_kind_runs_are_merged() -> None:
    assert ts_runtime._tokens_for_row([(0, 2, "x"), (2, 4, "x")], 4) == (
        [Token(0, 4, "x")]
    )


def test_adjacent_different_kinds_stay_separate() -> None:
    assert ts_runtime._tokens_for_row([(0, 2, "a"), (2, 4, "b")], 4) == (
        [Token(0, 2, "a"), Token(2, 4, "b")]
    )


def test_spans_are_clipped_to_line_bounds() -> None:
    assert ts_runtime._tokens_for_row([(-3, 2, "a"), (4, 99, "b")], 5) == (
        [Token(0, 2, "a"), Token(4, 5, "b")]
    )


def test_zero_length_span_is_dropped() -> None:
    assert ts_runtime._tokens_for_row([(2, 2, "a"), (0, 1, "b")], 5) == (
        [Token(0, 1, "b")]
    )


def test_unsorted_input_comes_out_position_sorted() -> None:
    tokens = ts_runtime._tokens_for_row(
        [(4, 5, "a"), (0, 2, "b")], 5
    )
    assert [token.start for token in tokens] == [0, 4]


# --- degrade paths ----------------------------------------------------------


def test_empty_document_returns_no_rows() -> None:
    # Even a resolvable language on zero lines returns an empty result.
    assert ts_backend.tokenize_document([], "py") == []


def test_unknown_filetype_is_plain_text_per_line() -> None:
    assert ts_backend.tokenize_document(["a", "bb"], "not_a_language_xyz") == (
        [[], []]
    )


# --- cross-module invariants ------------------------------------------------


def test_capture_map_targets_are_valid_token_kinds() -> None:
    invalid = set(ts_langs.DEFAULT_CAPTURE_MAP.values()) - set(SYNTAX_KINDS)
    assert invalid == set()


def test_builtin_packs_ship_a_query_file() -> None:
    for name in ts_langs.BUILTIN_PACKS:
        query = ts_langs.QUERIES_DIR / f"{name}.scm"
        assert query.is_file(), f"missing bundled query {query}"


#: ``@name`` in a query source; the trailing boundary keeps ``@name.foo``
#: (dotted capture names) intact.
_CAPTURE_RE = re.compile(r"@([A-Za-z_][\w.]*)")


#: ``(#eq? @a "b")`` style predicates: the captures inside them are ordinary
#: captures, but a predicate argument may hold a literal that looks like one.
_PREDICATE_RE = re.compile(r"\(#[^()]*\)")
_STRING_LITERAL_RE = re.compile(r"\"[^\"]*\"|'[^']*'")


def _capture_names_in(text: str) -> set[str]:
    """Capture names in one query source, ignoring ``;`` comment lines.

    Predicate tails and string literals are stripped first -- ``(#eq? @a
    "@b")`` mentions a name that is not a capture at all, and flagging it
    would be a false positive on any predicate line.
    """
    names: set[str] = set()
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(";"):
            continue
        cleaned = _STRING_LITERAL_RE.sub('""', _PREDICATE_RE.sub(" ", stripped))
        names.update(_CAPTURE_RE.findall(cleaned))
    return names


def _query_capture_names() -> dict[str, set[str]]:
    """Capture names per bundled query file.

    Deliberately dependency-free: a grammar-pack install is not required, so
    the invariant still holds in a regex-only checkout.
    """
    return {
        scm.stem: _capture_names_in(scm.read_text(encoding="utf-8"))
        for scm in sorted(ts_langs.QUERIES_DIR.glob("*.scm"))
    }


def test_bundled_queries_only_use_registered_captures() -> None:
    # An unregistered capture name is dropped by the backend (``kind is None``),
    # so the span renders with the default foreground -- a silent failure that
    # no per-language sample test can catch when its grammar pack is absent.
    for stem, names in _query_capture_names().items():
        unregistered = names - set(ts_langs.DEFAULT_CAPTURE_MAP)
        assert unregistered == set(), f"{stem}.scm uses unregistered {unregistered}"


def test_markdown_heading_and_fence_language_are_registered() -> None:
    # The two markdown captures that regressed once: the heading markers and
    # the fence info string (the ```py language tag).
    names = _query_capture_names()["markdown"]
    assert "heading" in names
    assert "builtin" in names


def test_builtin_packs_match_packaging_manifests() -> None:
    # BUILTIN_PACKS, the [ts] extra and PyInstaller's _TS_PACKAGES are three
    # copies of one list, previously kept in sync by a prose comment.  They
    # must agree: a grammar missing from the extra is uninstallable, and one
    # missing from _TS_PACKAGES is invisible in a frozen build.
    root = Path(__file__).resolve().parents[1]
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    extras = pyproject["project"]["optional-dependencies"]
    ts_extra = cast(list[str], extras["ts"])
    dev_extra = cast(list[str], extras["dev"])

    def modules(requirements: list[str]) -> set[str]:
        names: set[str] = set()
        for requirement in requirements:
            base = re.split(r"[<>=!~\[; ]", requirement.strip(), maxsplit=1)[0]
            names.add(base.replace("-", "_"))
        return names

    common_src = (root / "pack" / "_common.py").read_text(encoding="utf-8")
    tuple_body = re.search(
        r"_TS_PACKAGES[^=]*=\s*\(([^)]*)\)", common_src, re.DOTALL
    )
    assert tuple_body is not None, "pack/_common.py lost its _TS_PACKAGES tuple"
    pack_modules = set(re.findall(r'"([\w.]+)"', tuple_body.group(1)))

    assert modules(ts_extra) == pack_modules
    # ``dev`` is a superset: it adds the test/type tooling on top of [ts].
    assert pack_modules <= modules(dev_extra)
    # Every pack a language needs, and nothing else (xml/xaml share one module,
    # hence the set comparison rather than equal counts).
    assert set(ts_langs.BUILTIN_PACKS.values()) == pack_modules - {"tree_sitter"}


def test_same_span_tie_break_is_a_total_order_over_bindable_kinds() -> None:
    # "Deterministic" is only true if no two kinds share a rank: an equal-rank
    # pair would fall back to the dict order of QueryCursor.captures(), which
    # is exactly the non-determinism the table removes.
    ranks = ts_runtime._KIND_RANK
    assert len(set(ranks.values())) == len(ranks)
    # Every kind a bundled query can bind is ranked, and every rank is a kind
    # SYNTAX_KINDS actually knows.
    bound = {
        ts_langs.DEFAULT_CAPTURE_MAP[name]
        for names in _query_capture_names().values()
        for name in names
        if name in ts_langs.DEFAULT_CAPTURE_MAP
    }
    assert bound <= set(ranks)
    assert set(ranks) <= set(SYNTAX_KINDS)
    assert ts_runtime._KIND_RANK_OTHER == len(ts_runtime._KIND_PRECEDENCE)
    # A pseudo-class name is a type, not a member access: 'type' must outrank
    # the 'property' catch-all or CSS ':hover' silently changes color.
    assert ranks["type"] < ranks["property"] < ranks["string"]


def test_capture_scan_ignores_predicates_and_string_literals() -> None:
    # "(#eq? @a \"@b\")" mentions a name that is not a capture; flagging it
    # would make the registration guard cry wolf on any predicate line.
    found = _capture_names_in('((identifier) @var (#eq? @var "@not_a_capture"))')
    assert "var" in found
    assert "not_a_capture" not in found
    # A real capture in a comment or a literal stays invisible, too.
    assert _capture_names_in("; @nope\n") == set()
    assert _capture_names_in('(string) @string ; "@nope"') == {"string"}


def test_same_span_captures_resolve_by_kind_precedence() -> None:
    # Bundled queries keep a wide catch-all next to a narrow capture (a query
    # cannot express "not a call"); the winner must not depend on the dict
    # order of QueryCursor.captures(), which py-tree-sitter does not document.
    # The intervals carry *kinds*: capture_map has already folded
    # function.call / function.method onto "function" by then.
    both = [(0, 3, "function"), (0, 3, "property")]
    assert [t.kind for t in ts_runtime._tokens_for_row(both, 3)] == ["function"]
    # ... and the same answer whichever way the candidates arrive.
    assert [t.kind for t in ts_runtime._tokens_for_row(both[::-1], 3)] == [
        "function"
    ]
    # A kind outside the table can only come from an extension capture_map; it
    # shares the last rank rather than silently outranking a bundled kind.
    unknown = [(0, 3, "totally_custom"), (0, 3, "property")]
    assert [t.kind for t in ts_runtime._tokens_for_row(unknown, 3)] == ["property"]


def test_builtin_grammar_coverage_matches_the_documented_counts() -> None:
    # Six docs say "30 built-in languages, 25 of them parser-driven, every one
    # except JSONC, INI, Perl, SCSS and LESS".  Pin the relationship rather
    # than the prose: adding a language without a grammar fails here, and the
    # fix is to update the docs and this set together.
    names = set(langdefs.name_to_key())
    without_grammar = names - set(ts_langs.BUILTIN_PACKS)
    assert without_grammar == {"ini", "jsonc", "less", "perl", "scss"}
    assert len(names) == 30
    assert len(names) - len(without_grammar) == 25


def test_scss_and_less_do_not_borrow_the_css_grammar() -> None:
    # They share the CSS word lists but must keep their own language name: the
    # tree-sitter resolver looks a grammar up by LangSpec.name, and a shared
    # "css" name would parse $var / @mixin / // with the CSS grammar.
    for name in ("css", "scss", "less"):
        spec = langdefs.lang_for(name)
        assert spec is not None
        assert spec.name == name
    if has_tree_sitter:
        assert ts_backend.available_for("css")
        assert not ts_backend.available_for("scss")
        assert not ts_backend.available_for("less")


def test_symbol_name_replaces_non_identifier_characters() -> None:
    assert ts_langs._symbol_name("yate shell") == "yate_shell"
    assert ts_langs._symbol_name("MyLang-2!") == "mylang_2_"


# --- registry without tree-sitter -------------------------------------------


def test_availability_follows_the_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ts_langs, "tree_sitter", lambda: None)
    assert not ts_langs.ts_available()
    monkeypatch.setattr(ts_langs, "tree_sitter", lambda: object())
    assert ts_langs.ts_available()


def test_load_entry_points_raise_runtime_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ts_langs, "tree_sitter", lambda: None)
    with pytest.raises(RuntimeError):
        # Dummy payload only exercises the "tree_sitter is not installed"
        # guard, which raises before the language object is ever touched.
        ts_langs.load_language("x", cast(Language, object()), "")
    with pytest.raises(RuntimeError):
        ts_langs.load_language_from_grammar("x", "tree_sitter_x", "")
    with pytest.raises(RuntimeError):
        ts_langs.language_from_shared_library("x.so", "tree_sitter_x")


def test_missing_symbol_error_includes_library_path_and_symbol(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _FakeDll:
        """Loaded shared-library stand-in that exposes no symbols."""

    def fake_cdll(_path: str) -> _FakeDll:
        return _FakeDll()

    monkeypatch.setattr(ts_langs, "tree_sitter", lambda: object())
    monkeypatch.setattr(ts_langs, "ctypes", SimpleNamespace(CDLL=fake_cdll))
    with pytest.raises(RuntimeError) as excinfo:
        ts_langs.language_from_shared_library(
            "fake_grammar.dll", "tree_sitter_missing"
        )
    message = str(excinfo.value)
    assert "fake_grammar.dll" in message
    assert "tree_sitter_missing" in message


def test_unknown_filetype_resolves_to_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ts_langs, "tree_sitter", lambda: None)
    assert ts_langs.resolve("not_registered_language_xyz") is None


def test_failed_load_is_recorded_and_never_retried() -> None:
    with (
        mock.patch.dict(ts_langs._LANGS, {}, clear=True),
        mock.patch.dict(ts_langs._EXT_TO_LANG, {"fl": "fakelang"}, clear=True),
        mock.patch.object(ts_langs, "_FAILED", set[str]()),
        mock.patch.object(
            ts_langs, "_load_builtin", return_value=None
        ) as load,
    ):
        assert ts_langs.resolve("fl") is None
        assert ts_langs.resolve("fl") is None
        load.assert_called_once_with("fakelang")
        assert "fakelang" in ts_langs._FAILED


# --- grammar discovery ------------------------------------------------------


@_ts_skip
def test_missing_pack_raises_value_error() -> None:
    with pytest.raises(ValueError):
        ts_langs.load_language_from_grammar(
            "zzz", "tree_sitter_definitely_missing_xyz", ""
        )


@_ts_skip
def test_missing_shared_library_raises_os_error() -> None:
    library = str(Path("no_such_grammar_dir_xyz") / "zzz.so")
    with pytest.raises(OSError):
        ts_langs.load_language_from_grammar("zzz", library, "")


# --- load_language registration ---------------------------------------------


@_python_skip
def test_extensions_capture_map_and_failure_clearing() -> None:
    import tree_sitter as ts
    import tree_sitter_python

    language = ts.Language(tree_sitter_python.language())
    with (
        mock.patch.dict(ts_langs._LANGS, {}, clear=True),
        mock.patch.dict(ts_langs._EXT_TO_LANG, {}, clear=True),
        mock.patch.object(ts_langs, "_FAILED", {"pytest"}),
        mock.patch.dict(langdefs.languages(), {}, clear=True),
        mock.patch.dict(langdefs.name_to_key(), {}, clear=True),
    ):
        ts_langs.load_language(
            "PyTest",
            language,
            "(comment) @comment\n(string) @string\n",
            capture_map={"comment": "operator"},
            extensions=(".PTL",),
        )

        # the failed-load marker is cleared on success
        assert ts_langs._FAILED == set()
        # names/extensions are normalized to lowercase, dot-stripped keys
        assert "pytest" in ts_langs._LANGS
        assert ts_langs._EXT_TO_LANG["ptl"] == "pytest"
        loaded = ts_langs.resolve(".PTL")
        assert loaded is not None
        assert loaded is ts_langs._LANGS["pytest"]
        # custom mapping overrides the default, defaults otherwise survive
        assert loaded.capture_map["comment"] == "operator"
        assert loaded.capture_map["keyword"] == "keyword"
        # tree-sitter serves the extension, while :set filetype sees it
        assert ts_backend.available_for("ptl")
        assert "ptl" in available_filetypes()
        fallback = langdefs.lang_for("ptl")
        assert fallback is not None
        assert fallback.name == "pytest"


# --- broken built-in packs --------------------------------------------------


@_python_skip
def test_load_language_refuses_a_builtin_pack_name() -> None:
    """An extension may not replace a BUILTIN_PACKS language: load_language
    raises, the registry entry survives untouched, and drop_language is
    still a no-op for the built-in name."""
    import tree_sitter as ts
    import tree_sitter_python

    language = ts.Language(tree_sitter_python.language())
    sentinel = ts_langs._load_builtin("python")
    assert sentinel is not None
    with mock.patch.dict(ts_langs._LANGS, {}, clear=True):
        ts_langs._LANGS["python"] = sentinel
        with pytest.raises(ValueError, match="built-in tree-sitter language"):
            ts_langs.load_language("python", language, "(identifier) @variable")
        assert ts_langs._LANGS["python"] is sentinel
        ts_langs.drop_language("python")
        assert ts_langs._LANGS["python"] is sentinel


@_ts_skip
def test_missing_pack_returns_none_then_caches_the_failure() -> None:
    with (
        mock.patch.dict(ts_langs._LANGS, {}, clear=True),
        mock.patch.object(ts_langs, "_FAILED", set[str]()),
        mock.patch.dict(
            ts_langs.BUILTIN_PACKS,
            {"python": "tree_sitter_pack_missing_xyz"},
        ),
    ):
        assert ts_langs._load_builtin("python") is None
        # resolve() records the failure on first miss ...
        assert ts_langs.resolve("py") is None
        assert "python" in ts_langs._FAILED
        # ... and does not retry the broken grammar on later calls
        with mock.patch.object(ts_langs, "_load_builtin") as load:
            assert ts_langs.resolve("py") is None
            load.assert_not_called()


def test_missing_query_file_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        ts_langs, "QUERIES_DIR", Path("/nonexistent_query_dir_xyz")
    )
    assert ts_langs._load_builtin("python") is None


# --- bridge argument handling -----------------------------------------------


@pytest.fixture
def bridge() -> ext_bridges.SyntaxExtensionBridge:
    """Provide a fresh syntax extension bridge."""
    return ext_bridges.SyntaxExtensionBridge()


def test_query_source_string_is_passed_through(
    bridge: ext_bridges.SyntaxExtensionBridge,
) -> None:
    with mock.patch.object(
        ext_bridges, "load_language_from_grammar"
    ) as loader:
        bridge.register_tree_sitter(
            "lg",
            grammar="tree_sitter_lg",
            extensions=["lg"],
            query="(comment) @comment",
            capture_map={"weird.capture": "comment"},
        )
    loader.assert_called_once()
    args, kwargs = loader.call_args
    assert args[0] == "lg"
    assert args[1] == "tree_sitter_lg"
    assert args[2] == "(comment) @comment"
    assert kwargs["extensions"] == ("lg",)
    assert kwargs["capture_map"] == {"weird.capture": "comment"}


def test_nonexistent_query_path_is_treated_as_source(
    bridge: ext_bridges.SyntaxExtensionBridge,
) -> None:
    query = "no/such/dir_xyz/highlights.scm"
    with mock.patch.object(
        ext_bridges, "load_language_from_grammar"
    ) as loader:
        bridge.register_tree_sitter(
            "lg", grammar="tree_sitter_lg", extensions=["lg"], query=query
        )
    assert loader.call_args.args[2] == query


def test_query_file_path_is_read_before_registration(
    bridge: ext_bridges.SyntaxExtensionBridge, tmp_path: Path
) -> None:
    query_path = tmp_path / "highlights.scm"
    query_path.write_text("(comment) @comment\n", encoding="utf-8")
    with mock.patch.object(
        ext_bridges, "load_language_from_grammar"
    ) as loader:
        bridge.register_tree_sitter(
            "lg",
            grammar="tree_sitter_lg",
            extensions=["lg"],
            query=str(query_path),
        )
    assert loader.call_args.args[2] == "(comment) @comment\n"


def test_runtime_error_propagates_without_tree_sitter(
    bridge: ext_bridges.SyntaxExtensionBridge,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ts_langs, "tree_sitter", lambda: None)
    with pytest.raises(RuntimeError):
        bridge.register_tree_sitter(
            "lg",
            grammar="tree_sitter_lg",
            extensions=["lg"],
            query="(comment) @comment",
        )


# --- incremental session -----------------------------------------------------


def _snapshot(tokens: list[list[Token]]) -> list[list[tuple[int, int, str]]]:
    """Tokens to ``(start, end, kind)`` triples for exact comparison."""
    return [[(t.start, t.end, t.kind) for t in row] for row in tokens]


#: Line pool for the random diff harness: Python syntax covering empty
#: lines, astral / multibyte characters, a very long line and a triple
#: quoted string (the multiline construct a block comment would be).
_POOL: list[str] = [
    "def f():",
    "    return 1",
    "class A:",
    "    pass",
    "",
    "# comment",
    'x = "str"',
    "y = 1  # \U0001f600 \u00e9 \u4e2d",
    "z = " + "a" * 200 + "  # tail",
    'doc = """',
    "inner text",
    '"""',
    "if x:",
    "    y = [1, 2, 3]",
]

_EDIT_CHARS = "abc_xyz01()=\"'# \u00e9\u4e2d\U0001f600\n"


def _random_document(rng: random.Random) -> list[str]:
    return [rng.choice(_POOL) for _ in range(rng.randint(1, 12))]


def _mutate(rng: random.Random, lines: list[str]) -> None:
    """Apply one random edit in place (character, row and jump level)."""
    if not lines:
        lines.append(rng.choice(_POOL))
        return
    row = rng.randrange(len(lines))
    op = rng.randrange(6)
    if op == 0:  # insert a character (a newline splits the line in two)
        char = rng.choice(_EDIT_CHARS)
        if char == "\n":
            lines[row:row] = [lines[row][:1], lines[row][1:]]
        else:
            col = rng.randint(0, len(lines[row]))
            lines[row] = lines[row][:col] + char + lines[row][col:]
    elif op == 1:  # delete a character
        if lines[row]:
            col = rng.randrange(len(lines[row]))
            lines[row] = lines[row][:col] + lines[row][col + 1 :]
    elif op == 2:  # insert a line
        lines.insert(row, rng.choice(_POOL))
    elif op == 3:  # delete a line
        del lines[row]
    elif op == 4:  # replace a whole line
        lines[row] = rng.choice(_POOL)
    else:  # jump edit: replace a random row span (may create multi-region diffs)
        if len(lines) >= 3:
            a, b = sorted((rng.randrange(len(lines)), rng.randrange(len(lines))))
            lines[a : b + 1] = [rng.choice(_POOL) for _ in range(b - a + 1)]


def _assert_incremental_matches_full(
    session: ts_runtime.IncrementalSession, lines: list[str]
) -> None:
    got = session.update(lines, "py")
    want = ts_backend.tokenize_document(lines, "py")
    assert _snapshot(got) == _snapshot(want), f"mismatch for lines {lines!r}"


@_python_skip
def test_incremental_matches_full_reparse_over_random_edits() -> None:
    """Random edit sequences: incremental output == whole-document reparse.

    Every step runs one random edit (character insert/delete, row
    insert/delete, whole-row replace, jump-span replace, or an undo that
    restores the previous line snapshot) and compares the session's tokens
    against a full :func:`tokenize_document` reparse, start/end/kind exact.
    """
    groups = 100_000 if os.environ.get("YATE_TS_DIFF_STRESS") == "1" else 5_000
    rng = random.Random(20260101)
    session = ts_runtime.IncrementalSession("py")
    steps = 0
    # Ten verified steps per sequence: ``groups`` counts steps, not sequences.
    for _ in range(max(1, groups // 10)):
        lines = _random_document(rng)
        history = [list(lines)]
        session.update(lines, "py")
        _assert_incremental_matches_full(session, lines)
        for _ in range(10):
            if rng.randrange(8) == 7 and len(history) > 1:  # undo simulation
                history.pop()
                lines = list(history[-1])
            else:
                _mutate(rng, lines)
                history.append(list(lines))
            _assert_incremental_matches_full(session, lines)
            steps += 1
    # groups counts verified steps: groups // 10 sequences x 10 inner
    # steps each == groups, so the CI budget is a checkable assertion.
    assert steps == groups


@_python_skip
def test_first_and_last_line_edits_match_full_reparse() -> None:
    lines = ["def f():", "    return 1", "# tail"]
    session = ts_runtime.IncrementalSession("py")
    _assert_incremental_matches_full(session, lines)
    lines[0] = "def g():"
    _assert_incremental_matches_full(session, lines)
    lines[-1] = "# tail two"
    _assert_incremental_matches_full(session, lines)


@_python_skip
def test_multi_region_jump_within_limit_matches_full_reparse() -> None:
    lines = ["a = 1", "b = 2", "c = 3", "d = 4", "e = 5"]
    session = ts_runtime.IncrementalSession("py")
    _assert_incremental_matches_full(session, lines)
    # Two disjoint single-row replacements -> two edit regions (<= 4).
    lines[1] = "b2 = 22"
    lines[3] = "d2 = 44"
    _assert_incremental_matches_full(session, lines)


@_python_skip
def test_multi_region_jump_over_limit_falls_back_to_full_reparse() -> None:
    lines = [f"a{i} = {i}" for i in range(12)]
    session = ts_runtime.IncrementalSession("py")
    _assert_incremental_matches_full(session, lines)
    # Six non-adjacent single-row replacements -> more than
    # _MAX_EDIT_REGIONS regions; the session must fall back to a
    # whole-document reparse and stay exact.
    for row in range(0, 12, 2):
        lines[row] = f"row{row} = {row}0"
    full_calls: list[bool] = []
    original_full = ts_runtime.IncrementalSession._full

    def counting_full(
        self: ts_runtime.IncrementalSession,
        lines: list[str],
        filetype: str,
        loaded: ts_langs.LoadedLanguage,
        ts: object,
    ) -> list[list[Token]]:
        full_calls.append(True)
        return original_full(self, lines, filetype, loaded, ts)
    with mock.patch.object(
        ts_runtime.IncrementalSession, "_full", counting_full
    ):
        _assert_incremental_matches_full(session, lines)
    # The over-limit regions genuinely took the whole-document fallback
    # path (not just coincidentally-equal token output).
    assert full_calls == [True]


@_python_skip
def test_double_failure_returns_plain_text() -> None:
    """_update fails, the full reparse fails too -> plain text, no raise.

    Exercises the last-resort branch of :meth:`IncrementalSession.update`:
    while ``_update`` always raises both attempts return one empty token
    list per line, and the failed update still drops the parse tree so the
    session can self-heal afterwards.
    """
    lines = ["def f():", "    return 1"]
    session = ts_runtime.IncrementalSession("py")
    with mock.patch.object(
        ts_runtime.IncrementalSession,
        "_update",
        side_effect=RuntimeError("boom"),
    ):
        assert session.update(lines, "py") == [[], []]
        # Both attempts went through the patched _update and the failure
        # handler still cleared the tree for the next update.
        assert session._tree is None
    # The session self-heals: with the real _update restored, the next
    # update runs the whole-document path and matches a full reparse
    # exactly.
    _assert_incremental_matches_full(session, lines)


@_python_skip
def test_pure_insertions_and_deletions_match_full_reparse() -> None:
    lines = ["a = 1", "b = 2"]
    session = ts_runtime.IncrementalSession("py")
    _assert_incremental_matches_full(session, lines)
    lines.insert(1, "# middle")  # insertion between rows
    _assert_incremental_matches_full(session, lines)
    lines.insert(0, "# top")  # insertion before the first row
    _assert_incremental_matches_full(session, lines)
    lines.append("# tail")  # insertion after the last row
    _assert_incremental_matches_full(session, lines)
    del lines[2]  # deletion between rows
    _assert_incremental_matches_full(session, lines)
    del lines[0]  # deletion of the first row
    _assert_incremental_matches_full(session, lines)
    del lines[-1]  # deletion of the last row
    _assert_incremental_matches_full(session, lines)


@_python_skip
def test_triple_string_boundary_edits_match_full_reparse() -> None:
    lines = ['x = """', "abc", '"""', "y = 1"]
    session = ts_runtime.IncrementalSession("py")
    _assert_incremental_matches_full(session, lines)
    lines[0] = 'x = """ '  # edit on the opening delimiter row
    _assert_incremental_matches_full(session, lines)
    lines[2] = '""" # end'  # edit on the closing delimiter row
    _assert_incremental_matches_full(session, lines)
    lines[1] = "longer inner text"  # edit strictly inside the string
    _assert_incremental_matches_full(session, lines)
    lines.insert(2, "more")  # row insertion inside the string
    _assert_incremental_matches_full(session, lines)


@_python_skip
def test_session_rejects_cross_filetype_reuse_and_self_heals() -> None:
    session = ts_runtime.IncrementalSession("py")
    _assert_incremental_matches_full(session, ["x = 1"])
    # A filetype mismatch takes the whole-document path: an unknown
    # filetype yields plain text, and a later python update rebuilds the
    # state from scratch and stays exact.
    assert session.update(["x = 1"], "not_a_language_xyz") == [[]]
    _assert_incremental_matches_full(session, ["def f():", "    return 2"])


@_python_skip
def test_noop_update_matches_full_reparse() -> None:
    lines = ["def f():", "    return 1"]
    session = ts_runtime.IncrementalSession("py")
    _assert_incremental_matches_full(session, lines)
    # A no-op update (the caller's version gate should prevent this) still
    # returns tokens identical to a full reparse.
    _assert_incremental_matches_full(session, list(lines)) 
