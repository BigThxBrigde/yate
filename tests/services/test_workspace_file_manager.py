"""Unit tests for the file-manager support surface of Workspace.

Covers the L0 additions from the file-manager plan: ``EntryStat`` /
``Workspace.stat_entry`` metadata snapshots, ``human_size`` formatting,
the Windows drive-letter virtual level (``list_drives``), and
cross-directory copy / move with explicit existing-target rejection.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from yate.services.workspace import Workspace, human_size


def make_source_file(directory: Path) -> Path:
    """Create ``file.txt`` with known content inside *directory*."""
    target = directory / "file.txt"
    target.write_text("hello")
    return target


def test_validate_name_rejects_windows_reserved_names_and_trailing_dot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Windows device names and trailing dots must fail validation clearly."""
    import yate.services.workspace as workspace_module

    monkeypatch.setattr(workspace_module.os, "name", "nt")
    with pytest.raises(ValueError, match="reserved"):
        Workspace.validate_name("aux")
    with pytest.raises(ValueError, match="dot or space"):
        Workspace.validate_name("foo.")
    monkeypatch.undo()
    assert Workspace.validate_name("plain.txt") == "plain.txt"


def test_validate_name_allows_trailing_dot_off_windows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A trailing dot is only stripped by Win32; POSIX names may end in one."""
    import yate.services.workspace as workspace_module

    monkeypatch.setattr(workspace_module.os, "name", "posix")
    assert Workspace.validate_name("foo.") == "foo."


def test_validate_name_rejects_console_device_variants(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CONIN$ / CONOUT$ and the superscript COM variants are reserved too."""
    import yate.services.workspace as workspace_module

    monkeypatch.setattr(workspace_module.os, "name", "nt")
    for name in ("conin$", "CONOUT$", "com\u00b9.txt"):
        with pytest.raises(ValueError, match="reserved"):
            Workspace.validate_name(name)


def test_validate_name_rejects_control_characters() -> None:
    """Embedded control characters are refused on every platform."""
    for name in ("a\x00b", "tab\there", "nl\nname", "a\x7fb", "a\x85b", "a\u200bb"):
        with pytest.raises(ValueError, match="control characters"):
            Workspace.validate_name(name)


def test_stat_entry_returns_size_mtime_and_posix_fields(tmp_path: Path) -> None:
    """A 2048-byte file reports its size, a live mtime, and owner fields."""
    target = tmp_path / "blob.bin"
    target.write_bytes(b"x" * 2048)
    st = Workspace().stat_entry(target)
    assert st.size == 2048
    assert st.mtime_ns > 0
    if sys.platform == "win32":
        assert st.owner is None
        assert st.group is None
    else:
        # The file was just created by this process, so pwd/grp resolve.
        assert isinstance(st.owner, str)
        assert isinstance(st.group, str)


def test_stat_entry_dir_reports_zero_size(tmp_path: Path) -> None:
    """A directory reports size 0 (the ls convention) and a live nlink."""
    st = Workspace().stat_entry(tmp_path)
    assert st.size == 0
    if sys.platform == "win32":
        # Windows stat reports nlink == 1 for directories (measured on
        # CPython nt); the >= 2 hard-link convention is POSIX-only.
        assert st.nlink >= 1
    else:
        assert st.nlink >= 2


def test_stat_entry_missing_path_degrades_to_zeroes(tmp_path: Path) -> None:
    """A vanished entry degrades to an all-zero stat instead of raising."""
    st = Workspace().stat_entry(tmp_path / "gone.txt")
    assert st.size == 0
    assert st.mtime_ns == 0


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (0, "0"),
        (1023, "1023"),
        (1024, "1K"),
        (1536, "1.5K"),
        (2621440, "2.5M"),
        (188743680, "180M"),
        (int(1.2 * 1024**3), "1.2G"),
    ],
)
def test_human_size_formats_binary_units(raw: int, expected: str) -> None:
    """Byte counts format in 1024-based units with trimmed decimals."""
    assert human_size(raw) == expected


def test_list_drives_empty_on_posix_and_sorted_on_windows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The drive level is empty on POSIX and letter-sorted on Windows."""
    monkeypatch.setattr(sys, "platform", "posix")
    assert Workspace().list_drives() == []
    monkeypatch.setattr(sys, "platform", "win32")
    drives = Workspace().list_drives()
    letters = [entry.name for entry in drives]
    assert letters == sorted(letters)
    assert all(entry.is_dir for entry in drives)


def test_copy_entry_copies_file_and_dir_recursively(tmp_path: Path) -> None:
    """copy_entry copies files (copy2) and directories (copytree) and
    rejects an already-existing target."""
    ws = Workspace()
    src_dir = tmp_path / "dir_a"
    src_dir.mkdir()
    source = make_source_file(src_dir)
    dest_dir = tmp_path / "dir_b"
    dest_dir.mkdir()

    copied_file = ws.copy_entry(source, dest_dir)
    assert copied_file == dest_dir / "file.txt"
    assert copied_file.read_text() == "hello"
    assert source.exists()  # the source is preserved

    copied_dir = ws.copy_entry(src_dir, dest_dir)
    assert (copied_dir / "file.txt").read_text() == "hello"

    with pytest.raises(FileExistsError):
        ws.copy_entry(source, dest_dir)


def test_move_entry_renames_into_dir_and_rejects_existing(tmp_path: Path) -> None:
    """move_entry relocates the entry (source disappears) and refuses to
    overwrite an existing target, leaving the source in place."""
    ws = Workspace()
    source = make_source_file(tmp_path)
    dest_dir = tmp_path / "dir_b"
    dest_dir.mkdir()

    moved = ws.move_entry(source, dest_dir)
    assert moved == dest_dir / "file.txt"
    assert moved.read_text() == "hello"
    assert not source.exists()

    source.write_text("again")
    with pytest.raises(FileExistsError):
        ws.move_entry(source, dest_dir)
    assert source.exists()  # the source is untouched on rejection


def test_copy_entry_rejects_copying_dir_into_own_subtree(tmp_path: Path) -> None:
    """Copying a directory into its own subtree is refused via OSError.

    Without the guard ``shutil.copytree`` would recurse into itself until
    ``RecursionError`` (not caught by the paste handler) and leave a deep
    garbage tree behind; the guard must raise before touching anything.
    """
    ws = Workspace()
    src_dir = tmp_path / "A"
    (src_dir / "sub").mkdir(parents=True)
    make_source_file(src_dir)

    with pytest.raises(OSError):
        ws.copy_entry(src_dir, src_dir / "sub")

    # The source tree is unchanged and no copy residue is left behind.
    assert (src_dir / "file.txt").read_text() == "hello"
    assert [entry.name for entry in (src_dir / "sub").iterdir()] == []


def test_copy_entry_unrelated_destinations_unaffected(tmp_path: Path) -> None:
    """The subtree guard does not over-block: a directory copied to an
    unrelated destination still succeeds, and file-path behavior is
    unchanged."""
    ws = Workspace()
    src_dir = tmp_path / "A"
    src_dir.mkdir()
    make_source_file(src_dir)
    dest_dir = tmp_path / "B"
    dest_dir.mkdir()

    copied_dir = ws.copy_entry(src_dir, dest_dir)
    assert copied_dir == dest_dir / "A"
    assert (copied_dir / "file.txt").read_text() == "hello"

    copied_file = ws.copy_entry(src_dir / "file.txt", dest_dir)
    assert copied_file == dest_dir / "file.txt"
    assert copied_file.read_text() == "hello"


def test_copy_move_reject_escape_via_existing_target(tmp_path: Path) -> None:
    """A pre-existing same-named target blocks both copy and move."""
    ws = Workspace()
    src_dir = tmp_path / "dir_a"
    src_dir.mkdir()
    source = make_source_file(src_dir)
    dest_dir = tmp_path / "dir_b"
    dest_dir.mkdir()
    (dest_dir / "file.txt").write_text("keep me")

    with pytest.raises(FileExistsError):
        ws.copy_entry(source, dest_dir)
    with pytest.raises(FileExistsError):
        ws.move_entry(source, dest_dir)
    assert (dest_dir / "file.txt").read_text() == "keep me"


def test_move_entry_rejects_moving_dir_into_own_subtree(tmp_path: Path) -> None:
    """Moving a directory into its own subtree is refused via OSError.

    ``shutil.move`` would otherwise recursively copy the source into
    itself while consuming it; the guard must raise before touching
    anything, leaving the source tree intact.
    """
    ws = Workspace()
    src_dir = tmp_path / "src"
    (src_dir / "child").mkdir(parents=True)
    make_source_file(src_dir)

    with pytest.raises(OSError, match="cannot move src into itself"):
        ws.move_entry(src_dir, src_dir / "child")
    assert src_dir.exists()
    assert (src_dir / "child").exists()


def test_move_entry_rejects_self_nesting_across_mocked_volume(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The self-nesting guard fires before ``shutil.move`` is reached.

    A mocked ``shutil.move`` that raises ``AssertionError`` if called
    covers the cross-volume recursion branch without real volumes: the
    guard must reject the move before the cross-volume copy path runs.
    """
    ws = Workspace()
    src_dir = tmp_path / "src"
    (src_dir / "child").mkdir(parents=True)
    make_source_file(src_dir)

    def fake_move(src: str, dst: str) -> str:
        raise AssertionError("shutil.move must not be called")

    monkeypatch.setattr(shutil, "move", fake_move)
    with pytest.raises(OSError):
        ws.move_entry(src_dir, src_dir / "child")


def test_move_entry_same_dir_target_still_raises_file_exists_error(
    tmp_path: Path,
) -> None:
    """The existing-target rejection keeps its ``FileExistsError`` type
    and a regular unrelated move still returns the expected path."""
    ws = Workspace()
    source = make_source_file(tmp_path)
    dest_dir = tmp_path / "dir_b"
    dest_dir.mkdir()
    (dest_dir / "file.txt").write_text("occupied")

    with pytest.raises(FileExistsError):
        ws.move_entry(source, dest_dir)
    assert source.exists()  # the source is untouched on rejection

    other_dir = tmp_path / "dir_c"
    other_dir.mkdir()
    moved = ws.move_entry(source, other_dir)
    assert moved == other_dir / "file.txt"
    assert moved.read_text() == "hello"
