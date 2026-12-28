All checks done. Report follows.

---

**Scope**: `feature/feat-editorconfig` vs merge-base `c4ec53c9` — 29 files, +3464/−51. New L0 leaf [editorconfig.py](../../yate/editorconfig.py) (INI/glob parser), save policies in [document.py](../../yate/editor_core/document.py), application in [session.py](../../yate/session.py), diagnostics provenance in [diagnostics.py](../../yate/diagnostics.py), reference-column guide in [view.py](../../yate/editor_components/view.py), 5 new test files (+1078 lines), bilingual docs, arch-rule registration. Docs/CHANGELOG/plan files reviewed as docs only.

**Hard gates (real runs, worktree venv)**:
- `pyright yate/ tests/ tools/ pack/` → **0 errors, 0 warnings** (exit 0)
- `pytest tests/ -q -n auto` → **exit 0, all green** (1 pre-existing skip)

```
Overall: REQUEST_CHANGES — 1 major (edge-case crash in glob parser), rest minor
```

---

## Findings

**[MAJOR] yate/editorconfig.py:235-265 — POSIX `[...]]` class idiom crashes with uncaught `re.PatternError`**
Problem: The class-body scan ends at the *first* `]`. For a pattern like `[]]` or `[]-]` (the POSIX/editorconfig-spec idiom for a literal `]` inside a class — spec-valid input from a user's `.editorconfig`), the body is empty and the emitted regex is `[]`, which `re.compile` rejects with `PatternError: unterminated character set`. `glob_match` does not catch it, so the exception propagates through `resolve_editorconfig_values` → `EditorSession.open` / `save`-adjacent resolution and crashes the open path for any file under such a config. Verified live:

```
'[]]'  ']' -> CRASH: PatternError unterminated character set at position 1
'[]-]' ']' -> CRASH: PatternError unterminated character set at position 1
```

Fix: treat a `]` in first position (right after `[` or `[!`) as a literal member instead of the terminator:

```python
negated = j < length and expanded[j] == "!"
if negated:
    j += 1
end = -1
while j < length:
    if expanded[j] == "\\" and j + 1 < length:
        j += 2
        continue
    if expanded[j] == "]":
        end = j
        break
    j += 1
# POSIX idiom: a "]" in first class position is a literal member, not the
# terminator (e.g. "[]]" matches a single "]"). Re-scan from one past it.
if end == j_first:  # where j_first is the scan start index
    end = -1
    j += 1
    while j < length:
        ... (repeat the scan, or restructure into a helper)
```

Cleanest form: extract the scan into a loop that, when `end == scan_start` and `body` would be empty, consumes that `]` into `chars` and continues. Add regression cases `[]]` / `[]-]` to `test_glob_match_char_classes_and_negation`.

---

**[MINOR] yate/editorconfig.py:125 — `root` recognized inside a section body**
Problem: `if name == "root": root = ...` fires even when `current` is a live section, so `[*.py]` + `root = true` flips the file-level root flag instead of being ignored as an invalid-in-section property (spec: `root` is only valid in the preamble). A section property named `root` silently changes chain-walking behavior.
Fix: `if name == "root" and current is None:` — a `root` inside a section then falls through to be ignored (or appended as a section property, but ignoring is closer to spec).

**[MINOR] yate/editorconfig.py:122-124 — `[!]` compiles to `[^/]` and matches everything**
Problem: `[!]` (negation with empty class) emits `[^/]`, matching any single character. Spec-wise the class is malformed; matching-all is surprising but non-crashing. Only worth a guard if you care; otherwise leave documented.
Fix: optionally treat empty class body as non-matching (emit a never-match regex like `(?!)`).

**[MINOR] yate/editor_components/view.py:587,751 — reference column measures cells, not characters**
Problem: `max_line_length` is a *character* count (EditorConfig semantics), but the guide is placed at cell index `guide_col` where tabs expand to multiple cells and CJK/wide glyphs occupy 2 cells. Lines containing tabs or wide glyphs visibly cross the guide before reaching `max_line_length` characters. The `offsets` char→cell table already available in `render_line` could give the exact cell of char `max_line_length` if exactness matters.
Fix (if desired): `guide_cell = offsets[min(guide_col, len(...)-1)]` style mapping via the existing prefix table; or document the cell-based approximation in the bilingual guide.

---

## Noise skipped
- `.trae/documents/editorconfig-*` plan docs, `CHANGELOG.md` / `CHANGELOG.zh.md` (regenerated bilingual unreleased entries), `yate/docs/*`, `yate/resources/manual.*.md` — documentation, reviewed as docs only.

## Architecture check
Clean. `editorconfig.py` is registered as an L0 UI-free leaf in `_LAYER_RANKS` / `UI_FREE_FILES` with new guard `test_editorconfig_parser_is_l0_ui_free` (#65), and the rule text (§一 L0 list + mermaid) mentions it, satisfying guards #62/#64. Dependency directions are all downward: L1 [session.py](../../yate/session.py) and L3 [diagnostics.py](../../yate/diagnostics.py) → L0 parser; L4 [cli.py](../../yate/cli.py) keeps the `DiagnosticsInput` snapshot-injection pattern (R3, no reverse import); L2 components consume only the concrete `Document` collaborator. No `Protocol`, no `TYPE_CHECKING`, no new `Any`, no banned names, save-policy wiring respects the chunked read-only guard.

## Strengths
- The parser is genuinely pure (immutable dataclasses, bounded brace expansion `_MAX_BRACE_EXPANSIONS`, LRU-bounded caches with mtime+size invalidation) — textbook L0 leaf.
- Save policies apply to written bytes only, leaving the buffer and edit baseline untouched — `modified()` stays edit-counter exact, no false-dirty regression.
- Careful edge handling elsewhere: UTF-8 BOM strip on config read, root-deletion restoring upper sections, mixed-EOL replay fallback when policies change line count, Windows casefold semantics with an explicit override.
- Test suite is thorough (24 parser tests + application + display including resize polling), and the new arch guard is properly registered in both rule text and the guard table.

The merge decision stays with you; the single MAJOR is a narrow but real crash on spec-valid config input, cheap to fix before merge.
