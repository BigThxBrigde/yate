"""Reproducible inventory and relative-link report for the plan-doc corpus.

Scans every markdown file under ``.trae/documents/`` and reports: total
file and line counts (``splitlines()`` measure, the same measure the
size guards use), header status-block coverage, the difference between
overview.md's section 3 registry and the actual file set, and relative
dead links inside the *registered* documents (overview.md included).

Status blocks follow overview.md's documented header form: a blockquote
line that opens with the bold implementation-status marker followed by a
full-width colon (``STATUS_BLOCK_RE`` below).  Fenced example blocks do
not count, so this is stricter than the coarse substring counter
overview.md's counting notes describe, which also matches its own
format-example fence and two prose citations; the difference is exactly
those three known non-block literals.

Link resolution rules (deterministic, documented):

- Markdown links ``[text](target)`` are resolved relative to the
  containing document.  Inline-code references count as links only in
  the ``../`` / ``./`` / ``.trae`` prefixed forms; ``.trae``-prefixed
  references are repository-root relative by convention (doc-conventions
  section 5 bans that form) and resolve from the repo root.
- Anchors (``#...``) and GitHub-style ``:NN`` / ``:NN-NN`` line suffixes
  (comma-chained segments included) are stripped before resolution;
  external URL schemes and pure anchors are skipped.
- Inline-code spans containing whitespace, ``*`` / ``?`` globs or
  ``<placeholder>`` angle brackets are commands, glob patterns or naming
  templates, not links.
- Nothing inside a fenced code region is scanned.

The default mode prints the report only and always exits 0: the
unregistered list and the coverage figures are displayed, never failed
on.  ``--check`` asserts zero dead relative links across the registered
documents (overview.md included), printing the offender list and
exiting 1 when violated, 0 when clean.

Usage::

    python -m tools.docs.index            # full report, exit 0
    python -m tools.docs.index --check    # registered dead-link gate
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

#: Corpus root, relative to the repository root.
DOCUMENTS_DIR = Path(".trae") / "documents"

#: Registry heading markers bounding overview.md's section 3 table.
REGISTRY_START = "## 三、"
REGISTRY_END = "## 四、"

#: overview.md's documented status-block form: a blockquote line opening
#: with the bold implementation-status marker.
STATUS_BLOCK_RE = re.compile(r"^\s*>\s*\*\*实施状态\*\*：")

#: Markdown inline links ``[text](target)``; angle-bracket targets are
#: unwrapped and a parenthesised title suffix is ignored.
MD_LINK_RE = re.compile(r"\[[^\]]*\]\(\s*<?([^)>\s]+)>?[^)]*\)")

#: Inline code spans.
CODE_SPAN_RE = re.compile(r"`([^`\n]+)`")

#: Registry table row: ``| N | [`name`](target) | status |``.
REGISTRY_ROW_RE = re.compile(
    r"^\|\s*\d+\s*\|\s*\[`[^`]+`\]\(([^)\s]+)[^)]*\)", re.MULTILINE
)

#: Trailing GitHub-style line anchors: ``py:106``, ``py:12-19``,
#: ``py:12-19,33-40`` (comma-chained segments after the first colon form).
LINE_SUFFIX_RE = re.compile(r"(?::\d+(?:-\d+)?)+(?:,\d+(?:-\d+)?)*$")

#: URL schemes that are never filesystem-relative.
EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "file://")


@dataclass(frozen=True)
class DocFile:
    """One markdown document in the corpus, with its measured shape."""

    rel: str  # posix path relative to the corpus root
    lines: int  # splitlines() measure
    status_block: bool  # carries the documented header status block


@dataclass(frozen=True)
class DeadLink:
    """One reference that does not resolve to an existing path on disk."""

    source: str  # document path shown in reports (corpus-relative posix)
    line: int  # 1-based line number of the reference
    target: str  # raw reference text as written


@dataclass(frozen=True)
class CorpusReport:
    """Aggregated measurements for one corpus scan."""

    documents_root: str  # corpus root in display form
    total_files: int
    total_lines: int
    status_blocks: int
    registered_count: int
    unregistered: tuple[str, ...]  # on disk but not in the registry
    stale: tuple[str, ...]  # in the registry but missing on disk
    dead_links: tuple[DeadLink, ...]


def iter_lines_outside_fences(text: str) -> Iterator[tuple[int, str]]:
    """Yield ``(1-based line number, line)`` pairs outside fenced regions."""
    in_fence = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if not in_fence:
            yield lineno, line


def scan_documents(root: Path) -> list[DocFile]:
    """Measure every markdown file below *root*, sorted by relative path."""
    docs: list[DocFile] = []
    for path in sorted(root.rglob("*.md"), key=lambda p: p.relative_to(root).as_posix()):
        text = path.read_text(encoding="utf-8", errors="replace")
        status = any(
            STATUS_BLOCK_RE.match(line) for _, line in iter_lines_outside_fences(text)
        )
        docs.append(
            DocFile(
                rel=path.relative_to(root).as_posix(),
                lines=len(text.splitlines()),
                status_block=status,
            )
        )
    return docs


def _registry_section(overview_text: str) -> str:
    """Return overview.md's registry table region (whole text fallback)."""
    start = overview_text.find(REGISTRY_START)
    if start < 0:
        return overview_text
    end = overview_text.find(REGISTRY_END, start)
    return overview_text[start:] if end < 0 else overview_text[start:end]


def _normalize_registered(target: str) -> str:
    """Normalize one registry link target to a corpus-relative posix path."""
    stripped = target.split("#", 1)[0]
    if stripped.startswith("./"):
        stripped = stripped[2:]
    return stripped.rstrip("/")


def registered_documents(overview_text: str) -> set[str]:
    """Parse overview.md's section 3 table into the registered path set."""
    registered: set[str] = set()
    for match in REGISTRY_ROW_RE.finditer(_registry_section(overview_text)):
        registered.add(_normalize_registered(match.group(1)))
    return registered


def _is_inline_link(span: str) -> bool:
    """Decide whether an inline-code span is a path reference, not prose.

    Only the ``../`` / ``./`` / ``.trae`` prefixed forms qualify; spans
    with whitespace, globs or ``<placeholder>`` brackets are commands,
    glob patterns or naming templates.
    """
    if " " in span or "<" in span or "*" in span or "?" in span:
        return False
    return span.startswith(("../", "./", ".trae"))


def link_candidates(line: str) -> Iterator[str]:
    """Yield every link target candidate on one markdown line."""
    for match in MD_LINK_RE.finditer(line):
        yield match.group(1)
    for match in CODE_SPAN_RE.finditer(line):
        if _is_inline_link(match.group(1)):
            yield match.group(1)


def resolve_target(base_dir: Path, repo_root: Path, target: str) -> Path:
    """Resolve one link target relative to its document (or the repo root).

    Anchors and line suffixes are stripped first; a ``.trae`` prefix
    marks a repository-root relative reference, so it resolves from the
    repo root instead of the document's own directory.
    """
    stripped = target.split("#", 1)[0]
    stripped = LINE_SUFFIX_RE.sub("", stripped)
    if stripped.startswith("./"):
        stripped = stripped[2:]
    stripped = stripped.rstrip("/")
    if not stripped:
        return base_dir
    # ``.trae``-prefixed references are repository-root relative; anchor the
    # check on the path segment so a hypothetical sibling like ``.trae-x``
    # still resolves relative to the document.
    if stripped == ".trae" or stripped.startswith(".trae/"):
        return repo_root / stripped
    return base_dir / stripped


def find_dead_links(
    text: str, base_dir: Path, repo_root: Path, source: str
) -> list[DeadLink]:
    """Scan markdown *text* for relative references missing on disk.

    *base_dir* is the directory the document lives in, *repo_root* the
    repository root backing ``.trae``-prefixed references, and *source*
    the document path shown in reports.  Fenced regions are skipped.
    """
    dead: list[DeadLink] = []
    for lineno, line in iter_lines_outside_fences(text):
        for target in link_candidates(line):
            if target.startswith(EXTERNAL_SCHEMES) or target.startswith("#"):
                continue
            if not resolve_target(base_dir, repo_root, target).exists():
                dead.append(DeadLink(source=source, line=lineno, target=target))
    return dead


def build_report(documents_root: Path, repo_root: Path) -> CorpusReport:
    """Scan the corpus and assemble the full report payload."""
    docs = scan_documents(documents_root)
    overview_rel = "overview.md"
    overview_path = documents_root / overview_rel
    registered = registered_documents(
        overview_path.read_text(encoding="utf-8", errors="replace")
    )
    actual = {doc.rel for doc in docs}
    dead: list[DeadLink] = []
    for rel in sorted(registered | {overview_rel}):
        path = documents_root / rel
        if not path.is_file():
            continue  # stale registry entry; surfaced by the stale diff
        dead.extend(
            find_dead_links(
                path.read_text(encoding="utf-8", errors="replace"),
                path.parent,
                repo_root,
                source=rel,
            )
        )
    return CorpusReport(
        documents_root=documents_root.relative_to(repo_root).as_posix(),
        total_files=len(docs),
        total_lines=sum(doc.lines for doc in docs),
        status_blocks=sum(1 for doc in docs if doc.status_block),
        registered_count=len(registered),
        # overview.md is the registry carrier, not a registerable plan.
        unregistered=tuple(sorted(actual - registered - {overview_rel})),
        stale=tuple(sorted(registered - actual)),
        dead_links=tuple(dead),
    )


def format_report(report: CorpusReport) -> str:
    """Render the report payload as the printed multi-line report."""
    coverage = (
        100.0 * report.status_blocks / report.total_files if report.total_files else 0.0
    )
    dead_docs = {link.source for link in report.dead_links}
    lines = [
        "yate documents index report",
        f"corpus: {report.documents_root}",
        f"markdown files: {report.total_files}",
        f"lines: {report.total_lines}",
        f"status blocks: {report.status_blocks}/{report.total_files} ({coverage:.1f}%)",
        f"registered in overview.md: {report.registered_count}",
        f"unregistered documents: {len(report.unregistered)} (display only)",
        *[f"  - {rel}" for rel in report.unregistered],
        f"stale registry entries: {len(report.stale)}",
        *[f"  - {rel}" for rel in report.stale],
        "dead links in registered documents: "
        f"{len(report.dead_links)} across {len(dead_docs)} documents",
        *[
            f"  - {link.source}:{link.line} -> {link.target}"
            for link in report.dead_links
        ],
    ]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for ``python -m tools.docs.index``."""
    parser = argparse.ArgumentParser(
        prog="python -m tools.docs.index",
        description=(
            "Inventory and relative-link report for the .trae/documents "
            "plan-document corpus."
        ),
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help=(
            "assert zero dead relative links in the registered documents; "
            "exit 1 with the offender list when violated"
        ),
    )
    return parser


def _print_check(report: CorpusReport) -> int:
    """Print the ``--check`` verdict and return the process exit code."""
    if not report.dead_links:
        print(
            "registered documents carry no dead relative links "
            f"({report.registered_count} registered + overview.md)"
        )
        return 0
    print(f"{len(report.dead_links)} dead relative links in registered documents:")
    for link in report.dead_links:
        print(f"  {link.source}:{link.line} -> {link.target}")
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Run the report or the ``--check`` gate; return the exit code."""
    args = build_parser().parse_args(argv)
    repo_root = Path(__file__).resolve().parents[2]
    report = build_report(repo_root / DOCUMENTS_DIR, repo_root)
    if args.check:
        return _print_check(report)
    print(format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
