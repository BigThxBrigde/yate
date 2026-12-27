# EditorConfig Support

**English** · [中文](editorconfig.zh.md)

## Overview

yate reads project `.editorconfig` files as a second, per-file layer of
configuration on top of `yaterc` and built-in defaults. The parser lives in
[yate/editorconfig.py](../editorconfig.py): an L0 UI-free, stdlib-only pure
data module that resolves `.editorconfig` files into immutable values without
touching buffers, documents or widgets. Higher layers decide how to apply
those values.

## Root chain and precedence

For a target file, yate walks upward from the file's directory, reading
`.editorconfig` at each level and stopping at the first file with
`root = true` (or at the filesystem root). Matching sections from multiple
files are applied from farthest to nearest, and within one file a later
section overrides an earlier one. Section names and property keys are
case-insensitive; values are case-sensitive (except `root`, where `true` is
recognized case-insensitively). See the repository's own
[repo .editorconfig](../../.editorconfig) for an example.

## Supported properties

Values are matched case-sensitively; invalid values are ignored and fall
through to the next priority level. Unknown properties (including `ij_*`
editor extensions) are silently ignored.

| Property | Meaning and accepted values |
|---|---|
| `indent_style` | `space` → use spaces; `tab` → use tabs; other values ignored. |
| `indent_size` | Integer `1`–`16` → indentation width; `tab` → the same section's `tab_width` (default `4` if absent or invalid); other values ignored. |
| `tab_width` | Integer `1`–`16` → tab display width; other values ignored. When both `indent_size` and `tab_width` are valid numbers in the same section, the explicit `tab_width` wins and `indent_size` does not overwrite it. |
| `end_of_line` | `lf` → LF; `crlf` → CRLF; `cr` and other values ignored. |
| `charset` | `utf-8` → UTF-8, `utf-8-bom` → UTF-8 with BOM, `utf-16le` → UTF-16 LE, `utf-16be` → UTF-16 BE; `latin1` and other values are ignored because they fall outside the `fileencoding` option domain. |
| `trim_trailing_whitespace` | `true` / `false` → strip trailing spaces and tabs on save; other values ignored; unset → `None`. |
| `insert_final_newline` | `true` / `false` → ensure / remove the final newline on save; other values ignored; unset → `None`. |
| `max_line_length` | Positive integer → reference column shown in the status bar as `Col <n>` and as a guide column in the view; `off` clears a value inherited from a farther section; other values ignored. Display-only: it never changes `wrap` or reflows text. |

Indent widths are validated against the `1`–`16` domain; invalid values are
ignored rather than clamped, letting the next priority level supply the value.

## Priority

The two chains (highest first) are:

```text
Indent / reference column width / save policies:
    .editorconfig matched section explicit values  >  yaterc global values / built-in defaults
Encoding / EOL:
    probed results of existing files  >  .editorconfig charset / end_of_line  >  yaterc built-in defaults / :set
```

`:set fileformat` and `:set fileencoding` still apply to the current document.
Unnamed buffers (for example `enew`) have no path, so no `.editorconfig`
values are applied to them.

## Save pipeline

On save, `Document.save` applies the following steps in order:

1. Strip trailing spaces and tabs from each line when
   `trim_trailing_whitespace` is `true`.
2. Ensure or remove the final newline when `insert_final_newline` is `true`
   or `false`; `None` leaves it untouched.
3. Convert line endings to `Document.eol`; when the buffer is unmodified and
   save policies did not change the line count, original per-line mixed-EOL
   endings are replayed instead.
4. Encode with `Document.encoding` and write the bytes.

Save policies only change the bytes written to disk: the buffer text and
dirty state are untouched. When no `.editorconfig` section matches, save
behavior is identical to earlier versions.

## Diagnostics

`yate --diag` prints the `[config]` section with an `editorconfig chain`
listing the `.editorconfig` files read and `option sources` labeling each
effective option as `yaterc`, `editorconfig` or `detected`.

## Glob syntax

Section patterns support `*`, `?`, `**`, `[abc]` / `[!abc]`, `{a,b}` (with
nested braces) and `\` escapes. A pattern without `/` matches only the file
basename; a pattern containing `/` is matched relative to the directory of
the `.editorconfig` file that declares it, and a leading `/` anchors that
path to the config directory. On Windows, matching is case-insensitive.

## Limitations

- IDE-specific extension properties are not supported.
- Numeric brace ranges such as `{1..3}` are not supported.
- Saving does not reindent the buffer.
- The `Col <n>` guide counts display cells from the visible row start (tabs
  and wide glyphs take multiple cells), not Unicode characters; it is a
  visual ruler only.
- `.editorconfig` is not re-parsed after `:saveas` or a file rename.
