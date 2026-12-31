"""Document-sync semantics of the LSP manager: sync-kind / capability
negotiation, incremental didChange (sync kind 2), the path gate / URI
retarget / single-didOpen rules and the retarget-equivalence guards.

Split from ``tests/test_lsp.py`` (audit IL3XKW m7).  Shared fakes and
the ``session`` fixture live in ``lsp_harness``.
"""

# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, cast, override

import pytest

from yate.editor_core.document import Document
from yate.editor_lsp import ServerState
from yate.editor_lsp.manager import LspManager
from yate.editor_lsp import protocol
from yate.editor_lsp.client import (
    LspClient,
    LspError,
    ServerConfig,
)
# Test-module import (tests/ is not a package): the server simulator whose
# apply semantics the manager-level differential guard reuses.
from tests.lsp.test_lsp_diff import apply_changes
from tests.lsp_harness import (
    PY_CONFIG,
    FakeClient,
    FakeReader,
    ManagerSession,
    make_python_doc,
    session,
)

#: ``session`` is consumed through pytest's parameter injection, never by
#: name; the re-export marker keeps the harness import intentional for
#: pyright strict (reportUnusedImport) instead of dead code.
__all__ = ["session"]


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
