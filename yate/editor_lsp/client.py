"""A single language server process speaking JSON-RPC over stdio.

The client is intentionally small and UI independent.  It owns:

* the server subprocess (created lazily by :meth:`LspClient.start`);
* the ``initialize`` / ``initialized`` handshake;
* correlation of request ids with futures;
* a single reader task dispatching responses, server requests and
  notifications (``textDocument/publishDiagnostics`` ...);
* a best-effort ``shutdown`` / ``exit`` / terminate teardown.

Document synchronization, completion parsing and diagnostics storage live in
:mod:`yate.editor_lsp.manager`.  The transport factory can be replaced, which
lets the test suite drive the client over in-memory streams instead of
spawning a real language server.
"""

from __future__ import annotations

import asyncio
import copy
import enum
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from yate.logs import tracing

from yate.editor_lsp import protocol

#: Trace logger ("yate.editor_lsp.client"); silent unless yate_trace is on.
log = tracing.get_logger(__name__)

#: Type of the async transport factory: ``connect()`` opens the transport and
#: hands back ``(reader, writer, process)``; injectable so tests can drive a
#: client without a real server.
type ConnectFn = Callable[
    [],
    Awaitable[
        tuple[
            asyncio.StreamReader | None,
            asyncio.StreamWriter | None,
            asyncio.subprocess.Process,
        ]
    ],
]

#: ``on_notification(method, params)`` -- one server-initiated notification.
type NotificationFn = Callable[[str, dict[str, object]], None]

#: LSP error codes we care about.
ERR_METHOD_NOT_FOUND: int = -32601

#: Markup kinds the client accepts for hover/completion documentation,
#: in order of preference; shared by both capability declarations.
DOCUMENTATION_FORMATS: tuple[str, ...] = ("markdown", "plaintext")

#: Sync kind for full-document ``textDocument/didChange`` syncs (LSP TextDocumentSyncKind).
SYNC_FULL: int = 1

#: Sync kind for incremental (range-based) ``textDocument/didChange`` syncs.
SYNC_INCREMENTAL: int = 2

DEFAULT_ROOT_MARKERS: tuple[str, ...] = (
    ".git",
    "pyproject.toml",
    "setup.py",
    "package.json",
    "Cargo.toml",
    "go.mod",
)


class ServerState(str, enum.Enum):
    """Lifecycle of one language server connection.

    Only ``READY`` accepts requests; ``FAILED`` carries the reason in
    :attr:`LspClient.error`.
    """

    CONFIGURED = "configured"
    STARTING = "starting"
    READY = "ready"
    FAILED = "failed"
    STOPPED = "stopped"


class LspError(RuntimeError):
    """Base class for client side LSP failures."""


class LspResponseError(LspError):
    """The server answered a request with a JSON-RPC ``error`` object."""

    def __init__(self, code: int, message: str, data: object = None) -> None:
        super().__init__(f"LSP error {code}: {message}")
        self.code = code
        self.message = message
        self.data = data


class LspConnectionError(LspError):
    """The transport broke (EOF, crash, timeout) before an answer arrived."""


@dataclass
class ServerConfig:
    """Everything needed to spawn and identify one language server.

    ``filetypes`` lists editor file types (file suffix without the dot) the
    server handles, e.g. ``["py"]``.  ``language_ids`` maps a file type to
    the LSP ``languageId`` when they differ; identity is used by default.
    """

    name: str
    command: str
    args: list[str] = field(default_factory=list[str])
    filetypes: list[str] = field(default_factory=list[str])
    language_ids: dict[str, str] = field(default_factory=dict[str, str])
    initialization_options: protocol.JsonObject | None = None
    settings: protocol.JsonObject | None = None
    env: dict[str, str] | None = None
    root_markers: list[str] = field(default_factory=lambda: list(DEFAULT_ROOT_MARKERS))

    def language_id(self, filetype: str) -> str:
        """The LSP ``languageId`` for a file type (identity unless remapped)."""
        return self.language_ids.get(filetype, filetype)

    def handles(self, filetype: str) -> bool:
        """Whether this server is registered for *filetype*."""
        return filetype in self.filetypes


@dataclass
class Completion:
    """One normalized completion item offered in the popup.

    ``range_*`` positions are half-open character positions in the buffer;
    when absent the caller replaces the identifier prefix under the cursor.
    """

    label: str
    insert_text: str
    detail: str = ""
    kind: int = 0
    sort_text: str = ""
    range_start_row: int | None = None
    range_start_col: int | None = None
    range_end_row: int | None = None
    range_end_col: int | None = None

    def has_range(self) -> bool:
        """True when the server supplied a full replacement range."""
        return (
            self.range_start_row is not None
            and self.range_start_col is not None
            and self.range_end_row is not None
            and self.range_end_col is not None
        )


@dataclass
class Diagnostic:
    """A normalized textDocument/publishDiagnostics entry."""

    start_row: int
    start_col: int
    end_row: int
    end_col: int
    severity: int
    message: str
    source: str = ""

    @property
    def is_error(self) -> bool:
        """Whether the severity is ``ERROR``."""
        return self.severity == DiagnosticSeverity.ERROR

    @property
    def is_warning(self) -> bool:
        """Whether the severity is ``WARNING``."""
        return self.severity == DiagnosticSeverity.WARNING


class DiagnosticSeverity(enum.IntEnum):
    """Severity of a :class:`Diagnostic`, using the LSP wire codes.

    Values 1-4 mirror the ``textDocument/publishDiagnostics``
    specification (error, warning, information, hint).
    """

    ERROR = 1
    WARNING = 2
    INFORMATION = 3
    HINT = 4


class LspClient:
    """One stdio language server connection."""

    def __init__(
        self,
        config: ServerConfig,
        root_path: Path,
        *,
        on_notification: NotificationFn | None = None,
        connect: ConnectFn | None = None,
        init_timeout: float = 20.0,
    ) -> None:
        self.config = config
        self.root_path = Path(root_path)
        self._on_notification = on_notification
        self._connect_override = connect
        self._init_timeout = init_timeout

        self.state: ServerState = ServerState.CONFIGURED
        self._stopping = False
        self.error: str = ""
        self.server_capabilities: dict[str, object] = {}
        self.trigger_characters: tuple[str, ...] = ()

        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._proc: asyncio.subprocess.Process | None = None
        self._read_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._bg_tasks: set[asyncio.Task[None]] = set()
        self._write_lock = asyncio.Lock()
        self._next_id = 1
        self._pending: dict[int, asyncio.Future[object]] = {}
        # Settled once _connect() returns (or raises) so stop() can wait for
        # an in-flight spawn to finish tearing its subprocess down.
        self._connecting: asyncio.Future[None] | None = None

    # ------------------------------------------------------------- lifecycle

    async def start(self) -> None:
        """Spawn the server and complete the initialize handshake."""
        if self.state is ServerState.READY:
            return
        self.state = ServerState.STARTING
        loop = asyncio.get_running_loop()
        connecting = loop.create_future()
        self._connecting = connecting
        try:
            try:
                self._reader, self._writer, self._proc = await self._connect()
            finally:
                if not connecting.done():
                    connecting.set_result(None)
                if self._connecting is connecting:
                    self._connecting = None
            self._read_task = asyncio.create_task(self._read_loop())
            result: object = await asyncio.wait_for(
                self.request("initialize", self._initialize_params()),
                timeout=self._init_timeout,
            )
            caps_raw = (
                cast(dict[str, object], result).get("capabilities")
                if isinstance(result, dict) else None
            )
            if isinstance(caps_raw, dict):
                caps = cast(dict[str, object], caps_raw)
                self.server_capabilities = caps
                provider_raw = caps.get("completionProvider")
                if isinstance(provider_raw, dict):
                    provider = cast(dict[str, object], provider_raw)
                    chars_raw = provider.get("triggerCharacters")
                    if isinstance(chars_raw, list):
                        chars = cast(list[object], chars_raw)
                        self.trigger_characters = tuple(
                            c for c in chars if isinstance(c, str)
                        )
            await self.notify("initialized", {})
            if self.config.settings is not None:
                # Best effort: servers without pull configuration ignore it.
                await self.notify(
                    "workspace/didChangeConfiguration",
                    {"settings": self.config.settings},
                )
            self.state = ServerState.READY
        except (OSError, TimeoutError, LspError) as exc:
            # Shutdown may have torn the client down while the initialize
            # handshake was still in flight; don't resurrect a STOPPED client
            # as FAILED.
            if not self._stopping:
                self.state = ServerState.FAILED
                self.error = f"{type(exc).__name__}: {exc}"
            await self._cleanup()
            raise

    async def _connect(
        self,
    ) -> tuple[
        asyncio.StreamReader | None,
        asyncio.StreamWriter | None,
        asyncio.subprocess.Process,
    ]:
        if self._connect_override is not None:
            reader, writer, proc = await self._connect_override()
        else:
            env: dict[str, str] | None = None
            if self.config.env is not None:
                env = dict(os.environ)
                env.update(self.config.env)
            proc = await asyncio.create_subprocess_exec(
                self.config.command,
                *self.config.args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(self.root_path),
                env=env,
            )
            self._start_stderr_drain(getattr(proc, "stderr", None))
            reader, writer = proc.stdout, proc.stdin
        if self._stopping:
            # stop()/shutdown_all() ran while the spawn was still in flight:
            # state is already STOPPED and _cleanup saw _proc is None, so
            # without this the child would linger (owning its cwd, which
            # breaks TemporaryDirectory cleanup on Windows) until its
            # natural exit.  Kill it here; start() then aborts with LspError.
            if getattr(proc, "returncode", 0) is None:
                if hasattr(proc, "terminate"):
                    proc.terminate()
                if hasattr(proc, "wait"):
                    try:
                        await asyncio.wait_for(proc.wait(), timeout=3.0)
                    except (TimeoutError, OSError):
                        pass
            if writer is not None:
                try:
                    writer.close()
                except OSError:
                    pass
            raise LspError("client stopped while connecting")
        return reader, writer, proc

    async def stop(self) -> None:
        """Shutdown the server politely, then force kill if it lingers."""
        if self.state is ServerState.STOPPED:
            return
        polite = self.state is ServerState.READY
        self._stopping = True
        self.state = ServerState.STOPPED
        # If start() is still mid-connect, let _connect() run its stopping
        # branch (which terminates the spawned process) before we clean up.
        # Without this, stop() can return while self._proc is still None and
        # the caller observes an unterminated process.
        connecting = self._connecting
        if connecting is not None and not connecting.done():
            try:
                await asyncio.wait_for(connecting, timeout=5.0)
            except TimeoutError:
                pass
        if polite and self._writer is not None:
            try:
                await asyncio.wait_for(
                    self.request("shutdown", None), timeout=3.0
                )
                await self.notify("exit", None)
            except (LspError, TimeoutError, ConnectionError):
                pass
        await self._cleanup()

    async def _cleanup(self) -> None:
        # Cancel background writers first so none touches a closing writer.
        bg_tasks = [t for t in self._bg_tasks if not t.done()]
        for task in bg_tasks:
            task.cancel()
        if bg_tasks:
            await asyncio.gather(*bg_tasks, return_exceptions=True)
        self._bg_tasks.difference_update(bg_tasks)
        if self._read_task is not None:
            read_task, self._read_task = self._read_task, None
            read_task.cancel()
            await asyncio.gather(read_task, return_exceptions=True)
        if self._stderr_task is not None:
            stderr_task, self._stderr_task = self._stderr_task, None
            stderr_task.cancel()
            await asyncio.gather(stderr_task, return_exceptions=True)
        for future in self._pending.values():
            if not future.done():
                future.set_exception(LspConnectionError("connection closed"))
        self._pending.clear()
        proc = self._proc
        self._proc = None
        if proc is not None and hasattr(proc, "returncode"):
            if proc.returncode is None and hasattr(proc, "terminate"):
                proc.terminate()
            # Wait for the subprocess transport to finish closing; dropping a
            # live transport at loop teardown prints "Exception ignored in
            # BaseSubprocessTransport.__del__" / ResourceWarning on exit.
            if proc.returncode is None and hasattr(proc, "wait"):
                try:
                    await asyncio.wait_for(proc.wait(), timeout=3.0)
                except (TimeoutError, OSError):
                    pass
        writer = self._writer
        self._writer = None
        if writer is not None:
            try:
                writer.close()
                if hasattr(writer, "wait_closed"):
                    await writer.wait_closed()
            except (OSError, ConnectionError):
                pass
        self._reader = None

    def _start_stderr_drain(self, stream: asyncio.StreamReader | None) -> None:
        """Forward a server's stderr into the trace log instead of dropping it.

        The drain runs as a tracked background task so the pipe can never fill
        up and stall the server; teardown cancels it in :meth:`_cleanup`.
        """
        if stream is None or not hasattr(stream, "readline"):
            return

        async def drain() -> None:
            try:
                while True:
                    raw = await stream.readline()
                    if not raw:
                        return
                    # StreamReader.readline() yields bytes; a real or fake
                    # stream can only hand back a byte buffer here.
                    text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                    if text:
                        log.warning("lsp server stderr (%s): %s", self.config.name, text)
            except asyncio.CancelledError:
                raise
            except (OSError, ConnectionError, ValueError) as exc:
                log.debug("lsp stderr drain ended (%s): %s", self.config.name, exc)

        self._stderr_task = asyncio.create_task(drain())

    def _spawn_bg(self, coro: Awaitable[None]) -> None:
        """Track a fire-and-forget task so teardown can cancel it."""
        task = asyncio.ensure_future(coro)
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)

    # ------------------------------------------------------------ rpc layer

    async def request(
        self, method: str, params: dict[str, object] | None
    ) -> object:
        """Send a request and await its raw ``result`` (raises on error)."""
        request_id, future = await self.start_request(method, params)
        try:
            return await future
        finally:
            self._pending.pop(request_id, None)

    def settle_request(self, request_id: int) -> None:
        """Drop the pending future of a settled request.

        Mirrors the cleanup inside :meth:`request` for callers that await
        ``start_request`` futures themselves: without this the future and
        its raw response payload stay referenced until teardown.
        """
        self._pending.pop(request_id, None)

    async def start_request(
        self, method: str, params: dict[str, object] | None
    ) -> tuple[int, asyncio.Future[object]]:
        """Send a request without awaiting it.

        Returns the JSON-RPC id and the future that resolves with the raw
        result.  Callers (the completion manager) use the id for
        ``$/cancelRequest`` when a newer request supersedes this one.

        Raises :class:`LspConnectionError` immediately when the client is
        ``FAILED`` (its read loop died) or has no transport, so callers
        never hang on a future nobody will ever settle.
        """
        if self.state is ServerState.FAILED or (
            self._writer is None and self.state is not ServerState.STARTING
        ):
            raise LspConnectionError(f"client is {self.state.value}")
        request_id = self._next_id
        self._next_id += 1
        loop = asyncio.get_running_loop()
        future: asyncio.Future[object] = loop.create_future()
        self._pending[request_id] = future
        await self._write_raw(protocol.build_request(request_id, method, params))
        log.debug("lsp request -> %s (id=%d, server=%s)", method, request_id, self.config.name)
        return request_id, future

    async def notify(
        self, method: str, params: dict[str, object] | None
    ) -> None:
        """Send a notification (no response expected); raises when unconnected."""
        if self._writer is None:
            raise LspConnectionError(f"client is {self.state.value}")
        if method != "textDocument/didChange":  # per-keystroke: not logged
            log.debug("lsp notify -> %s (server=%s)", method, self.config.name)
        await self._write_raw(protocol.build_notification(method, params))

    async def send_cancel(self, request_id: int) -> None:
        """Best-effort ``$/cancelRequest`` for a previous completion."""
        if self._writer is not None:
            await self._write_raw(
                protocol.build_notification(
                    "$/cancelRequest", {"id": request_id}
                )
            )

    async def _write_raw(self, payload: dict[str, object]) -> None:
        writer = self._writer
        if writer is None:
            raise LspConnectionError("no transport")
        data = protocol.encode_message(payload)
        async with self._write_lock:
            writer.write(data)
            if hasattr(writer, "drain"):
                await writer.drain()

    # ------------------------------------------------------------- read loop

    def _fail_pending(self, exc: Exception) -> None:
        """Fail every in-flight request future: the connection is dead.

        Records the error string and settles all pending futures with a
        :class:`LspConnectionError`.  When :meth:`stop` already owns the
        client (state ``STOPPED``) its ``_cleanup`` has settled the futures
        itself and the state must not be touched.
        """
        if self.state is ServerState.STOPPED:
            return
        self.error = f"{type(exc).__name__}: {exc}"
        for future in self._pending.values():
            if not future.done():
                future.set_exception(LspConnectionError(str(exc)))
        self._pending.clear()

    async def _read_loop(self) -> None:
        try:
            reader = self._reader
            if reader is None:
                raise LspConnectionError("no transport to read from")
            while True:
                message = await protocol.read_message(reader)
                if message is None:
                    raise LspConnectionError("server closed stdout")
                self._dispatch(message)
        except asyncio.CancelledError:
            raise
        except (LspError, ConnectionError, EOFError) as exc:
            self._fail_pending(exc)
        except Exception as exc:  # noqa: BLE001 - transport-level backstop:
            # any unexpected framing/dispatch crash must turn into a
            # connection failure, never strand requests on dead futures.
            log.exception("LSP read loop crashed (%s)", self.config.name)
            self._fail_pending(exc)
        finally:
            # The read loop dying makes the client unusable no matter which
            # path exited; only an orderly stop() keeps its STOPPED state.
            if self.state is not ServerState.STOPPED:
                self.state = ServerState.FAILED

    def _dispatch(self, message: dict[str, object]) -> None:
        if "id" in message and "method" in message:
            # server -> client request
            log.debug(
                "lsp server request <- %s (server=%s)",
                message["method"], self.config.name,
            )
            self._handle_server_request(message)
        elif "method" in message:
            method = cast(str, message["method"])
            if method != "textDocument/publishDiagnostics":  # summarized by manager
                log.debug("lsp notify <- %s (server=%s)", method, self.config.name)
            params_raw = message.get("params")
            if isinstance(params_raw, dict) and self._on_notification is not None:
                self._on_notification(method, cast(dict[str, object], params_raw))
        elif "id" in message:
            future = self._pending.get(cast(int, message["id"]))
            if future is None or future.done():
                return
            if "error" in message:
                err_raw = message["error"]
                if isinstance(err_raw, dict):
                    err = cast(dict[str, object], err_raw)
                    log.warning(
                        "lsp error <- id=%d code=%d (server=%s): %s",
                        message["id"], err.get("code", 0), self.config.name,
                        err.get("message", ""),
                    )
                    future.set_exception(
                        LspResponseError(
                            int(cast("int | str", err.get("code", 0))),
                            str(err.get("message", "")),
                            err.get("data"),
                        )
                    )
                else:  # pragma: no cover - defensive
                    future.set_exception(LspResponseError(-32603, str(err_raw)))
            else:
                log.debug(
                    "lsp response <- id=%d (server=%s)", message["id"], self.config.name
                )
                # Results are intentionally NOT coerced: completion may be a
                # bare JSON array, initialize a dict, shutdown null -- callers
                # validate the shape they expect.
                future.set_result(message.get("result"))

    def _handle_server_request(self, message: dict[str, object]) -> None:
        request_id = cast(int, message["id"])
        method = str(message["method"])
        result: object = None
        ok = True
        if method == "workspace/configuration":
            # LSP requires one response entry per requested item; a server
            # asking for several sections must not read a short array.
            params = message.get("params")
            items = (
                cast(dict[str, object], params).get("items")
                if isinstance(params, dict)
                else None
            )
            settings = cast(dict[str, object], self.config.settings or {})
            # Deep copy: a shallow ``dict(settings)`` shares nested tables
            # (env / python.analysis.*) across the per-item responses, so a
            # server mutating one entry would corrupt the others (review M6).
            result = (
                [copy.deepcopy(settings) for _ in cast(list[object], items)]
                if isinstance(items, list) and items
                else [settings]
            )
        elif method in (
            "window/workDoneProgress/create",
            "client/registerCapability",
        ):
            result = None
        else:
            ok = False
        self._spawn_bg(
            self._write_raw(
                protocol.build_response(request_id, result)
                if ok
                else protocol.build_error(
                    request_id, ERR_METHOD_NOT_FOUND, f"unsupported request: {method}"
                )
            )
        )

    # ------------------------------------------------------------- payloads

    @property
    def sync_kind(self) -> int:
        """Negotiated ``textDocument/didChange`` sync kind for this server.

        Parsed from ``serverCapabilities.textDocumentSync``: an int is taken
        as-is, a dict contributes its ``change`` field, and anything missing
        or invalid falls back to :data:`SYNC_FULL`.  See
        :func:`_parse_sync_kind` for the accepted shapes.
        """
        return _parse_sync_kind(self.server_capabilities)

    def _initialize_params(self) -> dict[str, object]:
        return {
            "processId": os.getpid(),
            "clientInfo": {"name": "yate", "version": _yate_version()},
            "locale": "en",
            "rootPath": str(self.root_path),
            "rootUri": protocol.path_to_uri(self.root_path),
            "capabilities": {
                # Top-level incremental sync declaration; the legacy
                # textDocument.synchronization block below is kept alongside
                # it for older servers (both coexisting is harmless).
                "textDocumentSync": {
                    "openClose": True,
                    "change": 2,
                    "save": True,
                },
                "textDocument": {
                    "synchronization": {
                        "didSave": True,
                        "dynamicRegistration": False,
                    },
                    "completion": {
                        "dynamicRegistration": False,
                        "completionItem": {
                            "snippetSupport": False,
                            "documentationFormat": list(DOCUMENTATION_FORMATS),
                            "resolveSupport": {"properties": []},
                        },
                        "contextSupport": False,
                    },
                    # hoverProvider is a server capability; the client
                    # declares only its hover preferences here.
                    "hover": {
                        "dynamicRegistration": False,
                        "contentFormat": list(DOCUMENTATION_FORMATS),
                    },
                    "publishDiagnostics": {
                        "relatedInformation": False,
                        "versionSupport": True,
                    },
                },
                "workspace": {
                    "configuration": True,
                    "workspaceFolders": True,
                },
                "window": {"workDoneProgress": True},
            },
            "initializationOptions": self.config.initialization_options,
        }


def _parse_sync_kind(caps: dict[str, object]) -> int:
    """Extract the didChange sync kind from server capabilities and return it.

    ``textDocumentSync`` may be an int (legacy shape, taken directly), a dict
    (its ``change`` field is used), or absent.  Only the values 1 (Full) and
    2 (Incremental) are accepted; anything else -- including a missing or
    non-dict/non-int declaration -- falls back to :data:`SYNC_FULL`.
    """
    raw = caps.get("textDocumentSync")
    if isinstance(raw, bool):
        return SYNC_FULL
    if isinstance(raw, int):
        return raw if raw in (SYNC_FULL, SYNC_INCREMENTAL) else SYNC_FULL
    if isinstance(raw, dict):
        change = cast(dict[str, object], raw).get("change")
        if isinstance(change, int) and not isinstance(change, bool):
            return change if change in (SYNC_FULL, SYNC_INCREMENTAL) else SYNC_FULL
    return SYNC_FULL


def _yate_version() -> str:
    try:
        from yate import __version__

        return __version__
    except Exception:  # pragma: no cover - defensive  # noqa: BLE001 - version probe is optional
        return "0.0.0"
