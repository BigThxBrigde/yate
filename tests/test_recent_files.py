"""Model tests for the session recent-files MRU (wave-1, plan-a).

Locks the :class:`yate.session.RecentFiles` behavior the Ctrl+P recent
group and the ``recent.json`` restore build on (AC6/AC7 model side).
"""

from __future__ import annotations

from pathlib import Path

from yate.session import RecentFiles


def test_record_dedupes_by_resolved_path(tmp_path: Path) -> None:
    """Recording the same path twice keeps a single entry."""
    recent = RecentFiles()
    path = tmp_path / "a.py"
    recent.record(path, cap=10)
    recent.record(path, cap=10)
    assert len(recent.items()) == 1


def test_record_moves_existing_path_to_front(tmp_path: Path) -> None:
    """Re-recording a path promotes it; the others keep their order."""
    recent = RecentFiles()
    p1 = tmp_path / "p1.py"
    p2 = tmp_path / "p2.py"
    p3 = tmp_path / "p3.py"
    recent.record(p1, cap=10)
    recent.record(p2, cap=10)
    recent.record(p3, cap=10)
    recent.record(p1, cap=10)
    assert recent.items() == (p1.resolve(), p3.resolve(), p2.resolve())


def test_record_trim_to_cap(tmp_path: Path) -> None:
    """A lowered cap drops the tail; the newest entries stay up front."""
    recent = RecentFiles()
    p1 = tmp_path / "p1.py"
    p2 = tmp_path / "p2.py"
    p3 = tmp_path / "p3.py"
    recent.record(p1, cap=2)
    recent.record(p2, cap=2)
    recent.record(p3, cap=2)
    assert recent.items() == (p3.resolve(), p2.resolve())


def test_record_cap_zero_clears(tmp_path: Path) -> None:
    """``cap=0`` means "no MRU tracking": recording leaves an empty list."""
    recent = RecentFiles()
    recent.record(tmp_path / "p1.py", cap=0)
    assert recent.items() == ()


def test_rank_of_returns_recency_index(tmp_path: Path) -> None:
    """Ranks are 0-based recency positions; absent paths rank ``None``."""
    recent = RecentFiles()
    p1 = tmp_path / "p1.py"
    p2 = tmp_path / "p2.py"
    p3 = tmp_path / "p3.py"
    recent.record(p1, cap=10)
    recent.record(p2, cap=10)
    assert recent.rank_of(p1) == 1
    assert recent.rank_of(p2) == 0
    assert recent.rank_of(p3) is None


def test_trim_lower_cap_drops_tail(tmp_path: Path) -> None:
    """``trim`` applies a lowered cap immediately, keeping the newest."""
    recent = RecentFiles()
    p1 = tmp_path / "p1.py"
    p2 = tmp_path / "p2.py"
    p3 = tmp_path / "p3.py"
    recent.record(p1, cap=10)
    recent.record(p2, cap=10)
    recent.record(p3, cap=10)
    recent.trim(1)
    assert recent.items() == (p3.resolve(),)


def test_trim_zero_clears_all(tmp_path: Path) -> None:
    """``trim(0)`` clears the list entirely."""
    recent = RecentFiles()
    recent.record(tmp_path / "p1.py", cap=10)
    recent.record(tmp_path / "p2.py", cap=10)
    recent.trim(0)
    assert recent.items() == ()


def test_replace_all_dedupes_keeping_first_position(tmp_path: Path) -> None:
    """A restore load dedups repeats, keeping the first occurrence's slot."""
    recent = RecentFiles()
    p1 = tmp_path / "p1.py"
    p2 = tmp_path / "p2.py"
    recent.replace_all([p1, p2, p1])
    assert recent.items() == (p1.resolve(), p2.resolve())
