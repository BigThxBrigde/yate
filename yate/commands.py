"""The built-in ``:`` command table.

The registry itself lives in :mod:`yate.registries` (a leaf module, also used
by the extension API); this module wires the built-in commands against a
concrete :class:`~yate.editor.Editor` -- the ex command line is the editor's
own command surface.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import cast

from yate.config import (
    OPTION_SPECS,
    SET_OPTION_SPECS,
    SetOption,
    set_option_names,
    set_option_value_candidates,
)
from yate.editor import Editor
from yate.editor_syntax import (
    available_filetypes,
    format_filetype_candidates,
    language_name,
)
from yate.flows.session_flows import DEFAULT_SLOT
from yate.keymaps.keys import MACRO_REGISTER_CHARS
from yate.logs import tracing
from yate.registries import ArgCompleter, CommandRegistry
from yate.session import MARK_NAME_CHARS
from yate.services import yxp
from yate.services.workspace import path_matches

__all__ = ["CommandRegistry", "register_commands"]

log = tracing.get_logger(__name__)

#: ``:set`` lookup index: every accepted spelling -> its spec (A8 -- the
#: option knowledge lives in :data:`yate.config.SET_OPTION_SPECS` only).
#: Public so the guards in ``tests/test_set_options.py`` can pin the
#: table <-> apply contract without private access.
SET_OPTION_INDEX: dict[str, SetOption] = {
    spelling: spec
    for spec in SET_OPTION_SPECS
    for spelling in (spec.name, *spec.aliases)
}

#: The apply mapping: canonical option name -> how the editor applies the
#: parsed value (public for the same guard reason as
#: :data:`SET_OPTION_INDEX`).  Parsing and validation live in the option
#: table; this side effect layer (plus its success messages) is the L3
#: command duty.
SET_APPLY: dict[str, Callable[[Editor, object], None]] = {}


def _apply_filetype(editor: Editor, value: object) -> None:
    """Apply ``:set filetype`` (any spelling; empty/``auto`` re-detects)."""
    editor.set_filetype(cast(str, value))


def _apply_fileformat(editor: Editor, value: object) -> None:
    """Apply ``:set fileformat`` to the current document."""
    editor.set_fileformat(cast(str, value))


def _apply_fileencoding(editor: Editor, value: object) -> None:
    """Apply ``:set fileencoding`` to the current document."""
    editor.set_fileencoding(cast(str, value))


def _apply_keymap(editor: Editor, value: object) -> None:
    """Apply ``:set keymap``."""
    editor.select_keymap(cast(str, value))


def _apply_theme(editor: Editor, value: object) -> None:
    """Apply ``:set theme``."""
    editor.set_theme(cast(str, value))


def _apply_shell(editor: Editor, value: object) -> None:
    """Apply ``:set shell`` (takes effect on the next terminal)."""
    editor.config.shell = cast(str, value)
    editor.message(
        "shell set; the new value applies to the next terminal "
        "(restart it with any key after exit)",
        kind="ok",
    )


def _apply_terminal_height(editor: Editor, value: object) -> None:
    """Apply ``:set terminal_height`` (rows, 3..40)."""
    height = cast(int, value)
    editor.config.terminal_height = height
    editor.terminal_panel.apply_height(height)
    editor.message(f"terminal height: {height} rows", kind="ok")


def _apply_show_hidden(editor: Editor, value: object) -> None:
    """Apply ``:set show_hidden``."""
    shown = cast(bool, value)
    editor.set_show_hidden(shown)
    editor.message(f"hidden files {'shown' if shown else 'hidden'}", kind="ok")


def _apply_readonly(editor: Editor, value: object) -> None:
    """Apply ``:set readonly`` (the view reports the state itself)."""
    editor.set_readonly(cast(bool, value))


def _apply_support_mouse(editor: Editor, value: object) -> None:
    """Apply ``:set support_mouse`` (the event gate reads it per dispatch)."""
    enabled = cast(bool, value)
    editor.config.support_mouse = enabled
    if not enabled:
        # The app gate now drops every MouseEvent: no MouseUp path can
        # release captures or clear drag flags, so cancel them explicitly
        # (a mid-drag toggle must not leave the state locked).
        editor.cancel_mouse_state()
    editor.message(f"mouse support {'on' if enabled else 'off'}", kind="ok")


def _apply_which_key(editor: Editor, value: object) -> None:
    """Apply ``:set which_key`` (the flow reads it per refresh).

    The flow module receives a ``Callable[[], bool]`` predicate over
    ``editor.config.which_key``, so the next
    :meth:`~yate.flows.whichkey_flows.WhichKeyFlows.refresh` already sees the
    new value; we only have to clear the panel when it goes off (otherwise
    it lingers with the stale pinned sheet visible) and re-render when it
    comes back on (so the operator-armed chord state repaints immediately).
    """
    enabled = cast(bool, value)
    editor.config.which_key = enabled
    if not enabled:
        editor.whichkey.clear()
    editor.refresh_ui()
    editor.message(f"which-key panel {'on' if enabled else 'off'}", kind="ok")


def _apply_which_key_auto(editor: Editor, value: object) -> None:
    """Apply ``:set which_key_auto`` (the flow reads it per refresh).

    :meth:`~yate.flows.whichkey_flows.WhichKeyFlows.refresh` is the single
    decision point: it consults the new ``editor.config.which_key_auto``
    value and keeps the pinned sheet when one is active (the pinned branch
    wins over the auto-trigger gate).  We therefore only store the value,
    trigger one refresh and report -- never calling ``clear()`` here, which
    would wipe a pinned panel on turn-off.
    """
    enabled = cast(bool, value)
    editor.config.which_key_auto = enabled
    editor.refresh_ui()
    editor.message(f"which-key auto trigger {'on' if enabled else 'off'}", kind="ok")


def _apply_wrap(editor: Editor, value: object) -> None:
    """Apply ``:set wrap`` (message and repaint are the editor's duty).

    :meth:`~yate.editor.Editor.set_soft_wrap` owns the state change, the
    confirmation message and the repaint, so the toggle action and this
    command share a single reporting path.
    """
    editor.set_soft_wrap(cast(bool, value))


def _apply_git_enable(editor: Editor, value: object) -> None:
    """Apply ``:set git_enable`` (delegates to Editor.set_git_enabled)."""
    editor.set_git_enabled(cast(bool, value))


def _apply_git_poll_interval(editor: Editor, value: object) -> None:
    """Apply ``:set git_poll_interval`` (the next mount applies it)."""
    interval = cast(int, value)
    editor.config.git_poll_interval = interval
    editor.message(f"git poll interval: {interval}s (next mount)", kind="ok")


def _apply_file_watch(editor: Editor, value: object) -> None:
    """Apply ``:set file_watch`` (delegates to Editor.set_file_watch_enabled)."""
    editor.set_file_watch_enabled(cast(bool, value))


def _apply_file_watch_interval(editor: Editor, value: object) -> None:
    """Apply ``:set file_watch_interval`` (the next mount applies it)."""
    interval = cast(int, value)
    editor.config.file_watch_interval = interval
    editor.message(f"file watch interval: {interval}s (next mount)", kind="ok")


def _apply_session_persist(editor: Editor, value: object) -> None:
    """Apply ``:set session_persist`` (the save/restore gates read it per call)."""
    enabled = cast(bool, value)
    editor.config.session_persist = enabled
    editor.message(f"session persistence {'on' if enabled else 'off'}", kind="ok")


def _apply_session_restore(editor: Editor, value: object) -> None:
    """Apply ``:set session_restore`` (the startup gate reads it per launch)."""
    enabled = cast(bool, value)
    editor.config.session_restore = enabled
    editor.message(
        f"startup session restore {'on' if enabled else 'off'} (next launch)",
        kind="ok",
    )


def _apply_mru_size(editor: Editor, value: object) -> None:
    """Apply ``:set mru_size`` (trim the in-memory list immediately)."""
    size = cast(int, value)
    editor.config.mru_size = size
    editor.session.recent.trim(size)
    editor.message(f"mru size: {size}", kind="ok")


SET_APPLY.update(
    filetype=_apply_filetype,
    keymap=_apply_keymap,
    theme=_apply_theme,
    shell=_apply_shell,
    terminal_height=_apply_terminal_height,
    show_hidden=_apply_show_hidden,
    readonly=_apply_readonly,
    support_mouse=_apply_support_mouse,
    which_key=_apply_which_key,
    which_key_auto=_apply_which_key_auto,
    wrap=_apply_wrap,
    git_enable=_apply_git_enable,
    git_poll_interval=_apply_git_poll_interval,
    file_watch=_apply_file_watch,
    file_watch_interval=_apply_file_watch_interval,
    session_persist=_apply_session_persist,
    session_restore=_apply_session_restore,
    mru_size=_apply_mru_size,
    fileformat=_apply_fileformat,
    fileencoding=_apply_fileencoding,
)

#: Language codes accepted by ``:manual``.
_MANUAL_LANGS: tuple[str, ...] = ("en", "zh")


def _strip_quotes(text: str) -> str:
    """Strip one surrounding quote pair from *text* when present.

    Only a matching ``"`` or ``'`` pair that wraps the whole string is
    removed; an unpaired quote, a single character or an empty string is
    returned unchanged, so unquoted paths with spaces keep working.
    """
    if len(text) >= 2 and text[0] in "\"'" and text[0] == text[-1]:
        return text[1:-1]
    return text


def _split_paths(args: str) -> list[str]:
    """Split an ex argument string into path tokens, quote-aware.

    Whitespace separates tokens unless it sits inside a ``"`` or ``'``
    section; the quote characters themselves are stripped and never appear
    in a token.  An unclosed quote keeps everything up to the end of the
    line as a single token (best effort for a forgotten closing quote).
    Empty tokens produced by adjacent quotes are discarded.
    """
    tokens: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    for ch in args:
        if quote is not None:
            if ch == quote:
                quote = None
            else:
                buf.append(ch)
        elif ch in "\"'":
            quote = ch
        elif ch.isspace():
            if buf:
                tokens.append("".join(buf))
                buf = []
        else:
            buf.append(ch)
    if buf:
        tokens.append("".join(buf))
    return tokens


def _make_theme_completer(editor: Editor) -> ArgCompleter:
    """Completer for ``:theme`` / ``:colorscheme`` (names via the editor)."""
    def _complete(prefix: str) -> list[str]:
        return [t for t in editor.theme_names() if t.startswith(prefix) and t != prefix]
    return _complete


def _filetype_completer(prefix: str) -> list[str]:
    """Completer for ``:filetype`` and its aliases (``auto`` + registry)."""
    vals = ("auto", *available_filetypes())
    return [v for v in vals if v.startswith(prefix) and v != prefix]


def _set_value_source(key: str) -> str:
    """The dynamic candidate source declared for a ``:set`` spelling."""
    for spec in OPTION_SPECS:
        if key == spec.name or key in spec.aliases:
            return spec.value_source
    return ""


def _make_set_completer(editor: Editor) -> ArgCompleter:
    """Completer for ``:set``: option names, or ``key=`` value candidates."""
    options: tuple[str, ...] = set_option_names()
    def _complete(prefix: str) -> list[str]:
        if "=" in prefix:
            key, _, value = prefix.partition("=")
            key = key.strip()
            candidates = set_option_value_candidates(key)
            source = _set_value_source(key)
            if candidates:
                vals: tuple[str, ...] = candidates
            elif source == "theme":
                vals = tuple(editor.theme_names())
            elif source == "filetype":
                vals = ("auto", *available_filetypes())
            elif source == "bool":
                vals = ("true", "false")
            elif key == "show_hidden":
                vals = ("on", "off")
            else:
                return []
            return [f"{key}={v}" for v in vals if v.startswith(value) and v != value]
        return [opt for opt in options if opt.startswith(prefix) and opt != prefix]
    return _complete


def _manual_completer(prefix: str) -> list[str]:
    """Completer for ``:manual`` (language codes)."""
    return [lang for lang in _MANUAL_LANGS if lang.startswith(prefix) and lang != prefix]


def _make_path_completer(editor: Editor) -> ArgCompleter:
    """Completer for the path-taking commands (``:e`` / ``:split`` / ...)."""
    def _complete(prefix: str) -> list[str]:
        return path_matches(prefix, editor.workspace)
    return _complete


def _make_cd_completer(editor: Editor) -> ArgCompleter:
    """Completer for ``:cd``: workspace entries plus drive roots.

    Drive candidates come from the workspace's virtual drive level
    (Windows only; empty on POSIX) and are appended after the regular
    ``path_matches`` results, deduplicated against the prefix itself.
    An empty prefix offers every root entry plus all drives -- the
    quick-drive-switch entry point.
    """
    def _complete(prefix: str) -> list[str]:
        matches = path_matches(prefix, editor.workspace)
        # ``:cd`` accepts directories only: ``path_matches`` marks every
        # directory candidate with a trailing "/" on every platform; files
        # never carry it.  Drive roots are appended separately below.
        dirs = [c for c in matches if c.endswith("/")]
        lowered = prefix.lower()
        for drive in editor.workspace.list_drives():
            # Drive roots are ``Path("C:\\")``: ``str`` already carries the
            # trailing separator, so nothing is appended here.
            candidate = str(drive.path)
            if drive.name.lower().startswith(lowered) and candidate != prefix:
                dirs.append(candidate)
        return dirs
    return _complete


def _register_file_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register save / quit / write-as commands."""
    reg = registry.register

    # ---- save / quit -------------------------------------------------------

    def _w(args: str) -> None:
        editor.document_flows.save_document()

    def _saveas(args: str) -> None:
        editor.document_flows.save_as(_strip_quotes(args.strip()) or None)

    def _q(args: str) -> None:
        editor.quit()

    def _qbang(args: str) -> None:
        editor.quit(force=True)

    def _wq(args: str) -> None:
        editor.document_flows.save_document()
        # Only quit once the text is safely on disk: a failed save (I/O
        # error) or a still-pending save-as prompt leaves the document
        # modified, and force-quitting then would discard the work.
        if editor.session.doc.modified:
            return
        editor.quit()

    reg("w", _w, "save the current file")
    reg("write", _w, "save the current file")
    reg("saveas", _saveas,
        "save the buffer under a new path (:saveas FILE; blank = prompt)")
    reg("q", _q, "quit yate")
    reg("quit", _q, "alias for :q")
    reg("q!", _qbang, "quit, discarding changes")
    reg("wq", _wq, "save and quit")

def _register_pane_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register pane split / close commands."""
    reg = registry.register

    # ---- panes -------------------------------------------------------------

    def _split(args: str) -> None:
        # ``.strip()`` before quote detection (review 2026-10-03 #51.1):
        # trailing whitespace would defeat the surrounding-pair match.
        editor.window_flows.split_with_path("horizontal", _strip_quotes(args.strip()))

    def _vsplit(args: str) -> None:
        editor.window_flows.split_with_path("vertical", _strip_quotes(args.strip()))

    def _only(args: str) -> None:
        editor.window_flows.only_pane()

    def _close(args: str) -> None:
        editor.window_flows.close_pane()

    reg("split", _split, "split the window horizontally (:sp [file])",
        arg_completer=_make_path_completer(editor))
    reg("sp", _split, "alias for :split",
        arg_completer=_make_path_completer(editor))
    reg("vsplit", _vsplit, "split the window vertically (:vs [file])",
        arg_completer=_make_path_completer(editor))
    reg("vs", _vsplit, "alias for :vsplit",
        arg_completer=_make_path_completer(editor))
    reg("only", _only,
        "close every other pane, keep the active one")
    reg("close", _close,
        "close the active pane (no-op on the last one; use :q to quit)")
    reg("cl", _close, "alias for :close")

def _register_buffer_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register open / buffer / workspace commands."""
    reg = registry.register

    # ---- open / buffers ----------------------------------------------------

    def _edit(args: str) -> None:
        args = _strip_quotes(args.strip())
        if args:
            editor.document_flows.open_path_later(Path(args))
        else:
            editor.document_flows.prompt_open()

    def _cd(args: str) -> None:
        args = _strip_quotes(args.strip())
        if not args:
            root = editor.workspace.root
            shown = "(none)" if root is None else str(root)
            editor.message(f"workspace root: {shown}", kind="info")
            return
        editor.document_flows.open_directory(Path(args))

    def _enew(args: str) -> None:
        if args.strip():
            editor.message(
                "usage: :enew takes no arguments; use :e FILE to open/create a "
                "named buffer or :saveas FILE to name this buffer",
                kind="warn",
            )
            return
        editor.document_flows.new_buffer()

    def _welcome(args: str) -> None:
        editor.document_flows.show_welcome()

    def _bn(args: str) -> None:
        editor.document_flows.cycle_tab(1)

    def _bp(args: str) -> None:
        editor.document_flows.cycle_tab(-1)

    def _bd(args: str) -> None:
        editor.document_flows.close_tab()

    def _reload(args: str) -> None:
        editor.file_watch_flows.reload_active()

    def _fullload(args: str) -> None:
        editor.chunked_flows.promote_to_full()

    def _files(args: str) -> None:
        editor.overlays.open_file_palette()

    def _palette(args: str) -> None:
        editor.overlays.open_command_palette()

    def _file_manager(args: str) -> None:
        editor.file_manager_flows.open_overlay()

    def _project_replace(args: str) -> None:
        editor.overlays.open_project_replace()

    def _trust(args: str) -> None:
        editor.extension_flows.trust_cwd_extensions()

    reg("e", _edit, "open a file or directory by path",
        arg_completer=_make_path_completer(editor))
    reg("edit", _edit, "open a file or directory by path",
        arg_completer=_make_path_completer(editor))
    reg("cd", _cd, "change the workspace root directory (:cd [dir]; bare :cd shows it)",
        arg_completer=_make_cd_completer(editor))
    reg("enew", _enew, "open a new empty buffer (no arguments)")
    reg("welcome", _welcome,
        "show the welcome page again (on an empty unnamed buffer)")
    reg("bn", _bn, "next buffer/tab")
    reg("bnext", _bn, "next buffer/tab")
    reg("bp", _bp, "previous buffer/tab")
    reg("bprev", _bp, "previous buffer/tab")
    reg("bd", _bd, "close current buffer/tab")
    reg("fullload", _fullload,
        "promote the chunked document to a fully loaded editable buffer")
    reg("reload", _reload,
        "re-read the active file from disk (:reload; discards local edits)")
    reg("files", _files, "fuzzy quick file open (ctrl+p)")
    reg("palette", _palette, "command palette (alt+shift+p)")
    reg("file-manager", _file_manager,
        "open the lf-style file manager (Alt+Shift+F)")
    reg("project-replace", _project_replace,
        "find & replace in project (ctrl+h)")
    reg("trust", _trust,
        "trust the current workspace and load its ./extensions now")

def _register_session_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register named-session persistence commands."""
    reg = registry.register

    # ---- sessions ----------------------------------------------------------

    def _mksession(args: str) -> None:
        name = args.strip()
        if not name:
            # No name: refresh the default auto-save slot (issue 4.4); the
            # explicit command works even with session_persist off (AC5).
            editor.session_flows.save_default_session_explicit()
            return
        editor.session_flows.save_named_session(name)

    def _loadsession(args: str) -> None:
        # No name restores the default slot; pass a coroutine *function*
        # (partial), never an eager one -- window_flows / git_flows precedent.
        name = args.strip() or DEFAULT_SLOT
        editor.app.run_worker(
            partial(editor.session_flows.load_named_session, name),
            group="session-restore", exclusive=True, exit_on_error=False,
        )

    def _listsession(args: str) -> None:
        names = editor.session_flows.list_sessions()
        if not names:
            editor.message("no saved sessions", kind="info")
            return
        editor.overlays.show_output("sessions", "\n".join(names))

    def _delsession(args: str) -> None:
        name = args.strip()
        if not name or not editor.session_flows.delete_session(name):
            editor.message(f"no such session: {name or '(none)'}", kind="warn")
            return
        editor.message(f"session deleted: {name}", kind="ok")

    def _recent(args: str) -> None:
        editor.overlays.open_recent()

    reg("mksession", _mksession,
        "save the session (default slot, or sessions/<name>.json by name)")
    reg("loadsession", _loadsession,
        "restore the default slot, or sessions/<name>.json by name")
    reg("listsession", _listsession, "list saved sessions")
    reg("delsession", _delsession, "delete a saved session")
    reg("recent", _recent, "quick open over recently used files")

def _register_option_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register :set / :theme / :filetype commands."""
    reg = registry.register

    # ---- options / appearance ---------------------------------------------

    def _set(args: str) -> None:
        args = args.strip()
        if "=" not in args:
            editor.message(
                "usage: :set " + "  ".join(spec.summary for spec in SET_OPTION_SPECS),
                kind="warn",
            )
            return
        key, _, value = args.partition("=")
        key = key.strip()
        value = value.strip()
        spec = SET_OPTION_INDEX.get(key)
        if spec is None:
            log.warning("set rejected: unknown option %r", key)
            editor.message(f"unknown option: {key}", kind="warn")
            return
        parsed = spec.parse(value)
        if parsed is None:
            editor.message(spec.invalid_message, kind="warn")
            return
        apply = SET_APPLY.get(spec.name)
        if apply is None:
            # The specs/apply invariant is pinned by
            # test_set_option_specs_cover_all_dispatched_options; this
            # runtime guard keeps a forgotten apply entry from crashing
            # the command line with a bare KeyError (PR !61 review M1).
            log.error("set missing apply handler for %r", spec.name)
            editor.message(
                f"internal error: no handler for {spec.name}", kind="warn"
            )
            return
        apply(editor, parsed)

    def _theme(args: str) -> None:
        args = args.strip()
        if not args:
            editor.message(
                f"theme: {editor.theme_label()} · "
                f"available: {', '.join(editor.theme_names())}"
            )
            return
        editor.set_theme(args)

    def _filetype(args: str) -> None:
        args = args.strip()
        doc = editor.session.doc
        if not args:
            source = "manual override" if doc.filetype_override else "from path"
            label = language_name(doc.filetype)
            shown = f"{doc.filetype} ({label})" if label else doc.filetype
            editor.message(
                f"filetype: {shown} [{source}] · "
                f"available: {format_filetype_candidates()}"
            )
            return
        editor.set_filetype(args)

    reg("set", _set,
        "set an option (keymap, theme, shell, terminal_height, filetype, "
        "readonly)",
        arg_completer=_make_set_completer(editor))
    reg("filetype", _filetype,
        "set syntax/filetype (:filetype python; auto = detect; no arg lists all)",
        arg_completer=_filetype_completer)
    reg("ft", _filetype, "alias for :filetype",
        arg_completer=_filetype_completer)
    reg("language", _filetype, "alias for :filetype",
        arg_completer=_filetype_completer)
    reg("theme", _theme, "switch color theme by name (:theme lists all)",
        arg_completer=_make_theme_completer(editor))
    reg("colorscheme", _theme, "alias for :theme",
        arg_completer=_make_theme_completer(editor))

def _register_keymap_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register keymap switching and help commands."""
    reg = registry.register

    # ---- keymap / help ----------------------------------------------------

    def _vim(args: str) -> None:
        editor.select_keymap("vim")

    def _vsc(args: str) -> None:
        editor.select_keymap("vsc")

    def _help(args: str) -> None:
        editor.overlays.show_help()

    def _manual(args: str) -> None:
        editor.overlays.show_manual(args or "en")

    def _changelog(args: str) -> None:
        editor.overlays.show_changelog(args or "en")

    def _toggle_comment(args: str) -> None:
        if args.strip():
            editor.message(
                "usage: :toggle-comment takes no arguments; "
                "select rows or move the cursor first",
                kind="warn",
            )
            return
        editor.execute_action("toggle_comment")

    reg("vim", _vim, "switch to vim key map")
    reg("vsc", _vsc, "switch to the vsc key map")
    reg("normal", _vsc, "alias for :vsc")
    reg("toggle-comment", _toggle_comment,
        "toggle comment on the current line or selection (ctrl+/)")
    reg("help", _help, "show key map help")
    reg("manual", _manual,
        "open the user manual (:manual zh|en, default en)",
        arg_completer=_manual_completer)
    reg("changelog", _changelog,
        "open the changelog (:changelog zh|en, default en)")

def _register_ui_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register explorer / terminal / diagnostics / quickfix commands."""
    reg = registry.register

    # ---- explorer / terminal / diagnostics -------------------------------

    def _explorer(args: str) -> None:
        editor.toggle_explorer()

    def _term(args: str) -> None:
        editor.terminal_panel.open()

    def _termclose(args: str) -> None:
        editor.terminal_panel.close()

    def _diagnostics(args: str) -> None:
        editor.lsp_sync.show_diagnostics()

    def _quickfix(args: str) -> None:
        editor.quickfix_flows.open()

    def _cnext(args: str) -> None:
        editor.quickfix_flows.next()

    def _cprev(args: str) -> None:
        editor.quickfix_flows.prev()

    def _font(args: str) -> None:
        editor.shell.install_font()

    reg("explorer", _explorer, "toggle the file explorer")
    reg("term", _term, "open/focus the integrated terminal")
    reg("terminal", _term, "alias for :term (Ctrl+` toggles)")
    reg("termclose", _termclose, "hide the integrated terminal")
    reg("diagnostics", _diagnostics,
        "list language server diagnostics for the current file")
    reg("quickfix", _quickfix, "open the quickfix result panel")
    reg("cnext", _cnext, "go to the next quickfix entry")
    reg("cprev", _cprev, "go to the previous quickfix entry")
    reg("font", _font, "install the bundled Nerd Font")

def _register_diff_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register diff and hex-view commands."""
    reg = registry.register

    # ---- diff ---------------------------------------------------------------

    def _diff(args: str) -> None:
        tokens = _split_paths(args)
        three = False
        names: list[str] = []
        for token in tokens:
            if token in ("-3", "--3way"):
                three = True
            else:
                names.append(token)
        if len(names) == 2 and three:
            editor.message("--3way needs three files", kind="warn")
            return
        if len(names) not in (2, 3):
            editor.message(
                "usage: :diff [--3way] FILE1 FILE2 [FILE3] "
                "(quote paths with spaces)",
                kind="warn",
            )
            return
        editor.overlays.open_diff([
            editor.document_flows.resolve_input_path(Path(p)) for p in names
        ])

    reg("diff", _diff, "compare files in a diff view (:diff [--3way] F1 F2 [F3])")

    def _hex(args: str) -> None:
        editor.overlays.toggle_hex_view()

    reg("hex", _hex, "toggle hex view for the current file")

def _register_extension_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register .yxp extension-package commands."""
    reg = registry.register

    # ---- extension packages ------------------------------------------------

    def _install_extension(args: str) -> None:
        args = _strip_quotes(args.strip())
        if not args:
            editor.message("usage: :install-extension PACKAGE.yxp", kind="warn")
            return
        try:
            report = yxp.install_package(Path(args))
        except yxp.YxpError as exc:
            editor.message(str(exc), kind="warn")
            return
        editor.message(yxp.format_install_report(report), kind="ok")

    def _uninstall_extension(args: str) -> None:
        args = _strip_quotes(args.strip())
        if not args:
            editor.message("usage: :uninstall-extension NAME", kind="warn")
            return
        try:
            report = yxp.uninstall_package(args)
        except yxp.YxpError as exc:
            editor.message(str(exc), kind="warn")
            return
        editor.message(yxp.format_uninstall_report(report), kind="ok")

    def _list_extensions(args: str) -> None:
        packages = yxp.list_packages()
        if not packages:
            editor.message("no extension packages installed")
            return
        editor.overlays.show_output(
            "extension packages", yxp.format_package_list(packages)
        )

    reg("install-extension", _install_extension,
        "install a .yxp extension package (:install-extension FILE)")
    reg("uninstall-extension", _uninstall_extension,
        "remove an installed .yxp package (:uninstall-extension NAME)")
    reg("list-extensions", _list_extensions,
        "show the installed extension packages")

def _register_keybinding_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register the key-conflict report command."""
    reg = registry.register

    # ---- key bindings ------------------------------------------------------

    def _check_keys(args: str) -> None:
        editor.overlays.show_output("key conflicts", editor.whichkey.conflicts_report())

    reg("check-keys", _check_keys, "report key binding conflicts")

def _register_macro_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register macro record / play commands."""
    reg = registry.register

    # ---- macros ------------------------------------------------------------

    _MACRO_USAGE = (
        "usage: :macro-record [reg] | :macro-stop | "
        ":macro-play <reg> [count] | :macro-replay-last [count]"
    )

    def _macro_record(args: str) -> None:
        parts = args.split()
        if len(parts) > 1:
            editor.message(_MACRO_USAGE, kind="warn")
            return
        editor.macro_flows.toggle_record()
        if parts:
            editor.macro_flows.begin_with(_strip_quotes(parts[0]))

    def _macro_stop(args: str) -> None:
        if args.strip():
            editor.message(_MACRO_USAGE, kind="warn")
            return
        if editor.session.macro.recording is None:
            editor.message("not recording a macro", kind="warn")
            return
        editor.macro_flows.stop()

    def _macro_play(args: str) -> None:
        parts = args.split()
        if not parts or len(parts) > 2:
            editor.message(_MACRO_USAGE, kind="warn")
            return
        reg_name = _strip_quotes(parts[0])
        if len(reg_name) != 1 or reg_name not in MACRO_REGISTER_CHARS:
            editor.message("macro register must be one character in a-z0-9",
                           kind="warn")
            return
        count = 1
        if len(parts) == 2:
            try:
                count = int(parts[1])
            except ValueError:
                editor.message("macro count must be a positive integer",
                               kind="warn")
                return
        editor.macro_flows.play(reg_name, count)

    def _macro_replay_last(args: str) -> None:
        parts = args.split()
        if len(parts) > 1:
            editor.message(_MACRO_USAGE, kind="warn")
            return
        last = editor.session.macro.last_played
        if last is None:
            editor.message("no last macro replay", kind="warn")
            return
        count = last[1]
        if parts:
            try:
                count = int(parts[0])
            except ValueError:
                editor.message("macro count must be a positive integer",
                               kind="warn")
                return
        editor.macro_flows.play(last[0], count)

    def _complete_register(prefix: str) -> list[str]:
        return [r for r in editor.session.macro.registers
                if r.startswith(prefix) and r != prefix]

    reg("macro-record", _macro_record, "start/stop macro recording")
    reg("macro-stop", _macro_stop, "stop macro recording")
    reg("macro-play", _macro_play, "play a macro register [count]",
        arg_completer=_complete_register)
    reg("macro-replay-last", _macro_replay_last, "repeat the last replay [count]",
        arg_completer=_complete_register)

def _register_mark_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register mark and jump-list commands."""
    reg = registry.register

    def _marks(args: str) -> None:
        editor.navigation_flows.show_marks()

    def _jumps(args: str) -> None:
        editor.navigation_flows.show_jumps()

    def _mark(args: str) -> None:
        name = args.strip()
        if len(name) != 1 or name not in MARK_NAME_CHARS:
            editor.message("usage: :mark <a-z> (jump if set, else set here)",
                           kind="warn")
            return
        editor.navigation_flows.jump_to_mark(name)

    def _delmark(args: str) -> None:
        name = args.strip()
        if not name:
            editor.message("usage: :delmark <a-z>", kind="warn")
            return
        if len(name) != 1 or name not in MARK_NAME_CHARS:
            editor.message("mark name must be a-z", kind="warn")
            return
        editor.navigation_flows.delete_mark(name)

    reg("marks", _marks, "open the marks overview")
    reg("mark", _mark, "jump to a mark, or set it here (a-z)")
    reg("delmark", _delmark, "delete a mark (a-z)")
    reg("jumps", _jumps, "open the jump list overview")


def register_commands(registry: CommandRegistry, editor: Editor) -> None:
    """Register the built-in ex commands on *registry*.

    The single registry entry stays here while the table itself is split into
    per-domain registrars, so no function body owns the whole surface
    (review P2-6).
    """
    _register_file_commands(registry, editor)
    _register_pane_commands(registry, editor)
    _register_buffer_commands(registry, editor)
    _register_session_commands(registry, editor)
    _register_option_commands(registry, editor)
    _register_keymap_commands(registry, editor)
    _register_ui_commands(registry, editor)
    _register_diff_commands(registry, editor)
    _register_extension_commands(registry, editor)
    _register_keybinding_commands(registry, editor)
    _register_macro_commands(registry, editor)
    _register_mark_commands(registry, editor)
    log.info("builtin commands registered: %d", len(registry.names()))
