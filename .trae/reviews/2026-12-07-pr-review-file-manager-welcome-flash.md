# PR Review: `feature/fix-file-manager-welcome-flash` (Gitee IL1416)

Overall: APPROVE

Pre-review of branch `feature/fix-file-manager-welcome-flash` (HEAD `03632f3e`,
base `67ec1b13` = merge-base with `master`). AI pre-review only; the merge
decision stays with the human reviewer.

## Scope

- 4 files, +655 / -0: `.trae/documents/file-manager-welcome-flash-plan.md`
  (+454), `.trae/reviews/2026-12-07-file-manager-welcome-flash.md` (+116),
  `tests/test_app_file_manager.py` (+78), `yate/app.py` (+7).
- Docs (plan + code-review record) are process artifacts: no runtime behavior;
  reviewed for consistency only. Behavioral diff is `app.py` +7 and its 4 new
  test cases (3 functions, one parametrized into two).
- Branch state: local HEAD `03632f3e` equals
  `origin/feature/fix-file-manager-welcome-flash` — already pushed, tracking
  configured, no unpushed commits. Not yet merged into `master`.

## Findings

### [MINOR] `tests/test_app_file_manager.py:358` — construct-time assertion pins the implementation location

Problem: `assert app.editor.session.welcome_visible is False` runs before
`run_test()` and locks the fix to `__init__` (plan option A). An equally
correct `on_mount`-time assignment (plan option E) would be reported as a
regression, while the behavioral probe at `:361` already covers the
user-visible contract (first frame has no welcome page).

Fix: either keep the assertion but document it as an intentional invariant
of the chosen option A, or drop it and rely on `:361` plus the post-push
assertion at `:368`.

### [MINOR] `.trae/documents/file-manager-welcome-flash-plan.md:121` — acceptance wording stricter than the implementation

Problem: the plan says "the first visible frame is the fullscreen file
manager", but `:131` forbids changing `call_after_refresh` timing, so the
actual first frame is a blank base screen (welcome inactive) and the
fullscreen screen arrives one refresh later. The user-reported welcome
flicker is fixed; the literal wording is internally inconsistent.

Fix: reword to "no welcome page on the first frame (blank base screen);
fullscreen file manager follows after `call_after_refresh`". Treat a truly
immediate fullscreen first frame as a separate issue that would change the
deferred-handoff timing shared with `--diff` / `--hex`.

No [BLOCKER] or [MAJOR] findings.

## Six-dimension review

1. **Functionality & correctness** — The defect is correctly removed at its
   root: `--file-manager` seeds an empty buffer with `welcome_visible=True`,
   and the base screen painted welcome before `call_after_refresh` pushed the
   fullscreen screen. Clearing the flag in `YateApp.__init__` (`app.py:176-177`)
   happens before any mount/compose/refresh, so the first frame cannot render
   welcome. Reviewed both CLI forms: bare (`nargs="?"`, `const="."`) and
   `PATH` are mutually exclusive with positional PATH / `--diff` / `--hex`
   (`cli.py:249-256, 298-314`), so both feed `target=None` and the same empty
   seed. `--file-manager <non-dir>` keeps its error path and, per plan §10
   risk 2, deliberately also suppresses welcome — accepted scope choice.
2. **Security** — No user input reaches new parsing, path construction, or
   process execution. `file_manager_dir` is only checked as a boolean here;
   the existing `is_dir()` guard in `open_fullscreen` remains the boundary.
   No secrets, shell=True, pickle, eval, or SQL concerns.
3. **Performance** — One boolean assignment at construction. Zero added
   work per frame; no new loop, I/O, or allocation on hot paths.
4. **Maintainability** — Public API signature unchanged. Comments are
   English, line width ≤100, no new `Any` / `TYPE_CHECKING` / protocol.
   `ProbeApp` attributes default to immutable `None` and are set per instance
   in `on_mount`, so no cross-test state leaks. Minor notes above.
5. **Architecture boundaries (R1–R15)** — No new imports or dependency edges.
   L4 writes an existing public `bool` on the concrete L1 `EditorSession`
   object already held as `self.editor.session` — compliant with R8 and the
   downward direction. No changes to `session.py`, `view.py`, `editor.py`,
   `cli.py`, flows, widget ids, themes, or architecture guards. The extension
   facade exposes no welcome-write surface; post-construction CLI steps
   (`load_extensions`, `register_configured_servers`, `diagnostics.print_report`)
   cannot flip the flag back (`welcome_visible=True` exists only at
   `session.py:290` and `document_flows.py:366`).
6. **Hard gates** — All measured, exit codes 0:
   - `pyright yate/ tests/ tools/ pack/`: 0 errors / 0 warnings.
   - `pytest tests/ -q -n auto`: all pass (10 skipped), exit 0.
   - `pytest tests/test_architecture.py -q`: 49 passed (from closure run).
   - `pytest tests/ --cov=yate --cov-branch -n 1`: 4296 passed, 10 skipped,
     92.85% ≥ 75%, exit 0. The `-n auto` coverage run hit a known
     safe-delete cleanup artifact (tests completed 100%, exit 1 from the hook
     deleting 11 `.coverage.*` files); serial re-run is authoritative.
   - `python -m tools.smoke_test run --jobs 4`: 129/129 scenarios,
     1579/1579 checks, exit 0 (from closure run).
   - `pytest tests/test_app_file_manager.py -q -n 1` and `-n auto`: 18 passed
     each (14 existing + 4 new), no timing flake.

## Strengths

- Minimal fix (two executable lines) with a strong "before mount/render"
  guarantee; `call_after_refresh` timing and the `--diff` / `--hex` handoff
  are untouched.
- Probe reproduces the issue's own observation point and covers both startup
  forms plus normal startup and `:welcome` / `:enew` semantics.
- Before/after pilot evidence recorded: first-frame `welcome_active` moves
  from `True` to `False` for both `--file-manager` forms while plain startup
  stays `True`.
- Full gates green; architecture guard count unchanged at 49; commit messages
  follow `type(scope): subject` in English.
