"""Widget-side guards (R9-R13, R15)."""

from __future__ import annotations

import ast
import asyncio
import logging
import re
from pathlib import Path

import pytest

from tests.architecture._support import (
    R9_SHELL_COMPOSERS,
    R9_SHELL_CSS,
    SCROLLABLE_BASES,
    SCROLLBAR_EXEMPT,
    UI_FREE_FILES,
    UI_FREE_PACKAGES,
    UI_FROZEN_FILES,
    UI_FROZEN_REPAYMENT,
    YATE,
    devtools_log_accesses,
    fstring_log_calls,
    ids_in_source,
    imports_upward,
    module_imports,
    parsed_tree,
    tcss_ids,
    widget_imports,
    yate_files,
    yate_imports,
)


def test_collaborators_keep_widget_coupling_frozen() -> None:
    """Every module outside the widget package freezes its coupling (R11).

    The scan covers all of ``yate/`` except ``editor_components/`` itself:
    each ``editor_components`` import must be registered for that file, and
    each registered key must still have a live import (bidirectional, so a
    repaid module cannot linger).  ``flows/`` was the only scanned surface
    before the 2026-12-31 review; the two largest consumers (``editor.py``
    and ``editor_compose.py``, 28 imports together) now need an explicit
    registration too.  Registered L3 keys must also never import
    ``yate.editor`` / ``yate.app``; the L4 keys (``app.py`` / ``cli.py``)
    legitimately import the editor.
    """
    for name, allowed in UI_FROZEN_FILES.items():
        live = widget_imports(YATE / name)
        stale = allowed - live
        assert not stale, (
            f"stale registered module without a live import in {name}: "
            f"{sorted(stale)}"
        )
    for path in yate_files():
        rel = path.relative_to(YATE).as_posix()
        if rel.startswith("editor_components/"):
            continue
        coupled = widget_imports(path)
        allowed = UI_FROZEN_FILES.get(rel, set())
        unregistered = coupled - allowed
        assert not unregistered, (rel, sorted(unregistered))
    # The L4 shell and the L3 assembly trio legitimately import yate.editor
    # (shell ownership / R6's same-layer runtime cycle); the remaining keys
    # are L3 collaborators that must never look upward.
    same_layer: set[str] = {
        "app.py",
        "cli.py",
        "editor.py",
        "editor_compose.py",
        "editor_dispatch.py",
    }
    for name in UI_FROZEN_FILES:
        if name in same_layer:
            continue
        path = YATE / name
        for module in yate_imports(path):
            assert not imports_upward(module), (path, module)


def test_ui_frozen_files_carry_repayment_paths() -> None:
    """Every frozen UI-coupling key carries a repayment path (R11, M3).

    ``UI_FROZEN_REPAYMENT`` mirrors ``UI_FROZEN_FILES`` key for key: a new
    frozen import without a repayment plan, or a plan left behind for a file
    that already decoupled, fails here.  Values are non-empty ASCII strings
    of at least 20 characters so an empty placeholder cannot pass.
    """
    assert set(UI_FROZEN_REPAYMENT) == set(UI_FROZEN_FILES)
    for key, path in UI_FROZEN_REPAYMENT.items():
        assert len(path) >= 20, key
        assert path.isascii(), key
        assert path.strip() == path and path.strip(), key


def test_log_calls_use_lazy_percent_formatting() -> None:
    """``log.*`` calls never format the message with an f-string: a lazy
    ``%`` placeholder keeps argument evaluation off while the trace level
    filters the record (python-coding-style 4.6)."""
    for path in yate_files():
        lines = fstring_log_calls(path)
        assert lines == [], (path, lines)


def test_logging_never_touches_devtools_channel() -> None:
    """``self.log`` / ``self.app.log`` is Textual's devtools channel: yate
    logs through the tracing singleton only, and devtools visibility comes
    from the ``TextualHandler`` bridge in ``YateApp.on_mount`` (R12).  The
    Windows chord driver once imported ``textual.app`` just to reach it."""
    for path in yate_files():
        accesses = devtools_log_accesses(path)
        assert accesses == [], (path, accesses)


def test_ui_free_layers_do_not_import_textual_app() -> None:
    """``textual.app`` (the shell and the devtools logger's home) stays out
    of the UI-free L0 modules (R12): a leaf that needs it for logging is a
    layering violation -- the L4 bridge replaces that need entirely."""
    targets: list[Path] = []
    for package in UI_FREE_PACKAGES:
        targets.extend(
            p for p in (YATE / package).rglob("*.py")
            if "__pycache__" not in p.parts
        )
    targets.extend(YATE / name for name in (*UI_FREE_FILES, "logs.py"))
    for path in targets:
        assert path.exists(), f"stale UI-free guard target: {path}"
        assert "textual.app" not in module_imports(path), path


def test_devtools_bridge_follows_app_lifecycle() -> None:
    """The R12 ``TextualHandler`` bridge is mounted on the tracing root in
    ``YateApp.on_mount`` and detached in ``on_unmount`` -- exactly one
    handler per mounted app, none left behind after unmount."""
    from textual.logging import TextualHandler

    from yate.app import YateApp
    from yate.logs import LOGGER_NAME

    # Platform-independent: run_test drives the HeadlessDriver, not the
    # Windows console driver.
    root = logging.getLogger(LOGGER_NAME)
    app = YateApp()

    async def _drive() -> None:
        async with app.run_test(size=(80, 24)):
            mounted = [h for h in root.handlers if isinstance(h, TextualHandler)]
            assert len(mounted) == 1, mounted
        detached = [h for h in root.handlers if isinstance(h, TextualHandler)]
        assert detached == [], detached

    try:
        asyncio.run(_drive())
    finally:
        # A crash between mount and unmount must not poison other tests.
        for handler in [h for h in root.handlers if isinstance(h, TextualHandler)]:
            root.removeHandler(handler)


def test_devtools_bridge_forwards_only_while_tracing_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The R12 bridge is gated by the tracing switch: with tracing disabled
    no record may reach the devtools channel (one switch for all yate
    diagnostics), and enabled records forward to ``TextualHandler.emit``.

    The bridge under test is the instance actually mounted by ``on_mount``
    -- which also proves the mounted handler is the gated subclass."""
    from textual.logging import TextualHandler

    from yate.app import YateApp
    from yate.logs import LOGGER_NAME, tracing

    root = logging.getLogger(LOGGER_NAME)
    app = YateApp()

    async def _drive() -> None:
        async with app.run_test(size=(80, 24)):
            bridge = next(h for h in root.handlers if isinstance(h, TextualHandler))
            forwarded: list[logging.LogRecord] = []

            def _fake_emit(
                sender: TextualHandler, record: logging.LogRecord
            ) -> None:
                forwarded.append(record)

            monkeypatch.setattr(TextualHandler, "emit", _fake_emit)
            record = logging.LogRecord(
                "yate.test", logging.WARNING, __file__, 1, "boom", None, None
            )
            monkeypatch.setattr(tracing, "is_enabled", lambda: False)
            bridge.emit(record)
            assert forwarded == []
            monkeypatch.setattr(tracing, "is_enabled", lambda: True)
            bridge.emit(record)
            assert len(forwarded) == 1

    try:
        asyncio.run(_drive())
    finally:
        for handler in [h for h in root.handlers if isinstance(h, TextualHandler)]:
            root.removeHandler(handler)


def test_no_class_level_scrollbar_renderer_patch() -> None:
    """Slim scrollbars are injected per widget, never patched globally.

    T1 governance (review_ui_refine_20260927): ``ScrollBar.renderer = ...``
    at class level is a process-global monkey-patch that would leak across
    every Textual app in the process.  Only per-widget instance assignment
    (``widget.vertical_scrollbar.renderer = ...``) is allowed.
    """
    pattern = re.compile(r"(?m)^\s*ScrollBar\.renderer\s*=")
    for path in yate_files():
        source = path.read_text(encoding="utf-8")
        assert pattern.search(source) is None, (
            f"{path}: class-level ScrollBar.renderer patch is banned; "
            "use editor_components.scrollbars.apply_slim_scrollbars(widget)"
        )


def test_editor_does_not_paint_widget_styles() -> None:
    """T2 governance (review_ui_refine_20260927): widgets own their theme.

    The L3 ``Editor`` must not reach into widget internals: no
    ``apply_theme`` / ``update_sidebar_head`` any more, and no direct
    ``styles.background`` / ``styles.scrollbar_*`` assignments.  Layout
    attributes it owns (terminal dock height) stay allowed.
    """
    source = (YATE / "editor.py").read_text(encoding="utf-8")
    for banned in (
        "def apply_theme",
        "def update_sidebar_head",
        ".styles.background =",
        ".styles.scrollbar_",
    ):
        assert banned not in source, (
            f"editor.py must not contain {banned!r}: widgets paint themselves"
        )


def test_r9_widget_ids_and_tcss_are_in_sync() -> None:
    """Shell CSS ids are attached by the shell composers; tcss ids resolve.

    Two-direction drift guard for R9 (arch-review P0-2 -- the rule already
    produced one real contradiction, the stale ``#file-manager-head`` entry):

    1. every ``#id`` selector in the shell stylesheet ``app.tcss`` must be
       attached by ``editor.py`` / ``editor_compose.py`` / ``app.py``;
    2. every ``#id`` selector in any component stylesheet must be attached
       somewhere in ``yate/`` -- a selector no Python code creates is dead
       styling and fails here.

    Both checks are subset checks on purpose: stylesheets legitimately use
    tag/class/pseudo selectors this guard does not parse.
    """
    shell_ids: set[str] = set()
    for name in R9_SHELL_COMPOSERS:
        shell_ids |= ids_in_source((YATE / name).read_text(encoding="utf-8"))
    orphan_shell = tcss_ids(R9_SHELL_CSS) - shell_ids
    assert not orphan_shell, f"{R9_SHELL_CSS} references ids the shell never attaches: {sorted(orphan_shell)}"

    defined: set[str] = set()
    for path in YATE.rglob("*.py"):
        defined |= ids_in_source(path.read_text(encoding="utf-8"))
    for css in sorted((YATE / "resources").glob("*.tcss")):
        if css.name == R9_SHELL_CSS:
            continue
        orphan = tcss_ids(css.name) - defined
        assert not orphan, f"{css.name} references ids no widget attaches: {sorted(orphan)}"


def test_key_dispatch_stops_after_handling() -> None:
    """``EditorView.on_key`` stops the event so keys dispatch once (R10).

    The view is the end of the keyboard line: it forwards to the dispatcher
    and then stops the event whether or not the key was consumed, so an
    unconsumed key never bubbles up to the shell for a second dispatch.
    AST form follows ``test_support_mouse_gate_lives_in_app_on_event``:
    locate ``EditorView.on_key`` in ``view.py`` and require both the
    ``event.stop()`` and the ``event.prevent_default()`` calls in its body.
    """
    tree = parsed_tree(YATE / "editor_components" / "view.py")
    method: ast.FunctionDef | ast.AsyncFunctionDef | None = None
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.ClassDef)
            and node.name == "EditorView"
        ):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == "on_key":
                    method = item
        if method is not None:
            break
    assert method is not None, "EditorView.on_key not found in view.py"
    called: set[str] = set()
    for node in ast.walk(method):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "event"
        ):
            called.add(node.func.attr)
    assert {"stop", "prevent_default"} <= called, f"on_key must stop + prevent_default, found {sorted(called)}"


def test_scrollable_widgets_apply_theme_scrollbar_pair() -> None:
    """Scrollable widgets wire the slim renderer and the theme palette (R15).

    A module defining a class that inherits one of the scrollable Textual
    bases must call both ``apply_slim_scrollbars`` (mount path) and
    ``apply_scrollbar_theme`` (theme paint path) from
    :mod:`yate.editor_components.scrollbars` -- the explorer's slim,
    theme-following scrollbar look (issue IKINF3) is the component-wide
    baseline, popups included.  The scan is dynamic: matching the base
    classes instead of freezing a module list intercepts new scrollable
    widgets automatically; a justified exception registers in
    :data:`SCROLLBAR_EXEMPT`.
    """
    offenders: list[str] = []
    for path in sorted((YATE / "editor_components").rglob("*.py")):
        rel = path.relative_to(YATE).as_posix()
        if rel in SCROLLBAR_EXEMPT:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        bases: set[str] = set()
        calls: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for base in node.bases:
                    name = base.id if isinstance(base, ast.Name) else (
                        base.attr if isinstance(base, ast.Attribute) else ""
                    )
                    if name in SCROLLABLE_BASES:
                        bases.add(name)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                calls.add(node.func.id)
        missing = {"apply_slim_scrollbars", "apply_scrollbar_theme"} - calls
        if bases and missing:
            offenders.append(
                f"{rel}: {','.join(sorted(bases))} without "
                f"{', '.join(sorted(missing))}()"
            )
    assert not offenders, (
        "scrollable widgets must wire the slim scrollbar renderer and the "
        "theme palette (R15): call apply_slim_scrollbars on mount and "
        "apply_scrollbar_theme in the theme paint path, or register the "
        f"module in SCROLLBAR_EXEMPT: {offenders}"
    )
