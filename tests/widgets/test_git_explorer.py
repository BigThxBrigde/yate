"""L2 explorer tree git coloring (git-integration wave-2 plan-c).

The tree takes an injected ``status_of`` callable and colors file rows by
their kind and directory rows by the aggregated child kind (heaviest wins,
so deleted files surface on the parent directory row).  Tests build a real
``ExplorerTree`` over a tmp ``Workspace`` (the ``tests/widgets/test_explorer.py``
fixture precedent) and read the name span of the rebuilt node labels.
"""

# tests legitimately poke at tree internals:
# pyright: reportPrivateUsage=false

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from rich.style import Style
from rich.text import Text
from textual.widgets.tree import TreeNode

from yate.config import YateConfig
from yate.editor_components import theme
from yate.editor_components.explorer import ExplorerTree
from yate.editor_components.theme.themes import THEMES
from yate.services.git import GitFileKind
from yate.services.workspace import Workspace
from yate.session import EditorSession


class _FakePrompt:
    """Minimal PromptBar stand-in (records writes, never used in these tests)."""

    def __init__(self) -> None:
        self.writes: list[tuple[str, str]] = []

    def activate(
        self,
        mode: str,
        *,
        placeholder: str = "",
        initial: str = "",
        on_submit: object = None,
        refocus: object = None,
    ) -> bool:
        """Record the requested mode and accept."""
        return True

    def write(self, text: str, kind: str = "info") -> None:
        """Record a (text, kind) message like the real prompt bar."""
        self.writes.append((text, kind))


def _make_tree(
    tmp_path: Path,
    status_of: Callable[[Path], GitFileKind | None] | None,
    *,
    with_status: bool = True,
) -> ExplorerTree:
    """An ExplorerTree over *tmp_path*, optionally without the callback."""
    workspace = Workspace(tmp_path)
    session = EditorSession(YateConfig())
    kwargs: dict[str, Any] = {}
    if with_status:
        kwargs["status_of"] = status_of
    tree = ExplorerTree(
        session,
        workspace,
        cast(Any, _FakePrompt()),
        open_path=lambda path: None,
        focus_editor=lambda: None,
        window_prefix=lambda event: False,
        **kwargs,
    )
    tree.refresh_tree()
    return tree


def _node_label(node: TreeNode[Path | None]) -> Text:
    """The node's label narrowed to rich Text (``TreeNode.label`` is Text|str)."""
    label = node.label
    assert isinstance(label, Text)
    return label


def _name_style(node_label: Text) -> str | Style:
    """The style of the name span (the second span; the first is the icon)."""
    return node_label.spans[1].style


def _label_shapes(tree: ExplorerTree) -> list[tuple[str, list[tuple[int, int, str]]]]:
    """Comparable (plain, spans) shapes of every node label, depth-first."""
    shapes: list[tuple[str, list[tuple[int, int, str]]]] = []

    def walk(node: TreeNode[Path | None]) -> None:
        label = _node_label(node)
        shapes.append(
            (
                label.plain,
                [(s.start, s.end, str(s.style)) for s in label.spans],
            )
        )
        for child in node.children:
            walk(child)

    walk(tree.root)
    return shapes


def test_explorer_file_row_colored_by_kind(tmp_path: Path) -> None:
    """A MODIFIED file row's name span takes the theme yellow."""
    (tmp_path / "mod.py").write_text("x\n", encoding="utf-8")
    tree = _make_tree(tmp_path, lambda p: GitFileKind.MODIFIED)
    label = next(
        _node_label(child)
        for child in tree.root.children
        if "mod.py" in _node_label(child).plain
    )
    assert _name_style(label) == theme.active().yellow


def test_explorer_untracked_orange_unmerged_bold_red(tmp_path: Path) -> None:
    """UNTRACKED takes orange; UNMERGED takes bold red."""
    (tmp_path / "new.txt").write_text("", encoding="utf-8")

    tree = _make_tree(tmp_path, lambda p: GitFileKind.UNTRACKED)
    label = _node_label(tree.root.children[0])
    assert label.plain.endswith("new.txt")
    assert _name_style(label) == theme.active().orange

    tree = _make_tree(tmp_path, lambda p: GitFileKind.UNMERGED)
    label = _node_label(tree.root.children[0])
    style = str(_name_style(label))
    assert "bold" in style
    assert theme.active().red in style


def test_explorer_dir_row_aggregates_child_status(tmp_path: Path) -> None:
    """A directory row carries the aggregated child kind (red + strike)."""
    (tmp_path / "sub").mkdir()
    t = theme.active()
    tree = _make_tree(tmp_path, lambda p: GitFileKind.DELETED)
    label = _node_label(tree.root.children[0])
    assert label.plain.endswith("sub")
    style = str(_name_style(label))
    assert "strike" in style
    assert t.red in style


def test_explorer_status_of_none_keeps_original_styles(tmp_path: Path) -> None:
    """A ``None`` callback reproduces the bare construction span by span."""
    (tmp_path / "a.py").write_text("", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    with_none = _make_tree(tmp_path, None)
    bare = _make_tree(tmp_path, None, with_status=False)
    assert _label_shapes(with_none) == _label_shapes(bare)


def _modified(_: Path) -> GitFileKind | None:
    """A named status callback (typed, unlike an inline lambda)."""
    return GitFileKind.MODIFIED


def test_explorer_refresh_git_colors_relabels_in_place(tmp_path: Path) -> None:
    """refresh_git_colors keeps the node objects and updates only labels."""
    (tmp_path / "mod.py").write_text("", encoding="utf-8")
    tree = _make_tree(tmp_path, None)
    children = list(tree.root.children)
    label = _node_label(children[0])
    assert label.spans[1].style == theme.active().fg

    tree.status_of = _modified
    tree.refresh_git_colors()
    assert list(tree.root.children) == children
    assert _node_label(children[0]).spans[1].style == theme.active().yellow


def test_explorer_theme_switch_updates_git_colors(tmp_path: Path) -> None:
    """A theme switch re-labels git-colored rows with the new palette."""
    (tmp_path / "mod.py").write_text("", encoding="utf-8")
    tree = _make_tree(tmp_path, lambda p: GitFileKind.MODIFIED)
    try:
        theme.set_theme("latte")
        tree.refresh_tree()
        label = next(
            _node_label(child)
            for child in tree.root.children
            if "mod.py" in _node_label(child).plain
        )
        assert _name_style(label) == THEMES["latte"].yellow
    finally:
        theme.set_theme("mocha")
