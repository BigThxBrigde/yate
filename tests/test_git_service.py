"""Tests for the git status service (yate.services.git).

Every case runs against an injected fake runner: no test spawns a real git
process.  Porcelain v2 fixtures mirror the byte layout real git emits
(measured on real git: a ``2`` record carries the rename target and the
NUL token after it carries the rename source, and both paths are keyed;
a ``u`` record carries four mode fields plus three hash fields, so its
path sits at ``fields[10]``).
"""

# tests legitimately poke at service internals (the _AGGREGATION_ORDER
# reference scan below):
# pyright: reportPrivateUsage=false

from __future__ import annotations

from pathlib import Path
from typing import NoReturn, override

from yate.services.git import (
    _AGGREGATION_ORDER,
    _EMPTY_MARKS,
    GitFileKind,
    GitSegment,
    GitService,
    LineMarks,
    RepoState,
)

#: Synthetic workspace root; the fake runner never touches the filesystem.
ROOT = Path("/repo")


def make_service(
    records: list[str], diff_output: str = "", diff_code: int = 0
) -> tuple[GitService, list[tuple[list[str], Path]]]:
    """Build a service over a fake runner that dispatches by argv.

    *records* is read live on every status poll, and *diff_output* answers
    every diff poll with *diff_code* as its returncode (default 0); the
    returned call log captures each ``(argv, cwd)`` pair the fake received
    so tests can assert on the subprocess calls.
    """
    calls: list[tuple[list[str], Path]] = []

    def fake_runner(argv: list[str], cwd: Path) -> tuple[int, str]:
        calls.append((list(argv), cwd))
        if "status" in argv:
            return (0, "\x00".join(records) + "\x00")
        if "diff" in argv:
            return (diff_code, diff_output)
        return (0, "")

    service = GitService(workspace_root=lambda: ROOT, runner=fake_runner)
    return service, calls


class _NoScanDict(dict[str, GitFileKind]):
    """dict whose ``items()`` raises: ``kind_for`` must never scan *files*.

    Used to prove the directory-hit path reads the prebuilt ``dir_kinds``
    index; a regression back to the linear scan trips the AssertionError.
    """

    @override
    def items(self) -> NoReturn:
        """Never yields: any linear-scan fallback trips this assertion."""
        raise AssertionError("kind_for scanned files instead of the index")


def test_parse_modified_record_yields_modified_kind() -> None:
    """A ``1 M.`` record collapses to one MODIFIED file and a dirty state."""
    service, _ = make_service(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"]
    )
    state = service.refresh()
    assert state is not None
    assert state.files == {"a.py": GitFileKind.MODIFIED}
    assert state.dirty is True


def test_parse_untracked_record_yields_untracked_kind() -> None:
    """A ``?`` record keys its own path as UNTRACKED."""
    service, _ = make_service(["? new.txt"])
    state = service.refresh()
    assert state is not None
    assert state.files == {"new.txt": GitFileKind.UNTRACKED}


def test_parse_rename_record_keys_both_paths() -> None:
    """A ``2`` record keys both the old and new paths as RENAMED."""
    service, _ = make_service(
        ["2 R. N... 100644 100644 100644 abc def R100 new.py", "old.py"]
    )
    state = service.refresh()
    assert state is not None
    assert state.files.get("old.py") is GitFileKind.RENAMED
    assert state.files.get("new.py") is GitFileKind.RENAMED


def test_parse_unmerged_record_yields_unmerged_kind() -> None:
    """A ``u`` record keys its path (``fields[10]``) as UNMERGED."""
    service, _ = make_service(
        ["u UU N... 100644 100644 100644 100644 abc def ghi both.py"]
    )
    state = service.refresh()
    assert state is not None
    assert state.files == {"both.py": GitFileKind.UNMERGED}


def test_parse_branch_header_sets_branch() -> None:
    """``# branch.head main`` names the branch without detaching."""
    service, _ = make_service(["# branch.head main"])
    state = service.refresh()
    assert state is not None
    assert state.branch == "main"
    assert state.detached is False


def test_parse_detached_head_marks_detached() -> None:
    """``(detached)`` yields no branch name and a detached segment label."""
    service, _ = make_service(["# branch.head (detached)"])
    state = service.refresh()
    assert state is not None
    assert state.branch is None
    assert state.detached is True
    segment = service.segment()
    assert segment is not None
    assert segment.label == "(detached)"


def test_parse_path_with_space_and_non_ascii() -> None:
    """Spaced and CJK paths survive ``-z`` tokenization verbatim."""
    service, _ = make_service(["? dir name/\u4e2d\u6587.md"])
    state = service.refresh()
    assert state is not None
    assert "dir name/\u4e2d\u6587.md" in state.files


def test_parse_record_with_space_in_path_keeps_whole_path() -> None:
    """A ``1`` record's path may contain spaces (``maxsplit=8`` split).

    The first 8 fields are space-separated fixed tokens; everything after
    them is the path, so the file table must key the whole spaced path.
    """
    service, _ = make_service(
        ["1 M. N... 100644 100644 100644 abc def my file.py"]
    )
    state = service.refresh()
    assert state is not None
    assert "my file.py" in state.files
    assert "my" not in state.files


def test_parse_unmerged_record_with_space_in_path_keeps_whole_path() -> None:
    """A ``u`` record's path may contain spaces (``maxsplit=10`` split)."""
    service, _ = make_service(
        ["u UU N... 100644 100644 100644 100644 abc def ghi both name.py"]
    )
    state = service.refresh()
    assert state is not None
    assert "both name.py" in state.files
    assert "both" not in state.files
    assert "ghi" not in state.files


def test_parse_unmerged_record_real_git_layout_keys_conflict_path() -> None:
    """A real git 2.37 ``u`` token keys the conflicted file as UNMERGED."""
    token = (
        "u UU N... 100644 100644 100644 100644 "
        "df967b96a579e45a18b8251732d16804b2e56a55 "
        "ba2906d0666cf726c7eaadd2cd3db615dedfdf3a "
        "e45c9c2666d44e0327c1f9c239a74c508336053e "
        "both name.py"
    )
    service, _ = make_service([token])
    state = service.refresh()
    assert state is not None
    assert state.files == {"both name.py": GitFileKind.UNMERGED}


def test_parse_rename_record_with_spaced_new_path_keys_both_paths() -> None:
    """A spaced rename target is keyed whole alongside the old path."""
    service, _ = make_service(
        ["2 R. N... 100644 100644 100644 abc def R100 new name.py", "old name.py"]
    )
    state = service.refresh()
    assert state is not None
    assert state.files.get("old name.py") is GitFileKind.RENAMED
    assert state.files.get("new name.py") is GitFileKind.RENAMED
    assert "new" not in state.files


def test_parse_branch_header_keeps_spaced_name() -> None:
    """A branch ref containing spaces stays whole (``maxsplit=2`` header)."""
    service, _ = make_service(["# branch.head feature/x y"])
    state = service.refresh()
    assert state is not None
    assert state.branch == "feature/x y"


def test_clean_repo_not_dirty() -> None:
    """Header-only output yields an empty, clean snapshot."""
    service, _ = make_service(["# branch.head main"])
    state = service.refresh()
    assert state is not None
    assert state.dirty is False
    assert state.files == {}


def test_non_repo_returns_none_and_clears_cache() -> None:
    """A failing poll (nonzero returncode) drops the cached snapshot."""
    good = ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"]
    responses = iter([(0, "\x00".join(good) + "\x00"), (128, "")])

    def runner(argv: list[str], cwd: Path) -> tuple[int, str]:
        return next(responses)

    service = GitService(workspace_root=lambda: ROOT, runner=runner)
    assert service.refresh() is not None
    assert service.state is not None
    assert service.refresh() is None
    assert service.state is None


def test_runner_missing_git_degrades_to_none() -> None:
    """The ``(-1, "")`` degrade pair yields None without raising."""

    def runner(argv: list[str], cwd: Path) -> tuple[int, str]:
        return (-1, "")

    service = GitService(workspace_root=lambda: ROOT, runner=runner)
    assert service.refresh() is None
    assert service.state is None


def test_unknown_record_is_skipped() -> None:
    """``!`` and unknown prefixes are skipped; known records still parse."""
    service, _ = make_service(
        [
            "# branch.head main",
            "! ignored",
            "9 weird",
            "1 M. N... 100644 100644 100644 abc def a.py",
        ]
    )
    state = service.refresh()
    assert state is not None
    assert state.files == {"a.py": GitFileKind.MODIFIED}


def test_line_marks_added_hunk() -> None:
    """A pure-addition hunk marks the new rows and nothing else."""
    service, _ = make_service(
        ["1 A. N... 100644 100644 100644 000 abc new.py"], "@@ -0,0 +1,3 @@\n"
    )
    service.refresh()
    marks = service.line_marks(ROOT / "new.py")
    assert marks == LineMarks(
        added=frozenset({0, 1, 2}), modified=frozenset(), deleted=frozenset()
    )


def test_line_marks_modified_hunk() -> None:
    """A two-sided hunk marks every new-side row as modified."""
    service, _ = make_service(
        ["1 M. N... 100644 100644 100644 abc def a.py"], "@@ -10,2 +10,2 @@\n"
    )
    service.refresh()
    marks = service.line_marks(ROOT / "a.py")
    assert marks is not None
    assert marks.modified == frozenset({9, 10})


def test_line_marks_pure_deletion_hunk_marks_adjacent_row() -> None:
    """A pure-deletion hunk marks the 0-based row after the gap (ruling 1)."""
    service, _ = make_service(
        ["1 D. N... 100644 100644 100644 abc 000 gone.py"], "@@ -5,3 +7,0 @@\n"
    )
    service.refresh()
    marks = service.line_marks(ROOT / "gone.py")
    assert marks is not None
    assert marks.deleted == frozenset({7})


def test_line_marks_mixed_hunk_classifies_both_sides() -> None:
    """Two hunks classify independently: modified rows and a deletion mark."""
    service, _ = make_service(
        ["1 M. N... 100644 100644 100644 abc def a.py"],
        "@@ -1,1 +1,2 @@\n@@ -9,2 +11,0 @@\n",
    )
    service.refresh()
    marks = service.line_marks(ROOT / "a.py")
    assert marks is not None
    assert marks.added == frozenset()
    assert marks.modified == frozenset({0, 1})
    assert marks.deleted == frozenset({11})


def test_line_marks_untracked_file_returns_none() -> None:
    """UNTRACKED files have no HEAD baseline: None and no diff subprocess."""
    service, calls = make_service(["? new.txt"])
    service.refresh()
    assert service.line_marks(ROOT / "new.txt") is None
    assert len(calls) == 1
    assert all("diff" not in argv for argv, _cwd in calls)


def test_line_marks_clean_file_skips_diff() -> None:
    """A clean file (absent from the file table) short-circuits.

    Symmetric with the UNTRACKED case: empty marks, and the runner log
    holds only the status poll -- no diff subprocess on the render path.
    """
    service, calls = make_service(["# branch.head main"])
    service.refresh()
    assert service.line_marks(ROOT / "clean.py") == LineMarks(
        added=frozenset(), modified=frozenset(), deleted=frozenset()
    )
    assert len(calls) == 1
    assert all("diff" not in argv for argv, _cwd in calls)


def test_line_marks_cache_kept_when_state_unchanged() -> None:
    """An equal snapshot keeps the marks cache: no diff re-run.

    Two refreshes over identical status output parse into *equal* frozen
    snapshots, so the marks cache survives and the second ``line_marks``
    call returns the very same object without spawning another diff.
    """
    records = ["1 M. N... 100644 100644 100644 abc def a.py"]
    diff_calls = 0

    def runner(argv: list[str], cwd: Path) -> tuple[int, str]:
        nonlocal diff_calls
        if "status" in argv:
            return (0, "\x00".join(records) + "\x00")
        diff_calls += 1
        return (0, "@@ -10,2 +10,2 @@\n")

    service = GitService(workspace_root=lambda: ROOT, runner=runner)
    assert service.refresh() is not None
    first = service.line_marks(ROOT / "a.py")
    assert first is not None
    assert first.modified == frozenset({9, 10})
    assert service.refresh() is not None
    second = service.line_marks(ROOT / "a.py")
    assert second is first
    assert diff_calls == 1


def test_invalidate_reruns_diff_under_identical_snapshot() -> None:
    """A save invalidates marks even when porcelain output stays identical."""
    records = ["1 M. N... 100644 100644 100644 abc def a.py"]
    diffs = iter(["@@ -10,2 +10,2 @@\n", "@@ -2,3 +2,3 @@\n"])
    diff_calls = 0

    def runner(argv: list[str], cwd: Path) -> tuple[int, str]:
        nonlocal diff_calls
        if "status" in argv:
            return (0, "\x00".join(records) + "\x00")
        diff_calls += 1
        return (0, next(diffs))

    service = GitService(workspace_root=lambda: ROOT, runner=runner)
    assert service.refresh() is not None
    first = service.line_marks(ROOT / "a.py")
    assert first is not None
    assert first.modified == frozenset({9, 10})
    service.invalidate(ROOT / "a.py")
    assert service.refresh() is not None
    second = service.line_marks(ROOT / "a.py")
    assert second is not None
    assert second.modified == frozenset({1, 2, 3})
    assert diff_calls == 2


def test_line_marks_recomputed_when_state_changes() -> None:
    """A changed snapshot clears the marks cache: the diff re-runs.

    The status output differs between the two refreshes (file ``a.py``
    becomes ``b.py``), so the snapshots are unequal and the per-generation
    cache is dropped; querying the new file computes fresh marks.
    """
    generations = iter([
        ["1 M. N... 100644 100644 100644 abc def a.py"],
        ["1 M. N... 100644 100644 100644 abc def b.py"],
    ])
    diffs = iter(["@@ -10,2 +10,2 @@\n", "@@ -2,1 +2,1 @@\n"])

    def runner(argv: list[str], cwd: Path) -> tuple[int, str]:
        if "status" in argv:
            return (0, "\x00".join(next(generations)) + "\x00")
        return (0, next(diffs))

    service = GitService(workspace_root=lambda: ROOT, runner=runner)
    assert service.refresh() is not None
    first = service.line_marks(ROOT / "a.py")
    assert first is not None
    assert first.modified == frozenset({9, 10})
    assert service.refresh() is not None
    second = service.line_marks(ROOT / "b.py")
    assert second is not None
    assert second.modified == frozenset({1})


def test_line_marks_failed_diff_caches_empty_marks() -> None:
    """A failed diff run caches the shared empty marks instead of ``None``.

    The render path consults the marks cache per visible row per frame, so
    an uncached failure would respawn the diff subprocess for every row of
    every frame; the second ``line_marks`` call must hit the cache, leaving
    exactly one diff call in the runner log.
    """
    service, calls = make_service(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"],
        diff_code=1,
    )
    service.refresh()
    first = service.line_marks(ROOT / "a.py")
    second = service.line_marks(ROOT / "a.py")
    assert first == _EMPTY_MARKS
    assert second == _EMPTY_MARKS
    diff_calls = sum(1 for argv, _cwd in calls if "diff" in argv)
    assert diff_calls == 1


def test_line_marks_cached_hit_returns_cached_object() -> None:
    """A warmed cache reads back the very same :class:`LineMarks` object.

    ``line_marks`` preheats the cache (one diff subprocess); the read-only
    endpoint must return that exact object and leave the diff call count
    unchanged.
    """
    service, calls = make_service(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"],
        diff_output="@@ -10,2 +10,2 @@\n",
    )
    service.refresh()
    warmed = service.line_marks(ROOT / "a.py")
    assert warmed is not None
    cached = service.line_marks_cached(ROOT / "a.py")
    assert cached is warmed
    diff_calls = sum(1 for argv, _cwd in calls if "diff" in argv)
    assert diff_calls == 1


def test_line_marks_cached_miss_returns_none() -> None:
    """A dirty-but-uncached path is the one ``None`` case -- no subprocess.

    The read-only endpoint reports the preheatable miss as ``None`` so the
    flow can queue it for the async preheat; the runner log must show zero
    diff calls.
    """
    service, calls = make_service(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"]
    )
    service.refresh()
    assert service.line_marks_cached(ROOT / "a.py") is None
    diff_calls = sum(1 for argv, _cwd in calls if "diff" in argv)
    assert diff_calls == 0


def test_line_marks_cached_known_empty_never_misses() -> None:
    """No state / outside root / clean / untracked all yield empty marks.

    Cases that can never produce marks must not read as preheatable
    misses (the flow would requeue them forever); all four return the
    shared empty marks and none spawns a diff subprocess.
    """
    no_state, no_state_calls = make_service(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"]
    )
    assert no_state.line_marks_cached(ROOT / "a.py") == _EMPTY_MARKS

    clean, clean_calls = make_service(["# branch.head main"])
    clean.refresh()
    assert clean.line_marks_cached(ROOT / "clean.py") == _EMPTY_MARKS
    assert clean.line_marks_cached(Path("/elsewhere/a.py")) == _EMPTY_MARKS

    untracked, untracked_calls = make_service(["? new.txt"])
    untracked.refresh()
    assert untracked.line_marks_cached(ROOT / "new.txt") == _EMPTY_MARKS

    for calls in (no_state_calls, clean_calls, untracked_calls):
        assert all("diff" not in argv for argv, _cwd in calls)


def test_root_change_clears_state() -> None:
    """A changed root re-polls: the old snapshot's files do not survive."""
    current = {"root": ROOT}
    records = ["1 M. N... 100644 100644 100644 abc def a.py"]

    def runner(argv: list[str], cwd: Path) -> tuple[int, str]:
        if "status" in argv:
            if cwd == ROOT:
                return (0, "\x00".join(records) + "\x00")
            return (0, "# branch.head other\x00")
        return (0, "")

    service = GitService(workspace_root=lambda: current["root"], runner=runner)
    first = service.refresh()
    assert first is not None
    assert first.files == {"a.py": GitFileKind.MODIFIED}
    current["root"] = Path("/other")
    second = service.refresh()
    assert second is not None
    assert second.root == Path("/other")
    assert second.files == {}
    assert "a.py" not in second.files


def test_refresh_passes_porcelain_v2_branch_z_argv() -> None:
    """The status poll argv and cwd are exactly the documented shape."""
    service, calls = make_service(["# branch.head main"])
    service.refresh()
    expected_argv = [
        "git",
        "-c",
        "core.quotePath=false",
        "status",
        "--porcelain=v2",
        "--branch",
        "-z",
    ]
    assert calls == [(expected_argv, ROOT)]


def test_kind_for_directory_aggregates_heaviest_child() -> None:
    """A directory row takes the heaviest child (DELETED beats MODIFIED)."""
    service, _ = make_service(
        [
            "1 D. N... 100644 100644 100644 abc 000 pkg/a.py",
            "1 M. N... 100644 100644 100644 abc def pkg/b.py",
        ]
    )
    service.refresh()
    assert service.kind_for(ROOT / "pkg") is GitFileKind.DELETED


def test_segment_dirty_flag_tracks_records() -> None:
    """One status record flips the chip's dirty flag; the header names it."""
    service, _ = make_service(
        ["# branch.head main", "1 M. N... 100644 100644 100644 abc def a.py"]
    )
    service.refresh()
    segment = service.segment()
    assert segment is not None
    assert segment == GitSegment("main", True)


def test_kind_for_index_matches_linear_scan_on_diverse_records() -> None:
    """Every directory lookup equals the old linear scan, key by key.

    The injected records cover the aggregation corners: a nested MODIFIED
    under a DELETED sibling, an UNTRACKED file, an UNMERGED root file, a
    rename record keyed by its old spaced path, a spaced non-ASCII path,
    a folded untracked directory (``folded/``) and a root MODIFIED file.
    The reference scan below replicates the pre-plan-f ``kind_for`` tail
    verbatim; the index must agree on every ancestor prefix, and paths
    without descendant records report ``None``.
    """
    service, _ = make_service(
        [
            "# branch.head main",
            "1 D. N... 100644 100644 100644 abc 000 pkg/a.py",
            "1 M. N... 100644 100644 100644 abc def pkg/sub/b.py",
            "? pkg/c.py",
            "u UU N... 100644 100644 100644 100644 abc def ghi both.py",
            "2 R. N... 100644 100644 100644 abc def R100 new name/x.py",
            "old name/x.py",
            "? dir name/\u4e2d\u6587.md",
            "? folded/",
            "1 M. N... 100644 100644 100644 abc def r.py",
        ]
    )
    state = service.refresh()
    assert state is not None

    def reference_scan(rel: str) -> GitFileKind | None:
        """The pre-plan-f ``kind_for`` tail, replicated verbatim."""
        exact = state.files.get(rel)
        if exact is not None:
            return exact
        prefix = rel + "/"
        heaviest: GitFileKind | None = None
        for key, child in state.files.items():
            if not key.startswith(prefix):
                continue
            rank = _AGGREGATION_ORDER[child]
            if heaviest is None or rank > _AGGREGATION_ORDER[heaviest]:
                heaviest = child
        return heaviest

    ancestors: set[str] = set()
    for key in state.files:
        cut = key.find("/")
        while cut > 0:
            ancestors.add(key[:cut])
            cut = key.find("/", cut + 1)
    missing = ["pkg/empty", "nope", "folded/x"]
    for rel in sorted(ancestors) + missing:
        assert service.kind_for(ROOT / rel) == reference_scan(rel), rel
    for rel in missing:
        assert service.kind_for(ROOT / rel) is None, rel


def test_kind_for_directory_hit_uses_index_not_scan() -> None:
    """A directory hit reads ``dir_kinds``; it never iterates *files*.

    ``files`` is a ``_NoScanDict``: any fallback to the old linear scan
    raises via ``items()`` and fails this case.
    """
    state = RepoState(
        root=ROOT,
        branch="main",
        detached=False,
        dirty=True,
        files=_NoScanDict({"pkg/a.py": GitFileKind.MODIFIED}),
        dir_kinds={"pkg": GitFileKind.MODIFIED},
    )
    assert state.kind_for(ROOT / "pkg") is GitFileKind.MODIFIED


def test_kind_for_untracked_folded_directory_hits_index() -> None:
    """A folded ``? dir/`` record colors the directory row, not deeper.

    The old prefix scan matched only the directory row (the ``"dir/"`` key
    starts with ``"dir/"`` but cannot shade grandchildren); the index must
    reproduce that behavior point by point.
    """
    service, _ = make_service(["? dir/"])
    service.refresh()
    assert service.kind_for(ROOT / "dir") is GitFileKind.UNTRACKED
    assert service.kind_for(ROOT / "dir/sub") is None
    assert service.kind_for(ROOT / "dir/x.py") is None


def test_parse_status_dir_index_aggregates_heaviest_per_ancestor() -> None:
    """``dir_kinds`` pre-aggregates per ancestor: DELETED beats MODIFIED.

    ``pkg`` aggregates to DELETED (weight 4) over MODIFIED (3) and the
    UNTRACKED file under ``pkg`` must not overturn it; ``pkg/sub`` keeps
    its own MODIFIED.  Exact dict equality, no fuzzy subset.
    """
    service, _ = make_service(
        [
            "1 D. N... 100644 100644 100644 abc 000 pkg/a.py",
            "1 M. N... 100644 100644 100644 abc def pkg/sub/b.py",
            "? pkg/c.py",
        ]
    )
    state = service.refresh()
    assert state is not None
    assert state.dir_kinds == {
        "pkg": GitFileKind.DELETED,
        "pkg/sub": GitFileKind.MODIFIED,
    }


def test_refresh_equal_snapshot_keeps_dir_index_equality() -> None:
    """Equal snapshots (index included) keep the marks-cache path alive.

    Two refreshes over the same records parse into *equal* frozen
    snapshots -- ``dir_kinds`` participates in the value equality, so the
    marks cache is not dropped -- and the service caches the new object.
    """
    records = ["1 M. N... 100644 100644 100644 abc def a.py"]
    service, _ = make_service(records)
    first = service.refresh()
    assert first is not None
    second = service.refresh()
    assert second is not None
    assert first == second
    assert service.state is second
