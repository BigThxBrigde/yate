"""Headless tests for the L0 diff engine (yate.editor_core.diff).

Pure-function coverage: hunk boundaries (half-open), the autojunk trap,
row alignment, intra-line character ranges, 3-way merge region
classification and the ``hunk_replacement`` triples that must align with
``TextBuffer.replace_range``.  No fixtures needed -- every case calls the
engine directly.

Run with:  python -m pytest tests/core/test_editor_core_diff.py -q
"""

from __future__ import annotations

import difflib
import random
from collections.abc import Callable, Sequence
from typing import cast

import pytest

import yate.editor_core.diff as diff_module
from yate.editor_core.buffer import TextBuffer
from yate.editor_core.diff import (
    DiffHunk,
    MergeRegion,
    diff3_regions,
    diff_lines,
    diff_words,
    hunk_replacement,
    merge_spans_reference,
    side_span_reference,
)

type SideSpanCursor = Callable[
    [Sequence[tuple[str, int, int, int, int]], int, int, int],
    tuple[tuple[int, int], int],
]
type TouchedCursor = Callable[
    [list[tuple[int, int]], int, int, int],
    tuple[bool, int],
]


def test_diff_words_long_line_returns_whole_line_ranges(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Beyond the cap the O(n*m) matcher is never entered."""

    def boom(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("long lines must not reach SequenceMatcher")

    monkeypatch.setattr(diff_module.difflib, "SequenceMatcher", boom)
    a = "a" * (diff_module.MAX_DIFF_WORD_CHARS + 1)
    b = "b" * (diff_module.MAX_DIFF_WORD_CHARS + 1)
    assert diff_words(a, b) == ([(0, len(a))], [(0, len(b))])


def test_diff_words_short_line_keeps_character_ranges() -> None:
    """Short lines keep the pre-cap intra-line highlight semantics."""
    a_ranges, b_ranges = diff_words("hello world", "hello there")
    assert a_ranges and b_ranges
    assert a_ranges != [(0, 11)] and b_ranges != [(0, 11)]


def test_diff_words_cap_counts_tab_expanded_columns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The cap is the rendered width, not the character count (review M7)."""

    def boom(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("over-wide lines must not reach SequenceMatcher")

    monkeypatch.setattr(diff_module.difflib, "SequenceMatcher", boom)
    # 70 tabs render as 560 columns: past the cap although only 70 chars.
    a = "\t" * 70
    b = "\t" * 69 + "x"
    assert diff_words(a, b) == ([(0, len(a))], [(0, len(b))])


def test_diff_words_cap_counts_wide_characters() -> None:
    """A CJK-dense line hits the cap at half the character count."""
    a = "\u4e00" * (diff_module.MAX_DIFF_WORD_CHARS // 2 + 1)
    b = "\u4e00" * (diff_module.MAX_DIFF_WORD_CHARS // 2) + "x"
    assert len(a) <= diff_module.MAX_DIFF_WORD_CHARS  # chars alone would pass
    assert diff_words(a, b) == ([(0, len(a))], [(0, len(b))])


def test_diff_words_tab_line_within_cap_still_matches_characters() -> None:
    """A tab line under the column cap keeps the intra-line matcher path."""
    a = "\t" * 10 + "foo"
    b = "\t" * 10 + "bar"
    a_ranges, b_ranges = diff_words(a, b)
    assert a_ranges and b_ranges
    assert a_ranges != [(0, len(a))] and b_ranges != [(0, len(b))]


# --- diff_lines -------------------------------------------------------------


def test_diff_lines_identical_inputs_yields_no_hunks() -> None:
    result = diff_lines(["a", "b"], ["a", "b"])
    assert result.hunks == []
    assert result.a_lines == 2
    assert result.b_lines == 2


def test_diff_lines_replace_hunk_bounds_are_half_open() -> None:
    result = diff_lines(["a", "x", "c"], ["a", "y", "c"])
    assert len(result.hunks) == 1
    hunk = result.hunks[0]
    assert hunk.kind == "replace"
    assert (hunk.a_start, hunk.a_end) == (1, 2)
    assert (hunk.b_start, hunk.b_end) == (1, 2)


def test_diff_lines_insert_yields_b_side_only_hunk() -> None:
    result = diff_lines(["a"], ["a", "new"])
    assert len(result.hunks) == 1
    hunk = result.hunks[0]
    assert hunk.kind == "insert"
    assert hunk.a_start == hunk.a_end == 1
    assert (hunk.b_start, hunk.b_end) == (1, 2)


def test_diff_lines_delete_yields_a_side_only_hunk() -> None:
    result = diff_lines(["a", "gone"], ["a"])
    assert len(result.hunks) == 1
    hunk = result.hunks[0]
    assert hunk.kind == "delete"
    assert (hunk.a_start, hunk.a_end) == (1, 2)
    assert hunk.b_start == hunk.b_end == 1


def test_diff_lines_autojunk_disabled_on_long_inputs() -> None:
    # 300 highly-repeated lines (each one appears 5 times > the popular
    # threshold) plus one modified line: with the default autojunk the
    # repeated lines are dropped as junk and the hunk wrongly swallows
    # half the file (measured: bounds become (150, 301)).
    base = ["L%d" % i for i in range(60)] * 5
    a = base[:150] + ["MID-A"] + base[150:]
    b = base[:150] + ["MID-B"] + base[150:]
    result = diff_lines(a, b)
    assert len(result.hunks) == 1
    hunk = result.hunks[0]
    assert hunk.kind == "replace"
    assert (hunk.a_start, hunk.a_end) == (150, 151)
    assert (hunk.b_start, hunk.b_end) == (150, 151)


# --- DiffResult.align -------------------------------------------------------


def test_align_maps_equal_rows_and_changed_rows() -> None:
    result = diff_lines(["a", "x", "c"], ["a", "y", "c"])
    assert result.align(0) == 0
    assert result.align(2) == 2
    assert result.align(1) == 1  # changed row anchors to the hunk's b_start


def test_align_rejects_out_of_range_rows() -> None:
    """Negative rows and ``a_lines`` (past the last) raise IndexError
    instead of silently wrapping through the underlying tuple index."""
    result = diff_lines(["a", "b"], ["a", "b"])
    with pytest.raises(IndexError):
        result.align(-1)
    with pytest.raises(IndexError):
        result.align(result.a_lines)


# --- diff_words -------------------------------------------------------------


def test_diff_words_returns_char_ranges_for_changed_spans() -> None:
    # Character-level matcher: "foo ba" matches, only "r" vs "z" differs.
    a_ranges, b_ranges = diff_words("foo bar", "foo baz")
    assert (6, 7) in a_ranges
    assert (6, 7) in b_ranges
    for start, end in [*a_ranges, *b_ranges]:
        assert 0 <= start < end <= 7


def test_diff_words_identical_lines_yield_empty_ranges() -> None:
    a_ranges, b_ranges = diff_words("same", "same")
    assert a_ranges == []
    assert b_ranges == []


# --- diff3_regions ----------------------------------------------------------


def test_diff3_regions_classifies_conflict_on_overlapping_edits() -> None:
    regions = diff3_regions(["1", "2", "3"], ["1", "2L", "3"], ["1", "2R", "3"])
    conflicts = [region for region in regions if region.kind == "conflict"]
    assert len(conflicts) == 1
    assert (conflicts[0].base_start, conflicts[0].base_end) == (1, 2)


def test_diff3_regions_classifies_disjoint_changes_independent() -> None:
    regions = diff3_regions(["1", "2", "3"], ["1L", "2", "3"], ["1", "2", "3R"])
    assert [region.kind for region in regions] == ["local", "same", "remote"]


def test_diff3_regions_identical_changes_are_both_kind() -> None:
    regions = diff3_regions(["1", "2", "3"], ["1", "2X", "3"], ["1", "2X", "3"])
    kinds = [region.kind for region in regions]
    assert "both" in kinds
    assert "conflict" not in kinds


def test_diff3_regions_reports_a_local_insertion_at_start() -> None:
    """A one-sided pure insertion at line 0 yields a zero-length base span."""
    regions = diff3_regions(["1", "2", "3"], ["L", "1", "2", "3"], ["1", "2", "3"])
    local = [region for region in regions if region.kind == "local"]
    assert len(local) == 1
    region = local[0]
    assert region.base_start == region.base_end == 0
    assert (region.local_start, region.local_end) == (0, 1)


def test_diff3_regions_reports_a_remote_insertion_in_the_middle() -> None:
    """A one-sided pure insertion mid-file yields a zero-length base span."""
    regions = diff3_regions(["1", "2", "3"], ["1", "2", "3"], ["1", "R", "2", "3"])
    remote = [region for region in regions if region.kind == "remote"]
    assert len(remote) == 1
    region = remote[0]
    assert region.base_start == region.base_end == 1
    assert (region.remote_start, region.remote_end) == (1, 2)


def test_diff3_regions_reports_an_insertion_at_end_of_file() -> None:
    """A one-sided pure insertion at EOF yields a zero-length base span."""
    regions = diff3_regions(["1", "2", "3"], ["1", "2", "3", "L"], ["1", "2", "3"])
    local = [region for region in regions if region.kind == "local"]
    assert len(local) == 1
    region = local[0]
    assert region.base_start == region.base_end == 3
    assert (region.local_start, region.local_end) == (3, 4)


def test_diff3_regions_keeps_zero_length_insertion_semantics() -> None:
    """Zero-length base spans keep their exact region shape (the six
    insertion/conflict/disjoint/identical tests above stay unchanged)."""
    regions = diff3_regions(["1", "2", "3"], ["1", "2", "3", "L"], ["1", "2", "3"])
    assert regions == [
        MergeRegion("same", 0, 3, 0, 3, 0, 3),
        MergeRegion("local", 3, 3, 3, 4, 3, 3),
    ]


# --- diff3_regions: cursor implementation vs reference -----------------------


def _reference_diff3_regions(
    base: Sequence[str],
    local: Sequence[str],
    remote: Sequence[str],
) -> list[MergeRegion]:
    """Verbatim copy of the pre-cursor ``diff3_regions`` classification.

    The side-span mapping goes through the preserved reference helper
    (byte-for-byte the old implementation), so the oracle reproduces the
    old behavior exactly.
    """
    local_ops = difflib.SequenceMatcher(a=base, b=local, autojunk=False).get_opcodes()
    remote_ops = difflib.SequenceMatcher(a=base, b=remote, autojunk=False).get_opcodes()
    local_changed = [(i1, i2) for tag, i1, i2, _j1, _j2 in local_ops if tag != "equal"]
    remote_changed = [(i1, i2) for tag, i1, i2, _j1, _j2 in remote_ops if tag != "equal"]

    def classify(base_start: int, base_end: int) -> MergeRegion:
        local_start, local_end = side_span_reference(local_ops, base_start, base_end)
        remote_start, remote_end = side_span_reference(remote_ops, base_start, base_end)
        # Zero-length base spans (pure insertions) use point containment:
        # an insertion point inside a changed span means the side touched
        # the region, so a one-sided insertion classifies as local/remote
        # instead of "same" (diffview needs the span to tint the line).
        if base_start == base_end:
            local_touched = any(
                s <= base_start < e for s, e in local_changed
            ) or any(s == base_start for s, _end in local_changed)
            remote_touched = any(
                s <= base_start < e for s, e in remote_changed
            ) or any(s == base_start for s, _end in remote_changed)
        else:
            local_touched = any(s < base_end and e > base_start for s, e in local_changed)
            remote_touched = any(s < base_end and e > base_start for s, e in remote_changed)
        if local_touched and remote_touched:
            identical = list(local[local_start:local_end]) == list(
                remote[remote_start:remote_end]
            )
            kind = "both" if identical else "conflict"
        elif local_touched:
            kind = "local"
        elif remote_touched:
            kind = "remote"
        else:
            kind = "same"
        return MergeRegion(
            kind=kind,
            base_start=base_start,
            base_end=base_end,
            local_start=local_start,
            local_end=local_end,
            remote_start=remote_start,
            remote_end=remote_end,
        )

    regions: list[MergeRegion] = []
    cursor = 0
    for merged_start, merged_end in merge_spans_reference(
        [*local_changed, *remote_changed]
    ):
        if cursor < merged_start:
            regions.append(classify(cursor, merged_start))
        regions.append(classify(merged_start, merged_end))
        cursor = merged_end
    if cursor < len(base):
        regions.append(classify(cursor, len(base)))
    return regions


def _generated_triples() -> list[tuple[list[str], list[str], list[str]]]:
    """Build 100 deterministic base/local/remote line-sequence triples.

    A handcrafted prefix pins the corner cases (empty sequences, pure
    insertions at 0 / middle / end, deletions, overlapping edits,
    identical edits); the seeded remainder adds broad random coverage
    including empty bases and both-sides edits.
    """
    rng = random.Random(20261120)
    triples: list[tuple[list[str], list[str], list[str]]] = [
        ([], [], []),
        ([], ["x"], []),
        ([], ["x"], ["y"]),
        (["a", "b", "c"], [], []),
        (["a", "b", "c"], ["a", "b", "c"], ["a", "b", "c"]),
        (["1", "2", "3"], ["L", "1", "2", "3"], ["1", "2", "3"]),
        (["1", "2", "3"], ["1", "2", "3"], ["1", "R", "2", "3"]),
        (["1", "2", "3"], ["1", "2", "3", "L"], ["1", "2", "3"]),
        (["1", "2", "3"], ["1", "3"], ["1", "2", "3"]),
        (["1", "2", "3", "4"], ["1", "2L", "3", "4"], ["1", "2R", "3X", "4"]),
        (["1", "2", "3"], ["1", "2X", "3"], ["1", "2X", "3"]),
    ]

    def mutate(seq: list[str]) -> list[str]:
        out = list(seq)
        for _ in range(rng.randrange(0, 4)):
            op = rng.randrange(0, 3)
            if op == 0 or not out:
                out.insert(rng.randrange(0, len(out) + 1), "n%d" % rng.randrange(10))
            elif op == 1:
                del out[rng.randrange(len(out))]
            else:
                out[rng.randrange(len(out))] = "r%d" % rng.randrange(10)
        return out

    while len(triples) < 100:
        base = ["b%d" % rng.randrange(6) for _ in range(rng.randrange(0, 9))]
        local = mutate(base)
        if rng.random() < 0.2:
            remote = list(local)  # identical edits classify as "both"
        elif rng.random() < 0.3:
            remote = list(base)
        else:
            remote = mutate(base)
        triples.append((base, local, remote))
    return triples


def test_diff3_cursor_classification_matches_reference_for_generated_inputs() -> None:
    """Cursor-based classification is field-by-field identical to the
    old classify + _side_span logic across 100 generated triples (the
    call itself completing doubles as the absence-of-exceptions assert)."""
    for index, (base, local, remote) in enumerate(_generated_triples()):
        assert diff3_regions(base, local, remote) == _reference_diff3_regions(
            base, local, remote
        ), f"triple #{index} diverged: {base=} {local=} {remote=}"


def test_diff3_regions_classify_is_linear_in_region_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Structural linearity: each side's cursor helper runs exactly once
    per region and the quadratic ``_side_span`` rescan path is never
    taken by ``diff3_regions``."""
    base = ["b%d" % i for i in range(800)]
    local = [line if index % 2 else "l%d" % index for index, line in enumerate(base)]
    remote = list(base)  # untouched side: regions split into local + same gaps

    span_cursor_calls = 0
    touched_cursor_calls = 0
    real_span_cursor = cast(
        SideSpanCursor, getattr(diff_module, "_side_span_cursor")
    )
    real_touched_cursor = cast(TouchedCursor, getattr(diff_module, "_touched_cursor"))

    def spy_side_span_cursor(
        ops: Sequence[tuple[str, int, int, int, int]],
        index: int,
        start: int,
        end: int,
    ) -> tuple[tuple[int, int], int]:
        nonlocal span_cursor_calls
        span_cursor_calls += 1
        return real_span_cursor(ops, index, start, end)

    def spy_touched_cursor(
        spans: list[tuple[int, int]],
        index: int,
        start: int,
        end: int,
    ) -> tuple[bool, int]:
        nonlocal touched_cursor_calls
        touched_cursor_calls += 1
        return real_touched_cursor(spans, index, start, end)

    def forbidden_rescan(*_args: object) -> object:
        raise AssertionError("_side_span rescan path must not run inside classify")

    monkeypatch.setattr(diff_module, "_side_span_cursor", spy_side_span_cursor)
    monkeypatch.setattr(diff_module, "_touched_cursor", spy_touched_cursor)
    monkeypatch.setattr(diff_module, "_side_span", forbidden_rescan)
    regions = diff_module.diff3_regions(base, local, remote)
    monkeypatch.undo()

    assert len(regions) == 800  # 400 changed spans + 399 gaps + 1 tail
    assert regions == _reference_diff3_regions(base, local, remote)
    assert span_cursor_calls == 2 * len(regions)
    assert touched_cursor_calls == 2 * len(regions)


# --- hunk_replacement -------------------------------------------------------


def test_hunk_replacement_b_side_spans_target_range() -> None:
    target = ["a", "x", "c"]
    source = ["a", "y1", "y2", "c"]
    hunk = DiffHunk(kind="replace", a_start=1, a_end=2, b_start=1, b_end=3)
    start, end, text = hunk_replacement(target, hunk, source, copy_into="b")
    assert (start, end, text) == ((1, 0), (2, 0), "y1\ny2\n")


def test_hunk_replacement_triple_replays_through_replace_range() -> None:
    """The triple must merge cleanly through TextBuffer.replace_range."""
    target = ["one", "TWO", "three"]
    source = ["one", "two", "three"]
    hunk = DiffHunk(kind="replace", a_start=1, a_end=2, b_start=1, b_end=2)
    start, end, text = hunk_replacement(target, hunk, source, copy_into="b")
    buffer = TextBuffer("\n".join(target))
    buffer.replace_range(start, end, text)
    assert buffer.lines == ["one", "two", "three"]


def test_hunk_replacement_at_end_of_buffer_handles_last_line() -> None:
    target = ["a", "x"]
    source = ["a", "x", "new"]
    hunk = DiffHunk(kind="insert", a_start=2, a_end=2, b_start=2, b_end=3)
    start, end, text = hunk_replacement(target, hunk, source, copy_into="b")
    assert start == end == (1, 1)  # collapsed onto the last line's end
    assert text == "\nnew"  # newline-first line-insertion semantics
