"""Dependency-direction and cross-layer wiring guards (R1-R8, R14)."""

from __future__ import annotations

import ast
from pathlib import Path

from tests.architecture._support import (
    APP_IMPORTERS_ALLOWED,
    BANNED_NAMES,
    BANNED_SUFFIXES,
    BANNED_SUFFIX_WHITELIST,
    BUILTIN_TABLE_MODULES,
    EDITOR_FORBIDDEN_IMPORTS,
    EXTENSION_FACADE_NAMES,
    EXTENSION_FORMER_MODULES,
    EXTENSION_SUBMODULES,
    FLOW_CTOR_PARAM_BUDGET,
    PROJECT,
    UI_FREE_FILES,
    UI_FREE_PACKAGES,
    UPWARD_EDGES_FROZEN,
    WORKER_SPAWN_LEGACY_SITES,
    YATE,
    DRILLED_ON_EVENT_SOURCE,
    any_annotation_symbols,
    bare_run_worker_calls,
    identifiers,
    imports_upward,
    imprecise_app_annotations,
    imprecise_screen_annotations,
    layer_rank,
    module_imports,
    mouse_gate_and_forward_lines,
    parsed_tree,
    protocol_classes,
    python_files,
    ranked_target,
    self_app_accesses,
    yate_files,
    yate_imports,
)


def test_no_relative_imports() -> None:
    """Packages import absolutely: ``from .X`` / ``from ..X`` is banned
    everywhere (issue IKKS4C, python-coding-style 1.3) -- intra-package
    references spell the full path, so import intent is greppable and the
    rule text cannot drift from the code."""
    offenders: list[tuple[str, int]] = []
    for path in python_files():
        tree = parsed_tree(path)
        rel = path.relative_to(PROJECT).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level > 0:
                offenders.append((rel, node.lineno))
    assert not offenders, offenders


def test_only_cli_imports_app() -> None:
    """``YateApp`` is the composition root; lower layers never import it (R1)."""
    for path in yate_files():
        if path.name == "app.py" or path.name in APP_IMPORTERS_ALLOWED:
            continue
        assert "yate.app" not in yate_imports(path), path


def test_editor_components_does_not_import_upward() -> None:
    """Widgets take concrete collaborators or callbacks: ``editor_components/*``
    never imports ``yate.editor`` / ``yate.app`` (R3)."""
    for path in (YATE / "editor_components").rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        for module in yate_imports(path):
            assert not imports_upward(module), (path, module)


def test_app_features_package_is_gone() -> None:
    """The thin-delegate ``app_features`` layer stays deleted (R3 / R7).

    The whole directory must be gone, not just ``__init__.py``: a leftover
    directory (a stale ``__pycache__`` is enough) is still importable as an
    empty *namespace package*, which hides the removal and masks import
    regressions.
    """
    assert not (YATE / "app_features").exists()


def test_keymaps_services_and_models_stay_ui_free() -> None:
    """``keymaps`` / ``services`` / ``keyproto`` / ``session.py`` /
    ``registries.py`` / ``config.py`` run without a mounted app: they must
    not import ``editor_components`` (R4)."""
    targets: list[Path] = []
    for package in UI_FREE_PACKAGES:
        targets.extend(
            p for p in (YATE / package).rglob("*.py")
            if "__pycache__" not in p.parts
            # services/extensions/ ranks L3 by LAYER_RANKS (R14 extension
            # machinery); the R11 widget-coupling rules govern it there, not
            # the blanket UI-free ban (arch-review P2-2: the two rules gave
            # the same directory opposite verdicts before this carve-out).
            and "services/extensions" not in p.relative_to(YATE).parts[:2]
        )
    targets.extend(YATE / name for name in UI_FREE_FILES)
    for path in targets:
        for module in yate_imports(path):
            assert not module.startswith("yate.editor_components"), (path, module)


def test_no_unregistered_upward_imports() -> None:
    """Every upward import edge is registered in the rule text (2026-10-17).

    ``architecture-boundaries.md`` section 1 declares a layer for every
    ``yate/`` module; this guard makes that declaration executable: an import
    pointing at a *higher* layer must be listed in ``UPWARD_EDGES_FROZEN``,
    which mirrors the exceptions registered in the rule.  Unlisted modules
    rank as L0.  ``yate/extensions/`` (the shipped plugin examples) sits
    outside the L0-L4 stack and is skipped here -- its facade discipline is
    guarded by R14 (``test_extension_machinery_hides_behind_facade``).
    """
    offenders: list[str] = []
    for path in yate_files():
        source = path.relative_to(YATE).as_posix()
        if source.startswith("extensions/"):
            continue
        source_rank = layer_rank(source)
        for module in yate_imports(path):
            target = ranked_target(module)
            if target is None or target == source:
                continue
            if layer_rank(target) > source_rank:
                offenders.append(f"{source} -> {module}")
    unregistered = sorted(set(offenders) - UPWARD_EDGES_FROZEN)
    assert not unregistered, (
        "unregistered upward import(s): "
        f"{unregistered}; register them in architecture-boundaries.md "
        "section 1 / R14, then extend UPWARD_EDGES_FROZEN"
    )


def test_ts_backend_never_imports_regex_backend() -> None:
    """The language registry lives in the package-top ``langdefs`` module:
    ``regex_backend`` and ``ts_backend`` depend on it in parallel, so
    ``ts_backend/*`` must never reach the registry through the regex
    tokenizer (langdefs lift, 2026-10-09).  Relative imports are resolved
    against the scanned package so ``from ..regex_backend import x`` cannot
    slip past the absolute-prefix check."""
    target = "yate.editor_syntax.regex_backend"
    package = "yate.editor_syntax.ts_backend"
    violations: list[tuple[Path, int]] = []
    for path in (YATE / "editor_syntax" / "ts_backend").rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level > 0:
                    parts = package.split(".")
                    base = ".".join(parts[: len(parts) - (node.level - 1)])
                    if node.module:
                        base = f"{base}.{node.module}"
                if base == target or base.startswith(target + "."):
                    violations.append((path, node.lineno))
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == target or alias.name.startswith(target + "."):
                        violations.append((path, node.lineno))
    assert not violations, violations


def test_editor_does_not_import_action_tables() -> None:
    """``actions.py`` / ``commands.py`` import the editor, so ``editor.py``
    must not import them back -- that would close an import cycle (R5)."""
    path = YATE / "editor.py"
    for module in yate_imports(path):
        assert not any(
            module == banned or module.startswith(banned + ".")
            for banned in EDITOR_FORBIDDEN_IMPORTS
        ), (path, module)


def test_shell_loads_the_builtin_tables() -> None:
    """Only the shell loads the built-in tables into the editor (R7).

    ``actions.py`` / ``commands.py`` import the editor (R5), so the shell is
    the one place allowed to import them; it must register both tables into
    the editor's empty registries in ``YateApp.__init__``.
    """
    source = (YATE / "app.py").read_text(encoding="utf-8")
    assert "populate(self.editor.actions, self.editor)" in source
    assert "register_commands(self.editor.commands, self.editor)" in source
    importers = sorted(
        path.relative_to(YATE).as_posix()
        for path in yate_files()
        if any(module in BUILTIN_TABLE_MODULES for module in yate_imports(path))
    )
    assert importers == ["app.py"], importers


def test_no_banned_identifier_names() -> None:
    """No protocol-ish / thin-delegate naming: ``*Feature``, ``*Host``,
    ``*Ops``, ``*Delegate`` and ``AppProtocol`` are banned (naming guard,
    rules section 6 -- not R7, which is the shell's table loading).
    ``PaneHost`` is a Textual container widget and whitelisted."""
    for path in yate_files():
        for name in identifiers(path):
            assert name not in BANNED_NAMES, (path, name)
            if name.endswith(BANNED_SUFFIXES):
                assert name in BANNED_SUFFIX_WHITELIST, (path, name)


def test_pane_model_lives_in_l1_session() -> None:
    """The pane tree model is L1 state, not a widget-package type layer:
    ``session.py`` owns it; ``editor_components`` imports it, never re-exports it."""
    source = (YATE / "session.py").read_text(encoding="utf-8")
    for name in ("class Leaf", "class Split", "class ViewState", "def find_leaf"):
        assert name in source, name
    assert not (YATE / "editor_components" / "pane_types.py").exists()
    panes = (YATE / "editor_components" / "panes.py").read_text(encoding="utf-8")
    assert "backward compatibility" not in panes


def test_app_annotations_are_precise() -> None:
    """``App[Any]`` / ``App[object]`` are banned across ``yate/``.

    The shell is ``App[None]``; collaborators receive that precise type or
    injected capabilities, never a vague App handle to reach ``.run_worker``
    through (issue IKJB0Q -- the ``App[object]`` / ``App[Any]`` muddle).
    """
    for path in yate_files():
        lines = imprecise_app_annotations(path)
        assert lines == [], (path, lines)


def test_screen_annotations_are_precise() -> None:
    """``Screen[object]`` / ``Screen[Any]`` are banned across ``yate/``.

    Every overlay yate pushes is a ``ModalScreen[None]``, so ``Screen[None]``
    is the only precise subscript; the one place the type has to be asserted
    is the third-party boundary (``App.screen`` is ``Screen[object]``
    upstream), which casts rather than widening yate's own annotations
    (issue: screen result-type narrowing).
    """
    for path in yate_files():
        lines = imprecise_screen_annotations(path)
        assert lines == [], (path, lines)


def test_flow_modules_hold_no_app_handle() -> None:
    """Top-level modules other than ``editor.py`` never hold the App handle.

    Verbs are injected as bound methods and state queries as editor-owned
    semantic callables (semantic capability injection, issue IKJB0Q);
    ``editor.py`` is the one L3 ``App[None]`` holder and capability
    distributor.  The scan covers top-level ``yate/*.py`` plus the
    ``yate/flows/`` subpackage, matching the plan's Stage 3 declaration.
    """
    scan_roots = [YATE.glob("*.py"), (YATE / "flows").glob("*.py")]
    for path in (p for root in scan_roots for p in root):
        if path.name == "editor.py":
            continue
        lines = self_app_accesses(path)
        assert lines == [], (path, lines)


def test_worker_spawns_go_through_the_gated_spawn() -> None:
    """Every ``run_worker`` call site is registered (arch-review P0-1).

    The gate is selective by construction: injected ``spawn=`` / injected
    ``make_spawn`` callers pass through it, a bare ``self.run_worker`` call
    does not.  The same defect class had recurred five times since
    2026-09-23, so the invariant is enforced: a call site may only exist
    where the registry says so, and the registry is checked both ways
    (unknown file or drifted count fails).  The 2026-12-22 repayment
    converged every widget-level spawn onto
    ``editor_components/worker_spawn.py``; the remaining four entries are
    sanctioned gate paths (see the registry comment), and the set only
    shrinks -- never grows.
    """
    found: dict[str, int] = {}
    for path in YATE.rglob("*.py"):
        count = bare_run_worker_calls(path)
        if count:
            key = path.relative_to(YATE).as_posix()
            found[key] = count
    assert found == WORKER_SPAWN_LEGACY_SITES, (
        f"bare run_worker sites drifted from the frozen registry: "
        f"new={ {k: v for k, v in found.items() if WORKER_SPAWN_LEGACY_SITES.get(k) != v} } "
        f"dead={sorted(set(WORKER_SPAWN_LEGACY_SITES) - set(found))}"
    )


def test_flow_constructors_within_param_budget() -> None:
    """Every ``flows/`` constructor stays within the M1 parameter budget.

    Guards the slimming achieved in plan-g: ``OverlayFlows`` came down from
    20 parameters to 10 by bundling the screen-stack verbs and the
    editor-owned verbs into frozen records; a new flow (or a re-inflated
    one) beyond :data:`FLOW_CTOR_PARAM_BUDGET` fails here instead of
    silently repeating the god-constructor shape.  The scan covers every
    class in ``yate/flows/*.py`` and counts ``**kwargs`` as one injected
    parameter (pr-review MINOR-2): a wider injection surface can neither
    dodge the budget behind star-args nor behind a non-conventional class
    name; frozen dataclass/NamedTuple records define no explicit
    ``__init__`` and are skipped.
    """
    offenders: list[str] = []
    for path in sorted((YATE / "flows").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            init = next(
                (
                    item
                    for item in node.body
                    if isinstance(item, ast.FunctionDef) and item.name == "__init__"
                ),
                None,
            )
            if init is None:
                continue
            args = init.args
            count = (
                len(args.posonlyargs)
                + len(args.args)
                + len(args.kwonlyargs)
                + (1 if args.kwarg is not None else 0)
            )
            if args.posonlyargs or args.args:
                count -= 1  # ``self`` is not an injected collaborator
            if count > FLOW_CTOR_PARAM_BUDGET:
                offenders.append(f"{path.name}::{node.name} = {count}")
    assert offenders == [], offenders


def test_assembly_order_matches_steps() -> None:
    """``compose_editor`` call order equals the ``ASSEMBLY_STEPS`` sequence.

    plan-g (audit IL3XKW M1/m8): the tuple is the single source for the
    assembly order (the old 29-line ``__init__`` comment ledger is gone),
    so reordering either side alone must fail here.  The comparison pins
    factory identity via ``build.__name__``; ``name`` stays the readable
    step label and must be unique.
    """
    import yate.editor_compose as compose

    tree = ast.parse((YATE / "editor_compose.py").read_text(encoding="utf-8"))
    fn = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "compose_editor"
    )
    calls = [
        stmt.value.func.id
        for stmt in fn.body
        if isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Call)
        and isinstance(stmt.value.func, ast.Name)
    ]
    expected = [step.build.__name__ for step in compose.ASSEMBLY_STEPS]
    assert calls == expected, (calls, expected)
    names = [step.name for step in compose.ASSEMBLY_STEPS]
    assert len(names) == len(set(names)), names


def test_editor_lsp_package_root_is_light() -> None:
    """The ``editor_lsp`` package root never pulls in the manager (A1).

    The root re-exports the lightweight client data types only; the
    heavyweight ``LspManager`` lives in :mod:`yate.editor_lsp.manager` so
    ``import yate.editor_lsp`` stays cheap (architecture-boundaries rule 3.5,
    layer 3: heavyweight implementation modules stay out of package roots).
    """
    imports = module_imports(YATE / "editor_lsp" / "__init__.py")
    offenders = [name for name in imports if name.startswith("yate.editor_lsp.manager")]
    assert offenders == [], sorted(imports)


def test_leaf_package_reexports_carry_exception_note() -> None:
    """Every re-exporting package documents the rule 3.5 exception (A1).

    Guards against the rule text and the code drifting apart again: a
    re-exporting package may keep re-exports only while its ``__init__.py``
    notes the documented exception (architecture-boundaries rule 3.5 layer 3).
    """
    # ``keymaps`` is L1 since the 2026-10-17 split (its ``keys.py`` is the L0
    # leaf); its re-export exception note is still required.
    leaf_packages = ("editor_core", "editor_lsp", "editor_syntax", "editor_term", "keymaps")
    for name in leaf_packages:
        text = (YATE / name / "__init__.py").read_text(encoding="utf-8")
        if "__all__" not in text:
            continue
        assert "architecture-boundaries" in text, name


def test_support_mouse_gate_lives_in_app_on_event() -> None:
    """``support_mouse = false`` drops mouse events in ``YateApp.on_event``
    before ``super().on_event`` forwards them (issue IKJRFK): the gate
    statement must precede the forward statement in the AST."""
    source = (YATE / "app.py").read_text(encoding="utf-8")
    gate, forward = mouse_gate_and_forward_lines(source)
    assert gate < forward


def test_support_mouse_gate_after_forward_would_fail_the_guard() -> None:
    """Negative drill: a gate placed after the forward is detected as red.

    Proves the AST guard has detection power against the regression it
    exists for -- the previous substring-based guard stayed green in this
    exact scenario."""
    gate, forward = mouse_gate_and_forward_lines(DRILLED_ON_EVENT_SOURCE)
    assert not (gate < forward)


def test_extension_machinery_hides_behind_facade() -> None:
    """Extension machinery lives in ``services/extensions/`` and yate code
    enters it only through the facade (R14): direct imports of the ``api``
    / ``bridges`` / ``loader`` / ``lua`` submodules are banned outside the
    package itself -- zero exceptions since the statusbar decoupling
    (2026-10-20) -- and the pre-subpackage sibling modules stay gone.
    ``tests/`` are not scanned (they unit-test the internals on purpose)."""
    for name in EXTENSION_FORMER_MODULES:
        assert not (YATE / "services" / name).exists(), name
    assert not (YATE / "services" / "lua").exists()
    for path in yate_files():
        key = path.relative_to(YATE).as_posix()
        if key.startswith("services/extensions/"):
            continue
        for module in yate_imports(path):
            assert not any(
                module == target or module.startswith(target + ".")
                for target in EXTENSION_SUBMODULES
            ), (key, module)


def test_extension_facade_exports_the_frozen_plugin_names() -> None:
    """The plugin-facing facade surface stays the frozen 14-name list (R14):
    the manual and every ``*.py.example`` import exactly these names from
    ``yate.services.extensions``."""
    from yate.services import extensions as facade

    assert tuple(facade.__all__) == EXTENSION_FACADE_NAMES
    for name in EXTENSION_FACADE_NAMES:
        assert getattr(facade, name, None) is not None, name


def test_editorconfig_parser_is_l0_ui_free() -> None:
    """``editorconfig.py`` stays a pure L0 UI-free leaf (R4 / R12).

    The parser reads ``.editorconfig`` files and emits immutable data only;
    it may import ``yate.logs`` for tracing but never reaches up into the
    editor, app, session, component or flow layers, nor Textual, nor type
    shorthands banned by R2 / R6 and the any-elimination rule.
    """
    path = YATE / "editorconfig.py"
    assert path.exists()
    assert layer_rank("editorconfig.py") == 0
    forbidden = (
        "yate.editor",
        "yate.app",
        "yate.session",
        "yate.editor_components",
        "yate.flows",
    )
    assert not any(
        module.startswith(forbidden) for module in yate_imports(path)
    ), path
    tree = parsed_tree(path)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            assert not (
                node.module == "textual" or node.module.startswith("textual.")
            ), node.module
    assert not protocol_classes(path)
    assert "TYPE_CHECKING" not in path.read_text(encoding="utf-8")
    assert any_annotation_symbols(path) == set()
