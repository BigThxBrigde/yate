"""The built-in action table.

Actions are named operations (``"save"``, ``"move_left"`` ...) decoupled from
keys: key maps bind keys to action names, the command line calls them by name,
and extensions can register new ones.

The registry itself lives in :mod:`yate.registries` (a leaf module); this
module wires the built-in table against a concrete :class:`~yate.editor.Editor`:
editing actions work on :attr:`ActionContext.buffer`, session-level actions
call the editor's operations.
"""

from __future__ import annotations

from yate.editor import Editor
from yate.editor_core.commenting import comment_range
from yate.editor_syntax import lang_for
from yate.keymaps.base import ActionContext
from yate.logs import tracing
from yate.registries import Action, ActionRegistry
from yate.services import clipboard

__all__ = ["Action", "ActionRegistry", "populate"]

log = tracing.get_logger(__name__)


def _register_editing(registry: ActionRegistry) -> None:
    """Register buffer editing actions (newline / delete / indent / comment)."""
    reg = registry.register

    def _newline(ctx: ActionContext) -> None:
        if ctx.buffer.has_extra_cursors():
            ctx.buffer.insert_at_points("\n")
        else:
            ctx.buffer.insert_newline(language=ctx.doc.filetype)

    def _delete_backward(ctx: ActionContext) -> None:
        if ctx.buffer.has_extra_cursors():
            ctx.buffer.delete_at_points()
        else:
            ctx.buffer.delete_backward()

    def _delete_forward(ctx: ActionContext) -> None:
        if ctx.buffer.has_extra_cursors():
            ctx.buffer.delete_forward_at_points()
        else:
            ctx.buffer.delete_forward()

    reg("newline", _newline, "Insert newline (auto-indent)")
    reg("insert_tab", lambda ctx: ctx.buffer.insert_tab(), "Indent / insert tab")
    reg("delete_backward", _delete_backward, "Delete char before cursor")
    reg("delete_forward", _delete_forward, "Delete char after cursor")
    reg("delete_word_back", lambda ctx: ctx.buffer.delete_backward(word=True), "Delete word back")
    reg("delete_word_fwd", lambda ctx: ctx.buffer.delete_forward(word=True), "Delete word forward")
    reg(
        "delete_to_line_start",
        lambda ctx: ctx.buffer.delete_to_line_start(),
        "Delete to line start",
    )
    reg("duplicate_line", lambda ctx: ctx.buffer.duplicate_line(), "Duplicate line / selection")
    reg("delete_line", lambda ctx: ctx.buffer.delete_lines(), "Delete line")
    reg("move_line_up", lambda ctx: ctx.buffer.move_line(-1), "Move line up")
    reg("move_line_down", lambda ctx: ctx.buffer.move_line(1), "Move line down")
    reg("indent", lambda ctx: ctx.buffer.indent_selection(), "Indent")
    reg("outdent", lambda ctx: ctx.buffer.outdent_selection(), "Outdent")
    reg("join_lines", lambda ctx: ctx.buffer.join_lines(), "Join lines")

    def _toggle_comment(ctx: ActionContext) -> None:
        """Toggle comment markers from the current file type's LangSpec.

        The row span is the active selection or the cursor row.  One
        :meth:`TextBuffer.replace_range` commits the whole span as a single
        undo step; the cursor is restored to its original row and shifted by
        the length delta on that row so repeated presses stay in place.
        """
        buf = ctx.buffer
        spec = lang_for(ctx.doc.filetype)
        if spec is None or (spec.line_comment is None and spec.block_comment is None):
            ctx.ui.message(f"no comment syntax for filetype {ctx.doc.filetype}")
            return
        rows = buf.selected_rows()
        first, last = rows if rows is not None else (buf.row, buf.row)
        if first < 0 or first > last or last >= buf.line_count:
            return
        # Only the selected rows need copying/comparing; a whole-document
        # copy here made one Ctrl+/ scale with file size instead of selection.
        before = list(buf.lines[first : last + 1])
        after = comment_range(
            before,
            0,
            len(before) - 1,
            line_comment=spec.line_comment,
            block_comment=spec.block_comment,
        )
        if after == before:
            return
        anchor = buf.anchor
        cursor = buf.cursor

        def remap(pos: tuple[int, int]) -> tuple[int, int]:
            row, col = pos
            if row < first or row > last:
                return pos
            offset = row - first
            old_line = before[offset]
            new_line = after[offset]
            prefix = 0
            while prefix < min(len(old_line), len(new_line)) and (
                old_line[prefix] == new_line[prefix]
            ):
                prefix += 1
            delta = len(new_line) - len(old_line)
            mapped = col + delta if col > prefix else col
            return row, max(prefix, min(mapped, len(new_line)))

        buf.replace_range(
            (first, 0),
            (last, len(before[-1])),
            "\n".join(after),
        )
        # replace_range clears the anchor; restore both ends so a second
        # press sees the same row span and removes exactly one layer.
        buf.anchor = remap(anchor) if anchor is not None else None
        buf.cursor = remap(cursor)

    reg("toggle_comment", _toggle_comment, "Toggle comment on line / selection")


def _register_navigation(registry: ActionRegistry, editor: Editor) -> None:
    """Register cursor movement and editor paging actions."""
    reg = registry.register

    reg("move_left", lambda ctx: ctx.buffer.move_left(), "Move left")
    reg("move_right", lambda ctx: ctx.buffer.move_right(), "Move right")
    reg("move_up", lambda ctx: ctx.buffer.move_up(), "Move up")
    reg("move_down", lambda ctx: ctx.buffer.move_down(), "Move down")
    reg("move_word_left", lambda ctx: ctx.buffer.move_left(word=True), "Move word left")
    reg("move_word_right", lambda ctx: ctx.buffer.move_right(word=True), "Move word right")
    reg("line_start", lambda ctx: ctx.buffer.move_line_start(), "Go to line start")
    reg("line_end", lambda ctx: ctx.buffer.move_line_end(), "Go to line end")
    reg("doc_start", lambda ctx: ctx.buffer.move_doc_start(), "Go to document start")
    reg("doc_end", lambda ctx: ctx.buffer.move_doc_end(), "Go to document end")
    reg("page_up", lambda ctx: editor.page(-1), "Page up")
    reg("page_down", lambda ctx: editor.page(1), "Page down")
    reg("page_half_up", lambda ctx: editor.page(-1, half=True), "Half page up")
    reg("page_half_down", lambda ctx: editor.page(1, half=True), "Half page down")


def _register_selection(registry: ActionRegistry) -> None:
    """Register selection and multi-cursor actions."""
    reg = registry.register

    reg("select_left", lambda ctx: ctx.buffer.move_left(select=True), "Select left")
    reg("select_right", lambda ctx: ctx.buffer.move_right(select=True), "Select right")
    reg("select_up", lambda ctx: ctx.buffer.move_up(select=True), "Select up")
    reg("select_down", lambda ctx: ctx.buffer.move_down(select=True), "Select down")
    reg(
        "select_word_left",
        lambda ctx: ctx.buffer.move_left(select=True, word=True),
        "Select word left",
    )
    reg(
        "select_word_right",
        lambda ctx: ctx.buffer.move_right(select=True, word=True),
        "Select word right",
    )
    reg(
        "select_line_start",
        lambda ctx: ctx.buffer.move_line_start(select=True, toggle=False),
        "Select to line start",
    )
    reg("select_line_end", lambda ctx: ctx.buffer.move_line_end(select=True), "Select to line end")
    reg("select_all", lambda ctx: ctx.buffer.select_all(), "Select all")

    def _add_cursor_below(ctx: ActionContext) -> None:
        ctx.buffer.add_cursor_below()

    reg("add_cursor_below", _add_cursor_below, "Add a cursor on the next row (multi-cursor)")

    def _clear_selection(ctx: ActionContext) -> None:
        ctx.buffer.clear_extra_cursors()
        ctx.buffer.clear_selection()

    reg("clear_selection", _clear_selection, "Clear selection")


def _register_history(registry: ActionRegistry) -> None:
    """Register undo / redo and the clipboard actions."""
    reg = registry.register

    reg("undo", lambda ctx: ctx.buffer.undo(), "Undo")
    reg("redo", lambda ctx: ctx.buffer.redo(), "Redo")

    def cut(ctx: ActionContext) -> None:
        """Cut the selection (or the whole line) into the system clipboard.

        The internal register is kept in sync too, so a clipboard-unavailable
        fallback still behaves like before.  An empty text never reaches the
        system clipboard, so a doomed cut cannot wipe the user's copy.

        The register is written only after the deletion succeeded
        (review 2026-10-02 #45 round 3): a failed cut on a read-only buffer
        must not prime the register with text that was never removed.
        """
        buf = ctx.buffer
        if buf.has_selection():
            text = buf.selected_text() or ""
            buf.delete_selection()
            buf.register = text
            if text:
                clipboard.copy_text(text)
        else:
            text = buf.delete_lines()
            if text:
                clipboard.copy_text(text)

    def copy(ctx: ActionContext) -> None:
        """Yank the selection (or the whole line) into the system clipboard.

        An empty yank updates the register but skips the system clipboard.
        """
        buf = ctx.buffer
        if buf.has_selection():
            text = buf.yank_selection()
        else:
            text = buf.yank_lines()
        if text:
            clipboard.copy_text(text)

    def paste(ctx: ActionContext) -> None:
        """Paste from the system clipboard, falling back to the register.

        When the system clipboard is unavailable (or empty), the internal
        unnamed register is pasted as before.  A read-only buffer skips the
        clipboard read and the register priming entirely -- a doomed paste
        mirrors the vim-side ``_prime_paste`` guard and pays no system call.
        """
        buf = ctx.buffer
        if not buf.read_only:
            text = clipboard.paste_text()
            if text:
                buf.register = text
        buf.paste()

    reg("cut", cut, "Cut")
    reg("copy", copy, "Copy")
    reg("paste", paste, "Paste")


def _register_files(registry: ActionRegistry, editor: Editor) -> None:
    """Register file and tab lifecycle actions."""
    reg = registry.register

    reg("save", lambda ctx: editor.document_flows.save_document(), "Save file")
    reg("open_prompt", lambda ctx: editor.document_flows.prompt_open(),
        "Open file by path")
    reg("new_buffer", lambda ctx: editor.document_flows.new_buffer(),
        "New empty buffer")
    reg("close_tab", lambda ctx: editor.document_flows.close_tab(),
        "Close current tab")
    reg("quit", lambda ctx: editor.quit(), "Quit yate")


def _register_search(registry: ActionRegistry, editor: Editor) -> None:
    """Register find / replace actions."""
    reg = registry.register

    reg("find", lambda ctx: editor.prompt_flows.find_prompt(True), "Find")
    reg("find_next", lambda ctx: editor.prompt_flows.find_next(True),
        "Next match")
    reg("find_prev", lambda ctx: editor.prompt_flows.find_next(False),
        "Previous match")
    reg("replace", lambda ctx: editor.prompt_flows.replace_prompt(),
        "Find & replace")
    reg("project_replace",
        lambda ctx: editor.overlays.open_project_replace(),
        "Find & replace in project (ctrl+h)")


def _register_view(registry: ActionRegistry, editor: Editor) -> None:
    """Register prompt / overlay / explorer / terminal view actions."""
    reg = registry.register

    reg("command_prompt", lambda ctx: editor.command_prompt(), "Ex command prompt")
    reg("show_hover_docs", lambda ctx: editor.hover.request_at_cursor(),
        "Show API documentation at cursor")
    # LSP navigation (the flow objects supply the methods; the lambdas
    # resolve ``editor.lsp_navigation`` lazily, exactly like the other
    # editor-level actions below -- registration never touches the editor).
    reg("goto_definition", lambda ctx: editor.lsp_navigation.goto_definition(),
        "Go to definition")
    reg("find_references", lambda ctx: editor.lsp_navigation.find_references(),
        "Find references")
    reg("show_outline", lambda ctx: editor.lsp_navigation.show_outline(),
        "Show document outline")
    reg("rename_symbol", lambda ctx: editor.lsp_navigation.rename_symbol(),
        "Rename symbol at cursor")
    reg("show_code_actions", lambda ctx: editor.lsp_navigation.show_code_actions(),
        "Show code actions")
    reg("show_signature_help", lambda ctx: editor.lsp_navigation.show_signature_help(),
        "Show signature help")
    reg("goto_prompt", lambda ctx: editor.prompt_flows.goto_prompt(),
        "Go to line (enter a line number)")
    reg("quick_open", lambda ctx: editor.overlays.open_file_palette(),
        "Quick file open")
    reg("command_palette", lambda ctx: editor.overlays.open_command_palette(),
        "Command palette")
    reg("file_manager", lambda ctx: editor.file_manager_flows.open_overlay(),
        "open the file manager overlay (lf-style)")
    reg("focus_explorer", lambda ctx: editor.focus_explorer(), "Focus explorer")
    reg("focus_editor", lambda ctx: editor.focus_editor(), "Focus editor")
    reg("toggle_explorer", lambda ctx: editor.toggle_explorer(), "Toggle explorer")
    reg("manual", lambda ctx: editor.overlays.show_manual(), "Open the user manual")
    reg("shell_prompt", lambda ctx: editor.shell.open_prompt(), "Run shell command")
    reg("prev_tab", lambda ctx: editor.document_flows.cycle_tab(-1),
        "Previous tab")
    reg("next_tab", lambda ctx: editor.document_flows.cycle_tab(1), "Next tab")
    reg("help", lambda ctx: editor.overlays.show_help(), "Keyboard shortcuts help")
    reg("toggle_whichkey", lambda ctx: editor.whichkey.toggle(),
        "Toggle the which-key panel")
    reg("toggle_keymap", lambda ctx: editor.toggle_keymap(), "Toggle vsc/vim keymap")
    reg("toggle_soft_wrap", lambda ctx: editor.toggle_soft_wrap(),
        "Toggle soft wrap")
    reg(
        "toggle_screensaver",
        lambda ctx: editor.overlays.toggle_screensaver(),
        "Toggle the idle screensaver",
    )


def _register_macros_and_jumps(registry: ActionRegistry, editor: Editor) -> None:
    """Register macro, jump-list, mark and quickfix navigation actions."""
    reg = registry.register

    reg("macro_record", lambda ctx: editor.macro_flows.toggle_record(),
        "Toggle macro recording")
    reg("macro_play",
        lambda ctx: editor.macro_flows.request_play(
            editor.session.macro.pending_count),
        "Play a recorded macro")
    reg("macro_replay_last",
        lambda ctx: editor.macro_flows.replay_last(
            editor.session.macro.pending_count),
        "Repeat the last macro replay")

    reg("jump_back", lambda ctx: editor.navigation_flows.jump_back(),
        "Jump back in jump history (alt+left)")
    reg("jump_forward", lambda ctx: editor.navigation_flows.jump_forward(),
        "Jump forward in jump history (alt+right)")
    reg("marks_overlay", lambda ctx: editor.navigation_flows.show_marks(),
        "Open the marks overview (alt+m)")

    # Quickfix result navigation (the lambdas resolve ``editor.quickfix_flows``
    # lazily, exactly like the other editor-level actions above -- registration
    # never touches the editor).
    reg("quickfix_next", lambda ctx: editor.quickfix_flows.next(),
        "Go to the next quickfix entry (alt+j)")
    reg("quickfix_prev", lambda ctx: editor.quickfix_flows.prev(),
        "Go to the previous quickfix entry (alt+k)")
    reg("quickfix_open", lambda ctx: editor.quickfix_flows.open(),
        "Open the quickfix result panel (alt+q)")


def populate(registry: ActionRegistry, editor: Editor) -> None:
    """Register all built-in actions on *registry*.

    Editing actions work on :attr:`ActionContext.buffer`; session-level
    actions call *editor* (the running editor).  The single registry entry
    stays here while the table itself is split into per-domain registrars,
    so no function body owns the whole surface (review P2-6).
    """
    _register_editing(registry)
    _register_navigation(registry, editor)
    _register_selection(registry)
    _register_history(registry)
    _register_files(registry, editor)
    _register_search(registry, editor)
    _register_view(registry, editor)
    _register_macros_and_jumps(registry, editor)
    log.info("builtin actions populated: %d", len(registry.names()))
