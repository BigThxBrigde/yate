"""Tests for the request-orchestration module split out of the LSP manager.

Covers :mod:`yate.editor_lsp.requests` (arch-audit plan-i, IL3XKW M4): the
L0 purity of the new module, the behavior-pinned hover/completion payload
paths and the manager delegation seams.  Shared fakes follow the
``_FakeClient`` / ``_Harness`` pattern of ``tests/lsp/test_lsp_hover.py``.
"""

# pyright: reportPrivateUsage=false

from __future__ import annotations

import ast
import asyncio
import inspect
from pathlib import Path
from typing import Any, cast

from yate.editor_core.document import Document
from yate.editor_lsp import requests
from yate.editor_lsp.client import LspClient, ServerConfig, ServerState
from yate.editor_lsp.document_sync import OpenDocState
from yate.editor_lsp.manager import LspManager
from yate.editor_lsp.parsing import _unwrap_completion

YATE = Path(__file__).resolve().parent.parent.parent / "yate"

PY_CONFIG: ServerConfig = ServerConfig(
    name="python",
    command="fake-pylsp",
    args=["--stdio"],
    filetypes=["py"],
    language_ids={"py": "python"},
)

#: Pre-migration baseline (recorded from the original manager body on the
#: same fixture): a MarkedString array flattens to a fenced block plus the
#: trailing plain string.
HOVER_MARKED_STRING_BASELINE = (
    "```python\ndef greet(name: str) -> str\n```\n\nSay hello."
)


class _FakeClient:
    """Stand-in for LspClient: records start_request / settle_request."""

    def __init__(
        self,
        config: ServerConfig,
        root: Path,
        *,
        result: Any = None,
        capabilities: dict[str, object] | None = None,
    ) -> None:
        self.config = config
        self.root = root
        self.state: ServerState = ServerState.READY
        self.error = ""
        self.server_capabilities: dict[str, object] = capabilities or {}
        self.calls: list[tuple[str, Any]] = []
        self.settled: list[int] = []
        self._result = result

    async def start_request(
        self, method: str, params: dict[str, Any] | None
    ) -> tuple[int, asyncio.Future[Any]]:
        """Record the call and hand back an already-resolved future."""
        self.calls.append((method, params))
        future: asyncio.Future[Any] = (
            asyncio.get_running_loop().create_future()
        )
        future.set_result(self._result)
        return 1, future

    def settle_request(self, request_id: int) -> None:
        """Record the cleanup call."""
        self.settled.append(request_id)


def _make_doc(tmp_path: Path, text: str = "x = 1\n") -> Document:
    """Write *text* to a Python file under *tmp_path* and open it."""
    path = tmp_path / "mod.py"
    path.write_text(text, encoding="utf-8")
    return Document.open(path)


class _Harness:
    """A manager with one registered server and an injected fake client."""

    def __init__(
        self,
        tmp_path: Path,
        text: str = "x = 1\n",
        *,
        result: Any = None,
        capabilities: dict[str, object] | None = None,
    ) -> None:
        self.mgr = LspManager()
        self.mgr.register_server(PY_CONFIG)
        self.doc = _make_doc(tmp_path, text)
        cfg = self.mgr.config_for("py")
        assert cfg is not None
        root = self.mgr.root_for(cfg, self.doc)
        self.client = _FakeClient(cfg, root, result=result, capabilities=capabilities)
        self.mgr._clients[(cfg.name, str(root))] = cast(Any, self.client)
        self.mgr._open[self.mgr._uri(self.doc)] = OpenDocState(
            uri=self.mgr._uri(self.doc),
            config_name=cfg.name,
            client_key=(cfg.name, str(root)),
            language_id="python",
            version=1,
            last_synced_lines=tuple(self.doc.buffer.lines),
            last_synced_version=1,
            doc=self.doc,
        )


# --------------------------------------------------------------- L0 purity


def test_requests_module_stays_l0_pure() -> None:
    """The split module imports nothing upward and takes a client first."""
    tree = ast.parse(
        (YATE / "editor_lsp" / "requests.py").read_text(encoding="utf-8")
    )
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            imports.add(node.module)
        elif isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
    offenders = [
        name
        for name in imports
        if name == "textual"
        or name.startswith("textual.")
        or name.startswith("yate.editor_components")
        or name == "yate.editor"
        or name.startswith("yate.editor.")
        or name == "yate.app"
    ]
    assert offenders == [], sorted(imports)
    public = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and not node.name.startswith("_")
    ]
    assert public, "requests.py must expose the migrated orchestration"
    for fn in public:
        first = fn.args.posonlyargs + fn.args.args
        assert first, fn.name
        assert first[0].arg == "client", fn.name


# -------------------------------------------------------------------- hover


def test_request_hover_maps_null_result_to_empty_string(tmp_path: Path) -> None:
    """A ``{"result": None}``-shaped hover payload degrades to "" (no raise)."""
    h = _Harness(tmp_path, result=None)

    async def scenario() -> None:
        text = await requests.request_hover(
            cast(LspClient, h.client), h.doc, h.mgr._uri(h.doc), 0, 0, 2.0
        )
        assert text == ""
        assert h.client.settled == [1]

    asyncio.run(scenario())


def test_request_hover_flattens_marked_string(tmp_path: Path) -> None:
    """The MarkedString-array payload matches the pre-migration baseline."""
    payload = {
        "contents": [
            {"language": "python", "value": "def greet(name: str) -> str"},
            "Say hello.",
        ],
    }
    h = _Harness(tmp_path, result=payload)

    async def scenario() -> None:
        text = await requests.request_hover(
            cast(LspClient, h.client), h.doc, h.mgr._uri(h.doc), 0, 0, 2.0
        )
        assert text == HOVER_MARKED_STRING_BASELINE

    asyncio.run(scenario())


# --------------------------------------------------------------- completion


def test_request_completion_unwraps_insert_text_edits(tmp_path: Path) -> None:
    """A ``textEdit`` item inserts ``newText`` (multi-line signature shape).

    Behavior-pinned from the any-elimination M1 product: the textEdit dict
    wins over the label for the insert text.
    """
    payload = [{
        "label": "greet",
        "textEdit": {
            "newText": "greet(name)",
            "range": {
                "start": {"line": 0, "character": 0},
                "end": {"line": 0, "character": 5},
            },
        },
    }]
    h = _Harness(tmp_path, text="gre\n", result=payload)

    async def scenario() -> None:
        completions = await requests.request_completion(
            cast(LspClient, h.client), h.doc, h.mgr._uri(h.doc), 0, 3, 0,
            1, None, _unwrap_completion,
        )
        assert len(completions) == 1
        assert completions[0].label == "greet"
        assert completions[0].insert_text == "greet(name)"

    asyncio.run(scenario())


# ------------------------------------------------------ manager delegation


def test_manager_delegates_keep_public_api(tmp_path: Path) -> None:
    """The five migrated public methods keep their names and signatures,
    and the delegation path returns exactly what the module functions do."""
    expected: dict[str, list[str]] = {
        "request_completion": [
            "self", "doc", "row", "col", "prefix_start_col",
            "trigger_kind", "trigger_character",
        ],
        "request_hover": ["self", "doc", "row", "col"],
        "request_document_symbols": ["self", "doc"],
        "request_rename": ["self", "doc", "row", "col", "new_name"],
        "request_code_actions": ["self", "doc", "row", "col", "diagnostics"],
    }
    for name, params in expected.items():
        method = getattr(LspManager, name)
        sig = inspect.signature(method)
        assert list(sig.parameters) == params, name
        if name == "request_completion":
            assert sig.parameters["prefix_start_col"].kind is inspect.Parameter.KEYWORD_ONLY
            assert sig.parameters["trigger_kind"].default == 1
            assert sig.parameters["trigger_character"].default is None

    payload = {
        "contents": [
            {"language": "python", "value": "def greet(name: str) -> str"},
            "Say hello.",
        ],
    }
    h = _Harness(tmp_path, result=payload)

    async def scenario() -> None:
        via_manager = await h.mgr.request_hover(h.doc, 0, 0)
        via_module = await requests.request_hover(
            cast(LspClient, h.client), h.doc, h.mgr._uri(h.doc), 0, 0, 2.0
        )
        assert via_manager == via_module == HOVER_MARKED_STRING_BASELINE

    asyncio.run(scenario())


def test_manager_no_ready_client_short_circuits(tmp_path: Path) -> None:
    """The "no client" early exit stays a manager gate: no RPC is sent."""
    built: list[_FakeClient] = []

    def factory(config: ServerConfig, root: Path) -> _FakeClient:
        fake = _FakeClient(config, root)
        built.append(fake)
        return fake

    mgr = LspManager(client_factory=cast(Any, factory))
    doc = _make_doc(tmp_path)

    async def scenario() -> None:
        # No server registered: ensure_client resolves None and the
        # delegation must not touch the wire at all.
        assert await mgr.request_completion(doc, 0, 1, prefix_start_col=0) == []
        assert built == []
        assert await mgr.request_hover(doc, 0, 0) == ""
        assert built == []

    asyncio.run(scenario())
