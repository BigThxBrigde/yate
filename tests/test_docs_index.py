"""Tests for the ``tools.docs.index`` corpus report generator.

The assertions run against the real ``.trae/documents`` corpus checked
into this repository: the registry parsed from overview.md's section 3
table must be non-empty, overview.md itself must carry no dead relative
link, and the ``.trae/rules`` documents must stay within the one known
unresolvable forward reference.  A synthetic corpus pins the scanner's
resolution rules, including the reference kinds it must skip.

Deviation note: the 2026-12-18 arch review claimed the registered
documents carry zero dead links; the current corpus does not (the
registered set holds hundreds of historical references to renamed and
deleted paths).  Per the task ruling the corpus-wide assertion is
therefore narrowed to overview.md itself plus ``.trae/rules``, and the
known rules finding is pinned by ``RULES_DEAD_ALLOWLIST`` instead of
being hidden.
"""

from __future__ import annotations

from pathlib import Path

from tools.docs.index import (
    build_report,
    classify_status,
    count_violations,
    find_dead_links,
    registered_documents,
    scan_documents,
)

PROJECT = Path(__file__).resolve().parents[1]
DOCUMENTS = PROJECT / ".trae" / "documents"
RULES = PROJECT / ".trae" / "rules"
ARCH_DOCS = PROJECT / "docs" / "architecture"

#: doc-conventions.md cites the ``archive/`` directory that the 90-day
#: archival convention will create on its first migration batch; until
#: then it is the only allowed unresolvable reference under .trae/rules.
RULES_DEAD_ALLOWLIST = {".trae/documents/archive/"}


def test_registered_document_set_is_nonempty() -> None:
    overview = DOCUMENTS / "overview.md"
    registered = registered_documents(overview.read_text(encoding="utf-8"))
    assert registered, "overview.md section 3 registry parsed to an empty set"
    # A real registry row, not a regex artifact.
    assert "app-layering-refactoring-plans/overview.md" in registered


def test_corpus_scan_covers_the_real_corpus() -> None:
    docs = scan_documents(DOCUMENTS)
    rels = {doc.rel for doc in docs}
    assert "overview.md" in rels
    assert all(doc.lines > 0 for doc in docs)
    assert all(not rel.startswith(("/", "\\")) for rel in rels)


def test_overview_md_has_no_dead_relative_links() -> None:
    overview = DOCUMENTS / "overview.md"
    dead = find_dead_links(
        overview.read_text(encoding="utf-8"), DOCUMENTS, PROJECT, "overview.md"
    )
    assert dead == []


def test_rules_documents_stay_within_the_known_dead_reference() -> None:
    found: set[str] = set()
    for path in sorted(RULES.glob("*.md")):
        dead = find_dead_links(
            path.read_text(encoding="utf-8"), RULES, PROJECT, path.name
        )
        found |= {link.target for link in dead}
    assert found <= RULES_DEAD_ALLOWLIST


def test_architecture_contract_has_no_dead_relative_links() -> None:
    found: set[str] = set()
    for path in sorted(ARCH_DOCS.glob("*.md")):
        dead = find_dead_links(
            path.read_text(encoding="utf-8"), ARCH_DOCS, PROJECT, path.name
        )
        found |= {link.target for link in dead}
    assert found == set()


def test_build_report_aggregates_the_real_corpus() -> None:
    report = build_report(DOCUMENTS, PROJECT)
    assert report.total_files > 0
    assert report.total_lines > report.total_files
    assert report.registered_count > 0
    assert "overview.md" not in report.unregistered
    assert not report.stale
    # Positive control: the scanner must keep finding the corpus's
    # known-dead references; drop this assert once the registered
    # documents have been cleaned up and carry none.
    assert report.dead_links


def test_overview_counts_match_the_corpus() -> None:
    """overview.md's section 1 numbers equal the measured corpus (P1-4).

    The numbers used to be hand-maintained and had drifted by 104 files
    (582 vs 686) while the workflow ran the report in exit-0 mode, so the
    drift could never fail anything.  ``--write`` now generates the block
    and ``--check`` (also wired into docs-consistency.yml) asserts it; this
    test pins the same comparison locally, with a one-file negative drill.
    """
    report = build_report(DOCUMENTS, PROJECT)
    text = (DOCUMENTS / "overview.md").read_text(encoding="utf-8")
    assert count_violations(text, report) == []
    needle = f"共 **{report.total_files}** 篇"
    assert needle in text
    drifted = text.replace(needle, f"共 **{report.total_files + 1}** 篇", 1)
    violations = count_violations(drifted, report)
    assert any(item.startswith("total:") for item in violations), violations


def test_status_classification_reads_the_earliest_marker() -> None:
    """A status line is classified by its leading marker, not a keyword scan."""
    assert (
        classify_status(
            "> **实施状态**：✅ 已实施 —— 原状态头「仅为计划，未实施」作废"
        )
        == "done"
    )
    assert classify_status("> **实施状态**：❌ 未实施 —— 待批准") == "pending"
    assert classify_status("> **实施状态**：📌 已被取代 —— 见新计划") == "superseded"
    assert classify_status("> **实施状态**：未开始。批准后执行") == "pending"


def test_find_dead_links_resolution_rules(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "target.md").write_text("x", encoding="utf-8")
    (tmp_path / "target.md").write_text("x", encoding="utf-8")
    text = "\n".join(
        [
            "[ok](target.md)",
            "[dead](missing.md)",
            "[anchored ok](target.md#section)",
            "[external](https://example.com/x.md)",
            "[anchor only](#top)",
            "`../target.md` and `./target.md` resolve",
            "`../missing.md` is dead",
            "`.venv/Scripts/python.exe -m pytest` command skipped",
            "`.trae/rules/*.md` glob skipped",
            "`.trae/documents/<task>-plan.md` placeholder skipped",
            "`regular_code` skipped",
            "```",
            "[fenced](missing.md)",
            "```",
            "[root-relative](yate/app.py)",
            "[comma anchor](target.md:12-19,33-40)",
        ]
    )
    dead = find_dead_links(text, docs, PROJECT, "docs/doc.md")
    assert {(link.line, link.target) for link in dead} == {
        (2, "missing.md"),
        (7, "../missing.md"),
        (15, "yate/app.py"),
    }
