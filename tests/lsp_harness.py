"""Shared fakes and fixtures for the LSP test suite.

Split from ``tests/test_lsp.py`` (audit IL3XKW m7): the loopback fake
server construction helpers (``FakeReader`` / ``FakeProc`` /
``ServerHarness``), the manager stand-ins (``FakeClient`` /
``ManagerSession`` / the ``session`` fixture) and the cross-domain
constants (``PY_CONFIG`` / ``make_python_doc``) used by
``test_lsp_framing`` / ``test_lsp_manager_lifecycle`` /
``test_lsp_document_sync``.  Deliberately not named ``test_*`` so pytest
never collects it as a test module.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast, override

import pytest

from yate.editor_core.document import Document
from yate.editor_lsp import ServerState
from yate.editor_lsp.manager import LspManager
from yate.editor_lsp import protocol
from yate.editor_lsp.client import LspClient, ServerConfig


PY_CONFIG: ServerConfig = ServerConfig(
    name="python",
    command="fake-pylsp",
    args=["--stdio"],
    filetypes=["py"],
    language_ids={"py": "python"},
)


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
