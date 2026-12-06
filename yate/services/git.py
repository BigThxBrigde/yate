"""Git repository status for the editor chrome (L0 leaf service, UI-free).

Parses ``git status --porcelain=v2 --branch -z`` into a frozen
:class:`RepoState` and ``git diff HEAD --unified=0`` hunks into
:class:`LineMarks`.  The process runner and the workspace root are
constructor-injected; the module performs no I/O at import time, owns no
thread, no timer and no Textual worker -- :class:`yate.flows.git_flows.GitFlows`
(L3) drives the polling lifecycle.

Porcelain v2 ``-z`` parsing: records are NUL-separated tokens dispatched by
their first field.  ``# branch.head <name>`` names the branch (split with
``maxsplit=2``, so a name with spaces stays whole), with the literal
``(detached)`` meaning detached and no branch name.  ``1`` records split
with ``maxsplit=8`` and key ``parts[8]``; ``2`` (rename/copy) records key
the NUL token that follows the record -- the rename source (old) path --
and key both paths; ``u`` records carry four mode fields plus three hash
fields and split with ``maxsplit=10`` to key ``parts[10]``; ``?`` records
key their own path;
``!`` and unknown prefixes are skipped, so a drifted git version degrades
instead of raising.  The XY pair folds by priority:
any ``U`` or one of ``AA``/``DD``/``AU``/``UA``/``DU``/``UD``/``UU`` maps
to UNMERGED, then ``D`` to DELETED, ``A`` to ADDED, ``R`` to RENAMED, and
everything else to MODIFIED.  A parse-time directory index
(:func:`_build_dir_index`) pre-aggregates the heaviest child kind per
ancestor directory, so directory lookups never scan the file table.

Diff hunks (``@@ -x,y +a,b @@``, git's 1-based lines converted to 0-based
rows): a pure addition (``y == 0 and b > 0``) contributes rows
``a-1 .. a-1+b-1``; a pure deletion (``b == 0 and y > 0``) marks the
successor row ``a`` -- the service does not know the buffer length, so the
view clamps it; any other hunk contributes modified rows
``a-1 .. a-1+b-1``.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path

from yate.logs import tracing

log = tracing.get_logger(__name__)

#: argv + cwd -> (returncode, stdout).  Tests inject fakes; the default
#: implementation :func:`run_git` caps blocking at ``_GIT_TIMEOUT_SECONDS``.
type GitRunner = Callable[[list[str], Path], tuple[int, str]]

#: One subprocess call budget; a hung git never holds the worker thread longer.
_GIT_TIMEOUT_SECONDS: float = 5.0

#: Exact status poll argv.  ``core.quotePath=false`` keeps spaced and
#: non-ASCII paths raw, which the ``-z`` NUL tokenization then splits safely.
_STATUS_ARGV: list[str] = [
    "git",
    "-c",
    "core.quotePath=false",
    "status",
    "--porcelain=v2",
    "--branch",
    "-z",
]

#: ``git diff HEAD --unified=0`` prefix; :meth:`GitService.line_marks`
#: appends the repo-relative path after the ``--`` separator.
_DIFF_ARGV: list[str] = ["git", "diff", "HEAD", "--unified=0", "--no-color", "--"]


class GitFileKind(Enum):
    """Coarse worktree/index status of one path (porcelain v2 XY collapse)."""

    ADDED = auto()
    MODIFIED = auto()
    RENAMED = auto()
    DELETED = auto()
    UNTRACKED = auto()
    UNMERGED = auto()


#: Directory aggregation weight: the heaviest child kind wins, so deleted
#: files -- absent from directory listings -- still surface on the parent
#: directory row.
_AGGREGATION_ORDER: dict[GitFileKind, int] = {
    GitFileKind.UNMERGED: 5,
    GitFileKind.DELETED: 4,
    GitFileKind.MODIFIED: 3,
    GitFileKind.RENAMED: 2,
    GitFileKind.ADDED: 1,
    GitFileKind.UNTRACKED: 0,
}


@dataclass(frozen=True)
class GitSegment:
    """Status-bar chip payload: branch label plus dirty flag."""

    label: str  # branch name, or the "(detached)" fallback
    dirty: bool


@dataclass(frozen=True)
class LineMarks:
    """0-based buffer rows carrying each change class for one file."""

    added: frozenset[int]
    modified: frozenset[int]
    deleted: frozenset[int]  # rows adjacent to a pure-deletion hunk


#: Shared empty marks: a clean file (absent from the snapshot's file table)
#: short-circuits here, so the render path never spawns a diff subprocess.
_EMPTY_MARKS = LineMarks(
    added=frozenset(), modified=frozenset(), deleted=frozenset()
)


def _relative_posix(path: Path, root: Path) -> str | None:
    """Posix repo-relative form of *path*, or ``None`` when outside *root*."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return None


@dataclass(frozen=True)
class RepoState:
    """One parsed ``git status --porcelain=v2`` snapshot, repo-relative."""

    root: Path
    branch: str | None  # None = detached HEAD or header missing
    detached: bool
    dirty: bool  # any status record (headers excluded)
    # posix repo-relative path -> kind; rename records key both the new
    # in-record path and the old NUL-token path, untracked their own path.
    files: dict[str, GitFileKind]
    # posix directory path -> heaviest kind among descendants; built at
    # parse time so kind_for never scans (MINOR-1, plan-f)
    dir_kinds: dict[str, GitFileKind]

    def kind_for(self, path: Path) -> GitFileKind | None:
        """Status of *path*; a directory aggregates its children.

        The heaviest child kind wins (UNMERGED > DELETED > MODIFIED >
        RENAMED > ADDED > UNTRACKED) so deleted files -- absent from
        listings -- still surface on the parent directory row.  The
        aggregation is precomputed at parse time in ``dir_kinds``; the
        lookup never scans *files*.  Paths outside *root* report ``None``.
        """
        rel = _relative_posix(path, self.root)
        if rel is None:
            return None
        exact = self.files.get(rel)
        if exact is not None:
            return exact
        return self.dir_kinds.get(rel)

    def segment(self) -> GitSegment:
        """Status-bar payload: ``branch or "(detached)"`` plus dirty flag."""
        return GitSegment(label=self.branch or "(detached)", dirty=self.dirty)


def run_git(argv: list[str], cwd: Path) -> tuple[int, str]:
    """Run one ``git`` subprocess and return ``(returncode, stdout)``.

    *argv* stays a vector (``shell=False`` -- no shell metacharacter
    interpretation).  A missing git, an OS error or a timeout degrades to
    ``(-1, "")`` instead of raising, so a hung git never holds the worker
    thread longer than :data:`_GIT_TIMEOUT_SECONDS`.
    """
    try:
        completed = subprocess.run(
            argv,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        log.warning("git %s failed in %s: %s", argv, cwd, exc)
        return (-1, "")
    return (completed.returncode, completed.stdout or "")


def _fold_kind(xy: str) -> GitFileKind:
    """Collapse one porcelain v2 XY pair into its coarse kind."""
    if "U" in xy or xy in {"AA", "DD", "AU", "UA", "DU", "UD", "UU"}:
        return GitFileKind.UNMERGED
    if "D" in xy:
        return GitFileKind.DELETED
    if "A" in xy:
        return GitFileKind.ADDED
    if "R" in xy:
        return GitFileKind.RENAMED
    return GitFileKind.MODIFIED


def _build_dir_index(files: dict[str, GitFileKind]) -> dict[str, GitFileKind]:
    """Pre-aggregate the heaviest child kind for every ancestor directory.

    Each file key contributes its kind to all directory prefixes (the
    segment before every ``/``); a folded untracked directory record
    ``dir/`` contributes to ``dir`` the same way the old prefix scan
    did.  ``_AGGREGATION_ORDER`` decides: heaviest wins.
    """
    index: dict[str, GitFileKind] = {}
    for key, kind in files.items():
        cut = key.find("/")
        while cut > 0:
            parent = key[:cut]
            current = index.get(parent)
            if current is None or (
                _AGGREGATION_ORDER[kind] > _AGGREGATION_ORDER[current]
            ):
                index[parent] = kind
            cut = key.find("/", cut + 1)
    return index


def _parse_status(output: str, root: Path) -> RepoState:
    """Parse a ``--porcelain=v2 --branch -z`` payload into a snapshot."""
    branch: str | None = None
    detached = False
    files: dict[str, GitFileKind] = {}
    tokens = output.split("\x00")
    index = 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if not token:
            continue
        if token.startswith("#"):
            # maxsplit=2 keeps a branch name with spaces whole ("feature/x y").
            header = token.split(" ", 2)
            if len(header) == 3 and header[1] == "branch.head":
                if header[2] == "(detached)":
                    detached = True
                else:
                    branch = header[2]
            continue
        fields = token.split(" ")
        prefix = fields[0]
        if prefix == "1":
            # The first 8 fields are fixed-width tokens; the path is the
            # 9th field and may itself contain spaces, so it is split off
            # with maxsplit=8 and guarded by the exact 9-part length.
            parts = token.split(" ", 8)
            if len(parts) == 9:
                files[parts[8]] = _fold_kind(parts[1])
        elif prefix == "2" and index < len(tokens):
            # The 9th field (maxsplit=9 keeps spaces) is the rename target;
            # the NUL token right after the record is the old path.  Both
            # are keyed so the tree can color the new name and the gutter
            # can mark a renamed file that is currently open.
            parts = token.split(" ", 9)
            if len(parts) == 10:
                kind = _fold_kind(parts[1])
                files[parts[9]] = kind
                files[tokens[index]] = kind
                index += 1
        elif prefix == "u":
            # Four mode fields and three hash fields precede the path, so it
            # is the 11th field and may contain spaces: maxsplit=10 with an
            # exact 11-part length guard.
            parts = token.split(" ", 10)
            if len(parts) == 11:
                files[parts[10]] = GitFileKind.UNMERGED
        elif prefix == "?" and len(token) > 2:
            files[token[2:]] = GitFileKind.UNTRACKED
        # "! ..." and unknown prefixes are skipped (version drift degrade).
    return RepoState(
        root=root,
        branch=branch,
        detached=detached,
        dirty=bool(files),
        files=files,
        dir_kinds=_build_dir_index(files),
    )


def _hunk_range(token: str) -> tuple[int, int] | None:
    """Parse a hunk range like ``-3,3`` / ``+2,0`` (a bare ``-1`` means 1).

    Returns ``None`` for malformed tokens so a drifted diff header degrades
    to "skip this hunk" instead of raising.
    """
    parts = token[1:].split(",")
    if not parts[0].isdigit():
        return None
    count = 1
    if len(parts) > 1:
        if not parts[1].isdigit():
            return None
        count = int(parts[1])
    return int(parts[0]), count


def _parse_diff(output: str) -> LineMarks:
    """Classify ``--unified=0`` hunk headers into 0-based row sets."""
    added: set[int] = set()
    modified: set[int] = set()
    deleted: set[int] = set()
    for line in output.splitlines():
        if not line.startswith("@@"):
            continue
        header = line.split(" ")
        if len(header) < 3:
            continue
        old_side = _hunk_range(header[1])
        new_side = _hunk_range(header[2])
        if old_side is None or new_side is None:
            continue
        count_old = old_side[1]
        start_new, count_new = new_side
        if count_old == 0 and count_new > 0:
            added.update(range(start_new - 1, start_new - 1 + count_new))
        elif count_new == 0 and count_old > 0:
            # Pure deletion: mark the 0-based row right after the gap; the
            # view clamps it to the buffer's line count.
            deleted.add(max(0, start_new))
        else:
            modified.update(range(start_new - 1, start_new - 1 + count_new))
    return LineMarks(
        added=frozenset(added),
        modified=frozenset(modified),
        deleted=frozenset(deleted),
    )


class GitService:
    """Polling target for one editor session; caches the last snapshot.

    *workspace_root* is a provider (not a fixed Path) because the workspace
    root changes on ``:cd`` / open-target while the service instance lives
    for the whole session (the ``LspManager`` workspace-root lambda
    precedent).  All methods are safe to call from a worker thread; none
    touch UI.
    """

    def __init__(
        self,
        workspace_root: Callable[[], Path | None],
        runner: GitRunner = run_git,
    ) -> None:
        self._workspace_root = workspace_root
        self._runner = runner
        self._state: RepoState | None = None
        self._marks_cache: dict[str, LineMarks] = {}

    @property
    def state(self) -> RepoState | None:
        """The cached snapshot (``None`` before the first success)."""
        return self._state

    def refresh(self) -> RepoState | None:
        """Poll ``git status --porcelain=v2 --branch -z`` once and cache it.

        Returns the parsed snapshot, or ``None`` after a degradation: no
        workspace root, a failing runner (nonzero returncode, including the
        ``(-1, "")`` degrade pair of :func:`run_git`) or unparseable output
        (a repo always emits at least the branch headers, so empty output
        at returncode 0 is not a clean tree).  Every degradation clears the
        caches; so does a snapshot that changed in value -- an equal
        snapshot keeps the marks cache because porcelain hashes describe
        the index, not the worktree.  :meth:`invalidate` drops marks after
        a save or activation, when ``git diff HEAD`` may have changed
        without the porcelain snapshot changing.
        """
        root = self._workspace_root()
        if root is None:
            self._clear_caches()
            return None
        code, output = self._runner(_STATUS_ARGV, root)
        if code != 0 or not output:
            self._clear_caches()
            return None
        state = _parse_status(output, root)
        if self._state == state:
            self._state = state
            return state
        self._clear_caches()
        self._state = state
        return state

    def segment(self) -> GitSegment | None:
        """Status-bar chip from the cached state.

        ``None`` before the first successful refresh or outside a repo.
        """
        state = self._state
        if state is None:
            return None
        return state.segment()

    def kind_for(self, path: Path) -> GitFileKind | None:
        """Cached-state lookup for tree coloring (``None`` = clean/unknown)."""
        state = self._state
        if state is None:
            return None
        return state.kind_for(path)

    def line_marks(self, path: Path) -> LineMarks | None:
        """Row marks for one file, computed from ``git diff HEAD``.

        The diff runs as ``git diff HEAD --unified=0 --no-color --
        <relpath>`` and the marks are cached per refresh (keyed by the
        posix relative path).  ``None`` when there is no state, the path
        lies outside the root or the kind is UNTRACKED (no HEAD baseline);
        a failed diff run caches the shared empty marks instead of
        returning ``None``.  Clean files (absent from the snapshot's file
        table) yield the shared empty :class:`LineMarks` without spawning
        a diff subprocess.
        """
        state = self._state
        if state is None:
            return None
        rel = _relative_posix(path, state.root)
        if rel is None:
            return None
        if state.kind_for(path) is GitFileKind.UNTRACKED:
            return None
        if rel not in state.files:
            return _EMPTY_MARKS
        cached = self._marks_cache.get(rel)
        if cached is not None:
            return cached
        code, output = self._runner([*_DIFF_ARGV, rel], state.root)
        if code != 0:
            # A failed diff caches the shared empty marks: the render path
            # consults this cache per visible row per frame, so an uncached
            # failure would respawn the subprocess for every row of every
            # frame.  The next invalidate (save / activation / state
            # change) retries.
            marks = _EMPTY_MARKS
        else:
            marks = _parse_diff(output)
        self._marks_cache[rel] = marks
        return marks

    def line_marks_cached(self, path: Path) -> LineMarks | None:
        """Render-path cache read for *path*'s row marks -- never a subprocess.

        Returns ``None`` only for a *preheatable miss* (the path is dirty in
        the snapshot and its diff has not been cached yet); every case that
        can never produce marks (no state, outside the root, untracked,
        clean) returns the shared empty marks so a caller cannot loop on
        them.  The async preheat is the caller's job (``GitFlows``).
        """
        state = self._state
        if state is None:
            return _EMPTY_MARKS
        rel = _relative_posix(path, state.root)
        if rel is None:
            return _EMPTY_MARKS
        if state.kind_for(path) is GitFileKind.UNTRACKED:
            return _EMPTY_MARKS
        if rel not in state.files:
            return _EMPTY_MARKS
        return self._marks_cache.get(rel)

    def invalidate(self, path: Path | None = None) -> None:
        """Drop cached line marks for *path*, or every mark when it is ``None``.

        ``git diff HEAD`` can change while ``git status --porcelain=v2`` stays
        byte-identical: the porcelain hashes describe the index and HEAD,
        not the worktree.  Callers therefore invalidate marks on document
        save and activation before re-polling; the snapshot itself is kept.
        """
        if path is None:
            self._marks_cache.clear()
            return
        state = self._state
        if state is None:
            return
        rel = _relative_posix(path, state.root)
        if rel is not None:
            self._marks_cache.pop(rel, None)

    def _clear_caches(self) -> None:
        """Drop the snapshot and every cached mark computation."""
        self._state = None
        self._marks_cache.clear()
