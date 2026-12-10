"""Pure data model, JSON codec and tree assembly for session snapshots.

This module is the persistence-facing twin of :mod:`yate.session`'s window
model: it describes a whole editing session as *plain data*
(:class:`SessionSnapshot` plus the ``*Spec`` tree) so the L3 orchestration
layer can persist and restore it through :mod:`yate.services.data_store`
without dragging any UI dependency into the model.  Documents are referenced
by *index into* :attr:`SessionSnapshot.docs` -- posix-separated strings,
workspace-relative when possible -- because the JSON form must stay stable
across processes where ``Document.uid`` values differ.

The codec never raises on hostile or corrupt input: :func:`decode_snapshot`
logs one ``session snapshot rejected`` warning and returns ``None`` for every
malformed document (unreadable JSON, missing fields, a schema version newer
than :data:`SNAPSHOT_VERSION`, broken tree shapes), so a damaged file can
never block startup or escape the workspace root (AC9).  I/O itself
deliberately lives in L3 (``flows/session_flows.py``): nothing here touches
the filesystem, Textual or ``editor_components``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from itertools import count
from pathlib import Path
from typing import cast

from yate.editor_core.document import Document
from yate.logs import tracing
from yate.session import Axis, Leaf, Node, Split, ViewState, leaves

#: Snapshot schema version; readers refuse anything above it.
SNAPSHOT_VERSION: int = 1

#: Legal session slot names for :mksession / :loadsession / :delsession,
#: consumed as a regex character class by :func:`is_valid_session_name`.
SESSION_NAME_CHARS: str = "A-Za-z0-9_-"

_SESSION_NAME_RE = re.compile(rf"[{SESSION_NAME_CHARS}]+")

log = tracing.get_logger(__name__)


@dataclass(frozen=True)
class ViewStateSpec:
    """Serializable view state of one leaf-document pair."""

    #: Cursor position as ``(row, col)``.
    cursor: tuple[int, int]
    #: Visual selection anchor, or ``None`` when nothing is selected.
    anchor: tuple[int, int] | None
    #: Horizontal scroll offset in columns.
    scroll_col: int
    #: Vertical scroll offset in rows.
    scroll_row: int


@dataclass(frozen=True)
class LeafSpec:
    """Serializable window leaf: the document it shows plus view states."""

    #: Index into :attr:`SessionSnapshot.docs`.
    doc: int
    #: View states keyed by the owning docs index.
    states: dict[int, ViewStateSpec]


@dataclass(frozen=True)
class SplitSpec:
    """Serializable split node: axis, child shares and child subtrees."""

    axis: Axis
    sizes: list[float]
    children: list[NodeSpec]


type NodeSpec = LeafSpec | SplitSpec


@dataclass(frozen=True)
class SessionSnapshot:
    """The full persistable shape of one editing session."""

    version: int
    #: Absolute workspace root as a string, or ``None`` when unknown.
    workspace_root: str | None
    #: Document paths, posix separators, workspace-relative when possible.
    docs: tuple[str, ...]
    #: Active tab index into :attr:`docs`.
    active: int
    #: Active window as an index into the tree's ``leaves()`` order.
    active_leaf: int
    tree: NodeSpec
    #: Explorer sidebar state at capture time; ``None`` when the snapshot
    #: predates the field (decode tolerance) -- the live flag is kept then.
    explorer_visible: bool | None = None


# ------------------------------------------------------------- session names


def is_valid_session_name(name: str) -> bool:
    """Return whether *name* is a legal session slot name.

    Legal names are non-empty runs of :data:`SESSION_NAME_CHARS` (``A-Z``
    ``a-z`` ``0-9`` ``_`` ``-``); anything that could escape the sessions
    directory (``/`` ``..``), carry whitespace or smuggle a file extension
    is rejected outright.
    """
    return _SESSION_NAME_RE.fullmatch(name) is not None


# ------------------------------------------------------------------ encoding


def encode_snapshot(snapshot: SessionSnapshot) -> str:
    """Serialize *snapshot* into its JSON document form.

    The tree becomes a recursive ``{"type": "leaf"|"split", ...}`` object;
    cursor/anchor pairs flatten to ``[row, col]`` arrays and the per-leaf
    state keys (docs indexes) become JSON object keys, i.e. strings.
    """
    payload: dict[str, object] = {
        "version": snapshot.version,
        "workspace_root": snapshot.workspace_root,
        "docs": list(snapshot.docs),
        "active": snapshot.active,
        "active_leaf": snapshot.active_leaf,
        "tree": _encode_tree(snapshot.tree),
        "explorer_visible": snapshot.explorer_visible,
    }
    return json.dumps(payload)


def _encode_tree(node: NodeSpec) -> dict[str, object]:
    """Recursively encode one :class:`NodeSpec` subtree."""
    if isinstance(node, LeafSpec):
        return {
            "type": "leaf",
            "doc": node.doc,
            "states": {
                str(index): _encode_state(state)
                for index, state in node.states.items()
            },
        }
    return {
        "type": "split",
        "axis": node.axis,
        "sizes": list(node.sizes),
        "children": [_encode_tree(child) for child in node.children],
    }


def _encode_state(state: ViewStateSpec) -> dict[str, object]:
    """Encode one view state; cursor/anchor become ``[row, col]`` arrays."""
    anchor: list[int] | None = (
        None if state.anchor is None else [state.anchor[0], state.anchor[1]]
    )
    return {
        "cursor": [state.cursor[0], state.cursor[1]],
        "anchor": anchor,
        "scroll_col": state.scroll_col,
        "scroll_row": state.scroll_row,
    }


# ------------------------------------------------------------------ decoding


def decode_snapshot(text: str) -> SessionSnapshot | None:
    """Parse *text* into a :class:`SessionSnapshot`; ``None`` when rejected.

    Every failure -- unreadable JSON, missing fields, a schema version newer
    than :data:`SNAPSHOT_VERSION`, a broken tree shape -- logs one ``session
    snapshot rejected`` warning and returns ``None`` instead of raising, so
    callers degrade to "no session restored".  Tolerances for hand-edited
    files: a missing ``workspace_root`` reads as ``None``, and out-of-range
    ``active`` / ``active_leaf`` indexes are clamped into the legal range
    rather than rejected.
    """
    try:
        return _decode_snapshot(text)
    except (
        json.JSONDecodeError, KeyError, TypeError, ValueError, RecursionError
    ) as exc:
        log.warning("session snapshot rejected: %s", exc)
        return None


def _decode_snapshot(text: str) -> SessionSnapshot:
    """Decode helper: raises on every invalid input (see :func:`decode_snapshot`)."""
    raw: object = json.loads(text)
    if not isinstance(raw, dict):
        raise ValueError(
            f"snapshot must be a JSON object, got {type(raw).__name__}"
        )
    payload = cast(dict[str, object], raw)

    version = _require_int(payload["version"], "version")
    if version > SNAPSHOT_VERSION:
        raise ValueError(
            f"snapshot version {version} is newer than supported {SNAPSHOT_VERSION}"
        )
    docs = _decode_docs(payload["docs"])
    active = _require_int(payload["active"], "active")
    active_leaf = _require_int(payload["active_leaf"], "active_leaf")

    workspace_root: str | None = None
    if "workspace_root" in payload:
        root_value = payload["workspace_root"]
        if root_value is not None and not isinstance(root_value, str):
            raise ValueError(
                f"workspace_root must be a string or null, got {root_value!r}"
            )
        workspace_root = root_value

    # Same tolerance as workspace_root: a missing key reads as None (the
    # snapshot predates the field) and the live flag is kept on restore.
    explorer_visible: bool | None = None
    if "explorer_visible" in payload:
        flag_value = payload["explorer_visible"]
        if not isinstance(flag_value, bool):
            raise ValueError(
                f"explorer_visible must be a boolean or null, got {flag_value!r}"
            )
        explorer_visible = flag_value

    tree = _decode_tree(payload["tree"], len(docs))
    # Out-of-range indexes clamp into the legal range instead of rejecting;
    # the tree (and therefore the leaf count) is already valid at this point.
    active = min(max(active, 0), len(docs) - 1)
    active_leaf = min(max(active_leaf, 0), _leaf_count(tree) - 1)
    return SessionSnapshot(
        version=version,
        workspace_root=workspace_root,
        docs=docs,
        active=active,
        active_leaf=active_leaf,
        tree=tree,
        explorer_visible=explorer_visible,
    )


def _decode_docs(raw: object) -> tuple[str, ...]:
    """Validate the ``docs`` payload: a list of path strings."""
    if not isinstance(raw, list):
        raise ValueError("docs must be a list of path strings")
    docs = cast(list[object], raw)
    if not all(isinstance(doc, str) for doc in docs):
        raise ValueError("docs must be a list of path strings")
    return tuple(cast(list[str], docs))


def _decode_tree(raw: object, doc_count: int) -> NodeSpec:
    """Recursively validate and decode one tree node."""
    if not isinstance(raw, dict):
        raise ValueError(f"tree node must be an object, got {type(raw).__name__}")
    node = cast(dict[str, object], raw)
    kind = node.get("type")
    if kind == "leaf":
        return _decode_leaf(node, doc_count)
    if kind == "split":
        return _decode_split(node, doc_count)
    raise ValueError(f"unknown tree node type: {kind!r}")


def _decode_leaf(raw: dict[str, object], doc_count: int) -> LeafSpec:
    """Decode one leaf object: a docs index plus per-index view states."""
    doc = _require_int(raw["doc"], "leaf doc")
    if not 0 <= doc < doc_count:
        raise ValueError(f"leaf doc index {doc} out of range ({doc_count} docs)")
    states_raw = raw.get("states", {})
    if not isinstance(states_raw, dict):
        raise ValueError(f"leaf states must be an object, got {states_raw!r}")
    states = {
        int(key): _decode_state(value)
        for key, value in cast(dict[str, object], states_raw).items()
    }
    return LeafSpec(doc=doc, states=states)


def _decode_split(raw: dict[str, object], doc_count: int) -> SplitSpec:
    """Decode one split object: axis, positive sizes matching the children."""
    axis_raw = raw["axis"]
    if not isinstance(axis_raw, str) or axis_raw not in ("horizontal", "vertical"):
        raise ValueError(
            f"split axis must be horizontal or vertical, got {axis_raw!r}"
        )
    sizes_raw = raw["sizes"]
    children_raw = raw["children"]
    if not isinstance(sizes_raw, list):
        raise ValueError(f"split sizes must be a list, got {sizes_raw!r}")
    if not isinstance(children_raw, list) or not children_raw:
        raise ValueError(
            f"split children must be a non-empty list, got {children_raw!r}"
        )
    sizes_list = cast(list[object], sizes_raw)
    children_list = cast(list[object], children_raw)
    if len(sizes_list) != len(children_list):
        raise ValueError(
            f"split has {len(sizes_list)} sizes for {len(children_list)} children"
        )
    sizes = [_positive_size(size) for size in sizes_list]
    children = [_decode_tree(child, doc_count) for child in children_list]
    return SplitSpec(axis=axis_raw, sizes=sizes, children=children)


def _positive_size(raw: object) -> float:
    """Return *raw* as a positive fraction; raise ``ValueError`` otherwise."""
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or raw <= 0:
        raise ValueError(f"split sizes must be positive numbers, got {raw!r}")
    return float(raw)


def _decode_state(raw: object) -> ViewStateSpec:
    """Decode one view-state object (the shape :func:`encode_snapshot` writes)."""
    if not isinstance(raw, dict):
        raise ValueError(f"view state must be an object, got {type(raw).__name__}")
    state = cast(dict[str, object], raw)
    anchor_raw = state["anchor"]
    anchor = None if anchor_raw is None else _decode_pos(anchor_raw, "anchor")
    return ViewStateSpec(
        cursor=_decode_pos(state["cursor"], "cursor"),
        anchor=anchor,
        scroll_col=_require_int(state["scroll_col"], "scroll_col"),
        scroll_row=_require_int(state["scroll_row"], "scroll_row"),
    )


def _decode_pos(raw: object, field_name: str) -> tuple[int, int]:
    """Decode a ``[row, col]`` array into a position tuple."""
    if not isinstance(raw, list):
        raise ValueError(f"{field_name} must be a [row, col] pair, got {raw!r}")
    pair = cast(list[object], raw)
    if len(pair) != 2:
        raise ValueError(f"{field_name} must be a [row, col] pair, got {raw!r}")
    row = _require_int(pair[0], f"{field_name} row")
    col = _require_int(pair[1], f"{field_name} col")
    return (row, col)


def _require_int(value: object, field_name: str) -> int:
    """Return *value* when it is a plain int; raise ``ValueError`` otherwise.

    ``bool`` is rejected even though it subclasses ``int`` -- the same rule
    :meth:`yate.config.OptionSpec.validate_native` applies.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer, got {value!r}")
    return value


def _leaf_count(node: NodeSpec) -> int:
    """Number of leaves in *node* (bounds the ``active_leaf`` clamp)."""
    if isinstance(node, LeafSpec):
        return 1
    return sum(_leaf_count(child) for child in node.children)


# -------------------------------------------------------------- path mapping


def relative_path(path: Path, root: Path | None) -> str:
    """Posix string for *path*, workspace-relative when it sits under *root*.

    The save side uses this: paths inside the workspace store relative so a
    snapshot survives a relocated workspace root, everything else stores as
    an absolute posix path.
    """
    if root is not None:
        try:
            return path.relative_to(root).as_posix()
        except ValueError:
            pass
    return path.as_posix()


def resolve_path(raw: str, root: Path | None) -> Path | None:
    """Resolve one persisted path string; ``None`` when it cannot resolve.

    Absolute strings pass through unchanged; relative strings resolve
    against *root* when given and are skipped (``None``) otherwise -- a
    relative path without a workspace root would silently escape into
    whatever the process cwd happens to be (AC9).
    """
    path = Path(raw)
    if path.is_absolute():
        return path
    if root is None:
        return None
    return root / path


# ------------------------------------------------------------- tree assembly


def tree_to_spec(
    node: Node,
    doc_index: Callable[[Document], int | None],
    state_of: Callable[[Leaf, Document], ViewStateSpec],
) -> NodeSpec | None:
    """Build the pure spec tree of a live pane tree; ``None`` means prune.

    A leaf whose document has no docs index (``doc_index`` returns ``None``)
    yields ``None``, and a ``None`` child makes the whole enclosing subtree
    ``None`` so the caller can prune that branch (or the entire snapshot).
    Each leaf captures exactly one view state -- the one for the document it
    currently shows -- keyed by that document's docs index.
    """
    if isinstance(node, Leaf):
        index = doc_index(node.doc)
        if index is None:
            return None
        return LeafSpec(doc=index, states={index: state_of(node, node.doc)})
    children: list[NodeSpec] = []
    for child in node.children:
        spec = tree_to_spec(child, doc_index, state_of)
        if spec is None:
            return None
        children.append(spec)
    return SplitSpec(axis=node.axis, sizes=list(node.sizes), children=children)


def restore_tree(
    spec: NodeSpec,
    resolve_doc: Callable[[int], Document | None],
    next_id: Callable[[], int] | None = None,
) -> tuple[Node, list[Leaf]] | None:
    """Assemble a live pane tree from *spec*; ``None`` when a doc is missing.

    Leaves are minted with fresh sequential ids (the same ``count(1)``
    convention :class:`yate.editor_components.panes.PaneManager` uses) unless
    *next_id* supplies the caller's id allocator -- the restore path injects
    ``lambda: next(manager._ids)`` so restored leaf ids never collide with
    the ones the live tree already handed out.  Every persisted view state
    is translated back onto the restored document's uid.  ``None`` from
    *resolve_doc* -- for any leaf document or any state entry -- aborts the
    whole assembly: the caller prunes by dropping unresolvable docs and
    reindexing before calling, so a missing document here means a broken
    snapshot and the whole restore degrades.
    """
    ids = count(1)
    allocate = next_id if next_id is not None else (lambda: next(ids))

    def build(node_spec: NodeSpec) -> Node | None:
        if isinstance(node_spec, LeafSpec):
            doc = resolve_doc(node_spec.doc)
            if doc is None:
                return None
            leaf = Leaf(allocate(), doc)
            for index, state in node_spec.states.items():
                owner = resolve_doc(index)
                if owner is None:
                    return None
                leaf.states[owner.uid] = ViewState(
                    cursor=state.cursor,
                    anchor=state.anchor,
                    scroll_col=state.scroll_col,
                    scroll_row=state.scroll_row,
                )
            return leaf
        children: list[Node] = []
        for child_spec in node_spec.children:
            child = build(child_spec)
            if child is None:
                return None
            children.append(child)
        # Same normalization semantics as yate.session: sizes sum to 1.0 and
        # an all-zero list splits evenly.
        total = sum(node_spec.sizes) or 1.0
        return Split(
            axis=node_spec.axis,
            children=children,
            sizes=[size / total for size in node_spec.sizes],
        )

    root = build(spec)
    if root is None:
        return None
    return (root, leaves(root))
