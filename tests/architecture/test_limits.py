"""Size, any/type-ignore and dependency-group budgets."""

from __future__ import annotations

import re
import warnings

from tests.architecture._support import (
    ANY_REGISTRY,
    FUNC_EXEMPT,
    MAX_FUNCTION_LINES,
    NEAR_THRESHOLD_LINES,
    PROJECT,
    RULES,
    SIZE_EXEMPT_BUDGETS,
    SIZE_EXEMPT_FILES,
    SIZE_EXEMPT_LINE_COUNTS,
    TYPE_IGNORE_REGISTRY,
    YATE,
    all_any_annotation_keys,
    long_functions,
    source_files,
    type_ignore_sites,
    size_exemption_violations,
)


def test_source_files_within_size_threshold() -> None:
    """``yate/`` + ``tools/`` sources stay within the A11 size threshold.

    A file beyond :data:`MAX_SOURCE_LINES` lines is a split candidate
    (rules section 3.7): multi-duty files must be split, single-duty long
    files may be registered in :data:`SIZE_EXEMPT_FILES` -- which mirrors
    the rule text, so a wave of big-module-split shrinks both in the same
    change.  The count is the with-blank-lines figure the plan documents
    use (``Get-Content | Measure-Object -Line`` equivalent).  Keys are
    relative to ``yate/`` for product files and to the repository root
    for ``tools/`` files (2026-10-09 closure sweep: the guard used to
    cover ``yate/`` only, leaving ``tools/pack/wiki.py`` unguarded).
    """
    violations = size_exemption_violations()
    assert not violations, violations


def test_size_exemption_line_counts_match_source() -> None:
    """``SIZE_EXEMPT_LINE_COUNTS`` is the single source of measured counts.

    The single-source governance pass (audit IL3XKW M5) removed the rule
    text table: architecture-boundaries.md section 3.7 carries no numbers
    anymore, so this map is the only registry.  Checked both ways -- its key
    set must equal :data:`SIZE_EXEMPT_FILES`, and every value must equal the
    live ``splitlines()`` count of the file.
    """
    assert set(SIZE_EXEMPT_LINE_COUNTS) == set(SIZE_EXEMPT_FILES)
    for key, count in SIZE_EXEMPT_LINE_COUNTS.items():
        path = YATE / key
        assert len(path.read_text(encoding="utf-8").splitlines()) == count, key


def test_size_exemption_growth_within_budget() -> None:
    """Exempt files stay within their authorized size budget (M4 / P2-5).

    The 800-line rule was a compliance target in practice: the exemption map
    could be raised in the same commit that grew the file, and the rule text
    said the >50-line budget was review-enforced with no guard.  Each exempt
    file now carries an authorized ceiling here; shrinking is always fine,
    growth past the ceiling fails.  ``editor.py`` is pinned to its current
    count (M1.3 hard freeze).  Non-exempt files above the observation line
    are reported as a warning -- a complexity signal, not a red build.
    """
    assert set(SIZE_EXEMPT_BUDGETS) == set(SIZE_EXEMPT_FILES)
    over: list[str] = []
    for key, budget in SIZE_EXEMPT_BUDGETS.items():
        count = len((YATE / key).read_text(encoding="utf-8").splitlines())
        if count > budget:
            over.append(f"{key}: {count} > {budget}")
    assert not over, over

    near: list[str] = []
    for path in source_files():
        base = YATE if YATE in path.parents else PROJECT
        key = path.relative_to(base).as_posix()
        if key in SIZE_EXEMPT_FILES:
            continue
        count = len(path.read_text(encoding="utf-8").splitlines())
        if count > NEAR_THRESHOLD_LINES:
            near.append(f"{key}: {count}")
    if near:
        warnings.warn(
            "non-exempt sources above the observation line "
            f"({NEAR_THRESHOLD_LINES}): {', '.join(sorted(near))}",
            stacklevel=1,
        )


def test_functions_within_size_budget() -> None:
    """Functions stay within the function-level budget or are registered.

    File size was guarded, but the largest complexity hotspots lived inside
    single functions (``register_commands`` 536 lines, ``populate`` 321);
    nothing measured them.  The two were split into per-domain registrars
    that keep the single registry entry (R7).  Every remaining body above
    :data:`MAX_FUNCTION_LINES` is registered with a split assessment, and a
    split or shrunk function must drop its entry (no dead exemptions).
    """
    over: list[str] = []
    live: set[str] = set()
    for path in source_files():
        rel = path.relative_to(PROJECT).as_posix()
        for name, lines in long_functions(path):
            if lines <= MAX_FUNCTION_LINES:
                continue
            key = f"{rel}::{name}"
            live.add(key)
            if key not in FUNC_EXEMPT:
                over.append(f"{key}: {lines}")
    assert not over, over
    stale = sorted(set(FUNC_EXEMPT) - live)
    assert not stale, f"split or shrunk functions keep dead exemptions: {stale}"
    for key, reason in FUNC_EXEMPT.items():
        assert len(reason) >= 20, key
        assert reason.isascii(), key


def test_editor_size_exemption_is_registered() -> None:
    """The exemption list is registered in BOTH the rule and the guard set.

    ``editor.py`` entered the set at the macro-replay wave; ``commands.py``
    joined at session-persist wave-3 (plan-d).  Since the single-source
    governance pass (audit IL3XKW M5) neither side keeps a length snapshot:
    the rule section 3.7 exemption list and :data:`SIZE_EXEMPT_FILES` are
    cross-checked in both directions, so either side drifting alone fails.
    """
    assert "editor.py" in SIZE_EXEMPT_FILES
    assert "commands.py" in SIZE_EXEMPT_FILES

    text = RULES.read_text(encoding="utf-8")
    start = text.index("- 豁免名单")
    end = text.index("- 负面清单", start)
    listed = set(re.findall(r"`([a-z_./]+\.py)`", text[start:end]))
    assert listed == set(SIZE_EXEMPT_FILES)


def test_any_annotations_are_registered() -> None:
    """Every annotation-position ``Any`` in ``yate/`` lands in ``ANY_REGISTRY``.

    Wave 6 of any-elimination-plan: ``Any`` is banned by default; the only
    legal positions are the registered N1/N2/N3 symbols -- library handles
    without a type surface (lupa), dynamic module / cross-layer handles the
    layer must not import (tree_sitter, Theme), and plugin pass-through
    shells.  Each registry value must be a non-empty English reason.
    """
    hits = all_any_annotation_keys()
    assert hits <= set(ANY_REGISTRY), sorted(hits - set(ANY_REGISTRY))


def test_any_registry_has_no_dead_entries() -> None:
    """Every ``ANY_REGISTRY`` entry still matches a live annotation position.

    A stale entry means the code moved on but the registration did not --
    the exact comment-drift failure mode the plan documents -- so the
    registry must stay in lockstep with the surviving ``Any`` positions.
    """
    dead = set(ANY_REGISTRY) - all_any_annotation_keys()
    assert dead == set(), sorted(dead)


def test_type_ignores_are_registered() -> None:
    """Every ``# type: ignore`` in ``yate/`` lands in ``TYPE_IGNORE_REGISTRY``.

    Section 3.3 bans suppressions exactly like ``Any``; this guard plus its
    reverse twin give the ban an enforcement surface instead of relying on
    reviewers remembering the rule text (arch-review P1-5).
    """
    hits = type_ignore_sites()
    registered = {tuple(key.split("#", 1)) for key in TYPE_IGNORE_REGISTRY}
    assert hits <= registered, sorted(hits - registered)


def test_type_ignore_registry_has_no_dead_entries() -> None:
    """Every ``TYPE_IGNORE_REGISTRY`` entry still matches a live suppression.

    A stale entry would claim a suppression exists where the code moved on;
    the registry must stay in lockstep with the surviving ignores.
    """
    registered = {tuple(key.split("#", 1)) for key in TYPE_IGNORE_REGISTRY}
    dead = registered - type_ignore_sites()
    assert dead == set(), sorted(dead)


def test_ts_and_dev_grammar_groups_match() -> None:
    """``dev`` and ``ts`` extras declare the identical tree-sitter set (E5).

    The 25-line grammar list used to be duplicated in pyproject.toml with
    only a ``keep in sync`` comment holding the two copies together -- the
    two-place-sync pattern the rule text elsewhere outlaws.  A grammar added
    to one group but not the other fails here.
    """
    import tomllib

    data = tomllib.loads((PROJECT / "pyproject.toml").read_text(encoding="utf-8"))
    optional = data["project"]["optional-dependencies"]

    def grammar_specs(group: str) -> set[str]:
        return {dep for dep in optional[group] if dep.startswith("tree-sitter")}

    dev, ts = grammar_specs("dev"), grammar_specs("ts")
    assert dev == ts, f"dev-only: {sorted(dev - ts)} | ts-only: {sorted(ts - dev)}"
