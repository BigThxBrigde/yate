"""Codec tests for the session snapshot data layer (wave-1, plan-a).

Covers AC9 (corrupt / newer / illegal input never raises or escapes the
workspace root) plus the encode/decode contract of
:mod:`yate.session_snapshot`.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import override

import pytest

from yate.session_snapshot import (
    SNAPSHOT_VERSION,
    LeafSpec,
    SessionSnapshot,
    SplitSpec,
    ViewStateSpec,
    decode_snapshot,
    encode_snapshot,
    is_valid_session_name,
    resolve_path,
)


class _LogCapture(logging.Handler):
    """Collect records from the session-snapshot logger.

    The ``yate`` root logger never propagates (``propagate = False``, see
    ``yate/logs.py``), so pytest's caplog cannot see child-logger records;
    attach this instead (the pattern ``tests/test_diagnostics.py`` uses).
    """

    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    @override
    def emit(self, record: logging.LogRecord) -> None:
        """Collect the record's rendered message."""
        self.messages.append(record.getMessage())


@contextmanager
def _rejections() -> Generator[list[str]]:
    """Attach a capture handler to the snapshot logger for one test body."""
    capture = _LogCapture()
    logger = logging.getLogger("yate.session_snapshot")
    logger.addHandler(capture)
    try:
        yield capture.messages
    finally:
        logger.removeHandler(capture)


def _payload(**overrides: object) -> dict[str, object]:
    """A minimal valid snapshot document (single leaf over two docs)."""
    payload: dict[str, object] = {
        "version": SNAPSHOT_VERSION,
        "workspace_root": "D:/work/proj",
        "docs": ["src/a.py", "src/b.py"],
        "active": 0,
        "active_leaf": 0,
        "tree": {"type": "leaf", "doc": 0, "states": {}},
    }
    payload.update(overrides)
    return payload


def _missing(key: str) -> dict[str, object]:
    """The valid payload with *key* removed (a hand-truncated file)."""
    payload = _payload()
    del payload[key]
    return payload


def _snapshot() -> SessionSnapshot:
    """The canonical three-doc, two-level split snapshot (plan 4.1 row 1)."""
    return SessionSnapshot(
        version=SNAPSHOT_VERSION,
        workspace_root="D:/work/proj",
        docs=("src/a.py", "src/b.py", "README.md"),
        active=1,
        active_leaf=2,
        tree=SplitSpec(
            axis="horizontal",
            sizes=[0.4, 0.6],
            children=[
                LeafSpec(
                    doc=0,
                    states={
                        0: ViewStateSpec(
                            cursor=(1, 2),
                            anchor=None,
                            scroll_col=0,
                            scroll_row=0,
                        )
                    },
                ),
                SplitSpec(
                    axis="vertical",
                    sizes=[0.5, 0.5],
                    children=[
                        LeafSpec(
                            doc=1,
                            states={
                                1: ViewStateSpec(
                                    cursor=(3, 5),
                                    anchor=(3, 5),
                                    scroll_col=7,
                                    scroll_row=4,
                                )
                            },
                        ),
                        LeafSpec(
                            doc=2,
                            states={
                                2: ViewStateSpec(
                                    cursor=(0, 0),
                                    anchor=None,
                                    scroll_col=2,
                                    scroll_row=9,
                                )
                            },
                        ),
                    ],
                ),
            ],
        ),
    )


def test_encode_decode_roundtrip_preserves_snapshot() -> None:
    """A full round trip preserves every snapshot field, field by field."""
    snapshot = _snapshot()
    restored = decode_snapshot(encode_snapshot(snapshot))
    assert restored is not None
    assert restored.version == snapshot.version
    assert restored.workspace_root == snapshot.workspace_root
    assert restored.docs == snapshot.docs
    assert restored.active == snapshot.active
    assert restored.active_leaf == snapshot.active_leaf
    assert restored.tree == snapshot.tree
    # The anchor=None / anchor=(3, 5) states survive as the same quadruples.
    assert isinstance(restored.tree, SplitSpec)
    horizontal = restored.tree
    assert isinstance(horizontal.children[0], LeafSpec)
    assert horizontal.children[0].states[0].anchor is None
    vertical = horizontal.children[1]
    assert isinstance(vertical, SplitSpec)
    leaf1 = vertical.children[0]
    assert isinstance(leaf1, LeafSpec)
    assert leaf1.states[1] == ViewStateSpec(
        cursor=(3, 5), anchor=(3, 5), scroll_col=7, scroll_row=4
    )


def test_decode_snapshot_corrupt_json_returns_none() -> None:
    """Unreadable JSON is rejected with one warning, never an exception."""
    with _rejections() as messages:
        assert decode_snapshot("{not json") is None
    assert len(messages) == 1
    assert messages[0].startswith("session snapshot rejected")


@pytest.mark.parametrize(
    "payload",
    [
        _missing("docs"),
        _missing("tree"),
        _missing("active_leaf"),
        _payload(docs=[1, 2]),
        _payload(tree={"type": "quantum"}),
    ],
    ids=["no-docs", "no-tree", "no-active-leaf", "non-str-docs", "unknown-type"],
)
def test_decode_snapshot_missing_fields_returns_none(
    payload: dict[str, object],
) -> None:
    """Missing or malformed required fields reject with a warning each."""
    with _rejections() as messages:
        assert decode_snapshot(json.dumps(payload)) is None
    assert len(messages) == 1
    assert messages[0].startswith("session snapshot rejected")


def test_decode_snapshot_newer_version_returns_none() -> None:
    """A schema version newer than SNAPSHOT_VERSION is refused outright."""
    with _rejections() as messages:
        assert decode_snapshot(json.dumps(_payload(version=999))) is None
    assert len(messages) == 1
    assert messages[0].startswith("session snapshot rejected")


def test_decode_snapshot_missing_workspace_root_tolerated() -> None:
    """A hand-truncated file without workspace_root reads as a ``None`` root."""
    restored = decode_snapshot(json.dumps(_missing("workspace_root")))
    assert restored is not None
    assert restored.workspace_root is None
    assert restored.docs == ("src/a.py", "src/b.py")


def test_decode_snapshot_out_of_range_active_clamped() -> None:
    """An over-range ``active`` clamps to the last doc instead of rejecting."""
    restored = decode_snapshot(json.dumps(_payload(active=9)))
    assert restored is not None
    assert restored.active == min(9, len(restored.docs) - 1)
    assert restored.active == 1


def test_decode_snapshot_negative_sizes_rejected() -> None:
    """Non-positive split sizes reject with a warning."""
    tree: dict[str, object] = {
        "type": "split",
        "axis": "horizontal",
        "sizes": [-0.5, 1.5],
        "children": [
            {"type": "leaf", "doc": 0, "states": {}},
            {"type": "leaf", "doc": 1, "states": {}},
        ],
    }
    payload = _payload(tree=tree)
    with _rejections() as messages:
        assert decode_snapshot(json.dumps(payload)) is None
    assert len(messages) == 1
    assert messages[0].startswith("session snapshot rejected")


@pytest.mark.parametrize("name", ["demo", "a-b_c9"])
def test_is_valid_session_name_accepts_legal_names(name: str) -> None:
    """Legal slot names: letters, digits, underscores and hyphens."""
    assert is_valid_session_name(name) is True


@pytest.mark.parametrize("name", ["", "../x", "has space", "中文", "a.json"])
def test_is_valid_session_name_rejects_illegal_names(name: str) -> None:
    """Empty, path-escaping, whitespace, non-ASCII and dotted names refuse."""
    assert is_valid_session_name(name) is False


def test_resolve_path_relative_without_root_returns_none() -> None:
    """A relative path without a workspace root is skipped (AC3/AC9)."""
    assert resolve_path("a/b.py", None) is None


def test_resolve_path_absolute_passthrough(tmp_path: Path) -> None:
    """An absolute path string passes through unchanged, root ignored."""
    absolute = tmp_path / "a.py"
    assert resolve_path(absolute.as_posix(), tmp_path) == absolute
