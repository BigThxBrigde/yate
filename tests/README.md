# tests/

Tests are grouped **by the yate package they exercise**, so "which tests do I
run for this package" is answered by the directory name:

- `app/` — L3/L4 surface: editor, session, tables, CLI, diagnostics
- `architecture/` — architecture guard suite (`_support.py` + per-rule files)
- `core/` — L0 leaves: editor_core, sprites, config, paths, editorconfig
- `flows/` — `yate/flows/*` operation flows
- `keys/` — keymaps, keyproto and shared key-binding invariants
- `lsp/` — UI-agnostic `yate/editor_lsp/*`
- `services/` — services, extensions and the Lua runtime
- `syntax/` — `yate/editor_syntax/*`
- `term/` — `yate/editor_term/*`
- `tools/` — `tools/*` maintenance tooling
- `widgets/` — `yate/editor_components/*` Textual widgets

File names still describe the **behaviour** under test, not necessarily one
module: one test file may cover several small modules (for example,
`app/test_action_table.py` covers `actions.py` and `commands.py`). The
directory is the package-level map; the file name is the behaviour map.

## Indirect coverage map (spot checks)

This is a **spot-check map, not an exhaustive registry**: tests are organised
by behaviour domain, so most modules have no same-named test file. No module
counts are given here on purpose -- the authoritative inventory of `yate/`
source files is guarded by `test_source_files_within_size_threshold` in
`architecture/test_limits.py` and the module-level constants defined in
`architecture/_support.py`, so any count taken from those sources is current
by construction. Listed below are the root modules whose indirect coverage is
worth documenting explicitly, and the test files (relative to `tests/`) that
cover them:

| Root module          | Covered by |
|----------------------|------------|
| `dist_meta.py`       | `app/test_diagnostics.py` |
| `document_flows.py`  | `app/test_action_table.py`, `widgets/test_app_textual.py`, `core/test_config.py` |
| `window_flows.py`    | `widgets/test_app_textual.py` |
| `extension_flows.py` | `widgets/test_app_textual.py`, `app/test_cli.py`, `app/test_diagnostics.py` |
| `overlay_flows.py`   | `app/test_action_table.py`, `widgets/test_app_textual.py`, `widgets/test_changelog_view.py`, `keys/test_vim_keymap.py` |
| `prompt_flows.py`    | `app/test_action_table.py`, `widgets/test_app_textual.py`, `keys/test_vim_keymap.py` |
| `lsp_sync.py`        | `widgets/test_explorer.py` |

(`services/test_extensions.py` covers the extension machinery under
`yate/services/extensions/` -- the facade plus the `loader` submodule, R14 --
not `extension_flows.py`. `architecture/` references several of these modules
but enforces layer boundaries; it is a guard suite, not behaviour coverage.)

## Conventions

- Naming / isolation conventions live in the `tests/conftest.py` docstring;
  the autouse `isolated_home` fixture redirects `Path.home()` (and
  `USERPROFILE` / `HOME`) to a per-test temp dir so no test touches the real
  user `~/.yate`.
- Architecture guards: `architecture/`, backed by
  `docs/architecture/boundaries.md` §六.
- Dependency-group drift guard (dev vs ts, review item A6):
  `tests/tools/test_dependency_groups.py`.
