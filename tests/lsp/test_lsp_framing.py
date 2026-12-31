"""LSP wire framing and the client over a loopback fake server.

Split from ``tests/test_lsp.py`` (audit IL3XKW m7).  Owns the framing
domain (encode/decode round trips, header errors, builders, URI
helpers), the loopback fake-server client tests (handshake, server ->
client requests, init timeout, malformed frames, cancel, quit during
start) and the wire-level frame capture guards.  Shared fakes live in
``lsp_harness``.
"""

# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, cast

import pytest

from yate.editor_core.document import Document
from yate.editor_lsp import ServerState
from yate.editor_lsp.manager import LspManager
from yate.editor_lsp import protocol
from yate.editor_lsp.client import (
    LspClient,
    LspConnectionError,
    LspError,
    LspResponseError,
    ServerConfig,
)
from tests.lsp_harness import (
    PY_CONFIG,
    FakeProc,
    FakeReader,
    ServerHarness,
    make_python_doc,
)


# --------------------------------------------------------------------- framing


def frame(payload: dict[str, Any], extra_headers: str = "") -> bytes:
    """Encode *payload* as one LSP frame with optional extra headers."""
    body = json.dumps(payload).encode("utf-8")
    head = f"Content-Length: {len(body)}\r\n".encode("ascii")
    if extra_headers:
        head += f"{extra_headers}\r\n".encode("ascii")
    return head + b"\r\n" + body


def test_roundtrip_and_extra_headers() -> None:
    async def scenario() -> None:
        payload: dict[str, object] = {"jsonrpc": "2.0", "id": 1, "method": "ping",
                   "params": {"x": "ä"}}
        raw = protocol.encode_message(payload)
        assert raw.startswith(b"Content-Length: ")
        msg = await protocol.read_message(FakeReader(raw))
        assert msg == payload

        with_extra = frame(payload, extra_headers="Content-Type: application/json")
        msg2 = await protocol.read_message(FakeReader(with_extra))
        assert msg2 == payload

    asyncio.run(scenario())


def test_two_messages_back_to_back() -> None:
    async def scenario() -> None:
        a = frame({"jsonrpc": "2.0", "id": 1, "result": {"ok": True}})
        b = frame({"jsonrpc": "2.0", "id": 2, "result": [1, 2, 3]})
        reader = FakeReader(a + b)
        first = await protocol.read_message(reader)
        second = await protocol.read_message(reader)
        assert first is not None and second is not None
        assert first["id"] == 1
        assert second["id"] == 2
        assert await protocol.read_message(FakeReader(b"")) is None

    asyncio.run(scenario())


def test_header_errors() -> None:
    with pytest.raises(protocol.LspProtocolError):
        protocol.parse_headers(b"Content-Type: text\r\n\r\n")
    with pytest.raises(protocol.LspProtocolError):
        protocol.parse_headers(b"Content-Length: abc\r\n\r\n")
    with pytest.raises(protocol.LspProtocolError):
        protocol.parse_headers(
            f"Content-Length: {protocol.MAX_MESSAGE_BYTES + 1}\r\n\r\n".encode()
        )
    with pytest.raises(protocol.LspProtocolError):
        protocol.parse_headers(b"garbage\r\n\r\n")


def test_invalid_body() -> None:
    with pytest.raises(protocol.LspProtocolError):
        protocol.decode_body(b"not json")
    with pytest.raises(protocol.LspProtocolError):
        protocol.decode_body(b"[1,2]")  # body must be an object


def test_builders() -> None:
    req = protocol.build_request(7, "m", {"a": 1})
    assert req["id"] == 7
    assert "params" not in protocol.build_request(1, "m")
    notif = protocol.build_notification("n")
    assert "id" not in notif
    assert protocol.build_response(2, None)["result"] is None
    err = cast(
        dict[str, object], protocol.build_error(3, -1, "x")["error"]
    )
    assert err["code"] == -1


def test_uri_roundtrip() -> None:
    p = Path("foo bar/baz.py").resolve()
    uri = protocol.path_to_uri(p)
    assert uri.startswith("file:///")
    assert protocol.uri_to_path(uri) == p
    assert protocol.uri_file_name(uri) == "baz.py"


def test_uri_to_path_keeps_a_bare_windows_drive_path() -> None:
    """A bare ``C:\\...`` path is handed to Path before urlparse reads the
    drive letter as a scheme (compared as Path strings, cross-platform)."""
    assert protocol.uri_to_path("C:\\foo\\bar") == Path("C:\\foo\\bar")
    assert protocol.uri_to_path("D:/work/x.py") == Path("D:/work/x.py")


# ---------------------------------------------------------- loopback fake server


def _capture_wire_frames(client: LspClient) -> list[bytes]:
    """Wrap *client*'s ``_write_raw`` to capture every raw outgoing frame."""
    frames: list[bytes] = []
    inner = client._write_raw

    async def capture(payload: dict[str, Any]) -> None:
        frames.append(protocol.encode_message(payload))
        await inner(payload)

    # noqa: Any - test seam: wrap the production encoder boundary.
    cast(Any, client)._write_raw = capture
    return frames


def test_handshake_triggers_and_stops() -> None:
    async def scenario() -> None:
        harness = ServerHarness()
        client = await harness.start()
        # start() is idempotent once READY
        await client.start()
        assert client.state is ServerState.READY
        assert client.trigger_characters == (".", "[")
        assert str(client.root_path) == str(Path.cwd())
        await client.notify("workspace/didChangeConfiguration", {"settings": {}})
        # bare array result survives transport without coercion
        result = await client.request("textDocument/completion", {})
        assert isinstance(result, list)
        assert result[0]["label"] == "abc"
        # error responses surface as LspResponseError
        with pytest.raises(LspResponseError):
            await client.request("boom", None)
        methods = [m.get("method") for m in harness.messages]
        assert "initialized" in methods
        await client.stop()
        assert harness.shutdown_seen
        assert harness.exit_seen
        assert client.state is ServerState.STOPPED
        await harness.close()

    asyncio.run(scenario())


def test_server_request_and_publish_notification() -> None:
    """Server->client workspace/configuration is answered and
    publishDiagnostics reaches the manager notification callback."""

    async def scenario() -> None:
        events: list[tuple[str, dict[str, Any]]] = []
        answer: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

        async def serve(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            try:
                init = await protocol.read_message(reader)
                assert init is not None
                writer.write(protocol.encode_message(protocol.build_response(
                    cast(int, init["id"]), {"capabilities": {}})))
                await writer.drain()
                writer.write(protocol.encode_message(protocol.build_request(
                    90, "workspace/configuration", {"items": []})))
                writer.write(protocol.encode_message(protocol.build_notification(
                    "textDocument/publishDiagnostics",
                    {"uri": "file:///x.py", "diagnostics": []})))
                await writer.drain()
                while True:
                    msg = await protocol.read_message(reader)
                    if msg is None:
                        return
                    if msg.get("id") == 90:
                        await answer.put(msg)
                        return
            except (asyncio.IncompleteReadError, ConnectionResetError):
                pass
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except (ConnectionError, OSError):
                    pass

        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        sockets = server.sockets
        assert sockets is not None
        port = list(sockets)[0].getsockname()[1]

        async def connect() -> tuple[Any, Any, Any]:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            return reader, writer, FakeProc()

        client = LspClient(
            PY_CONFIG, Path.cwd(), connect=connect,
            on_notification=lambda method, params: events.append((method, params)),
            init_timeout=2.0,
        )
        await client.start()
        assert client.state == ServerState.READY
        responded = await asyncio.wait_for(answer.get(), timeout=2.0)
        assert responded["id"] == 90
        # the response body is checked on the test side: a mismatch now
        # fails with the real values instead of decaying into a timeout
        assert responded["result"] == [{}]
        assert any(
            m == "textDocument/publishDiagnostics" for m, _ in events)
        await client.stop()
        server.close()
        await server.wait_closed()

    asyncio.run(scenario())


def test_initialize_timeout_marks_failed() -> None:
    async def scenario() -> None:
        async def serve(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            try:
                await protocol.read_message(reader)  # swallow initialize
                await asyncio.sleep(1.0)
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except (ConnectionError, OSError):
                    pass

        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        sockets = server.sockets
        assert sockets is not None
        port = list(sockets)[0].getsockname()[1]

        async def connect() -> tuple[Any, Any, Any]:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            return reader, writer, FakeProc()

        client = LspClient(PY_CONFIG, Path.cwd(), connect=connect, init_timeout=0.2)
        with pytest.raises(asyncio.TimeoutError):
            await client.start()
        assert client.state is ServerState.FAILED
        assert client.error
        server.close()
        await server.wait_closed()

    asyncio.run(scenario())


def test_malformed_frame_marks_failed_and_fails_requests() -> None:
    """A parser crash outside the (LspError, ConnectionError, EOFError)
    whitelist must not kill the read loop silently: the client turns
    FAILED, the in-flight request errors out instead of hanging, and a
    later request fails immediately."""

    async def scenario() -> None:
        async def serve(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            try:
                init = await protocol.read_message(reader)
                assert init is not None
                writer.write(protocol.encode_message(protocol.build_response(
                    cast(int, init["id"]), {"capabilities": {}})))
                await writer.drain()
                while True:
                    msg = await protocol.read_message(reader)
                    if msg is None:
                        return
                    if msg.get("method") == "textDocument/completion":
                        # A header line without a colon makes the framing
                        # parser raise LspProtocolError -- a plain
                        # RuntimeError, outside the read-loop whitelist.
                        writer.write(b"garbage header line\r\n\r\n")
                        await writer.drain()
            except (asyncio.IncompleteReadError, ConnectionResetError):
                pass
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except (ConnectionError, OSError):
                    pass

        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        sockets = server.sockets
        assert sockets is not None
        port = list(sockets)[0].getsockname()[1]

        async def connect() -> tuple[Any, Any, Any]:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            return reader, writer, FakeProc()

        client = LspClient(PY_CONFIG, Path.cwd(), connect=connect, init_timeout=2.0)
        try:
            await client.start()
            assert client.state is ServerState.READY
            # The in-flight request ends with an exception once the bad
            # frame lands, instead of hanging forever.
            with pytest.raises(LspConnectionError):
                await asyncio.wait_for(
                    client.request("textDocument/completion", {}), timeout=2.0
                )
            assert client.state is ServerState.FAILED
            assert client.error
            # Any later request fails immediately instead of hanging.
            with pytest.raises(LspConnectionError):
                await asyncio.wait_for(
                    client.request("textDocument/completion", {}), timeout=2.0
                )
            assert client.state is ServerState.FAILED
        finally:
            await client.stop()
            server.close()
            await server.wait_closed()

    asyncio.run(scenario())


def test_cancel_request_sends_notification() -> None:
    async def scenario() -> None:
        harness = ServerHarness()
        client = await harness.start()
        request_id, future = await client.start_request(
            "textDocument/completion", {})
        await client.send_cancel(request_id)
        await future
        assert request_id in harness.cancelled
        await client.stop()
        await harness.close()

    asyncio.run(scenario())


def test_stop_during_starting_skips_shutdown_and_terminates() -> None:
    """Quit while initialize is pending: no polite shutdown request,
    no 3s stall, process terminated and the start task settled."""

    async def scenario() -> None:
        methods: list[Any] = []

        async def serve(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            try:
                while True:
                    msg = await protocol.read_message(reader)
                    if msg is None:
                        return
                    methods.append(msg.get("method"))
            except (asyncio.IncompleteReadError, ConnectionResetError):
                pass
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except (ConnectionError, OSError):
                    pass

        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        sockets = server.sockets
        assert sockets is not None
        port = list(sockets)[0].getsockname()[1]

        class SlowProc:
            """Process double tracking terminate/wait for the quit-during-start test."""

            def __init__(self) -> None:
                self.returncode: int | None = None
                self.terminated = False
                self.waited = False

            def terminate(self) -> None:
                """Fake terminate: flags the call for the assertions."""
                self.terminated = True

            async def wait(self) -> int:
                """Fake wait: reports the SIGTERM code like a reaped child."""
                self.waited = True
                self.returncode = -15
                return -15

        proc = SlowProc()

        async def connect() -> tuple[Any, Any, Any]:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            return reader, writer, proc

        client = LspClient(PY_CONFIG, Path.cwd(), connect=connect,
                           init_timeout=20.0)
        start_task = asyncio.ensure_future(client.start())
        try:
            for _ in range(50):
                if client.state is ServerState.STARTING:
                    break
                await asyncio.sleep(0.02)
            assert client.state is ServerState.STARTING
            loop = asyncio.get_running_loop()
            began = loop.time()
            await client.stop()
            assert loop.time() - began < 1.0
            assert proc.terminated
            assert proc.waited
            # A server that never finished initialize must not receive a
            # shutdown request it could not answer (that caused the 3s stall).
            assert "shutdown" not in methods
            with pytest.raises(LspError):
                await start_task
            assert client.state is ServerState.STOPPED
        finally:
            if not start_task.done():
                start_task.cancel()
                await asyncio.gather(start_task, return_exceptions=True)
            server.close()
            await server.wait_closed()

    asyncio.run(scenario())


# -------------------------------------------------- wire-level frame capture


async def _drive_manager_with_harness(
    harness: ServerHarness, tmp_path: Path, text: str
) -> tuple[LspManager, LspClient, Document, Any, list[bytes]]:
    """Start *harness*, capture its wire frames and open a document."""
    client = await harness.start()
    frames = _capture_wire_frames(client)

    def factory(config: ServerConfig, root: Path) -> LspClient:
        return client

    mgr = LspManager(
        workspace_root=lambda: tmp_path,
        client_factory=cast(Any, factory),
    )
    mgr.register_server(PY_CONFIG)
    doc = make_python_doc(str(tmp_path), text)
    await mgr.on_document_shown(doc)
    internals = cast(Any, mgr)
    return mgr, client, doc, internals, frames


async def _wait_for_wire_frames(
    frames: list[bytes], method: str
) -> list[tuple[bytes, dict[str, Any]]]:
    """Boundedly poll *frames* until at least one encodes *method*."""
    async with asyncio.timeout(2.0):
        while True:
            captured: list[tuple[bytes, dict[str, Any]]] = []
            for raw in frames:
                msg = await protocol.read_message(FakeReader(raw))
                assert msg is not None
                if msg.get("method") == method:
                    captured.append((raw, msg))
            if captured:
                return captured
            await asyncio.sleep(0.02)


def test_did_change_wire_capture_carries_only_changed_range(tmp_path: Path) -> None:
    """A sync-kind-2 server receives a real didChange frame whose
    contentChanges carry only the changed range with UTF-16 columns, never
    the full document text."""
    async def scenario() -> None:
        harness = ServerHarness(server_capabilities={
            "textDocumentSync": {"openClose": True, "change": 2, "save": True},
        })
        mgr: LspManager | None = None
        try:
            mgr, client, doc, internals, frames = await _drive_manager_with_harness(
                harness, tmp_path, "a\U0001F600b\ncd\n"
            )
            assert client.sync_kind == 2
            # Column 2 counts code points on the row; the emoji counts as two
            # UTF-16 units on the wire, so the insert lands at column 3.
            doc.buffer.set_cursor((0, 2))
            doc.buffer.insert_text("X")
            internals._flush_change(doc, internals._uri(doc))
            captured = await _wait_for_wire_frames(frames, "textDocument/didChange")
            assert len(captured) == 1
            raw, msg = captured[0]
            params = msg["params"]
            assert params["textDocument"]["version"] == 2
            assert len(params["contentChanges"]) == 1
            change = params["contentChanges"][0]
            assert set(change) == {"range", "rangeLength", "text"}
            assert change["range"]["start"] == {"line": 0, "character": 3}
            assert change["range"]["end"] == {"line": 0, "character": 3}
            assert change["rangeLength"] == 0
            assert change["text"] == "X"
            # The patch is a fragment: the wire JSON must not carry the row
            # prefix that only the full document would contain.
            assert "a\U0001F600b" not in json.dumps(msg, ensure_ascii=False)
            assert raw.startswith(b"Content-Length: ")
            assert len(raw) < 1024
        finally:
            if mgr is not None:
                await mgr.shutdown_all()
            await harness.close()

    asyncio.run(scenario())


def test_full_only_server_wire_capture_sends_whole_document(tmp_path: Path) -> None:
    """A negotiated Full-sync (kind 1) server receives the whole document
    text in one contentChange, never a range patch."""
    async def scenario() -> None:
        harness = ServerHarness(server_capabilities={
            "textDocumentSync": {"openClose": True, "change": 1, "save": True},
        })
        mgr: LspManager | None = None
        try:
            mgr, client, doc, internals, frames = await _drive_manager_with_harness(
                harness, tmp_path, "abc\ndef\n"
            )
            assert client.sync_kind == 1
            doc.buffer.set_cursor((0, 1))
            doc.buffer.insert_text("X")
            internals._flush_change(doc, internals._uri(doc))
            changed = await _wait_for_wire_frames(frames, "textDocument/didChange")
            assert len(changed) == 1
            raw, msg = changed[0]
            params = msg["params"]
            assert params["textDocument"]["version"] == 2
            assert len(params["contentChanges"]) == 1
            change = params["contentChanges"][0]
            assert set(change) == {"text"}
            assert change["text"] == doc.buffer.get_text() == "aXbc\ndef\n"
            # The raw frame round-trips through the production decoder,
            # proving Content-Length and the JSON body are intact.
            assert await protocol.read_message(FakeReader(raw)) == msg
            await mgr.on_document_closed(doc)
            closed = await _wait_for_wire_frames(frames, "textDocument/didClose")
            assert closed[0][1]["params"]["textDocument"]["uri"] == (
                params["textDocument"]["uri"]
            )
        finally:
            if mgr is not None:
                await mgr.shutdown_all()
            await harness.close()

    asyncio.run(scenario())
