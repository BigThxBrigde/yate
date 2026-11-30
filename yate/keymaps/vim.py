"""Modal vim key map for yate.

Implements a practical vim subset: NORMAL / INSERT / VISUAL / VISUAL-LINE
modes, counts, operator+motion (``d``/``y``/``c``), word motions, marks-less
navigation, search via ``/``/``?``/``n``/``N`` and ex commands via ``:``.

Operator-pending state is kept in structured fields (:attr:`op`,
:attr:`prefix`, :attr:`obj_scope`) so combinations like ``c`` + text object
resolve unambiguously; counts multiply between the operator and the motion
(``2d3w`` deletes six words).
"""

from __future__ import annotations

from enum import Enum
from typing import override

from yate.editor_core.buffer import (
    BufferReadOnlyError,
    Pos,
    TextBuffer,
)
from yate.editor_core.textobjects import (
    at_word_end,
    find_char,
    first_non_blank,
    next_word_pos,
    prev_word_pos,
    resolve_text_object,
    word_end_column,
)
from yate.editor_core.words import next_word_start
from yate.keymaps.base import (
    ActionContext,
    HOVER_DOC_KEY,
    KeyBinding,
    KeyUi,
    Keymap,
    parse_key,
)
from yate.keymaps.keys import (
    FIND_REFS_KEY,
    GOTO_DEF_KEY,
    HOVER_POPUP_KEY,
    JUMPLIST_BACK_KEY,
    JUMPLIST_FORWARD_KEY,
    MACRO_PLAY_KEY,
    MACRO_RECORD_KEY,
    MACRO_REPLAY_LAST_KEY,
    MARKS_OVERLAY_KEY,
    QUICKFIX_NEXT_KEY,
    QUICKFIX_PANEL_KEY,
    QUICKFIX_PREV_KEY,
    SOFT_WRAP_KEY,
    TOGGLE_COMMENT_KEY,
    TOGGLE_KEYMAP_KEY,
)
from yate.services.clipboard import copy_text, paste_text

#: Upper bound for a typed count.  Vim counts are clamped by the buffer on
#: use; capping here keeps repeat operators (``x`` / ``p`` / motions) from
#: spinning the UI thread for an effectively unbounded number of iterations.
_MAX_COUNT: int = 100_000

#: Smaller bound for one ``p``/``P`` repetition: each paste rewrites every
#: line after the cursor, so the loop is O(count * lines) and even
#: :data:`_MAX_COUNT` would still spin the UI thread for ~1 s on a large
#: buffer (review M8 / D-15).  A bigger typed count is clamped, not
#: rejected; the macro replay path keeps its own count warning.
_MAX_PASTE_REPEAT: int = 1_000


class VimMode(str, Enum):
    """The modal states the vim keymap dispatches on."""

    NORMAL = "normal"
    INSERT = "insert"
    VISUAL = "visual"
    VISUAL_LINE = "visual_line"


# Motion keys accepted after an operator or in visual mode.
_MOTION_CODES: set[str] = {"h", "l", "j", "k", "w", "b", "e", "0", "$", "g", "G"}
_ARROW: dict[str, str] = {
    "\x1b[D": "h",
    "\x1b[C": "l",
    "\x1b[A": "k",
    "\x1b[B": "j",
}

#: Prefix keys that arm a second key: the ones before the bar can complete an
#: operator (``dg g``/``df x``), ``r`` cannot and drops a pending operator.
_PREFIX_MOTIONS: tuple[str, ...] = ("g", "f", "F", "t", "T")
_PREFIX_KEYS: tuple[str, ...] = (*_PREFIX_MOTIONS, "r")

#: Prefixes whose follower is a printable argument: a digit typed after them
#: is that argument (vim ``f3`` finds the char "3", ``r5`` replaces with "5"),
#: not a count.  The ``g`` prefix keeps taking digits for ``g{count}g``.
_ARG_PREFIXES: tuple[str, ...] = ("f", "F", "t", "T", "r")

#: Which-key row for each armed argument prefix: the follower is any
#: printable char, shown as a placeholder instead of 100+ literal rows.
_FIND_PREFIX_HINTS: dict[str, tuple[str, str]] = {
    "f": ("{char}", "find char forward"),
    "F": ("{char}", "find char backward"),
    "t": ("{char}", "till char forward"),
    "T": ("{char}", "till char backward"),
}

_FUNCTION_KEYS: frozenset[str] = frozenset(parse_key(f"<f{i}>") for i in range(1, 13))

#: Raw alt keys consumed before mode dispatch so the jump-list / marks /
#: quickfix bindings answer in every vim mode and drop any half-finished
#: chord (issue IKUOCI, same shape as the ctrl+/ and _FUNCTION_KEYS
#: branches).  Legacy terminals coalesce a fast ESC+letter into one of
#: these chords -- the parser reissues "\x1bj" as a single alt+j event
#: after its 0.1 s escape delay -- so the chord can swallow an intended
#: escape+motion; kitty-protocol terminals keep the two distinct.
_NAVIGATION_KEYS: frozenset[str] = frozenset(
    {
        JUMPLIST_BACK_KEY,
        JUMPLIST_FORWARD_KEY,
        MARKS_OVERLAY_KEY,
        QUICKFIX_NEXT_KEY,
        QUICKFIX_PREV_KEY,
        QUICKFIX_PANEL_KEY,
    }
)

#: Raw keys the hard-coded ``_handle_normal`` branches consume before the
#: binding table is consulted, so a table entry on any of them would
#: never dispatch.  The set deliberately tracks the raw (non-printable)
#: branches plus the count digits alone: the printable hard-coded keys
#: (motions, operators, insert entry points, prompts) are not enumerated,
#: which keeps the stock ``:check-keys`` report to the eight mirror rows
#: the table carries on raw keys.  ``0`` belongs to that printable class
#: -- it works as a motion when no count is in flight and extends the
#: count otherwise, so it stays out of the digit run.
RESERVED_KEYS: frozenset[str] = frozenset(
    {"\x1b", "\x1bc", "\x07", "\x04", "\x15", "\x06", "\x02", "\x12",
     "1", "2", "3", "4", "5", "6", "7", "8", "9"}
)

#: The two shift keys that indent / outdent whole lines in vim mode.
_SHIFT_KEYS: frozenset[str] = frozenset({">", "<"})

# help categories (module level: uppercase constants)
NAV: str = "Vim: motion"
INS: str = "Vim: insert"
EDT: str = "Vim: edit"
CMD: str = "Vim: command"
HLP: str = "Vim: help"


class VimKeymap(Keymap):
    """Mode-aware vim keymap provider dispatching on :class:`VimMode`.

    Pending chord state (:attr:`mode`, :attr:`op`, :attr:`prefix`,
    :attr:`obj_scope`, :attr:`count_str`) is instance-local, so every
    keypress extends or resolves exactly one in-flight chord and no
    half-typed combination ever leaks between keymap instances.

    Hardcoded dispatch branches claim :data:`RESERVED_KEYS`; the base-class
    :attr:`~yate.keymaps.base.Keymap.reserved_keys` hook carries the set so
    the conflict scanner sees it without knowing this concrete keymap.
    """

    reserved_keys = RESERVED_KEYS

    name = "vim"
    label = "Vim (modal)"

    def __init__(self) -> None:
        super().__init__()
        self.mode = VimMode.NORMAL
        self.op: str | None = None  # armed operator: "d", "y" or "c"
        self.prefix: str | None = None  # armed prefix key: g/f/F/t/T/r
        self.obj_scope: str | None = None  # text-object scope: "i" or "a"
        self.op_count: int | None = None  # count typed before the operator
        self.count_str = ""
        # (char, backward, till) of the last successful find, for ; and ,
        self.last_find: tuple[str, bool, bool] | None = None
        # ``"`` register prefix state: "" = waiting for the register letter,
        # "a".."z" = a named register is pending, None = nothing pending.
        self.pending_register: str | None = None
        # Target named register of the armed operator (``"add``), consumed
        # when the operator resolves.
        self.op_register: str | None = None
        # ``gc`` comment operator armed by the ``g`` prefix.  Deliberately
        # separate from ``op``: comments run the shared action on a row span
        # and must never enter the delete/yank/change text-object pipeline.
        self.comment_pending = False

    # ------------------------------------------------------------------ help

    @override
    def build_bindings(self) -> list[KeyBinding]:
        """The vim binding table (normal, insert and visual share one list)."""
        return [
            KeyBinding("h", "move left", "Move left", NAV),
            KeyBinding("l", "move right", "Move right", NAV),
            KeyBinding("j", "move down", "Move down", NAV),
            KeyBinding("k", "move up", "Move up", NAV),
            KeyBinding("w", "word forward", "Next word", NAV),
            KeyBinding("b", "word backward", "Previous word", NAV),
            KeyBinding("e", "word end", "End of word", NAV),
            KeyBinding("0", "line start", "Line start", NAV),
            KeyBinding("$", "line end", "Line end", NAV),
            KeyBinding("gg", "doc start", "Document start", NAV),
            KeyBinding("G", "doc end", "Document end / jump to [count]", NAV),
            KeyBinding("f{char}", "find char", "Find char forward", NAV),
            KeyBinding("F{char}", "find char back", "Find char backward", NAV),
            KeyBinding("t{char}", "till char", "To char forward", NAV),
            KeyBinding("T{char}", "till char back", "To char backward", NAV),
            KeyBinding(";", "find repeat", "Repeat the last find forward", NAV),
            KeyBinding(",", "find repeat back", "Repeat the last find backward", NAV),
            KeyBinding(parse_key("<ctrl-g>"), "go to line", "Go to line (enter line number)", NAV),
            KeyBinding(parse_key("<ctrl-d>"), "half page down", "Half page down", NAV),
            KeyBinding(parse_key("<ctrl-u>"), "half page up", "Half page up", NAV),
            KeyBinding(parse_key("<ctrl-f>"), "page down", "Page down", NAV),
            KeyBinding(parse_key("<ctrl-b>"), "page up", "Page up", NAV),
            KeyBinding("i", "insert mode", "Insert before cursor", INS),
            KeyBinding("a", "insert after", "Insert after cursor", INS),
            KeyBinding("I", "insert at line start", "Insert at line start", INS),
            KeyBinding("A", "insert at line end", "Insert at line end", INS),
            KeyBinding("o", "open line below", "Open line below", INS),
            KeyBinding("O", "open line above", "Open line above", INS),
            KeyBinding(parse_key("<esc>"), "back to normal", "Return to normal mode", INS),
            KeyBinding("v", "visual mode", "Characterwise visual mode", EDT),
            KeyBinding("V", "visual line mode", "Linewise visual mode", EDT),
            KeyBinding("x", "delete char", "Delete character", EDT),
            KeyBinding(">", "indent", "Indent [count] lines", EDT),
            KeyBinding("<", "outdent", "Outdent [count] lines", EDT),
            KeyBinding("r{char}", "replace char", "Replace [count] chars with {char}", EDT),
            KeyBinding("dd", "delete line", "Delete line", EDT),
            KeyBinding("yy", "yank line", "Yank line", EDT),
            KeyBinding("cc", "change line", "Change line", EDT),
            KeyBinding("d{motion}", "delete motion", "Delete over motion", EDT),
            KeyBinding("y{motion}", "yank motion", "Yank over motion", EDT),
            KeyBinding("c{motion}", "change motion", "Change over motion", EDT),
            KeyBinding("gcc", "toggle comment", "Toggle comment on current line", EDT),
            KeyBinding("gc{motion}", "toggle comment motion",
                       "Toggle comment over motion", EDT),
            KeyBinding("{op}{i|a}{object}", "text object",
                "Operate on a text object (iw aw i( i\" it ...)", EDT,
            ),
            KeyBinding("p", "paste below", "Paste after", EDT),
            KeyBinding("P", "paste above", "Paste before", EDT),
            KeyBinding('"{a-z}', "named register",
                "Yank/delete/paste via register a-z", EDT,
            ),
            KeyBinding("u", "undo", "Undo", EDT),
            KeyBinding(parse_key("<ctrl-r>"), "redo", "Redo", EDT),
            KeyBinding("J", "join lines", "Join lines", EDT),
            # Help-only entry: the real dispatch is the hardcoded ``\x1bc``
            # branch in _handle_normal below (NORMAL stays quiet -- no
            # message, matching plan-b).
            KeyBinding(
                parse_key("<alt-c>"), "add cursor below",
                "Add a cursor on the next row (multi-cursor)", EDT,
            ),
            KeyBinding("/", "search forward", "Search forward", CMD),
            KeyBinding("?", "search backward", "Search backward", CMD),
            KeyBinding("n", "next match", "Next match", CMD),
            KeyBinding("N", "previous match", "Previous match", CMD),
            KeyBinding(":", "ex command", "Ex command (:w :q :e :! ...)", CMD),
            KeyBinding(parse_key("<f1>"), "help", "Keyboard shortcuts help", HLP),
            KeyBinding(parse_key("<f2>"), "shell_prompt", "Run shell command", CMD),
            KeyBinding(parse_key("<f3>"), "find_next", "Next match", CMD),
            KeyBinding(parse_key("<f4>"), "replace", "Find & replace", CMD),
            KeyBinding(parse_key("<ctrl-h>"), "project_replace",
                "Find & replace in project (ctrl+h)", CMD,
            ),
            KeyBinding(parse_key("<f5>"), "command_prompt",
                "Ex command line (:w :q :e :! ...)", CMD,
            ),
            KeyBinding(parse_key("<f8>"), "manual", "Open user manual (read-only)", HLP),
            KeyBinding(
                parse_key("<alt-shift-s>"), "toggle_screensaver",
                "Toggle the idle screensaver", CMD,
            ),
            KeyBinding(parse_key("<alt-shift-f>"), "file_manager",
                       "Open file manager", EDT,
            ),
            KeyBinding(parse_key(TOGGLE_COMMENT_KEY), "toggle_comment",
                       "Toggle comment", EDT),
            # Help-only: real ctrl+shift+/ dispatch is the name-based branch
            # in editor_dispatch; the shared raw key stays the comment action.
            KeyBinding(TOGGLE_KEYMAP_KEY, "toggle_keymap",
                       "Toggle vim/vsc keymap (ctrl+shift+/)", HLP),
            KeyBinding(parse_key("<f9>"), "toggle_whichkey",
                       "Toggle the which-key panel", HLP),
            KeyBinding(parse_key(HOVER_DOC_KEY), "show_hover_docs",
                       "Show API documentation at cursor", HLP),
            KeyBinding(parse_key(MACRO_RECORD_KEY), "macro_record",
                       "Toggle macro recording", CMD),
            KeyBinding(parse_key(MACRO_PLAY_KEY), "macro_play",
                       "Play a recorded macro", CMD),
            KeyBinding(parse_key(MACRO_REPLAY_LAST_KEY), "macro_replay_last",
                       "Repeat last replay", CMD),
            KeyBinding(parse_key(SOFT_WRAP_KEY), "toggle_soft_wrap",
                       "Toggle soft-wrap display", CMD),
            KeyBinding(JUMPLIST_BACK_KEY, "jump_back", "Jump back in jump history", NAV),
            KeyBinding(JUMPLIST_FORWARD_KEY, "jump_forward", "Jump forward in jump history", NAV),
            KeyBinding(MARKS_OVERLAY_KEY, "marks_overlay", "Open the marks overview", NAV),
            KeyBinding(QUICKFIX_NEXT_KEY, "quickfix_next",
                       "Go to the next quickfix entry", NAV),
            KeyBinding(QUICKFIX_PREV_KEY, "quickfix_prev",
                       "Go to the previous quickfix entry", NAV),
            KeyBinding(QUICKFIX_PANEL_KEY, "quickfix_open",
                       "Open the quickfix result panel", NAV),
            # LSP navigation: the ``gd``/``gr`` rows are help mirrors of the
            # chords consumed by the ``g``-prefix branches in _handle_normal
            # (the lookup never sees them); ``K`` below is a real dispatch
            # row reached through _handle_normal's binding-table lookup.
            KeyBinding(parse_key(GOTO_DEF_KEY), "goto_definition",
                       "Go to definition (gd)", NAV),
            KeyBinding(parse_key(FIND_REFS_KEY), "find_references",
                       "Find references (gr)", NAV),
            KeyBinding(parse_key(HOVER_POPUP_KEY), "show_hover_docs",
                       "Show hover documentation (K)", HLP),
        ]

    # --------------------------------------------------------------- dispatch

    @override
    def handle_key(self, ctx: ActionContext, key: str) -> bool:
        """Dispatch one key according to the current vim mode.

        Function keys, navigation chords and the shared comment raw key are
        handled before mode dispatch: Ctrl+/ runs ``toggle_comment`` in every
        mode and drops half-finished state, and never flips the keymap (that
        chord is intercepted by event.key name in editor_dispatch).
        """
        if key == parse_key(TOGGLE_COMMENT_KEY):
            self._clear_pending()
            ctx.ui.execute_action("toggle_comment")
            return True
        if key in _FUNCTION_KEYS:
            self._clear_pending()
            binding = self.lookup(key)
            if binding is not None:
                # A dead action (typo / unloaded extension) is reported by
                # dispatch(); the key stays consumed either way -- unbound
                # F-keys are swallowed too, and a dead action on an
                # extension-bound normal key is absorbed the same way.
                self.dispatch(binding, ctx)
            return True
        if key in _NAVIGATION_KEYS:
            self._clear_pending()
            binding = self.lookup(key)
            if binding is not None:
                self.dispatch(binding, ctx)
                return True
        if self.mode == VimMode.INSERT:
            return self._handle_insert(ctx, key)
        if self.mode in (VimMode.VISUAL, VimMode.VISUAL_LINE):
            return self._handle_visual(ctx, key)
        return self._handle_normal(ctx, key)

    def _extension_binding(self, ctx: ActionContext, key: str) -> bool:
        """Run an extension-registered binding for *key*, if any.

        Only the built-in ``"general"`` category is excluded -- normal-mode
        built-ins were already handled above.  The extension API allows any
        custom *category* string, and such bindings must dispatch exactly
        like ``category="extension"`` ones: filtering on the literal name
        silently dropped custom-category bindings in vim mode while the
        same binding worked under the vsc keymap.
        """
        binding = self._index.get(key)
        if binding is not None and binding.category != "general":
            return self.dispatch(binding, ctx)
        return False

    def _clear_pending(self) -> None:
        """Drop every half-finished operator/prefix/count state."""
        self._clear_operator()
        self.prefix = None
        self.count_str = ""
        self.pending_register = None

    @override
    def pending_prefix(self) -> str:
        """The vim chord typed so far, in binding-spec order (empty if none).

        Follows the typing order the dispatch accepts: count, operator,
        text-object scope, prefix (``2di`` / ``2df``).  The register prefix
        shows while its letter is awaited (``pending_register == ""``) and
        keeps showing with the named letter (``"a`` / ``"a2``) until a
        command consumes it: arming an operator folds the register away
        (``op_register``), as does every register-consuming command, and
        the display drops it at that point.  INSERT / VISUAL never hold
        chord state.
        """
        if self.mode is not VimMode.NORMAL:
            return ""
        parts: list[str] = []
        if self.pending_register == "":
            parts.append('"')
        elif self.pending_register and self.op is None:
            # Register named, command key still awaited: keep the chord
            # visible until the operator (or paste) takes the register.
            parts.append(f'"{self.pending_register}')
        if self.count_str:
            parts.append(self.count_str)
        elif self.op is not None and self.op_count is not None:
            # Arming an operator folds the typed count into op_count and
            # clears count_str; show it back so "2df" reads as typed.
            parts.append(str(self.op_count))
        if self.op is not None:
            parts.append(self.op)
        if self.obj_scope is not None:
            parts.append(self.obj_scope)
        if self.prefix is not None:
            parts.append(self.prefix)
        if self.comment_pending:
            parts.append("c")
        return "".join(parts)

    @override
    def chord_hints(self) -> tuple[tuple[str, str], ...]:
        """Next-key rows for the hardcoded NORMAL-mode state in flight.

        One branch per pending state, mirroring ``_handle_normal``'s
        dispatch order: register wait, named-register wait, text-object
        scope, argument prefixes, armed operator, bare count.  Every row
        is a key the state machine actually consumes -- nothing
        aspirational.
        """
        if self.mode is not VimMode.NORMAL:
            return ()
        if self.pending_register == "":
            return (("a-z", "named register"),)
        if (
            self.pending_register
            and self.op is None
            and not self.count_str
            and self.prefix is None
            and self.obj_scope is None
        ):
            # Register named, command key still awaited ("a): only the
            # register-consuming commands complete the chord meaningfully;
            # with a count or prefix also pending the shared branches below
            # take over and the header carries the register.
            return (
                ("d y c", "operator into register"),
                ("p P", "paste register"),
            )
        if self.obj_scope is not None:
            inner = "inner" if self.obj_scope == "i" else "around"
            return (
                ("w", f"{inner} word"),
                ("'", f"{inner} single-quoted"),
                ('"', f"{inner} double-quoted"),
                ("t", f"{inner} HTML tag"),
                ("( b", f"{inner} parenthesized block"),
                ("[ ]", f"{inner} bracketed block"),
                ("{ B", f"{inner} braced block"),
                ("< >", f"{inner} angle block"),
            )
        if self.comment_pending:
            return (
                ("c", "toggle comment on this line (gcc)"),
                *self._motion_hints(),
                ("g", "go-to prefix (line 1)"),
            )
        if self.prefix == "g":
            return (
                ("g", "go to line N / first line (gg) / display line (gj gk)"),
                ("c", "toggle comment (gc{motion}, gcc)"),
                ("d", "go to definition (gd)"),
                ("r", "find references (gr)"),
            )
        if self.prefix in _FIND_PREFIX_HINTS:
            return (_FIND_PREFIX_HINTS[self.prefix],)
        if self.prefix == "r":
            return (("{char}", "replace char"),)
        if self.op is not None:
            return self._operator_hints()
        if self.count_str:
            return (
                ("d", "delete operator"),
                ("y", "yank operator"),
                ("c", "change operator"),
                *self._motion_hints(),
                ("g", "go-to prefix"),
                *self._find_prefix_hints(),
                ("r", "replace prefix"),
                ("> <", "indent / outdent lines"),
            )
        return ()

    def _operator_hints(self) -> tuple[tuple[str, str], ...]:
        """Rows for an armed operator: the operator itself, objects, motions."""
        op_verb = {"d": "delete", "y": "yank", "c": "change"}[self.op or "d"]
        if self.op is None:
            # unreachable via the only caller (it checks op first); display
            # only, so an empty hint table is the safe fallback
            return ()
        rows: list[tuple[str, str]] = [
            (self.op, f"{op_verb} line ({self.op * 2})"),
            ("i", "inner object"),
            ("a", "around object"),
            *self._motion_hints(),
            ("g", "go-to prefix (line 1)"),
            *self._find_prefix_hints(),
        ]
        if not self.count_str:
            # No post-operator count in flight (``d2`` state): ``0`` is a
            # real line-start motion here; with a count it would extend it.
            rows.append(("0", "line start"))
        if self.last_find is not None:
            rows.append(("; ,", f"{op_verb} to next / previous find match"))
        return tuple(rows)

    @staticmethod
    def _motion_hints() -> tuple[tuple[str, str], ...]:
        """The motion set both NORMAL and operator-pending dispatch accept.

        ``0`` is deliberately absent: with any count in flight (bare count
        or a post-operator count) it extends the count instead of moving,
        so the row only belongs where ``count_str`` is known empty (the
        operator branch adds it back in that case).
        """
        return (
            ("w", "next word"),
            ("b", "previous word"),
            ("e", "end of word"),
            ("h j k l", "left / down / up / right"),
            ("$", "line end"),
            ("G", "last line"),
        )

    @staticmethod
    def _find_prefix_hints() -> tuple[tuple[str, str], ...]:
        """The find-char prefixes that can complete an operator."""
        return (
            ("f", "find char forward"),
            ("F", "find char backward"),
            ("t", "till char forward"),
            ("T", "till char backward"),
        )

    def _clear_operator(self) -> None:
        """Drop the armed operator with its scope and count companions."""
        self.op = None
        self.obj_scope = None
        self.op_count = None
        self.op_register = None
        self.comment_pending = False

    # ------------------------------------------------------------- insert mode

    def _handle_insert(self, ctx: ActionContext, key: str) -> bool:
        ui = ctx.ui
        buf = ctx.buffer
        if key in ("\x1b",):  # esc / ctrl-[
            buf.clear_extra_cursors()
            self._clear_pending()
            self.mode = VimMode.NORMAL
            buf.move_left()
            ui.message("-- NORMAL --")
            return True
        if buf.has_extra_cursors() and key == "\r":
            # multi-cursor: a bare newline at every point, no per-row
            # auto-indent (known limitation of the multi-point primitive)
            buf.insert_at_points("\n")
            return True
        if key == "\r":
            ui.execute_action("newline")
            return True
        if key == "\t":
            self._exit_multi(buf)
            ui.execute_action("insert_tab")
            return True
        if buf.has_extra_cursors() and key == "\x7f":
            buf.delete_at_points()
            return True
        if key == "\x7f":
            ui.execute_action("delete_backward")
            return True
        if key == "\x1b[3~":
            # delete_forward is multi-cursor aware (delete_forward_at_points),
            # so keep the extra cursors like Backspace above
            if buf.has_extra_cursors():
                buf.delete_forward_at_points()
                return True
            ui.execute_action("delete_forward")
            return True
        if key == "\x17":  # ctrl-w: delete word backwards
            self._exit_multi(buf)
            ui.execute_action("delete_word_back")
            return True
        if key == "\x15":  # ctrl-u: delete to line start
            self._exit_multi(buf)
            ui.execute_action("delete_to_line_start")
            return True
        if key in _ARROW:
            # an "original operation": only the primary cursor moves and the
            # extra points survive, like a NORMAL-mode motion
            self._motion(ctx, _ARROW[key], 1, select=False)
            return True
        if buf.has_extra_cursors() and len(key) == 1 and key.isprintable():
            buf.insert_at_points(key)
            return True
        if len(key) == 1 and key.isprintable():
            # same auto-complete / skip / wrap path as the modeless fallback
            buf.type_char(key)
            return True
        return True

    # ------------------------------------------------------------ visual mode

    def _handle_visual(self, ctx: ActionContext, key: str) -> bool:
        buf = ctx.buffer
        ui = ctx.ui
        linewise = self.mode == VimMode.VISUAL_LINE

        if key == "\x1b":
            buf.clear_selection()
            self.mode = VimMode.NORMAL
            self.prefix = None
            self.count_str = ""  # a visual-typed count never leaks to NORMAL
            self.pending_register = None
            ui.message("-- NORMAL --")
            return True
        if self.pending_register == "":
            # waiting for the register letter after ": a-z names it, any
            # other key is silently dropped (unmapped-swallow semantics).
            # Checked before the v/V mode switches so `"v` names register v
            # instead of leaving visual mode -- the same order as
            # _handle_normal, where the register wait sits in front of
            # every command branch.
            if len(key) == 1 and "a" <= key <= "z":
                self.pending_register = key
            else:
                self.pending_register = None
            return True
        if (
            key.isdigit()
            and not (key == "0" and not self.count_str)
            and self.prefix not in _ARG_PREFIXES
        ):
            # digits accumulate exactly like in NORMAL mode so counts reach
            # motions (``v2l``), finds (``v2f.``) and repeats (``v3;``);
            # _ARG_PREFIXES keeps ``f3`` finding the char "3".  Clamp while
            # typing so a held digit key cannot build an unbounded loop.
            self.count_str = str(min(int(self.count_str + key), _MAX_COUNT))
            return True
        if self.prefix == "g" and key == "g":
            self._resolve_visual_gg(ctx)
            return True
        if self.prefix == "g" and key == "c":
            self.prefix = None
            self.count_str = ""
            ui.execute_action("toggle_comment")
            self.mode = VimMode.NORMAL
            buf.clear_selection()
            ui.message("-- NORMAL --")
            return True
        if self.prefix == "g" and key in ("j", "k"):
            # visual gj/gk: the injected display-line motion keeps operating
            # on the active selection via the view/buffer; headless falls
            # back to the logical-row motion with select=True
            count = self._typed_count() or 1
            self.prefix = None
            self.count_str = ""
            if ui.move_display_line is not None:
                ui.move_display_line(1 if key == "j" else -1, count, True)
            else:
                self._motion(ctx, key, count, select=True)
            return True
        if self.prefix in ("f", "F", "t", "T") and len(key) == 1 and key.isprintable():
            # _resolve_find clears the prefix, so the direction is captured
            # first.  A forward find is inclusive: the half-open selection
            # end sits one past the last selected character, so the cursor
            # moves one column right (clamped to the row length) to cover
            # the found char itself.  F/t/T stay exclusive.
            find_prefix = self.prefix
            before = buf.cursor
            self._resolve_find(
                ctx,
                key,
                backward=find_prefix in ("F", "T"),
                till=find_prefix in ("t", "T"),
                select=True,
            )
            if find_prefix == "f" and buf.cursor != before:
                row, col = buf.cursor
                buf.cursor = (row, min(col + 1, len(buf.lines[row])))
            if self.mode == VimMode.VISUAL_LINE:
                self._fix_linewise(buf)
            return True
        if self.prefix == "r" and len(key) == 1 and key.isprintable():
            self._resolve_visual_replace(ctx, key)
            return True
        if self.prefix is not None:
            self.prefix = None  # unknown follower: process as a fresh key
        if key in _PREFIX_KEYS:
            self.prefix = key
            return True
        if key in (";", ","):
            # the count is consumed up front so a failed repeat cannot leak
            # it into the next command; a hit repeats it n times (vim ``3;``)
            n = self._take_count()
            if self.last_find is None:
                ui.message("no previous find")
                return True
            ch, backward, till = self.last_find
            if key == ",":
                backward = not backward
            # One counted scan (review G13), then the forward-inclusive
            # cover step the per-key repeats used to apply each hop: the
            # selection ends one past the found char (vim ``3;`` in visual).
            before = buf.cursor
            self._resolve_find(
                ctx, ch, backward=backward, till=till,
                record=False, select=True, count=n,
            )
            if not backward and not till and buf.cursor != before:
                # forward inclusive repeat: cover the found char too
                row, col = buf.cursor
                buf.cursor = (row, min(col + 1, len(buf.lines[row])))
            if self.mode == VimMode.VISUAL_LINE:
                self._fix_linewise(buf)
            return True
        if key == '"':
            self.pending_register = ""
            return True
        if key == "v":
            if self.mode == VimMode.VISUAL:
                buf.clear_selection()
                self.mode = VimMode.NORMAL
                self.prefix = None
                self.count_str = ""  # same cleanup as the ESC branch
                self.pending_register = None  # same cleanup as the ESC branch
            else:
                self.mode = VimMode.VISUAL
            return True
        if key == "V":
            self.prefix = None
            self.mode = VimMode.VISUAL_LINE if not linewise else VimMode.VISUAL
            self._fix_linewise(buf)
            return True
        if key in ("y", "d", "x"):
            # a visual command ignores the count: drop it so it cannot leak
            # into the next normal-mode command (same as the shift branch)
            self.count_str = ""
            reg = self._take_named_register()
            if linewise:
                if key == "y":
                    self._mirror(buf.yank_lines(named=reg), reg)
                    sel = buf.selection()
                    if sel is not None:
                        # vim lands on the first column of the first yanked row
                        buf.set_cursor((sel[0][0], 0))
                    ui.message("yanked lines")
                else:
                    self._mirror(buf.delete_lines(named=reg), reg)
                    ui.message("deleted lines")
            else:
                if key == "y":
                    self._mirror(buf.yank_selection(named=reg), reg)
                    ui.message("yanked")
                    sel = buf.selection()
                    r, c = sel[0] if sel is not None else buf.cursor
                    buf.clear_selection()
                    buf.cursor = (r, c)
                else:
                    self._store_deleted(buf, buf.delete_selection(), reg)
                    ui.message("deleted selection")
            self.mode = VimMode.NORMAL
            return True
        if key == ":":
            buf.clear_selection()
            self.mode = VimMode.NORMAL
            self.count_str = ""  # a visual-typed count never leaks to NORMAL
            ui.command_prompt()
            return True
        if key == "/":
            self.mode = VimMode.NORMAL
            buf.clear_selection()
            self.count_str = ""  # a visual-typed count never leaks to NORMAL
            ui.find_prompt(True)
            return True
        if key == "?":
            self.mode = VimMode.NORMAL
            buf.clear_selection()
            self.count_str = ""  # a visual-typed count never leaks to NORMAL
            ui.find_prompt(False)
            return True
        if key in _SHIFT_KEYS:
            # shift the selected rows in place; the mode and the selection stay
            # as they are, so the range can be shifted again (vim behaviour).
            # Visual mode ignores counts by convention, so a typed count is
            # dropped here rather than left to leak into the next normal-mode
            # command once the selection is left.
            self.count_str = ""
            if key == ">":
                buf.indent_selection()
            else:
                buf.outdent_selection()
            return True
        # motions extend the selection; the stored count (typed here or
        # carried over from normal mode) repeats the motion
        typed = self._typed_count()
        self.count_str = ""
        if key in _ARROW:
            self._motion(ctx, _ARROW[key], typed, select=True)
        elif key in _MOTION_CODES:
            self._motion(ctx, key, typed, select=True)
        else:
            return True
        if self.mode == VimMode.VISUAL_LINE:
            self._fix_linewise(buf)
        return True

    def _resolve_visual_gg(self, ctx: ActionContext) -> None:
        """Complete ``gg`` in VISUAL: extend the selection to line 1/count."""
        self.prefix = None
        buf = ctx.buffer
        typed = self._typed_count()
        self.count_str = ""
        target = min((typed or 1) - 1, len(buf.lines) - 1)
        # plan-c C3 (S-09): the visual gg landing column is the first
        # non-blank itself; the half-open selection deliberately stops
        # short of it (test_visual_gg_extends_to_the_first_line).
        buf.set_cursor((target, first_non_blank(buf.lines[target])), select=True)
        if self.mode == VimMode.VISUAL_LINE:
            self._fix_linewise(buf)

    def _resolve_visual_replace(self, ctx: ActionContext, ch: str) -> None:
        """Replace every selected character with *ch* (vim visual ``r``)."""
        self.prefix = None
        buf = ctx.buffer
        sel = buf.selection()
        if sel is None or sel[0] >= sel[1]:
            ctx.ui.message("nothing to replace")
            return
        (r0, c0), (r1, c1) = sel
        parts: list[str] = []
        for row in range(r0, r1 + 1):
            line = buf.lines[row]
            start = c0 if row == r0 else 0
            end = c1 if row == r1 else len(line)
            parts.append(ch * max(0, end - start))
        buf.replace_range((r0, c0), (r1, c1), "\n".join(parts))
        self.mode = VimMode.NORMAL
        ctx.ui.message("replaced selection")

    def drop_visual(self) -> None:
        """Leave visual mode back to NORMAL (a mouse click ends the selection).

        The anchor itself is cleared by the caller's following cursor move
        (:meth:`~yate.editor_core.buffer.TextBuffer.set_cursor` with
        ``select=False``), keeping this method free of buffer knowledge.

        Extra multi-cursor points are NOT cleared here: multi-cursor and
        visual mode are mutually exclusive (the ``v``/``V`` branches clear
        the points before entering visual), so the only multi-cursor exits
        are the ESC branches here in the keymap and the mouse click path in
        ``yate.flows.mouse_flows`` (vsc mode only -- vim does not hook
        multi-cursor into the mouse).
        """
        if self.mode in (VimMode.VISUAL, VimMode.VISUAL_LINE):
            self.mode = VimMode.NORMAL

    def _fix_linewise(self, buf: TextBuffer) -> None:
        sel = buf.selection()
        if sel is None:
            r = buf.row
            buf.anchor = (r, 0)
            buf.cursor = (r, len(buf.lines[r]))
            return
        (r1, _), (r2, _) = sel
        buf.anchor = (r1, 0)
        buf.cursor = (r2, len(buf.lines[r2]))

    # ------------------------------------------------------------ normal mode

    def _handle_normal(self, ctx: ActionContext, key: str) -> bool:
        ui = ctx.ui
        buf = ctx.buffer

        if key == "\x1b":
            self._clear_pending()
            buf.clear_extra_cursors()
            return True

        if key == "\x1bc":  # ALT+C: add a cursor below the bottom-most point
            buf.clear_selection()
            buf.add_cursor_below()
            return True

        if key == "\x07":  # ctrl-g: go to line (same as typing :42)
            self._clear_pending()
            ui.goto_prompt()
            return True

        if self.pending_register == "":
            # waiting for the register letter after ": a-z names it, any
            # other key is silently dropped (unmapped-swallow semantics)
            if len(key) == 1 and "a" <= key <= "z":
                self.pending_register = key
            else:
                self.pending_register = None
            return True

        if (
            key.isdigit()
            and not (key == "0" and not self.count_str)
            and self.prefix not in _ARG_PREFIXES
        ):
            self.count_str = str(min(int(self.count_str + key), _MAX_COUNT))
            return True

        # resolve an armed prefix: "g" completes on a second "g", the
        # find-char prefixes complete on their printable argument key
        if self.comment_pending and self._resolve_comment_motion(ctx, key):
            return True
        if self.prefix == "g" and key == "g":
            self._resolve_gg(ctx)
            return True
        if self.prefix == "g" and key in ("j", "k"):
            # display-line motion (gj/gk); a headless KeyUi falls back to the
            # logical-row motion so legacy consumers keep their semantics
            count = self._typed_count() or 1
            self.prefix = None
            self.count_str = ""
            if ui.move_display_line is not None:
                ui.move_display_line(1 if key == "j" else -1, count, False)
            else:
                self._motion(ctx, key, count, select=False)
            return True
        if self.prefix == "g" and key == "c":
            self.prefix = None
            self.comment_pending = True
            return True
        if self.prefix == "g" and key == "d":
            # LSP go-to definition: a complete command, so every half-finished
            # state (count / register / operator) goes with it, mirroring the
            # gg resolution below the branch order.
            self._clear_pending()
            ui.execute_action("goto_definition")
            return True
        if self.prefix == "g" and key == "r":
            # LSP find references, dispatched exactly like ``gd`` above.
            self._clear_pending()
            ui.execute_action("find_references")
            return True
        if self.prefix in ("f", "F", "t", "T") and len(key) == 1 and key.isprintable():
            # no None guard needed here: the tuple test above already
            # narrows self.prefix to the find prefixes (pyright-verified)
            self._resolve_find(
                ctx,
                key,
                backward=self.prefix in ("F", "T"),
                till=self.prefix in ("t", "T"),
            )
            return True
        if self.prefix == "r" and len(key) == 1 and key.isprintable():
            self._resolve_replace(ctx, key)
            return True
        if self.prefix is not None:
            # unknown follower: drop the prefix, process the key as a fresh one
            self.prefix = None

        if self.op is not None and self._handle_operator_pending(ctx, key):
            return True

        if key == '"':
            # register prefix.  Kept after operator-pending: " is also a
            # text object target there (ca" changes inside the quotes).
            self.pending_register = ""
            return True

        # arm a prefix key ("g" / find-char / "r"); a pending operator survives
        # for the motion-completing prefixes and was already dropped otherwise
        if key in _PREFIX_KEYS:
            if key == "r" and self.op is not None:
                # r cannot complete an operator, vim cancels it instead
                self._clear_operator()
            self.prefix = key
            return True

        # arm an operator
        if key in ("d", "y", "c"):
            self._exit_multi(buf)
            self.op = key
            self.op_count = self._typed_count()
            self.op_register = self._take_named_register()
            self.count_str = ""
            return True

        if key in _ARROW or key in _MOTION_CODES:
            self._motion(ctx, _ARROW.get(key, key), self._typed_count(), select=False)
            self.count_str = ""
            return True

        if key in _SHIFT_KEYS:
            # must precede the extension-binding fallback: the help entries
            # above put "indent" / "outdent" in ``_index``, so falling through
            # would report them as unknown actions instead of shifting lines.
            # A shift is a complete command, so every half-finished operator /
            # prefix / register goes with it; the count is read *first* because
            # _clear_pending() empties count_str as well.
            count = self._take_count()
            self._clear_pending()
            self._exit_multi(buf)
            self._shift_row(buf, key, count)
            return True

        if key in (";", ","):
            # The count is consumed up front: a failed repeat must not leave
            # it armed for the next command, a hit repeats it n times (vim
            # ``3;``).  An armed operator never reaches this branch with the
            # count still typed: the operator-pending handler either repeats
            # the find itself or already cancelled the operator and cleared
            # the count, so taking it here cannot double-consume.
            n = self._take_count()
            if self.last_find is None:
                self._clear_pending()
                ui.message("no previous find")
                return True
            self._repeat_find(ctx, key, count=n)
            return True

        if key == "x":
            # a register prefix only arms operators/pastes: any other command
            # drops it first, so "ax cannot swallow the next yy into register a
            self.pending_register = None
            self._exit_multi(buf)
            count = self._take_count()
            remaining = max(0, len(buf.lines[buf.row]) - buf.col)
            for _ in range(min(count, remaining)):
                buf.delete_forward()
            return True
        if key == "p":
            self._exit_multi(buf)
            reg = self._take_named_register()
            self._prime_paste(buf, reg)
            for _ in range(min(self._take_count(), _MAX_PASTE_REPEAT)):
                buf.paste(below=True, named=reg)
            return True
        if key == "P":
            self._exit_multi(buf)
            reg = self._take_named_register()
            self._prime_paste(buf, reg)
            for _ in range(min(self._take_count(), _MAX_PASTE_REPEAT)):
                buf.paste(below=False, named=reg)
            return True
        if key == "u":
            self._clear_pending()
            self._exit_multi(buf)
            buf.undo()
            return True
        if key == "\x12":  # ctrl-r
            self._clear_pending()
            self._exit_multi(buf)
            buf.redo()
            return True
        if key == "J":
            self._clear_pending()
            self._exit_multi(buf)
            ui.execute_action("join_lines")
            return True
        if key == "\x04":  # ctrl-d
            self._clear_pending()
            self._exit_multi(buf)
            ui.execute_action("page_half_down")
            return True
        if key == "\x15":  # ctrl-u
            self._clear_pending()
            self._exit_multi(buf)
            ui.execute_action("page_half_up")
            return True
        if key == "\x06":  # ctrl-f
            self._clear_pending()
            self._exit_multi(buf)
            ui.execute_action("page_down")
            return True
        if key == "\x02":  # ctrl-b
            self._clear_pending()
            self._exit_multi(buf)
            ui.execute_action("page_up")
            return True

        # insert entry points
        entry = {
            "i": lambda: None,
            "I": buf.move_line_start,
            # set_cursor clamps to the line end, so "a" never spills onto the
            # next line the way raw move_right does from the EOL column
            "a": lambda: buf.set_cursor((buf.row, buf.col + 1)),
            "A": buf.move_line_end,
        }
        if key in entry:
            # Refuse insert entry on a read-only buffer (vim E21): stay in
            # NORMAL and surface the notice through the dispatch handler,
            # matching the o/O refusal path.
            if buf.read_only:
                raise BufferReadOnlyError("buffer is read-only")
            entry[key]()
            self._enter_insert(ui)
            return True
        if key == "o":
            self._exit_multi(buf)
            buf.move_line_end()
            buf.insert_newline()
            self._enter_insert(ui)
            return True
        if key == "O":
            self._exit_multi(buf)
            buf.move_line_start()
            buf.insert_newline()
            buf.move_up()
            self._enter_insert(ui)
            return True

        if key == "v":
            self._exit_multi(buf)
            self.mode = VimMode.VISUAL
            buf.anchor = buf.cursor
            ui.message("-- VISUAL --")
            return True
        if key == "V":
            self._exit_multi(buf)
            self.mode = VimMode.VISUAL_LINE
            r = buf.row
            buf.anchor = (r, 0)
            buf.cursor = (r, len(buf.lines[r]))
            ui.message("-- VISUAL LINE --")
            return True

        if key == "/":
            self.pending_register = None
            self._exit_multi(buf)
            ui.find_prompt(True)
            return True
        if key == "?":
            self.pending_register = None
            self._exit_multi(buf)
            ui.find_prompt(False)
            return True
        if key == ":":
            self.pending_register = None
            self._exit_multi(buf)
            ui.command_prompt()
            return True
        if key == "n":
            self.pending_register = None
            self._exit_multi(buf)
            ui.execute_action("find_next")
            return True
        if key == "N":
            self.pending_register = None
            self._exit_multi(buf)
            ui.execute_action("find_prev")
            return True

        # a register prefix never reaches extension bindings or unmapped keys
        self.pending_register = None

        # extensions may bind extra keys in normal mode
        if self._extension_binding(ctx, key):
            return True

        # swallow unmapped normal keys.  Vim discards a pending count with
        # them (``5<C-e>``-style garbage must not leak into the next
        # command, e.g. turning a later ``x`` into ``5x``).
        self.count_str = ""
        return True

    def _exit_multi(self, buf: TextBuffer) -> None:
        """Leave multi-cursor mode before a single-cursor NORMAL command."""
        buf.clear_extra_cursors()

    def _handle_operator_pending(self, ctx: ActionContext, key: str) -> bool:
        """Resolve *key* against the armed operator; ``False`` drops it."""
        op = self.op
        if op is None:
            return False
        if self.obj_scope is not None:
            return self._apply_text_object(ctx, key)
        if key == op:  # dd / yy / cc
            self._linewise_op(ctx, op)
            return True
        if key in ("i", "a"):
            self.obj_scope = key
            return True
        if key in _PREFIX_MOTIONS:
            self.prefix = key
            return True
        if key in (";", ",") and self.last_find is not None:
            self._repeat_find(ctx, key)
            return True
        if key in _MOTION_CODES or key in _ARROW:
            self._apply_operator(ctx, op, _ARROW.get(key, key))
            return True
        # Not a motion this operator understands: cancel it like vim does and
        # let the key fall through as a fresh normal-mode key.  Leaving the
        # operator armed would fire it on the next motion key instead.
        self._clear_pending()
        return False

    def _shift_row(self, buf: TextBuffer, key: str, count: int) -> None:
        """Indent or outdent *count* lines from the cursor's row (``>`` / ``<``).

        Normal mode carries no selection, and
        :meth:`~yate.editor_core.buffer.TextBuffer.indent_selection` falls back to
        :meth:`~yate.editor_core.buffer.TextBuffer.insert_tab` without one --
        which pads to the next tab stop *at the cursor*, not at the line start,
        so a cursor mid-row would get spaces spliced into the text.  Selecting
        the whole row first is what makes the command mean "shift this line"
        wherever the cursor happens to sit.

        The rows are selected through
        :meth:`~yate.editor_core.buffer.TextBuffer.set_cursor` instead of by
        assigning ``anchor`` / ``cursor`` directly: the two calls spell out
        "start at the line start, then extend to its end" (a lone
        ``select=True`` anchors at the *current* cursor, not at column 0), and
        the buffer's own invariant ends vertical goal-column tracking on the
        way.  Writing the attributes by hand would leave that clearing to
        whatever the edit happens to do downstream, which silently stops
        holding as soon as one of the paths becomes a no-op.

        *count* spans that many rows downward, each shifted by a single unit,
        which is what ``3>`` does in vim: the count is a line count, not a
        repeat count.  Reading the row inside the loop instead would re-indent
        the *same* line N times, and vim's own help text for these bindings
        ("Indent [count] lines") counts lines.  Fewer rows than asked for is
        not an error -- vim shifts what is there when ``3>`` runs near the end
        of the file, and so does the ``min`` below.  One selection covering
        the whole span also keeps the edit a single ``"step"`` undo entry,
        where a per-row loop committed one step per row.

        A span that degenerates to a single empty row (the anchor would equal
        the cursor, so there is no span to select) keeps the ``insert_tab``
        fallback, which is the sensible reading there: one unit at column 0.
        Either way the selection is dropped afterwards and the cursor returns
        to the first non-blank column of the row the command started from --
        the span's own end would leave it on the last row touched, which is
        not where vim puts it.

        *count* is passed in rather than read here because the caller has to
        consume it before dropping the pending command state.
        """
        row = buf.row
        last = min(row + count - 1, len(buf.lines) - 1)
        buf.set_cursor((row, 0))
        buf.set_cursor((last, len(buf.lines[last])), select=True)
        if key == ">":
            buf.indent_selection()
        else:
            buf.outdent_selection()
        buf.clear_selection()
        # indent_selection leaves the cursor at the end of the *span*, but vim
        # lands on the line the command started from, so walk back to it first
        # -- otherwise ``3>`` on a four-line file would drop the cursor on the
        # third line.  toggle=False on the move below: a toggle would bounce
        # off the first non-blank column back to 0 on a second press, and the
        # row may well sit there already.
        buf.set_cursor((row, 0))
        buf.move_line_start(toggle=False)

    def _linewise_op(self, ctx: ActionContext, op: str) -> None:
        """Run a counted linewise ``dd`` / ``yy`` / ``cc``."""
        buf = ctx.buffer
        ui = ctx.ui
        # ``d2dd`` multiplies the operator's count with the motion's (vim
        # semantics); previously the motion count was dropped -- and worse,
        # ``count_str`` was never reset here, so the ``2`` leaked into the
        # next command.
        n = (self.op_count or 1) * (self._typed_count() or 1)
        reg = self.op_register
        self._clear_operator()
        self.count_str = ""
        r1 = buf.row
        col = buf.col  # yy keeps the cursor where it is, like vim
        r2 = min(r1 + n - 1, len(buf.lines) - 1)
        buf.anchor = (r1, 0)
        buf.cursor = (r2, len(buf.lines[r2]))
        if op == "d":
            self._mirror(buf.delete_lines(named=reg), reg)
            ui.message("deleted line")
        elif op == "y":
            self._mirror(buf.yank_lines(named=reg), reg)
            buf.anchor = None
            buf.cursor = (r1, min(col, len(buf.lines[r1])))
            ui.message("yanked line")
        else:
            # change: the merged remains collapse into one empty line
            self._store_deleted(buf, buf.delete_selection(), reg)
            self._enter_insert(ui)

    def _resolve_comment_motion(self, ctx: ActionContext, key: str) -> bool:
        """Complete ``gc{motion}`` / ``gcc`` with the shared comment action.

        ``gcc`` (including a count) selects whole rows from the cursor and
        runs ``toggle_comment``.  A motion key is replayed with ``select=True``
        so the buffer carries a real row span; ``j`` / ``k`` / ``G`` are
        linewise, while word motions keep whatever rows they touch.  Unknown
        followers cancel ``gc`` and fall through as fresh NORMAL keys, never
        leaking into the operator pipeline.
        """
        buf = ctx.buffer
        if key == "c":
            count = self._take_count()
            row = buf.row
            last = min(row + count - 1, len(buf.lines) - 1)
            self._clear_pending()
            self._exit_multi(buf)
            buf.set_cursor((row, 0))
            buf.set_cursor((last, len(buf.lines[last])), select=True)
            ctx.ui.execute_action("toggle_comment")
            buf.clear_selection()
            buf.set_cursor((row, 0))
            buf.move_line_start(toggle=False)
            return True
        if key in _ARROW:
            code = _ARROW[key]
        elif key in _MOTION_CODES:
            code = key
        else:
            self._clear_pending()
            return False
        count = self._typed_count() or 1
        self._clear_pending()
        self._exit_multi(buf)
        start = buf.cursor
        buf.anchor = start
        self._motion(ctx, code, count, select=True)
        if start == buf.cursor:
            buf.clear_selection()
            return True
        ctx.ui.execute_action("toggle_comment")
        buf.clear_selection()
        buf.set_cursor(start)
        return True

    def _resolve_gg(self, ctx: ActionContext) -> None:
        """Complete ``gg``: a jump, or a linewise span for a pending operator."""
        self.prefix = None
        buf = ctx.buffer
        ui = ctx.ui
        motion_typed = self._typed_count()
        self.count_str = ""
        target = motion_typed if motion_typed is not None else self.op_count or 1
        op = self.op
        reg = self.op_register
        self._clear_operator()
        if op is None:
            r = min(target - 1, len(buf.lines) - 1)
            buf.set_cursor((r, first_non_blank(buf.lines[r])))
            return
        r1, r2 = sorted((target - 1, buf.row))
        r2 = min(r2, len(buf.lines) - 1)
        buf.anchor = (r1, 0)
        buf.cursor = (r2, len(buf.lines[r2]))
        if op == "y":
            self._mirror(buf.yank_lines(named=reg), reg)
            buf.anchor = None
            buf.cursor = (r1, 0)
            ui.message("yanked")
        elif op == "d":
            self._mirror(buf.delete_lines(named=reg), reg)
            ui.message("deleted")
        else:
            self._store_deleted(buf, buf.delete_selection(), reg)
            self._enter_insert(ui)

    def _find_target(
        self,
        ctx: ActionContext,
        ch: str,
        backward: bool,
        till: bool,
        count: int | None = None,
    ) -> Pos | None:
        """Locate the counted occurrence of *ch* on the cursor row.

        The count is the operator count times the motion count (vim ``2dfx``
        deletes through the second ``x``), or the explicit *count* a ``;`` /
        ``,`` repeat passes in -- one ``find_char`` scan instead of one per
        repeat (review G13).  ``None`` when the row has fewer matches, in
        which case nothing moves.
        """
        buf = ctx.buffer
        motion_typed = self._typed_count()
        self.count_str = ""
        n = count if count is not None else (self.op_count or 1) * (motion_typed or 1)
        col = find_char(buf.lines[buf.row], buf.col, ch, count=n, backward=backward, till=till)
        if col is None:
            return None
        return (buf.row, col)

    def _resolve_find(
        self,
        ctx: ActionContext,
        ch: str,
        *,
        backward: bool,
        till: bool,
        record: bool = True,
        select: bool = False,
        count: int | None = None,
    ) -> None:
        """Complete a find-char prefix: move, or run the pending operator.

        A miss reports through the UI and leaves the buffer untouched.  The
        operator span is inclusive of both the found char and the cursor char
        (vim ``dfx`` / ``dFx``); *record* is ``False`` for ``;``/`,` repeats
        so the direction flip on ``,` never rewrites the stored find.
        Visual callers pass ``select=True`` so the motion extends the
        selection instead of collapsing it.  *count* overrides the typed
        occurrence count for a ``;``/`,` repeat (review G13).
        """
        op = self.op
        reg = self.op_register
        target = self._find_target(ctx, ch, backward, till, count=count)
        self.prefix = None
        self._clear_operator()
        if target is None:
            ctx.ui.message("not found")
            return
        if record:
            self.last_find = (ch, backward, till)
        buf = ctx.buffer
        if op is None:
            buf.set_cursor(target, select=select)
            return
        if backward:
            # [target, cursor] inclusive -> half-open [target, cursor+1)
            end = (buf.row, min(buf.col + 1, len(buf.lines[buf.row])))
            self._apply_span(ctx, op, target, end, reg=reg)
        else:
            # [cursor, target] inclusive -> half-open [cursor, target+1)
            self._apply_span(ctx, op, buf.cursor, (buf.row, target[1] + 1), reg=reg)

    def _repeat_find(self, ctx: ActionContext, key: str, count: int = 1) -> None:
        """Re-run the last find: ``;`` keeps its direction, ``,`` flips it.

        *count* is the typed repeat count: the occurrence is located in one
        ``find_char`` scan (review G13), matching vim's ``3;`` semantics --
        the third occurrence from the cursor, not three separate searches
        whose intermediate ``t``-style failures would abort the repeat.
        """
        if self.last_find is None:
            return
        ch, backward, till = self.last_find
        if key == ",":
            backward = not backward
        self._resolve_find(
            ctx, ch, backward=backward, till=till, record=False, count=count
        )

    def _resolve_replace(self, ctx: ActionContext, ch: str) -> None:
        """Complete ``r{char}``: swap *count* chars for *ch*, or report.

        vim refuses a replace that would run past the end of the line; the
        cursor ends on the last replaced character.
        """
        self.prefix = None
        buf = ctx.buffer
        n = self._take_count()
        r, c = buf.cursor
        line = buf.lines[r]
        if c + n > len(line):
            ctx.ui.message("nothing to replace")
            return
        buf.replace_range((r, c), (r, c + n), ch * n)
        buf.cursor = (r, c + n - 1)

    def _enter_insert(self, ui: KeyUi) -> None:
        self._clear_pending()  # i/o/O/c must not leak a typed count
        self.mode = VimMode.INSERT
        ui.message("-- INSERT --")

    # -------------------------------------------------------------- counts

    def _typed_count(self) -> int | None:
        """The count typed so far, or ``None`` when no digits were given."""
        return min(int(self.count_str), _MAX_COUNT) if self.count_str else None

    def _take_count(self) -> int:
        n = self._peek_count()
        self.count_str = ""
        return n

    def _peek_count(self) -> int:
        return min(int(self.count_str), _MAX_COUNT) if self.count_str else 1

    @override
    def take_pending_count(self) -> int:
        """Consume the typed count before ``handle_key`` clears it (vim)."""
        return self._take_count()

    # ----------------------------------------------------------- registers

    def _take_named_register(self) -> str | None:
        """Consume the pending ``"`` register (None when there is none)."""
        reg = self.pending_register
        self.pending_register = None
        return reg

    def _mirror(self, text: str, named: str | None) -> None:
        """Mirror an unnamed-register write to the system clipboard.

        Only unnamed writes are mirrored: an explicit ``"`` register is
        pure internal storage and never touches the system clipboard.
        The copy is best effort -- an unavailable backend stays silent
        (the service logs it) -- so key paths never see a failure.
        """
        if named is None and text:
            copy_text(text)

    def _store_deleted(
        self, buf: TextBuffer, text: str | None, named: str | None
    ) -> None:
        """Store a ``delete_selection`` result and sync the system clipboard.

        ``None`` (no selection) is a no-op.  Unnamed deletes land in
        :attr:`TextBuffer.register` and mirror to the system clipboard
        (an empty string never reaches the clipboard); named ones go to
        :attr:`TextBuffer.named_registers` internally.
        """
        if text is None:
            return
        if named is None:
            buf.register = text
            if text:
                copy_text(text)
        else:
            buf.named_registers[named] = text

    def _prime_paste(self, buf: TextBuffer, named: str | None) -> None:
        """Seed the unnamed register from the system clipboard once per paste.

        A named register pastes from internal storage only -- the system
        clipboard is not read.  Otherwise the clipboard is read exactly
        once here, at the command entry, so a count paste (``3p``) never
        re-reads it mid-loop; an unavailable or empty clipboard leaves
        the unnamed register untouched (internal content is pasted).
        Read-only buffers skip the priming entirely: a paste that is
        about to fail must not mutate the register either.
        """
        if named is not None or buf.read_only:
            return
        text = paste_text()
        if text:
            buf.register = text

    # -------------------------------------------------------------- motions

    def _motion(self, ctx: ActionContext, code: str, count: int | None, select: bool) -> None:
        buf = ctx.buffer
        n = min(count if count is not None else 1, _MAX_COUNT)
        for _ in range(n):
            if code == "h":
                buf.move_left(select=select)
            elif code == "l":
                buf.move_right(select=select)
            elif code == "j":
                buf.move_down(select=select)
            elif code == "k":
                buf.move_up(select=select)
            elif code == "w":
                pos = next_word_pos(buf.lines, buf.row, buf.col)
                if pos is not None:
                    buf.set_cursor(pos, select=select)
            elif code == "b":
                pos = prev_word_pos(buf.lines, buf.row, buf.col)
                if pos is not None:
                    buf.set_cursor(pos, select=select)
            elif code == "e":
                r, c = buf.cursor
                nc = word_end_column(buf.lines[r], c)
                while nc is None and r < len(buf.lines) - 1:
                    r += 1
                    nc = word_end_column(buf.lines[r], 0, from_start=True)
                if nc is not None:
                    # normal mode lands on the word's last char; visual and
                    # operator mode land one past it so the half-open
                    # selection keeps the whole word
                    buf.set_cursor((r, nc + 1 if select else nc), select=select)
            elif code == "0":
                # move_line_start has a "col 0 <-> first non-blank" toggle;
                # vim's 0 always lands on column 0
                buf.set_cursor((buf.row, 0), select=select)
            elif code == "$":
                if select:
                    buf.move_line_end(select=True)
                else:
                    # vim's $ sits on the last char; operator and visual mode
                    # keep the virtual EOL column so half-open spans reach it
                    r = buf.row
                    buf.set_cursor((r, max(0, len(buf.lines[r]) - 1)))
            elif code == "G":
                # jump, not repeatable: a count names the target line.  Normal
                # mode lands on the first non-blank like vim's G; in visual
                # mode the half-open selection must keep the landed-on char,
                # so the cursor steps one past the first non-blank (the
                # e-motion precedent); without a count the span runs to the
                # line end like the ``$`` branch.
                if count is not None:
                    r = max(0, min(count - 1, len(buf.lines) - 1))
                else:
                    r = len(buf.lines) - 1
                if select:
                    col = (
                        min(first_non_blank(buf.lines[r]) + 1, len(buf.lines[r]))
                        if count is not None
                        else len(buf.lines[r])
                    )
                    buf.set_cursor((r, col), select=True)
                else:
                    buf.set_cursor((r, first_non_blank(buf.lines[r])))
                break  # G is a jump, never repeat it count times
            elif code == "g":
                # pending gg handled in caller
                break

    # ------------------------------------------------------------ operators

    def _apply_operator(self, ctx: ActionContext, op: str, code: str) -> None:
        """Run *op* over the charwise region covered by motion *code*."""
        motion_typed = self._typed_count()
        self.count_str = ""
        effective = (self.op_count or 1) * (motion_typed or 1)
        given = self.op_count is not None or motion_typed is not None
        count = effective if given else None
        reg = self.op_register
        self._clear_operator()
        if code in ("j", "k", "G"):
            self._apply_vertical_operator(ctx, op, code, count, reg)
            return
        buf = ctx.buffer
        start = buf.cursor
        if code == "w":
            row = buf.lines[start[0]]
            nc = next_word_start(row, start[1])
            if not start[1] < nc < len(row):
                # vim's exclusive rule: when w leaves the row (no further
                # word start on it) the operator stops at the line end
                # instead of swallowing the newline
                code = "$"
            elif op == "c" and self._on_non_blank(buf):
                # vim special case: cw on a word is ce; on whitespace it
                # stays dw.  On the last char of that word vim changes only
                # that char -- the e motion would run on to the next word.
                if count is None and at_word_end(buf.lines[start[0]], start[1]):
                    code = "l"
                else:
                    code = "e"
        elif code == "b":
            pos = prev_word_pos(buf.lines, *start)
            if pos is None or pos[0] != start[0]:
                # same rule backwards: b stops at the line start
                code = "0"
        buf.anchor = start
        self._motion(ctx, code, count, select=True)
        if code == "G" and count is not None:
            # vim's G lands on the first char of the target line and the
            # operator span includes it; yate selections are half-open
            r = buf.row
            buf.cursor = (r, min(1, len(buf.lines[r])))
        self._apply_span(ctx, op, start, buf.cursor, reg=reg)

    def _apply_vertical_operator(
        self, ctx: ActionContext, op: str, code: str, count: int | None,
        reg: str | None,
    ) -> None:
        """Run a linewise operator over ``j`` / ``k`` / ``G`` (vim semantics)."""
        buf = ctx.buffer
        ui = ctx.ui
        row = buf.row
        col = buf.col
        if code == "G":
            target = (count - 1) if count is not None else len(buf.lines) - 1
            target = max(0, min(target, len(buf.lines) - 1))
            r1, r2 = sorted((row, target))
        elif code == "j":
            r1 = row
            r2 = min(row + (count or 1), len(buf.lines) - 1)
        else:
            r1 = max(row - (count or 1), 0)
            r2 = row
        buf.anchor = (r1, 0)
        buf.cursor = (r2, len(buf.lines[r2]))
        if op == "y":
            self._mirror(buf.yank_lines(named=reg), reg)
            buf.anchor = None
            buf.cursor = (r1, min(col, len(buf.lines[r1])))
            ui.message("yanked")
            return
        if op == "d":
            self._mirror(buf.delete_lines(named=reg), reg)
            ui.message("deleted")
            return
        self._store_deleted(buf, buf.delete_selection(), reg)
        self._enter_insert(ui)

    def _apply_span(
        self, ctx: ActionContext, op: str, start: Pos, end: Pos, *,
        reg: str | None = None,
    ) -> None:
        """Run *op* over the charwise span from *start* inclusive to *end* exclusive.

        *end* is the first kept column, so ``len(row)`` is a legal end (span
        reaches the line end).  Callers build endpoints with ``+1`` arithmetic
        and pass through object spans; clamping the column here keeps an
        overshoot from reaching the buffer's half-open deletion, whose
        multi-row join would silently swallow text past the row end.  *reg*
        is the target ``"`` register taken from :attr:`op_register` by the
        caller before the operator was cleared (None = unnamed).
        """
        buf = ctx.buffer
        ui = ctx.ui
        er, ec = end
        if er < len(buf.lines) and ec > len(buf.lines[er]):
            end = (er, len(buf.lines[er]))
        buf.anchor = start
        buf.cursor = end
        if op == "y":
            if buf.has_selection():
                self._mirror(buf.yank_selection(named=reg), reg)
                buf.cursor = start
                buf.anchor = None
                ui.message("yanked")
            else:
                buf.anchor = None
            return
        text = buf.delete_selection()
        self._store_deleted(buf, text, reg)
        if op == "c":
            self._enter_insert(ui)
        elif text is not None:
            ui.message("deleted")

    def _apply_text_object(self, ctx: ActionContext, key: str) -> bool:
        """Resolve *key* as a text object and run the pending operator on it.

        The key is always consumed: a miss (unknown object, unbalanced pair)
        drops the operator without touching the buffer.
        """
        op = self.op
        scope = self.obj_scope
        reg = self.op_register
        motion_typed = self._typed_count()
        count = (self.op_count or 1) * (motion_typed or 1)
        self.prefix = None
        self._clear_operator()
        self.count_str = ""
        if op is None or scope is None:
            # unreachable: the operator-pending caller checked both before
            # dispatching here; the key stays consumed either way
            return True
        buf = ctx.buffer
        span = resolve_text_object(buf.lines, buf.cursor, scope, key, count)
        if span is None:
            ctx.ui.message("no text object")
            return True
        self._apply_span(ctx, op, span[0], span[1], reg=reg)
        return True

    @staticmethod
    def _on_non_blank(buf: TextBuffer) -> bool:
        """Whether the cursor sits on a non-blank character."""
        line = buf.lines[buf.row]
        return buf.col < len(line) and not line[buf.col].isspace()
