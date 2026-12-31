"""Shared constants, frozen registries and AST helpers for the architecture guards.

The guards themselves are split by rule family across ``test_protocols``,
``test_dependencies``, ``test_widgets``, ``test_limits``, ``test_docs`` and
``test_keys``.  This module carries the single source of truth they share:
the layer map, frozen exemption registries and the AST readers behind them,
so each guard file stays readable and the registries have one home.
"""

from __future__ import annotations
import ast
import importlib.util
import io
import re
import tokenize
from pathlib import Path

PROJECT: Path = Path(__file__).resolve().parent.parent.parent


YATE: Path = PROJECT / "yate"


RULES: Path = PROJECT / "docs" / "architecture" / "boundaries.md"


_SELF: Path = Path(__file__).resolve()
#: The guard package itself: the guards never scan their own sources.
_GUARD_DIR: Path = _SELF.parent


APP_IMPORTERS_ALLOWED: set[str] = {"cli.py"}


UPWARD_MODULES: tuple[str, ...] = ("yate.editor", "yate.app")


ALLOWED_PROTOCOLS: dict[str, set[str]] = {
    "editor_components/view.py": {"PaneRegistry"},
    "editor_syntax/engine.py": {"SyntaxBackend"},
    "editor_syntax/ts_backend/backend.py": {"_TsPoint", "_TsNode"},
}


LAYER_RANKS: tuple[tuple[str, int], ...] = (
    ("app.py", 4),
    ("cli.py", 4),
    ("__main__.py", 4),
    ("editor.py", 3),
    ("editor_compose.py", 3),
    ("editor_dispatch.py", 3),
    ("actions.py", 3),
    ("commands.py", 3),
    ("diagnostics.py", 3),
    ("flows/", 3),
    ("services/extensions/", 3),
    ("editor_components/", 2),
    ("session.py", 1),
    ("registries.py", 1),
    # Pure prompt-completion computation consumes both L1 models above and
    # the L0 workspace service; rank 1 keeps those edges same-layer/downward.
    ("cmdline_completions.py", 1),
    # L1 persistence model: imports yate.session (same layer); unlisted
    # modules rank L0, which would misjudge that import as upward.
    ("session_snapshot.py", 1),
    ("editorconfig.py", 0),
    ("keymaps/keys.py", 0),
    ("keymaps/", 1),
)


UPWARD_EDGES_FROZEN: frozenset[str] = frozenset()


UI_FREE_PACKAGES: tuple[str, ...] = (
    "keymaps",
    "services",
    "keyproto",
    "editor_sprites",
    "editor_core",
)


UI_FREE_FILES: tuple[str, ...] = (
    "session.py",
    "registries.py",
    "config.py",
    "yaterc.py",
    "yaterc_options.py",
    "dist_meta.py",
    "session_snapshot.py",
    "editorconfig.py",
)


UI_FROZEN_FILES: dict[str, set[str]] = {
    "app.py": {
        "yate.editor_components.screensaver",
        "yate.editor_components.theme",
    },
    "cli.py": {
        "yate.editor_components.manual",
        "yate.editor_components.theme",
    },
    "diagnostics.py": {
        "yate.editor_components.theme",
    },
    "editor.py": {
        "yate.editor_components.canvas_screen",
        "yate.editor_components.chrome",
        "yate.editor_components.commandline",
        "yate.editor_components.completion",
        "yate.editor_components.explorer",
        "yate.editor_components.hover_popup",
        "yate.editor_components.panes",
        "yate.editor_components.quickfix_panel",
        "yate.editor_components.statusbar",
        "yate.editor_components.terminal",
        "yate.editor_components.theme",
        "yate.editor_components.view",
        "yate.editor_components.welcome",
        "yate.editor_components.whichkey",
        "yate.editor_components.worker_spawn",
    },
    "editor_compose.py": {
        "yate.editor_components.chrome",
        "yate.editor_components.commandline",
        "yate.editor_components.completion",
        "yate.editor_components.explorer",
        "yate.editor_components.hover_popup",
        "yate.editor_components.lsp_chooser",
        "yate.editor_components.modals",
        "yate.editor_components.panes",
        "yate.editor_components.quickfix_panel",
        "yate.editor_components.statusbar",
        "yate.editor_components.terminal",
        "yate.editor_components.whichkey",
        "yate.editor_components.worker_spawn",
    },
    "editor_dispatch.py": {
        "yate.editor_components.terminal",
        "yate.editor_components.view",
    },
    "flows/window_flows.py": {
        "yate.editor_components.commandline",
        "yate.editor_components.panes",
    },
    "flows/completion_flows.py": {
        "yate.editor_components.commandline",
        "yate.editor_components.completion",
        "yate.editor_components.view",
        "yate.editor_components.panes",
    },
    "flows/hover_flows.py": {
        "yate.editor_components.hover_popup",
        "yate.editor_components.panes",
    },
    "flows/lsp_sync.py": {
        "yate.editor_components.commandline",
        "yate.editor_components.panes",
        "yate.editor_components.statusbar",
    },
    "flows/mouse_flows.py": {
        "yate.editor_components.view",
    },
    "flows/overlay_flows.py": {
        "yate.editor_components.commandline",
        "yate.editor_components.diff.screen",
        "yate.editor_components.find_replace",
        "yate.editor_components.hexview",
        "yate.editor_components.manual",
        "yate.editor_components.modals",
        "yate.editor_components.palette",
        "yate.editor_components.screensaver",
    },
    "flows/navigation_flows.py": {
        "yate.editor_components.marks_palette",
        "yate.editor_components.panes",
    },
    "flows/prompt_flows.py": {
        "yate.editor_components.commandline",
        "yate.editor_components.panes",
    },
    "flows/file_manager_flows.py": {
        "yate.editor_components.file_manager.screen",
    },
}


UI_FROZEN_REPAYMENT: dict[str, str] = {
    "app.py": (
        "L4 shell lifecycle: theme preload and the screensaver mount are "
        "shell-owned hooks (R13); repayment is 'by design, none' and is "
        "reviewed per wave -- the shell must not grow more widget imports"
    ),
    "cli.py": (
        "startup bootstrap opens the manual screen and preloads themes "
        "before the app exists; repay by injecting both as L4 bootstrap "
        "callables in a follow-up wave"
    ),
    "diagnostics.py": (
        "read-only theme state in the --diag report; repay by carrying a "
        "theme snapshot inside DiagnosticsInput so the report stops "
        "importing the widget package"
    ),
    "editor.py": (
        "L3 assembly root constructs and wires the widget tree; these are "
        "construction-time handles by design (R9 id ownership); reduce "
        "only, no growth"
    ),
    "editor_compose.py": (
        "assembly factories construct the widget tree (factory-time "
        "constructors); repayment would need a view-factory layer, "
        "rejected with the thin-delegate verdict; reduce only"
    ),
    "editor_dispatch.py": (
        "dispatch routes key and mouse events into the terminal and view "
        "widgets; repay by moving the hit-test and terminal-toggle verbs "
        "behind injected callables in a follow-up wave"
    ),
    "flows/window_flows.py": (
        "repay with plan-h-style verb seams (follow-up wave, not yet "
        "scheduled): PaneManager/PromptBar appear only as "
        "injected-collaborator annotations; replace them with the callable "
        "verbs editor.py already passes in and drop both widget imports"
    ),
    "flows/completion_flows.py": (
        "by design the completion UI orchestrator, but repay partially: "
        "buffer_completions and the row-word cache moved to L0 "
        "yate.editor_core.completion (2026-12-22); the remaining "
        "CompletionPopup/EditorView handles become injected verbs in a "
        "follow-up wave (plan-h landed without touching this key)"
    ),
    "flows/hover_flows.py": (
        "repay with plan-h-style verb seams (follow-up wave, not yet "
        "scheduled): HoverPopup arrives as an injected "
        "annotation only; show/hide/position verbs injected by editor.py "
        "replace the widget import"
    ),
    "flows/lsp_sync.py": (
        "repay with plan-h-style verb seams (follow-up wave, not yet "
        "scheduled): status_bar/prompt/panes are annotation-only "
        "injected collaborators; route the updates through the callable "
        "verbs editor.py owns and drop the three widget imports"
    ),
    "flows/mouse_flows.py": (
        "repay with plan-h-style verb seams (follow-up wave, not yet "
        "scheduled): the flow makes real buffer-cursor and hit-test calls "
        "on the view, so the annotation is not the coupling; the "
        "LEFT_BUTTON-to-keyproto relocation was re-assessed and dropped "
        "(the constant describes Textual mouse-button indexing, keyproto "
        "owns the key-chord model)"
    ),
    "flows/overlay_flows.py": (
        "by design: this flow IS the overlay UI orchestrator (screens are "
        "its domain); exit = none, reviewed per wave"
    ),
    "flows/navigation_flows.py": (
        "repay with plan-h-style verb seams (follow-up wave, not yet "
        "scheduled): marks/jumps row widgets are constructed "
        "here; move the row models to L1 session data and the screens "
        "behind an injected factory verb, keeping only data imports"
    ),
    "flows/prompt_flows.py": (
        "repay with plan-h-style verb seams (follow-up wave, not yet "
        "scheduled): PromptBar/PaneManager are annotation-only "
        "injected collaborators; the prompt verbs already flow through "
        "editor.py, so the widget imports can be dropped"
    ),
    "flows/file_manager_flows.py": (
        "partially repaid 2026-12-22: explorer / prompt handles became "
        "injected verbs (refresh_tree / idle); the remaining screen "
        "coupling is real -- the flow constructs, retains and repaints the "
        "screen (git colors) -- so it stays frozen until a follow-up wave "
        "splits screen ownership"
    ),
}


EXTENSION_SUBMODULES: tuple[str, ...] = (
    "yate.services.extensions.api",
    "yate.services.extensions.bridges",
    "yate.services.extensions.loader",
    "yate.services.extensions.lua",
)


EXTENSION_FORMER_MODULES: tuple[str, ...] = (
    "extension_api.py",
    "extension_bridges.py",
    "extension_loader.py",
)


EXTENSION_FACADE_NAMES: tuple[str, ...] = (
    "AnyCallback",
    "CommandDecorator",
    "ExtensionAPI",
    "ExtensionContext",
    "ExtensionLoader",
    "HighlightExtensionBridge",
    "LoadedExtension",
    "LspExtensionBridge",
    "RollbackHook",
    "SpriteExtensionBridge",
    "StatusSegment",
    "SyntaxExtensionBridge",
    "TeardownHook",
    "load_startup_extensions",
)


EDITOR_FORBIDDEN_IMPORTS: tuple[str, ...] = ("yate.actions", "yate.commands")


BUILTIN_TABLE_MODULES: tuple[str, ...] = ("yate.actions", "yate.commands")


BANNED_SUFFIXES: tuple[str, ...] = ("Feature", "Host", "Ops", "Delegate", "Controller")


BANNED_SUFFIX_WHITELIST: set[str] = {"PaneHost"}


BANNED_NAMES: set[str] = {"AppProtocol"}


MAX_SOURCE_LINES: int = 800


SIZE_EXEMPT_FILES: frozenset[str] = frozenset({
    "keymaps/vim.py",
    "editor_components/file_manager/screen.py",
    "editor_components/view.py",
    "editor_core/buffer.py",
    "editor_syntax/langdefs.py",
    "editor_lsp/manager.py",
    "editor.py",
    "commands.py",
})


SIZE_EXEMPT_LINE_COUNTS: dict[str, int] = {
    "keymaps/vim.py": 1771,
    "editor_components/file_manager/screen.py": 1062,
    "editor_components/view.py": 989,
    "editor_core/buffer.py": 1591,
    "editor_syntax/langdefs.py": 841,
    "editor_lsp/manager.py": 1007,
    "editor.py": 1030,
    "commands.py": 983,
}


SIZE_EXEMPT_BUDGETS: dict[str, int] = {
    "keymaps/vim.py": 1821,
    "editor_components/file_manager/screen.py": 1112,
    "editor_components/view.py": 1039,
    "editor_core/buffer.py": 1641,
    "editor_syntax/langdefs.py": 891,
    "editor_lsp/manager.py": 1057,
    "editor.py": 1030,
    "commands.py": 1033,
}


MAX_FUNCTION_LINES: int = 120


FUNC_EXEMPT: dict[str, str] = {
    "yate/keymaps/vim.py::VimKeymap._handle_normal": (
        "modal dispatch state machine: one branch per pending operator and "
        "motion; splitting scatters the pending-count/register protocol"
    ),
    "yate/cli.py::main": (
        "CLI front door: ordered startup and teardown steps; splitting "
        "hides the single-entry lifecycle"
    ),
    "yate/editor_components/view.py::EditorView.render_line": (
        "single-row renderer: one pass over gutters, marks, syntax and "
        "selection; splitting per segment recomputes shared row state"
    ),
    "yate/cli.py::build_parser": (
        "declarative argparse table; splitting per flag group adds "
        "indirection without reducing branching"
    ),
    "yate/keymaps/vim.py::VimKeymap._handle_visual": (
        "visual-mode counterpart of _handle_normal: same pending-operator "
        "protocol, split alongside it or not at all"
    ),
    "yate/editor_compose.py::_build_pane_flows": (
        "pane-stack assembly factory: construction order is data pinned by "
        "ASSEMBLY_STEPS; splitting reorders the frozen sequence"
    ),
    "tools/pack/wiki/translate.py::_translate_pending": (
        "translation batch orchestrator: one queue/publish loop; splitting "
        "breaks the interrupt-safe publish contract"
    ),
    "tools/pack/wiki/run.py::run": (
        "wiki pipeline: ordered collect/lint/translate/publish stages "
        "sharing one repository state"
    ),
    "yate/editor_components/statusbar.py::StatusBar.refresh_status": (
        "one status-row composition pass over segments and providers; "
        "splitting recomputes the same flattened row"
    ),
    "yate/editor_lsp/diff.py::build_change_patches": (
        "text-edit to patch conversion: one positional walk sharing an "
        "offset cursor; splitting loses the shared cursor"
    ),
    "tools/changelog/cli.py::generate": (
        "changelog generator: one ordered render/validate/write pass over "
        "version sections"
    ),
    "yate/editor_syntax/regex_backend.py::_tokenize_code_line": (
        "regex tokenizer sweep: one priority-ordered match loop; splitting "
        "changes precedence semantics"
    ),
    "yate/editor_dispatch.py::_handle_key": (
        "key dispatch ladder: ordered fall-through contract (R10); "
        "splitting hides the precedence"
    ),
    "yate/keyproto/driver_windows.py::ChordEventMonitor.run": (
        "Windows input loop: one blocking read/parse/emit cycle tied to the "
        "driver thread lifetime"
    ),
    "yate/keymaps/vim.py::VimKeymap.build_bindings": (
        "declarative vim key table; splitting the table breaks the "
        "single-source keymap shape"
    ),
    "yate/flows/lsp_navigation_flows.py::LspNavigationFlows._apply_workspace_edit": (
        "workspace-edit application: ordered open/apply/save loop sharing "
        "one edited-document set"
    ),
    "yate/editor_components/highlighting.py::HighlightMixin._rebuild_tokens_on_edit": (
        "incremental token rebuild: one dirty-range pass sharing caches; "
        "splitting duplicates invalidation"
    ),
    "tools/pack/zip_dist.py::archive_stage": (
        "archive writer: one walk/hash/write pass sharing the checksum "
        "accumulator"
    ),
    "yate/editor_compose.py::_build_shell_flows_and_late_bindings": (
        "late-binding assembly step: order pinned by ASSEMBLY_STEPS and "
        "mutual wiring"
    ),
    "yate/editor_core/document.py::Document.save": (
        "save pipeline: encode/atomic-write/notify in one transaction; "
        "splitting breaks the single failure boundary"
    ),
    "tools/pack/cli.py::build_parser": (
        "declarative argparse table; splitting per subcommand adds "
        "indirection without reducing branching"
    ),
}


NEAR_THRESHOLD_LINES: int = 720


BANNED_COMMENT_RANGES: tuple[tuple[int, int], ...] = (
    (0x00A7, 0x00A7),  # section sign
    (0x00B0, 0x00B0),  # degree sign
    (0x3000, 0x303F),  # CJK punctuation
    (0x4E00, 0x9FFF),  # CJK unified ideographs
    (0xFF00, 0xFFEF),  # fullwidth and halfwidth forms
)


NON_ASCII_COMMENT_EXEMPT: frozenset[tuple[str, str]] = frozenset({
    # Quotes the rule number it enforces: "python-coding-style.md 4.5".
    ("tests/tools/test_pack_spec.py", "_returned_call"),
    # Same shape: quotes a PyInstaller upstream reference plus a rule cite.
    (
        "tests/tools/test_pack_spec.py",
        "test_contents_dirname_when_onefolder_spec_parsed_"
        "is_a_cross_platform_runtime_dir",
    ),
    # Documents the zh changelog marker it emits -- a product string, not prose.
    ("tools/changelog/__init__.py", "<module>"),
    # Cites the frozen changelog plan section it implements.
    ("tools/changelog/segments.py", "<module>"),
    # Module-level registry comment citing the plan section it follows.
    ("yate/editor_sprites/characters.py", "<module>:62"),
})


HOME_PATH_PATTERN: re.Pattern[str] = re.compile(
    r"(?:/home/[^/\s\"']+|/Users/[^/\s\"']+|[A-Za-z]:[\\/]+Users[\\/]+[^\\\s\"']+)"
)


URL_PATTERN: re.Pattern[str] = re.compile(r"https?://\S+")


HOME_PATH_EXEMPT: frozenset[tuple[str, int]] = frozenset()


SCROLLABLE_BASES: frozenset[str] = frozenset({
    "ScrollView",
    "VerticalScroll",
    "HorizontalScroll",
    "ScrollableContainer",
    "Tree",
    "RichLog",
    "ListView",
})


SCROLLBAR_EXEMPT: frozenset[str] = frozenset()


def banned_comment_chars(text: str) -> list[str]:
    """Characters of *text* that misc-rules section 4 bans, as ``U+XXXX``."""
    out: list[str] = []
    for char in text:
        code = ord(char)
        if any(low <= code <= high for low, high in BANNED_COMMENT_RANGES):
            out.append(f"U+{code:04X}")
    return out


PRINT_EXEMPT_SITES: dict[str, frozenset[str]] = {
    "cli.py": frozenset({"main", "_manage_extensions"}),
    "diagnostics.py": frozenset({"print_report"}),
    "logs.py": frozenset({"warn"}),
}


def python_files() -> list[Path]:
    """Every project Python file (yate + tests + tools), excluding the guards."""
    out: list[Path] = []
    for base in (YATE, PROJECT / "tests", PROJECT / "tools"):
        out.extend(
            p for p in base.rglob("*.py")
            if "__pycache__" not in p.parts and p.parent != _GUARD_DIR
        )
    return out


def template_files() -> list[Path]:
    """The Python templates shipped in the package (``*.py.example``).

    ``misc-rules.md`` section 4 binds the shipped example templates to the
    same English-comment rule as the code they teach, so the ASCII guard
    scans them with the same machinery.
    """
    return [p for p in YATE.rglob("*.py.example") if "__pycache__" not in p.parts]


def yate_files() -> list[Path]:
    """Every ``yate/`` Python file."""
    return [
        p for p in YATE.rglob("*.py")
        if "__pycache__" not in p.parts
    ]


def yate_imports(path: Path) -> list[str]:
    """Every ``yate.*`` module *path* imports, at any nesting depth."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            if node.module == "yate" or node.module.startswith("yate."):
                out.append(node.module)
        elif isinstance(node, ast.Import):
            out.extend(a.name for a in node.names if a.name.startswith("yate"))
    return out


def layer_rank(rel: str) -> int:
    """Rank a ``yate/``-relative path; unlisted modules default to L0."""
    for prefix, rank in LAYER_RANKS:
        if rel.startswith(prefix):
            return rank
    return 0


def ranked_target(module: str) -> str | None:
    """Resolve a ``yate.x.y`` import to its ``yate/``-relative file path."""
    parts = module.split(".")[1:]
    while parts:
        rel = "/".join(parts)
        if (YATE / f"{rel}.py").is_file():
            return f"{rel}.py"
        if (YATE / rel / "__init__.py").is_file():
            return f"{rel}/__init__.py"
        parts.pop()
    return None


def imports_upward(module: str) -> bool:
    """Whether *module* is ``yate.editor`` / ``yate.app`` or a submodule."""
    return any(
        module == target or module.startswith(target + ".")
        for target in UPWARD_MODULES
    )


def protocol_classes(path: Path) -> set[str]:
    """Names of every class in *path* whose bases include ``Protocol`` (R2)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for base in node.bases:
            name = base.id if isinstance(base, ast.Name) else ""
            if name == "Protocol":
                out.add(node.name)
    return out


def identifiers(path: Path) -> set[str]:
    """Every identifier *name* defined or referenced in a module (R7)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            out.add(node.id)
        elif isinstance(node, ast.Attribute):
            out.add(node.attr)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(node.name)
        elif isinstance(node, ast.arg):
            out.add(node.arg)
        elif isinstance(node, ast.alias):
            out.add(node.name.rsplit(".", 1)[-1])
    return out


def _is_callable_spelling(node: ast.expr) -> bool:
    """Whether *node* is spelled ``Callable``, bare or module-qualified."""
    if isinstance(node, ast.Name):
        return node.id == "Callable"
    if isinstance(node, ast.Attribute):
        return node.attr == "Callable"
    return False


def _is_callable_annotation(node: ast.expr) -> bool:
    """Whether *node* *is* a ``Callable[...]``, optionally unioned with ``None``.

    Only the top level counts, on purpose: ``dict[str, Callable[...]]`` is a
    data table whose *elements* are callbacks, not an alias definition, and it
    reads fine inline (plan rule R-C).  Tuples and lists *are* unpacked, so the
    ``X, Y = Callable[...], Callable[...]`` unpacking form cannot slip through.
    A quoted forward reference counts as a mention -- the fix is the same
    either way (give it a name); :func:`assigns_callable_alias` keeps that
    heuristic out of plain values, where a string is only a string.
    """
    if isinstance(node, ast.Subscript):
        return _is_callable_spelling(node.value)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _is_callable_annotation(node.left) or _is_callable_annotation(node.right)
    if isinstance(node, (ast.Tuple, ast.List)):
        return any(_is_callable_annotation(element) for element in node.elts)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return "Callable[" in node.value
    return False


def assigns_callable_alias(node: ast.Assign | ast.AnnAssign) -> bool:
    """Whether *node* defines a callback alias the pre-PEP-695 way.

    Both spellings count: ``X = Callable[...]`` and ``X: Callable[...] = ...``.
    A bare declaration without a value -- a dataclass field such as
    ``message: Callable[[str], None]`` -- is not an alias definition and stays
    allowed; give it a named alias or keep the inline shape.

    A plain string *value* is never an alias: with postponed annotations only
    the annotation may be a quoted reference, so a module-level
    ``DOC = "call it Callable[[int], None]"`` stays prose (PR !62 review M1).
    """
    if isinstance(node, ast.AnnAssign):
        if node.value is None:
            return False
        return _is_callable_annotation(node.annotation)
    value = node.value
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return False
    return _is_callable_annotation(value)


def alias_binding_statements(body: list[ast.stmt]) -> list[ast.Assign | ast.AnnAssign]:
    """Module-level and class-level assignments, descending into ``if`` / ``try``.

    Function and method bodies are instance state (``self._hook:
    Callable[...] = None``), not alias definitions, so the walk stops at their
    boundary: a one-off callback attribute whose name already says what it is
    has nothing to gain from an alias.
    """
    out: list[ast.Assign | ast.AnnAssign] = []
    for node in body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            out.append(node)
        elif isinstance(node, ast.ClassDef):
            out.extend(alias_binding_statements(node.body))
        elif isinstance(node, (ast.If, ast.While)):
            out.extend(alias_binding_statements(node.body))
            out.extend(alias_binding_statements(node.orelse))
        elif isinstance(node, ast.Try):
            out.extend(alias_binding_statements(node.body))
            for handler in node.handlers:
                out.extend(alias_binding_statements(handler.body))
            out.extend(alias_binding_statements(node.orelse))
            out.extend(alias_binding_statements(node.finalbody))
    return out


def widget_imports(path: Path) -> set[str]:
    """Every ``yate.editor_components`` module *path* imports, aliases expanded.

    ``from yate.editor_components import theme`` names the submodule in the
    alias, not in ``node.module``, so the plain ``yate_imports`` reader
    would report the bare package and hide which widget module is coupled.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            if node.module == "yate.editor_components":
                out.update(
                    f"yate.editor_components.{alias.name}" for alias in node.names
                )
            elif node.module.startswith("yate.editor_components."):
                out.add(node.module)
        elif isinstance(node, ast.Import):
            out.update(
                alias.name
                for alias in node.names
                if alias.name.startswith("yate.editor_components")
            )
    return out


def source_files() -> list[Path]:
    """Product sources (``yate/`` + ``tools/``), excluding this file.

    ``tests/`` are deliberately not size-guarded (readability over
    uniformity, and the A11 threshold was always a product-source rule).
    """
    out: list[Path] = []
    for base in (YATE, PROJECT / "tools"):
        out.extend(
            p for p in base.rglob("*.py")
            if "__pycache__" not in p.parts and p != _SELF
        )
    return out


def size_exemption_violations() -> list[str]:
    """Return the unregistered oversized source files, as ``key: lines``.

    Shared with the macro-wiring sync test so that test can call the guard
    in-process instead of nesting a pytest subprocess (which broke under
    parallel coverage collection).
    """
    violations: list[str] = []
    for path in source_files():
        base = YATE if YATE in path.parents else PROJECT
        key = path.relative_to(base).as_posix()
        if key in SIZE_EXEMPT_FILES:
            continue
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines > MAX_SOURCE_LINES:
            violations.append(f"{key}: {lines}")
    return violations


def _function_span(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Line span of *node* (both bounds come from the parsed source)."""
    assert node.end_lineno is not None
    return node.end_lineno - node.lineno + 1


def long_functions(path: Path) -> list[tuple[str, int]]:
    """Names and spans of module-level functions and class methods."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: list[tuple[str, int]] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            out.append((node.name, _function_span(node)))
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                    out.append((f"{node.name}.{item.name}", _function_span(item)))
    return out


_README_ENTRY_RE: re.Pattern[str] = re.compile(r"^  ([A-Za-z_][\w]*)(\.py|/)\s+#")


def readme_layout_entries(text: str, heading: str) -> tuple[set[str], set[str]]:
    """Return the ``(module_files, package_dirs)`` entries under ``yate/``."""
    start = text.index(heading)
    fence = text.index("```", start)
    body = text[fence + 3 : text.index("```", fence + 3)]
    files: set[str] = set()
    dirs: set[str] = set()
    for line in body.splitlines():
        match = _README_ENTRY_RE.match(line)
        if match is None:
            continue
        target = files if match.group(2) == ".py" else dirs
        target.add(match.group(1) + match.group(2))
    return files, dirs


def readme_layout_violations(text: str, heading: str) -> list[str]:
    """Return missing/extra ``yate/`` layout entries for one README block."""
    files, dirs = readme_layout_entries(text, heading)
    actual_files = {
        path.name for path in YATE.iterdir() if path.is_file() and path.suffix == ".py"
    }
    actual_dirs = {
        path.name + "/"
        for path in YATE.iterdir()
        if path.is_dir() and path.name != "__pycache__"
    }
    missing = sorted((actual_files - files) | (actual_dirs - dirs))
    extra = sorted((files - actual_files) | (dirs - actual_dirs))
    violations: list[str] = []
    if missing:
        violations.append(f"{heading}: unlisted yate entries: {missing}")
    if extra:
        violations.append(f"{heading}: listed entries missing on disk: {extra}")
    return violations


RULE_LINE_ANCHOR_RE: re.Pattern[str] = re.compile(r"\b[\w/]+\.py:\d+")


LOG_LEVEL_METHODS: set[str] = {"debug", "info", "warning", "error", "exception", "critical"}


def fstring_log_calls(path: Path) -> list[int]:
    """Line numbers of ``log.<level>(f"...")`` calls in *path* (style 4.6)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr in LOG_LEVEL_METHODS):
            continue
        if not (isinstance(func.value, ast.Name) and func.value.id == "log"):
            continue
        if node.args and isinstance(node.args[0], ast.JoinedStr):
            out.append(node.lineno)
    return out


_PARSE_CACHE: dict[tuple[Path, float], ast.Module] = {}


def parsed_tree(path: Path) -> ast.Module:
    """Parse *path* once per (path, mtime) for the whole test session."""
    key = (path, path.stat().st_mtime)
    tree = _PARSE_CACHE.get(key)
    if tree is None:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        _PARSE_CACHE[key] = tree
    return tree


#: Guards whose tests are indexed by another rule row (57) instead of owning
#: a row of their own in the rule-text table.
_NON_TABLE_GUARDS: frozenset[str] = frozenset({"test_worker_spawn_gate.py"})


def collected_guard_names() -> set[str]:
    """Every ``test_*`` name in the guard package (table-indexed files only)."""
    names: set[str] = set()
    for path in sorted(_GUARD_DIR.glob("test_*.py")):
        if path.name in _NON_TABLE_GUARDS:
            continue
        for item in parsed_tree(path).body:
            if isinstance(item, ast.FunctionDef) and item.name.startswith("test_"):
                names.add(item.name)
    return names


def module_imports(path: Path) -> set[str]:
    """Every module *path* imports (stdlib, third-party, project)."""
    tree = parsed_tree(path)
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            out.add(node.module)
        elif isinstance(node, ast.Import):
            out.update(alias.name for alias in node.names)
    return out


def devtools_log_accesses(path: Path) -> list[str]:
    """``self.log`` / ``self.app.log`` attribute accesses in *path* (R12).

    AST-based so a docstring or comment that merely mentions the devtools
    channel does not false-positive.
    """
    tree = parsed_tree(path)
    out: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute) or node.attr != "log":
            continue
        value = node.value
        if isinstance(value, ast.Name) and value.id == "self":
            out.append("self.log")
        elif (
            isinstance(value, ast.Attribute)
            and value.attr == "app"
            and isinstance(value.value, ast.Name)
            and value.value.id == "self"
        ):
            out.append("self.app.log")
    return out


def _stringified_imprecise(annotation: ast.expr) -> bool:
    """Whether *annotation* is (or embeds) a stringified ``App[Any]``.

    Quoted forward references parse as plain ``Constant`` strings, so they
    hide the subscript from the ``Subscript`` branch of the guard.  The
    check is a substring match (2026-10-09 closure sweep, legacy-issues
    2026-10-01 trade-off #2) so nested stringified forms such as
    ``"list[App[Any]]"`` are caught too, not just the bare top-level ones.
    """
    return (
        isinstance(annotation, ast.Constant)
        and isinstance(annotation.value, str)
        and ("App[Any]" in annotation.value or "App[object]" in annotation.value)
    )


def imprecise_app_annotations(path: Path) -> list[int]:
    """Line numbers of ``App[Any]`` / ``App[object]`` subscripts in *path*.

    AST-based so docstrings mentioning the shapes do not false-positive.
    ``App[None]`` (the shell's precise message type) is the only allowed
    ``App`` subscript.  Matches the bare (``App[...]``) and qualified
    (``textual.app.App[...]``) spellings plus stringified forward
    references at the variable-annotation, parameter and return positions.
    """
    tree = parsed_tree(path)
    out: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript):
            value = node.value
            named = (isinstance(value, ast.Name) and value.id == "App") or (
                isinstance(value, ast.Attribute) and value.attr == "App"
            )
            if not named:
                continue
            subscript = node.slice
            if isinstance(subscript, ast.Name) and subscript.id in ("Any", "object"):
                out.append(node.lineno)
            elif _stringified_imprecise(subscript):
                out.append(node.lineno)
        elif isinstance(node, ast.AnnAssign):
            if _stringified_imprecise(node.annotation):
                out.append(node.lineno)
        elif isinstance(node, ast.arg):
            if node.annotation is not None and _stringified_imprecise(node.annotation):
                out.append(node.lineno)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.returns is not None and _stringified_imprecise(node.returns):
                out.append(node.lineno)
    return out


def _stringified_imprecise_screen(annotation: ast.expr) -> bool:
    """Whether *annotation* is (or embeds) a stringified ``Screen[Any]``.

    Same rationale as :func:`_stringified_imprecise`: quoted forward
    references parse as plain ``Constant`` strings and would otherwise hide
    the subscript from the ``Subscript`` branch of the guard.  The substring
    match also catches nested forms such as ``"Callable[[], Screen[object]]"``.
    """
    return (
        isinstance(annotation, ast.Constant)
        and isinstance(annotation.value, str)
        and (
            "Screen[Any]" in annotation.value
            or "Screen[object]" in annotation.value
        )
    )


def imprecise_screen_annotations(path: Path) -> list[int]:
    """Line numbers of ``Screen[object]`` / ``Screen[Any]`` subscripts in *path*.

    AST-based so docstrings mentioning the shapes do not false-positive.
    ``Screen[None]`` (the result type of every yate overlay -- they are all
    ``ModalScreen[None]``) is the only allowed ``Screen`` subscript.  Matches
    the bare (``Screen[...]``) and qualified (``textual.screen.Screen[...]``)
    spellings plus stringified forward references at the variable-annotation,
    parameter and return positions.
    """
    tree = parsed_tree(path)
    out: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript):
            value = node.value
            named = (isinstance(value, ast.Name) and value.id == "Screen") or (
                isinstance(value, ast.Attribute) and value.attr == "Screen"
            )
            if not named:
                continue
            subscript = node.slice
            if isinstance(subscript, ast.Name) and subscript.id in ("Any", "object"):
                out.append(node.lineno)
            elif _stringified_imprecise_screen(subscript):
                out.append(node.lineno)
        elif isinstance(node, ast.AnnAssign):
            if _stringified_imprecise_screen(node.annotation):
                out.append(node.lineno)
        elif isinstance(node, ast.arg):
            if node.annotation is not None and _stringified_imprecise_screen(
                node.annotation
            ):
                out.append(node.lineno)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.returns is not None and _stringified_imprecise_screen(
                node.returns
            ):
                out.append(node.lineno)
    return out


def self_app_accesses(path: Path) -> list[int]:
    """Line numbers of ``self.app`` attribute chains in *path*.

    AST-based so a docstring that merely mentions the handle does not
    false-positive (same rationale as the R12 devtools guard).
    """
    tree = parsed_tree(path)
    out: list[int] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and node.attr == "app"
            and isinstance(node.value, ast.Name)
            and node.value.id == "self"
        ):
            out.append(node.lineno)
    return out


WORKER_SPAWN_LEGACY_SITES: dict[str, int] = {
    "app.py": 1,
    "commands.py": 1,
    "editor.py": 1,
    "editor_components/worker_spawn.py": 2,
}


def bare_run_worker_calls(path: Path) -> int:
    """Count ``.run_worker(...)`` *calls* in one module.

    Passing the method as an injected verb (``spawn=ed.app.run_worker`` in
    ``editor_compose.py``) is an attribute reference, not a call, so it is
    naturally excluded -- those sites are the gated path.
    """
    tree = parsed_tree(path)
    return sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "run_worker"
    )


R9_SHELL_CSS: str = "app.tcss"


R9_SHELL_COMPOSERS: tuple[str, ...] = ("editor.py", "editor_compose.py", "app.py")


def ids_in_source(text: str) -> set[str]:
    """Collect ``id="..."`` / ``id='...'`` widget-id literals from source."""
    return set(re.findall(r'id="([A-Za-z][\w-]*)"', text)) | set(
        re.findall(r"id='([A-Za-z][\w-]*)'", text)
    )


def tcss_ids(name: str) -> set[str]:
    """Collect ``#id`` selectors from one ``yate/resources`` stylesheet."""
    return set(re.findall(r"#([A-Za-z][\w-]*)", (YATE / "resources" / name).read_text(encoding="utf-8")))


FLOW_CTOR_PARAM_BUDGET = 14


def mouse_gate_and_forward_lines(source: str) -> tuple[int, int]:
    """Locate the mouse gate and the ``super().on_event`` forward by AST.

    Returns ``(gate_lineno, forward_lineno)`` of the two statements inside
    ``YateApp.on_event``.  m23: the previous guard compared substring
    indexes and its first ``support_mouse`` hit landed in the ``on_event``
    docstring, so the order check was always true; comparing statement
    line numbers restores its detection power.
    """
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if not (isinstance(node, ast.ClassDef) and node.name == "YateApp"):
            continue
        for item in node.body:
            if not (
                isinstance(item, ast.AsyncFunctionDef) and item.name == "on_event"
            ):
                continue
            gate = forward = None
            for stmt in ast.walk(item):
                if (
                    gate is None
                    and isinstance(stmt, ast.If)
                    and "support_mouse" in ast.dump(stmt.test)
                ):
                    gate = stmt.lineno
                if (
                    forward is None
                    and isinstance(stmt, ast.Expr)
                    and isinstance(stmt.value, ast.Await)
                    and isinstance(stmt.value.value, ast.Call)
                    and isinstance(stmt.value.value.func, ast.Attribute)
                    and stmt.value.value.func.attr == "on_event"
                ):
                    forward = stmt.lineno
            if gate is not None and forward is not None:
                return gate, forward
    raise AssertionError(
        "YateApp.on_event with a support_mouse gate and a super() forward not found"
    )


DRILLED_ON_EVENT_SOURCE: str = '''
class YateApp:
    """Negative drill (m23): the mouse gate moved after the forward."""

    async def on_event(self, event):
        await super().on_event(event)
        if not self.config.support_mouse and isinstance(event, events.MouseEvent):
            event.stop()
            event.prevent_default()
            return
'''


def docstring_site(node: ast.AST) -> tuple[int, str] | None:
    """``(lineno, owner name)`` of *node*'s docstring, or ``None``.

    The owner is the class / function name; a module docstring reports
    ``<module>``.  The line number comes from the docstring expression
    itself, not from *node*: ``ast.Module`` carries no ``lineno``, and
    pyright strict rejects the attribute access.
    """
    body = getattr(node, "body", None)
    if not body:
        return None
    first = body[0]
    if not (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)):
        return None
    name = getattr(node, "name", "<module>")
    return first.value.lineno, str(name)


def print_hosts(path: Path) -> list[tuple[int, str]]:
    """``(lineno, host function name)`` of every ``print()`` call in *path*.

    The host is the nearest enclosing ``def`` / ``async def``; a call at
    module scope reports ``<module>``.  AST-based so a docstring or comment
    that merely mentions ``print`` does not false-positive (same rationale
    as the R12 devtools guard).
    """
    tree = parsed_tree(path)
    hosts: dict[int, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            for inner in ast.walk(node):
                line = getattr(inner, "lineno", None)
                if line is not None:
                    hosts[line] = node.name
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "print"
        ):
            out.append((node.lineno, hosts.get(node.lineno, "<module>")))
    return out


_INTERNAL_ID_RE: re.Pattern[str] = re.compile(
    r"\bI[KL][A-Z0-9]{4,}\b|\bwave[- ][a-z]\b|\bplan-[a-z]\b"
    r"|\barch-audit\b|\barch-review\b|\bbig-module-split\b|\breview P\d+\b"
)


INTERNAL_ID_BUDGET: dict[str, int] = {
    "yate/app.py": 2,
    "yate/cli.py": 1,
    "yate/config.py": 3,
    "yate/diagnostics.py": 2,
    "yate/editor.py": 3,
    "yate/editor_components/cells.py": 3,
    "yate/editor_components/chrome.py": 3,
    "yate/editor_components/diff/pane.py": 3,
    "yate/editor_components/diff/screen.py": 3,
    "yate/editor_components/explorer.py": 3,
    "yate/editor_components/file_manager/keys.py": 2,
    "yate/editor_components/file_manager/screen.py": 1,
    "yate/editor_components/find_replace.py": 1,
    "yate/editor_components/hexview.py": 1,
    "yate/editor_components/highlighting.py": 3,
    "yate/editor_components/icons.py": 2,
    "yate/editor_components/manual.py": 2,
    "yate/editor_components/modals.py": 1,
    "yate/editor_components/palette.py": 2,
    "yate/editor_components/panes.py": 1,
    "yate/editor_components/preview.py": 4,
    "yate/editor_components/scrollbars.py": 2,
    "yate/editor_components/statusbar.py": 2,
    "yate/editor_components/theme/__init__.py": 3,
    "yate/editor_components/theme/files.py": 4,
    "yate/editor_components/theme/themes.py": 2,
    "yate/editor_components/view.py": 3,
    "yate/editor_components/welcome.py": 2,
    "yate/editor_components/worker_spawn.py": 1,
    "yate/editor_components/wrap_layout.py": 1,
    "yate/editor_compose.py": 12,
    "yate/editor_core/buffer.py": 1,
    "yate/editor_core/diff.py": 1,
    "yate/editor_dispatch.py": 2,
    "yate/editor_lsp/document_sync.py": 2,
    "yate/editor_lsp/parsing.py": 3,
    "yate/editor_lsp/requests.py": 3,
    "yate/editor_syntax/langdefs.py": 3,
    "yate/flows/__init__.py": 5,
    "yate/flows/document_flows.py": 8,
    "yate/flows/file_manager_flows.py": 1,
    "yate/flows/file_watch_flows.py": 3,
    "yate/flows/git_flows.py": 4,
    "yate/flows/lsp_navigation_flows.py": 7,
    "yate/flows/lsp_sync.py": 2,
    "yate/flows/navigation_flows.py": 3,
    "yate/flows/overlay_flows.py": 1,
    "yate/flows/quickfix_flows.py": 2,
    "yate/flows/session_flows.py": 4,
    "yate/flows/whichkey_flows.py": 1,
    "yate/keymaps/keys.py": 3,
    "yate/keymaps/vim.py": 3,
    "yate/keyproto/driver_windows.py": 2,
    "yate/keyproto/frames.py": 2,
    "yate/services/clipboard.py": 1,
    "yate/services/git.py": 1,
    "yate/services/yxp/__init__.py": 2,
    "yate/session.py": 1,
    "yate/yaterc.py": 2,
    "yate/yaterc_options.py": 4,
    "tools/changelog/gitdata.py": 1,
    "tools/pack/cli.py": 1,
    "tools/pack/wiki/publish.py": 1,
    "tools/pack/wiki/report.py": 2,
    "tools/pack/wiki/sources.py": 1,
    "tools/pack/wiki/translate.py": 1,
    "tools/smoke_test/scenarios/core.py": 1,
    "tools/smoke_test/scenarios/hexview.py": 1,
    "tools/smoke_test/scenarios/hover.py": 1,
    "tools/smoke_test/scenarios/modules.py": 1,
    "tools/smoke_test/scenarios/multi_cursor.py": 1,
    "tools/yxp/cli.py": 1,
}


def internal_id_sites(path: Path) -> int:
    """Count internal process markers in *path*'s comments and docstrings."""
    text = path.read_text(encoding="utf-8")
    count = 0
    for node in ast.walk(ast.parse(text)):
        if isinstance(
            node, ast.Module | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
        ):
            doc = ast.get_docstring(node, clean=False)
            if doc:
                count += len(_INTERNAL_ID_RE.findall(doc))
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.COMMENT:
                count += len(_INTERNAL_ID_RE.findall(token.string))
    except tokenize.TokenError:
        pass
    return count


def _keymap_binding_literals(fn: ast.FunctionDef) -> tuple[set[str], set[str]]:
    """``(referenced names, string literals)`` inside one ``build_bindings``."""
    names = {node.id for node in ast.walk(fn) if isinstance(node, ast.Name)}
    literals = {
        node.value
        for node in ast.walk(fn)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    return names, literals


def _load_keymap_class(file_name: str, class_name: str):
    """Execute ``keymaps/<file_name>`` from the located root, return its class.

    Loading through the module-level ``YATE`` instead of the import cache
    keeps the whole skeleton path-rooted, so the negative drill can point
    ``YATE`` at a stub tree and still exercise the runtime leg (M2).  The
    return type is inferred from the ``issubclass`` narrowing below: the
    ``Keymap`` import stays function-local so this module keeps zero
    module-level yate imports (import isolation).
    """
    from yate.keymaps.base import Keymap

    path = YATE / "keymaps" / file_name
    spec = importlib.util.spec_from_file_location(f"_keyguard_{path.stem}", path)
    assert spec is not None and spec.loader is not None, str(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cls: object = getattr(module, class_name)
    assert isinstance(cls, type) and issubclass(cls, Keymap), class_name
    return cls


def assert_shared_key_bindings(
    *,
    required: dict[str, frozenset[str]],
    forbidden: frozenset[str],
    runtime: tuple[tuple[str, str, str], ...],
    labels: tuple[tuple[str, str, str], ...] = (),
    keys_owned: frozenset[str] = frozenset(),
) -> None:
    """Shared skeleton of the key-drift guards (audit IL3XKW M2).

    *required* maps ``"vsc.py"`` / ``"vim.py"`` to the ``keymaps/keys.py``
    constant names their ``build_bindings`` must reference; *forbidden*
    lists raw literals neither table may spell; *runtime* is
    ``(keymap, key spec, action)`` triples resolved through
    :func:`parse_key`; *labels* optionally pins ``key_label`` per triple;
    *keys_owned* asserts module-level ``AnnAssign`` constants in
    ``keys.py``.  A one-sided edit fails the AST leg; a table that binds
    the shared constant to a different action fails the runtime leg.
    """
    from yate.keymaps.base import Keymap
    from yate.keymaps.keys import parse_key

    for name, constants in required.items():
        tree = ast.parse((YATE / "keymaps" / name).read_text(encoding="utf-8"))
        fn = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)
            and node.name == "build_bindings"
        )
        source_names, literals = _keymap_binding_literals(fn)
        for const in constants:
            assert const in source_names, (name, const)
        for literal in forbidden:
            assert literal not in literals, (name, literal)

    if keys_owned:
        keys_tree = ast.parse(
            (YATE / "keymaps" / "keys.py").read_text(encoding="utf-8")
        )
        module_names = {
            node.target.id
            for node in keys_tree.body
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
        }
        for const in keys_owned:
            assert const in module_names, const

    keymaps: dict[str, Keymap] = {
        "vsc": _load_keymap_class("vsc.py", "VscKeymap")(),
        "vim": _load_keymap_class("vim.py", "VimKeymap")(),
    }
    for which, spec, action in runtime:
        binding = keymaps[which].lookup(parse_key(spec))
        assert binding is not None, (which, spec)
        assert binding.action == action, (which, spec, action)
    for which, spec, label in labels:
        binding = keymaps[which].lookup(parse_key(spec))
        assert binding is not None, (which, spec)
        assert binding.key_label == label, (which, spec, label)


ANY_REGISTRY: dict[str, str] = {
    # N2 -- dynamic module handles and cross-layer opaque collaborators:
    # ``ModuleType.__getattr__`` returns ``Any`` anyway, and L0 must not
    # import the L2 Theme type (R4), so an explicit ``Any`` is the honest
    # spelling.
    "editor_syntax/ts_backend/languages.py#tree_sitter":
        "dynamic tree_sitter module handle; ModuleType.__getattr__ already yields Any",
    "editor_syntax/ts_backend/backend.py#_query_captures":
        "dynamic tree_sitter handles; ModuleType.__getattr__ already yields Any",
    "editor_syntax/ts_backend/backend.py#_tokens_from_tree":
        "dynamic tree_sitter tree handle; ModuleType.__getattr__ already yields Any",
    "editor_syntax/ts_backend/backend.py#_full":
        "dynamic tree_sitter module handle; ModuleType.__getattr__ already yields Any",
    "yaterc.py#ThemeRegistrar":
        "theme object travels opaquely; L0 config must not import the L2 Theme type (R4)",
    # N3 -- pass-through shells over evolving plugin APIs: enumerating
    # fields would pin the plugin surface inside the bridge, and ``object``
    # would make wrapped callback results unusable for plugins.
    "services/extensions/bridges/syntax_lsp.py#spec":
        "kwarg pass-through shell over LangSpec; enumerating fields would freeze the plugin API shape",
    "services/extensions/api.py#guarded":
        "extension callback pass-through shell; object would make wrapped results unusable",
}


def _contains_any_name(annotation: ast.expr | None) -> bool:
    """Whether *annotation* holds a bare or embedded ``Any``.

    Matches ``Name("Any")`` anywhere in the annotation subtree (so
    ``dict[str, Any]`` and ``Callable[[Any], None]`` both count) plus
    stringified forward references such as ``"list[Any]"`` -- under
    ``from __future__ import annotations`` those parse as plain ``Constant``
    strings and would otherwise hide from the AST walk (plan 10: the
    judgment must go through AST, never "the line contains Any", which
    would sweep strings and comments).
    """
    if annotation is None:
        return False
    for node in ast.walk(annotation):
        if isinstance(node, ast.Name) and node.id == "Any":
            return True
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and re.search(r"\bAny\b", node.value)
        ):
            return True
    return False


def any_annotation_symbols(path: Path) -> set[str]:
    """``<relative path>#<symbol>`` keys of ``Any`` annotation positions.

    Annotation positions: parameter annotations (including ``*args`` /
    ``**kwargs``), return annotations, variable annotations and PEP 695
    ``type`` alias values.  The key's symbol is the nearest enclosing
    function / class / alias name; a module-level annotation falls back to
    the assigned target's name.  Symbol granularity matches ``ANY_REGISTRY``:
    one registered symbol may hold several annotation positions (e.g. the
    ``ts`` handle and the return dict of ``_query_captures``).
    """
    rel = path.relative_to(YATE).as_posix()
    out: set[str] = set()

    def visit(node: ast.AST, scope: str | None) -> None:
        new_scope = scope
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            new_scope = node.name
        elif isinstance(node, ast.TypeAlias):
            new_scope = node.name.id
        key = f"{rel}#{new_scope or '<module>'}"
        if isinstance(node, ast.arg):
            if _contains_any_name(node.annotation):
                out.add(key)
        elif isinstance(node, ast.AnnAssign):
            if _contains_any_name(node.annotation):
                if new_scope is None and isinstance(node.target, ast.Name):
                    out.add(f"{rel}#{node.target.id}")
                else:
                    out.add(key)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _contains_any_name(node.returns):
                out.add(key)
        elif isinstance(node, ast.TypeAlias):
            if _contains_any_name(node.value):
                out.add(key)
        for child in ast.iter_child_nodes(node):
            visit(child, new_scope)

    visit(parsed_tree(path), None)
    return out


def all_any_annotation_keys() -> set[str]:
    """Every ``ANY_REGISTRY``-shaped key over all ``yate/`` source files."""
    hits: set[str] = set()
    for path in yate_files():
        hits |= any_annotation_symbols(path)
    return hits


TYPE_IGNORE_REGISTRY: dict[str, str] = {
    "editor_term/pty_proc.py#import-not-found": (
        "pyright analyzes as Windows (CI pins --pythonplatform Windows): "
        "fcntl/pty/signal/struct/termios of the POSIX branch are import-not-found"
    ),
    "editor_term/pty_proc.py#attr-defined": (
        "pyright analyzes as Windows: ctypes.WinDLL / ctypes.get_last_error "
        "are invisible to the analyzer on the POSIX analysis platform"
    ),
}


def type_ignore_sites() -> set[tuple[str, str]]:
    """``<relative path>#<code>`` pairs of every ``# type: ignore[...]``.

    Bare ``# type: ignore`` (no code) counts as its own pseudo-code so the
    untargeted form cannot sneak past the registry either.
    """
    hits: set[tuple[str, str]] = set()
    for path in YATE.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if "# type: ignore" not in line:
                continue
            code = "bare"
            match = re.search(r"# type: ignore\[([\w,\-\s]+)\]", line)
            if match:
                code = match.group(1).strip()
            hits.add((path.relative_to(YATE).as_posix(), code))
    return hits
