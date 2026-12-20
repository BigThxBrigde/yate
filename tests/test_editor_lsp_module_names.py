"""``editor_lsp`` module-name guards (audit IL3XKW m3).

The former ``sync.py`` module in ``editor_lsp`` was renamed to
``document_sync.py`` so the L0 wire orchestration no longer collides with the
L3 UI dispatcher :mod:`yate.flows.lsp_sync`.  These tests pin the rename from
both sides:
the old module name must stay dead, the new one must own the wire
orchestration, and the ``flows`` side ``LspSync`` must remain untouched
(same resurrected-name pattern as ``EXTENSION_FORMER_MODULES`` in
``tests/test_architecture.py``).
"""

from __future__ import annotations

from pathlib import Path

PROJECT: Path = Path(__file__).resolve().parent.parent
YATE: Path = PROJECT / "yate"


def test_editor_lsp_sync_module_is_gone() -> None:
    """The resurrected ``sync.py`` name would re-fork the "sync" vocabulary
    across layers (IL3XKW m3); keep it permanently gone."""
    assert not (YATE / "editor_lsp" / "sync.py").exists()


def test_document_sync_module_owns_wire_orchestration() -> None:
    """``document_sync.py`` is the live home of the didChange orchestration:
    the file exists and its public seam imports at runtime."""
    assert (YATE / "editor_lsp" / "document_sync.py").exists()
    from yate.editor_lsp.document_sync import OpenDocState, dispatch_change

    assert callable(dispatch_change)
    assert OpenDocState.__module__ == "yate.editor_lsp.document_sync"


def test_flows_lsp_sync_untouched() -> None:
    """The rename only moved the L0 side: the L3 UI dispatcher keeps its
    verb name ``LspSync`` in ``flows/lsp_sync.py`` (the naming guard in
    architecture-boundaries.md section 5 is its normative identity)."""
    assert (YATE / "flows" / "lsp_sync.py").exists()
    from yate.flows.lsp_sync import LspSync

    assert LspSync.__name__ == "LspSync"
