# yate git status visualization

**English** · [中文](git.zh.md)

yate integrates with git **passively**: it reads repository state and paints
the chrome, and it never writes anything -- no `add` / `commit` / `checkout`,
no buffer mutation, no automatic staging. Open a file inside a git work tree
and three surfaces light up: a status-bar branch chip, gutter change bars on
the edited file, and git-status colors in the file trees. Outside a
repository yate looks and behaves exactly as before.

---

## 1. Overview

| Surface | What it shows | Where |
|---|---|---|
| Status bar git segment | branch name + clean/dirty dot | always visible inside a repo |
| Gutter change bars | per-line added / modified / deleted marks | the active buffer's file |
| Tree coloring | file and directory rows colored by git status | file explorer and file manager |

Everything is read-only: the integration runs `git status --porcelain=v2`
and `git diff HEAD` in the background and renders the result. Turning the
feature off (or leaving the repository) restores the plain UI without a
restart.

---

## 2. Status bar git segment

The left side of the status bar shows the branch chip:

| Element | Meaning |
|---|---|
| branch glyph + branch name | the current branch, e.g. `` ` main` `` |
| trailing dot | green = clean work tree, yellow = dirty (any status entry) |

Special cases:

- Detached HEAD shows the literal label `(detached)` instead of a branch
  name.
- The whole segment disappears when there is nothing to show: outside a
  repository, while `git_enable` is off, or before the first successful
  poll. Non-git users see nothing at all.

---

## 3. Gutter change marks

Changed lines get a `┃` bar in the gutter mark cell:

| Mark | Color | Meaning |
|---|---|---|
| `┃` | green | added lines (in the working tree, absent from HEAD) |
| `┃` | yellow | modified lines |
| `┃` | orange | deletions -- marked on the row after the removed hunk |

The semantics are fixed:

- The diff base is HEAD, covering both staged and unstaged changes
  (`git diff HEAD --unified=0` -- the same scope the VS Code gutter uses).
- A pure-deletion hunk has no buffer row left to mark, so the bar goes on
  the adjacent row after the gap; a deletion at the end of the file clamps
  to the last row.
- **Diagnostics win the cell**: the gutter has exactly one mark cell, so an
  LSP diagnostic (`✖` / `▲`) always takes priority and the git bar yields.
  The rule is fixed and deliberately not configurable.
- Untracked files get no row marks (there is no HEAD baseline to diff
  against); their status shows in the tree coloring instead.

---

## 4. Resource tree coloring

Both trees -- the file explorer and the file manager -- color rows by git
status with the same mapping:

| Status | Style |
|---|---|
| added | green |
| modified, renamed | yellow |
| untracked | orange |
| unmerged (conflict) | bold red |
| deleted | red with strike -- aggregated onto the parent directory row |

- Deleted files are absent from directory listings, so their state surfaces
  on the parent directory row.
- A directory row aggregates its children by taking the heaviest status:
  unmerged > deleted > modified > renamed > added > untracked.
- Drive rows (Windows file manager) and paths outside the repository are
  never colored.
- Colors use the active theme's tokens (`green` / `yellow` / `orange` /
  `red`), so the mapping survives theme switches (see the
  [theme guide](themes.en.md)).

---

## 5. Refresh

- The status is polled every `git_poll_interval` seconds (default `3`,
  valid range `1`–`300`); the option is read at startup, so a change needs
  a restart to apply.
- Saving a document or switching tabs refreshes instantly -- no waiting for
  the next tick.
- Only one refresh runs at a time: a poll that lands while another is still
  in flight is skipped instead of stacking.
- Each poll spawns one bounded `git` subprocess (5 s timeout); a hung or
  missing git degrades instead of blocking the editor.
- Outside a repository every poll fails silently -- zero overhead, zero
  noise.

---

## 6. Options

| Option | Type | Default | Valid values |
|---|---|---|---|
| `git_enable` | `bool` | `True` | `True` / `False` |
| `git_poll_interval` | `int` | `3` | integer `1`–`300` (bools/floats/strings rejected) |

- `git_enable` -- master switch for the passive git integration: status-bar
  branch name and clean/dirty dot, gutter change marks, git-status colors
  in the file tree. Outside a git repository the polling degrades silently,
  so non-git users see nothing. Non-boolean values are rejected.
- `git_poll_interval` -- seconds between git status polls; the upper bound
  caps the subprocess spawn rate. Read at startup — restart to apply after
  a change.

Both options are set in yaterc; see the
[yaterc reference](yaterc.en.md) for the full option table and the
[theme guide](themes.en.md) for recoloring the tokens above.

---

## 7. Limitations and fallbacks

- **git missing** -- every poll degrades to "no state"; the editor runs
  fine.
- **Not a repository** -- the same silent degradation; nothing is displayed.
- **Submodules, worktrees, bare repositories and very large repositories**
  -- status is shown as git reports it for the top-level work tree;
  exactness in these layouts is not guaranteed (degradation over wrongness).
- **Unknown `git status` record types** (a future porcelain revision) are
  skipped instead of crashing the parser.
- For a full, authoritative status (tracking info, stash list, ahead /
  behind counts) run `:!git status` in the integrated terminal -- see
  section 14 of the [manual](../resources/manual.en.md)
  ([中文](../resources/manual.zh.md)).

---

## 8. Roadmap

Deeper git tooling -- a `:git` command overlay, an embedded lazygit
terminal and line blame -- are future topics; the current integration is
intentionally visualization only.
