"""Tests for the LSP core: framing, client over a loopback fake server,
and the UI-independent manager (registry, document sync, completion,
diagnostics).  No real language server is required."""

# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import gc
import json
import logging
import sys
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass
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
    LspConnectionError,
    LspError,
    LspResponseError,
    ServerConfig,
)
# Test-module import (tests/ is not a package): the server simulator whose
# apply semantics the manager-level differential guard reuses.
from test_lsp_diff import apply_changes

PY_CONFIG: ServerConfig = ServerConfig(
    name="python",
    command="fake-pylsp",
    args=["--stdio"],
    filetypes=["py"],
    language_ids={"py": "python"},
)


# --------------------------------------------------------------------- framing


class FakeReader(asyncio.StreamReader):
    """Minimal readline/readexactly stream over a fixed byte buffer.

    Subclasses :class:`asyncio.StreamReader` so it satisfies the concrete
    reader type :func:`yate.editor_lsp.protocol.read_message` now requires,
    while overriding the two methods that function actually calls.
    """

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._pos = 0

    @override
    async def readline(self) -> bytes:
        """Fake counterpart of :meth:`asyncio.StreamReader.readline`."""
        start = self._pos
        nl = self._data.find(b"\n", start)
        if nl == -1:
            self._pos = len(self._data)
            return self._data[start:]
        self._pos = nl + 1
        return self._data[start : self._pos]

    @override
    async def readexactly(self, n: int) -> bytes:
        """Fake counterpart of :meth:`asyncio.StreamReader.readexactly`."""
        chunk = self._data[self._pos : self._pos + n]
        if len(chunk) != n:
            raise asyncio.IncompleteReadError(chunk, n)
        self._pos += n
        return chunk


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


class FakeProc:
    """Fake process handle recording terminate() calls, never a real child."""

    def __init__(self) -> None:
        self.returncode: int | None = None
        self.terminated = False

    def terminate(self) -> None:
        """Fake terminate: flags the call and reports the SIGTERM code."""
        self.terminated = True
        self.returncode = -15


class ServerHarness:
    """A loopback TCP server speaking enough JSON-RPC for client tests."""

    def __init__(
        self,
        *,
        completion_result: Any = None,
        server_capabilities: dict[str, Any] | None = None,
    ) -> None:
        self.completion_result: Any = (
            completion_result
            if completion_result is not None
            else [{"label": "abc", "kind": 3}]
        )
        self.server_capabilities: dict[str, Any] = (
            {"completionProvider": {"triggerCharacters": [".", "["]}}
            if server_capabilities is None
            else server_capabilities
        )
        self.messages: list[dict[str, Any]] = []
        self.init_params: dict[str, Any] = {}
        self.cancelled: list[Any] = []
        self.shutdown_seen = False
        self.exit_seen = False
        self.server: asyncio.base_events.Server | None = None
        self.proc = FakeProc()

    async def start(self) -> LspClient:
        """Serve a loopback JSON-RPC fake and return a connected client."""
        async def serve(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            try:
                init = await protocol.read_message(reader)
                if init is None:
                    return
                self.init_params = init
                writer.write(protocol.encode_message(protocol.build_response(
                    cast(int, init["id"]),
                    {"capabilities": self.server_capabilities},
                )))
                await writer.drain()
                while True:
                    msg = await protocol.read_message(reader)
                    if msg is None:
                        return
                    self.messages.append(msg)
                    method = msg.get("method", "")
                    if method == "shutdown" and "id" in msg:
                        self.shutdown_seen = True
                        writer.write(protocol.encode_message(
                            protocol.build_response(cast(int, msg["id"]), None)))
                        await writer.drain()
                    elif method == "exit":
                        self.exit_seen = True
                    elif method == "$/cancelRequest":
                        self.cancelled.append(
                            cast(dict[str, object], msg.get("params", {})).get("id")
                        )
                    elif method == "textDocument/completion":
                        writer.write(protocol.encode_message(
                            protocol.build_response(
                                cast(int, msg["id"]), self.completion_result)))
                        await writer.drain()
                    elif method == "boom" and "id" in msg:
                        writer.write(protocol.encode_message(
                            protocol.build_error(cast(int, msg["id"]), -32603, "boom")))
                        await writer.drain()
                    elif "id" in msg:
                        writer.write(protocol.encode_message(
                            protocol.build_error(cast(int, msg["id"]), -32601, "no")))
                        await writer.drain()
            except (asyncio.IncompleteReadError, ConnectionResetError):
                pass
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except (ConnectionError, OSError):
                    pass

        self.server = await asyncio.start_server(serve, "127.0.0.1", 0)
        sockets = self.server.sockets
        assert sockets is not None
        port = list(sockets)[0].getsockname()[1]

        async def connect() -> tuple[Any, Any, Any]:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            return reader, writer, self.proc

        client = LspClient(PY_CONFIG, Path.cwd(), connect=connect, init_timeout=2.0)
        await client.start()
        return client

    async def close(self) -> None:
        """Stop the loopback server and wait for its sockets."""
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()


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


# ------------------------------------------------------------------ fake client


class FakeClient:
    """Stand-in for LspClient used by manager tests (never spawns)."""

    def __init__(  # noqa: Any - fake LSP server boundary; no stubs
        self,
        config: ServerConfig,
        root: Path,
        *,
        on_notification: Any = None,
        completion: Any = None,
    ) -> None:
        self.config = config
        self.root = root
        self.state = ServerState.READY
        self.error = ""
        #: Negotiated TextDocumentSyncKind (1 Full / 2 incremental), read
        #: by the manager's send path; tests opt into incremental per fake.
        self.sync_kind: int = 1
        self.trigger_characters: tuple[str, ...] = (".",)
        self.sent: list[tuple[str, Any]] = []
        self.started = False
        self.stopped = False
        self._on_notification = on_notification
        self._completion: Any = completion if completion is not None else []
        # Mirrors the real client's in-flight request table so tests can
        # assert completed requests are actually evicted (P6 regression).
        self._pending: dict[int, asyncio.Future[Any]] = {}

    async def start(self) -> None:
        """Fake start: only records that the client was started."""
        self.started = True

    async def stop(self) -> None:
        """Fake stop: marks stopped and flips the state to STOPPED."""
        self.stopped = True
        self.state = ServerState.STOPPED

    async def notify(self, method: str, params: Any) -> None:
        """Fake notify: records the (method, params) pair."""
        self.sent.append((method, params))

    async def request(self, method: str, params: Any) -> Any:
        """Fake request: records the call and replays the scripted result."""
        self.sent.append((method, params))
        return self._completion

    async def start_request(self, method: str, params: Any) -> tuple[int, Any]:
        """Fake start_request: records the call; the future is already done."""
        self.sent.append((method, params))
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        future.set_result(self._completion)
        self._pending[1] = future
        return 1, future

    def settle_request(self, request_id: int) -> None:
        """Fake settle: mirrors the real client's pending-future cleanup."""
        self.sent.append(("$/settleRequest", request_id))
        self._pending.pop(request_id, None)

    async def send_cancel(self, request_id: int) -> None:
        """Fake cancel: records the $/cancelRequest notification."""
        self.sent.append(("$/cancelRequest", request_id))

    def publish(self, params: dict[str, Any]) -> None:
        """Fake diagnostics pump: feeds the notification sink."""
        if self._on_notification is not None:
            self._on_notification("textDocument/publishDiagnostics", params)


def make_python_doc(tmp: str, text: str = "x = 1\n") -> Document:
    """Write *text* to a Python file under *tmp* and open it as a Document."""
    path = Path(tmp) / "mod.py"
    path.write_text(text, encoding="utf-8")
    return Document.open(path)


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


@dataclass
class ManagerSession:
    """Bundle handed to the manager-lifecycle tests by ``session``."""

    mgr: LspManager
    doc: Document
    events: list[str]
    fakes: list[FakeClient]

    def client(self) -> FakeClient:
        """The single fake created by the fixture (exact count asserted)."""
        assert len(self.fakes) == 1
        return self.fakes[0]


@pytest.fixture
def session(tmp_path: Path) -> ManagerSession:
    """Manager plus one fake client and an event log for lifecycle tests."""
    events: list[str] = []
    fakes: list[FakeClient] = []
    managers: list[LspManager] = []

    def factory(config: ServerConfig, path: Path) -> FakeClient:
        # The factory is responsible for wiring the manager notification
        # sink, just like the real LspClient constructor does.
        mgr = managers[0]

        def on_notification(method: str, params: dict[str, Any]) -> None:
            mgr.handle_notification(method, params)

        fake = FakeClient(config, path, on_notification=on_notification)
        fakes.append(fake)
        return fake

    mgr = LspManager(
        workspace_root=lambda: tmp_path,
        on_event=lambda event, _doc=None: events.append(event),
        client_factory=cast(Any, factory),
    )
    managers.append(mgr)
    mgr.register_server(PY_CONFIG)
    doc = make_python_doc(str(tmp_path), "value = 1\n")
    return ManagerSession(mgr=mgr, doc=doc, events=events, fakes=fakes)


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


# ------------------------------------------------- sync kind / capabilities


def _client_with_caps(caps: dict[str, Any]) -> LspClient:
    """Build a client whose server capabilities are ``caps``."""
    client = LspClient(PY_CONFIG, Path("."))
    client.server_capabilities = caps
    return client


def test_sync_kind_int_declaration_parses_directly() -> None:
    """Legacy int ``textDocumentSync`` (1 or 2) is taken as-is."""
    assert _client_with_caps({"textDocumentSync": 2}).sync_kind == 2
    assert _client_with_caps({"textDocumentSync": 1}).sync_kind == 1


def test_sync_kind_dict_declaration_uses_change_field() -> None:
    """Dict ``textDocumentSync`` contributes its ``change`` field."""
    assert _client_with_caps({"textDocumentSync": {"change": 2}}).sync_kind == 2
    assert _client_with_caps({"textDocumentSync": {"change": 1}}).sync_kind == 1


def test_sync_kind_missing_defaults_to_full() -> None:
    """Absent ``textDocumentSync`` (including empty caps) falls back to Full."""
    assert _client_with_caps({}).sync_kind == 1


def test_sync_kind_invalid_values_fall_back_to_full() -> None:
    """Out-of-range / malformed declarations fall back to Full (1)."""
    assert _client_with_caps({"textDocumentSync": 0}).sync_kind == 1
    assert _client_with_caps({"textDocumentSync": 3}).sync_kind == 1
    assert _client_with_caps({"textDocumentSync": {"change": 99}}).sync_kind == 1
    assert _client_with_caps({"textDocumentSync": {"change": "2"}}).sync_kind == 1
    assert _client_with_caps({"textDocumentSync": "full"}).sync_kind == 1
    assert _client_with_caps({"textDocumentSync": None}).sync_kind == 1
    # bool is an int subclass; True must not slip through as a sync kind.
    assert _client_with_caps({"textDocumentSync": True}).sync_kind == 1


def test_initialize_params_declare_incremental_text_document_sync() -> None:
    """Client capabilities advertise top-level ``textDocumentSync`` with
    incremental ``change`` and keep the legacy synchronization block."""
    params = LspClient(PY_CONFIG, Path("."))._initialize_params()
    caps = cast(dict[str, object], params["capabilities"])
    assert caps["textDocumentSync"] == {
        "openClose": True,
        "change": 2,
        "save": True,
    }
    sync = cast(
        dict[str, object],
        cast(dict[str, object], caps["textDocument"])["synchronization"],
    )
    assert sync == {"didSave": True, "dynamicRegistration": False}


def test_reregistering_a_server_stops_the_old_client(tmp_path: Path) -> None:
    """Replacing a server config stops the cached old client instead of
    leaking it (2026 plan-a M-3: register_server pops without stop)."""
    async def scenario() -> None:
        class CountingClient(FakeClient):
            """FakeClient that counts stop() calls."""

            def __init__(self, *a: Any, **kw: Any) -> None:
                super().__init__(*a, **kw)
                self.stop_calls = 0

            @override
            async def stop(self) -> None:
                """Record the call, then run the fake stop."""
                self.stop_calls += 1
                await super().stop()

        created: list[CountingClient] = []

        def factory(config: ServerConfig, root: Path) -> FakeClient:
            client = CountingClient(config, root)
            created.append(client)
            return client

        mgr = LspManager(
            workspace_root=lambda: tmp_path,
            client_factory=cast(Any, factory),
        )
        mgr.register_server(PY_CONFIG)
        doc = make_python_doc(str(tmp_path))
        old = await mgr.ensure_client(doc)
        assert isinstance(old, CountingClient)
        assert old.stop_calls == 0

        mgr.register_server(
            ServerConfig(name=PY_CONFIG.name, command="v2", filetypes=["py"])
        )
        for _ in range(100):
            if old.stop_calls:
                break
            await asyncio.sleep(0.01)
        assert old.stop_calls == 1  # stopped exactly once, not leaked
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_unregister_server_forgets_the_config() -> None:
    """``unregister_server`` drops the config and reports unknown names."""
    manager = LspManager()
    manager.register_server(ServerConfig(name="probe", command="tss", filetypes=["ts"]))
    assert manager.config_names() == ["probe"]

    assert manager.unregister_server("probe") is True
    assert manager.config_names() == []

    assert manager.unregister_server("probe") is False


def test_completion_evicts_pending_request_after_settle(
    session: ManagerSession,
) -> None:
    """P6 regression: a settled completion request leaves ``_pending`` empty.

    ``request_completion`` used to await the ``start_request`` future without
    evicting it, leaking one future (and its raw response payload) per popup
    until the connection was torn down.
    """
    async def scenario() -> None:
        mgr = session.mgr
        doc = session.doc
        await mgr.on_document_shown(doc)
        client = session.client()
        assert await mgr.request_completion(doc, 0, 0, prefix_start_col=0) == []
        # The future settled (success path); the pending entry must be gone.
        assert client._pending == {}
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_notify_edit_skips_full_text_materialization_on_same_version(
    session: ManagerSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """P5 regression: an unchanged buffer version never materializes text.

    ``notify_edit`` used to call ``buffer.get_text()`` (an O(document) join)
    on every keystroke before deciding the text was unchanged.
    """
    async def scenario() -> None:
        mgr = session.mgr
        doc = session.doc
        await mgr.on_document_shown(doc)
        calls = [0]

        real_get_text = doc.buffer.get_text

        def counting_get_text() -> str:
            calls[0] += 1
            return real_get_text()

        monkeypatch.setattr(doc.buffer, "get_text", counting_get_text)

        # No edit since didOpen: version matches, zero materialization.
        mgr.notify_edit(doc)
        assert calls[0] == 0
        assert mgr._change_timers == {}

        # A real edit (version bump) never materializes the full text
        # anymore: the double-insurance compare and the debounce flush both
        # work on row snapshots (tuple(doc.buffer.lines)); the send path
        # joins only on the Full branch.  last_synced_version advances
        # after the send.
        doc.buffer.insert_text("x")
        mgr.notify_edit(doc)
        assert calls[0] == 0
        internals = cast(Any, mgr)
        uri = internals._uri(doc)
        timer = internals._change_timers.pop(uri, None)
        assert timer is not None
        timer.cancel()
        internals._flush_change(doc, uri)
        await asyncio.sleep(0)
        state = internals._open[uri]
        assert state.last_synced_version == doc.buffer.content_version
        assert calls[0] == 0
        # A follow-up notify_edit on the now-synced buffer short-circuits.
        mgr.notify_edit(doc)
        assert calls[0] == 0
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_notify_edit_arms_debounce_on_pending_dirty_range(
    session: ManagerSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pending dirty range proves the text moved: arm without a snapshot.

    Every content-changing buffer operation records an edited-row range, so
    ``notify_edit`` arms the debounce on a pending range without paying the
    O(document) row-snapshot compare; that compare stays reserved for the
    consumed-range fallback.
    """
    async def scenario() -> None:
        mgr = session.mgr
        doc = session.doc
        await mgr.on_document_shown(doc)
        calls = [0]

        real_get_text = doc.buffer.get_text

        def counting_get_text() -> str:
            calls[0] += 1
            return real_get_text()

        monkeypatch.setattr(doc.buffer, "get_text", counting_get_text)

        # A real edit: the version bumps and the dirty range stays pending.
        doc.buffer.insert_text("x")
        assert doc.buffer.dirty_range is not None
        mgr.notify_edit(doc)
        internals = cast(Any, mgr)
        uri = internals._uri(doc)
        timer = internals._change_timers.pop(uri, None)
        assert timer is not None
        timer.cancel()
        # The pending range armed the debounce without any O(N) snapshot.
        assert calls[0] == 0
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_notify_edit_falls_back_to_snapshot_after_dirty_consumed(
    session: ManagerSession,
) -> None:
    """After a render consumes the dirty range, the exact compare decides.

    ``take_dirty_range`` (the highlight-diff consume) leaves no pending
    range, so ``notify_edit`` falls back to the row-snapshot compare; a
    version bump whose lines are equal (chunked fill of identical rows)
    still schedules nothing -- the double-insurance scenario.
    """
    async def scenario() -> None:
        mgr = session.mgr
        doc = session.doc
        await mgr.on_document_shown(doc)
        internals = cast(Any, mgr)
        uri = internals._uri(doc)
        state = internals._open[uri]
        baseline_lines = state.last_synced_lines
        # Chunked fill of the very same rows: version advances, lines equal.
        doc.buffer.fill_lines(0, list(baseline_lines))
        assert doc.buffer.content_version != state.last_synced_version
        assert doc.buffer.dirty_range is not None
        # A render pass consumed the range before notify_edit runs.
        doc.buffer.take_dirty_range()
        assert doc.buffer.dirty_range is None
        mgr.notify_edit(doc)
        assert mgr._change_timers == {}
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_notify_edit_undo_false_positive_sends_nothing(
    session: ManagerSession,
) -> None:
    """An edit undone before the debounce fires sends no didChange.

    The pending-range gate arms the debounce on edit-then-undo (lines are
    back to the synced snapshot, range pending); ``_flush_change`` then
    re-compares and short-circuits without touching the server state.
    """
    async def scenario() -> None:
        mgr = session.mgr
        doc = session.doc
        await mgr.on_document_shown(doc)
        internals = cast(Any, mgr)
        uri = internals._uri(doc)
        state = internals._open[uri]
        synced_lines = state.last_synced_lines
        synced_version = state.version
        doc.buffer.insert_text("x")
        assert doc.buffer.undo()
        assert tuple(doc.buffer.lines) == synced_lines
        assert doc.buffer.dirty_range is not None
        mgr.notify_edit(doc)
        timer = internals._change_timers.pop(uri, None)
        assert timer is not None
        timer.cancel()
        internals._flush_change(doc, uri)
        await asyncio.sleep(0)
        assert state.last_synced_lines == synced_lines
        assert state.version == synced_version
        assert mgr._change_timers == {}
        await mgr.shutdown_all()

    asyncio.run(scenario())


# ------------------------------------------- incremental didChange (sync kind 2)

#: ``(mgr, fakes, doc, internals)`` bundle built by :func:`_sync_session`;
#: ``internals`` is the manager cast to ``Any`` for the test-pinned seams.
type _SyncSession = tuple[LspManager, list[FakeClient], Document, Any]


def _sync_session(tmp_path: Path, sync_kind: int, text: str) -> _SyncSession:
    """Manager plus one fake client negotiating *sync_kind* and a document."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    fakes: list[FakeClient] = []
    managers: list[LspManager] = []

    def factory(config: ServerConfig, path: Path) -> FakeClient:
        # The factory wires the manager notification sink, like the real
        # LspClient constructor does.
        mgr = managers[0]

        def on_notification(method: str, params: dict[str, Any]) -> None:
            mgr.handle_notification(method, params)

        fake = FakeClient(config, path, on_notification=on_notification)
        fake.sync_kind = sync_kind
        fakes.append(fake)
        return fake

    mgr = LspManager(
        workspace_root=lambda: tmp_path,
        client_factory=cast(Any, factory),
    )
    managers.append(mgr)
    mgr.register_server(PY_CONFIG)
    doc = make_python_doc(str(tmp_path), text)
    return mgr, fakes, doc, cast(Any, mgr)


def _did_changes(client: FakeClient) -> list[dict[str, Any]]:
    """The params of every didChange notification *client* recorded."""
    return [p for m, p in client.sent if m == "textDocument/didChange"]


def test_incremental_sync_sends_range_patches_not_full_text(tmp_path: Path) -> None:
    """A sync-kind-2 server receives range patches whose text is the patch
    text, never the full document."""
    async def scenario() -> None:
        mgr, fakes, doc, internals = _sync_session(tmp_path, 2, "abc\ndef\n")
        await mgr.on_document_shown(doc)
        doc.buffer.insert_text("X")
        internals._flush_change(doc, internals._uri(doc))
        await asyncio.sleep(0)
        changed = _did_changes(fakes[0])
        assert len(changed) == 1
        change = changed[0]["contentChanges"][0]
        assert "range" in change
        # The edit prepends "X" on the first row: a one-character patch,
        # not "Xabc\ndef".
        assert change["text"] == "X"
        await mgr.shutdown_all()

    asyncio.run(scenario())


async def _assert_replay_matches_full(
    tmp_path: Path,
    initial: str,
    edits: Sequence[tuple[tuple[int, int] | None, str]],
    *,
    on_changes: Callable[[list[dict[str, Any]]], None] | None = None,
) -> None:
    """Drive inc/full managers through *edits* and assert wire replay parity.

    ``None`` in an edit keeps the buffer's current cursor (the original
    sequential-insert guard); an explicit ``Pos`` exercises a known UTF-16
    anchor.  ``on_changes`` receives every captured incremental didChange
    for case-specific range/version assertions.
    """
    inc = _sync_session(tmp_path / "inc", 2, initial)
    full = _sync_session(tmp_path / "full", 1, initial)
    inc_mgr, inc_fakes, inc_doc, inc_int = inc
    full_mgr, full_fakes, full_doc, full_int = full
    await inc_mgr.on_document_shown(inc_doc)
    await full_mgr.on_document_shown(full_doc)
    server_lines = initial.split("\n")
    try:
        for index, (cursor, text) in enumerate(edits, start=1):
            if cursor is not None:
                inc_doc.buffer.set_cursor(cursor)
                full_doc.buffer.set_cursor(cursor)
            inc_doc.buffer.insert_text(text)
            full_doc.buffer.insert_text(text)
            inc_int._flush_change(inc_doc, inc_int._uri(inc_doc))
            full_int._flush_change(full_doc, full_int._uri(full_doc))
            await asyncio.sleep(0)
            inc_changes = _did_changes(inc_fakes[0])
            full_changes = _did_changes(full_fakes[0])
            assert len(inc_changes) == index
            assert len(full_changes) == index
            server_lines = apply_changes(
                server_lines, inc_changes[-1]["contentChanges"]
            )
            assert (
                "\n".join(server_lines)
                == inc_doc.buffer.get_text()
                == full_doc.buffer.get_text()
            )
            assert full_changes[-1]["contentChanges"] == [
                {"text": full_doc.buffer.get_text()}
            ]
        if on_changes is not None:
            on_changes(_did_changes(inc_fakes[0]))
    finally:
        await inc_mgr.shutdown_all()
        await full_mgr.shutdown_all()


def test_incremental_replay_matches_full_mode_byte_for_byte(tmp_path: Path) -> None:
    """Manager-level differential guard: the same edit sequence replayed
    through the server simulator after incremental patches lands on the
    exact full text the Full-mode manager sends."""

    async def scenario() -> None:
        await _assert_replay_matches_full(
            tmp_path,
            "alpha\nbeta\ngamma\n",
            [(None, "X"), (None, "Y\n"), (None, "Z")],
        )

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(OSError("pipe closed"), id="os-error"),
        pytest.param(LspError("notify failed"), id="lsp-error"),
    ],
)
def test_incremental_send_failure_keeps_snapshot_and_retries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
) -> None:
    """Both branches of ``except (LspError, OSError)`` leave the didOpen
    snapshot stale; the next flush retries and advances only on success."""

    async def scenario() -> None:
        mgr, fakes, doc, internals = _sync_session(tmp_path, 2, "abc\n")
        await mgr.on_document_shown(doc)
        client = fakes[0]
        real_notify = client.notify
        failures = {"left": 1}

        async def flaky(method: str, params: Any) -> None:
            if method == "textDocument/didChange" and failures["left"] > 0:
                failures["left"] -= 1
                raise error
            await real_notify(method, params)

        monkeypatch.setattr(client, "notify", flaky)
        uri = internals._uri(doc)
        doc.buffer.insert_text("X")
        internals._flush_change(doc, uri)
        await asyncio.sleep(0)
        state = internals._open[uri]
        # The didOpen snapshot stands: nothing advanced, nothing recorded.
        assert state.last_synced_lines == ("abc", "")
        assert state.version == 1
        assert _did_changes(client) == []

        doc.buffer.insert_text("Y")
        internals._flush_change(doc, uri)
        await asyncio.sleep(0)
        changed = _did_changes(client)
        assert len(changed) == 1
        assert changed[0]["textDocument"]["version"] == 2
        assert state.version == 2
        assert state.last_synced_lines == tuple(doc.buffer.lines)
        assert state.last_synced_version == doc.buffer.content_version
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_inflight_did_change_serializes_completion_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A didChange already in flight makes the ``request_completion``
    fallback wait on the per-uri lock, then send only the remainder
    (review R2: the skip-gate used to drop in-window edits).

    While the debounced send hangs inside ``notify``, the completion path
    sees the same stale ``last_synced_lines`` snapshot and would build the
    identical patch -- sending it twice inserts the text twice.  With the
    serialization lock the fallback waits; when the buffer has not
    changed since, it computes an empty patch and exits without a
    second notify, so exactly one didChange leaves and the server-style
    replay of its patches lands on the live buffer text.
    """
    async def scenario() -> None:
        mgr, fakes, doc, internals = _sync_session(tmp_path, 2, "abc\n")
        await mgr.on_document_shown(doc)
        client = fakes[0]
        release = asyncio.Event()
        real_notify = client.notify

        async def hanging(method: str, params: Any) -> None:
            if method == "textDocument/didChange":
                await release.wait()
            await real_notify(method, params)

        monkeypatch.setattr(client, "notify", hanging)
        uri = internals._uri(doc)
        doc.buffer.insert_text("X")
        internals._flush_change(doc, uri)
        await asyncio.sleep(0)
        # The send task is suspended inside notify; the completion fallback
        # flush now races in and waits on the lock (empty-patch early exit).
        fallback = asyncio.ensure_future(mgr.request_completion(
            doc, 0, 0, prefix_start_col=0
        ))
        await asyncio.sleep(0)
        release.set()
        completions = await fallback
        assert completions == []
        for _ in range(10):
            await asyncio.sleep(0)
        changed = _did_changes(client)
        assert len(changed) == 1
        server_lines = apply_changes(["abc", ""], changed[0]["contentChanges"])
        assert "\n".join(server_lines) == doc.buffer.get_text()
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_inflight_did_change_waiter_flushes_edits_made_during_send(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Edits made while a didChange hangs in ``notify`` are not dropped:
    the queued send wakes up, re-diffs against the advanced
    ``last_synced_lines`` and flushes the remaining delta (review R2
    blocker regression guard for the skip-gate's lost-edit window).
    """
    async def scenario() -> None:
        mgr, fakes, doc, internals = _sync_session(tmp_path, 2, "abc\n")
        await mgr.on_document_shown(doc)
        client = fakes[0]
        release = asyncio.Event()
        real_notify = client.notify

        async def hanging(method: str, params: Any) -> None:
            if method == "textDocument/didChange":
                await release.wait()
            await real_notify(method, params)

        monkeypatch.setattr(client, "notify", hanging)
        uri = internals._uri(doc)
        doc.buffer.insert_text("X")
        internals._flush_change(doc, uri)
        await asyncio.sleep(0)
        # While the first send hangs, edit the buffer again and flush:
        # the second dispatch must queue on the per-uri lock, not skip.
        doc.buffer.insert_text("Y")
        internals._flush_change(doc, uri)
        await asyncio.sleep(0)
        # Nothing on the wire yet: the first send is still suspended
        # inside notify, the second is queued behind the lock.
        assert len(_did_changes(client)) == 0
        release.set()
        for _ in range(10):
            await asyncio.sleep(0)
        changed = _did_changes(client)
        assert len(changed) == 2
        # Wire versions are allocated under the per-uri lock, so two
        # senders for one uri always put strictly increasing numbers on
        # the wire (review R3: caller-computed versions could repeat).
        versions = [params["textDocument"]["version"] for params in changed]
        assert versions == sorted(set(versions))
        # Server-style replay of both patch sets lands on the live buffer
        # text: nothing lost, nothing inserted twice.
        server_lines = ["abc", ""]
        for params in changed:
            server_lines = apply_changes(server_lines, params["contentChanges"])
        assert "\n".join(server_lines) == doc.buffer.get_text()
        state = internals._open[uri]
        assert state.last_synced_lines == tuple(doc.buffer.lines)
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_did_change_race_with_did_close_sends_nothing_after_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A didChange queued behind an in-flight send is re-checked against
    the open table before going on the wire: when the document was closed
    while the first send hung, the waiter exits without a notify and the
    closed document's state never advances (review R2: didClose race).
    """
    async def scenario() -> None:
        mgr, fakes, doc, internals = _sync_session(tmp_path, 2, "abc\n")
        await mgr.on_document_shown(doc)
        client = fakes[0]
        release = asyncio.Event()
        real_notify = client.notify

        async def hanging(method: str, params: Any) -> None:
            if method == "textDocument/didChange":
                await release.wait()
            await real_notify(method, params)

        monkeypatch.setattr(client, "notify", hanging)
        uri = internals._uri(doc)
        doc.buffer.insert_text("X")
        internals._flush_change(doc, uri)
        await asyncio.sleep(0)
        # Queue a second send while the first hangs, then close the
        # document: the pop happens before either sender can advance.
        doc.buffer.insert_text("Y")
        internals._flush_change(doc, uri)
        await asyncio.sleep(0)
        await mgr.on_document_closed(doc)
        release.set()
        for _ in range(10):
            await asyncio.sleep(0)
        # Only the first didChange (sent before the close) is on the wire;
        # the waiter's pre-notify re-check saw the closed document and
        # bailed out, so the post-close edits never reach the server.
        assert len(_did_changes(client)) == 1
        assert "textDocument/didClose" in [m for m, _ in client.sent]
        assert internals._open.get(uri) is None
        # The close dropped the lock entry and the waiter's identity-based
        # cleanup would drop it too: a reopened uri never reuses the stale
        # lock (review R3 N5).
        assert uri not in internals._change_locks
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_no_did_change_after_did_open_without_edits(tmp_path: Path) -> None:
    """Opening a document and touching nothing sends no didChange."""
    async def scenario() -> None:
        mgr, fakes, doc, internals = _sync_session(tmp_path, 2, "abc\n")
        await mgr.on_document_shown(doc)
        mgr.notify_edit(doc)
        internals._flush_change(doc, internals._uri(doc))
        await asyncio.sleep(0)
        assert _did_changes(fakes[0]) == []
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_large_file_single_key_edit_payload_is_decoupled_from_document_length(
    tmp_path: Path,
) -> None:
    """The same single-key edit produces byte-identical didChange frames
    on a 200-row and a 4000-row document: the wire payload stays under
    1 KiB and at least two orders of magnitude below the full text."""
    small = "x = 1\n" + ("a" * 80 + "\n") * 200
    large = "x = 1\n" + ("a" * 80 + "\n") * 4000

    async def one_session(text: str) -> dict[str, Any]:
        mgr, fakes, doc, internals = _sync_session(tmp_path, 2, text)
        try:
            await mgr.on_document_shown(doc)
            doc.buffer.insert_text("X")
            internals._flush_change(doc, internals._uri(doc))
            await asyncio.sleep(0)
            changed = _did_changes(fakes[0])
            assert len(changed) == 1
            return changed[0]
        finally:
            await mgr.shutdown_all()

    async def scenario() -> None:
        # Both sessions share the same URI: _sync_session always writes
        # mod.py under tmp_path.
        small_params = await one_session(small)
        large_params = await one_session(large)
        assert small_params["contentChanges"] == large_params["contentChanges"]
        change = large_params["contentChanges"][0]
        assert change["text"] == "X"
        assert change["range"]["start"] == {"line": 0, "character": 0}
        small_frame = protocol.encode_message(
            protocol.build_notification("textDocument/didChange", small_params)
        )
        large_frame = protocol.encode_message(
            protocol.build_notification("textDocument/didChange", large_params)
        )
        assert len(small_frame) == len(large_frame) < 1024
        assert len(large.encode("utf-8")) > 100 * len(large_frame)
        assert "a" * 80 not in json.dumps(large_params)
        assert large_frame.startswith(b"Content-Length: ")
        assert await protocol.read_message(FakeReader(large_frame)) is not None

    asyncio.run(scenario())


def test_incremental_wire_replay_matches_full_mode_for_astral_and_cross_line_edits(
    tmp_path: Path,
) -> None:
    """Incremental patches carrying emoji (UTF-16 column), CJK rows and
    astral/cross-line splices replay through the server simulator onto the
    exact text the Full-mode manager sends, byte for byte."""

    def assert_wire_shape(changes: list[dict[str, Any]]) -> None:
        assert [
            params["textDocument"]["version"] for params in changes
        ] == [2, 3, 4]
        first = changes[0]["contentChanges"][0]
        assert first["range"]["start"] == {"line": 0, "character": 3}
        assert first["range"]["end"] == {"line": 0, "character": 3}
        assert first["rangeLength"] == 0
        assert first["text"] == "X"
        second = changes[1]["contentChanges"][0]
        assert "\n" in second["text"]
        # A pure row insertion anchors a zero-width range at the end of
        # the previous row; the cross-line splice rides in the text.
        assert second["range"]["start"] == {"line": 1, "character": 2}
        assert second["range"]["end"] == {"line": 1, "character": 2}
        assert second["rangeLength"] == 0
        assert second["text"] == "\nZ"

    async def scenario() -> None:
        await _assert_replay_matches_full(
            tmp_path,
            "a\U0001F600b\n你好\nc\n",
            [
                ((0, 2), "X"),
                ((1, 2), "\nZ"),
                ((3, 0), "\U0001F40D"),
            ],
            on_changes=assert_wire_shape,
        )

    asyncio.run(scenario())


def test_full_mode_did_change_race_with_did_close_sends_nothing_after_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With Full sync, a didChange queued behind an in-flight send is
    dropped when the document is closed while the first send hangs: only
    the pre-close whole-document payload reaches the server."""
    async def scenario() -> None:
        mgr, fakes, doc, internals = _sync_session(tmp_path, 1, "abc\n")
        await mgr.on_document_shown(doc)
        client = fakes[0]
        release = asyncio.Event()
        real_notify = client.notify

        async def hanging(method: str, params: Any) -> None:
            if method == "textDocument/didChange":
                await release.wait()
            await real_notify(method, params)

        monkeypatch.setattr(client, "notify", hanging)
        uri = internals._uri(doc)
        doc.buffer.insert_text("X")
        internals._flush_change(doc, uri)
        await asyncio.sleep(0)
        # Queue a second send while the first hangs, then close the
        # document; the waiter's pre-notify re-check must bail out.
        doc.buffer.insert_text("Y")
        internals._flush_change(doc, uri)
        await asyncio.sleep(0)
        await mgr.on_document_closed(doc)
        release.set()
        for _ in range(10):
            await asyncio.sleep(0)
        changed = _did_changes(client)
        assert len(changed) == 1
        # Only the first didChange (sent before the close) is on the wire;
        # the post-close edit never reaches the server.
        assert changed[0]["contentChanges"] == [{"text": "Xabc\n"}]
        assert "textDocument/didClose" in [m for m, _ in client.sent]
        assert internals._open.get(uri) is None
        assert uri not in internals._change_locks
        # Full branch shape: no range field anywhere in the params.
        assert "range" not in json.dumps(changed[0])
        await mgr.shutdown_all()

    asyncio.run(scenario())


# ------------------------ path gate / URI retarget / single didOpen (plan-b)


def test_state_for_doc_is_none_for_unnamed_buffer_with_filetype_override(
) -> None:
    """An unnamed document has no URI so no server can ever serve it:
    ``state_for_doc`` returns ``None`` like ``supports``/``ensure_client``
    instead of advertising a configured server."""
    mgr = LspManager()
    mgr.register_server(PY_CONFIG)
    doc = Document(None)
    doc.filetype_override = "py"

    async def scenario() -> None:
        assert mgr.state_for_doc(doc) is None
        assert mgr.supports(doc) is False
        assert await mgr.ensure_client(doc) is None

    asyncio.run(scenario())
    assert mgr._clients == {}


def test_state_for_doc_reports_configured_for_named_buffer() -> None:
    """A named document with a matching server still reports CONFIGURED."""
    mgr = LspManager()
    mgr.register_server(PY_CONFIG)
    doc = Document(Path("a.py"))
    assert mgr.state_for_doc(doc) is ServerState.CONFIGURED
    assert mgr.supports(doc) is True


def test_on_document_retargeted_from_unnamed_sends_did_open(
    session: ManagerSession, tmp_path: Path
) -> None:
    """:saveas on an unnamed buffer attaches the server exactly like a
    document-shown event: one didOpen with the new URI."""
    async def scenario() -> None:
        mgr = session.mgr
        doc = Document(None)
        doc.filetype_override = "py"
        doc.buffer.insert_text("x = 1\n")
        doc.path = tmp_path / "new.py"

        await mgr.on_document_retargeted(doc, None)

        client = session.client()
        opens = [p for m, p in client.sent if m == "textDocument/didOpen"]
        assert len(opens) == 1
        params = opens[0]["textDocument"]
        assert params["uri"] == protocol.path_to_uri(doc.path)
        assert params["languageId"] == PY_CONFIG.language_id("py")
        assert params["text"] == "x = 1\n"
        assert mgr.is_open(doc) is True
        assert client.started is True
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_on_document_retargeted_from_named_path_closes_old_uri_and_opens_new(
    session: ManagerSession, tmp_path: Path
) -> None:
    """A save-as to a new path drops the old URI (with didClose) before the
    new document is opened; the old URI leaves _open and the URI cache."""
    async def scenario() -> None:
        mgr = session.mgr
        internals = cast(Any, mgr)
        doc = session.doc
        old = tmp_path / "old.py"
        new = tmp_path / "new.py"
        doc.path = old
        await mgr.on_document_shown(doc)
        old_uri = protocol.path_to_uri(old)
        assert old_uri in internals._open

        doc.path = new
        await mgr.on_document_retargeted(doc, old)

        client = session.client()
        closes = [p for m, p in client.sent if m == "textDocument/didClose"]
        assert len(closes) == 1
        assert closes[0]["textDocument"]["uri"] == old_uri
        opens = [p for m, p in client.sent
                 if m == "textDocument/didOpen"
                 and p["textDocument"]["uri"] == protocol.path_to_uri(new)]
        assert len(opens) == 1
        assert mgr.is_open(doc) is True
        new_uri = protocol.path_to_uri(new)
        assert old_uri not in internals._open
        assert new_uri in internals._open
        assert old_uri not in internals._uri_cache.values()
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_on_document_retargeted_same_path_only_sends_did_save(
    session: ManagerSession,
) -> None:
    """An unchanged path keeps the ordinary didSave; nothing is closed or
    re-opened."""
    async def scenario() -> None:
        mgr = session.mgr
        doc = session.doc
        await mgr.on_document_shown(doc)
        client = session.client()
        opens = [m for m, _ in client.sent if m == "textDocument/didOpen"]
        assert opens == ["textDocument/didOpen"]

        await mgr.on_document_retargeted(doc, doc.path)

        saves = [m for m, _ in client.sent if m == "textDocument/didSave"]
        assert saves == ["textDocument/didSave"]
        opens = [m for m, _ in client.sent if m == "textDocument/didOpen"]
        assert opens == ["textDocument/didOpen"]
        closes = [m for m, _ in client.sent if m == "textDocument/didClose"]
        assert closes == []
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_on_document_retargeted_without_matching_server_is_noop(
    session: ManagerSession, tmp_path: Path
) -> None:
    """A document whose filetype no server claims stays unopened: no client
    is started and the open table stays empty."""
    async def scenario() -> None:
        mgr = session.mgr
        doc = Document(None)
        doc.path = tmp_path / "note.txt"

        await mgr.on_document_retargeted(doc, None)

        assert session.fakes == []
        assert mgr.is_open(doc) is False
        assert cast(Any, mgr)._open == {}

    asyncio.run(scenario())


def test_concurrent_document_shown_sends_single_did_open(
    session: ManagerSession, tmp_path: Path
) -> None:
    """Two overlapping refresh workers must not both send didOpen for the
    same uri: the in-flight handshake set serializes them."""
    async def scenario() -> None:
        class YieldStartClient(FakeClient):
            """FakeClient whose start() yields once, opening a race window."""

            @override
            async def start(self) -> None:
                """Fake start that suspends so a second caller can race in."""
                self.started = True
                await asyncio.sleep(0)

        fakes: list[FakeClient] = []

        def factory(config: ServerConfig, path: Path) -> FakeClient:
            fake = YieldStartClient(config, path)
            fakes.append(fake)
            return fake

        mgr = LspManager(
            workspace_root=lambda: tmp_path,
            client_factory=cast(Any, factory),
        )
        mgr.register_server(PY_CONFIG)
        doc = make_python_doc(str(tmp_path))
        tasks = [
            asyncio.create_task(mgr.on_document_shown(doc)) for _ in range(2)
        ]
        await asyncio.gather(*tasks)
        client = fakes[0]
        opens = [m for m, _ in client.sent if m == "textDocument/didOpen"]
        assert opens == ["textDocument/didOpen"]
        assert len(cast(Any, mgr)._open) == 1
        assert cast(Any, mgr)._opening == set()
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_on_document_closed_still_clears_state_after_uri_extraction(
    session: ManagerSession,
) -> None:
    """After the ``_close_uri`` extraction the close path still forgets the
    open state, the change timer and the cached URI, and sends didClose."""
    async def scenario() -> None:
        mgr = session.mgr
        internals = cast(Any, mgr)
        doc = session.doc
        await mgr.on_document_shown(doc)
        uri = internals._uri(doc)
        doc.buffer.insert_text("x")
        mgr.notify_edit(doc)
        assert uri in internals._change_timers

        await mgr.on_document_closed(doc)

        client = session.client()
        closes = [m for m, _ in client.sent if m == "textDocument/didClose"]
        assert closes == ["textDocument/didClose"]
        assert uri not in internals._change_timers
        # Check the cache before is_open: that call re-populates it.
        assert uri not in internals._uri_cache.values()
        assert mgr.is_open(doc) is False
        await mgr.shutdown_all()

    asyncio.run(scenario())


# ------------------------------------------------- retarget equivalence (plan-e)


def test_on_document_retargeted_same_uri_with_different_spelling_only_sends_did_save(
    session: ManagerSession, tmp_path: Path
) -> None:
    """A save-as to a different spelling of the same resolved path counts as
    *the same* document: only didSave, no didClose/didOpen round trip, and
    no duplicate URI-cache key."""
    async def scenario() -> None:
        from yate.editor_core.buffer import TextBuffer

        mgr = session.mgr
        doc = Document(tmp_path / "a.py", buffer=TextBuffer("value = 1\n"))
        await mgr.on_document_shown(doc)
        client = session.client()
        assert len([m for m, _ in client.sent
                    if m == "textDocument/didOpen"]) == 1

        doc.path = tmp_path / "sub" / ".." / "a.py"
        await mgr.on_document_retargeted(doc, tmp_path / "a.py")

        assert [m for m, _ in client.sent
                if m == "textDocument/didClose"] == []
        opens = [m for m, _ in client.sent if m == "textDocument/didOpen"]
        assert opens == ["textDocument/didOpen"]
        saves = [m for m, _ in client.sent if m == "textDocument/didSave"]
        assert saves == ["textDocument/didSave"]
        assert mgr.is_open(doc) is True
        assert len(cast(Any, mgr)._uri_cache) == 1
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_on_document_retargeted_to_uri_owned_by_another_document_reopens_for_new_owner(
    session: ManagerSession,
) -> None:
    """Saving tab *a* onto tab *b*'s path must steal the URI: both old and
    target URIs get didClose, and the didOpen for the target URI carries
    *a*'s text; _open then maps the URI to *a*."""
    async def scenario() -> None:
        from yate.editor_core.buffer import TextBuffer

        mgr = session.mgr
        a = Document(Path("x.py"), buffer=TextBuffer("a\n"))
        b = Document(Path("y.py"), buffer=TextBuffer("b\n"))
        await mgr.on_document_shown(a)
        await mgr.on_document_shown(b)
        client = session.client()
        new_uri = protocol.path_to_uri(Path("y.py"))
        old_uri = protocol.path_to_uri(Path("x.py"))

        b_path = b.path
        assert b_path is not None
        a.path = b_path
        await mgr.on_document_retargeted(a, Path("x.py"))

        closes = [p["textDocument"]["uri"] for m, p in client.sent
                  if m == "textDocument/didClose"]
        assert old_uri in closes
        assert new_uri in closes
        opens = [p for m, p in client.sent
                 if m == "textDocument/didOpen"
                 and p["textDocument"]["uri"] == new_uri
                 and p["textDocument"]["text"] == "a\n"]
        assert len(opens) == 1
        assert opens[0]["textDocument"]["text"] == "a\n"
        assert cast(Any, mgr)._open[new_uri].doc is a
        assert mgr.is_open(a) is True
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_on_document_retargeted_without_path_is_noop(
    session: ManagerSession,
) -> None:
    """A still-unnamed buffer cannot be retargeted: nothing happens."""
    async def scenario() -> None:
        mgr = session.mgr
        doc = Document(None)

        await mgr.on_document_retargeted(doc, None)

        assert session.fakes == []
        assert cast(Any, mgr)._open == {}
        assert cast(Any, mgr)._opening == set()

    asyncio.run(scenario())


def test_on_document_shown_without_path_is_noop(
    session: ManagerSession,
) -> None:
    """An unnamed buffer never reaches a server even with a known filetype."""
    async def scenario() -> None:
        mgr = session.mgr
        doc = Document(None)
        doc.filetype_override = "py"

        await mgr.on_document_shown(doc)

        assert session.fakes == []
        assert cast(Any, mgr)._open == {}
        assert cast(Any, mgr)._opening == set()

    asyncio.run(scenario())


def test_on_document_shown_notify_failure_leaves_no_open_state(
    session: ManagerSession,
) -> None:
    """A failed didOpen notification must not leave a ghost _open entry nor
    raise out of on_document_shown."""
    async def scenario() -> None:
        class BoomOpenClient(FakeClient):
            """FakeClient whose didOpen notify fails."""

            @override
            async def notify(self, method: str, params: Any) -> None:
                if method == "textDocument/didOpen":
                    raise LspError("boom")
                self.sent.append((method, params))

        mgr = LspManager(
            workspace_root=lambda: session.doc.path,
            client_factory=cast(Any, BoomOpenClient),
        )
        mgr.register_server(PY_CONFIG)
        doc = session.doc

        await mgr.on_document_shown(doc)

        assert cast(Any, mgr)._open == {}
        assert cast(Any, mgr)._opening == set()
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_on_document_closed_during_open_handshake_leaves_no_ghost_state(
    session: ManagerSession, tmp_path: Path
) -> None:
    """A close that lands while the didOpen handshake is in flight wins:
    the opener aborts instead of resurrecting the URI into _open."""
    async def scenario() -> None:
        class YieldStartClient(FakeClient):
            """FakeClient whose start() yields once, widening the race."""

            @override
            async def start(self) -> None:
                """Fake start that suspends so a close can race in."""
                self.started = True
                await asyncio.sleep(0)

        fakes: list[FakeClient] = []

        def factory(config: ServerConfig, path: Path) -> FakeClient:
            fake = YieldStartClient(config, path)
            fakes.append(fake)
            return fake

        mgr = LspManager(
            workspace_root=lambda: tmp_path,
            client_factory=cast(Any, factory),
        )
        mgr.register_server(PY_CONFIG)
        doc = make_python_doc(str(tmp_path))
        assert doc.path is not None
        uri = protocol.path_to_uri(doc.path)

        task = asyncio.create_task(mgr.on_document_shown(doc))
        for _ in range(100):
            if uri in cast(Any, mgr)._opening:
                break
            await asyncio.sleep(0)
        await mgr.on_document_closed(doc)
        await task

        client = fakes[0]
        assert [m for m, _ in client.sent
                if m == "textDocument/didOpen"] == []
        assert cast(Any, mgr)._opening == set()
        assert uri not in cast(Any, mgr)._open
        assert mgr.is_open(doc) is False
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_on_document_retargeted_same_uri_does_not_leave_duplicate_cache_keys(
    session: ManagerSession, tmp_path: Path
) -> None:
    """The old spelling's _uri_cache key is dropped on an equivalent-path
    save-as, so the cache never accumulates duplicate keys per URI."""
    async def scenario() -> None:
        from yate.editor_core.buffer import TextBuffer

        mgr = session.mgr
        doc = Document(tmp_path / "a.py", buffer=TextBuffer("x = 1\n"))
        await mgr.on_document_shown(doc)
        uri = protocol.path_to_uri(tmp_path / "a.py")

        doc.path = tmp_path / "sub" / ".." / "a.py"
        await mgr.on_document_retargeted(doc, tmp_path / "a.py")

        values = list(cast(Any, mgr)._uri_cache.values())
        assert values.count(uri) == 1
        assert tmp_path / "a.py" not in cast(Any, mgr)._uri_cache
        await mgr.shutdown_all()

    asyncio.run(scenario())


def test_on_document_closed_during_didopen_notify_leaves_no_open_state(
    tmp_path: Path,
) -> None:
    """A close landing inside the didOpen notify aborts the post-notify check."""
    async def scenario() -> None:
        class ClosingNotifyClient(FakeClient):
            """FakeClient that closes its document while didOpen is sent."""

            def __init__(
                self,
                config: ServerConfig,
                root: Path,
                manager: LspManager,
                document: Document,
            ) -> None:
                super().__init__(config, root)
                self._manager = manager
                self._document = document
                self.open_attempts = 0

            @override
            async def notify(self, method: str, params: Any) -> None:
                if method == "textDocument/didOpen":
                    self.open_attempts += 1
                    await self._manager.on_document_closed(self._document)
                    return
                self.sent.append((method, params))

        mgr = LspManager(workspace_root=lambda: tmp_path)
        mgr.register_server(PY_CONFIG)
        doc = make_python_doc(str(tmp_path))
        assert doc.path is not None
        uri = protocol.path_to_uri(doc.path)
        fakes: list[ClosingNotifyClient] = []

        def factory(config: ServerConfig, root: Path) -> FakeClient:
            fake = ClosingNotifyClient(config, root, mgr, doc)
            fakes.append(fake)
            return fake

        mgr.set_client_factory(cast(Any, factory))
        await mgr.on_document_shown(doc)

        assert fakes[0].open_attempts == 1
        assert uri not in cast(Any, mgr)._open
        assert cast(Any, mgr)._opening == set()
        assert mgr.is_open(doc) is False
        await mgr.shutdown_all()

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
