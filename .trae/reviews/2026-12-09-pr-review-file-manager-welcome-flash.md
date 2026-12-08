# PR Review: `feature/fix-file-manager-welcome-flash` full-branch (Gitee IL1416)

Overall: APPROVE

Pre-review of the full branch diff against `master` (merge-base `67ec1b13`,
16 commits, HEAD `7c674c58`). AI pre-review only; the merge decision stays
with the human reviewer.

## Scope

- 7 files, +1210 / -9. Behavioral surface: `yate/app.py` (+27/-9 across two
  fixes) and `tests/test_app_file_manager.py` (+106). The five `.trae/`
  documents (two plans, three review records) are process artifacts —
  no runtime behavior, checked for consistency only.
- Two incremental fixes on one defect chain:
  1. `f4c6550b` — construct-time `welcome_visible = False` removes the
     welcome-page frame.
  2. `097e8b84` — `on_mount` direct push (no `call_after_refresh`) removes
     the blank-base-screen frame; the first visible frame is the fullscreen
     file manager.
- Branch state: 16 commits local, 5 pushed (remote at `03632f3e`), 10
  unpushed (`0f6c988d..7c674c58`), not merged into `master`.

## Findings

No new `[BLOCKER]` / `[MAJOR]` / `[MINOR]` findings on this pass.

Previously reported minors are all closed on this branch and are not
re-raised (skill Step 5 noise discipline): the two from the 12-07 pre-review
(acceptance wording, construct-time assertion coupling) and the three from
the 12-08 internal review (stale constructor comment, docstring closing
line, plan backfill placeholders) — fixed in `3ff6637c`, `70e9a5e4`,
`149d6eae`, `41596887`, `cbf0f739`.

## Six-dimension review

1. **Functionality & correctness** — Both fixes verified at their root:
   - Welcome frame: `welcome_visible` has exactly three writers
     (`session.py:290` init, `document_flows.py:360/366` `:enew`/`:welcome`)
     and one reader (`view.py:764`); clearing it at construction is before
     any mount/render.
   - First frame: Textual 8.2.8 runs the whole startup sequence (Compose →
     Mount → ready) inside `batch_update()` (`textual/app.py:3429`, Mount at
     3438) which suspends repaints; `push_screen` appends synchronously
     (2954); the first paint loop starts only after the batch (3460-3461) —
     so a screen pushed in `on_mount` is the stack top at the first paint.
     The direct push sits after `await self.editor.on_mount()` and
     `bind_file_manager_exit`, keeping the `_mounted()` guard true (no
     silent no-push). Pop back to the base screen is style-covered by
     `3446-3447`.
   - Edge paths intact: non-directory / nonexistent `--file-manager` path
     pushes nothing and reports on the base screen (new probe case pins
     first frame `["Screen"]`); `--diff` / `--hex` mutually exclusive by CLI
     and their deferred handoffs untouched (line-level diff check); overlay
     entries (`alt+shift+f`, `:file-manager`) untouched.
2. **Security** — No new parsing, path construction, subprocess, pickle,
   eval, or SQL surface. `file_manager_dir` is boolean-checked here; the
   `is_dir()` / `exists()` validation stays in `open_fullscreen`. No
   secrets.
3. **Performance** — One boolean assignment at construction plus one direct
   call replacing an async message queue. Zero hot-path cost; no new loops,
   I/O, or allocations.
4. **Maintainability** — Comments ASCII (guard #34), docstring closing line
   fixed, probe assertions are behavioral (`first_frame_screens` /
   `first_frame_welcome`) with negative-drill proof of discriminative power
   (both fixes were reverted-then-restored in drills: red `exit 1` → green
   `exit 0`). Commit messages follow `type(scope): subject` in English.
5. **Architecture boundaries (R1–R15)** — Zero import changes; both call
   sites ride existing edges (`APP --> ED --> FLOWS`). L4 writes an existing
   public `bool` on the concrete L1 `EditorSession` (R8-compliant downward
   access). No `self.log`, no style writes, no new protocols, no
   `TYPE_CHECKING`/`Any`. Architecture guard suite unchanged at 49 and
   passing. `App.SCREENS` / `get_default_screen` / `MODES` alternatives were
   rejected in the plan (pop-empty-stack and semantics-split risks) — the
   adopted route needs no boundary exceptions.
6. **Hard gates** — All measured on this pass, exit codes 0:
   - `pyright yate/ tests/ tools/ pack/`: 0 errors / 0 warnings.
   - `pytest tests/ -q -n auto`: all pass (10 skipped).
   - `pytest tests/test_architecture.py -q`: 49 passed.
   - Coverage 92.85% (`--cov=yate --cov-branch -n 1`, measured on the final
     code state at `cbf0f739`+docs-only since; ≥75) and smoke
     129/129 scenarios, 1579/1579 checks — both from the 12-08 closure run
     on identical code bytes; no code commit after them.
   - Historical parallel-coverage `exit 1` events were the known
     safe-delete hook artifact (tests complete 100%; serial `-n 1` is
     authoritative), not test failures.

## Merge-readiness notes (non-blocking)

1. 10 commits unpushed; push and open the PR when ready — merge decision is
   the human reviewer's.
2. The full-branch diff carries ~1100 lines of process documentation (two
   plans, three review records) — consistent with the repo's plan-first
   discipline, merged together with the code as usual practice here.
3. Manual sanity check worth 10 seconds before merging: `python -m yate
   --file-manager` in a real terminal should show the file manager from the
   first frame (no blank flash, no welcome).

## Strengths

- The defect chain was resolved in two evidence-backed steps, each matching
  the reported symptom exactly (welcome flash → blank-frame flash), instead
  of one speculative change.
- Timing decisions are grounded in Textual source line numbers
  (`batch_update`, synchronous `push_screen`, `stylesheet.apply` fallback),
  not folklore; the rejected alternatives (`SCREENS` registry,
  `get_default_screen`, `MODES`, `delay_update`) are documented with reasons.
- Probe tests encode the user-visible contract (first frame = fullscreen
  file manager; error path keeps base screen) and were proven discriminative
  by negative drills on both fixes.
- Full gates green with the architecture guard count untouched; all prior
  review minors closed on-branch.
