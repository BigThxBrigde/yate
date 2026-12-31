# yaterc Configuration Guide

**English** · [中文](yaterc.zh.md)

yate uses a Python-syntax configuration file called **yaterc** (like vim's
`vimrc` / neovim's `init.vim`): options are ordinary module-level variables,
and the file may contain arbitrary Python code.

A minimal config:

```python
keymap = "vim"
theme = "latte"
tab_width = 2
use_spaces = False
```

Use the bundled [yaterc.example](../yaterc.example) as a starting point (copy
it to `~/.yate/yaterc` or a project-local `yaterc`).

## Configuration file locations and load order

At startup yate loads configuration in the following order; **files loaded
later override same-named options from earlier files** (matching vim's
`~/.vimrc` → `./.vimrc` rule):

| Order | Source | Path | Notes |
|---|---|---|---|
| 1 | User level | `~/.yate/yaterc` | global personal config; skipped if missing |
| 2 | Project level | a file named `yaterc` searched **upwards** from the current directory (or the directory of the file opened at startup) | the nearest one wins; suitable for committing with the project; **loads only when the directory that owns it is trusted** (yate prints a `yaterc: skipped untrusted ...` note at startup otherwise -- run `:trust` in that workspace to load it) |
| 3 | Command line | `yate -u <file>` | **replaces** the two sources above; only that file is loaded |

Special case: `yate -u NONE` skips configuration loading entirely (vim
semantics).

Loading details (implementation in [yate/config.py](../config.py)):

- Multiple files execute in order inside **the same namespace**, so project
  config can see (and override) variables already set by user config.
- Only the options listed in the table below are recognized; **unrecognized
  variables are silently ignored**, though you can freely define helper
  variables/functions for later use.
- File read failures, syntax errors and runtime exceptions **never crash the
  editor**: the offending file is skipped, the problem is shown in the startup
  message bar with a `yaterc: ...` prefix, and the remaining files continue
  loading.

### One-command setup and cleanup

Instead of creating directories and copying templates by hand, two commands
perform the work and exit:

- `yate --setup-defaults`: creates `~/.yate/`, installs the bundled
  `yaterc.example` as `~/.yate/yaterc` (skipped if it already exists;
  `--force` replaces it and backs the old one up as `yaterc.yate-bak`,
  keeping the earliest backup), and places the official theme/extension
  examples under `~/.yate/themes/` and `~/.yate/extensions/` with the
  `.example` suffix (rename to `.py` before the scans will load them).
- `yate --cleanup-defaults`: removes `yaterc`, `themes/` and `extensions/`,
  asking for confirmation on a terminal (`--force` for non-interactive use);
  `data/` crash diagnostics are kept unless `--include-data` is given; files
  yate did not create are left untouched; once empty, the `~/.yate` directory
  itself is removed.

## Option reference

| Option | Type | Default | Valid values | Description |
|---|---|---|---|---|
| `keymap` | `str` | `"vsc"` | `"vsc"` / `"vim"` | Key map. Invalid values fall back to the default and report an error. |
| `key_protocol` | `str` | `"auto"` | `"auto"` / `"legacy"` | Windows keyboard input channel, read once at startup. `auto` uses the chord-aware driver so ctrl+digit / ctrl+` / ctrl+shift+letter arrive complete; `legacy` restores the stock Windows driver. Ignored on non-Windows platforms. Invalid values fall back to the default and report an error. |
| `theme` | `str` | `"mocha"` | built-in or custom theme name | Color scheme; see below. |
| `tab_width` | `int` | `4` | integer `1`–`16` | Spaces inserted per Tab, Tab display width, and the **indent unit** (auto-indent, indent kept on Enter, indent/outdent all compute with it); non-integers such as `True`/`False` are rejected. |
| `use_spaces` | `bool` | `True` | `True` / `False` | `True` uses spaces for Tab and indenting; `False` inserts a real tab character. |
| `extensions` | `str` or `list[str]` | none | existing file/directory paths | Extra extension script paths, see [below](#extension-paths-extensions); **accumulates** across rc files rather than overwriting. |
| `disabled_extensions` | `str` or `list[str]` | none | non-empty extension-name strings | Disable bundled default extensions by stem (e.g. `["python_lsp"]`), see [below](#extension-paths-extensions); accumulates and de-duplicates across rc files. |
| `theme_dirs` | `str` or `list[str]` | none | existing file/directory paths | Custom theme directories (or a single `*.py` theme file), see [below](#custom-theme-directories-theme_dirs); **accumulates** across rc files. |
| `shell` | `str` | platform default | non-empty string | Shell launched in the integrated terminal (open with `` Ctrl+` ``); arguments allowed (e.g. `"pwsh -NoLogo"`). Windows default: `pwsh`→Windows PowerShell→`cmd.exe`; POSIX: `$SHELL`→`bash`→`/bin/sh`. |
| `terminal_height` | `int` | `12` | integer `3`–`40` (bools/floats/strings rejected) | Integrated terminal panel height in rows. |
| `show_hidden` | `bool` | `False` | `True` / `False` | Whether the file explorer shows dotfiles by default; `False` keeps them hidden until you toggle them. Non-boolean values are rejected. |
| `support_mouse` | `bool` | `True` | `True` / `False` | Master switch for mouse interaction. `False` ignores every mouse event (text area, tab bar, explorer, terminal, scrollbars, separator drag); keyboard input is unaffected. Non-boolean values are rejected. |
| `which_key` | `bool` | `True` | `True` / `False` | Master switch for the which-key panel. `False` suppresses every panel push (the pending-chord grid, the `ctrl+w` chord grid and the F9-pinned sheet); the F9 toggle becomes a no-op. Non-boolean values are rejected. |
| `which_key_auto` | `bool` | `True` | `True` / `False` | Auto-trigger switch only: controls the automatic popups for the pending-chord grid and the `ctrl+w` chord grid. `False` disables the auto popup, but the `<f9>` pinned sheet stays usable. `which_key=False` takes priority and hides everything; non-boolean values are rejected. |
| `wrap` | `bool` | `False` | `True` / `False` (`on`/`off`, `1`/`0`, `yes`/`no` accepted via `:set`) | Soft-wrap display switch: long lines fold at the viewport width using display cells (tabs expanded, wide chars kept whole); continuation rows show a blank line-number slot; diagnostics are shown per logical row. Display-only -- buffer text, undo history and file bytes are never modified; horizontal scrolling applies only when wrap is off. Toggle in-session with `:set wrap=on|off` or `Alt+Z`. Non-boolean values are rejected. |
| `git_enable` | `bool` | `True` | `True` / `False` | Master switch for the passive git integration: branch name and clean/dirty dot in the status bar, change marks in the gutter and git-status colors in the file tree. Outside a git repository the polling degrades silently, so non-git users see nothing. Non-boolean values are rejected. |
| `git_poll_interval` | `int` | `3` | integer `1`–`300` (bools/floats/strings rejected) | Seconds between git status polls; the upper bound caps the subprocess spawn rate. Read at startup — restart to apply after a change. |
| `file_watch` | `bool` | `True` | `True` / `False` (`on`/`off`, `1`/`0`, `yes`/`no` accepted via `:set`) | Master switch for the external file-change watcher: opened files are polled for on-disk changes every `file_watch_interval` seconds. An unedited buffer auto-reloads (cursor and read-only state preserved); a buffer with unsaved edits gets a one-shot conflict notice — `:reload` discards the local edits, keeping them is the no-action path; chunked (large-file) documents are only prompted (`:fullload` or reopen); a file deleted on disk is reported once. yate's own `:w` / `:saveas` never produce a false notice. Non-boolean values are rejected. |
| `file_watch_interval` | `int` | `2` | integer `1`–`300` (bools/floats/strings rejected) | Seconds between file-change polls; the bound matches `git_poll_interval`. Read at startup — restart to apply after a change. |
| `session_persist` | `bool` | `True` | `True` / `False` | Master switch for session persistence: it controls the exit-time automatic save (and, with `session_restore`, the startup restore). `False` turns saving off; explicit `:mksession` / `:loadsession` keep working either way. Non-boolean values are rejected. |
| `session_restore` | `bool` | `False` | `True` / `False` | Restore the last session automatically on a plain startup (no path arguments). Default off: a plain launch opens the pristine welcome page; `:loadsession` and directory/file arguments are unaffected. Non-boolean values are rejected. |
| `mru_size` | `int` | `100` | integer `0`–`500` (bools/floats/strings rejected) | Capacity of the most-recently-used file list; `0` disables recent-file tracking and the Ctrl+P recent-files group. |
| `language_servers` | `list[dict]` | none | see [below](#declarative-language-servers-language_servers) | Declaratively register LSP language servers; they activate automatically when matching files open -- no extension needed. |
| `screen_saver` | `dict` | see [below](#idle-screensaver-screen_saver) | dict with `enable` / `interval` / `switch` / `dist_*_bound` / `characters` keys | Idle screensaver settings; see [below](#idle-screensaver-screen_saver). |
| `file_preview` | `dict` | see [below](#file-preview-file_preview) | dict with `enable` / `position` / `size` / `max_lines` / `max_size` keys | Ctrl+P quick-open preview pane settings; see [below](#file-preview-file_preview). |
| `large_file` | `dict` | see [below](#large-files-large_file) | dict with a `threshold` key | Chunked (progressive) loading of very large files; see [below](#large-files-large_file). |
| `yate_trace` | `bool` | `False` | `True` / `False` | Runtime trace log switch (off by default); writes to `~/.yate/data/logs/`, see [below](#runtime-trace-log-yate_trace). |
| `yate_trace_level` | `str` | `"DEBUG"` | `DEBUG` / `INFO` / `WARNING` / `ERROR` / `CRITICAL` (case-insensitive) | Trace verbosity; Python `logging`'s built-in levels. |

Invalid values never abort loading: the option keeps its default and an error
appears in the startup message bar.

Option scope:

- `keymap` / `theme` apply at startup; `theme` is process-global state (like
  vim's colorscheme).
- `tab_width` / `use_spaces` propagate to **every new and opened buffer**
  (see `make_buffer` / `apply_buffer_options` in
  [yate/session.py](../session.py)) and also define the indent unit (see "Input
  assist" in section 3.5 of the manual).
- `shell` is read when a terminal shell is launched (restart the shell after
  `:set shell=…`); `terminal_height` also supports immediate in-session changes
  via `:set terminal_height=<n>`.
- `yate_trace` / `yate_trace_level` are read **at startup** (fixed for the
  process lifetime); use the environment variables below for a one-off run.
- `which_key` is read by `WhichKeyFlows` per `refresh()` (and per
  `toggle()`); a `:set which_key=off|on` flips the panel visibility
  immediately.
- `which_key_auto` is likewise read by `WhichKeyFlows.refresh()` on every
  refresh (it does not enter `toggle()`); `:set which_key_auto=off|on`
  takes effect immediately. `which_key=False` outranks it: when the master
  switch is off, no panel is ever shown regardless of `which_key_auto`.
- `file_watch` is evaluated per poll tick; `:set file_watch=off|on` stops/rearms
  the timer immediately (see the in-session list below); `file_watch_interval`
  is read at startup.

### Interaction with `.editorconfig`

`tab_width` / `use_spaces` are the global fallback: a matching `.editorconfig`
section overrides them per file.  `fileencoding` and `fileformat` are applied
per document; for existing files the probed encoding and EOL outrank
`.editorconfig`, while new buffers use `.editorconfig` `charset` /
`end_of_line` before the built-in defaults.  Save policies
(`trim_trailing_whitespace`, `insert_final_newline`) and `max_line_length`
also come from `.editorconfig` per file.  See
[EditorConfig Support](editorconfig.en.md).

## Runtime trace log (`yate_trace`)

yate writes **no log at all** by default. Turn the switch on when something
needs debugging: records are appended to
`~/.yate/data/logs/yate-YYYYMMDD-HHMMSS-<pid>.log` — next to the
`~/.yate/data/crash-*.err` reports, which cover "died badly" while these cover
"alive but misbehaving".

```python
yate_trace = True              # enable the runtime trace log
yate_trace_level = "DEBUG"     # DEBUG | INFO | WARNING | ERROR | CRITICAL
```

The levels are Python's standard :mod:`logging` built-ins (case-insensitive):

| Level | Value | What it records |
|---|---|---|
| `DEBUG` | 10 | Extension loading, config resolution, LSP traffic details |
| `INFO` | 20 | Open/close/save of documents, language server start/stop |
| `WARNING` | 30 | Recoverable failures (save failed, server failed to start) |
| `ERROR` | 40 | Errors (including uncaught exceptions, mirroring the crash report) |
| `CRITICAL` | 50 | Critical failures |

For a single session use the environment variables instead — they **override
yaterc**, so no config file has to be touched:

```powershell
$env:YATE_TRACE = "1"; $env:YATE_TRACE_LEVEL = "INFO"; yate
```

```bash
YATE_TRACE=1 YATE_TRACE_LEVEL=INFO yate
```

`YATE_TRACE` accepts `1` / `true` / `yes` / `on` (on) and `0` / `false` / `no` /
`off` (off, which also beats `yate_trace = True` from yaterc); when unset the
yaterc option decides, and with neither set tracing stays off.

An unwritable logs directory prints one warning to stderr and the editor still
starts. `yate --cleanup-defaults --include-data` removes `data/logs` too.

## Built-in themes

Eight built-in themes (four [Catppuccin](https://catppuccin.com/) flavors
plus One and Gruvbox):

| Name | Theme | Mode |
|---|---|---|
| `mocha` | Catppuccin Mocha | dark (default) |
| `macchiato` | Catppuccin Macchiato | dark |
| `frappe` | Catppuccin Frappé | dark |
| `latte` | Catppuccin Latte | light |
| `onedark` | One Dark | dark |
| `onelight` | One Light | light |
| `gruvbox-dark` | Gruvbox Dark | dark |
| `gruvbox-light` | Gruvbox Light | light |

Official Dracula and Ayu theme templates also ship with the package; copy
one to a `*.py` theme file to activate it — see the
[theme guide](themes.en.md).

## Custom themes

A `register_theme()` function is injected into the yaterc namespace to
register custom `Theme` instances. The easiest approach is
`dataclasses.replace` to copy a built-in theme and override a few colors:

```python
from dataclasses import replace
from yate.editor_components.theme import THEMES, register_theme

register_theme(replace(
    THEMES["mocha"],
    name="my-mocha",        # must be unique, referenced by the theme option
    label="My Mocha",
    accent="#89b4fa",      # primary: status bar bg, active tab, selection
    accent2="#cba6f7",     # secondary: mauve/purple
))

theme = "my-mocha"
```

The `Theme` fields (defined in
[yate/editor_components/theme/themes.py](../editor_components/theme/themes.py)) grouped by purpose:

- **Backgrounds**: `bg` (editor), `panel` (tab bar/sidebar/status bar),
  `surface` (current line/inputs), `gutter_bg` (line-number gutter),
  `border` (separators)
- **Overlays**: `selection_bg` (selection), `match_bg` / `match_active_bg`
  (search match / current match), `on_accent` (text drawn on accent blocks)
- **Foregrounds**: `fg`, `fg_dim` (comments/de-emphasis), `fg_muted`,
  `fg_bright` (emphasis)
- **Accents**: `accent`, `accent2`, `green`, `yellow`, `red`, `orange`
- **Mode chips**: `mode_normal_bg`, `mode_insert_bg`, `mode_visual_bg`,
  `mode_command_bg`
- **Syntax palette**: `syn_keyword`, `syn_string`, `syn_number`,
  `syn_comment`, `syn_function`, `syn_type`, `syn_constant`, `syn_builtin`,
  `syn_decorator`, `syn_operator`, `syn_property`

Note: reusing a built-in theme's `name` overrides that built-in theme.

## Custom theme directories (theme_dirs)

A few color tweaks can go straight into yaterc via `register_theme()` (see the
section above); for a maintainable library of reusable themes, point
`theme_dirs` at directories. Every `*.py` theme file inside loads at startup
(underscore-prefixed files are skipped), and a single `*.py` file is accepted
too:

```python
theme_dirs = "~/.yate/themes"          # one directory, a string is enough
theme_dirs = [
    "~/.yate/themes",                  # ~ is expanded
    "./team-themes",                   # relative: relative to this yaterc's directory
    "./extras/solarized.py",           # a single theme file
]
theme = "my-mocha"                     # pick a theme registered by those files
```

Theme files are ordinary Python with `Theme` and `register_theme()` already in
scope; regular imports work as well. Example file
(`~/.yate/themes/my_mocha.py`):

```python
from dataclasses import replace
from yate.editor_components.theme import THEMES

register_theme(replace(THEMES["mocha"], name="my-mocha", accent="#89b4fa"))
```

Path rules and loading behavior:

- `~` expands to the home directory; **relative paths resolve against the
  directory of the yaterc declaring them**.
- `theme_dirs` from user-level and project-level yaterc **accumulates**; a
  repeated path de-duplicates.
- Missing paths and type errors are reported as config errors in the startup
  message bar; one broken theme file does not affect the others.
- The same file executes exactly once even if hit by multiple sources
  (deduplicated by resolved absolute path).

Beyond rc declarations, `./themes/` and `~/.yate/themes/` are scanned
automatically, and the command-line `--theme-dir <dir or file>` (repeatable)
adds more; `~` is expanded (also under PowerShell/cmd). Same-name load
precedence (later wins): built-in themes < default directories < yaterc
`theme_dirs` (user rc first, project rc after) < command-line `--theme-dir`.
Once registered, switch with `:theme <name>` or select at startup with
`--theme <name>` (overrides yaterc's `theme`).

## Extension paths (extensions)

The `extensions` option declares custom extension scripts to load (the
extension API is documented in
[yate/services/extensions/\_\_init\_\_.py](../services/extensions/__init__.py)). An extension is a
`.py` file exposing a `setup(api)` function that registers actions, key
bindings and `:` commands through `api`:

```python
def setup(api):
    @api.command("hello", "greet from an extension")
    def hello(args):
        api.message("hello from my extension!")
```

`extensions` accepts one path string or a list of paths; each entry may be:

- **A directory**: every `*.py` inside is loaded (underscore-prefixed files
  skipped);
- **A `.py` file**: just that file.

```python
extensions = "~/.yate/myext.py"          # single file
extensions = [
    "~/.yate/extensions",                # directory: every .py inside
    "./tools/yate_exts",                 # relative: relative to this yaterc's directory
    "/opt/yate/extra.py",                # absolute
]
```

Path rules and loading behavior:

- `~` expands to the home directory; **relative paths resolve against the
  directory of the yaterc declaring them** (so relative paths in a project
  yaterc keep working when the project moves).
- `extensions` from user-level and project-level yaterc **accumulates**
  (unlike the scalar "later wins" semantics); a path repeated across files
  loads only once.
- Missing paths and type errors (non-string/non-list) surface as config errors
  in the startup message bar without affecting other options.
- The same script loads exactly once even if hit by an rc path, a default
  directory and a command-line argument at the same time (deduplicated by
  resolved absolute path), preventing duplicate command/binding registration.

Beyond rc declarations, yate first auto-loads the **bundled extensions** in
`yate/extensions/` (currently `python_lsp`, from any
working directory), then scans the default directories `./extensions/`
(only in workspaces trusted via `:trust` -- see extensions.md) and
`~/.yate/extensions/`; command-line `--ext <file>` / `--ext-dir <dir>` adds
more. To skip a bundled default, list its stem (file name without `.py`) in
`disabled_extensions`:

```python
disabled_extensions = ["python_lsp"]
```

The option accepts a string or a list of strings (whitespace trimmed),
accumulates and de-duplicates across rc files; it only affects bundled
extensions -- user/project/command-line scripts always load. Invalid values
are reported as config errors in the startup message bar. The full load order
and extension API are documented in
[extensions.en.md](extensions.en.md).

## Declarative language servers (language_servers)

`language_servers` declares LSP servers as a plain data list, no extension
required. Once configured, a server **auto-activates** when a file with a
matching extension opens (lazy start on first match, one process per
server × project root). The fields match the extension API
`api.lsp.register_server(...)`:

```python
language_servers = [
    {
        "name": "rust-analyzer",                  # required: status bar name
        "command": "rust-analyzer",               # required: executable (non-empty)
        "args": [],                                # optional: CLI args, default []
        "filetypes": ["rs"],                      # required: extensions without the leading dot (".rs" accepted)
        "language_ids": {"rs": "rust"},           # optional: filetype -> LSP languageId
        "root_markers": ["Cargo.toml", ".git"],   # optional: built-in markers used if absent
        "env": {"RUST_LOG": "info"},              # optional: extra environment variables
        "initialization_options": None,           # optional: initializeOptions
        "settings": None,                         # optional: server settings
    },
    {
        "name": "typescript",
        "command": "typescript-language-server",
        "args": ["--stdio"],
        "filetypes": ["ts", "tsx", "js", "jsx"],
        "language_ids": {"ts": "typescript", "tsx": "typescriptreact",
                         "js": "javascript", "jsx": "javascriptreact"},
        "root_markers": ["package.json", "tsconfig.json", ".git"],
    },
]
```

Validation and loading semantics:

- `name` / `command` / `filetypes` are required; `command` must be a non-empty
  string and `filetypes` a non-empty list of strings (the same applies to
  `args` / `root_markers`, etc.). List fields also accept tuples; leading/trailing
  whitespace around `name` / `command` is trimmed; leading dots on extensions
  are stripped (`".rs"` → `"rs"`, while values like `"."` / `".."` error);
  `language_ids` / `env` must be string-to-string maps; unknown extra keys are
  ignored. Invalid entries are skipped and reported in the startup message bar;
  the remaining entries in the same list still take effect.
- As with scalar options, a later yaterc **replaces the whole list** (no merge).
- The option registers **after** extensions load: same-named entries replace
  extension registrations (including the built-in Python server), so
  `"name": "python"` can customize the Python server command.
- Configuration alone spawns nothing; unnamed buffers and non-matching files
  are unaffected.

> For install commands and full recipes for mainstream languages, see
> [lsp.en.md](lsp.en.md) ([中文](lsp.zh.md)).

## Idle screensaver (`screen_saver`)

yate ships a full-terminal idle screensaver: pixel characters parade across
the screen while you are away. `Alt+Shift+S` toggles it any time; with the
defaults it also starts by itself after 120 seconds without keyboard or mouse
input, and any key or mouse movement dismisses it.

```python
screen_saver = {
    "enable": True,        # master switch (False also disables Alt+Shift+S)
    "interval": 120,       # idle seconds before it starts (0 = manual only)
    "switch": 0,           # min seconds between spawns (0 = 1/8-1/3 rule)
    "dist_lower_bound": 0.125,  # optional journey window (float or "p/q");
    "dist_upper_bound": "1/3",  # when BOTH are set, `switch` is ignored
    "characters": [],      # name whitelist; [] = the whole roster
}
```

| Key | Type | Default | Meaning |
|---|---|---|---|
| `enable` | `bool` | `True` | Master switch; `False` disables both the idle trigger and the `Alt+Shift+S` toggle. |
| `interval` | `int` `0`–`3600` | `120` | Idle seconds before an automatic start; `0` keeps it manual-only. |
| `switch` | `int` `0`–`3600` | `0` | Minimum seconds between two spawns; `0` spawns the next character as soon as the newest one is 1/8–1/3 (random) through its walk. Ignored when both `dist_*_bound` keys are set. |
| `dist_lower_bound` / `dist_upper_bound` | `float` or `"p/q"` in `(0, 1)` | unset | Explicit random spawn window as a fraction of the journey (e.g. `0.25` or `"1/8"`); accepts mixed forms. Both keys must be set with `lower < upper`; then `switch` is ignored entirely. |
| `characters` | `list[str]` | `[]` | Whitelist of roster names; empty means all. Unknown names are reported at startup; a whitelist with no valid entry at all refuses to start the screensaver instead of falling back to all. |

On screen the sprites form a small parade: each walker crosses the *current*
terminal width and leaves through the right edge; when the newest walker is
1/8–1/3 (random) through its journey a successor spawns -- always a character
that is not currently walking. The successor's row band must either be free
or lie far enough behind every walker overlapping it: the gap between that
walker's tail and the spawn column has to exceed `dist_upper_bound` of the
journey (built-in 1/3 when no explicit window is set). Because every sprite
walks at the same speed, spacing set at spawn time holds forever, so sprites
never overlap. When no row satisfies the rule, no successor spawns until
walkers exit and free bands up.
Raise `switch` to slow the parade down, or pin the spawn window explicitly
with `dist_lower_bound` / `dist_upper_bound` (floats or `"1/8"`-style
fraction strings), which replaces the timing rule altogether. Missing
keys keep their defaults; a wrong-typed key is reported and that key
alone falls back to its default; a later valid declaration replaces the
previous one whole. To browse the roster (27 original, homage-style
approximations of classic arcade / FC-era characters, plus the Digital
Circus crew) and the exact name list, run `python -m tools.pack rosters`,
which writes a labeled `roster.svg`.

## File preview (`file_preview`)

`Ctrl+P` quick open (section 3.8 of the manual) can show a read-only preview
of the file under the cursor next to the search results: the preview follows
the highlighted entry and is syntax-highlighted automatically by file type
(tree-sitter with a regex fallback), colored by the theme's `syn_*` syntax
palette -- see [Custom themes](#custom-themes). Binary files and files over
the size cap degrade to a short notice instead of content. With
`enable = False` the palette behaves exactly as before.

```python
file_preview = {
    "enable": True,        # master switch for the preview pane
    "position": "right",   # pane side of the results list ("left" too)
    "size": 60,            # pane width as percent of palette width (10-80)
    "max_lines": 2000,     # lines read/tokenized for one preview
    "max_size": 1048576,   # byte cap; bigger files are not previewed
}
```

| Key | Type | Default | Meaning |
|---|---|---|---|
| `enable` | `bool` | `True` | Master switch; `False` turns the preview pane off and `Ctrl+P` stays exactly as before. |
| `position` | `str` | `"right"` | Which side of the results list the preview pane sits on: `"right"` or `"left"`. |
| `size` | `int` `10`–`80` | `60` | Preview pane width as a percentage of the palette width. |
| `max_lines` | `int` `1`–`100000` | `2000` | Lines read and highlighted per preview; beyond this the content is truncated with a notice. |
| `max_size` | `int` `1024`–`16777216` | `1048576` | File size cap in bytes (1 MiB); larger files are not read at all -- the pane shows a notice instead. |

Missing keys keep their defaults; a wrong-typed key is reported and that key
alone falls back to its default; a later valid declaration replaces the
previous one whole.

## Large files (`large_file`)

Files above the `threshold` size open as **chunked documents**: only the
first chunk is read to paint the first screen, and the rest loads on
demand as you scroll or jump (a background scan builds the line index, so
line numbers and the scrollbar stay exact).  Chunked documents are
read-only: typing, `:w` and `:saveas` are refused so the placeholder
buffer never reaches the writer.  Run `:fullload` to promote the active
document to a fully loaded, editable buffer -- the whole file is read
into memory, which is the explicit trade of editing power for memory.
Files that cannot be chunk-aligned (CR-only line endings) fall back to a
full load automatically.  The encoding is probed from the file head only,
so a file whose later part decodes differently (a mostly-ASCII log with a
few legacy-encoded lines, say) may show replacement characters later on;
promote it with `:fullload` for a whole-file decode.  The hex view shares the same chunk-loading
layer and no longer has a size cap: the old 100 MB one-shot limit is
gone, so any binary can be opened (saves write only the edited bytes
back in place).

```python
large_file = {
    "threshold": 8388608,  # bytes; 0 disables chunked loading
}
```

| Key | Type | Default | Meaning |
|---|---|---|---|
| `threshold` | `int`, `0` or `1048576`–`1073741824` | `8388608` | Files bigger than this (8 MiB) open chunked. `0` disables chunked loading entirely; any other accepted value must lie between 1 MiB and 1 GiB. Read at startup (not a `:set` option). |

Missing keys keep their defaults; a wrong-typed or out-of-range value is
reported and the default is kept; a later valid declaration replaces the
previous one whole.

## Command-line interaction

- `yate -u <file>`: load only the specified configuration file.
- `yate -u NONE`: load no configuration at all.
- `yate --keymap vim`: an explicit command-line keymap **takes precedence over
  yaterc** (`--keymap normal` is a compatibility alias for `vsc`); without
  `--keymap`, the yaterc value is used.

## In-session temporary changes

The following `:` commands affect only the current session and are never
written back to yaterc:

- `:set keymap=vsc|vim`, `:vim`, `:vsc` (`:normal` is an alias for `:vsc`)
- `:theme <name>` / `:colorscheme <name>` (no argument lists available themes)
- `:set shell=<command>` (applies the next time a terminal shell starts),
  `:set terminal_height=<3-40>` (resizes the terminal panel immediately)
- `:set file_watch=on|off` (stops/re-arms the watcher timer immediately),
  `:set file_watch_interval=<1-300>` (applies next launch)
- `:reload` — re-read the active file from disk (discards local edits;
  the watcher names this command in its conflict notice)

For a permanent change, write the option into yaterc.
