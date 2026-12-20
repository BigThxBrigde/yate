# arch-audit(IL3XKW) closure R2 AI pre-review - FINAL (2026-12-18)

Verdict: REQUEST_CHANGES (1 blocker: pyright full gate red at HEAD 9889b7a6).

## Gates (personally executed)
- pyright yate/ tests/ tools/ pack/ -> exit 1: tests/test_macro_wiring.py:102:29 reportPrivateUsage. Targeted re-run confirms. BLOCKER.
- pytest tests/ -q -n auto -> exit 0 (full green; coverage run: 4491 passed, 10 skipped)
- pytest tests/test_architecture.py -q -> 56 passed, exit 0
- coverage --cov=yate --cov-branch -n auto -> TOTAL 92.86% >= 75 (pyproject fail_under), exit 0
- smoke --jobs 4 spot check 12 injection-surface scenarios -> 145/145 checks, 12/12, exit 0

## Findings
[BLOCKER] tests/test_macro_wiring.py:102 - n-1 fix regression: __all__ shrink made compose._build_macro_flows
  private; assertion still does attribute access -> reportPrivateUsage. Fix commit's pyright acceptance covered
  only 3 files, missing the 4th file it edited. Minimal fix: replace leg with
  assert "macro-flows" in [s.name for s in compose.ASSEMBLY_STEPS]  (or getattr form).
[MINOR/nit] yate/editor_compose.py:9-12 - module docstring still claims factories are listed in __all__.

## Round-1 comparison
M-1 fixed (ledger 3b past-tense snapshot, 1275 restored, SIZE_EXEMPT single source, match_rule only in errata)
m-1 fixed (6 carriers -> follow-up wave; ledger 3/9 split; 12/12 mirror guard)
m-2 fixed (lazy imports; issubclass narrowing safe)
n-1 fixed-but-regressed (caused BLOCKER)
n-2 fixed (pinned-mirror note + guard #56 verified)
n-3 fixed (anchors correct)
todo fixed (requests._clamp_range exists at requests.py:218)
New: B-1 (pyright red), N-1 (stale docstring).

## Guards only-tightened: UPWARD_EDGES_FROZEN empty unchanged; ANY_REGISTRY 7 keys untouched;
BANNED_SUFFIX_WHITELIST {PaneHost} unchanged; UI_FROZEN 15->12 real decoupling; new guards:
repayment mirror / match_source / no-line-count-table / assembly-order / keyguard negative drill.

## Dropped during self-critique (with reasons)
- chooser id() GC risk (unreachable: strong refs while screen alive)
- Callable[..., None] looseness (heterogeneous factories; strict clean)
- test_editor_assembly file-level reportPrivateUsage=false (rule bans ignore comments, not scoped config)
- missing guard for zero module-level yate imports (invariant not load-bearing; round-1 did not ask)
- :set warning text merge (intended, registered in plan risk 6, tests pin it)

Merge path: one-line assertion rewrite + docstring sync -> re-run full pyright -> APPROVE-eligible.
