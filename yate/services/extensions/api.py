"""Extension-visible API contract.

:class:`ExtensionContext` is the concrete service bundle handed to a
running extension, :class:`ExtensionAPI` is the surface scripts program
against -- the ``api.*`` bridges (events / lsp / highlight / syntax /
sprites / ui / theme / clipboard / docs / actions / data) plus the
``bind_action`` / ``unbind_key`` key rebinding primitives -- and the
rollback-scope aliases support the loader's A13 snapshot-restore
semantics.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from yate.editor_core.buffer import TextBuffer
from yate.editor_core.document import Document
from yate.editor_lsp.manager import LspManager
from yate.keymaps.base import ActionFunc, KeyBinding, Keymap
from yate.keymaps.registry import KeymapSet
from yate.logs import tracing
from yate.registries import (
    Action,
    ActionRegistry,
    ArgCompleter,
    Command,
    CommandFunc,
    CommandRegistry,
)
from yate.services.extensions.bridges import (
    ActionExtensionBridge,
    CanvasControls,
    CanvasOpener,
    ClipboardExtensionBridge,
    DataExtensionBridge,
    DocsExtensionBridge,
    EventExtensionBridge,
    HighlightExtensionBridge,
    LspExtensionBridge,
    SpriteExtensionBridge,
    SyntaxExtensionBridge,
    ThemeExtensionBridge,
    UiExtensionBridge,
)
from yate.services.events import EventHub
from yate.services.shell import ShellResult, run_argv, shell_cwd
from yate.services.workspace import Workspace
from yate.session import EditorSession

#: Trace logger ("yate.services.extensions.api"); silent unless yate_trace is on.
log = tracing.get_logger(__name__)

#: One undo step of a loading scope: drop whatever a single ``api.register_*``
#: / ``api.bind_key`` / ``api.bind_action`` / ``api.unbind_key`` call just
#: added (A13 snapshot-restore rollback).
type RollbackHook = Callable[[], None]

#: ``api.command`` decorator: takes the handler, returns it unchanged.
type CommandDecorator = Callable[[CommandFunc], CommandFunc]

#: An extension-supplied callback of unknown shape.  Extension code is a
#: user-code boundary: the loader registers and forwards it without
#: inspecting it, so the shape stays deliberately open (``object`` keeps
#: the boundary honest while letting wrapped results flow back to plugins).
type AnyCallback = Callable[..., object]


def _no_ui_canvas(
    cols: int,
    rows: int,
    on_key: Callable[[str], None],
    on_tick: Callable[[], None],
    on_close: Callable[[], None],
) -> CanvasControls:
    """Default :data:`CanvasOpener`: refuse, no UI host is attached.

    Keeps :class:`ExtensionContext` tail-extensible: a context built by hand
    (tests, headless call sites) keeps working, and a script that asks for a
    canvas gets a loud error instead of a silently dead handle.
    """
    _ = cols, rows, on_key, on_tick, on_close
    raise RuntimeError("no UI host")


def _argv_values(argv: Sequence[str]) -> list[str]:
    """Return a string vector from a Python sequence or a 1-based Lua table.

    lupa exposes Lua tables as mapping-like objects whose iteration yields
    integer keys; ``values()`` is the only reliable way to read the argv
    entries.  Entries are validated here so a wrong type raises a clear
    ``TypeError`` instead of failing later inside ``" ".join``.
    """
    values = getattr(argv, "values", None)
    if callable(values):
        reader = cast(Callable[[], Iterable[object]], values)
        items = list(reader())
    else:
        items = list(argv)
    vector: list[str] = []
    for item in items:
        if not isinstance(item, str):
            raise TypeError("shell_argv entries must be strings")
        vector.append(item)
    return vector


def _coerce_completer_result(raw: object) -> list[str]:
    """Coerce an arg_completer return value to list[str].

    Python list passes through; a Lua table (duck-typed as a non-list
    object with a callable ``keys`` method) is walked by 1-based index
    up to ``len``; non-string elements are skipped (no ``tostring``
    coercion -- ``"table: 0x..."`` would pollute candidates); anything
    else (None, str, number) degrades to ``[]``.
    """
    if raw is None:
        return []
    if isinstance(raw, list):
        # isinstance() on a bare ``object`` narrows to list[Unknown]; cast
        # to the precise element type so strict mode stays clean.
        return [s for s in cast("list[object]", raw) if isinstance(s, str)]
    # Lua table via lupa: duck-typed by callable .keys() + __len__.
    if callable(getattr(raw, "keys", None)):
        length_fn = getattr(raw, "__len__", None)
        if not callable(length_fn):
            return []
        try:
            length_value = length_fn()
        except (TypeError, ValueError) as exc:
            log.debug("cannot take Lua table length: %s", exc)
            return []
        # Lua ``#t`` is always an integer; anything else degrades to [].
        if not isinstance(length_value, int):
            return []
        out: list[str] = []
        getitem = getattr(raw, "__getitem__", None)
        if not callable(getitem):
            return []
        for index in range(1, length_value + 1):
            try:
                value = getitem(index)
            except (KeyError, IndexError):
                break
            if isinstance(value, str):
                out.append(value)
        return out
    return []


@dataclass
class ExtensionContext:
    """The concrete services an extension script drives.

    Built by the editor once everything is constructed and handed to
    :class:`ExtensionAPI`; extensions reach it through ``api.app`` (advanced
    use) or through the narrow accessors on the API.
    """

    session: EditorSession
    workspace: Workspace
    lsp: LspManager
    keymaps: KeymapSet
    actions: ActionRegistry
    commands: CommandRegistry
    #: ``message(text)`` -- report on the message line.
    message: Callable[[str], None]
    #: ``run_shell(command, show_output)`` -- synchronous shell command.
    run_shell: Callable[[str, bool], ShellResult | None]
    #: ``open_path(path)`` -- open a file/folder in the editor.
    open_path: Callable[[Path], None]
    #: ``save()`` -- save the active document.
    save: Callable[[], None]
    #: ``run_action(name)`` -- run a named action through the editor's key
    #: UI dispatch; the bool result says whether the action was known.
    run_action: Callable[[str], bool]
    #: ``set_theme(name)`` -- switch the color theme (R13: the editor only
    #: triggers the switch, widget styles stay component-owned).
    set_theme: Callable[[str], None]
    #: ``active_theme_name()`` -- the active theme's name.
    active_theme_name: Callable[[], str]
    #: ``open_canvas(cols, rows, on_key, on_tick, on_close)`` -- open a modal
    #: canvas screen.  The default refuses: a context built without a UI host
    #: (tests, headless paths) cannot push a screen.
    open_canvas: CanvasOpener = _no_ui_canvas


class ExtensionAPI:
    """The surface exposed to extension scripts."""

    def __init__(self, ctx: ExtensionContext, events: EventHub | None = None) -> None:
        self._ctx = ctx
        #: Registration rollback scope (audit A13): undo thunks recorded
        #: while one ``setup`` runs; ``None`` when no scope is active (the
        #: normal state outside
        #: :meth:`ExtensionLoader.load_file
        #: <yate.services.extensions.loader.ExtensionLoader.load_file>`).
        #: Initialized first: the bridges below record into it.
        self._scope: list[RollbackHook] | None = None
        self._lsp = LspExtensionBridge(ctx.lsp, self._record_undo)
        self._highlight = HighlightExtensionBridge(self._record_undo)
        self._syntax = SyntaxExtensionBridge(self._record_undo)
        self._sprites = SpriteExtensionBridge(self._record_undo)
        self._ui = UiExtensionBridge(self._record_undo, ctx.open_canvas)
        # ``None`` (standalone construction in tests) gets a private hub:
        # nothing emits into it, so subscriptions simply never fire.
        self._events = EventExtensionBridge(
            events if events is not None else EventHub(), self._record_undo
        )
        self._theme = ThemeExtensionBridge(ctx.set_theme, ctx.active_theme_name)
        self._clipboard = ClipboardExtensionBridge()
        self._docs = DocsExtensionBridge(ctx.session)
        self._actions = ActionExtensionBridge(ctx.actions, ctx.run_action)
        self._data = DataExtensionBridge()

    # ------------------------------------------------------- rollback scope

    def start_scope(self) -> None:
        """Begin recording registrations for rollback (loader use, A13).

        A stale active scope (defensive: ``load_file`` does not re-enter)
        is dropped with a warning.
        """
        if self._scope is not None:
            log.warning(
                "extension scope restarted: %d pending undo entries dropped",
                len(self._scope),
            )
        self._scope = []

    def end_scope(self) -> None:
        """Accept the recorded registrations (successful ``setup``)."""
        self._scope = None

    def rollback_scope(self) -> None:
        """Undo the recorded registrations in reverse order (audit A13).

        Snapshot-restore semantics: a registration that replaced an
        earlier entry restores that entry; a brand-new registration is
        removed.  A no-op when no scope is active.  Public because the
        loader (:mod:`yate.services.extensions.loader`) drives the scope.
        """
        if self._scope is None:
            return
        for undo in reversed(self._scope):
            undo()
        self._scope = None

    def _record_undo(self, undo: RollbackHook) -> None:
        """Record one pre-built undo thunk into the active scope (A13).

        No-op outside a scope, so registrations made by already-loaded
        extensions (``:trust`` reload path) stay permanent.
        """
        if self._scope is not None:
            self._scope.append(undo)

    def _record_action_snapshot(self, name: str) -> None:
        """Record the undo thunk for an action registration (audit A13)."""
        if self._scope is None:
            return
        previous = self._ctx.actions.get(name)

        def undo(
            name: str = name, previous: Action | None = previous
        ) -> None:
            if previous is None:
                self._ctx.actions.unregister(name)
            else:
                self._ctx.actions.register(name, previous.func, previous.description)

        self._scope.append(undo)

    def _record_command_snapshot(self, name: str) -> None:
        """Record the undo thunk for a ``:`` command registration (A13)."""
        if self._scope is None:
            return
        previous = self._ctx.commands.get(name)

        def undo(
            name: str = name, previous: Command | None = previous
        ) -> None:
            if previous is None:
                self._ctx.commands.unregister(name)
            else:
                self._ctx.commands.register(
                    name, previous.func, previous.description, previous.arg_completer
                )

        self._scope.append(undo)

    # ------------------------------------------------------------- accessors

    def _keymap_targets(self, keymap: str) -> list[str]:
        """Resolve the *keymap* argument to the keymap names to touch.

        ``both`` targets vsc and vim; the legacy ``normal`` alias means
        ``vsc``.  Shared by :meth:`bind_key` / :meth:`bind_action` /
        :meth:`unbind_key` (Lua callers pass the keymap positionally, so
        all three need the identical resolution).
        """
        if keymap == "both":
            return ["vsc", "vim"]
        return ["vsc"] if keymap == "normal" else [keymap]

    def _keymap_or_warn(self, target: str, caller: str) -> Keymap | None:
        """The keymap *target*, or ``None`` after a warning naming it.

        A misspelled keymap name used to bind nothing and stay silent
        (S34); the warning lists the registered names so the typo is
        visible in the trace log.
        """
        km = self._ctx.keymaps.get(target)
        if km is None:
            log.warning(
                "%s: unknown keymap %r (available: %s)",
                caller,
                target,
                ", ".join(self._ctx.keymaps.names()),
            )
        return km

    @property
    def app(self) -> ExtensionContext:
        """The host context (advanced use; prefer the narrow accessors)."""
        return self._ctx

    @property
    def buffer(self) -> TextBuffer:
        """The buffer of the active document."""
        return self._ctx.session.buffer

    @property
    def doc(self) -> Document:
        """The active document."""
        return self._ctx.session.doc

    @property
    def workspace(self) -> Workspace:
        """The open workspace."""
        return self._ctx.workspace

    @property
    def keymaps(self) -> KeymapSet:
        """The loaded keymap set (``vsc`` / ``vim``)."""
        return self._ctx.keymaps

    @property
    def lsp(self) -> LspExtensionBridge:
        """Register language servers (autocomplete/diagnostics)."""
        return self._lsp

    @property
    def highlight(self) -> HighlightExtensionBridge:
        """Register custom syntax highlighters (``api.highlight.register``)."""
        return self._highlight

    @property
    def syntax(self) -> SyntaxExtensionBridge:
        """Register tree-sitter grammars (``api.syntax.register_tree_sitter``)."""
        return self._syntax

    @property
    def sprites(self) -> SpriteExtensionBridge:
        """Register custom screensaver characters (``api.sprites.register``)."""
        return self._sprites

    @property
    def ui(self) -> UiExtensionBridge:
        """Contribute status bar segments and canvases (``api.ui.*``)."""
        return self._ui

    @property
    def events(self) -> EventExtensionBridge:
        """Subscribe to editor events (``api.events.subscribe``)."""
        return self._events

    @property
    def theme(self) -> ThemeExtensionBridge:
        """Switch/read the color theme (``api.theme.set`` / ``active``)."""
        return self._theme

    @property
    def clipboard(self) -> ClipboardExtensionBridge:
        """Read and write the system clipboard (``api.clipboard.set``/``get``)."""
        return self._clipboard

    @property
    def docs(self) -> DocsExtensionBridge:
        """Read-only view of the open documents (``api.docs.all``/``is_open``)."""
        return self._docs

    @property
    def actions(self) -> ActionExtensionBridge:
        """Run registered actions by name (``api.actions.run``)."""
        return self._actions

    @property
    def data(self) -> DataExtensionBridge:
        """Read/write small documents under ``~/.yate/data`` (``api.data``)."""
        return self._data

    # ------------------------------------------------------------ registrars

    def _guarded_callback(self, what: str, func: AnyCallback) -> AnyCallback:
        """Wrap a user callback so a runtime failure reports, never crashes.

        Load-time failures are already contained by the loader's rollback
        scope; callbacks keep running long after ``setup`` returned, so a
        raise inside one would otherwise propagate into dispatch code and
        take the whole app down.  The wrapper mirrors the loader's error
        shape (``extension <what>: <Exc>: <msg>``) on the message line and
        logs the full traceback.
        """

        def guarded(*args: Any, **kwargs: Any) -> Any:
            try:
                return func(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001 - user code, never crash the app
                log.exception("extension %s callback failed", what)
                self._ctx.message(f"extension {what}: {type(exc).__name__}: {exc}")

        return guarded

    def _guarded_completer(self, name: str, completer: ArgCompleter) -> ArgCompleter:
        """Wrap an extension ``arg_completer`` so a raise degrades to none.

        Unlike :meth:`_guarded_callback` the wrapper cannot report on the
        message line -- it runs while the ex line / palette is mid-completion
        -- so it logs the traceback and returns ``[]``: a failing candidate
        source shows *no* candidates instead of crashing the Tab path
        (``cmdline_completions.py``, ``editor_components/palette.py``).
        """

        def guarded(prefix: str) -> list[str]:
            try:
                raw = completer(prefix)
                return _coerce_completer_result(raw)
            except Exception:  # noqa: BLE001 - user code, never crash the app
                log.exception("extension command %s arg_completer raised", name)
                return []

        return guarded

    def register_action(self, name: str, func: AnyCallback, description: str = "") -> None:
        """Register a named action (usable from key maps / commands)."""
        self._record_action_snapshot(name)
        self._ctx.actions.register(
            name,
            self._guarded_callback(f"action {name}", func),
            description=description or "extension action",
        )

    def bind_key(  # noqa: Any - extension-supplied callbacks, untyped boundary
        self,
        key_spec: str,
        callback: AnyCallback | None = None,
        keymap: str = "vsc",
        description: str = "extension binding",
        category: str = "extension",
    ) -> AnyCallback:
        """Bind *key_spec* in the named keymap (``vsc``/``vim``/``both``).

        Can be used as a decorator when *callback* is omitted.  The legacy
        name ``normal`` is accepted as an alias for ``vsc``.  An unknown
        keymap name binds nothing and is reported as a warning listing the
        registered names.  The parameters after *callback* also accept
        positional arguments: Lua extension scripts cannot pass keyword
        arguments through the lupa bridge, so the Lua API library calls
        this as ``bind_key(spec, fn, keymap)``; Python callers keep using
        keywords.
        """

        def _do(func: AnyCallback) -> AnyCallback:
            for target in self._keymap_targets(keymap):
                km = self._keymap_or_warn(target, "bind_key")
                if km is None:
                    continue
                raw = km.normalize_key(key_spec)
                previous = km.lookup(raw)
                if self._scope is not None:
                    def undo(
                        km: Keymap = km,
                        raw: str = raw,
                        previous: KeyBinding | None = previous,
                    ) -> None:
                        if previous is None:
                            km.remove_binding(raw)
                        else:
                            km.add_binding(
                                raw, previous.action, previous.description,
                                previous.category,
                            )

                    self._scope.append(undo)
                km.add_binding(
                    key_spec,
                    # The guarded wrapper is ActionFunc-shaped for keymap
                    # dispatch (called with one context, result ignored);
                    # the cast only restates that call-site contract.
                    cast(ActionFunc, self._guarded_callback(f"binding {key_spec}", func)),
                    description, category,
                )
            return func

        return _do(callback) if callback is not None else _do

    def bind_action(
        self,
        key_spec: str,
        action_name: str,
        keymap: str = "vsc",
        description: str = "",
        category: str = "extension",
    ) -> None:
        """Bind *key_spec* to the registered action *action_name*.

        The keymap resolution mirrors :meth:`bind_key`: ``both`` targets the
        vsc and vim keymaps, the legacy ``normal`` alias means ``vsc``, and
        an unknown name binds nothing and is reported as a warning listing
        the registered keymaps.  Actions bind by name, so the action must be
        registered first (register, then bind): an unknown name binds
        nothing and is reported as a warning listing the registered
        actions.  A previous binding of the same key is restored on
        rollback (A13).  Unlike :meth:`bind_key` there is no decorator
        form -- the action is referenced by name, not passed in.
        """
        if self._ctx.actions.get(action_name) is None:
            # Bind-by-name fails loudly on a typo (the binding would dispatch
            # to nothing and the key would fall through): name the registered
            # actions so the mistake is visible, same shape as the unknown
            # keymap warning below.
            log.warning(
                "bind_action: unknown action %r (available: %s)",
                action_name,
                ", ".join(self._ctx.actions.names()),
            )
            return
        for target in self._keymap_targets(keymap):
            km = self._keymap_or_warn(target, "bind_action")
            if km is None:
                continue
            raw = km.normalize_key(key_spec)
            previous = km.lookup(raw)
            if self._scope is not None:
                def undo(
                    km: Keymap = km,
                    raw: str = raw,
                    previous: KeyBinding | None = previous,
                ) -> None:
                    if previous is None:
                        km.remove_binding(raw)
                    else:
                        km.add_binding(
                            raw, previous.action, previous.description,
                            previous.category,
                        )

                self._scope.append(undo)
            km.add_binding(
                key_spec, action_name, description or f"action {action_name}",
                category,
            )

    def unbind_key(self, key_spec: str, keymap: str = "vsc") -> bool:
        """Remove the binding for *key_spec* from the named keymap.

        The keymap resolution mirrors :meth:`bind_key`; ``both`` removes the
        key from the vsc and vim keymaps alike.  Returns ``True`` when any
        target keymap actually dropped a binding, ``False`` when the key was
        unbound everywhere or the keymap name is unknown (the latter also
        reported as a warning).  A rollback scope records a restore thunk,
        so a failing ``setup`` brings the previous binding back (A13).
        """
        removed = False
        for target in self._keymap_targets(keymap):
            km = self._keymap_or_warn(target, "unbind_key")
            if km is None:
                continue
            raw = km.normalize_key(key_spec)
            previous = km.lookup(raw)
            if self._scope is not None:
                def undo(
                    km: Keymap = km,
                    raw: str = raw,
                    previous: KeyBinding | None = previous,
                ) -> None:
                    if previous is not None:
                        km.add_binding(
                            raw, previous.action, previous.description,
                            previous.category,
                        )

                self._scope.append(undo)
            if km.remove_binding(raw):
                removed = True
        return removed

    def command(
        self, name: str, description: str = "extension command",
        arg_completer: ArgCompleter | None = None,
    ) -> CommandDecorator:
        """Decorator registering a ``:`` command.

        The function receives the raw argument string after the command name.
        """

        def _decorator(func: CommandFunc) -> CommandFunc:
            self._record_command_snapshot(name)
            guarded_completer = (
                None if arg_completer is None
                else self._guarded_completer(name, arg_completer)
            )
            self._ctx.commands.register(
                name, self._guarded_callback(f"command {name}", func),
                description, guarded_completer,
            )
            return func

        return _decorator

    def register_command(
        self, name: str, func: CommandFunc, description: str = "",
        arg_completer: ArgCompleter | None = None,
    ) -> None:
        """Register a ``:`` command (the non-decorator form)."""
        self._record_command_snapshot(name)
        guarded_completer = (
            None if arg_completer is None
            else self._guarded_completer(name, arg_completer)
        )
        self._ctx.commands.register(
            name,
            self._guarded_callback(f"command {name}", func),
            description or "extension command",
            guarded_completer,
        )

    # -------------------------------------------------------------- services

    def message(self, text: str) -> None:
        """Show *text* on the message line."""
        self._ctx.message(text)

    def shell(self, command: str) -> ShellResult | None:
        """Run *command* synchronously without showing its output."""
        return self._ctx.run_shell(command, False)

    def shell_argv(self, argv: Sequence[str]) -> ShellResult:
        """Run *argv* without a shell; no metacharacter interpretation.

        Like :meth:`shell`, this is a synchronous, silent, full-permission
        interface -- the only difference is that the program vector never
        goes through the system shell.  The Lua side passes a 1-based
        table; the boundary adapter reads its values, so the return value
        is never ``None``.  A missing executable comes back as
        a :class:`ShellResult` with a non-zero return code; an empty vector
        raises :class:`ValueError`.  The process still runs with the full
        permissions of the current user: this is not a sandbox.
        """
        doc = self._ctx.session.doc
        cwd = shell_cwd(
            self._ctx.workspace.root,
            doc.path.parent if doc.path is not None else None,
        )
        return run_argv(_argv_values(argv), cwd=cwd)

    def open_path(self, path: str | Path) -> None:
        """Open *path* (file or folder) in the editor."""
        self._ctx.open_path(Path(path))

    def save(self) -> None:
        """Save the active document."""
        self._ctx.save()
