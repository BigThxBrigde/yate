"""Verb-injection seams of the three decoupled flows (arch-audit plan-h).

Every flow here is built from plain callables only -- no
``editor_components`` object ever crosses a constructor -- and the AST scan
pins that the three decoupled modules carry no widget import (the core
assertion of plan-h).  The remaining frozen flows keep their registered
coupling: the negative control proves the scan is not vacuously green.
"""

from __future__ import annotations

import ast
import asyncio
import json
import time
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import cast

import pytest

from yate.config import YateConfig
from yate.editor_core import Document
from yate.editor_lsp.manager import LspManager
from yate.editor_lsp.navigation import LspLocation
from yate.editor_lsp.protocol import uri_to_path
from yate.flows import SpawnFn
from yate.flows.completion_flows import CompletionFlows
from yate.flows.document_flows import DocumentFlows, ExplorerUi
from yate.flows.lsp_navigation_flows import LspNavigationFlows, NavRow
from yate.flows.session_flows import PaneVerbs, SessionFlows
from yate.services.events import EventHub
from yate.services.workspace import Workspace
from yate.session import EditorSession, Leaf
from yate.session_snapshot import (
    SNAPSHOT_VERSION,
    LeafSpec,
    NodeSpec,
    SessionSnapshot,
    encode_snapshot,
)

#: The three modules plan-h decoupled from ``editor_components``.
DECOUPLED_FLOWS: tuple[str, ...] = (
    "session_flows.py",
    "document_flows.py",
    "lsp_navigation_flows.py",
)

#: A frozen flow that legitimately keeps its registered widget coupling.
STILL_COUPLED_FLOW: str = "overlay_flows.py"


def _editor_components_imports(path: Path) -> list[str]:
    """Every ``yate.editor_components*`` import module in one source file."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module.startswith("yate.editor_components"):
                found.append(node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("yate.editor_components"):
                    found.append(alias.name)
    return found


async def _wait_until(
    predicate: Callable[[], bool], timeout: float = 2.0
) -> bool:
    """Poll *predicate* every loop turn; ``False`` on timeout (no sleeps)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        await asyncio.sleep(0)
        if predicate():
            return True
    return predicate()


def _spawn_shim(
    fn: Callable[[], Coroutine[object, object, None]], **_kwargs: object
) -> object:
    """Stand-in for ``App.run_worker``: run the coroutine function as a task."""
    return asyncio.get_running_loop().create_task(fn())


def _no_spawn(*_args: object, **_kwargs: object) -> None:
    """Spawn stand-in: no background worker is ever started here."""
    return None


def _session_with_doc(
    tmp_path: Path, name: str = "a.py"
) -> tuple[EditorSession, Document, Path]:
    """A real session whose active document is a real temp file."""
    source = tmp_path / name
    source.write_text("alpha\n", encoding="utf-8")
    session = EditorSession(YateConfig())
    session.new_buffer()
    doc = Document.open(source)
    session.docs[session.index] = doc
    return session, doc, source


class _RecordingCompletion:
    """The one ``CompletionFlows`` method the document flows call."""

    def __init__(self) -> None:
        self.closes = 0

    def close(self) -> None:
        """Count one popup dismissal."""
        self.closes += 1


def test_session_flows_stores_and_restores_via_verbs_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pane verbs receive every call; no L2 object is ever passed in.

    Positive paths: the save leg hands the snapshot verb the caller-owned
    doc-index resolver and encodes its ``(spec, ordinal)`` result; the
    restore legs receive ``(spec, ordinal, resolve)`` verbatim and drive
    ``reconcile`` / ``apply_doc`` afterwards.  Negative paths (risk 1):
    a ``None`` snapshot prunes the write entirely and a ``False`` restore
    degrades to the refusal message.
    """
    session, doc, source = _session_with_doc(tmp_path)
    config = YateConfig()
    events = EventHub(report_failure=lambda text: None)
    calls: list[str] = []
    snapshot_args: list[Callable[[Document], int | None]] = []
    restore_args: list[tuple[NodeSpec, int, Callable[[int], Document | None]]] = []
    messages: list[tuple[str, str]] = []
    writes: list[tuple[str, str]] = []

    def snapshot(
        resolve: Callable[[Document], int | None],
    ) -> tuple[LeafSpec, int] | None:
        calls.append("snapshot")
        snapshot_args.append(resolve)
        return (LeafSpec(doc=0, states={}), 0)

    def restore(
        spec: NodeSpec,
        ordinal: int,
        resolve: Callable[[int], Document | None],
    ) -> bool:
        calls.append("restore")
        restore_args.append((spec, ordinal, resolve))
        return True

    async def reconcile(leaf: Leaf) -> None:
        calls.append("reconcile")

    verbs = PaneVerbs(
        active_leaf=lambda: Leaf(1, doc),
        apply_doc=lambda leaf: calls.append("apply_doc"),
        capture=lambda: calls.append("capture"),
        snapshot=snapshot,
        restore=restore,
    )
    flows = SessionFlows(
        config,
        session,
        Workspace(),
        events,
        open_for_restore=lambda path: doc,
        pane_verbs=verbs,
        reconcile=reconcile,
        close_documents=lambda docs: None,
        refresh_explorer=lambda: None,
        read_explorer_visible=lambda: True,
        set_explorer_visible=lambda visible: None,
        message=lambda text, kind: messages.append((text, kind)),
    )

    snapshot_text = encode_snapshot(
        SessionSnapshot(
            version=SNAPSHOT_VERSION,
            workspace_root=None,
            docs=(source.as_posix(),),
            active=0,
            active_leaf=0,
            tree=LeafSpec(doc=0, states={}),
            explorer_visible=True,
        )
    )

    def fake_read(name: str) -> str | None:
        return snapshot_text if name.startswith("sessions/") else None

    def fake_write(name: str, text: str) -> None:
        writes.append((name, text))

    monkeypatch.setattr("yate.flows.session_flows.write_text", fake_write)
    monkeypatch.setattr("yate.flows.session_flows.read_text", fake_read)

    flows.save_named_session("demo")
    assert "capture" in calls and "snapshot" in calls
    resolver = snapshot_args[0]
    assert resolver(doc) == 0
    assert len(writes) == 1 and writes[0][0] == "sessions/demo.json"
    payload = json.loads(writes[0][1])
    assert payload["tree"]["doc"] == 0 and payload["active_leaf"] == 0

    assert flows.restore_last_session() is True
    assert "restore" in calls
    spec, ordinal, resolve_doc = restore_args[0]
    assert spec == LeafSpec(doc=0, states={})
    assert ordinal == 0
    assert resolve_doc(0) is doc

    async def load() -> None:
        await flows.load_named_session("demo")

    asyncio.run(load())
    assert "reconcile" in calls and "apply_doc" in calls
    assert ("session loaded: demo", "ok") in messages

    # Negative legs: snapshot None prunes the write; restore False refuses.
    messages2: list[tuple[str, str]] = []
    verbs_none = PaneVerbs(
        active_leaf=lambda: Leaf(1, doc),
        apply_doc=lambda leaf: None,
        capture=lambda: None,
        snapshot=lambda resolve: None,
        restore=lambda spec, ordinal, resolve: False,
    )
    flows2 = SessionFlows(
        config,
        session,
        Workspace(),
        events,
        open_for_restore=lambda path: doc,
        pane_verbs=verbs_none,
        reconcile=reconcile,
        close_documents=lambda docs: None,
        refresh_explorer=lambda: None,
        read_explorer_visible=lambda: True,
        set_explorer_visible=lambda visible: None,
        message=lambda text, kind: messages2.append((text, kind)),
    )
    flows2.save_named_session("nope")
    assert len(writes) == 1  # nothing new reached the store
    assert ("cannot save session: nope", "warn") in messages2

    async def load_fail() -> None:
        await flows2.load_named_session("demo")

    asyncio.run(load_fail())
    assert ("cannot load session: demo", "warn") in messages2


def test_document_flows_open_refreshes_explorer_via_verb(
    tmp_path: Path,
) -> None:
    """``open_path`` drives the explorer refresh verb, never a widget."""
    source = tmp_path / "note.txt"
    source.write_text("hello\n", encoding="utf-8")
    session = EditorSession(YateConfig())
    session.new_buffer()
    events = EventHub(report_failure=lambda text: None)
    refreshes: list[int] = []
    focuses: list[int] = []
    shown: list[tuple[Leaf, Document]] = []
    messages: list[tuple[str, str]] = []
    completion = _RecordingCompletion()
    seed = session.doc

    flows = DocumentFlows(
        spawn=cast(SpawnFn, _no_spawn),
        session=session,
        workspace=Workspace(),
        lsp=cast(LspManager, object()),
        explorer=ExplorerUi(
            refresh=lambda: refreshes.append(1),
            focus=lambda: focuses.append(1),
        ),
        activate_prompt=lambda mode, initial, placeholder, on_submit: None,
        events=events,
        message=lambda text, kind: messages.append((text, kind)),
        report=lambda text, kind: messages.append((text, kind)),
        refresh_ui=lambda: None,
        mounted=lambda: True,
        reveal_explorer=lambda: None,
        startup_readonly=False,
    )
    leaf = Leaf(1, seed)
    flows.attach_pane_stack(
        lambda pane_leaf, opened: shown.append((pane_leaf, opened)),
        lambda: leaf,
        lambda closed, fallback: None,
        cast(CompletionFlows, completion),
    )

    flows.open_path(source)
    assert len(refreshes) >= 1
    opened = session.is_open(source)
    assert opened is not None
    assert shown and shown[0][0] is leaf and shown[0][1] is opened
    # Both the activation tail and the open tail dismiss the stale popup.
    assert completion.closes >= 1
    assert any(text.startswith("opened ") for text, _kind in messages)
    # The decoupled module carries no widget import (core plan-h assertion).
    assert _editor_components_imports(Path("yate/flows/document_flows.py")) == []


def test_lsp_navigation_show_chooser_verb_receives_primitives(
    tmp_path: Path,
) -> None:
    """The chooser verb receives primitive rows; no L2 type leaks in.

    ``find_references`` converts the preset locations into :class:`NavRow`
    tuples (str/int fields only) and hands them to the injected verb with
    the default pick callback; picking a row runs the jump through the
    ``open_path`` / ``reveal_doc_views`` verbs.  The constructor's
    annotations stay free of any ``editor_components`` name.
    """
    source = tmp_path / "mod.py"
    source.write_text("abc def\nghi jkl\n", encoding="utf-8")
    session = EditorSession(YateConfig())
    session.new_buffer()
    doc = Document.open(source)
    session.docs[session.index] = doc

    class _FakeLsp:
        """Preset references reply; every other feature stays unused."""

        async def request_references(
            self, target: Document, row: int, col: int
        ) -> list[LspLocation]:
            return [
                LspLocation(
                    uri=source.as_uri(), row=0, col=0, end_row=0, end_col=3
                ),
                LspLocation(
                    uri=source.as_uri(), row=1, col=4, end_row=1, end_col=7
                ),
            ]

    chooser_calls: list[
        tuple[list[NavRow], str, Callable[[NavRow], None]]
    ] = []
    opened: list[Path] = []
    revealed: list[Document] = []
    messages: list[tuple[str, str]] = []

    flows = LspNavigationFlows(
        spawn=cast(SpawnFn, _spawn_shim),
        lsp=cast(LspManager, _FakeLsp()),
        session=session,
        reveal_doc_views=lambda target: revealed.append(target),
        popup_open=lambda: False,
        popup_close=lambda: None,
        popup_show=lambda text, row, col: None,
        open_path=lambda path: opened.append(path),
        show_chooser=lambda rows, title, on_pick: chooser_calls.append(
            (rows, title, on_pick)
        ),
        message=lambda text, kind: messages.append((text, kind)),
        refresh=lambda: None,
        activate_prompt=lambda mode, initial, placeholder, on_submit: None,
        has_modal_screen=lambda: False,
        set_quickfix=lambda provider, entries, label: None,
    )

    async def scenario() -> None:
        flows.find_references()
        assert await _wait_until(lambda: len(chooser_calls) == 1)
        rows, title, on_pick = chooser_calls[0]
        assert title == "References"
        assert len(rows) == 2
        for row in rows:
            assert isinstance(row, NavRow)
            assert isinstance(row.label, str)
            assert isinstance(row.uri, str)
            assert isinstance(row.row, int)
            assert isinstance(row.col, int)
        on_pick(rows[1])
        assert await _wait_until(lambda: bool(opened))
        assert opened[0] == uri_to_path(rows[1].uri)
        assert revealed == [doc]
        assert any(text.startswith("jumped to ") for text, _kind in messages)

    asyncio.run(scenario())

    # No chooser / widget type leaks into the flow's signature surface.
    src = Path("yate/flows/lsp_navigation_flows.py").read_text(encoding="utf-8")
    assert "LspChooserScreen" not in src
    assert "LspRow" not in src


def test_three_flows_have_no_editor_components_import() -> None:
    """The three decoupled flows carry zero widget imports; the still-frozen
    flows keep theirs (the scan must not be vacuously green)."""
    for name in DECOUPLED_FLOWS:
        assert _editor_components_imports(Path("yate/flows") / name) == [], name
    assert _editor_components_imports(Path("yate/flows") / STILL_COUPLED_FLOW)
