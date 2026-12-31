"""Session persistence tests: codec (wave-1) plus L3 flow wiring (wave-2).

The codec half covers AC9 (corrupt / newer / illegal input never raises or
escapes the workspace root) plus the encode/decode contract of
:mod:`yate.session_snapshot`.  The flow half (plan-b) drives the default-slot
save/restore, named slots and the MRU orchestration through a real
pilot-mounted editor.  The :mksession / :loadsession / :delsession /
:listsession commands are registered by wave-3 (plan-d), so the flow tests
call the :class:`~yate.flows.session_flows.SessionFlows` API directly.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import cast, override

import pytest
from textual.pilot import Pilot

from yate.app import YateApp
from yate.config import YateConfig
from yate.editor_components.modals import OutputScreen
from yate.editor_components.palette import PaletteScreen
from yate.flows.session_flows import SESSIONS_DIR
from yate.services import data_store
from yate.editor_core.document import Document
from yate.services import data_store
from yate.services.events import DocumentClosed, EditorEvent
from yate.session import Leaf
from yate.session import Split as PaneSplit
from yate.session import leaves as pane_leaves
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
from tests.conftest import message_text, wait_until


class _LogCapture(logging.Handler):
    """Collect records from the session-snapshot logger.

    The ``yate`` root logger never propagates (``propagate = False``, see
    ``yate/logs.py``), so pytest's caplog cannot see child-logger records;
    attach this instead (the pattern ``tests/app/test_diagnostics.py`` uses).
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
        explorer_visible=True,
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
    assert restored.explorer_visible == snapshot.explorer_visible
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


def test_decode_snapshot_missing_explorer_visible_tolerated() -> None:
    """A pre-field snapshot (no ``explorer_visible`` key) reads as ``None``."""
    payload = _payload()
    assert "explorer_visible" not in payload
    restored = decode_snapshot(json.dumps(payload))
    assert restored is not None
    assert restored.explorer_visible is None


def test_decode_snapshot_non_bool_explorer_visible_rejected() -> None:
    """A non-boolean ``explorer_visible`` rejects with one warning."""
    with _rejections() as messages:
        payload = _payload(explorer_visible="yes")
        assert decode_snapshot(json.dumps(payload)) is None
    assert len(messages) == 1
    assert messages[0].startswith("session snapshot rejected")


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


# ==========================================================================
# L3 flow wiring (wave-2, plan-b): default-slot save/restore through a real
# pilot-mounted editor, named slots and the MRU orchestration.  The
# :mksession / :loadsession / :delsession / :listsession commands are
# registered by wave-3 (plan-d), so these tests drive the SessionFlows API
# directly.


@contextmanager
def _flow_warnings() -> Generator[list[str]]:
    """Attach a capture handler to the session-flows logger for one test."""
    capture = _LogCapture()
    logger = logging.getLogger("yate.flows.session_flows")
    logger.addHandler(capture)
    try:
        yield capture.messages
    finally:
        logger.removeHandler(capture)


@pytest.fixture
def ws_root(tmp_path: Path) -> Path:
    """Workspace root pre-seeded with the three files the flow tests open."""
    for name, text in (
        ("a.py", "alpha\nbeta\ngamma\n"),
        ("b.py", "bravo one\nbravo two\n"),
        ("c.py", "charlie\n"),
    ):
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path.resolve()


async def _open(app: YateApp, pilot: Pilot[None], path: Path) -> None:
    """Open *path* through the document flows and wait for it to land."""
    app.editor.document_flows.open_path_later(path)
    assert await wait_until(
        pilot,
        lambda: any(
            doc.resolved_path == path.resolve()
            for doc in app.editor.session.docs
        ),
    )


async def _open_and_split(app: YateApp, pilot: Pilot[None], ws_root: Path) -> None:
    """Open the three workspace files and split two panes off."""
    ed = app.editor
    await _open(app, pilot, ws_root / "a.py")
    await _open(app, pilot, ws_root / "b.py")
    await _open(app, pilot, ws_root / "c.py")
    await ed.panes.split_active("vertical", ed.session.docs[1])
    await ed.panes.split_active("horizontal", ed.session.docs[2])


def _leaf_showing(app: YateApp, doc: Document) -> Leaf:
    """The pane leaf currently bound to *doc*."""
    matches = [
        leaf for leaf in pane_leaves(app.editor.panes.root) if leaf.doc is doc
    ]
    assert matches, "no leaf shows the requested document"
    return matches[0]


def _named_slot_payload(ws_root: Path) -> dict[str, object]:
    """A minimal valid named-slot document over the workspace files."""
    return {
        "version": SNAPSHOT_VERSION,
        "workspace_root": ws_root.as_posix(),
        "docs": ["a.py"],
        "active": 0,
        "active_leaf": 0,
        "tree": {"type": "leaf", "doc": 0, "states": {}},
    }


def test_quit_persists_default_slot_with_tabs_and_pane_tree(ws_root: Path) -> None:
    """The unmount save persists tabs, the active index and the pane tree."""
    state: dict[str, int] = {}

    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open_and_split(app, pilot, ws_root)
            ed = app.editor
            # Switch to the second file tab (docs[0] is the pathless seed),
            # then leave through :q semantics.
            ed.panes.apply_doc(_leaf_showing(app, ed.session.docs[2]))
            assert ed.session.index == 2
            state["active_leaf"] = pane_leaves(ed.panes.root).index(
                ed.panes.active
            )
            state["leaves"] = ed.panes.leaf_count
            ed.quit(force=True)
            await pilot.pause()

    asyncio.run(scenario())
    text = data_store.read_text("sessions/default.json")
    assert text is not None
    payload = json.loads(text)
    assert len(payload["docs"]) == 3
    assert payload["active"] == 1
    assert payload["tree"]["type"] == "split"
    assert payload["active_leaf"] == state["active_leaf"]
    assert state["leaves"] == 3


def test_restart_restores_tabs_active_and_viewstates(ws_root: Path) -> None:
    """A restart restores the tab order, the active tab and the view states."""
    saved_cursors: dict[str, tuple[int, int]] = {}

    async def first_run() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open_and_split(app, pilot, ws_root)
            ed = app.editor
            cursors = {"a.py": (2, 1), "b.py": (1, 0), "c.py": (0, 1)}
            for leaf in pane_leaves(ed.panes.root):
                doc = leaf.doc
                assert doc.path is not None
                row, col = cursors[doc.path.name]
                doc.buffer.cursor = (row, col)
                # The snapshot persists the leaf's stored view state; keep
                # the existing entry in sync with the buffer cursor.
                state = leaf.states.get(doc.uid)
                if state is not None:
                    state.cursor = (row, col)
                saved_cursors[doc.path.name] = (row, col)
            ed.quit(force=True)
            await pilot.pause()

    asyncio.run(first_run())

    async def restart() -> None:
        app = YateApp(config=YateConfig(session_restore=True))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await pilot.pause()
            ed = app.editor
            assert [doc.path for doc in ed.session.docs] == [
                ws_root / "a.py",
                ws_root / "b.py",
                ws_root / "c.py",
            ]
            assert ed.session.index == 1
            assert ed.workspace.root == ws_root.resolve()
            assert ed.session.welcome_visible is False
            for leaf in pane_leaves(ed.panes.root):
                assert leaf.doc.path is not None
                state = leaf.states[leaf.doc.uid]
                assert state.cursor == saved_cursors[leaf.doc.path.name]

    asyncio.run(restart())


def test_restore_skips_missing_files_with_warning_and_no_blank_leaf(
    ws_root: Path,
) -> None:
    """A deleted file only drops its own entry; the rest still restores."""
    async def first_run() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open_and_split(app, pilot, ws_root)
            app.editor.quit(force=True)
            await pilot.pause()

    asyncio.run(first_run())
    (ws_root / "b.py").unlink()

    async def restart() -> None:
        with _flow_warnings() as messages:
            app = YateApp(config=YateConfig(session_restore=True))
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                await pilot.pause()
                ed = app.editor
                paths = [doc.path for doc in ed.session.docs]
                assert all(path is not None for path in paths)
                assert [path.name for path in paths if path is not None] == [
                    "a.py",
                    "c.py",
                ]
                assert ed.panes.leaf_count == 2
                for leaf in pane_leaves(ed.panes.root):
                    assert leaf.doc.path is not None
                    assert leaf.doc.path.name in {"a.py", "c.py"}
            assert any("b.py" in message for message in messages)

    asyncio.run(restart())


def test_restore_corrupt_json_starts_pristine(ws_root: Path) -> None:
    """A corrupt default slot starts pristine with one rejected warning."""
    data_store.write_text("sessions/default.json", "{oops")

    async def scenario() -> None:
        with _rejections():
            app = YateApp(config=YateConfig(session_restore=True))
            async with app.run_test(size=(100, 30)) as pilot:
                await pilot.pause()
                await pilot.pause()
                ed = app.editor
                assert len(ed.session.docs) == 1
                assert ed.session.docs[0].path is None

    asyncio.run(scenario())


def test_session_persist_off_skips_save_and_restore(ws_root: Path) -> None:
    """``session_persist = off`` skips both hooks; named slots still work."""
    async def scenario() -> None:
        cfg = YateConfig()
        cfg.session_persist = False
        app = YateApp(target=ws_root, config=cfg)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open(app, pilot, ws_root / "a.py")
            app.editor.quit(force=True)
            await pilot.pause()

    asyncio.run(scenario())
    assert not data_store.resolve("sessions/default.json").exists()

    async def load_named() -> None:
        cfg = YateConfig()
        cfg.session_persist = False
        app = YateApp(config=cfg)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            assert len(app.editor.session.docs) == 1  # the seed only
            data_store.write_text(
                "sessions/demo.json", json.dumps(_named_slot_payload(ws_root))
            )
            await app.editor.session_flows.load_named_session("demo")
            restored = [doc.path for doc in app.editor.session.docs]
            assert all(path is not None for path in restored)
            assert [path.name for path in restored if path is not None] == ["a.py"]

    asyncio.run(load_named())


def test_q_block_and_q_force_snapshot_excludes_unsaved_text(
    ws_root: Path,
) -> None:
    """``:q`` blocks on unsaved text; ``:q!`` persists without the text."""
    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open(app, pilot, ws_root / "a.py")
            # The default vsc keymap inserts plain characters directly.
            await pilot.press("U", "N", "S", "A", "V", "E", "D")
            await pilot.pause()
            ed = app.editor
            assert ed.session.doc.modified
            ed.quit()  # :q -- blocked while a buffer is modified
            assert "unsaved changes" in message_text(app)
            assert ed.session.docs  # the app is still running
            ed.quit(force=True)  # :q!
            await pilot.pause()

    asyncio.run(scenario())
    text = data_store.read_text("sessions/default.json")
    assert text is not None
    assert "a.py" in text
    assert "UNSAVED" not in text


def test_mksession_loadsession_listsession_delsession_roundtrip(
    ws_root: Path,
) -> None:
    """Named slots capture and restore the layout; list and delete work."""
    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open_and_split(app, pilot, ws_root)
            ed = app.editor
            flows = ed.session_flows
            flows.save_named_session("demo")
            assert flows.list_sessions() == ["demo"]
            # Change the layout: close a leaf and switch the active tab.
            assert ed.panes.leaf_count == 3
            await ed.panes.close_active()
            ed.panes.apply_doc(_leaf_showing(app, ed.session.docs[1]))
            # Restore the captured layout.
            await flows.load_named_session("demo")
            assert ed.panes.leaf_count == 3
            assert isinstance(ed.panes.root, PaneSplit)
            assert ed.session.index == 1
            assert ed.session.doc is ed.session.docs[1]
            assert flows.list_sessions() == ["demo"]
            assert flows.delete_session("demo") is True
            assert flows.list_sessions() == []

    asyncio.run(scenario())


def test_loadsession_missing_name_keeps_current_session(ws_root: Path) -> None:
    """A missing slot keeps the current session and reports a warning."""
    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open(app, pilot, ws_root / "a.py")
            ed = app.editor
            docs_before = list(ed.session.docs)
            await ed.session_flows.load_named_session("nope")
            assert list(ed.session.docs) == docs_before
            assert ed.panes.leaf_count == 1
            assert "cannot load session" in message_text(app)

    asyncio.run(scenario())


def test_mksession_rejects_illegal_name(ws_root: Path) -> None:
    """An illegal slot name refuses with a warning and writes nothing."""
    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            flows = app.editor.session_flows
            flows.save_named_session("bad name")
            assert "invalid session name" in message_text(app)
            assert flows.list_sessions() == []

    asyncio.run(scenario())
    assert data_store.names("sessions") == []


def test_restore_does_not_rewrite_recent_order(ws_root: Path) -> None:
    """Restoring a session never rewrites the persisted MRU order (D2)."""
    order = ["c.py", "a.py", "b.py"]
    data_store.write_text(
        "recent.json",
        json.dumps(
            {"version": 1, "paths": [(ws_root / n).as_posix() for n in order]}
        ),
    )
    data_store.write_text(
        "sessions/default.json",
        json.dumps(
            {
                "version": SNAPSHOT_VERSION,
                "workspace_root": ws_root.as_posix(),
                "docs": ["a.py", "b.py", "c.py"],
                "active": 0,
                "active_leaf": 0,
                "tree": {"type": "leaf", "doc": 0, "states": {}},
            }
        ),
    )

    async def scenario() -> None:
        app = YateApp(config=YateConfig(session_restore=True))
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await pilot.pause()
            ed = app.editor
            restored = [doc.path for doc in ed.session.docs]
            assert all(path is not None for path in restored)
            assert [path.name for path in restored if path is not None] == [
                "a.py",
                "b.py",
                "c.py",
            ]
            assert ed.session.recent.items() == tuple(
                (ws_root / name).resolve() for name in order
            )

    asyncio.run(scenario())


def test_document_activation_records_mru_with_skips(ws_root: Path) -> None:
    """Only existing files reach the MRU; pathless buffers never do."""
    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            ed = app.editor
            await _open(app, pilot, ws_root / "a.py")
            ed.document_flows.new_buffer()  # :enew -- pathless, no record
            ed.document_flows.show_welcome()
            await pilot.pause()
            assert ed.session.recent.items() == ((ws_root / "a.py").resolve(),)

    asyncio.run(scenario())


# ==========================================================================
# Command-entry smoke tests (wave-3, plan-d): the :recent / :listsession
# registrations in yate.commands reach the flows built by plan-b / plan-c.


def test_recent_command_opens_recent_palette(ws_root: Path) -> None:
    """``:recent`` pushes the palette in recent mode over a non-empty MRU."""
    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open(app, pilot, ws_root / "a.py")
            await _open(app, pilot, ws_root / "b.py")
            ed = app.editor
            assert len(ed.session.recent.items()) == 2
            entry = ed.commands.get("recent")
            assert entry is not None
            entry.func("")

            def _on_recent_screen() -> bool:
                screen = app.screen
                return isinstance(screen, PaletteScreen) and screen.mode == "recent"

            assert await wait_until(pilot, _on_recent_screen)

    asyncio.run(scenario())


def test_listsession_empty_reports_message(ws_root: Path) -> None:
    """An empty slot list reports on the message line, no output screen."""
    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            ed = app.editor
            assert ed.session_flows.list_sessions() == []
            entry = ed.commands.get("listsession")
            assert entry is not None
            entry.func("")
            await pilot.pause()
            assert "no saved sessions" in message_text(app)
            assert not isinstance(app.screen, OutputScreen)

    asyncio.run(scenario())


def test_mksession_without_name_saves_default_slot(ws_root: Path) -> None:
    """``:mksession`` with no name refreshes the default auto-save slot."""
    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open(app, pilot, ws_root / "a.py")
            ed = app.editor
            entry = ed.commands.get("mksession")
            assert entry is not None
            entry.func("")
            await pilot.pause()
            assert "session saved: default" in message_text(app)
            snapshot = data_store.read_text("sessions/default.json")
            assert snapshot is not None
            assert "a.py" in snapshot

    asyncio.run(scenario())


def test_loadsession_without_name_restores_default_slot(ws_root: Path) -> None:
    """``:loadsession`` with no name restores the default auto-save slot."""
    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open_and_split(app, pilot, ws_root)
            ed = app.editor
            ed.session_flows.save_default_session_explicit()
            assert ed.panes.leaf_count == 3
            await ed.panes.close_active()
            assert ed.panes.leaf_count == 2
            entry = ed.commands.get("loadsession")
            assert entry is not None
            entry.func("")
            assert await wait_until(pilot, lambda: ed.panes.leaf_count == 3)
            assert await wait_until(
                pilot, lambda: "session loaded: default" in message_text(app)
            )

    asyncio.run(scenario())


def test_mksession_default_slot_works_with_persist_off(ws_root: Path) -> None:
    """Explicit default-slot save ignores the session_persist gate (AC5)."""
    async def scenario() -> None:
        cfg = YateConfig()
        cfg.session_persist = False
        app = YateApp(target=ws_root, config=cfg)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open(app, pilot, ws_root / "a.py")
            ed = app.editor
            entry = ed.commands.get("mksession")
            assert entry is not None
            entry.func("")
            await pilot.pause()
            assert "session saved: default" in message_text(app)
            assert data_store.resolve("sessions/default.json").exists()

    asyncio.run(scenario())


def test_explicit_target_startup_skips_restore_but_loads_mru(
    ws_root: Path,
) -> None:
    """An explicit startup path wins over auto-restore; the MRU still loads."""
    data_store.write_text(
        "sessions/default.json", json.dumps(_named_slot_payload(ws_root))
    )
    data_store.write_text(
        "recent.json",
        json.dumps({"version": 1, "paths": [(ws_root / "a.py").as_posix()]}),
    )

    async def scenario() -> None:
        app = YateApp(target=ws_root / "b.py")
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await pilot.pause()
            ed = app.editor
            # The explicit target wins: b.py only, no default-slot restore.
            assert [doc.path for doc in ed.session.docs] == [ws_root / "b.py"]
            assert ed.panes.leaf_count == 1
            # The persisted MRU still loaded on the skipped path, so the
            # exit-time save never loses entries behind an explicit target.
            names = [path.name for path in ed.session.recent.items()]
            assert "a.py" in names

    asyncio.run(scenario())


def test_loadsession_all_paths_gone_keeps_current_session(ws_root: Path) -> None:
    """A slot whose every file vanished refuses without tearing down (R6)."""
    (ws_root / "gone.py").write_text("temp\n", encoding="utf-8")
    payload = _named_slot_payload(ws_root)
    payload["docs"] = ["gone.py"]
    data_store.write_text("sessions/gone.json", json.dumps(payload))
    (ws_root / "gone.py").unlink()

    async def scenario() -> None:
        cfg = YateConfig()
        # The persist gate is off so the exit-time auto-save cannot shadow the
        # slots assertion below (the refused load path is orthogonal to it).
        cfg.session_persist = False
        app = YateApp(target=ws_root / "a.py", config=cfg)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            ed = app.editor
            docs_before = list(ed.session.docs)
            await ed.session_flows.load_named_session("gone")
            assert list(ed.session.docs) == docs_before
            assert ed.panes.leaf_count == 1
            assert "cannot load session" in message_text(app)

    asyncio.run(scenario())
    # A refused load keeps the slot on disk (AC8 keeps sessions listable).
    assert data_store.names("sessions") == ["gone.json"]


def test_loadsession_closes_only_leaving_documents(ws_root: Path) -> None:
    """The named-slot teardown never didCloses the freshly restored docs (M3)."""
    data_store.write_text(
        "sessions/demo.json", json.dumps(_named_slot_payload(ws_root))
    )

    async def scenario() -> None:
        app = YateApp(target=ws_root / "a.py")
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open(app, pilot, ws_root / "b.py")
            ed = app.editor
            closed: list[str] = []

            def _on_closed(payload: object) -> None:
                if isinstance(payload, DocumentClosed):
                    for doc in payload.docs:
                        if doc.path is not None:
                            closed.append(doc.path.name)

            ed.events.subscribe(EditorEvent.DOCUMENT_CLOSED, _on_closed)
            await ed.session_flows.load_named_session("demo")
            # demo holds only a.py: the restored document lands didOpen'd and
            # stays that way; b.py is the only document that leaves the
            # session, so it is the only didClose (round-2 M3 regression).
            assert [doc.path for doc in ed.session.docs] == [ws_root / "a.py"]
            assert closed == ["b.py"]

    asyncio.run(scenario())


def test_loadsession_reused_document_skips_close_reopen(ws_root: Path) -> None:
    """A doc shared by both sessions is reused without a didClose (M3)."""
    payload = _named_slot_payload(ws_root)
    payload["docs"] = ["a.py", "b.py"]
    data_store.write_text("sessions/demo.json", json.dumps(payload))

    async def scenario() -> None:
        app = YateApp(target=ws_root / "a.py")
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            ed = app.editor
            shared = ed.session.docs[0]
            closed: list[str] = []

            def _on_closed(payload: object) -> None:
                if isinstance(payload, DocumentClosed):
                    for doc in payload.docs:
                        if doc.path is not None:
                            closed.append(doc.path.name)

            ed.events.subscribe(EditorEvent.DOCUMENT_CLOSED, _on_closed)
            await ed.session_flows.load_named_session("demo")
            # a.py stays in the session throughout: closing it would send a
            # didClose with no following didOpen and leave the LSP state
            # broken, so the teardown keeps it (same Document object).
            assert ed.session.docs[0] is shared
            assert [doc.path for doc in ed.session.docs] == [
                ws_root / "a.py",
                ws_root / "b.py",
            ]
            assert closed == []

    asyncio.run(scenario())


def test_load_recent_trims_persisted_list_to_mru_size(ws_root: Path) -> None:
    """A persisted MRU longer than mru_size loads trimmed to the cap (N4)."""
    order = ["c.py", "a.py", "b.py"]
    data_store.write_text(
        "recent.json",
        json.dumps(
            {"version": 1, "paths": [(ws_root / n).as_posix() for n in order]}
        ),
    )
    cfg = YateConfig()
    cfg.mru_size = 2

    async def scenario() -> None:
        app = YateApp(target=ws_root / "a.py", config=cfg)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await pilot.pause()
            # The explicit target skips the restore but still loads the MRU;
            # a lowered cap must not resurrect entries it dropped.
            items = app.editor.session.recent.items()
            assert [path.name for path in items] == ["c.py", "a.py"]

    asyncio.run(scenario())


def test_load_recent_deep_nesting_degrades(ws_root: Path) -> None:
    """A deep-nested recent.json degrades to an empty MRU (round-1 m5)."""
    data_store.write_text("recent.json", "[" * 5000 + "]" * 5000)

    async def scenario() -> None:
        app = YateApp(target=ws_root / "a.py")
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            with _flow_warnings() as messages:
                app.editor.session_flows.load_recent()
            assert app.editor.session.recent.items() == ()
            assert any(
                m.startswith("recent document rejected") for m in messages
            )

    asyncio.run(scenario())


def test_decode_snapshot_deep_nesting_rejected() -> None:
    """A pathologically deep JSON tree degrades to None, not RecursionError."""
    with _rejections() as messages:
        assert decode_snapshot('{"tree": ' + "[" * 5000 + "]" * 5000 + "}") is None
    assert len(messages) == 1
    assert messages[0].startswith("session snapshot rejected")


def test_welcome_page_lists_slots_and_recent_files(
    ws_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """welcome-recents plan-a: the provider feeds slots + MRU into the page.

    A welcome view renders both data sections from the ``welcome_data``
    provider snapshot once ``:enew`` + ``:welcome`` re-enter the page: the
    named session slots (alphabetical) and the MRU order (newest first).
    """

    async def scenario() -> None:
        monkeypatch.setattr(
            "yate.editor_components.view._WELCOME_SNAPSHOT_INTERVAL", 0.0
        )
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.pause()
            flows = app.editor.session_flows
            await _open(app, pilot, ws_root / "a.py")
            await _open(app, pilot, ws_root / "b.py")
            flows.save_named_session("demo")
            # The provider's raw sources, asserted through public API:
            # alphabetical slots and the MRU in newest-first order.
            assert flows.list_sessions() == ["demo"]
            assert app.editor.session.recent.items() == (
                (ws_root / "b.py").resolve(),
                (ws_root / "a.py").resolve(),
            )
            # :enew then :welcome: an empty unnamed active doc with the
            # flag re-enabled is the official re-entry into the welcome
            # page, which now carries both sections from the snapshot.
            app.editor.document_flows.new_buffer()
            app.editor.document_flows.show_welcome()
            await pilot.pause()
            view = app.editor.panes.active_view
            assert view is not None
            # With the probe interval zeroed the next render re-reads the provider;
            # poll the rendered page instead of sleeping past the 1 Hz throttle.
            def welcome_ready() -> bool:
                rendered_text = " ".join(view.render_line(y).text for y in range(40))
                return (
                    "recent sessions" in rendered_text
                    and ":loadsession demo" in rendered_text
                )

            assert await wait_until(pilot, welcome_ready)
            rendered = " ".join(view.render_line(y).text for y in range(40))
            assert "recent sessions" in rendered
            assert ":loadsession demo" in rendered
            assert "recent files" in rendered
            assert "b.py" in rendered
            assert "a.py" in rendered

    asyncio.run(scenario())


def test_restore_applies_the_saved_explorer_state(ws_root: Path) -> None:
    """Explorer chrome round-trips (flag + widgets stay in sync).

    Regression for the two-press ``:explorer`` bug: the restore used to
    swap the workspace root without re-syncing the sidebar, leaving
    ``display`` trailing the flag so the first toggle flipped the flag
    with nothing to show on screen.
    """

    async def scenario() -> None:
        app = YateApp(target=ws_root)  # dir launch: explorer starts visible
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open(app, pilot, ws_root / "a.py")
            app.editor.session_flows.save_default_session()

        app2 = YateApp(config=YateConfig(session_restore=True), target=None)
        async with app2.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            ed = app2.editor
            assert ed.restore_session_on_mount
            assert [
                d.path.name if d.path else None for d in ed.session.docs
            ] == ["a.py"]
            assert ed.explorer_visible is True
            assert ed.explorer_tree.display is True
            assert ed.sidebar.display is True
            # flag and display move together: one toggle = one state flip
            ed.toggle_explorer()
            assert ed.explorer_visible is False
            assert ed.explorer_tree.display is False

    asyncio.run(scenario())


def test_restore_without_explorer_field_keeps_the_live_flag(ws_root: Path) -> None:
    """A pre-field snapshot (``explorer_visible: null``) keeps the flag."""

    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open(app, pilot, ws_root / "a.py")
            app.editor.session_flows.save_default_session()

        # Hand-strip the new field: an older yate wrote no such key.  This
        # runs AFTER the first app exits -- its unmount auto-save would
        # otherwise write the field right back.
        slot = f"{SESSIONS_DIR}/default.json"
        payload = cast(
            dict[str, object],
            json.loads(data_store.read_text(slot) or "{}"),
        )
        payload.pop("explorer_visible", None)
        data_store.write_text(slot, json.dumps(payload))

        app2 = YateApp(config=YateConfig(session_restore=True), target=None)
        async with app2.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            ed = app2.editor
            assert ed.restore_session_on_mount
            assert [
                d.path.name if d.path else None for d in ed.session.docs
            ] == ["a.py"]
            # Plain launch starts hidden; the restore must not touch it.
            assert ed.explorer_visible is False
            assert ed.explorer_tree.display is False
            # One toggle reveals it: flag and widgets stay in sync.
            ed.toggle_explorer()
            assert ed.explorer_visible is True
            assert ed.explorer_tree.display is True

    asyncio.run(scenario())


def test_loadsession_never_hides_the_explorer(ws_root: Path) -> None:
    """A named load must not collapse a sidebar the user opened.

    The slot was captured from an explorer-hidden run (file launch saves
    ``explorer_visible: false``); loading it after the user revealed the
    sidebar keeps it visible.  Only a snapshot that says visible may flip
    the flag, and only towards showing.
    """

    async def scenario() -> None:
        app = YateApp(target=ws_root / "a.py")  # file launch: explorer hidden
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            flows = app.editor.session_flows
            flows.save_named_session("demo")
            app.editor.toggle_explorer()
            assert app.editor.explorer_visible is True
            await flows.load_named_session("demo")
            assert [d.path.name if d.path else None for d in
                    app.editor.session.docs] == ["a.py"]
            assert app.editor.explorer_visible is True
            assert app.editor.explorer_tree.display is True
            assert app.editor.sidebar.display is True

    asyncio.run(scenario())


def test_plain_launch_does_not_restore_by_default(ws_root: Path) -> None:
    """``session_restore`` defaults off: a plain launch ignores the slot.

    The exit-time save keeps running (``session_persist``), so opting in
    later restores the last exit state; the default stays a pristine
    welcome page.
    """

    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open(app, pilot, ws_root / "a.py")
            app.editor.session_flows.save_default_session()

        app2 = YateApp(target=None)  # default config: restore is opt-in
        async with app2.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            ed = app2.editor
            assert not ed.restore_session_on_mount
            assert [d.path for d in ed.session.docs] == [None]
            assert ed.session.welcome_visible is True

    asyncio.run(scenario())


def test_welcome_command_switches_to_an_empty_buffer(ws_root: Path) -> None:
    """``:welcome`` on a file doc lands on the page, not just the message."""

    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            await _open(app, pilot, ws_root / "a.py")
            ed = app.editor
            docs_before = len(ed.session.docs)
            ed.document_flows.show_welcome()
            await pilot.pause()
            doc = ed.session.docs[ed.session.index]
            assert doc.path is None  # fresh empty unnamed buffer
            assert len(ed.session.docs) == docs_before + 1
            view = ed.panes.active_view
            assert view is not None
            # The welcome banner renders on the switched-to buffer.
            assert "██╗" in view.render_line(1).text

    asyncio.run(scenario())


def test_welcome_command_on_empty_buffer_adds_no_buffer(ws_root: Path) -> None:
    """``:welcome`` with the seed doc active changes nothing but the flag."""

    async def scenario() -> None:
        app = YateApp(target=ws_root)
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.pause()
            ed = app.editor
            docs_before = len(ed.session.docs)
            ed.document_flows.show_welcome()
            await pilot.pause()
            assert len(ed.session.docs) == docs_before
            assert ed.session.welcome_visible is True
            view = ed.panes.active_view
            assert view is not None
            # The welcome banner renders on the seed buffer.
            assert "██╗" in view.render_line(1).text

    asyncio.run(scenario())
