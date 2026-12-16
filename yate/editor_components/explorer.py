"""File tree / resource explorer (Textual Tree widget).

The tree owns the whole explorer experience: navigation, the vim-style file
operations (``a``/``A``/``r``/``d``) and the prompt flows behind them.  It is
constructed with concrete collaborators only -- the document session, the
workspace and the prompt bar -- plus the few editor callbacks it triggers
(opening a file, focusing the editor, the vim ``ctrl+w`` chord).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import override

from rich.text import Text
from textual.events import Key
from textual.widgets import Tree
from textual.widgets.tree import TreeNode

from yate.logs import tracing
from yate.paths import load_tcss
from yate.services.git import GitFileKind
from yate.services.workspace import IGNORED_NAMES, Workspace
from yate.session import EditorSession

from yate.editor_components import theme
from yate.editor_components.commandline import PromptBar
from yate.editor_components.icons import icon_color, icon_for_path
from yate.editor_components.scrollbars import apply_scrollbar_theme, apply_slim_scrollbars

#: data attached to a tree node: the path it represents (None = placeholder)
NodeData = Path | None

log = tracing.get_logger(__name__)


def _git_name_style(kind: GitFileKind, t: theme.Theme) -> str:
    """Rich style string for one git status kind.

    Kept module-local (and mirrored by the file manager model's own table):
    the two consumers each hold their mapping -- no shared type layer.
    """
    if kind is GitFileKind.ADDED:
        return t.green
    if kind in (GitFileKind.MODIFIED, GitFileKind.RENAMED):
        return t.yellow
    if kind is GitFileKind.UNTRACKED:
        return t.orange
    if kind is GitFileKind.UNMERGED:
        return f"bold {t.red}"
    return f"{t.red} strike"


class ExplorerTree(Tree[NodeData]):
    """Directory tree with Nerd Font glyphs, lazy-loaded on expand."""

    #: unsubscribe hook from :func:`yate.editor_components.theme.subscribe`;
    #: ``None`` while not mounted.
    _theme_unsubscribe: theme.Unsubscribe | None = None

    #: icon-only expand/collapse affordance (issue IKINF3): Textual's default
    #: "▶ "/"▼ " arrows are dropped entirely -- the folder's open/closed glyph
    #: (swapped by :meth:`_relabel` on toggle) carries the state instead.
    ICON_NODE = ""
    ICON_NODE_EXPANDED = ""

    #: Flat indent rails (issue IKINF3): a bare "│" per level, dropping the
    #: "├─" branch cross Textual renders by default so the tree matches the
    #: reference look.  Textual's slot semantics (see its render_line): the
    #: ancestor slots draw ``vertical`` for every non-last ancestor, and the
    #: node's own slot draws ``terminator`` when it is the last sibling or
    #: ``cross`` otherwise.  With guide_depth=2 every slot is 2 cells and a
    #: node's icon sits one slot right of its own slot, so both ``vertical``
    #: and ``terminator`` land exactly beneath the parent icon.
    LINES: dict[str, tuple[str, str, str, str]] = {
        "default": ("  ", "│ ", "└ ", "│ "),
        "bold": ("  ", "┃ ", "┗ ", "┃ "),
        "double": ("  ", "║ ", "╚ ", "║ "),
    }

    DEFAULT_CSS = load_tcss("explorer-tree.tcss")

    def __init__(
        self,
        session: EditorSession,
        workspace: Workspace,
        prompt: PromptBar,
        *,
        open_path: Callable[[Path], None] | None = None,
        focus_editor: Callable[[], None],
        window_prefix: Callable[[Key], bool] | None = None,
        status_of: Callable[[Path], GitFileKind | None] | None = None,
        # Named widget params (mirrors textual.widgets.Tree.__init__ as of
        # 8.2.8); construction sites pass only ``id=`` through here (plan R9).
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
        disabled: bool = False,
    ) -> None:
        # The root node shows the open folder name; refresh_tree() fills it in.
        super().__init__(
            Text(""), name=name, id=id, classes=classes, disabled=disabled
        )
        self.session = session
        self.workspace = workspace
        self.prompt = prompt
        self.open_path = open_path
        self.focus_editor = focus_editor
        self.window_prefix = window_prefix
        #: Git status lookup for tree coloring (``None`` = no coloring).
        self.status_of = status_of
        self.show_root = True
        self.guide_depth = 2
        #: last node the user selected (opened); survives refresh_tree even
        #: when the tree lost focus (Textual resets cursor_line to -1 then)
        self._last_selected: Path | None = None
        #: pending prompt target of the create / rename / delete flow
        self._target: Path | None = None
        self._is_dir = False
        # Tree's auto_expand toggles on every select, which would cancel the
        # explicit toggle in on_tree_node_selected (l/enter would do nothing)
        self.auto_expand = False

    # --------------------------------------------------------------- data

    def _expanded_paths(self) -> set[Path]:
        """Collect the paths of all currently expanded directory nodes."""
        out: set[Path] = set()

        def walk(node: TreeNode[NodeData]) -> None:
            if node.is_expanded and isinstance(node.data, Path):
                out.add(node.data)
            for child in node.children:
                walk(child)

        walk(self.root)
        return out

    def refresh_tree(self) -> None:
        """(Re)build the tree from the workspace root (theme aware).

        The expansion state of all directories survives the rebuild, and
        the cursor stays on the same path (clamped by Textual if the node
        vanished, which would otherwise jump it to the last visible row).
        """
        t = theme.active()
        self.styles.background = t.panel
        root_path = self.workspace.root
        if root_path is None:
            self.clear()
            self.root.label = Text(" no folder open", style=t.fg_dim)
            self.root.data = None
            self.refresh()
            return
        expanded = self._expanded_paths()
        # prefer the last opened file (mouse clicks do not move the tree
        # cursor, and the cursor is even reset when the tree loses focus)
        cursor_path = self._last_selected or self._cursor_path()
        self.clear()
        self.root.label = self._label(root_path, True, True)
        self.root.data = root_path
        self._load_children(self.root, root_path, expanded)
        self.root.expand()
        if cursor_path is not None:
            # node._line is stale until Textual recomputes the tree lines,
            # so restore the cursor after the next layout pass
            self.call_after_refresh(self._restore_cursor, cursor_path)
        self.refresh()

    def _restore_cursor(self, path: Path) -> None:
        """Put the tree cursor back on *path*; forget it when it vanished.

        A deleted / renamed selection must not stick around: keeping it
        would pin every later refresh to a node that no longer exists
        instead of falling back to the live tree cursor.
        """
        line = self._line_of(path)
        if line is not None:
            self.cursor_line = line
        else:
            self._last_selected = None

    def _line_of(self, path: Path) -> int | None:
        """Visible row index of the node representing *path*.

        Matches Textual's rendering order: depth-first over expanded nodes.
        Computed from the model so it is valid before the next layout pass.
        """
        found: list[int] = []
        counter = -1

        def walk(node: TreeNode[NodeData]) -> None:
            nonlocal counter
            counter += 1
            if isinstance(node.data, Path) and node.data == path:
                found.append(counter)
                return
            if node.is_expanded:
                for child in node.children:
                    walk(child)

        walk(self.root)
        return found[0] if found else None

    def _find_node(
        self, node: TreeNode[NodeData], path: Path
    ) -> TreeNode[NodeData] | None:
        """Depth-first search for the node representing *path*."""
        for child in node.children:
            if isinstance(child.data, Path) and child.data == path:
                return child
            if child.is_expanded:
                found = self._find_node(child, path)
                if found is not None:
                    return found
        return None

    def _load_children(
        self,
        node: TreeNode[NodeData],
        directory: Path,
        expanded: set[Path] | None = None,
    ) -> None:
        placeholder = Text("", style=theme.active().fg_dim)
        for entry in self.workspace.list_dir(directory):
            if entry.name in IGNORED_NAMES:
                continue
            # pass the real expansion state so a rebuilt tree renders the
            # open-folder glyph for directories that survive the rebuild
            label = self._label(
                entry.path, entry.is_dir, expanded is not None and entry.path in expanded
            )
            child = node.add(label, data=entry.path, allow_expand=entry.is_dir)
            if entry.is_dir:
                # placeholder so the node shows as expandable before load
                child.add(placeholder, data=None)
                if expanded is not None and entry.path in expanded:
                    # load synchronously and recurse so directories at ANY
                    # depth keep their expansion (the async lazy-load path
                    # below has no `expanded` set and would collapse them)
                    child.remove_children()
                    self._load_children(child, entry.path, expanded)
                    child.expand()

    def _label(self, path: Path, is_dir: bool, expanded: bool) -> Text:
        t = theme.active()
        name = path.name or str(path)
        icon = icon_for_path(name, is_dir, expanded)
        git_style = self._git_style(path)
        text = Text()
        text.append(icon + " ", style=icon_color(name, is_dir, t.accent))
        # a directory keeps its accent unless an aggregated child status
        # hits (deleted files surface on their parent directory row);
        # untracked directories aggregate to UNTRACKED the same way.
        text.append(name, style=git_style or (t.accent if is_dir else t.fg))
        return text

    def _git_style(self, path: Path) -> str | None:
        """Rich style string for *path*'s git status (``None`` = clean)."""
        if self.status_of is None:
            return None
        kind = self.status_of(path)
        if kind is None:
            return None
        return _git_name_style(kind, theme.active())

    def _relabel(self, node: TreeNode[NodeData]) -> None:
        """Rebuild a directory node's label to match its expansion state.

        The toggle arrows are suppressed (see ``ICON_NODE``), so the folder
        glyph itself must flip between closed and open when the node is
        toggled.  Placeholders (``data is None``) and file nodes are left
        alone -- only directories carry the stateful glyph.
        """
        path = node.data
        if isinstance(path, Path) and node.allow_expand:
            node.set_label(self._label(path, True, node.is_expanded))

    # ---------------------------------------------------------- lifecycle

    @override
    def on_mount(self) -> None:
        """Own the theme painting and register for theme-change updates."""
        # Tree inherits ScrollView.on_mount (scrollbar visibility refresh).
        super().on_mount()
        apply_slim_scrollbars(self)
        self._apply_theme()
        theme.attach(self, self._apply_theme)

    def on_unmount(self) -> None:
        """Detach from the theme broadcast."""
        theme.detach(self)

    def _apply_theme(self) -> None:
        """Paint the scrollbar palette and relabel the tree in place.

        Slim-scrollbar palette (issue IKINF3), shared with the editor view
        and the diff panes: the track is fully transparent (ScrollBar
        composites alpha<1 over the parent background), so only the thin
        partial-block thumb is visible; a faint tint appears on hover, the
        thumb brightens on drag.

        Theme switching relabels the existing nodes in place
        (:meth:`_retheme`, review 2026-09-27 #3) instead of the full
        :meth:`refresh_tree` rebuild: labels embed theme colors, but the
        rebuild also re-lists every directory, which is wasted work on a
        pure color change.
        """
        self._retheme()

    def _retheme(self) -> None:
        """Repaint the scrollbar palette, background and node labels.

        Labels embed theme colors (``_label``), so a theme switch must
        re-render them; unlike :meth:`refresh_tree` this keeps the node
        structure, the cursor and the lazy-loading placeholders untouched.
        """
        apply_scrollbar_theme(self)
        t = theme.active()
        self.styles.background = t.panel

        def walk(node: TreeNode[NodeData]) -> None:
            if isinstance(node.data, Path):
                node.label = self._label(
                    node.data, node.data.is_dir(), node.is_expanded
                )
            elif node is self.root:
                node.label = Text(" no folder open", style=t.fg_dim)
            else:
                node.label = Text("", style=t.fg_dim)
            for child in node.children:
                walk(child)

        walk(self.root)
        self.refresh()

    def refresh_git_colors(self) -> None:
        """Re-label every node in place after a git status change.

        Reuses the :meth:`_retheme` walk body (each ``Path`` node's label is
        rebuilt through :meth:`_label`, so directory rows pick up the
        aggregated child status and file rows their own kind) without
        touching the scrollbar palette, the background or the node
        structure: the lightweight repaint for a refreshed status snapshot,
        instead of the full :meth:`refresh_tree` rebuild that re-lists
        every directory.
        """

        def walk(node: TreeNode[NodeData]) -> None:
            if isinstance(node.data, Path):
                node.label = self._label(
                    node.data, node.data.is_dir(), node.is_expanded
                )
            for child in node.children:
                walk(child)

        walk(self.root)
        self.refresh()

    # ------------------------------------------------------------- events

    def on_tree_node_expanded(self, event: Tree.NodeExpanded[NodeData]) -> None:
        """Lazily load a directory's children the first time it expands."""
        node = event.node
        path = node.data
        if not isinstance(path, Path) or not path.is_dir():
            return
        # Lazy load: replace the empty placeholder with real children.
        if len(node.children) == 1 and node.children[0].data is None:
            node.remove_children()
            self._load_children(node, path)
        self._relabel(node)

    def on_tree_node_collapsed(self, event: Tree.NodeCollapsed[NodeData]) -> None:
        """Keep the lazy-load placeholder trick consistent after collapsing."""
        node = event.node
        path = node.data
        if isinstance(path, Path) and path.is_dir():
            if not node.children:
                node.add(Text("", style=theme.active().fg_dim), data=None)
            self._relabel(node)

    def on_tree_node_selected(self, event: Tree.NodeSelected[NodeData]) -> None:
        """Enter: toggle directories, open files in the editor."""
        path = event.node.data
        if not isinstance(path, Path):
            return
        self._last_selected = path
        if path.is_dir():
            event.node.toggle()
            return
        log.debug("explorer open: %s", path)
        if self.open_path is not None:
            self.open_path(path)
        self.focus_editor()

    # ------------------------------------------------------- vim-style keys

    @staticmethod
    def _is_plain_typing(event: Key) -> bool:
        """True for printable single characters (consume, do not forward)."""
        key = event.key
        if "+" in key:
            return False
        if len(key) == 1 and key.isprintable():
            return True
        char = event.character
        return bool(char and len(char) == 1 and char.isprintable())

    def on_key(self, event: Key) -> None:
        """Vim-style navigation plus file operations (a/A/r/d)."""
        # the vim ctrl+w window chord runs before everything else (same as
        # the editor view): the pending hjkl would otherwise be eaten by
        # the navigation handlers below
        if self.window_prefix is not None and self.window_prefix(event):
            event.stop()
            event.prevent_default()
            return
        key = event.key

        def consume() -> None:
            event.stop()
            event.prevent_default()

        if key == "j":
            consume()
            self.action_cursor_down()
        elif key == "k":
            consume()
            self.action_cursor_up()
        elif key == "l":
            consume()
            self.action_select_cursor()
        elif key == "h":
            consume()
            node = self.cursor_node
            if node is not None and node.is_expanded:
                node.collapse()
            else:
                self.action_cursor_parent()
        elif key == "a":
            consume()
            self.prompt_new_file(self._cursor_path())
        elif key == "A":
            consume()
            self.prompt_new_dir(self._cursor_path())
        elif key == "H":
            consume()
            self.workspace.show_hidden = not self.workspace.show_hidden
            self.refresh_tree()
            self.prompt.write(
                f"hidden files {'shown' if self.workspace.show_hidden else 'hidden'}"
            )
        elif key == "r":
            consume()
            self.prompt_rename(self._cursor_path())
        elif key in ("d", "delete"):
            consume()
            self.prompt_delete(self._cursor_path())
        elif key == "escape":
            consume()
            self.focus_editor()
        elif self._is_plain_typing(event):
            # consume plain typing so it does not leak into the editor
            consume()

    def _cursor_path(self) -> Path | None:
        """Path of the node under the cursor (``None`` for placeholders)."""
        node = self.cursor_node
        data = node.data if node is not None else None
        return data if isinstance(data, Path) else None

    # ----------------------------------------------------- prompt flows

    def prompt_new_file(self, directory: Path | None) -> None:
        """``a``: prompt for a new file next to / inside *directory*."""
        self._prompt_new(directory, is_dir=False)

    def prompt_new_dir(self, directory: Path | None) -> None:
        """``A``: prompt for a new folder next to / inside *directory*."""
        self._prompt_new(directory, is_dir=True)

    def _prompt_new(self, directory: Path | None, *, is_dir: bool) -> None:
        if directory is None:
            self.prompt.write("select a file or folder first", kind="warn")
            return
        # on a file entry the sibling directory is the creation target
        if not directory.is_dir():
            directory = directory.parent
        mode = "new_dir" if is_dir else "new_file"
        # A created file opens for editing -> focus the editor; a folder
        # keeps the explorer focused.
        refocus = self._refocus_explorer if is_dir else self.focus_editor
        if not self.prompt.activate(
            mode,
            placeholder=f"created inside {directory.name}/",
            on_submit=self.submit_create,
            refocus=refocus,
        ):
            return
        self._target = directory
        self._is_dir = is_dir

    def prompt_rename(self, path: Path | None) -> None:
        """``r``: prompt for a new name for *path*."""
        if path is None:
            self.prompt.write("select a file or folder first", kind="warn")
            return
        if not self.prompt.activate(
            "rename",
            initial=path.name,
            placeholder=f"renaming {path.name}",
            on_submit=self.submit_rename,
            refocus=self._refocus_explorer,
        ):
            return
        self._target = path

    def prompt_delete(self, path: Path | None) -> None:
        """``d``: prompt for the confirmation that deletes *path*."""
        if path is None:
            self.prompt.write("select a file or folder first", kind="warn")
            return
        kind = "folder" if path.is_dir() else "file"
        if not self.prompt.activate(
            "delete",
            placeholder=f"{kind} {path.name} — type y to confirm",
            on_submit=self.submit_delete,
            refocus=self._refocus_explorer,
        ):
            return
        self._target = path

    def _refocus_explorer(self) -> None:
        if self.workspace.root is not None:
            self.focus()

    # ----------------------------------------------------------- submission

    def submit_create(self, name: str) -> None:
        """Prompt submitted: create the pending entry."""
        directory = self._target
        if directory is None:
            return
        try:
            target = self.workspace.create_entry(directory, name, is_dir=self._is_dir)
        except ValueError as exc:
            self.prompt.write(f"invalid name: {exc}", kind="error")
            return
        except FileExistsError as exc:
            self.prompt.write(str(exc), kind="error")
            return
        except OSError as exc:
            self.prompt.write(f"create failed: {exc}", kind="error")
            return
        self.refresh_tree()
        self.prompt.write(f"created {target.name}", kind="ok")
        if not self._is_dir:
            # VS Code behavior: a new file opens right away
            if self.open_path is not None:
                self.open_path(target)

    def submit_rename(self, name: str) -> None:
        """Prompt submitted: rename the pending path."""
        path = self._target
        if path is None:
            return
        try:
            new_path = self.workspace.rename_entry(path, name)
        except ValueError as exc:
            self.prompt.write(f"invalid name: {exc}", kind="error")
            return
        except FileExistsError as exc:
            self.prompt.write(str(exc), kind="error")
            return
        except OSError as exc:
            self.prompt.write(f"rename failed: {exc}", kind="error")
            return
        # keep tabs pointing at the moved document
        self.session.retarget(path, new_path)
        self.refresh_tree()
        self.prompt.write(f"renamed to {new_path.name}", kind="ok")

    def submit_delete(self, confirm: str) -> None:
        """Prompt submitted: delete the pending path when confirmed."""
        path = self._target
        if path is None:
            return
        if confirm.strip().lower() not in ("y", "yes"):
            self.prompt.write("delete cancelled")
            return
        try:
            self.workspace.remove_entry(path)
        except OSError as exc:
            self.prompt.write(f"delete failed: {exc}", kind="error")
            return
        closed = self.session.close_under(path)
        self.refresh_tree()
        if closed:
            self.prompt.write(
                f"deleted {path.name} (closed {len(closed)} open tab(s))", kind="ok"
            )
        else:
            self.prompt.write(f"deleted {path.name}", kind="ok")
