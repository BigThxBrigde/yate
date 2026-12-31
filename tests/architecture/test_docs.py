"""Documentation and corpus consistency guards."""

from __future__ import annotations

import ast
import re
import tokenize

from tests.architecture._support import (
    HOME_PATH_EXEMPT,
    HOME_PATH_PATTERN,
    INTERNAL_ID_BUDGET,
    NON_ASCII_COMMENT_EXEMPT,
    PRINT_EXEMPT_SITES,
    PROJECT,
    RULES,
    YATE,
    LAYER_RANKS,
    RULE_LINE_ANCHOR_RE,
    URL_PATTERN,
    banned_comment_chars,
    collected_guard_names,
    docstring_site,
    internal_id_sites,
    parsed_tree,
    print_hosts,
    python_files,
    readme_layout_entries,
    readme_layout_violations,
    source_files,
    template_files,
    yate_files,
)


def test_rule_size_exemption_carries_no_line_count_table() -> None:
    """Section 3.7 of the rule keeps no line-count table (M5 anti-regression).

    The measured counts live only in :data:`SIZE_EXEMPT_LINE_COUNTS`; a
    re-introduced ``| file.py | 1234 |`` row in the rule text would fork the
    single source of truth, so any table-shaped count inside the exemption
    section fails here.
    """
    text = RULES.read_text(encoding="utf-8")
    start = text.index("7. **文件体量阈值处置")
    end = text.index("8. **新增 L3 流程模块接入清单", start)
    assert not re.findall(r"\|\s*`[^`]+\.py`\s*\|\s*\d+\s*\|", text[start:end])


def test_layer_ranks_keys_appear_in_rule_text() -> None:
    """Every ``LAYER_RANKS`` key is named in the rule text (arch-review P1-2).

    ``session_snapshot.py`` was registered in the guard tables in December
    2026 yet appeared zero times in the 900-line rule -- the exact
    "guard registered, rule silent" one-way drift the repo already fixed
    once for ``file_manager_flows.py``.  A new layer-rank key without a
    rule-text presence now fails here, which ends that drift class.
    """
    text = RULES.read_text(encoding="utf-8")
    missing = [key for key, _ in LAYER_RANKS if key not in text]
    assert missing == [], f"layer-rank keys absent from architecture-boundaries.md: {missing}"


def test_readme_structure_matches_the_tree() -> None:
    """The README project-layout block mirrors the real ``yate/`` tree (P1-2).

    The block is the repository's only structural guide, and it had drifted
    for several waves: it still named the deleted ``completion.py``, used a
    ``*_flows.py`` glob that never described the ``flows/`` package, and
    omitted seven real root modules (3,002 lines).  This guard compares the
    two directions -- every listed ``yate/*.py`` / top-level package must
    exist, and every real root module / package must be listed -- for both
    language editions, then asserts the two editions list the same entries.
    A synthetic block proves the check bites on a ghost module.
    """
    readmes = (
        (PROJECT / "README.md", "## Project layout"),
        (PROJECT / "README.zh.md", "## 项目结构"),
    )
    for path, heading in readmes:
        violations = readme_layout_violations(
            path.read_text(encoding="utf-8"), heading
        )
        assert not violations, violations
    parsed = [
        readme_layout_entries(path.read_text(encoding="utf-8"), heading)
        for path, heading in readmes
    ]
    assert parsed[0] == parsed[1], "README.md and README.zh.md layout entries diverge"

    synthetic = (
        "## Project layout\n\n```\nyate/\n"
        "  ghost_module.py  # does not exist\n"
        "```\n"
    )
    violations = readme_layout_violations(synthetic, "## Project layout")
    assert any("ghost_module.py" in item for item in violations), violations


def test_rule_docs_cite_symbols_not_line_numbers() -> None:
    """Rule documents use ``path.py::Symbol`` references, not ``path.py:NN``.

    Line-number anchors are hand-copied coordinates with no guard able to
    keep them attached to the symbol they claim; the one live example in
    ``python-coding-style.md`` had drifted 28 lines.  Rewriting to a symbol
    name makes the reference survive code movement, and this guard keeps a
    future ``file:NN`` from being reintroduced (arch-review P2-12).
    """
    offenders: list[str] = []
    for root in (PROJECT / ".trae" / "rules", PROJECT / "docs" / "architecture"):
        for path in sorted(root.glob("*.md")):
            for lineno, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), start=1
            ):
                if RULE_LINE_ANCHOR_RE.search(line):
                    offenders.append(
                        f"{path.relative_to(PROJECT).as_posix()}:{lineno}"
                    )
    assert not offenders, offenders


def test_rule_guard_table_covers_collected_cases() -> None:
    """The rule-text guard table and the live tests stay in lockstep (P1-1).

    The section 6 table is the human index of the enforcement surface; hand-
    written counts drifted from reality six times before (49 vs 51, 6/7 vs 8,
    31 vs 51).  Instead of re-deriving numbers, this guard compares the table
    row names against the ``test_*`` functions actually collected from the
    guard package (both directions) and pins the row numbering to be
    gap-free, so a guard added without its rule row -- or a row without a
    guard -- fails.
    """
    text = RULES.read_text(encoding="utf-8")
    start = text.index("## 六、防回归")
    end = text.index("架构测试失败 = 阻塞合并", start)
    rows = re.findall(r"\|\s*(\d+)\s*\|\s*`([A-Za-z_][\w]*)`\s*\|", text[start:end])
    table_names = {name for _, name in rows}
    table_ids = [int(num) for num, _ in rows]
    live = collected_guard_names()
    assert table_names == live, (
        f"guards missing from the table: {sorted(live - table_names)} | "
        f"table rows without a guard: {sorted(table_names - live)}"
    )
    assert table_ids == list(range(1, len(table_ids) + 1)), (
        "guard-table numbering must be gap-free from 1"
    )


def test_comments_and_docstrings_stay_ascii() -> None:
    """Code comments and docstrings stay English (misc-rules section 4).

    Code -- including the templates shipped in the package -- is distributed
    to an international audience, so a stray CJK glyph or fullwidth bracket
    in a ``#`` comment or a docstring is a defect no other gate catches.
    The scan covers ``yate/``, ``tools/`` and ``tests/``.

    Only comments and docstrings are read: a non-ASCII *string literal* is
    test data (a cell width fixture, a key chord), not documentation, and
    stays allowed.  Existing sites that deliberately quote a rule section
    number, a generated marker, or observed evidence are registered in
    :data:`NON_ASCII_COMMENT_EXEMPT`; new ones must be reworded instead.
    """
    offenders: list[str] = []
    for path in [*python_files(), *template_files()]:
        rel = path.relative_to(PROJECT).as_posix()
        with path.open("rb") as handle:
            for token in tokenize.tokenize(handle.readline):
                if token.type is not tokenize.COMMENT:
                    continue
                banned = banned_comment_chars(token.string)
                if not banned:
                    continue
                exempt_key = f"<module>:{token.start[0]}"
                if (rel, exempt_key) in NON_ASCII_COMMENT_EXEMPT:
                    continue
                offenders.append(f"{rel}:{token.start[0]} comment {banned}")

        tree = parsed_tree(path)
        for node in ast.walk(tree):
            if not isinstance(
                node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
            ):
                continue
            docstring = ast.get_docstring(node, clean=False)
            if not docstring:
                continue
            banned = banned_comment_chars(docstring)
            if not banned:
                continue
            site = docstring_site(node)
            if site is None:
                continue
            lineno, name = site
            if (rel, name) in NON_ASCII_COMMENT_EXEMPT:
                continue
            offenders.append(f"{rel}:{lineno} docstring {name} {banned}")

    assert not offenders, offenders


def test_no_new_internal_process_ids_in_comments() -> None:
    """Comments explain behaviour, not the private process that made them.

    ``yate/`` and ``tools/`` carried 170 review/audit/wave/issue markers in
    comments and docstrings (review P2-9), tying shipped source to a
    governance corpus that is archived and never distributed.  New or edited
    code must not add one: each file has a frozen budget here and may only
    shrink it.  A file cleaned to zero must drop its entry (no dead budgets).
    """
    actual: dict[str, int] = {}
    for path in source_files():
        key = path.relative_to(PROJECT).as_posix()
        count = internal_id_sites(path)
        if count:
            actual[key] = count
    grown = [
        f"{key}: {count} > budget {INTERNAL_ID_BUDGET.get(key, 0)}"
        for key, count in actual.items()
        if count > INTERNAL_ID_BUDGET.get(key, 0)
    ]
    assert not grown, grown
    stale = sorted(set(INTERNAL_ID_BUDGET) - set(actual))
    assert not stale, f"cleaned files keep dead budget entries: {stale}"

#: A relative test-file reference embedded in a tool string literal.
_TEST_PATH_RE: re.Pattern[str] = re.compile(
    r"\btests/[A-Za-z0-9_/]+test_[A-Za-z0-9_]+\.py\b"
)


def test_tool_test_path_literals_exist() -> None:
    """Every ``tests/...`` literal in tool code names a file on disk.

    The release version gate shells out to a specific test file; the package
    reorganisation moved it under ``tests/widgets/`` and nothing caught the
    stale literal because the release tests monkeypatched the runner.  Tool
    test paths are executed in release and CI flows, so each literal must
    resolve (comments and docstrings are not scanned: only real string
    constants that can reach a subprocess).
    """
    stale: list[str] = []
    for path in sorted((PROJECT / "tools").rglob("*.py")):
        for node in ast.walk(parsed_tree(path)):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for match in _TEST_PATH_RE.findall(node.value):
                    if not (PROJECT / match).is_file():
                        stale.append(
                            f"{path.relative_to(PROJECT).as_posix()}: {match}"
                        )
    assert not stale, stale


def test_no_debug_prints_in_library_modules() -> None:
    """``print()`` is banned outside the modules whose job is CLI output.

    ``python-coding-style.md`` 4.6 requires every runtime log line to go
    through :mod:`yate.logs`' tracing service, so a stray ``print()`` in a
    library module would bypass both the ``YATE_TRACE`` switch and the
    devtools bridge (R12) and corrupt the TUI.  Three modules legitimately
    own stdout/stderr output -- the CLI front door and the two reporting
    helpers -- and they are exempted by module path plus function name so a
    new ``print()`` anywhere else, including inside those files, still
    fails.  ``tools/`` is not scanned: every subpackage there is a
    build/release CLI whose ``print`` calls *are* the product output.
    """
    offenders: list[str] = []
    for path in yate_files():
        rel = path.relative_to(YATE).as_posix()
        allowed = PRINT_EXEMPT_SITES.get(rel, frozenset())
        for lineno, host in print_hosts(path):
            if host not in allowed:
                offenders.append(f"{rel}:{lineno} print() in {host}()")
    assert not offenders, (
        "print() outside the stdout-owning modules bypasses the tracing "
        "service (python-coding-style 4.6) and the YATE_TRACE switch; use "
        f"log = tracing.get_logger(__name__), or register the host in "
        f"PRINT_EXEMPT_SITES: {offenders}"
    )


def test_no_machine_local_home_paths_in_sources() -> None:
    """Source files carry no absolute path into the author's home directory.

    ``doc-conventions.md`` section 5 bans leaking real local paths, because a
    hard-coded ``D:\\Programming\\...`` interpreter or worktree path stops
    working for the next reader and can expose a private directory layout.
    Markdowns are migrating gradually (the rule itself says existing documents
    are *not* swept in a special campaign), so the guard covers the surface
    that changes most often: ``yate/``, ``tools/`` and ``tests/``.

    Only home-directory paths are rejected -- see :data:`HOME_PATH_PATTERN`
    for why ``C:\\Windows`` or a ``/tmp`` example stay allowed.  URLs are
    stripped first so a link like ``https://host/home/user`` is not
    false-positived by its path segment.
    """
    offenders: list[str] = []
    for path in python_files():
        rel = path.relative_to(PROJECT).as_posix()
        for lineno, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            hit = HOME_PATH_PATTERN.search(URL_PATTERN.sub("", line))
            if hit is None or (rel, lineno) in HOME_PATH_EXEMPT:
                continue
            offenders.append(f"{rel}:{lineno} {hit.group()}")
    assert not offenders, (
        "absolute home-directory paths leak the author's machine layout "
        "(doc-conventions section 5); use a repo-relative path, an env var, "
        f"or register the site in HOME_PATH_EXEMPT: {offenders}"
    )
