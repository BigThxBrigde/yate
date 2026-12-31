"""Architecture guards: the narrow-interface rules must not regress.

These tests enforce the boundaries documented in
``docs/architecture/boundaries.md`` (R1-R15) and
``.trae/documents/app-layering-refactoring-plans/overview.md`` (section 4,
"dependency rules (hard)"):

* **R1** ``YateApp`` is the composition root: only ``cli.py`` imports
  ``yate.app``.
* **R2** no one-size-fits-all ``AppProtocol``, no ``interfaces.py``, and no
  new ``Protocol`` class beyond the frozen whitelist.
* **R3** ``editor_components/*`` widgets never import ``yate.editor`` / ``yate.app``
  (they receive concrete collaborators or callbacks); the ``app_features``
  package deleted in Plan D stays deleted.
* **R4** the UI-free layers (``keymaps/*``, ``services/*``, ``session.py``,
  ``registries.py``, ``config.py``, ``yaterc.py``, ``yaterc_options.py``)
  never import ``editor_components``.  ``editor_core`` joined
  with the diff tool (wave-3): the L0 engine package (buffer / document /
  diff / ...) is scanned by the same UI-free guards.
* **R5** ``editor.py`` never imports the built-in tables ``actions.py`` /
  ``commands.py`` -- they import the editor, so the reverse is a cycle.
* **R6** no ``TYPE_CHECKING`` blocks; concrete objects replace type-only
  imports.
* **R11** the L3 collaborator modules that drive widgets
  (``flows/completion_flows.py`` / ``flows/lsp_sync.py`` /
  ``flows/shell_flows.py`` / ``flows/overlay_flows.py``
  / ``flows/prompt_flows.py``) keep that coupling frozen and never look
  upward.
* **Naming** (unnumbered guard, rules section 6): no ``*Feature`` / ``*Host``
  / ``*Ops`` / ``*Delegate`` identifiers and no ``AppProtocol``.  ``PaneHost``
  is a real Textual container widget (not a protocol / thin delegate) and is
  whitelisted.  UI flow modules are named by duty: ``*Flows`` for
  multi-step orchestration, verb names like ``LspSync`` for sync adapters;
  new ``*Controller`` names are banned.
* **Callback aliases** callback type aliases are PEP 695 ``type`` statements
  (``type OutputFn = Callable[[bytes], None]``), never ``X = Callable[...]``
  assignments and never ``typing.TypeAlias`` / ``TypeAliasType`` (issue
  IKJUWP): the statement form is lazily evaluated (it may name a class defined
  further down the module), reads as a declaration at the definition site, and
  the ``typing`` aliases add nothing on 3.12.  The guard covers module- and
  class-level bindings -- where aliases live; a one-off callback *attribute*
  inside a function body, and a data table whose *elements* are callbacks
  (``dict[str, Callable[...]]``), are not alias definitions and stay inline.
* **Panes** the pane tree model is L1 state, not a widget-package type layer:
  ``session.py`` owns ``Leaf`` / ``Split`` / ``ViewState`` and the tree
  operations, ``editor_components`` imports them and never re-exports them, and
  ``editor_components/pane_types.py`` stays deleted.
* **Logging** ``log.*`` calls use lazy ``%`` formatting, never f-strings
  (coding-style 4.6): arguments must not be evaluated while the level is off.
* **R12** logging goes through the tracing singleton: no ``self.log`` /
  ``self.app.log`` devtools-channel access anywhere, and no ``textual.app``
  import in the UI-free L0 modules (devtools visibility is the L4
  ``TextualHandler`` bridge's job, not a per-module import).

* **Absolute imports** (issue IKKS4C): packages import absolutely -- no
  ``from .X`` / ``from ..X`` anywhere in ``yate/`` / ``tools/`` / ``tests/``
  (python-coding-style 1.3); intra-package references spell the full path.

* **R13** widgets own their theme: L3 ``editor.py`` never paints widget
  styles or forwards theme updates, and scrollbar renderers are injected
  per widget (``apply_slim_scrollbars``), never class-level patched.

* **R14** the extension machinery lives in ``services/extensions/`` and
  yate code enters it only through the re-export facade: direct imports
  of the ``api`` / ``bridges`` / ``loader`` / ``lua`` submodules are
  banned outside the package, the old sibling modules stay gone, and the
  facade re-export surface stays the frozen 14-name list.  ``tests/``
  unit-test the internals directly and are exempt; the frozen whitelist
  holds ``statusbar.py``'s injected bridge type, which the 14-name
  facade does not re-export.

* **File size** (A11, rules section 3.7): a ``yate/`` file beyond 800
  lines must be split or registered in the size-exemption list
  (``SIZE_EXEMPT_FILES``), which mirrors the rule text.

* **English comments** (misc-rules section 4): code comments and docstrings
  in ``yate/`` / ``tools/`` / ``tests/`` carry no CJK ideographs, CJK or
  fullwidth punctuation, or typographic symbols; non-ASCII *string
  literals* are test data and stay allowed.

* **No stray prints** (coding-style 4.6): ``yate/`` prints only from the
  CLI front door and the two stdout-owning report helpers; every other
  runtime log line goes through the tracing service (R12).  ``tools/`` is
  outside the scan -- those subpackages are CLIs whose prints are the
  product output.

* **Capability injection** (semantic capability injection, issue IKJB0Q):
  the L3 flow modules never hold the App handle -- verbs are injected as
  bound methods (``spawn=app.run_worker``, ``push_screen=app.push_screen``)
  and state queries as semantic callables owned by ``editor.py``, the one
  L3 ``App[None]`` holder and capability distributor.  Imprecise
  ``App[Any]`` / ``App[object]`` annotations are banned everywhere.

* **R7** the shell loads the built-in tables: ``YateApp.__init__`` calls
  ``populate(editor.actions, editor)`` / ``register_commands(editor.commands,
  editor)`` and is the only module importing ``actions.py`` / ``commands.py``.

* **Key-drift guards** (audit IL3XKW M2): the seven
  ``*_keys_are_shared_and_identical`` tests share the
  ``_assert_shared_key_bindings`` skeleton (AST leg + runtime leg); a new
  feature key adds data to one of those calls, never a copy of the AST code.

R8 (shared state as concrete objects), R9 (widget ids) and R10 (one dispatch
per key) are design constraints reviewed by hand and exercised by the Plan F
smoke checklist; they have no guard here yet.
"""

from __future__ import annotations

import ast
import asyncio
import importlib.util
import io
import logging
import re
import sys
import tokenize
import warnings
from pathlib import Path

import pytest

PROJECT: Path = Path(__file__).resolve().parent.parent
YATE: Path = PROJECT / "yate"
RULES: Path = PROJECT / "docs" / "architecture" / "boundaries.md"

_SELF: Path = Path(__file__).resolve()

#: Only the CLI entry point may import the application class (R1).
APP_IMPORTERS_ALLOWED: set[str] = {"cli.py"}

#: Modules no layer below the shell may look back up at (R3 / R4).
UPWARD_MODULES: tuple[str, ...] = ("yate.editor", "yate.app")

#: The frozen ``Protocol`` whitelist (R2): ``PaneRegistry`` breaks the
#: ``PaneHost`` <-> ``EditorView`` construction cycle, ``SyntaxBackend`` and
#: the ``_Ts*`` structural types are leaf-package types that predate this
#: refactoring.  Any other ``Protocol`` class fails the build.
ALLOWED_PROTOCOLS: dict[str, set[str]] = {
    "editor_components/view.py": {"PaneRegistry"},
    "editor_syntax/engine.py": {"SyntaxBackend"},
    "editor_syntax/ts_backend/backend.py": {"_TsPoint", "_TsNode"},
}

#: Layer rank of every ``yate/`` module, mirroring the inventory in
#: architecture-boundaries.md section 1.  ``keymaps`` is split per file: the
#: key notation leaf ``keys.py`` is L0 (no upward dependency), every other
#: keymap module is L1.  Prefixes are matched in order, so the ``keys.py``
#: entry must precede the ``keymaps/`` default; anything unlisted ranks as L0,
#: which makes a new leaf module reaching upward fail the guard.
_LAYER_RANKS: tuple[tuple[str, int], ...] = (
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

#: Upward import edges registered in the rule text.  Empty since the
#: statusbar decoupling (2026-10-20): the L2 status bar pulls extension
#: segments and the loaded-extension count through injected callables, so no
#: module imports a higher layer any more.  A new upward edge must be
#: registered in ``architecture-boundaries.md`` section 1 first, then here.
UPWARD_EDGES_FROZEN: frozenset[str] = frozenset()

#: Pure logic packages / modules that must run without any widget (R4).
#: ``config.py`` joined in N30: it used to lazily import editor_components.theme
#: inside ``load_config`` (the only L0->L2 edge; theme support is now
#: injected as callbacks by the L4 caller).  ``keyproto`` joined with the
#: Windows chord driver: a pure L0 leaf that must never reach editor_components.
#: ``editor_core`` joined with the diff tool (wave-3): the whole L0 engine
#: package (buffer / document / diff / ...) stays widget-free.
UI_FREE_PACKAGES: tuple[str, ...] = (
    "keymaps",
    "services",
    "keyproto",
    "editor_sprites",
    "editor_core",
)
#: ``dist_meta.py`` joined in the 2026-10-17 structure audit: stdlib-only dist
#: metadata parsing shared by ``diagnostics.py`` (runtime) and ``pack/`` (build).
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

#: L3/L4 collaborator modules that do drive widget types by design: they
#: still may not depend upward, and their ``editor_components`` coupling is
#: frozen here, so a new widget import fails until it is justified (R11).
#: The surface is every module OUTSIDE the widget package itself (review
#: P1-3: it used to be ``flows/`` only, leaving the two largest consumers --
#: ``editor.py`` + ``editor_compose.py``, 28 imports -- entirely unguarded).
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

#: Repayment paths for every frozen UI-coupling key (R11 time-boxed
#: repayment, audit IL3XKW M3): registration is not a permanent right, so
#: each ``UI_FROZEN_FILES`` key must carry, in the same change, a concrete
#: plan for how the coupling gets paid back (verb injection, constant
#: relocation, or an explicit "by design" verdict reviewed per wave).
#: Guard ``test_ui_frozen_files_carry_repayment_paths`` mirrors the two key
#: sets both ways; a decoupled module leaves BOTH lists at once (precedent:
#: ``git_flows.py`` / ``file_watch_flows.py`` never entered either list).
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

#: Extension-machinery submodules (R14): yate code enters the extension
#: system only through the ``yate.services.extensions`` facade; importing
#: one of these submodules directly is a violation outside the package
#: itself.  ``tests/`` are not scanned (they unit-test the internals on
#: purpose).
EXTENSION_SUBMODULES: tuple[str, ...] = (
    "yate.services.extensions.api",
    "yate.services.extensions.bridges",
    "yate.services.extensions.loader",
    "yate.services.extensions.lua",
)

#: The pre-subpackage module paths (R14): collapsed into
#: ``services/extensions/`` -- a resurrected sibling module would fork the
#: machinery behind the facade's back.
EXTENSION_FORMER_MODULES: tuple[str, ...] = (
    "extension_api.py",
    "extension_bridges.py",
    "extension_loader.py",
)

#: The frozen facade re-export surface (R14): the plugin manual and every
#: ``*.py.example`` import exactly these 14 names from
#: ``yate.services.extensions``.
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

#: The built-in tables import the editor; the editor must not import them (R5).
EDITOR_FORBIDDEN_IMPORTS: tuple[str, ...] = ("yate.actions", "yate.commands")

#: The built-in tables the shell registers into the editor's registries (R7).
BUILTIN_TABLE_MODULES: tuple[str, ...] = ("yate.actions", "yate.commands")

#: Banned identifier suffixes (R7): no protocol-ish / thin-delegate naming.
#: ``PaneHost`` is the Textual widget container in ``editor_components/panes.py``,
#: so it is whitelisted.  Flow modules are named by duty (``*Flows`` /
#: ``LspSync``); ``*Controller`` is banned for new code.
BANNED_SUFFIXES: tuple[str, ...] = ("Feature", "Host", "Ops", "Delegate", "Controller")
BANNED_SUFFIX_WHITELIST: set[str] = {"PaneHost"}

#: Banned identifier names (R2 / R7).
BANNED_NAMES: set[str] = {"AppProtocol"}

#: Single-file size threshold (A11, rules section 3.7): a ``yate/`` file
#: beyond *MAX_SOURCE_LINES* lines must be split or registered in the
#: exemption list below.  The list mirrors
#: ``docs/architecture/boundaries.md`` section 3.7 -- the two are
#: maintained in sync (each big-module-split wave shrinks both).
MAX_SOURCE_LINES: int = 800

#: Files exempt from the size threshold (A11), keyed by ``yate/``-relative
#: path.  ``keymaps/vim.py`` is a permanent exemption (big-module-split
#: plan section 2); ``editor.py`` dropped out at big-module-split-2 wave-2
#: (dispatch methods moved to ``editor_dispatch.py``).
#: Waves b-f are done: ``editor_components/diffview.py`` was split into
#: ``diff_pane.py`` (2026-11-03 further subpackaged as ``diff/``:
#: ``screen.py`` + ``pane.py``), ``editor_components/view.py`` into ``highlighting.py`` +
#: ``welcome.py``, ``editor_components/theme.py`` into ``themes.py`` + ``cells.py``
#: + ``theme_files.py`` (2026-11-03 further subpackaged as ``theme/``:
#: ``__init__.py`` + ``themes.py`` + ``files.py``),
#: ``editor_term/emulator.py`` into ``palette.py`` + ``keys.py``,
#: ``editor_lsp/manager.py`` into ``parsing.py`` and
#: ``yaterc.py`` into ``yaterc_options.py`` -- all dropped from this list.
#: ``editor_core/buffer.py`` keeps its exemption at its post-split line
#: count (word motions moved to ``words.py``).
#: 2026-10-09 closure sweep: the guard was extended to ``tools/`` --
#: ``tools/pack/wiki.py`` was registered at 1487 lines (single-duty wiki
#: site generator/translator whose review rounds #29/#31/#33 all converged
#: in that one file; splitting it is a standalone structural task, not a
#: review fix).
#: 2026-10-12 full-review fixes: ``editor_syntax/langdefs.py`` is
#: registered at 813 lines (841 as of the 2026-10-31 multi-dim review) -- a
#: single-duty declarative language registry
#: (spec table + word-list constants) whose two public test-seam accessors
#: pushed it past the threshold; splitting it would touch the in-place
#: patch semantics pinned by big-module-split plan-a for zero behavior gain.
#: 2026-10-29 arch-sec-audit: ``services/yxp.py`` was registered at 830 lines
#: (841 as of the 2026-10-31 multi-dim review).
#: 2026-11-04 big-module-split-2 (issue IKSFMQ) landed: ``editor.py``
#: (dispatch moved to ``editor_dispatch.py``), ``tools/pack/wiki.py``
#: (subpackaged as ``tools/pack/wiki/``) and ``services/yxp.py``
#: (subpackaged as ``yate/services/yxp/``) are all below the threshold
#: and dropped from this list.
#: 2026-11-05 multi-dim-review r2: ``vim.py`` re-measured at 1531 splitlines;
#: the other three entries are unchanged (963 / 1565 / 841).
#: 2026-11-09 lsp-hover-docs wave-2: ``editor_lsp/manager.py`` registered at
#: 875 splitlines; plan-d added hover-request packaging that still belongs to
#: the LSP request orchestration single duty, and moving it out would break
#: the manager's encapsulation of ``_clients`` / ``_open``.
#: macro wiring adds the ``MacroFlows`` class attribute / factory to
#: ``editor.py``, pushing it past 800 lines; single-duty thin delegate,
#: registered per section 3.7.
#: 2026-11-30 post-merge re-measure (single current-value note, M19: the
#: numbers now live in ``SIZE_EXEMPT_LINE_COUNTS`` below -- ``vim.py`` 1771,
#: ``editor.py`` 881, ``editor_lsp/manager.py`` 1249).  2026-11-30
#: git-integration plan-d re-measure: ``editor.py`` 907 lines.
#: 2026-12-01 git-integration review-iteration re-measure: ``editor.py``
#: 935 lines (``set_git_enabled`` now owns the ``:set git_enable`` switch),
#: ``editor_components/view.py`` 916 lines (gutter deletion clamping is
#: precomputed once per rendered row).  2026-12-02 plan-h re-measure:
#: ``editor_components/file_manager/screen.py`` 1047 lines (git repaint hook
#: plus attached-screen guard for deferred cursor restore; the guard was
#: tightened from ``is_mounted`` to ``is_attached`` on 2026-12-03).  The
#: deferred-restore fix re-measured ``screen.py`` at 1051 lines on 2026-12-07
#: (the guard now also checks the list pane's own DOM attachment).  2026-12-03
#: perf-render-hotpath plan-d re-measure: ``editor_components/view.py``
#: 932 lines (the per-row clamp set build moved into ``_clamped_deleted``,
#: memoized per LineMarks identity and line_count).  2026-12-03
#: perf-render-hotpath plan-e re-measure: ``editor_lsp/manager.py``
#: 1258 lines (the ``notify_edit`` double-insurance compare became a cheap
#: gate: a pending buffer dirty range arms the debounce without the
#: O(document) row snapshot; the exact compare runs only after a render
#: consumed the range).  2026-12-07 session-persist wave-2 plan-b
#: re-measure: ``editor.py`` 968 lines (``SessionFlows`` class attribute /
#: import / assembly-order note / ``on_mount`` restore + reconcile helper /
#: ``on_unmount`` save + MRU-hook unsubscribe).  2026-12-07 session-persist
#: wave-3 plan-d: ``commands.py`` registered at 858 splitlines (five session
#: commands plus two ``:set`` appliers pushed it past the threshold; the
#: built-in ``:`` command registry is one duty -- closures + ``reg``
#: declarations, and splitting the table would break the R7 single-table
#: shape).
#: 2026-12-16 file-watcher wave-3 plan-d re-measure: ``editor.py`` 1055
#: lines, ``commands.py`` 889 lines (file-watch editor wiring).
#: 2026-12-16 fix-smoke-worker-teardown re-measure:
#: ``editor_lsp/manager.py`` 1275 lines (teardown spawn gates: early
#: returns in ``ensure_client`` / ``on_document_shown`` / ``notify_edit``),
#: ``editor.py`` 1013 lines (``on_unmount`` flips ``_mounted`` first so
#: every flow-side gate is live during teardown).
#: 2026-12-16 master merge re-measure after both features landed:
#: ``editor.py`` 1060 lines, ``editor_lsp/manager.py`` 1275 lines,
#: ``commands.py`` 889 lines.
#: 2026-12-18 arch-audit plan-i (IL3XKW M4): ``editor_lsp/manager.py``
#: re-measured after the textDocument request orchestration moved to
#: ``editor_lsp/requests.py`` (same precedent as ``document_sync.py``).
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

#: Measured ``splitlines()`` counts -- the SINGLE source of truth for the
#: exempt files' sizes (audit IL3XKW M5): architecture-boundaries.md
#: section 3.7 no longer carries any numbers, so a change to an exempt file
#: backfills only this map (guard ``test_size_exemption_line_counts_match_source``).
SIZE_EXEMPT_LINE_COUNTS: dict[str, int] = {
    "keymaps/vim.py": 1771,
    "editor_components/file_manager/screen.py": 1062,
    "editor_components/view.py": 989,
    "editor_core/buffer.py": 1591,
    "editor_syntax/langdefs.py": 841,
    "editor_lsp/manager.py": 1007,
    "editor.py": 1030,
    "commands.py": 973,
}

#: Authorized ceiling for every exempt file (audit M4, executable since the
#: 2026-12-31 review): an exempt file may shrink freely, but growth beyond
#: its budget fails.  Budgets start at the measured count + 50 lines --
#: except ``editor.py``, frozen exactly at its post-slimming count (M1.3:
#: any growth must split, never renew the exemption).  Raising a budget
#: requires a split assessment in the same change; the rule text carries no
#: numbers (single source: this map, checked by the size-budget guard).
SIZE_EXEMPT_BUDGETS: dict[str, int] = {
    "keymaps/vim.py": 1821,
    "editor_components/file_manager/screen.py": 1112,
    "editor_components/view.py": 1039,
    "editor_core/buffer.py": 1641,
    "editor_syntax/langdefs.py": 891,
    "editor_lsp/manager.py": 1057,
    "editor.py": 1030,
    "commands.py": 1023,
}

#: Function-level budget (review P2-6): a module-level function or class
#: method longer than this must be split or registered in FUNC_EXEMPT with
#: a split assessment.  The two largest bodies (``register_commands`` 536
#: lines, ``populate`` 321) were split into per-domain registrars; the rest
#: are sequential/declarative bodies whose split would add indirection
#: without removing shared state, recorded here for re-evaluation.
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

#: Observation line for non-exempt sources: the guard warns above this so a
#: file approaching the 800-line threshold is visible without turning the
#: threshold into a compliance target (review P2-5).
NEAR_THRESHOLD_LINES: int = 720

#: Code points a code comment or docstring must not carry (misc-rules
#: section 4: every comment and in-code doc is English).  The ranges are
#: deliberately narrow -- CJK punctuation, CJK unified ideographs, the
#: fullwidth forms, and the two typographic symbols this codebase used to
#: leave behind.  ASCII and other Latin / Greek letters stay allowed, so a
#: quoted third-party title or an accented word is not false-positived the
#: way a blanket ``str.isascii()`` would.
BANNED_COMMENT_RANGES: tuple[tuple[int, int], ...] = (
    (0x00A7, 0x00A7),  # section sign
    (0x00B0, 0x00B0),  # degree sign
    (0x3000, 0x303F),  # CJK punctuation
    (0x4E00, 0x9FFF),  # CJK unified ideographs
    (0xFF00, 0xFFEF),  # fullwidth and halfwidth forms
)

#: Existing non-ASCII code comments kept as live negative samples
#: (5 sites after the probes removal).  Each entry cites a docstring that
#: *quotes* something rather than writing prose in Chinese: a rule section
#: number, a generated marker string, or observed evidence.  Keyed by
#: ``yate/``-relative or repository-relative path plus the owning symbol
#: (``<module>`` for a module docstring or a module-level comment); a
#: comment outside any def/class carries its line number instead, because
#: there is no symbol to key on.  New sites must not be added here -- fix
#: the text instead (``misc-rules.md`` section 4).
NON_ASCII_COMMENT_EXEMPT: frozenset[tuple[str, str]] = frozenset({
    # Quotes the rule number it enforces: "python-coding-style.md 4.5".
    ("tests/test_pack_spec.py", "_returned_call"),
    # Same shape: quotes a PyInstaller upstream reference plus a rule cite.
    (
        "tests/test_pack_spec.py",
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

#: Absolute paths that betray the *author's own machine* (doc-conventions
#: section 5, "real path redaction"): a POSIX home directory, a macOS home
#: directory, or a Windows user profile.  The pattern is deliberately narrow
#: -- a generic ``C:\Windows`` system default or a ``C:\tools\...`` example in
#: a docstring says nothing about who wrote the line, so those stay allowed;
#: a home directory always does.  It is checked against raw source text, so a
#: path cannot hide inside a comment, a docstring, or a string literal.
HOME_PATH_PATTERN: re.Pattern[str] = re.compile(
    r"(?:/home/[^/\s\"']+|/Users/[^/\s\"']+|[A-Za-z]:[\\/]+Users[\\/]+[^\\\s\"']+)"
)

#: URLs, stripped before the home-path scan so a link like
#: ``https://host/home/user`` is not matched by its path segment.
_URL_PATTERN: re.Pattern[str] = re.compile(r"https?://\S+")

#: ``(path, line)`` sites allowed to carry a home-directory path.  Empty by
#: measurement (2026-10-18): the only Python-source hit was a comment naming
#: the CI runner's short TEMP path, which was reworded instead.  Kept as a
#: frozen set so a future test that must build such a path registers it
#: visibly rather than widening :data:`HOME_PATH_PATTERN`.
HOME_PATH_EXEMPT: frozenset[tuple[str, int]] = frozenset()

#: Textual base classes that make a widget scrollable (R15): a module that
#: defines a subclass of one of these must wire the slim scrollbar renderer
#: and the theme palette from ``editor_components/scrollbars.py`` -- the explorer's
#: slim, theme-following scrollbar look (issue IKINF3), popups included.
SCROLLABLE_BASES: frozenset[str] = frozenset({
    "ScrollView",
    "VerticalScroll",
    "HorizontalScroll",
    "ScrollableContainer",
    "Tree",
    "RichLog",
    "ListView",
})

#: ``editor_components`` modules exempt from the R15 scrollbar-pair guard, keyed by
#: ``yate/``-relative path.  Empty by design: scrollable widgets (including
#: those inside modal screens) wire both calls; a justified exception is
#: registered here visibly instead of weakening the scan.
SCROLLBAR_EXEMPT: frozenset[str] = frozenset()


def _banned_comment_chars(text: str) -> list[str]:
    """Characters of *text* that misc-rules section 4 bans, as ``U+XXXX``."""
    out: list[str] = []
    for char in text:
        code = ord(char)
        if any(low <= code <= high for low, high in BANNED_COMMENT_RANGES):
            out.append(f"U+{code:04X}")
    return out


#: The ``yate/`` functions allowed to call ``print()``
#: (python-coding-style 4.6: ``print()`` is banned for debugging, every
#: runtime log line goes through the tracing service so the
#: ``YATE_TRACE`` switch and the devtools bridge both see it).  Keyed by
#: ``yate/``-relative module path; values are the host function names.
#: Registration is per module *and* per function on purpose: the CLI front
#: door owns stdout, the two reporting helpers own their one output line,
#: and a new ``print()`` anywhere else -- including inside these very
#: files -- still fails.  A new CLI helper that prints must be registered
#: here first, which keeps the maintenance cost visible instead of
#: widening the exemption to a whole directory.
PRINT_EXEMPT_SITES: dict[str, frozenset[str]] = {
    "cli.py": frozenset({"main", "_manage_extensions"}),
    "diagnostics.py": frozenset({"print_report"}),
    "logs.py": frozenset({"warn"}),
}


def _python_files() -> list[Path]:
    """Every project Python file (yate + tests + tools), excluding this one."""
    out: list[Path] = []
    for base in (YATE, PROJECT / "tests", PROJECT / "tools"):
        out.extend(
            p for p in base.rglob("*.py")
            if "__pycache__" not in p.parts and p != _SELF
        )
    return out


def _template_files() -> list[Path]:
    """The Python templates shipped in the package (``*.py.example``).

    ``misc-rules.md`` section 4 binds the shipped example templates to the
    same English-comment rule as the code they teach, so the ASCII guard
    scans them with the same machinery.
    """
    return [p for p in YATE.rglob("*.py.example") if "__pycache__" not in p.parts]


def _yate_files() -> list[Path]:
    """Every ``yate/`` Python file, excluding this one."""
    return [
        p for p in YATE.rglob("*.py")
        if "__pycache__" not in p.parts and p != _SELF
    ]


def _yate_imports(path: Path) -> list[str]:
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


def _layer_rank(rel: str) -> int:
    """Rank a ``yate/``-relative path; unlisted modules default to L0."""
    for prefix, rank in _LAYER_RANKS:
        if rel.startswith(prefix):
            return rank
    return 0


def _ranked_target(module: str) -> str | None:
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


def _imports_upward(module: str) -> bool:
    """Whether *module* is ``yate.editor`` / ``yate.app`` or a submodule."""
    return any(
        module == target or module.startswith(target + ".")
        for target in UPWARD_MODULES
    )


def _protocol_classes(path: Path) -> set[str]:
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


def _identifiers(path: Path) -> set[str]:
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


def test_no_app_protocol() -> None:
    """The one-size-fits-all ``AppProtocol`` must not come back (R2 / R7)."""
    for path in _python_files():
        assert "AppProtocol" not in path.read_text(encoding="utf-8"), path


def test_interfaces_module_is_gone() -> None:
    """No central interface module: ``yate/interfaces.py`` stays deleted (R2)."""
    assert not (YATE / "interfaces.py").exists()


def test_no_new_protocols() -> None:
    """Shared state travels as concrete objects: no new ``Protocol`` beyond
    the frozen whitelist (R2)."""
    for path in _yate_files():
        key = path.relative_to(YATE).as_posix()
        for name in _protocol_classes(path):
            assert name in ALLOWED_PROTOCOLS.get(key, set()), (key, name)


def test_no_type_checking() -> None:
    """Type-only import blocks are banned; local protocols replace them (R6)."""
    for path in _python_files():
        assert "TYPE_CHECKING" not in path.read_text(encoding="utf-8"), path


def test_no_relative_imports() -> None:
    """Packages import absolutely: ``from .X`` / ``from ..X`` is banned
    everywhere (issue IKKS4C, python-coding-style 1.3) -- intra-package
    references spell the full path, so import intent is greppable and the
    rule text cannot drift from the code."""
    offenders: list[tuple[str, int]] = []
    for path in _python_files():
        tree = _parsed_tree(path)
        rel = path.relative_to(PROJECT).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level > 0:
                offenders.append((rel, node.lineno))
    assert not offenders, offenders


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
    either way (give it a name); :func:`_assigns_callable_alias` keeps that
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


def _assigns_callable_alias(node: ast.Assign | ast.AnnAssign) -> bool:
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


def _alias_binding_statements(body: list[ast.stmt]) -> list[ast.Assign | ast.AnnAssign]:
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
            out.extend(_alias_binding_statements(node.body))
        elif isinstance(node, (ast.If, ast.While)):
            out.extend(_alias_binding_statements(node.body))
            out.extend(_alias_binding_statements(node.orelse))
        elif isinstance(node, ast.Try):
            out.extend(_alias_binding_statements(node.body))
            for handler in node.handlers:
                out.extend(_alias_binding_statements(handler.body))
            out.extend(_alias_binding_statements(node.orelse))
            out.extend(_alias_binding_statements(node.finalbody))
    return out


def test_callable_aliases_use_type_statements() -> None:
    """Callback aliases are ``type`` statements, not assignments (IKJUWP)."""
    offenders: list[tuple[str, int]] = []
    for path in _yate_files():
        rel = path.relative_to(YATE).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in _alias_binding_statements(tree.body):
            if _assigns_callable_alias(node):
                offenders.append((rel, node.lineno))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module == "typing"
                and any(a.name in ("TypeAlias", "TypeAliasType") for a in node.names)
            ):
                offenders.append((rel, node.lineno))
    assert not offenders, offenders


def test_only_cli_imports_app() -> None:
    """``YateApp`` is the composition root; lower layers never import it (R1)."""
    for path in _yate_files():
        if path.name == "app.py" or path.name in APP_IMPORTERS_ALLOWED:
            continue
        assert "yate.app" not in _yate_imports(path), path


def test_editor_components_does_not_import_upward() -> None:
    """Widgets take concrete collaborators or callbacks: ``editor_components/*``
    never imports ``yate.editor`` / ``yate.app`` (R3)."""
    for path in (YATE / "editor_components").rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        for module in _yate_imports(path):
            assert not _imports_upward(module), (path, module)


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
            # services/extensions/ ranks L3 by _LAYER_RANKS (R14 extension
            # machinery); the R11 widget-coupling rules govern it there, not
            # the blanket UI-free ban (arch-review P2-2: the two rules gave
            # the same directory opposite verdicts before this carve-out).
            and "services/extensions" not in p.relative_to(YATE).parts[:2]
        )
    targets.extend(YATE / name for name in UI_FREE_FILES)
    for path in targets:
        for module in _yate_imports(path):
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
    for path in _yate_files():
        source = path.relative_to(YATE).as_posix()
        if source.startswith("extensions/"):
            continue
        source_rank = _layer_rank(source)
        for module in _yate_imports(path):
            target = _ranked_target(module)
            if target is None or target == source:
                continue
            if _layer_rank(target) > source_rank:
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


def _widget_imports(path: Path) -> set[str]:
    """Every ``yate.editor_components`` module *path* imports, aliases expanded.

    ``from yate.editor_components import theme`` names the submodule in the
    alias, not in ``node.module``, so the plain ``_yate_imports`` reader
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
        live = _widget_imports(YATE / name)
        stale = allowed - live
        assert not stale, (
            f"stale registered module without a live import in {name}: "
            f"{sorted(stale)}"
        )
    for path in _yate_files():
        rel = path.relative_to(YATE).as_posix()
        if rel.startswith("editor_components/"):
            continue
        coupled = _widget_imports(path)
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
        for module in _yate_imports(path):
            assert not _imports_upward(module), (path, module)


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


def test_editor_does_not_import_action_tables() -> None:
    """``actions.py`` / ``commands.py`` import the editor, so ``editor.py``
    must not import them back -- that would close an import cycle (R5)."""
    path = YATE / "editor.py"
    for module in _yate_imports(path):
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
        for path in _yate_files()
        if any(module in BUILTIN_TABLE_MODULES for module in _yate_imports(path))
    )
    assert importers == ["app.py"], importers


def test_no_banned_identifier_names() -> None:
    """No protocol-ish / thin-delegate naming: ``*Feature``, ``*Host``,
    ``*Ops``, ``*Delegate`` and ``AppProtocol`` are banned (naming guard,
    rules section 6 -- not R7, which is the shell's table loading).
    ``PaneHost`` is a Textual container widget and whitelisted."""
    for path in _yate_files():
        for name in _identifiers(path):
            assert name not in BANNED_NAMES, (path, name)
            if name.endswith(BANNED_SUFFIXES):
                assert name in BANNED_SUFFIX_WHITELIST, (path, name)


def _source_files() -> list[Path]:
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
    for path in _source_files():
        base = YATE if YATE in path.parents else PROJECT
        key = path.relative_to(base).as_posix()
        if key in SIZE_EXEMPT_FILES:
            continue
        lines = len(path.read_text(encoding="utf-8").splitlines())
        if lines > MAX_SOURCE_LINES:
            violations.append(f"{key}: {lines}")
    return violations


def test_source_files_within_size_threshold() -> None:
    """``yate/`` + ``tools/`` sources stay within the A11 size threshold.

    A file beyond :data:`MAX_SOURCE_LINES` lines is a split candidate
    (rules section 3.7): multi-duty files must be split, single-duty long
    files may be registered in :data:`SIZE_EXEMPT_FILES` -- which mirrors
    the rule text, so a wave of big-module-split shrinks both in the same
    change.  The count is the with-blank-lines figure the plan documents
    use (``Get-Content | Measure-Object -Line`` equivalent).  Keys are
    relative to ``yate/`` for product files and to the repository root
    for ``tools/`` files (2026-10-09 closure sweep: the guard used to
    cover ``yate/`` only, leaving ``tools/pack/wiki.py`` unguarded).
    """
    violations = size_exemption_violations()
    assert not violations, violations


def test_size_exemption_line_counts_match_source() -> None:
    """``SIZE_EXEMPT_LINE_COUNTS`` is the single source of measured counts.

    The single-source governance pass (audit IL3XKW M5) removed the rule
    text table: architecture-boundaries.md section 3.7 carries no numbers
    anymore, so this map is the only registry.  Checked both ways -- its key
    set must equal :data:`SIZE_EXEMPT_FILES`, and every value must equal the
    live ``splitlines()`` count of the file.
    """
    assert set(SIZE_EXEMPT_LINE_COUNTS) == set(SIZE_EXEMPT_FILES)
    for key, count in SIZE_EXEMPT_LINE_COUNTS.items():
        path = YATE / key
        assert len(path.read_text(encoding="utf-8").splitlines()) == count, key


def test_size_exemption_growth_within_budget() -> None:
    """Exempt files stay within their authorized size budget (M4 / P2-5).

    The 800-line rule was a compliance target in practice: the exemption map
    could be raised in the same commit that grew the file, and the rule text
    said the >50-line budget was review-enforced with no guard.  Each exempt
    file now carries an authorized ceiling here; shrinking is always fine,
    growth past the ceiling fails.  ``editor.py`` is pinned to its current
    count (M1.3 hard freeze).  Non-exempt files above the observation line
    are reported as a warning -- a complexity signal, not a red build.
    """
    assert set(SIZE_EXEMPT_BUDGETS) == set(SIZE_EXEMPT_FILES)
    over: list[str] = []
    for key, budget in SIZE_EXEMPT_BUDGETS.items():
        count = len((YATE / key).read_text(encoding="utf-8").splitlines())
        if count > budget:
            over.append(f"{key}: {count} > {budget}")
    assert not over, over

    near: list[str] = []
    for path in _source_files():
        base = YATE if YATE in path.parents else PROJECT
        key = path.relative_to(base).as_posix()
        if key in SIZE_EXEMPT_FILES:
            continue
        count = len(path.read_text(encoding="utf-8").splitlines())
        if count > NEAR_THRESHOLD_LINES:
            near.append(f"{key}: {count}")
    if near:
        warnings.warn(
            "non-exempt sources above the observation line "
            f"({NEAR_THRESHOLD_LINES}): {', '.join(sorted(near))}",
            stacklevel=1,
        )


def _function_span(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Line span of *node* (both bounds come from the parsed source)."""
    assert node.end_lineno is not None
    return node.end_lineno - node.lineno + 1


def _long_functions(path: Path) -> list[tuple[str, int]]:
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


def test_functions_within_size_budget() -> None:
    """Functions stay within the function-level budget or are registered.

    File size was guarded, but the largest complexity hotspots lived inside
    single functions (``register_commands`` 536 lines, ``populate`` 321);
    nothing measured them.  The two were split into per-domain registrars
    that keep the single registry entry (R7).  Every remaining body above
    :data:`MAX_FUNCTION_LINES` is registered with a split assessment, and a
    split or shrunk function must drop its entry (no dead exemptions).
    """
    over: list[str] = []
    live: set[str] = set()
    for path in _source_files():
        rel = path.relative_to(PROJECT).as_posix()
        for name, lines in _long_functions(path):
            if lines <= MAX_FUNCTION_LINES:
                continue
            key = f"{rel}::{name}"
            live.add(key)
            if key not in FUNC_EXEMPT:
                over.append(f"{key}: {lines}")
    assert not over, over
    stale = sorted(set(FUNC_EXEMPT) - live)
    assert not stale, f"split or shrunk functions keep dead exemptions: {stale}"
    for key, reason in FUNC_EXEMPT.items():
        assert len(reason) >= 20, key
        assert reason.isascii(), key


def test_rule_size_exemption_carries_no_line_count_table() -> None:
    """Section 3.7 of the rule keeps no line-count table (M5 anti-regression).

    The measured counts live only in :data:`SIZE_EXEMPT_LINE_COUNTS`; a
    re-introduced ``| file.py | 1234 |`` row in the rule text would fork the
    single source of truth, so any table-shaped count inside the exemption
    section fails here.
    """
    text = RULES.read_text(encoding="utf-8")
    start = text.index("7. **文件体量阈值处置")
    end = text.index("8. **新增 L3 流程模块接入清单", start)
    assert not re.findall(r"\|\s*`[^`]+\.py`\s*\|\s*\d+\s*\|", text[start:end])


def test_layer_ranks_keys_appear_in_rule_text() -> None:
    """Every ``_LAYER_RANKS`` key is named in the rule text (arch-review P1-2).

    ``session_snapshot.py`` was registered in the guard tables in December
    2026 yet appeared zero times in the 900-line rule -- the exact
    "guard registered, rule silent" one-way drift the repo already fixed
    once for ``file_manager_flows.py``.  A new layer-rank key without a
    rule-text presence now fails here, which ends that drift class.
    """
    text = RULES.read_text(encoding="utf-8")
    missing = [key for key, _ in _LAYER_RANKS if key not in text]
    assert missing == [], f"layer-rank keys absent from architecture-boundaries.md: {missing}"


#: README heading and entry pattern for the ``yate/`` project-layout block.
#: The block lists ``yate/`` first and its children indented by two spaces;
#: repository-level siblings (``tests/`` / ``tools/`` ...) are unindented.
_README_ENTRY_RE: re.Pattern[str] = re.compile(r"^  ([A-Za-z_][\w]*)(\.py|/)\s+#")


def _readme_layout_entries(text: str, heading: str) -> tuple[set[str], set[str]]:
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


def _readme_layout_violations(text: str, heading: str) -> list[str]:
    """Return missing/extra ``yate/`` layout entries for one README block."""
    files, dirs = _readme_layout_entries(text, heading)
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


def test_readme_structure_matches_the_tree() -> None:
    """The README project-layout block mirrors the real ``yate/`` tree (P1-2).

    The block is the repository's only structural guide, and it had drifted
    for several waves: it still named the deleted ``completion.py``, used a
    ``*_flows.py`` glob that never described the ``flows/`` package, and
    omitted seven real root modules (3,002 lines).  This guard compares the
    two directions -- every listed ``yate/*.py`` / top-level package must
    exist, and every real root module / package must be listed -- for both
    language editions, then asserts the two editions list the same entries.
    A synthetic block proves the check bites on a ghost module.
    """
    readmes = (
        (PROJECT / "README.md", "## Project layout"),
        (PROJECT / "README.zh.md", "## 项目结构"),
    )
    for path, heading in readmes:
        violations = _readme_layout_violations(
            path.read_text(encoding="utf-8"), heading
        )
        assert not violations, violations
    parsed = [
        _readme_layout_entries(path.read_text(encoding="utf-8"), heading)
        for path, heading in readmes
    ]
    assert parsed[0] == parsed[1], "README.md and README.zh.md layout entries diverge"

    synthetic = (
        "## Project layout\n\n```\nyate/\n"
        "  ghost_module.py  # does not exist\n"
        "```\n"
    )
    violations = _readme_layout_violations(synthetic, "## Project layout")
    assert any("ghost_module.py" in item for item in violations), violations


#: Rules cite symbols, never moving line numbers (arch-review P2-12): a bare
#: ``path.py:NN`` anchor rots silently on any code move -- the single anchor
#: in ``python-coding-style.md`` already pointed at the wrong line.  The
#: corpus carries zero anchors; a new one must be rewritten to a symbol name.
_RULE_LINE_ANCHOR_RE: re.Pattern[str] = re.compile(r"\b[\w/]+\.py:\d+")


def test_rule_docs_cite_symbols_not_line_numbers() -> None:
    """Rule documents use ``path.py::Symbol`` references, not ``path.py:NN``.

    Line-number anchors are hand-copied coordinates with no guard able to
    keep them attached to the symbol they claim; the one live example in
    ``python-coding-style.md`` had drifted 28 lines.  Rewriting to a symbol
    name makes the reference survive code movement, and this guard keeps a
    future ``file:NN`` from being reintroduced (arch-review P2-12).
    """
    offenders: list[str] = []
    for root in (PROJECT / ".trae" / "rules", PROJECT / "docs" / "architecture"):
        for path in sorted(root.glob("*.md")):
            for lineno, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), start=1
            ):
                if _RULE_LINE_ANCHOR_RE.search(line):
                    offenders.append(
                        f"{path.relative_to(PROJECT).as_posix()}:{lineno}"
                    )
    assert not offenders, offenders


def test_rule_guard_table_covers_collected_cases() -> None:
    """The rule-text guard table and the live tests stay in lockstep (P1-1).

    The section 6 table is the human index of the enforcement surface; hand-
    written counts drifted from reality six times before (49 vs 51, 6/7 vs 8,
    31 vs 51).  Instead of re-deriving numbers, this guard compares the table
    row names against the ``test_*`` functions actually collected from this
    file (both directions) and pins the row numbering to be gap-free, so a
    guard added without its rule row -- or a row without a guard -- fails.
    """
    text = RULES.read_text(encoding="utf-8")
    start = text.index("## 六、防回归")
    end = text.index("架构测试失败 = 阻塞合并", start)
    rows = re.findall(r"\|\s*(\d+)\s*\|\s*`([A-Za-z_][\w]*)`\s*\|", text[start:end])
    table_names = {name for _, name in rows}
    table_ids = [int(num) for num, _ in rows]
    live = {
        item.name
        for item in _parsed_tree(_SELF).body
        if isinstance(item, ast.FunctionDef) and item.name.startswith("test_")
    }
    assert table_names == live, (
        f"guards missing from the table: {sorted(live - table_names)} | "
        f"table rows without a guard: {sorted(table_names - live)}"
    )
    assert table_ids == list(range(1, len(table_ids) + 1)), (
        "guard-table numbering must be gap-free from 1"
    )


def test_pane_model_lives_in_l1_session() -> None:
    """The pane tree model is L1 state, not a widget-package type layer:
    ``session.py`` owns it; ``editor_components`` imports it, never re-exports it."""
    source = (YATE / "session.py").read_text(encoding="utf-8")
    for name in ("class Leaf", "class Split", "class ViewState", "def find_leaf"):
        assert name in source, name
    assert not (YATE / "editor_components" / "pane_types.py").exists()
    panes = (YATE / "editor_components" / "panes.py").read_text(encoding="utf-8")
    assert "backward compatibility" not in panes


#: ``logging`` levels whose message must use lazy ``%`` placeholders.
LOG_LEVEL_METHODS: set[str] = {"debug", "info", "warning", "error", "exception", "critical"}


def _fstring_log_calls(path: Path) -> list[int]:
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


def test_log_calls_use_lazy_percent_formatting() -> None:
    """``log.*`` calls never format the message with an f-string: a lazy
    ``%`` placeholder keeps argument evaluation off while the trace level
    filters the record (python-coding-style 4.6)."""
    for path in _yate_files():
        lines = _fstring_log_calls(path)
        assert lines == [], (path, lines)


#: Per-session AST cache keyed by (path, mtime): several guards re-scan
#: overlapping file sets, so each file is parsed (and read) once.
_PARSE_CACHE: dict[tuple[Path, float], ast.Module] = {}


def _parsed_tree(path: Path) -> ast.Module:
    """Parse *path* once per (path, mtime) for the whole test session."""
    key = (path, path.stat().st_mtime)
    tree = _PARSE_CACHE.get(key)
    if tree is None:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        _PARSE_CACHE[key] = tree
    return tree


def _module_imports(path: Path) -> set[str]:
    """Every module *path* imports (stdlib, third-party, project)."""
    tree = _parsed_tree(path)
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            out.add(node.module)
        elif isinstance(node, ast.Import):
            out.update(alias.name for alias in node.names)
    return out


def _devtools_log_accesses(path: Path) -> list[str]:
    """``self.log`` / ``self.app.log`` attribute accesses in *path* (R12).

    AST-based so a docstring or comment that merely mentions the devtools
    channel does not false-positive.
    """
    tree = _parsed_tree(path)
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


def test_logging_never_touches_devtools_channel() -> None:
    """``self.log`` / ``self.app.log`` is Textual's devtools channel: yate
    logs through the tracing singleton only, and devtools visibility comes
    from the ``TextualHandler`` bridge in ``YateApp.on_mount`` (R12).  The
    Windows chord driver once imported ``textual.app`` just to reach it."""
    for path in _yate_files():
        accesses = _devtools_log_accesses(path)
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
        assert "textual.app" not in _module_imports(path), path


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
    for path in _yate_files():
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


def _imprecise_app_annotations(path: Path) -> list[int]:
    """Line numbers of ``App[Any]`` / ``App[object]`` subscripts in *path*.

    AST-based so docstrings mentioning the shapes do not false-positive.
    ``App[None]`` (the shell's precise message type) is the only allowed
    ``App`` subscript.  Matches the bare (``App[...]``) and qualified
    (``textual.app.App[...]``) spellings plus stringified forward
    references at the variable-annotation, parameter and return positions.
    """
    tree = _parsed_tree(path)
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


def test_app_annotations_are_precise() -> None:
    """``App[Any]`` / ``App[object]`` are banned across ``yate/``.

    The shell is ``App[None]``; collaborators receive that precise type or
    injected capabilities, never a vague App handle to reach ``.run_worker``
    through (issue IKJB0Q -- the ``App[object]`` / ``App[Any]`` muddle).
    """
    for path in _yate_files():
        lines = _imprecise_app_annotations(path)
        assert lines == [], (path, lines)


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


def _imprecise_screen_annotations(path: Path) -> list[int]:
    """Line numbers of ``Screen[object]`` / ``Screen[Any]`` subscripts in *path*.

    AST-based so docstrings mentioning the shapes do not false-positive.
    ``Screen[None]`` (the result type of every yate overlay -- they are all
    ``ModalScreen[None]``) is the only allowed ``Screen`` subscript.  Matches
    the bare (``Screen[...]``) and qualified (``textual.screen.Screen[...]``)
    spellings plus stringified forward references at the variable-annotation,
    parameter and return positions.
    """
    tree = _parsed_tree(path)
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


def test_screen_annotations_are_precise() -> None:
    """``Screen[object]`` / ``Screen[Any]`` are banned across ``yate/``.

    Every overlay yate pushes is a ``ModalScreen[None]``, so ``Screen[None]``
    is the only precise subscript; the one place the type has to be asserted
    is the third-party boundary (``App.screen`` is ``Screen[object]``
    upstream), which casts rather than widening yate's own annotations
    (issue: screen result-type narrowing).
    """
    for path in _yate_files():
        lines = _imprecise_screen_annotations(path)
        assert lines == [], (path, lines)


def _self_app_accesses(path: Path) -> list[int]:
    """Line numbers of ``self.app`` attribute chains in *path*.

    AST-based so a docstring that merely mentions the handle does not
    false-positive (same rationale as the R12 devtools guard).
    """
    tree = _parsed_tree(path)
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
        lines = _self_app_accesses(path)
        assert lines == [], (path, lines)


#: Frozen ``.run_worker(...)`` call sites (arch-review P0-1,
#: ``test_worker_spawns_go_through_the_gated_spawn``; repayment completed
#: 2026-12-22).  Widget-level spawns converge onto the gated factory in
#: ``editor_components/worker_spawn.py``: components bind it via constructor
#: injection (``make_spawn``), so a debounced spawn firing mid-teardown is
#: registered with ``start=False`` instead of starting a task.  The four
#: remaining sites are all sanctioned gate paths, never bypasses:
#: ``app.py`` is the gate owner itself (its override calls
#: ``super().run_worker`` once to reach Textual); ``editor.py`` /
#: ``commands.py`` are app-level calls that pass through the gate; and
#: ``worker_spawn.py`` hosts the one widget-level call site (gated + the
#: plain unwired-test fallback).  New widget-level ``.run_worker`` call
#: sites are forbidden: inject ``make_spawn`` instead.
WORKER_SPAWN_LEGACY_SITES: dict[str, int] = {
    "app.py": 1,
    "commands.py": 1,
    "editor.py": 1,
    "editor_components/worker_spawn.py": 2,
}


def _bare_run_worker_calls(path: Path) -> int:
    """Count ``.run_worker(...)`` *calls* in one module.

    Passing the method as an injected verb (``spawn=ed.app.run_worker`` in
    ``editor_compose.py``) is an attribute reference, not a call, so it is
    naturally excluded -- those sites are the gated path.
    """
    tree = _parsed_tree(path)
    return sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "run_worker"
    )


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
        count = _bare_run_worker_calls(path)
        if count:
            key = path.relative_to(YATE).as_posix()
            found[key] = count
    assert found == WORKER_SPAWN_LEGACY_SITES, (
        f"bare run_worker sites drifted from the frozen registry: "
        f"new={ {k: v for k, v in found.items() if WORKER_SPAWN_LEGACY_SITES.get(k) != v} } "
        f"dead={sorted(set(WORKER_SPAWN_LEGACY_SITES) - set(found))}"
    )


#: Component ids the shell CSS references (R9).  ``app.tcss`` is the shell
#: stylesheet; every ``#id`` selector in it must be attached by the shell
#: composition layer itself, so renaming an id without syncing the CSS (or
#: editing the CSS without the composer) fails the build.
R9_SHELL_CSS: str = "app.tcss"
R9_SHELL_COMPOSERS: tuple[str, ...] = ("editor.py", "editor_compose.py", "app.py")


def _ids_in_source(text: str) -> set[str]:
    """Collect ``id="..."`` / ``id='...'`` widget-id literals from source."""
    return set(re.findall(r'id="([A-Za-z][\w-]*)"', text)) | set(
        re.findall(r"id='([A-Za-z][\w-]*)'", text)
    )


def _tcss_ids(name: str) -> set[str]:
    """Collect ``#id`` selectors from one ``yate/resources`` stylesheet."""
    return set(re.findall(r"#([A-Za-z][\w-]*)", (YATE / "resources" / name).read_text(encoding="utf-8")))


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
        shell_ids |= _ids_in_source((YATE / name).read_text(encoding="utf-8"))
    orphan_shell = _tcss_ids(R9_SHELL_CSS) - shell_ids
    assert not orphan_shell, f"{R9_SHELL_CSS} references ids the shell never attaches: {sorted(orphan_shell)}"

    defined: set[str] = set()
    for path in YATE.rglob("*.py"):
        defined |= _ids_in_source(path.read_text(encoding="utf-8"))
    for css in sorted((YATE / "resources").glob("*.tcss")):
        if css.name == R9_SHELL_CSS:
            continue
        orphan = _tcss_ids(css.name) - defined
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
    tree = _parsed_tree(YATE / "editor_components" / "view.py")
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


#: Constructor parameter budget for flow classes (audit IL3XKW M1): the
#: live maximum is ``DocumentFlows`` at 14 (its convergence belongs to
#: plan-h's decoupling scope); any flow crossing the budget must split its
#: injection surface (frozen ``*Ui`` records) before growing further.
FLOW_CTOR_PARAM_BUDGET = 14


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
    imports = _module_imports(YATE / "editor_lsp" / "__init__.py")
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


def _mouse_gate_and_forward_lines(source: str) -> tuple[int, int]:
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


def test_support_mouse_gate_lives_in_app_on_event() -> None:
    """``support_mouse = false`` drops mouse events in ``YateApp.on_event``
    before ``super().on_event`` forwards them (issue IKJRFK): the gate
    statement must precede the forward statement in the AST."""
    source = (YATE / "app.py").read_text(encoding="utf-8")
    gate, forward = _mouse_gate_and_forward_lines(source)
    assert gate < forward


_DRILLED_ON_EVENT_SOURCE: str = '''
class YateApp:
    """Negative drill (m23): the mouse gate moved after the forward."""

    async def on_event(self, event):
        await super().on_event(event)
        if not self.config.support_mouse and isinstance(event, events.MouseEvent):
            event.stop()
            event.prevent_default()
            return
'''


def test_support_mouse_gate_after_forward_would_fail_the_guard() -> None:
    """Negative drill: a gate placed after the forward is detected as red.

    Proves the AST guard has detection power against the regression it
    exists for -- the previous substring-based guard stayed green in this
    exact scenario."""
    gate, forward = _mouse_gate_and_forward_lines(_DRILLED_ON_EVENT_SOURCE)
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
    for path in _yate_files():
        key = path.relative_to(YATE).as_posix()
        if key.startswith("services/extensions/"):
            continue
        for module in _yate_imports(path):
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


def _docstring_site(node: ast.AST) -> tuple[int, str] | None:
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


def test_comments_and_docstrings_stay_ascii() -> None:
    """Code comments and docstrings stay English (misc-rules section 4).

    Code -- including the templates shipped in the package -- is distributed
    to an international audience, so a stray CJK glyph or fullwidth bracket
    in a ``#`` comment or a docstring is a defect no other gate catches.
    The scan covers ``yate/``, ``tools/`` and ``tests/``.

    Only comments and docstrings are read: a non-ASCII *string literal* is
    test data (a cell width fixture, a key chord), not documentation, and
    stays allowed.  Existing sites that deliberately quote a rule section
    number, a generated marker, or observed evidence are registered in
    :data:`NON_ASCII_COMMENT_EXEMPT`; new ones must be reworded instead.
    """
    offenders: list[str] = []
    for path in [*_python_files(), *_template_files()]:
        rel = path.relative_to(PROJECT).as_posix()
        with path.open("rb") as handle:
            for token in tokenize.tokenize(handle.readline):
                if token.type is not tokenize.COMMENT:
                    continue
                banned = _banned_comment_chars(token.string)
                if not banned:
                    continue
                exempt_key = f"<module>:{token.start[0]}"
                if (rel, exempt_key) in NON_ASCII_COMMENT_EXEMPT:
                    continue
                offenders.append(f"{rel}:{token.start[0]} comment {banned}")

        tree = _parsed_tree(path)
        for node in ast.walk(tree):
            if not isinstance(
                node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
            ):
                continue
            docstring = ast.get_docstring(node, clean=False)
            if not docstring:
                continue
            banned = _banned_comment_chars(docstring)
            if not banned:
                continue
            site = _docstring_site(node)
            if site is None:
                continue
            lineno, name = site
            if (rel, name) in NON_ASCII_COMMENT_EXEMPT:
                continue
            offenders.append(f"{rel}:{lineno} docstring {name} {banned}")

    assert not offenders, offenders


def _print_hosts(path: Path) -> list[tuple[int, str]]:
    """``(lineno, host function name)`` of every ``print()`` call in *path*.

    The host is the nearest enclosing ``def`` / ``async def``; a call at
    module scope reports ``<module>``.  AST-based so a docstring or comment
    that merely mentions ``print`` does not false-positive (same rationale
    as the R12 devtools guard).
    """
    tree = _parsed_tree(path)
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


#: Internal review / audit / wave / plan markers that must not appear in new
#: comments or docstrings (review P2-9): the product source must explain
#: behaviour, not cite private process documents that are never shipped.
_INTERNAL_ID_RE: re.Pattern[str] = re.compile(
    r"\bI[KL][A-Z0-9]{4,}\b|\bwave[- ][a-z]\b|\bplan-[a-z]\b"
    r"|\barch-audit\b|\barch-review\b|\bbig-module-split\b"
)

#: Existing internal-id hits per file, budgeted so a touched file may only
#: shrink its count.  The corpus carried these before the rule existed
#: (2026-12-31 review measured 46 files in ``yate/``); a file that reaches
#: zero must drop its entry, and new code must carry none.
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


def _internal_id_sites(path: Path) -> int:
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


def test_no_new_internal_process_ids_in_comments() -> None:
    """Comments explain behaviour, not the private process that made them.

    ``yate/`` and ``tools/`` carried 170 review/audit/wave/issue markers in
    comments and docstrings (review P2-9), tying shipped source to a
    governance corpus that is archived and never distributed.  New or edited
    code must not add one: each file has a frozen budget here and may only
    shrink it.  A file cleaned to zero must drop its entry (no dead budgets).
    """
    actual: dict[str, int] = {}
    for path in _source_files():
        key = path.relative_to(PROJECT).as_posix()
        count = _internal_id_sites(path)
        if count:
            actual[key] = count
    grown = [
        f"{key}: {count} > budget {INTERNAL_ID_BUDGET.get(key, 0)}"
        for key, count in actual.items()
        if count > INTERNAL_ID_BUDGET.get(key, 0)
    ]
    assert not grown, grown
    stale = sorted(set(INTERNAL_ID_BUDGET) - set(actual))
    assert not stale, f"cleaned files keep dead budget entries: {stale}"


def test_no_debug_prints_in_library_modules() -> None:
    """``print()`` is banned outside the modules whose job is CLI output.

    ``python-coding-style.md`` 4.6 requires every runtime log line to go
    through :mod:`yate.logs`' tracing service, so a stray ``print()`` in a
    library module would bypass both the ``YATE_TRACE`` switch and the
    devtools bridge (R12) and corrupt the TUI.  Three modules legitimately
    own stdout/stderr output -- the CLI front door and the two reporting
    helpers -- and they are exempted by module path plus function name so a
    new ``print()`` anywhere else, including inside those files, still
    fails.  ``tools/`` is not scanned: every subpackage there is a
    build/release CLI whose ``print`` calls *are* the product output.
    """
    offenders: list[str] = []
    for path in _yate_files():
        rel = path.relative_to(YATE).as_posix()
        allowed = PRINT_EXEMPT_SITES.get(rel, frozenset())
        for lineno, host in _print_hosts(path):
            if host not in allowed:
                offenders.append(f"{rel}:{lineno} print() in {host}()")
    assert not offenders, (
        "print() outside the stdout-owning modules bypasses the tracing "
        "service (python-coding-style 4.6) and the YATE_TRACE switch; use "
        f"log = tracing.get_logger(__name__), or register the host in "
        f"PRINT_EXEMPT_SITES: {offenders}"
    )


def test_no_machine_local_home_paths_in_sources() -> None:
    """Source files carry no absolute path into the author's home directory.

    ``doc-conventions.md`` section 5 bans leaking real local paths, because a
    hard-coded ``D:\\Programming\\...`` interpreter or worktree path stops
    working for the next reader and can expose a private directory layout.
    Markdowns are migrating gradually (the rule itself says existing documents
    are *not* swept in a special campaign), so the guard covers the surface
    that changes most often: ``yate/``, ``tools/`` and ``tests/``.

    Only home-directory paths are rejected -- see :data:`HOME_PATH_PATTERN`
    for why ``C:\\Windows`` or a ``/tmp`` example stay allowed.  URLs are
    stripped first so a link like ``https://host/home/user`` is not
    false-positived by its path segment.
    """
    offenders: list[str] = []
    for path in _python_files():
        rel = path.relative_to(PROJECT).as_posix()
        for lineno, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            hit = HOME_PATH_PATTERN.search(_URL_PATTERN.sub("", line))
            if hit is None or (rel, lineno) in HOME_PATH_EXEMPT:
                continue
            offenders.append(f"{rel}:{lineno} {hit.group()}")
    assert not offenders, (
        "absolute home-directory paths leak the author's machine layout "
        "(doc-conventions section 5); use a repo-relative path, an env var, "
        f"or register the site in HOME_PATH_EXEMPT: {offenders}"
    )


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


def _assert_shared_key_bindings(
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


def test_hover_key_is_shared_and_identical() -> None:
    """The hover key is named once (keymaps/keys.py) in both keymaps (AC2)."""
    from yate.keymaps.keys import HOVER_DOC_KEY

    _assert_shared_key_bindings(
        required={"vsc.py": frozenset({"HOVER_DOC_KEY"}),
                  "vim.py": frozenset({"HOVER_DOC_KEY"})},
        forbidden=frozenset({"<f7>"}),
        runtime=(("vsc", HOVER_DOC_KEY, "show_hover_docs"),
                 ("vim", HOVER_DOC_KEY, "show_hover_docs")),
    )


def test_lsp_navigation_keys_are_shared_and_identical() -> None:
    """LSP navigation keys are named once (keymaps/keys.py) in both keymaps."""
    from yate.keymaps.keys import (
        FIND_REFS_KEY, FIND_REFS_VSC_KEY, GOTO_DEF_KEY, GOTO_DEF_VSC_KEY,
        HOVER_DOC_KEY, HOVER_POPUP_KEY,
    )

    _assert_shared_key_bindings(
        required={
            "vsc.py": frozenset({"GOTO_DEF_VSC_KEY", "FIND_REFS_VSC_KEY", "HOVER_POPUP_KEY"}),
            "vim.py": frozenset({"GOTO_DEF_KEY", "FIND_REFS_KEY", "HOVER_POPUP_KEY"}),
        },
        forbidden=frozenset({"gd", "gr", "<alt-g>", "<alt-r>", "<shift-k>"}),
        runtime=(
            ("vsc", GOTO_DEF_VSC_KEY, "goto_definition"),
            ("vsc", FIND_REFS_VSC_KEY, "find_references"),
            ("vsc", HOVER_POPUP_KEY, "show_hover_docs"),
            ("vim", GOTO_DEF_KEY, "goto_definition"),
            ("vim", FIND_REFS_KEY, "find_references"),
            ("vim", HOVER_POPUP_KEY, "show_hover_docs"),
            # Dual-row coexistence: the retained ``<f7>`` and the vim-style
            # ``K`` each resolve to ``show_hover_docs`` in both tables.
            ("vsc", HOVER_DOC_KEY, "show_hover_docs"),
            ("vsc", HOVER_POPUP_KEY, "show_hover_docs"),
            ("vim", HOVER_DOC_KEY, "show_hover_docs"),
            ("vim", HOVER_POPUP_KEY, "show_hover_docs"),
        ),
    )


def test_quickfix_keys_are_shared_and_identical() -> None:
    """Quickfix keys are named once (keymaps/keys.py) in both keymaps."""
    from yate.keymaps.keys import (
        QUICKFIX_NEXT_KEY, QUICKFIX_PANEL_KEY, QUICKFIX_PREV_KEY,
    )

    shared = frozenset({"QUICKFIX_NEXT_KEY", "QUICKFIX_PREV_KEY", "QUICKFIX_PANEL_KEY"})
    _assert_shared_key_bindings(
        required={"vsc.py": shared, "vim.py": shared},
        forbidden=frozenset({"<alt-j>", "<alt-k>", "<alt-q>"}),
        runtime=(
            ("vsc", QUICKFIX_NEXT_KEY, "quickfix_next"),
            ("vsc", QUICKFIX_PREV_KEY, "quickfix_prev"),
            ("vsc", QUICKFIX_PANEL_KEY, "quickfix_open"),
            ("vim", QUICKFIX_NEXT_KEY, "quickfix_next"),
            ("vim", QUICKFIX_PREV_KEY, "quickfix_prev"),
            ("vim", QUICKFIX_PANEL_KEY, "quickfix_open"),
        ),
    )


def test_macro_keys_are_shared_and_identical() -> None:
    """The three macro keys come from shared L0 constants in both keymaps (AC3)."""
    from yate.keymaps.keys import (
        MACRO_PLAY_KEY, MACRO_RECORD_KEY, MACRO_REPLAY_LAST_KEY,
    )

    shared = frozenset({"MACRO_RECORD_KEY", "MACRO_PLAY_KEY", "MACRO_REPLAY_LAST_KEY"})
    _assert_shared_key_bindings(
        required={"vsc.py": shared, "vim.py": shared},
        forbidden=frozenset({"<f10>", "<f11>", "<f12>", "<f7>"}),
        runtime=(
            ("vsc", MACRO_RECORD_KEY, "macro_record"),
            ("vsc", MACRO_PLAY_KEY, "macro_play"),
            ("vsc", MACRO_REPLAY_LAST_KEY, "macro_replay_last"),
            ("vim", MACRO_RECORD_KEY, "macro_record"),
            ("vim", MACRO_PLAY_KEY, "macro_play"),
            ("vim", MACRO_REPLAY_LAST_KEY, "macro_replay_last"),
        ),
    )


def test_soft_wrap_key_is_shared_and_identical() -> None:
    """The soft-wrap key is named once (keymaps/keys.py) in both keymaps."""
    from yate.keymaps.keys import SOFT_WRAP_KEY

    _assert_shared_key_bindings(
        required={"vsc.py": frozenset({"SOFT_WRAP_KEY"}),
                  "vim.py": frozenset({"SOFT_WRAP_KEY"})},
        forbidden=frozenset({"<alt-z>", "\x1bz"}),
        runtime=(("vsc", SOFT_WRAP_KEY, "toggle_soft_wrap"),
                 ("vim", SOFT_WRAP_KEY, "toggle_soft_wrap")),
    )


def test_jumplist_keys_are_shared_and_identical() -> None:
    """The jump-list / marks keys come from shared L0 constants (AC4)."""
    from yate.keymaps.keys import (
        JUMPLIST_BACK_KEY, JUMPLIST_FORWARD_KEY, MARKS_OVERLAY_KEY,
    )

    shared = frozenset({"JUMPLIST_BACK_KEY", "JUMPLIST_FORWARD_KEY", "MARKS_OVERLAY_KEY"})
    _assert_shared_key_bindings(
        required={"vsc.py": shared, "vim.py": shared},
        forbidden=frozenset({"<alt-left>", "<alt-right>", "<alt-m>",
                             "\x1b[1;3D", "\x1b[1;3C", "\x1bm"}),
        runtime=(
            ("vsc", JUMPLIST_BACK_KEY, "jump_back"),
            ("vsc", JUMPLIST_FORWARD_KEY, "jump_forward"),
            ("vsc", MARKS_OVERLAY_KEY, "marks_overlay"),
            ("vim", JUMPLIST_BACK_KEY, "jump_back"),
            ("vim", JUMPLIST_FORWARD_KEY, "jump_forward"),
            ("vim", MARKS_OVERLAY_KEY, "marks_overlay"),
        ),
        labels=(
            ("vsc", JUMPLIST_BACK_KEY, "<alt-left>"),
            ("vsc", JUMPLIST_FORWARD_KEY, "<alt-right>"),
            ("vsc", MARKS_OVERLAY_KEY, "<alt-m>"),
            ("vim", JUMPLIST_BACK_KEY, "<alt-left>"),
            ("vim", JUMPLIST_FORWARD_KEY, "<alt-right>"),
            ("vim", MARKS_OVERLAY_KEY, "<alt-m>"),
        ),
        keys_owned=shared,
    )


def test_editor_size_exemption_is_registered() -> None:
    """The exemption list is registered in BOTH the rule and the guard set.

    ``editor.py`` entered the set at the macro-replay wave; ``commands.py``
    joined at session-persist wave-3 (plan-d).  Since the single-source
    governance pass (audit IL3XKW M5) neither side keeps a length snapshot:
    the rule section 3.7 exemption list and :data:`SIZE_EXEMPT_FILES` are
    cross-checked in both directions, so either side drifting alone fails.
    """
    assert "editor.py" in SIZE_EXEMPT_FILES
    assert "commands.py" in SIZE_EXEMPT_FILES

    text = RULES.read_text(encoding="utf-8")
    start = text.index("- 豁免名单")
    end = text.index("- 负面清单", start)
    listed = set(re.findall(r"`([a-z_./]+\.py)`", text[start:end]))
    assert listed == set(SIZE_EXEMPT_FILES)


def test_toggle_comment_keys_are_shared_and_identical() -> None:
    """Ctrl+/ and ctrl+shift+/ each have one L0 source in both keymaps."""
    from yate.keymaps.keys import TOGGLE_COMMENT_KEY, TOGGLE_KEYMAP_KEY

    shared = frozenset({"TOGGLE_COMMENT_KEY", "TOGGLE_KEYMAP_KEY"})
    _assert_shared_key_bindings(
        required={"vsc.py": shared, "vim.py": shared},
        forbidden=frozenset({"\x1f", "<ctrl-/>", "ctrl+shift+/", "ctrl+shift+slash"}),
        runtime=(
            ("vsc", TOGGLE_COMMENT_KEY, "toggle_comment"),
            ("vsc", TOGGLE_KEYMAP_KEY, "toggle_keymap"),
            ("vim", TOGGLE_COMMENT_KEY, "toggle_comment"),
            ("vim", TOGGLE_KEYMAP_KEY, "toggle_keymap"),
        ),
        keys_owned=shared,
    )


def test_keyguard_helper_discriminates_one_sided_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The shared skeleton still catches every drift class (M2 negative drill).

    Stub ``keymaps/`` trees replace the module-level ``YATE`` root (the
    fixture restores it afterwards): a one-sided forbidden literal, a
    missing shared constant, and a runtime table bound to the wrong action
    must each fail the helper; the compliant stub must pass.  This pins the
    converged skeleton's discrimination power (audit IL3XKW M2).
    """
    keymaps_dir = tmp_path / "keymaps"
    keymaps_dir.mkdir()
    (keymaps_dir / "keys.py").write_text(
        '"""Stub key constants."""\n\nFOO_KEY: str = "<f9>"\n', encoding="utf-8"
    )
    monkeypatch.setattr(sys.modules[__name__], "YATE", tmp_path)

    def stub(which: str, *, refs_const: bool, literal: bool, action: str) -> None:
        row = (
            f'KeyBinding(parse_key(FOO_KEY), "{action}", "", "general")'
            if refs_const
            else f'KeyBinding(FOO_RAW, "{action}", "", "general")'
        )
        decoy = ', KeyBinding("<f9>", "decoy", "", "general")' if literal else ""
        (keymaps_dir / f"{which}.py").write_text(
            '"""Stub keymap."""\n'
            "from yate.keymaps.base import KeyBinding, Keymap, parse_key\n"
            "\n"
            'FOO_KEY: str = "<f9>"\n'
            'FOO_RAW: str = "\\x1b[20~"\n'
            "\n"
            f"class {which.capitalize()}Keymap(Keymap):\n"
            "    def build_bindings(self):\n"
            f"        return [{row}{decoy}]\n",
            encoding="utf-8",
        )

    def check() -> None:
        _assert_shared_key_bindings(
            required={"vsc.py": frozenset({"FOO_KEY"}), "vim.py": frozenset({"FOO_KEY"})},
            forbidden=frozenset({"<f9>"}),
            runtime=(("vsc", "<f9>", "foo_action"), ("vim", "<f9>", "foo_action")),
            keys_owned=frozenset({"FOO_KEY"}),
        )

    # One-sided literal: vsc spells the raw spec, the forbidden leg must bite.
    stub("vsc", refs_const=True, literal=True, action="foo_action")
    stub("vim", refs_const=True, literal=False, action="foo_action")
    with pytest.raises(AssertionError):
        check()

    # Missing shared constant: vim binds its own raw row, the required leg bites.
    stub("vsc", refs_const=True, literal=False, action="foo_action")
    stub("vim", refs_const=False, literal=False, action="foo_action")
    with pytest.raises(AssertionError):
        check()

    # Runtime drift: both AST legs pass, the table answers with a wrong action.
    stub("vim", refs_const=True, literal=False, action="wrong_action")
    with pytest.raises(AssertionError):
        check()

    # Compliant stub: constants referenced, no literals, lookup hits the action.
    stub("vim", refs_const=True, literal=False, action="foo_action")
    check()


def test_macro_take_pending_count_is_defined_on_both_keymaps_and_vsc_is_one() -> None:
    """``take_pending_count`` lives on the base and vim keymaps, not vsc.

    AST part: the ``Keymap`` and ``VimKeymap`` class bodies both define the
    method, while ``VscKeymap`` inherits the base default and defines none.
    Runtime part: the base and vsc answers are both ``1``, and the vim
    override returns an ``int`` (its default of ``1`` on a fresh keymap).
    """
    from yate.keymaps.base import Keymap
    from yate.keymaps.vim import VimKeymap
    from yate.keymaps.vsc import VscKeymap

    def method_names(path: str, class_name: str) -> set[str]:
        tree = ast.parse((YATE / "keymaps" / path).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == class_name:
                return {
                    item.name for item in node.body
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                }
        raise AssertionError(f"class {class_name} not found in {path}")

    assert "take_pending_count" in method_names("base.py", "Keymap")
    assert "take_pending_count" in method_names("vim.py", "VimKeymap")
    assert "take_pending_count" not in method_names("vsc.py", "VscKeymap")

    assert Keymap().take_pending_count() == 1
    assert VscKeymap().take_pending_count() == 1
    assert isinstance(VimKeymap().take_pending_count(), int)


def test_option_definitions_have_single_source() -> None:
    """Legal ranges and candidate sets are declared only in OPTION_SPECS.

    The yaterc loader and the ``:set`` completer must read their values
    from the shared table: a reintroduced literal range in the loader or
    a hard-coded enum candidate in the completer fails here.
    """
    config_src = (YATE / "config.py").read_text(encoding="utf-8")
    assert "OPTION_SPECS: tuple[OptionSpec, ...]" in config_src
    assert "domain=(3, 40)" in config_src
    assert "VALID_KEYMAPS" in config_src

    loader_src = (YATE / "yaterc_options.py").read_text(encoding="utf-8")
    start = loader_src.index("def _extract_options(")
    end = loader_src.index("\n\ndef _", start + 1)
    body = loader_src[start:end]
    assert "OPTION_SPECS" in body
    assert "spec.dedicated" in body
    assert "3 <= terminal_height" not in body
    assert "isinstance(tab_width" not in body
    assert "must be an integer between" not in body

    commands_src = (YATE / "commands.py").read_text(encoding="utf-8")
    start = commands_src.index("def _make_set_completer(")
    end = commands_src.index("\n\ndef _", start + 1)
    body = commands_src[start:end]
    assert "set_option_value_candidates" in body
    assert "(\"vsc\", \"vim\")" not in body
    assert "_FILETYPE_KEYS" not in commands_src
    assert 'invalid_message="' not in config_src


#: Frozen registry of the ``Any`` type positions that survive the
#: any-elimination-plan (N1 / N2 / N3).  Keys are ``<relative path>#<symbol
#: or field name>``; values are non-empty English reasons.  ``Any`` is
#: banned elsewhere in ``yate/``; every annotation-position hit must land in
#: this table, and every table entry must still match a live annotation
#: (a stale entry is the comment-drift failure the plan documents).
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


def _any_annotation_symbols(path: Path) -> set[str]:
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

    visit(_parsed_tree(path), None)
    return out


def _all_any_annotation_keys() -> set[str]:
    """Every ``ANY_REGISTRY``-shaped key over all ``yate/`` source files."""
    hits: set[str] = set()
    for path in _yate_files():
        hits |= _any_annotation_symbols(path)
    return hits


def test_any_annotations_are_registered() -> None:
    """Every annotation-position ``Any`` in ``yate/`` lands in ``ANY_REGISTRY``.

    Wave 6 of any-elimination-plan: ``Any`` is banned by default; the only
    legal positions are the registered N1/N2/N3 symbols -- library handles
    without a type surface (lupa), dynamic module / cross-layer handles the
    layer must not import (tree_sitter, Theme), and plugin pass-through
    shells.  Each registry value must be a non-empty English reason.
    """
    hits = _all_any_annotation_keys()
    assert hits <= set(ANY_REGISTRY), sorted(hits - set(ANY_REGISTRY))


def test_any_registry_has_no_dead_entries() -> None:
    """Every ``ANY_REGISTRY`` entry still matches a live annotation position.

    A stale entry means the code moved on but the registration did not --
    the exact comment-drift failure mode the plan documents -- so the
    registry must stay in lockstep with the surviving ``Any`` positions.
    """
    dead = set(ANY_REGISTRY) - _all_any_annotation_keys()
    assert dead == set(), sorted(dead)


#: Frozen ``# type: ignore`` registrations (arch-review P1-5).  The CI lint
#: job pins ``--pythonplatform Windows`` (typeshed gates Win32 stubs by the
#: analysis platform, pipeline #145), so the POSIX branch of ``pty_proc.py``
#: is genuinely unresolvable and the ctypes ``WinDLL`` handle is invisible
#: to the analyzer.  Section 3.3 bans both ``Any`` and ``# type: ignore``;
#: ``Any`` has ``ANY_REGISTRY`` and so must the suppression form, or the
#: ban only binds people who remember to check the rule text.  Keys are
#: ``<relative path>#<error code>``; values are non-empty English reasons.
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


def _type_ignore_sites() -> set[tuple[str, str]]:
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


def test_type_ignores_are_registered() -> None:
    """Every ``# type: ignore`` in ``yate/`` lands in ``TYPE_IGNORE_REGISTRY``.

    Section 3.3 bans suppressions exactly like ``Any``; this guard plus its
    reverse twin give the ban an enforcement surface instead of relying on
    reviewers remembering the rule text (arch-review P1-5).
    """
    hits = _type_ignore_sites()
    registered = {tuple(key.split("#", 1)) for key in TYPE_IGNORE_REGISTRY}
    assert hits <= registered, sorted(hits - registered)


def test_type_ignore_registry_has_no_dead_entries() -> None:
    """Every ``TYPE_IGNORE_REGISTRY`` entry still matches a live suppression.

    A stale entry would claim a suppression exists where the code moved on;
    the registry must stay in lockstep with the surviving ignores.
    """
    registered = {tuple(key.split("#", 1)) for key in TYPE_IGNORE_REGISTRY}
    dead = registered - _type_ignore_sites()
    assert dead == set(), sorted(dead)


def test_ts_and_dev_grammar_groups_match() -> None:
    """``dev`` and ``ts`` extras declare the identical tree-sitter set (E5).

    The 25-line grammar list used to be duplicated in pyproject.toml with
    only a ``keep in sync`` comment holding the two copies together -- the
    two-place-sync pattern the rule text elsewhere outlaws.  A grammar added
    to one group but not the other fails here.
    """
    import tomllib

    data = tomllib.loads((PROJECT / "pyproject.toml").read_text(encoding="utf-8"))
    optional = data["project"]["optional-dependencies"]

    def grammar_specs(group: str) -> set[str]:
        return {dep for dep in optional[group] if dep.startswith("tree-sitter")}

    dev, ts = grammar_specs("dev"), grammar_specs("ts")
    assert dev == ts, f"dev-only: {sorted(dev - ts)} | ts-only: {sorted(ts - dev)}"


def test_editorconfig_parser_is_l0_ui_free() -> None:
    """``editorconfig.py`` stays a pure L0 UI-free leaf (R4 / R12).

    The parser reads ``.editorconfig`` files and emits immutable data only;
    it may import ``yate.logs`` for tracing but never reaches up into the
    editor, app, session, component or flow layers, nor Textual, nor type
    shorthands banned by R2 / R6 and the any-elimination rule.
    """
    path = YATE / "editorconfig.py"
    assert path.exists()
    assert _layer_rank("editorconfig.py") == 0
    forbidden = (
        "yate.editor",
        "yate.app",
        "yate.session",
        "yate.editor_components",
        "yate.flows",
    )
    assert not any(
        module.startswith(forbidden) for module in _yate_imports(path)
    ), path
    tree = _parsed_tree(path)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            assert not (
                node.module == "textual" or node.module.startswith("textual.")
            ), node.module
    assert not _protocol_classes(path)
    assert "TYPE_CHECKING" not in path.read_text(encoding="utf-8")
    assert _any_annotation_symbols(path) == set()
