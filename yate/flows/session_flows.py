"""Session persistence flows: default-slot save/restore, named sessions, MRU.

Constructed by the editor (architecture-boundaries section 3.8); the snapshot
model and codec live in :mod:`yate.session_snapshot` (L1) and the writable
bytes go through :mod:`yate.services.data_store` (L0) -- nothing here holds an
App handle and no upward import exists.

The default slot is saved on the editor's unmount path and restored on its
mount path, both guarded by ``config.session_persist``.  Named slots
(``:mksession`` / ``:loadsession``) share the same capture/restore pipeline
and stay available when the master switch is off.  The most-recently-used
list rides the ``DOCUMENT_ACTIVATED`` event and is persisted alongside the
default slot; restoring a session deliberately never re-records paths, so
the persisted MRU order survives a restart (D2).
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple, cast

from yate.config import YateConfig
from yate.editor_core.document import Document
from yate.flows import MessageFn
from yate.logs import tracing
from yate.services.data_store import names, read_text, remove, write_text
from yate.services.events import DocumentActivated, EventHub
from yate.services.workspace import Workspace
from yate.session import EditorSession, Leaf
from yate.session_snapshot import (
    SNAPSHOT_VERSION,
    LeafSpec,
    NodeSpec,
    SessionSnapshot,
    SplitSpec,
    decode_snapshot,
    encode_snapshot,
    is_valid_session_name,
    relative_path,
    resolve_path,
)

log = tracing.get_logger(__name__)

#: Pane-tree snapshot verb: takes the caller-owned doc-index resolver and
#: returns ``(spec, active ordinal)``, or ``None`` when a leaf prunes the
#: save.  ``NodeSpec`` is the L1 :mod:`yate.session_snapshot` record, so the
#: signature leaks no widget type (arch-audit plan-h verb injection).
type PaneSnapshotFn = Callable[[Callable[[Document], int | None]], tuple[NodeSpec, int] | None]

#: Pane-tree restore verb: swaps the model tree onto the resolved documents;
#: ``False`` (a doc the resolver cannot supply) leaves the tree untouched.
type PaneRestoreFn = Callable[[NodeSpec, int, Callable[[int], Document | None]], bool]


@dataclass(frozen=True)
class PaneVerbs:
    """The five pane-tree capabilities the session flows drive (no L2 handle).

    Bundled as a frozen record because the plain five parameters would push
    the constructor past the M1 budget (guard
    ``test_flow_constructors_within_param_budget``); the editor factory
    injects ``PaneManager`` bound methods / lambdas (OverlayVerbs precedent,
    arch-audit plan-h).
    """

    active_leaf: Callable[[], Leaf]
    apply_doc: Callable[[Leaf], None]
    capture: Callable[[], None]
    snapshot: PaneSnapshotFn
    restore: PaneRestoreFn


class _PreparedRestore(NamedTuple):
    """Resolved snapshot pieces ready to swap into the live session.

    Produced by the read-only open pass (:meth:`SessionFlows._prepare_restore`);
    consumed by :meth:`SessionFlows._apply_restore` after any teardown.
    """

    opened: list[Document]
    remap: dict[int, int]
    tree: NodeSpec
    active_leaf: int
    active: int
    #: Snapshot's explorer sidebar state; ``None`` keeps the live flag.
    explorer_visible: bool | None


#: Name of the default (auto-save) session slot: ``sessions/default.json``.
DEFAULT_SLOT: str = "default"

#: Data-store directory holding the named session slots.
SESSIONS_DIR: str = "sessions"

#: Data-store document holding the persisted MRU list.
RECENT_DOC: str = "recent.json"

#: Empty-query recent rows cap: min(mru_size, RECENT_GROUP_CAP).
RECENT_GROUP_CAP: int = 10


def _slot(name: str) -> str:
    """Data-store relative name of session slot *name*."""
    return f"{SESSIONS_DIR}/{name}.json"


def _encode_recent(paths: tuple[Path, ...]) -> str:
    """Serialize the MRU list into its JSON document form."""
    payload: dict[str, object] = {
        "version": 1,
        "paths": [path.as_posix() for path in paths],
    }
    return json.dumps(payload)


def _decode_recent(text: str) -> list[Path] | None:
    """Parse a persisted MRU document; ``None`` when it is malformed.

    Every failure -- unreadable JSON, a wrong version, non-string entries --
    logs one ``recent document rejected`` warning and returns ``None``, so a
    damaged file degrades to "no MRU loaded" instead of blocking startup.
    """
    try:
        raw: object = json.loads(text)
        if not isinstance(raw, dict):
            raise ValueError("recent document must be a JSON object")
        payload = cast(dict[str, object], raw)
        version = payload["version"]
        if version != 1:
            raise ValueError(f"unsupported recent version: {version!r}")
        raw_paths = payload["paths"]
        if not isinstance(raw_paths, list):
            raise ValueError("recent paths must be a list of strings")
        entries = cast(list[object], raw_paths)
        if not all(isinstance(entry, str) for entry in entries):
            raise ValueError("recent paths must be a list of strings")
        return [Path(entry) for entry in cast(list[str], entries)]
    except (json.JSONDecodeError, KeyError, TypeError, ValueError, RecursionError) as exc:
        log.warning("recent document rejected: %s", exc)
        return None


def _prune_tree(spec: NodeSpec, remap: dict[int, int]) -> NodeSpec | None:
    """Reindex a tree spec onto the opened docs; ``None`` when it empties.

    Drops leaves whose snapshot doc index did not survive the open pass
    (AC3) and reindexes the survivors (the doc index and the per-leaf state
    keys alike); a split that loses every child prunes too.  This is the
    caller-side pruning :func:`yate.session_snapshot.restore_tree`'s
    contract requires before assembly.
    """
    if isinstance(spec, LeafSpec):
        if spec.doc not in remap:
            return None
        states = {
            remap[index]: state
            for index, state in spec.states.items()
            if index in remap
        }
        return LeafSpec(doc=remap[spec.doc], states=states)
    children: list[NodeSpec] = []
    sizes: list[float] = []
    for child, size in zip(spec.children, spec.sizes):
        pruned = _prune_tree(child, remap)
        if pruned is not None:
            children.append(pruned)
            sizes.append(size)
    if not children:
        return None
    return SplitSpec(axis=spec.axis, sizes=sizes, children=children)


class SessionFlows:
    """Owns session persistence: default slot, named slots and the MRU."""

    def __init__(
        self,
        config: YateConfig,
        session: EditorSession,
        workspace: Workspace,
        events: EventHub,
        open_for_restore: Callable[[Path], Document | None],
        pane_verbs: PaneVerbs,
        reconcile: Callable[[Leaf], Awaitable[None]],
        close_documents: Callable[[list[Document]], None],
        refresh_explorer: Callable[[], None],
        read_explorer_visible: Callable[[], bool],
        set_explorer_visible: Callable[[bool], None],
        message: MessageFn,
    ) -> None:
        self.config = config
        self.session = session
        self.workspace = workspace
        self._events = events
        self._open_for_restore = open_for_restore
        self._pane_verbs = pane_verbs
        self._reconcile = reconcile
        self._close_documents = close_documents
        self._refresh_explorer = refresh_explorer
        self._read_explorer_visible = read_explorer_visible
        self._set_explorer_visible = set_explorer_visible
        self._message = message
        #: Unsubscribe thunk of the DOCUMENT_ACTIVATED MRU hook (bound by
        #: the factory right after subscribing); ``None`` before that.
        self._unsubscribe: Callable[[], None] | None = None

    def bind_event_subscription(self, unsubscribe: Callable[[], None]) -> None:
        """Bind the MRU hook's unsubscribe thunk (unmount teardown seam)."""
        self._unsubscribe = unsubscribe

    def close(self) -> None:
        """Unsubscribe the MRU hook (editor unmount teardown chain).

        Idempotent: the hub's thunk tolerates a double unsubscribe and a
        second :meth:`close` finds ``None`` and returns.
        """
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None

    # ============================================================== MRU hook

    def record_document(self, payload: object) -> None:
        """``DOCUMENT_ACTIVATED`` hook: move the file to the MRU front.

        Pathless documents (welcome page, ``:enew``) and paths that no longer
        exist on disk are skipped, so the list only holds resolvable files.
        """
        if not isinstance(payload, DocumentActivated):
            return
        path = payload.doc.path
        if path is None or not path.exists():
            return
        self.session.recent.record(path, cap=self.config.mru_size)

    # ============================================================ default slot

    def save_default_session(self) -> None:
        """Save the default slot (editor unmount hook); never raises.

        ``config.session_persist`` gates the whole hook (AC5); a pathless
        welcome-page session (every leaf bound to a document without a path)
        prunes the write entirely -- there is nothing to restore that a
        fresh startup would not show anyway.
        """
        if not self.config.session_persist:
            return
        try:
            if self._write_default_slot():
                self.persist_recent()
        except Exception as exc:  # noqa: BLE001 - the exit path must not raise
            log.warning("default session save failed: %s", exc)

    def save_default_session_explicit(self) -> None:
        """``:mksession`` with no name: refresh the default slot.

        Unlike the unmount hook this is not gated by ``config.session_persist``
        (AC5 keeps explicit session commands working while the option is off);
        a pathless welcome-page session still refuses the write.
        """
        try:
            saved = self._write_default_slot()
        except Exception as exc:  # noqa: BLE001 - report, never fatal
            log.warning("default session save failed: %s", exc)
            saved = False
        if not saved:
            self._message("cannot save session: default", "warn")
            return
        self.persist_recent()
        self._message("session saved: default", "ok")

    def _write_default_slot(self) -> bool:
        """Capture the live session into the default slot; ``True`` written."""
        snapshot = self._capture_snapshot()
        if snapshot is None:
            return False
        write_text(_slot(DEFAULT_SLOT), encode_snapshot(snapshot))
        return True

    def restore_last_session(self) -> bool:
        """Restore the default slot (editor mount hook); sync on purpose.

        ``True`` means the pane tree was swapped and the editor must rebuild
        its widgets afterwards (the async ``on_mount`` drives the reconcile).
        Everything runs before the mounted-state UI work so restored chunked
        documents join the same background scan pass as the startup target.
        """
        if not self.config.session_persist:
            return False
        text = read_text(_slot(DEFAULT_SLOT))
        if text is None:
            return False
        snapshot = decode_snapshot(text)
        if snapshot is None:
            return False
        return self._restore_snapshot(snapshot)

    # ============================================================ named slots

    def save_named_session(self, name: str) -> None:
        """``:mksession``: capture the live session into a named slot."""
        if not is_valid_session_name(name):
            self._message(f"invalid session name: {name}", "warn")
            return
        snapshot = self._capture_snapshot()
        if snapshot is None:
            self._message(f"cannot save session: {name}", "warn")
            return
        try:
            write_text(_slot(name), encode_snapshot(snapshot))
        except Exception as exc:  # noqa: BLE001 - report, never fatal
            log.warning("session save failed: %s (%s)", name, exc)
            self._message(f"cannot save session: {name}", "warn")
            return
        self._message(f"session saved: {name}", "ok")

    async def load_named_session(self, name: str) -> None:
        """``:loadsession``: tear the live session down, then restore a slot.

        A missing, damaged or refused slot keeps the current session intact
        (issue 4.4): the teardown only runs once the snapshot decoded.  The
        restore ends with the same widget rebuild the startup path uses.
        A named load never hides the explorer: a slot captured from an
        explorer-hidden run must not collapse a sidebar the user opened in
        the live session (revealing one stays allowed).
        """
        if not is_valid_session_name(name):
            self._message(f"invalid session name: {name}", "warn")
            return
        text = read_text(_slot(name))
        snapshot = decode_snapshot(text) if text is not None else None
        if snapshot is None:
            self._message(f"cannot load session: {name}", "warn")
            return
        try:
            prepared = self._prepare_restore(snapshot)
        except Exception as exc:  # noqa: BLE001 - report, never fatal
            log.warning("session restore failed: %s", exc)
            prepared = None
        if prepared is None:
            # Nothing survived the open pass: keep the current session intact
            # (overview R6) instead of tearing it down first.
            self._message(f"cannot load session: {name}", "warn")
            return
        self._teardown_current_session(keep=prepared.opened)
        # Only a snapshot that says visible may touch the sidebar flag;
        # ``False``/``None`` degrade to "keep the live flag" (never hide).
        if prepared.explorer_visible is not True:
            prepared = prepared._replace(explorer_visible=None)
        if self._apply_restore(prepared):
            await self._reconcile(self._pane_verbs.active_leaf())
            self._pane_verbs.apply_doc(self._pane_verbs.active_leaf())
            self._message(f"session loaded: {name}", "ok")
        else:
            self._message(f"cannot load session: {name}", "warn")

    def list_sessions(self) -> list[str]:
        """Names of the stored session slots (``:listsession`` source)."""
        return [
            entry[:-5] for entry in names(SESSIONS_DIR) if entry.endswith(".json")
        ]

    def delete_session(self, name: str) -> bool:
        """``:delsession``: drop one named slot; ``False`` when refused.

        Silent on purpose: the ``:delsession`` command reports the refusal
        itself, so a flows-side warning would double the command's own
        message line (review round 2, N3).
        """
        if not is_valid_session_name(name):
            return False
        return remove(_slot(name))

    # ================================================================== MRU

    def persist_recent(self) -> None:
        """Write the MRU list (default-slot save tail; ``mru_size`` gates)."""
        if self.config.mru_size <= 0:
            return
        items = self.session.recent.items()
        if not items:
            return
        try:
            write_text(RECENT_DOC, _encode_recent(items))
        except Exception as exc:  # noqa: BLE001 - report, never fatal
            log.warning("recent list save failed: %s", exc)

    def load_recent(self) -> None:
        """Load the MRU list into the session (restore tail).

        Runs last in the restore pipeline, so the opened documents never
        rewrite the persisted order (D2); ``mru_size <= 0`` disables the MRU
        entirely, matching the ``persist_recent`` gate, and a persisted list
        longer than the cap loads trimmed to it (``:set mru_size`` lowered
        since the last run must not resurrect dropped entries).
        """
        if self.config.mru_size <= 0:
            return
        text = read_text(RECENT_DOC)
        if text is None:
            return
        paths = _decode_recent(text)
        if paths is not None:
            self.session.recent.replace_all(paths)
            self.session.recent.trim(self.config.mru_size)

    # ============================================================= internals

    def _capture_snapshot(self) -> SessionSnapshot | None:
        """Build the snapshot of the live session; ``None`` prunes the write.

        Documents without a path (welcome page, ``:enew``) stay out of the
        doc list; the active index is remapped onto the saved list (falling
        back to the first entry).  If any pane leaf is bound to a pathless
        document the pane snapshot degrades to ``None`` and nothing is
        written -- a partial session would restore into a shape the user
        never saw.
        """
        self._pane_verbs.capture()
        saved: list[str] = []
        remap: dict[int, int] = {}
        for position, doc in enumerate(self.session.docs):
            if doc.path is None:
                continue
            remap[position] = len(saved)
            saved.append(relative_path(doc.path, self.workspace.root))
        if not saved:
            return None

        def saved_index(doc: Document) -> int | None:
            """Saved-list index of *doc*; pathless docs prune their leaf.

            The tree indexes must line up with the saved doc list, not with
            the full session list -- a pathless seed buffer (directory
            startup) would otherwise shift every index by one.
            """
            return remap.get(self.session.docs.index(doc)) if doc in self.session.docs else None

        captured = self._pane_verbs.snapshot(saved_index)
        if captured is None:
            return None
        spec, active_leaf = captured
        return SessionSnapshot(
            version=SNAPSHOT_VERSION,
            workspace_root=(
                str(self.workspace.root)
                if self.workspace.root is not None
                else None
            ),
            docs=tuple(saved),
            active=remap.get(self.session.index, 0),
            active_leaf=active_leaf,
            tree=spec,
            explorer_visible=self._read_explorer_visible(),
        )

    def _restore_snapshot(self, snapshot: SessionSnapshot) -> bool:
        """Restore one decoded snapshot; ``True`` when the tree was swapped.

        The whole pipeline is failure-tolerant: a missing or unopenable file
        only drops its own entry (AC3), a fully failed open leaves the seed
        session untouched, and an unexpected error degrades to ``False``
        without ever blocking startup (AC1/AC2).
        """
        try:
            prepared = self._prepare_restore(snapshot)
            if prepared is None:
                return False
            return self._apply_restore(prepared)
        except Exception as exc:  # noqa: BLE001 - restore must never block
            log.warning("session restore failed: %s", exc)
            return False

    def _prepare_restore(self, snapshot: SessionSnapshot) -> _PreparedRestore | None:
        """Run the read-only open pass of a restore (M2 open-before-teardown).

        Resolves every saved path, opens the survivors and prunes the tree
        onto them.  Nothing in the live session is touched, so a named-slot
        ``:loadsession`` can refuse here and keep the current session intact
        (overview R6) instead of tearing it down first.  Returns ``None``
        when nothing survived (every file skipped or the tree emptied).

        The open pass itself rides ``session.open``, which appends and
        activates on the live session; the pre-restore doc list and index go
        back in a ``finally``, so the pass stays observably read-only: a
        named-slot teardown must never see -- and never ``didClose`` -- the
        freshly opened restore documents (review round 2, M3), and a refused
        restore leaves the live index untouched.
        """
        root = snapshot.workspace_root
        if root is not None:
            root_path = Path(root)
            if root_path.is_dir() and root_path != self.workspace.root:
                self.workspace.set_root(root_path)
                self._refresh_explorer()
        docs_before = list(self.session.docs)
        index_before = self.session.index
        opened: list[Document] = []
        remap: dict[int, int] = {}
        try:
            for index, raw in enumerate(snapshot.docs):
                resolved = resolve_path(raw, self.workspace.root)
                if resolved is None or not resolved.exists():
                    log.warning("session restore: path skipped: %s", raw)
                    continue
                doc = self._open_for_restore(resolved)
                if doc is None:
                    log.warning("session restore: open failed, skipped: %s", resolved)
                    continue
                remap[index] = len(opened)
                opened.append(doc)
        finally:
            self.session.docs = docs_before
            self.session.index = index_before
        if not opened:
            return None
        # Prune the tree onto the opened docs first (restore_tree aborts on
        # any missing doc by contract): a leaf whose file was skipped (AC3)
        # is dropped and the survivors reindexed, so the restore still
        # lands with the remaining documents.
        pruned = _prune_tree(snapshot.tree, remap)
        if pruned is None:
            return None
        return _PreparedRestore(
            opened=opened,
            remap=remap,
            tree=pruned,
            active_leaf=snapshot.active_leaf,
            active=remap.get(snapshot.active, 0),
            explorer_visible=snapshot.explorer_visible,
        )

    def _apply_restore(self, prepared: _PreparedRestore) -> bool:
        """Swap a prepared restore into the live session; ``True`` swapped."""
        def resolve_doc(index: int) -> Document | None:
            """Map a pruned-tree doc index onto the opened documents."""
            return prepared.opened[index]

        if not self._pane_verbs.restore(
            prepared.tree, prepared.active_leaf, resolve_doc
        ):
            return False
        # The seed startup buffer never reached didOpen (no LSP server yet),
        # so swapping the doc list needs no didClose round trip; on the named
        # slot path the teardown already ran between prepare and apply.
        self.session.docs = prepared.opened
        self.session.index = min(
            max(prepared.active, 0), len(prepared.opened) - 1
        )
        self.session.welcome_visible = False
        # Restore the explorer chrome (snapshot field; ``None`` = older
        # snapshot, keep the live flag).  The sync must ride every root
        # change and flag change: display trails the flag otherwise and a
        # single :explorer toggle cannot recover the desync (needs two).
        if prepared.explorer_visible is not None:
            self._set_explorer_visible(prepared.explorer_visible)
        self.load_recent()
        return True

    def _teardown_current_session(self, keep: list[Document] | None = None) -> None:
        """Tear the live session down before a named-slot restore (issue 4.4).

        ``didClose`` rides the injected editor endpoint (``DOCUMENT_CLOSED``
        + LSP notify), chunked scan state is dropped, and per-document marks
        are forgotten -- every document leaves the session cleanly before the
        doc list is swapped.  Documents listed in *keep* survive into the
        restored session (its open pass reused them): closing them would
        send a ``didClose`` with no following ``didOpen`` and leave the LSP
        state broken, so they are left untouched (review round 2, M3).
        """
        keep_ids: set[int] = set()
        if keep is not None:
            keep_ids.update(id(doc) for doc in keep)
        docs = [doc for doc in self.session.docs if id(doc) not in keep_ids]
        if docs:
            self._close_documents(docs)
        for doc in docs:
            doc.chunked = None
            self.session.marks.drop_doc(doc.uid)
        self.session.docs = []
