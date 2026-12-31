"""LspManager core lifecycle: registry, sessions, completion and
diagnostics plumbing, python-server discovery, best-effort notification
logging and the teardown spawn gates.

Split from ``tests/test_lsp.py`` (audit IL3XKW m7).  Shared fakes and
the ``session`` fixture live in ``lsp_harness``.
"""

# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import gc
import logging
import sys
import warnings
from pathlib import Path
from typing import Any, cast, override

import pytest

from yate.editor_core.document import Document
from yate.editor_lsp import ServerState
from yate.editor_lsp.manager import LspManager
from yate.editor_lsp import protocol
from yate.editor_lsp.client import (
    Diagnostic,
    LspClient,
    LspError,
    ServerConfig,
)
from tests.lsp_harness import (
    PY_CONFIG,
    FakeClient,
    ManagerSession,
    make_python_doc,
    session,
)

#: ``session`` is consumed through pytest's parameter injection, never by
#: name; the re-export marker keeps the harness import intentional for
#: pyright strict (reportUnusedImport) instead of dead code.
__all__ = ["session"]


# ---------------------------------------------------------------- manager core


def test_register_index_and_replace() -> None:
    mgr = LspManager()
    mgr.register_server(PY_CONFIG)
    assert mgr.config_names() == ["python"]
    assert mgr.supports(Document(Path("a.py")))
    assert not mgr.supports(Document(Path("a.txt")))
    assert mgr.config_for("py") == PY_CONFIG
    other = ServerConfig(name="python", command="x", filetypes=["py", "pyi"])
    mgr.register_server(other)
    assert mgr.config_names() == ["python"]
    assert mgr.config_for("pyi") == other


def test_utf16_position_helpers_round_trip_non_bmp_text() -> None:
    """LSP character offsets are UTF-16 units; the buffer counts code points.

    The manager used to send and apply raw code-point columns, so any
    non-BMP character (emoji, CJK extension blocks) shifted every later
    position on the line (2026-10-03 review R-34).
    """
    from yate.editor_lsp.manager import _from_utf16, _to_utf16

    line = "a\U0001f600bcd"
    assert _to_utf16(line, 1) == 1
    assert _to_utf16(line, 2) == 3
    assert _from_utf16(line, 3) == 2
    assert _from_utf16(line, 4) == 3


def test_diagnostics_with_malformed_coordinates_degrade_to_zero() -> None:
    """A single malformed entry must not kill the LSP session (R-32).

    ``int(start.get("line", 0))`` raised on an explicit ``null`` / string
    coordinate, and the read-loop fallback failed the whole client.
    """
    raw: list[dict[str, Any]] = [{
        "range": {
            "start": {"line": None, "character": "x"},
            "end": {"line": 0, "character": 0},
        },
        "message": "boom",
    }]
    diags = LspManager._parse_diagnostics(raw, ["hello"])
    assert len(diags) == 1
    assert (diags[0].start_row, diags[0].start_col) == (0, 0)
    assert diags[0].message == "boom"


def test_diagnostic_columns_are_converted_from_utf16() -> None:
    """Server UTF-16 columns land on the right buffer columns (R-34)."""
    raw: list[dict[str, Any]] = [{
        "range": {
            "start": {"line": 0, "character": 3},
            "end": {"line": 0, "character": 5},
        },
        "message": "m",
        "severity": 1,
    }]
    diags = LspManager._parse_diagnostics(raw, ["a\U0001f600bcd"])
    # UTF-16 units 3..5 cover "bc" (the emoji is two units), i.e. buffer
    # columns 2..4.
    assert (diags[0].start_col, diags[0].end_col) == (2, 4)


def test_root_marker_discovery(tmp_path: Path) -> None:
    root = tmp_path
    (root / ".git").mkdir()
    pkg = root / "pkg" / "deep"
    pkg.mkdir(parents=True)
    doc = Document(pkg / "m.py")
    mgr = LspManager(workspace_root=lambda: None)
    mgr.register_server(PY_CONFIG)
    cfg = mgr.config_for("py")
    assert cfg is not None
    assert mgr.root_for(cfg, doc) == root
    mgr2 = LspManager(workspace_root=lambda: root)
    mgr2.register_server(PY_CONFIG)
    assert mgr2.root_for(cfg, doc) == root


def test_open_sync_change_close_lifecycle(
    session: ManagerSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        mgr = session.mgr
        doc = session.doc
        await mgr.on_document_shown(doc)
        assert mgr.is_open(doc)
        client = session.client()
        assert client.started
        opened = [m for m, _ in client.sent if m == "textDocument/didOpen"]
        assert len(opened) == 1
        params = client.sent[0][1]["textDocument"]
        assert params["languageId"] == "python"
        assert params["text"] == "value = 1\n"

        # unchanged text schedules nothing
        mgr.notify_edit(doc)
        # mutate, then flush under a tiny debounce constant
        doc.buffer.insert_text("x")
        monkeypatch.setattr("yate.editor_lsp.manager.CHANGE_DEBOUNCE_S", 0.01)
        mgr.notify_edit(doc)
        # Poll for the debounced didChange instead of a fixed sleep: under
        # xdist load the 0.01s debounce timer can fire later than any
        # constant window would assume.
        changed: list[Any] = []
        for _ in range(20):
            changed = [p for m, p in client.sent if m == "textDocument/didChange"]
            if changed:
                break
            await asyncio.sleep(0.05)
        assert len(changed) == 1
        assert "text" in changed[0]["contentChanges"][0]

        await mgr.notify_saved(doc)
        assert "textDocument/didSave" in [m for m, _ in client.sent]

        await mgr.on_document_closed(doc)
        assert not mgr.is_open(doc)
        assert "textDocument/didClose" in [m for m, _ in client.sent]
        await mgr.shutdown_all()
        assert client.stopped

    asyncio.run(scenario())


def test_completion_parsing_shapes(tmp_path: Path) -> None:
    async def scenario() -> None:
        # CompletionList with itemDefaults editRange plus a snippet item
        # that must fall back to its plain label.
        items = [
            {"label": "alpha", "kind": 3, "detail": "func()",
             "textEdit": {"newText": "alpha()", "range": {
                 "start": {"line": 0, "character": 0},
                 "end": {"line": 0, "character": 2}}}},
            {"label": "beta", "insertText": "beta", "insertTextFormat": 2},
        ]
        fakes: list[FakeClient] = []

        def factory(config: ServerConfig, path: Path) -> FakeClient:
            fake = FakeClient(
                config, path,
                completion={"isIncomplete": False, "items": items,
                            "itemDefaults": {"editRange": {
                                "start": {"line": 0, "character": 1},
                                "end": {"line": 0, "character": 3}}}},
            )
            fakes.append(fake)
            return fake

        mgr = LspManager(client_factory=cast(Any, factory))
        mgr.register_server(PY_CONFIG)
        doc = make_python_doc(str(tmp_path), "ab\n")
        await mgr.on_document_shown(doc)
        result = await mgr.request_completion(
            doc, 0, 2, prefix_start_col=0, trigger_kind=2, trigger_character=".")
        labels = [c.label for c in result]
        assert labels == ["alpha", "beta"]
        alpha = result[0]
        assert alpha.has_range()
        assert (alpha.range_start_col, alpha.range_end_col) == (0, 2)
        assert alpha.insert_text == "alpha()"
        beta = result[1]
        assert beta.insert_text == "beta"  # snippet fallback
        assert beta.range_start_col == 1  # from itemDefaults
        assert "." in mgr.trigger_characters_for(doc)
        await mgr.shutdown_all()
        assert fakes[0].stopped

    asyncio.run(scenario())


def test_bare_array_completion_with_prefix_fallback_range(tmp_path: Path) -> None:
    async def scenario() -> None:
        items = [{"label": "plain"}]
        fakes: list[FakeClient] = []

        def factory(config: ServerConfig, path: Path) -> FakeClient:
            fake = FakeClient(config, path, completion=items)
            fakes.append(fake)
            return fake

        mgr = LspManager(client_factory=cast(Any, factory))
        mgr.register_server(PY_CONFIG)
        doc = make_python_doc(str(tmp_path), "pla\n")
        await mgr.on_document_shown(doc)
        result = await mgr.request_completion(doc, 0, 3, prefix_start_col=0)
        assert len(result) == 1
        assert (
            result[0].range_start_col, result[0].range_end_col) == (0, 3)
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_completion_parse_error_returns_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        fakes: list[FakeClient] = []

        def factory(config: ServerConfig, path: Path) -> FakeClient:
            fake = FakeClient(config, path, completion=[{"label": "alpha"}])
            fakes.append(fake)
            return fake

        def boom(raw: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
            raise ValueError(f"malformed completion payload: {raw!r}")

        monkeypatch.setattr(LspManager, "_unwrap_completion", staticmethod(boom))
        mgr = LspManager(client_factory=cast(Any, factory))
        mgr.register_server(PY_CONFIG)
        doc = make_python_doc(str(tmp_path), "ab\n")
        await mgr.on_document_shown(doc)
        # A malformed response must degrade to "no completions", not raise.
        assert await mgr.request_completion(doc, 0, 2, prefix_start_col=0) == []
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_diagnostics_delivery_and_queries(session: ManagerSession) -> None:
    async def scenario() -> None:
        mgr = session.mgr
        doc = session.doc
        await mgr.on_document_shown(doc)
        client = session.client()
        assert doc.path is not None
        uri = protocol.path_to_uri(doc.path)
        client.publish({"uri": uri, "diagnostics": [
            {"range": {"start": {"line": 0, "character": 0},
                       "end": {"line": 0, "character": 5}},
             "severity": 1, "message": "bad", "source": "pyright"},
            {"range": {"start": {"line": 0, "character": 7},
                       "end": {"line": 0, "character": 8}},
             "severity": 2, "message": "meh"},
        ]})
        assert "diagnostics" in session.events
        diags = mgr.diagnostics_for(doc)
        assert len(diags) == 2
        assert diags[0].is_error
        assert mgr.counts_for(doc) == (1, 1)
        assert mgr.diagnostic_at(doc, 0, 2) is not None
        assert mgr.diagnostic_at(doc, 1, 0) is None
        assert len(mgr.diagnostics_on_line(doc, 0)) == 2
        assert mgr.diagnostics_on_line(doc, 9) == []
        # clearing diagnostics republishes an empty list
        client.publish({"uri": uri, "diagnostics": []})
        assert mgr.diagnostics_for(doc) == []
        await mgr.shutdown_all()

    asyncio.run(scenario())


def _diag_payload(
    start_row: int, start_col: int, end_row: int, end_col: int,
    severity: int, message: str,
) -> dict[str, Any]:
    """Build one textDocument/publishDiagnostics entry."""
    return {
        "range": {
            "start": {"line": start_row, "character": start_col},
            "end": {"line": end_row, "character": end_col},
        },
        "severity": severity, "message": message,
    }


def _diagnostic_at_reference(
    diags: list[Diagnostic], row: int, col: int
) -> Diagnostic | None:
    """The exact pre-index ``diagnostic_at`` loop over the full table."""
    best: Diagnostic | None = None
    for d in diags:
        if d.start_row <= row <= d.end_row:
            if d.start_row == d.end_row:
                covers = d.start_col <= col < max(d.end_col, d.start_col + 1)
            elif row == d.start_row:
                covers = col >= d.start_col
            elif row == d.end_row:
                covers = col <= d.end_col
            else:
                covers = True
            if covers and (best is None or d.severity < best.severity):
                best = d
    return best


def _manager_with_fakes() -> tuple[LspManager, list[FakeClient]]:
    """A manager wired so fake notifications reach ``handle_notification``."""
    fakes: list[FakeClient] = []
    mgr = LspManager()

    def factory(config: ServerConfig, path: Path) -> FakeClient:
        def on_notification(method: str, params: dict[str, Any]) -> None:
            mgr.handle_notification(method, params)

        fake = FakeClient(config, path, on_notification=on_notification)
        fakes.append(fake)
        return fake

    mgr.set_client_factory(cast(Any, factory))
    mgr.register_server(PY_CONFIG)
    return mgr, fakes


def test_diagnostic_at_matches_linear_reference_for_multirow_matrix(
    tmp_path: Path,
) -> None:
    """P1: per-row-index ``diagnostic_at`` equals the old full-table scan
    over a matrix of single-line, multi-line and zero-width diagnostics
    (plus the pathless-document case)."""

    async def scenario() -> None:
        mgr, fakes = _manager_with_fakes()
        doc = make_python_doc(str(tmp_path), "a\nb\nc\nd\ne\nf\n")
        await mgr.on_document_shown(doc)
        client = fakes[0]
        assert doc.path is not None
        uri = protocol.path_to_uri(doc.path)
        client.publish({"uri": uri, "diagnostics": [
            _diag_payload(0, 0, 0, 1, 1, "single-0"),
            _diag_payload(2, 2, 2, 6, 2, "single-2"),
            _diag_payload(1, 1, 3, 3, 3, "multi-1-3"),
            _diag_payload(4, 0, 4, 0, 2, "zero-width-4"),
            _diag_payload(0, 3, 5, 0, 4, "multi-0-5"),
            _diag_payload(3, 0, 3, 0, 1, "zero-width-3"),
        ]})

        none_doc = Document()
        for row in range(7):
            for col in range(7):
                got = mgr.diagnostic_at(doc, row, col)
                want = _diagnostic_at_reference(
                    mgr.diagnostics_for(doc), row, col
                )
                assert (got is None) == (want is None)
                if got is not None and want is not None:
                    assert got.severity == want.severity
                    assert got.start_row == want.start_row
                    assert got.start_col == want.start_col
                # A pathless document has no table and no hits, matching
                # ``diagnostics_for``.
                assert mgr.diagnostic_at(none_doc, row, col) is None
                assert mgr.diagnostics_for(none_doc) == []

        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_diagnostic_at_prefers_most_severe_on_same_row(tmp_path: Path) -> None:
    """P1: among same-row candidates the smallest severity wins and a
    severity tie keeps the earlier-published diagnostic."""

    async def scenario() -> None:
        mgr, fakes = _manager_with_fakes()
        doc = make_python_doc(str(tmp_path), "abcdef\n")
        await mgr.on_document_shown(doc)
        client = fakes[0]
        assert doc.path is not None
        uri = protocol.path_to_uri(doc.path)
        client.publish({"uri": uri, "diagnostics": [
            _diag_payload(0, 0, 0, 6, 3, "hint"),
            _diag_payload(0, 0, 0, 6, 1, "error"),
            _diag_payload(0, 0, 0, 6, 2, "warn"),
        ]})
        got = mgr.diagnostic_at(doc, 0, 3)
        assert got is not None
        assert (got.severity, got.message) == (1, "error")

        # Severity tie: the earlier-published one wins.
        client.publish({"uri": uri, "diagnostics": [
            _diag_payload(0, 0, 0, 6, 1, "first"),
            _diag_payload(0, 0, 0, 6, 1, "second"),
        ]})
        got = mgr.diagnostic_at(doc, 0, 3)
        assert got is not None
        assert got.message == "first"

        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_server_stderr_is_drained_into_the_trace_log(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Server stderr is piped and logged, never discarded (D-7)."""
    monkeypatch.setattr(logging.getLogger("yate"), "propagate", True)

    # Spy on the real spawn call instead of pinning source text (M10): the
    # keyword below is what the drain behaviour in the _Stream case depends
    # on, so a refactor that drops PIPE turns this red.
    spawn_kwargs: dict[str, Any] = {}

    class _SpawnReached(Exception):
        pass

    async def fake_spawn(*args: Any, **kwargs: Any) -> Any:
        spawn_kwargs.update(kwargs)
        raise _SpawnReached()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_spawn)
    probe = LspClient(ServerConfig(name="fake", command="x"), Path("."))
    with pytest.raises(_SpawnReached):
        asyncio.run(probe._connect())
    assert spawn_kwargs.get("stderr") is asyncio.subprocess.PIPE

    class _Stream:
        def __init__(self) -> None:
            self.pending = True

        async def readline(self) -> bytes:
            if self.pending:
                self.pending = False
                return b"server diagnostic line\n"
            await asyncio.sleep(3600)
            return b""

    async def scenario() -> None:
        client = LspClient(ServerConfig(name="fake", command="x"), Path("."))
        # _Stream duck-types the two-method contract the drain relies on;
        # the cast only restates it at the injection seam.
        client._start_stderr_drain(cast(asyncio.StreamReader, _Stream()))
        task = client._stderr_task
        assert task is not None
        for _ in range(5):
            await asyncio.sleep(0)
        assert any("server diagnostic line" in r.message for r in caplog.records)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    with caplog.at_level(logging.WARNING, logger="yate"):
        asyncio.run(scenario())


def test_configuration_response_has_one_entry_per_requested_item() -> None:
    """A multi-item workspace/configuration request cannot get a short reply."""
    from types import SimpleNamespace
    from typing import cast

    from yate.editor_lsp.client import LspClient

    async def scenario() -> None:
        client = cast(Any, object.__new__(LspClient))
        client.config = SimpleNamespace(settings={"x": 1})
        sent: list[dict[str, Any]] = []

        async def fake_write(payload: dict[str, Any]) -> None:
            sent.append(payload)

        def spawn(coro: Any) -> None:
            asyncio.create_task(coro)

        client._write_raw = fake_write
        client._spawn_bg = spawn
        client._handle_server_request({
            "id": 11,
            "method": "workspace/configuration",
            "params": {"items": [{}, {}, {}]},
        })
        await asyncio.sleep(0)
        assert len(sent) == 1
        assert len(sent[0]["result"]) == 3

    asyncio.run(scenario())


def test_configuration_response_entries_do_not_share_nested_tables() -> None:
    """Per-item settings copies are deep: nested env tables are not shared."""
    from types import SimpleNamespace
    from typing import cast

    from yate.editor_lsp.client import LspClient

    async def scenario() -> None:
        client = cast(Any, object.__new__(LspClient))
        client.config = SimpleNamespace(settings={"env": {"PATH": "/bin"}})
        sent: list[dict[str, Any]] = []

        async def fake_write(payload: dict[str, Any]) -> None:
            sent.append(payload)

        def spawn(coro: Any) -> None:
            asyncio.create_task(coro)

        client._write_raw = fake_write
        client._spawn_bg = spawn
        client._handle_server_request({
            "id": 12,
            "method": "workspace/configuration",
            "params": {"items": [{}, {}]},
        })
        await asyncio.sleep(0)
        assert len(sent) == 1
        first, second = sent[0]["result"]
        assert first["env"] is not second["env"]
        first["env"]["PATH"] = "mutated"
        assert second["env"]["PATH"] == "/bin"
        assert client.config.settings["env"]["PATH"] == "/bin"

    asyncio.run(scenario())


def test_diagnostic_index_bounds_wide_span_fanout(tmp_path: Path) -> None:
    """Short spans stay row-indexed; a whole-file span uses the interval fallback."""

    async def scenario() -> None:
        mgr, fakes = _manager_with_fakes()
        doc = make_python_doc(str(tmp_path), "\n" * 20)
        await mgr.on_document_shown(doc)
        client = fakes[0]
        assert doc.path is not None
        uri = protocol.path_to_uri(doc.path)
        client.publish({
            "uri": uri,
            "diagnostics": [
                _diag_payload(0, 0, 0, 1, 1, "short"),
                _diag_payload(1, 0, 19, 0, 1, "wide"),
            ],
        })
        assert len(mgr._diagnostics_by_row[uri]) == 1
        assert len(mgr._diagnostics_overflow[uri]) == 1
        got = mgr.diagnostic_at(doc, 10, 0)
        assert got is not None and got.message == "wide"
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_diagnostic_at_large_d_uses_row_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P1: ``diagnostic_at`` answers from the per-row index without
    copying the full diagnostics table."""

    async def scenario() -> None:
        mgr, fakes = _manager_with_fakes()
        doc = make_python_doc(str(tmp_path), "\n" * 50)
        await mgr.on_document_shown(doc)
        client = fakes[0]
        assert doc.path is not None
        uri = protocol.path_to_uri(doc.path)
        raw = [
            _diag_payload(0, 0, 0, 1, 4, f"noise-{i}") for i in range(2000)
        ]
        raw.append(_diag_payload(40, 0, 40, 1, 2, "row-40"))
        raw.append(_diag_payload(38, 0, 42, 0, 1, "span-38-42"))
        client.publish({"uri": uri, "diagnostics": raw})

        got = mgr.diagnostic_at(doc, 40, 0)
        assert got is not None
        assert got.message == "span-38-42"

        def boom(doc: Document) -> list[Diagnostic]:
            raise AssertionError("full table copy used")

        # The hot path must not touch the full-table copy at all.
        monkeypatch.setattr(mgr, "diagnostics_for", boom)
        got = mgr.diagnostic_at(doc, 40, 0)
        monkeypatch.undo()
        assert got is not None
        assert got.message == "span-38-42"

        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_diagnostic_at_over_span_diagnostic_matches_reference(
    tmp_path: Path,
) -> None:
    """Diagnostics wider than the row-index span cap stay covered: the
    overflow path answers ``diagnostic_at`` / ``diagnostics_on_line``
    with the same coverage, severity and publish-order ties as the
    full-table reference."""

    async def scenario() -> None:
        mgr, fakes = _manager_with_fakes()
        # Real line content: empty lines would clamp the diagnostic columns
        # to 0 and change which (row, col) points a range covers.
        doc = make_python_doc(str(tmp_path), "x = 1\n" * 1200)
        await mgr.on_document_shown(doc)
        client = fakes[0]
        assert doc.path is not None
        uri = protocol.path_to_uri(doc.path)
        client.publish({"uri": uri, "diagnostics": [
            _diag_payload(0, 0, 2000, 0, 2, "whole-file-warn"),
            _diag_payload(5, 0, 5, 3, 2, "row-5-warn"),
            _diag_payload(7, 0, 7, 3, 1, "row-7-error"),
        ]})

        # A row the over-span diagnostic solely covers.
        got = mgr.diagnostic_at(doc, 900, 0)
        assert got is not None
        assert got.message == "whole-file-warn"
        # Severity tie with a row-local diagnostic: publish order decides.
        got = mgr.diagnostic_at(doc, 5, 1)
        assert got is not None
        assert got.message == "whole-file-warn"
        # A more severe row-local diagnostic still beats the tie.
        got = mgr.diagnostic_at(doc, 7, 1)
        assert got is not None
        assert got.message == "row-7-error"
        # diagnostics_on_line merges the overflow list in publish order.
        on_line = mgr.diagnostics_on_line(doc, 5)
        assert [d.message for d in on_line] == [
            "whole-file-warn", "row-5-warn",
        ]

        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_diagnostics_row_index_multi_row_and_rebuild(tmp_path: Path) -> None:
    """P11: multi-row diagnostics are indexed on every covered row and a
    republish rebuilds the index so queries match the full-table filter."""

    async def scenario() -> None:
        fakes: list[FakeClient] = []
        mgr = LspManager()

        def factory(config: ServerConfig, path: Path) -> FakeClient:
            def on_notification(method: str, params: dict[str, Any]) -> None:
                mgr.handle_notification(method, params)

            fake = FakeClient(
                config, path,
                on_notification=on_notification,
            )
            fakes.append(fake)
            return fake

        mgr.set_client_factory(cast(Any, factory))
        mgr.register_server(PY_CONFIG)
        doc = make_python_doc(str(tmp_path), "a\nb\nc\nd\ne\nf\n")
        await mgr.on_document_shown(doc)
        client = fakes[0]
        assert doc.path is not None
        uri = protocol.path_to_uri(doc.path)

        def publish(raw: list[dict[str, Any]]) -> None:
            client.publish({"uri": uri, "diagnostics": raw})

        def diag(start: int, end: int) -> dict[str, Any]:
            return {
                "range": {"start": {"line": start, "character": 0},
                          "end": {"line": end, "character": 1}},
                "severity": 1, "message": "bad",
            }

        def expected_rows() -> dict[int, list[Diagnostic]]:
            table = mgr.diagnostics_for(doc)
            return {
                row: [d for d in table if d.start_row <= row <= d.end_row]
                for row in range(6)
            }

        # A diagnostic spanning rows 2..4 must be visible on rows 2, 3, 4
        # and on no other row.
        publish([diag(2, 4)])
        expected = expected_rows()
        for row in range(6):
            assert mgr.diagnostics_on_line(doc, row) == expected[row]
        assert len(mgr.diagnostics_on_line(doc, 3)) == 1

        # Republishing replaces the whole index: the old multi-row hit on
        # row 3 disappears, the new single-row one appears.
        publish([diag(0, 0)])
        assert mgr.diagnostics_on_line(doc, 3) == []
        assert len(mgr.diagnostics_on_line(doc, 0)) == 1
        expected = expected_rows()
        for row in range(6):
            assert mgr.diagnostics_on_line(doc, row) == expected[row]
        # The returned list is a copy: mutating it must not corrupt the index.
        mgr.diagnostics_on_line(doc, 0).clear()
        assert len(mgr.diagnostics_on_line(doc, 0)) == 1

        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_diagnostics_index_cleared_with_table(tmp_path: Path) -> None:
    """P11: the per-row index is dropped wherever ``_diagnostics`` is
    (didOpen republish gate and server unregistration)."""

    async def scenario() -> None:
        fakes: list[FakeClient] = []
        mgr = LspManager()

        def factory(config: ServerConfig, path: Path) -> FakeClient:
            def on_notification(method: str, params: dict[str, Any]) -> None:
                mgr.handle_notification(method, params)

            fake = FakeClient(
                config, path,
                on_notification=on_notification,
            )
            fakes.append(fake)
            return fake

        mgr.set_client_factory(cast(Any, factory))
        mgr.register_server(PY_CONFIG)
        doc = make_python_doc(str(tmp_path), "a\nb\nc\n")
        await mgr.on_document_shown(doc)
        client = fakes[0]
        assert doc.path is not None
        uri = protocol.path_to_uri(doc.path)
        client.publish({"uri": uri, "diagnostics": [
            {"range": {"start": {"line": 0, "character": 0},
                       "end": {"line": 2, "character": 0}},
             "severity": 1, "message": "bad"},
        ]})
        assert len(mgr.diagnostics_on_line(doc, 1)) == 1

        # didOpen republish gate: reopening the doc clears stale entries.
        await mgr.on_document_closed(doc)
        await mgr.on_document_shown(doc)
        assert mgr.diagnostics_on_line(doc, 1) == []
        assert uri not in mgr._diagnostics_by_row

        # Server unregistration drops both the table and the index.
        client.publish({"uri": uri, "diagnostics": [
            {"range": {"start": {"line": 0, "character": 0},
                       "end": {"line": 0, "character": 1}},
             "severity": 1, "message": "bad"},
        ]})
        assert len(mgr.diagnostics_on_line(doc, 0)) == 1
        mgr.unregister_server("python")
        assert uri not in mgr._diagnostics_by_row
        assert mgr.diagnostics_on_line(doc, 0) == []

        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_missing_executable_is_failed_not_raised(
    session: ManagerSession, tmp_path: Path
) -> None:
    async def scenario() -> None:
        mgr = LspManager()
        mgr.register_server(ServerConfig(name="none", command="", filetypes=["py"]))
        doc = make_python_doc(str(tmp_path))
        client = await mgr.ensure_client(doc)
        assert client is None
        assert mgr.state_for_doc(doc) is ServerState.FAILED
        assert mgr.error_for("none")
        # lifecycle calls stay harmless in the FAILED state
        await mgr.on_document_shown(doc)
        assert (
            await mgr.request_completion(doc, 0, 0, prefix_start_col=0) == [])
        await mgr.on_document_closed(doc)
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_shutdown_reaps_starting_client_task(tmp_path: Path) -> None:
    """shutdown_all unblocks and settles a client still STARTING instead
    of orphaning its task (which warned on exit and held a transport)."""

    async def scenario() -> None:
        class SlowStartClient(FakeClient):
            """FakeClient double whose start() blocks in STARTING until stop()."""

            def __init__(self, *a: Any, **kw: Any) -> None:
                super().__init__(*a, **kw)
                self.state = ServerState.STARTING
                self._release = asyncio.Event()

            @override
            async def start(self) -> None:
                """Park in STARTING until ``stop`` releases the event."""
                self.started = True
                await self._release.wait()
                if not self.stopped:
                    self.state = ServerState.READY

            @override
            async def stop(self) -> None:
                """Release the parked start, then run the fake stop."""
                await super().stop()
                self._release.set()

        mgr = LspManager()
        mgr.register_server(PY_CONFIG)
        fake = SlowStartClient(PY_CONFIG, tmp_path)
        mgr.set_client_factory(
            lambda config, root: cast(LspClient, fake))
        doc = make_python_doc(str(tmp_path))
        shown = asyncio.ensure_future(mgr.on_document_shown(doc))
        try:
            # Poll for the parked start instead of a fixed sleep: ``started``
            # is set inside start(), which runs after the client is already
            # registered in the manager map, so shutdown_all can reap it.
            # (state is STARTING from __init__, so it cannot be the signal.)
            for _ in range(20):
                if fake.started:
                    break
                await asyncio.sleep(0.05)
            assert fake.started
            assert fake.state is ServerState.STARTING
            await mgr.shutdown_all()
            assert fake.stopped
            await asyncio.wait_for(shown, timeout=1.0)
            internals = cast(Any, mgr)
            assert internals._starting == {}
        finally:
            if not shown.done():
                shown.cancel()
                await asyncio.gather(shown, return_exceptions=True)
            await mgr.shutdown_all()

    asyncio.run(scenario())


def test_register_server_fires_state_only_on_replacement() -> None:
    """First registration stays silent; a same-name replacement fires one
    "state" event so consumers can repaint the server list."""
    events: list[str] = []
    mgr = LspManager(on_event=lambda event, _doc=None: events.append(event))
    mgr.register_server(PY_CONFIG)
    assert events == []
    mgr.register_server(PY_CONFIG)
    assert events == ["state"]


def test_register_replace_race_keeps_new_starting_task_tracked(
    tmp_path: Path,
) -> None:
    """register_server cancels an in-flight start and filters _starting;
    the cancelled start's own finally must not pop a NEWER task stored
    under the same key (identity-checked pop: who tracks it clears it)."""

    async def scenario() -> None:
        class SlowStartClient(FakeClient):
            """FakeClient double parked in STARTING until finish() releases it."""

            def __init__(self, *a: Any, **kw: Any) -> None:
                super().__init__(*a, **kw)
                self.state = ServerState.STARTING
                self._release = asyncio.Event()

            def finish(self) -> None:
                """Test hook: release the parked start() manually."""
                self._release.set()

            @override
            async def start(self) -> None:
                """Park in STARTING until ``finish`` releases the event."""
                self.started = True
                await self._release.wait()
                if not self.stopped:
                    self.state = ServerState.READY

        created: list[SlowStartClient] = []

        def factory(config: ServerConfig, path: Path) -> FakeClient:
            client = SlowStartClient(config, path)
            created.append(client)
            return client

        mgr = LspManager(
            workspace_root=lambda: tmp_path,
            client_factory=cast(Any, factory),
        )
        mgr.register_server(PY_CONFIG)
        doc = make_python_doc(str(tmp_path))
        key = (PY_CONFIG.name, str(tmp_path))
        internals = cast(Any, mgr)

        caller_a = asyncio.ensure_future(mgr.ensure_client(doc))
        for _ in range(100):
            if created:
                break
            await asyncio.sleep(0.01)
        assert len(created) == 1
        assert created[0].state is ServerState.STARTING
        assert internals._starting.get(key) is not None

        # Replacement and immediate re-request inside one scheduling batch:
        # register_server cancels the old start task and filters _starting,
        # then the ensure_client below stores a NEW task under the same key
        # -- only afterwards does caller A's finally run its pop.
        mgr.register_server(
            ServerConfig(name=PY_CONFIG.name, command="v2", filetypes=["py"])
        )
        caller_b = asyncio.ensure_future(mgr.ensure_client(doc))
        for _ in range(100):
            if len(created) == 2:
                break
            await asyncio.sleep(0.01)
        assert len(created) == 2  # a fresh start for the new config

        # The cancelled old start's cleanup must not have popped the new
        # task's entry.
        assert internals._starting.get(key) is not None

        # A concurrent caller awaits the same start task instead of
        # spawning a third client or getting an un-awaited STARTING client.
        caller_c = asyncio.ensure_future(mgr.ensure_client(doc))
        created[1].finish()
        client_b = await asyncio.wait_for(caller_b, timeout=2.0)
        client_c = await asyncio.wait_for(caller_c, timeout=2.0)
        assert client_b is not None
        assert client_c is not None
        assert client_b is created[1]
        assert client_c is created[1]
        assert client_b.state is ServerState.READY
        assert len(created) == 2  # exactly one client for the new config
        # The owning caller cleaned the slot up exactly once.
        assert internals._starting.get(key) is None
        # Caller A observed the cancelled old start.
        with pytest.raises(asyncio.CancelledError):
            await caller_a

        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_shutdown_cancels_pending_change_tasks(
    session: ManagerSession, tmp_path: Path
) -> None:
    """A didChange still in flight when yate quits is cancelled, not
    destroyed mid-flight with a pending-task warning."""

    async def scenario() -> None:
        mgr = session.mgr
        doc = make_python_doc(str(tmp_path))
        client = await mgr.ensure_client(doc)
        assert client is not None
        await mgr.on_document_shown(doc)
        doc.buffer.insert_text("more text\n")
        mgr.notify_edit(doc)
        internals = cast(Any, mgr)
        # fire the debounce timer now
        for handle in list(internals._change_timers.values()):
            handle.cancel()
        internals._flush_change(doc, internals._uri(doc))
        await mgr.shutdown_all()
        assert [t for t in internals._bg_tasks if not t.done()] == []

    asyncio.run(scenario())


def test_real_subprocess_starting_shutdown_leaves_no_garbage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The original report: quit while a (real) server is still coming
    up.  No unraisable __del__ errors / ResourceWarning may survive."""

    async def scenario() -> None:
        unraisable: list[Any] = []
        monkeypatch.setattr(sys, "unraisablehook", unraisable.append)
        cfg = ServerConfig(
            name="sleepy",
            command=sys.executable,
            # Self-terminates after ~2s: the test only needs a live child
            # through the shutdown path, not a 30s orphan on failure.
            args=["-c", "import time; time.sleep(2)"],
            filetypes=["py"],
        )
        mgr = LspManager()
        mgr.register_server(cfg)
        doc = make_python_doc(str(tmp_path))
        shown = asyncio.ensure_future(mgr.on_document_shown(doc))
        try:
            clients = cast(Any, mgr)._clients
            # 30 x 0.05s: the child self-terminates after ~2s, so reaching
            # STARTING must happen inside that window.
            for _ in range(30):
                if (
                    clients and next(iter(clients.values())).state
                    is ServerState.STARTING
                ):
                    break
                await asyncio.sleep(0.05)
            real_client = next(iter(clients.values()))
            assert real_client.state is ServerState.STARTING
            real_proc = real_client._proc
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                await mgr.shutdown_all()
                gc.collect()
                await asyncio.sleep(0.1)
                gc.collect()
            assert [u.exc_value for u in unraisable] == []
            assert [
                w for w in caught
                if issubclass(w.category, ResourceWarning)
            ] == []
            # the killed child must release its cwd before the test
            # tears tmp down (cold Windows boxes can be slow here; a
            # missed kill still self-terminates at ~2s, hence 4.0)
            if real_proc is not None and real_proc.returncode is None:
                await asyncio.wait_for(real_proc.wait(), timeout=4.0)
        finally:
            if not shown.done():
                shown.cancel()
                await asyncio.gather(shown, return_exceptions=True)
            await mgr.shutdown_all()

    asyncio.run(scenario())


# ------------------------------------------------- python extension discovery


def _which_none(name: str) -> str | None:
    return None


def _venv_none() -> str | None:
    return None


def test_no_server_on_path_registers_empty_command(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    from yate.extensions import python_lsp

    monkeypatch.delenv("YATE_PYTHON_LSP", raising=False)
    monkeypatch.setattr(python_lsp.shutil, "which", _which_none)
    monkeypatch.setattr(python_lsp, "_venv_langserver", _venv_none)
    command, args = python_lsp.discover_command()
    assert command == ""
    assert args == []


def test_interpreter_adjacent_server_found_without_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # pip installs pyright-langserver into the environment's scripts
    # directory; discovery must find it even when PATH lacks it.
    from yate.extensions import python_lsp

    monkeypatch.delenv("YATE_PYTHON_LSP", raising=False)
    fake_exe = str(tmp_path / "pyright-langserver.exe")

    def fake_venv() -> str | None:
        return fake_exe

    monkeypatch.setattr(python_lsp.shutil, "which", _which_none)
    monkeypatch.setattr(python_lsp, "_venv_langserver", fake_venv)
    command, args = python_lsp.discover_command()
    assert command == fake_exe
    assert args == ["--stdio"]


def test_env_override_is_shell_split(monkeypatch: pytest.MonkeyPatch) -> None:
    from yate.extensions import python_lsp

    monkeypatch.setenv("YATE_PYTHON_LSP", 'my-langserver --stdio "x y"')
    command, args = python_lsp.discover_command()
    assert command == "my-langserver"
    assert args == ["--stdio", "x y"]


def test_prefers_pyright_over_pylsp(monkeypatch: pytest.MonkeyPatch) -> None:
    from yate.extensions import python_lsp

    monkeypatch.delenv("YATE_PYTHON_LSP", raising=False)

    def fake_which(name: str) -> str | None:
        return f"/usr/bin/{name}" if name == "pyright-langserver" else None

    monkeypatch.setattr(python_lsp.shutil, "which", fake_which)
    command, args = python_lsp.discover_command()
    assert command.endswith("pyright-langserver")
    assert args == ["--stdio"]


def test_explicit_opt_out_disables_even_with_server_on_path(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    from yate.extensions import python_lsp

    monkeypatch.setenv("YATE_PYTHON_LSP", "off")

    def fake_which(name: str) -> str | None:
        return "/usr/bin/pylsp"

    monkeypatch.setattr(python_lsp.shutil, "which", fake_which)
    command, args = python_lsp.discover_command()
    assert command == ""
    assert args == []


# --------------------------------------- best-effort notifications are logged


#: The trace logger of yate.editor_lsp.manager -- the one the two didClose /
#: didSave guards log through.
MANAGER_LOGGER = "yate.editor_lsp.manager"


def _open_debug_log(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """Route *name* into caplog at DEBUG level.

    The yate logger tree sets ``propagate = False`` so records never reach the
    root logger (that would print into the TUI).  caplog hangs its handler off
    the root logger, so without re-enabling propagation here every assertion on
    ``caplog`` would pass vacuously.
    """
    monkeypatch.setattr(logging.getLogger("yate"), "propagate", True)
    caplog.set_level(logging.DEBUG, logger=name)


def _unreachable_notify() -> Any:
    """An ``LspClient.notify`` replacement for an unreachable server."""

    async def _notify(method: str, params: Any) -> None:
        raise LspError("boom")

    return _notify


def _debug_messages(caplog: pytest.LogCaptureFixture, name: str) -> list[str]:
    """The formatted DEBUG messages *name* emitted during the test."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == name and record.levelno == logging.DEBUG
    ]


def test_document_closed_logs_instead_of_raising_when_notify_fails(
    session: ManagerSession,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A lost didClose is traced and the close path stays total.

    The guard used to be ``except (LspError, OSError): pass``, which made the
    failure completely invisible: the server kept serving a syntax tree for a
    document the editor had already closed, with nothing in the trace log.
    """
    async def scenario() -> None:
        mgr = session.mgr
        doc = session.doc
        await mgr.on_document_shown(doc)
        client = session.client()
        uri = mgr._uri(doc)
        # arm a pending change so the close has a timer to reap as well
        doc.buffer.insert_text("x")
        mgr.notify_edit(doc)
        assert uri in mgr._change_timers
        monkeypatch.setattr(client, "notify", _unreachable_notify())
        _open_debug_log(caplog, monkeypatch, MANAGER_LOGGER)

        await mgr.on_document_closed(doc)  # must not raise

        assert not mgr.is_open(doc)
        assert uri not in mgr._open
        assert uri not in mgr._change_timers
        messages = _debug_messages(caplog, MANAGER_LOGGER)
        assert any(
            "didClose failed" in message
            and uri in message
            and "boom" in message
            for message in messages
        ), messages
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_document_closed_emits_no_debug_when_notify_succeeds(
    session: ManagerSession,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Reverse path: a delivered didClose logs nothing (no noise per close)."""
    async def scenario() -> None:
        mgr = session.mgr
        doc = session.doc
        await mgr.on_document_shown(doc)
        client = session.client()
        _open_debug_log(caplog, monkeypatch, MANAGER_LOGGER)

        await mgr.on_document_closed(doc)

        assert not mgr.is_open(doc)
        assert "textDocument/didClose" in [m for m, _ in client.sent]
        assert "didClose failed" not in caplog.text
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_document_saved_logs_instead_of_raising_when_notify_fails(
    session: ManagerSession,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A lost didSave is traced; the document stays open for the retry."""
    async def scenario() -> None:
        mgr = session.mgr
        doc = session.doc
        await mgr.on_document_shown(doc)
        client = session.client()
        uri = mgr._uri(doc)
        monkeypatch.setattr(client, "notify", _unreachable_notify())
        _open_debug_log(caplog, monkeypatch, MANAGER_LOGGER)

        await mgr.notify_saved(doc)  # must not raise

        assert mgr.is_open(doc)
        messages = _debug_messages(caplog, MANAGER_LOGGER)
        assert any(
            "didSave failed" in message
            and uri in message
            and "boom" in message
            for message in messages
        ), messages
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_document_saved_emits_no_debug_when_notify_succeeds(
    session: ManagerSession,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Reverse path: a delivered didSave logs nothing."""
    async def scenario() -> None:
        mgr = session.mgr
        doc = session.doc
        await mgr.on_document_shown(doc)
        client = session.client()
        _open_debug_log(caplog, monkeypatch, MANAGER_LOGGER)

        await mgr.notify_saved(doc)

        assert mgr.is_open(doc)
        assert "textDocument/didSave" in [m for m, _ in client.sent]
        assert "didSave failed" not in caplog.text
        await mgr.shutdown_all()

    asyncio.run(scenario())


# ------------------------------------------------------- teardown spawn gates


def test_ensure_client_is_silent_after_shutdown(tmp_path: Path) -> None:
    """``ensure_client`` must not start a client once ``shutdown_all`` ran.

    A worker body reaching here during teardown otherwise spawns a bare
    ``_start_client`` task nobody cancels (it is missed by the app-level
    drain snapshot); the task completes and then dies pending at loop
    close, which is exactly the CI smoke stderr gate ("Task was destroyed
    but it is pending" / "was created in a different Context").
    """

    async def scenario() -> None:
        built: list[FakeClient] = []
        mgr = LspManager()

        def factory(config: ServerConfig, path: Path) -> FakeClient:
            fake = FakeClient(config, path)
            built.append(fake)
            return fake

        mgr.set_client_factory(cast(Any, factory))
        mgr.register_server(PY_CONFIG)
        doc = make_python_doc(str(tmp_path))
        await mgr.shutdown_all()
        assert await mgr.ensure_client(doc) is None
        assert built == []
        assert mgr._starting == {}

    asyncio.run(scenario())


def test_on_document_shown_is_silent_after_shutdown(tmp_path: Path) -> None:
    """``on_document_shown`` after ``shutdown_all`` registers nothing."""

    async def scenario() -> None:
        built: list[FakeClient] = []
        mgr = LspManager()

        def factory(config: ServerConfig, path: Path) -> FakeClient:
            fake = FakeClient(config, path)
            built.append(fake)
            return fake

        mgr.set_client_factory(cast(Any, factory))
        mgr.register_server(PY_CONFIG)
        doc = make_python_doc(str(tmp_path))
        await mgr.shutdown_all()
        await mgr.on_document_shown(doc)
        assert built == []
        assert mgr._opening == set()

    asyncio.run(scenario())


def test_notify_edit_does_not_arm_after_shutdown(tmp_path: Path) -> None:
    """``notify_edit`` must not arm a bare debounce handle once shutting down.

    The handle is a raw ``loop.call_later``: ``asyncio.run``'s task cleanup
    cannot cancel it, so it fires inside the event-loop shutdown window.
    The flush callback is already gated; this keeps the handle from being
    armed at all.
    """

    async def scenario() -> None:
        mgr, _fakes = _manager_with_fakes()
        doc = make_python_doc(str(tmp_path), "value = 1\n")
        await mgr.on_document_shown(doc)
        assert mgr._open
        await mgr.shutdown_all()
        doc.buffer.insert_text("x")
        mgr.notify_edit(doc)
        assert mgr._change_timers == {}

    asyncio.run(scenario())
