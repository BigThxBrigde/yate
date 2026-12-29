"""UI-free L0 EditorConfig parser: INI subset, root chain, globs and pure data.

This module only reads ``.editorconfig`` files and produces immutable data.
It never touches buffers, documents or widgets; callers in higher layers
decide how to apply the resolved values.  Directory reads are cached by
``(st_mtime_ns, st_size)`` and can be invalidated with :func:`clear_cache`.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from yate.logs import tracing

log = tracing.get_logger(__name__)

#: Valid domain of ``indent_size`` and ``tab_width`` (inclusive).
_INDENT_DOMAIN: tuple[int, int] = (1, 16)

#: Upper bound on brace-expansion branches; overflow means no match.
_MAX_BRACE_EXPANSIONS: int = 256

#: Upper bound on brace-expansion recursion depth; overflow means no match.
_MAX_BRACE_DEPTH: int = 32

#: Upper bound on cached configuration directories (LRU eviction).
MAX_CACHED_DIRS: int = 256

#: Directory cache: ``(st_mtime_ns, st_size, parsed)`` keyed by directory.
_CACHE: dict[Path, tuple[int, int, ParsedEditorConfig]] = {}

#: Accepted ``charset`` values mapped to the codec names used by yate.
_CHARSETS: dict[str, str] = {
    "utf-8": "utf-8",
    "utf-8-bom": "utf-8-sig",
    "utf-16le": "utf-16-le",
    "utf-16be": "utf-16-be",
}

#: Accepted ``end_of_line`` values mapped to their line separator.
_EOLS: dict[str, str] = {"lf": "\n", "crlf": "\r\n"}


@dataclass(frozen=True)
class EditorConfigSection:
    """One ``[pattern]`` section of an ``.editorconfig`` file.

    Keys in *properties* are lowercased; values keep their original case.
    """

    pattern: str
    properties: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class ParsedEditorConfig:
    """Result of parsing a single ``.editorconfig`` file."""

    path: Path
    root: bool
    sections: tuple[EditorConfigSection, ...]


@dataclass(frozen=True)
class ResolvedEditorConfig:
    """Sections collected along the root chain for one target file.

    *sections* is in application order (farthest to nearest), *files* is in
    read order (nearest to farthest), and *properties* holds the merged raw
    values for diagnostics.
    """

    sections: tuple[tuple[Path, EditorConfigSection], ...]
    files: tuple[Path, ...]
    properties: dict[str, str]


@dataclass(frozen=True)
class EditorConfigValues:
    """Mapped, domain-checked EditorConfig values for one file.

    ``None`` means "not declared" so higher layers can fall back to their
    own defaults; *sources* lists the root-chain files that were read.
    """

    use_spaces: bool | None = None
    tab_width: int | None = None
    eol: str | None = None
    encoding: str | None = None
    trim_trailing_whitespace: bool | None = None
    insert_final_newline: bool | None = None
    max_line_length: int | None = None
    sources: tuple[Path, ...] = ()


def parse_editorconfig(text: str) -> ParsedEditorConfig:
    """Parse the EditorConfig INI subset and return immutable sections.

    Blank lines and ``#`` / ``;`` comments are skipped.  Section names and
    property keys are lowercased, while values are stripped but otherwise
    preserved verbatim.  Malformed lines and preamble properties are ignored.
    The returned ``path`` is empty; :func:`_load_config` fills it in.
    """
    root = False
    sections: list[tuple[str, list[tuple[str, str]]]] = []
    current: list[tuple[str, str]] | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("[") and line.endswith("]"):
            pattern = line[1:line.rindex("]")].strip().lower()
            if not pattern:
                continue
            current = []
            sections.append((pattern, current))
            continue
        key, sep, value = line.partition("=")
        name = key.strip().lower()
        if sep != "=" or not name:
            continue
        stripped = value.strip()
        if name == "root":
            # ``root`` is a preamble-only flag; ignore it inside sections.
            if current is None:
                root = stripped.casefold() == "true"
            continue
        if current is not None:
            current.append((name, stripped))
    frozen = tuple(
        EditorConfigSection(pattern, tuple(props)) for pattern, props in sections
    )
    return ParsedEditorConfig(Path(""), root, frozen)


def _split_top_level_commas(body: str) -> list[str]:
    """Split brace body on commas outside nested braces and escapes."""
    parts: list[str] = []
    start = 0
    depth = 0
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(body[start:i])
            start = i + 1
        i += 1
    parts.append(body[start:])
    return parts


def _expand_alternatives(
    prefix: str,
    alternatives: Sequence[str],
    suffix: str,
    depth: int,
) -> list[str]:
    """Expand each brace alternative joined with *prefix* and *suffix*."""
    out: list[str] = []
    for alternative in alternatives:
        expanded = _expand_braces(prefix + alternative + suffix, depth + 1)
        if not expanded:
            return []
        out.extend(expanded)
        if len(out) > _MAX_BRACE_EXPANSIONS:
            return []
    return out


def _expand_braces(pattern: str, depth: int = 0) -> list[str]:
    """Expand brace alternatives, supporting nesting and escaped braces.

    An overflow beyond ``_MAX_BRACE_EXPANSIONS`` or ``_MAX_BRACE_DEPTH``, or
    an unbalanced brace, returns an empty list (no match), keeping matching
    bounded against pathological patterns.
    """
    if depth >= _MAX_BRACE_DEPTH:
        return []
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "\\" and i + 1 < len(pattern):
            i += 2
            continue
        if ch != "{":
            i += 1
            continue
        balance = 1
        j = i + 1
        while j < len(pattern) and balance > 0:
            current = pattern[j]
            if current == "\\" and j + 1 < len(pattern):
                j += 2
                continue
            if current == "{":
                balance += 1
            elif current == "}":
                balance -= 1
            if balance > 0:
                j += 1
        if balance != 0:
            return []
        return _expand_alternatives(
            pattern[:i],
            _split_top_level_commas(pattern[i + 1:j]),
            pattern[j + 1:],
            depth,
        )
    return [pattern]


@lru_cache(maxsize=512)
def _glob_to_regex(expanded: str) -> re.Pattern[str]:
    """Compile one brace-free EditorConfig glob into an anchored regex."""
    parts: list[str] = ["^"]
    i = 0
    length = len(expanded)
    while i < length:
        ch = expanded[i]
        if ch == "*":
            if i + 1 < length and expanded[i + 1] == "*":
                if i + 2 < length and expanded[i + 2] == "/":
                    parts.append("(?:.*/)?")
                    i += 3
                else:
                    parts.append(".*")
                    i += 2
            else:
                parts.append("[^/]*")
                i += 1
        elif ch == "?":
            parts.append("[^/]")
            i += 1
        elif ch == "[":
            j = i + 1
            negated = j < length and expanded[j] == "!"
            if negated:
                j += 1
            scan_start = j
            end = -1
            while j < length:
                if expanded[j] == "\\" and j + 1 < length:
                    j += 2
                    continue
                if expanded[j] == "]":
                    # A "]" in first class position is a literal member
                    # (POSIX idiom, e.g. "[]]" or "[!]]"), not the end.
                    if j == scan_start:
                        j += 1
                        continue
                    end = j
                    break
                j += 1
            if end < 0:
                parts.append(r"\[")
                i += 1
                continue
            body = expanded[i + (2 if negated else 1):end]
            chars: list[str] = []
            for pos, current in enumerate(body):
                if current == "\\" and pos + 1 < len(body):
                    chars.append(re.escape(body[pos + 1]))
                elif current in ("]", "\\", "[", "&") or (current == "^" and pos == 0):
                    chars.append("\\" + current)
                elif current == "-" and not (
                    0 < pos < len(body) - 1
                    and body[pos - 1] not in ("\\", "-")
                    and body[pos + 1] not in ("\\", "-")
                ):
                    # Escape literal dashes so "--" cannot look like a future
                    # regex set-difference operator to Python's re compiler.
                    chars.append("\\-")
                else:
                    chars.append(current)
            prefix = "^" if negated else ""
            excluded = "/" if negated else ""
            parts.append(f"[{prefix}{''.join(chars)}{excluded}]")
            i = end + 1
        elif ch == "\\" and i + 1 < length:
            parts.append(re.escape(expanded[i + 1]))
            i += 2
        else:
            parts.append(re.escape(ch))
            i += 1
    parts.append("$")
    regex = "".join(parts)
    try:
        return re.compile(regex)
    except re.error as exc:
        # A malformed user glob (e.g. "[z-a]") must never crash file open.
        log.warning("editorconfig: invalid glob %s: %s", expanded, exc)
        return re.compile("(?!)")


def glob_match(
    pattern: str,
    rel_path: str,
    *,
    case_sensitive: bool | None = None,
) -> bool:
    """Match a POSIX relative path against an EditorConfig glob pattern.

    When *case_sensitive* is ``None``, Windows uses casefold-insensitive
    matching and other platforms use case-sensitive matching.
    """
    sensitive = os.name != "nt" if case_sensitive is None else case_sensitive
    candidate = rel_path if sensitive else rel_path.casefold()
    for expanded in _expand_braces(pattern):
        target = expanded if sensitive else expanded.casefold()
        if _glob_to_regex(target).fullmatch(candidate) is not None:
            return True
    return False


def section_matches(
    pattern: str,
    rel_path: str,
    *,
    case_sensitive: bool | None = None,
) -> bool:
    """Match a section pattern against a path relative to its config file.

    A leading ``/`` anchors the pattern to the config directory; a pattern
    without ``/`` matches only the basename of *rel_path*; otherwise the
    pattern matches the full relative POSIX path.
    """
    anchored = pattern.startswith("/")
    normalized = pattern[1:] if anchored else pattern
    target = rel_path if anchored or "/" in normalized else rel_path.rsplit("/", 1)[-1]
    return glob_match(normalized, target, case_sensitive=case_sensitive)


def _load_config(directory: Path) -> ParsedEditorConfig | None:
    """Read and cache ``directory / '.editorconfig'`` if present."""
    path = directory / ".editorconfig"
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        log.warning("editorconfig: cannot read %s: %s", path, exc)
        return None
    cached = _CACHE.get(directory)
    if cached is not None and cached[:2] == (stat.st_mtime_ns, stat.st_size):
        _CACHE.pop(directory, None)
        _CACHE[directory] = cached
        return cached[2]
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        log.warning("editorconfig: cannot read %s: %s", path, exc)
        return None
    parsed = parse_editorconfig(text)
    result = ParsedEditorConfig(path, parsed.root, parsed.sections)
    # Same default-pop discipline as the LRU touch above: a concurrent
    # worker thread (open_async runs on the thread pool) may evict or clear
    # the entry between the check and the pop.
    if directory in _CACHE:
        _CACHE.pop(directory, None)
    elif len(_CACHE) >= MAX_CACHED_DIRS:
        oldest = next(iter(_CACHE), None)
        if oldest is not None:
            _CACHE.pop(oldest, None)
    _CACHE[directory] = (stat.st_mtime_ns, stat.st_size, result)
    return result


def clear_cache() -> None:
    """Clear the directory parse cache and the compiled-glob cache."""
    _CACHE.clear()
    _glob_to_regex.cache_clear()


def cache_size() -> int:
    """Return the number of directories currently held in the parse cache."""
    return len(_CACHE)


def resolve_editorconfig(
    path: Path,
    *,
    case_sensitive: bool | None = None,
) -> ResolvedEditorConfig:
    """Collect matching sections from ``path.parent`` up to the root config.

    Walking stops after the first ``root = true`` file or at the filesystem
    root.  Returned sections are ordered farthest to nearest so later
    sections override earlier ones.
    """
    target = path.resolve()
    files: list[Path] = []
    directory = target.parent
    while True:
        parsed = _load_config(directory)
        if parsed is not None:
            files.append(directory / ".editorconfig")
            if parsed.root:
                break
        parent = directory.parent
        if parent == directory:
            break
        directory = parent
    sections: list[tuple[Path, EditorConfigSection]] = []
    properties: dict[str, str] = {}
    for config in reversed(files):
        parsed = _load_config(config.parent)
        if parsed is None:
            continue
        rel = target.relative_to(config.parent).as_posix()
        for section in parsed.sections:
            if section_matches(section.pattern, rel, case_sensitive=case_sensitive):
                sections.append((config, section))
                properties.update(section.properties)
    return ResolvedEditorConfig(
        sections=tuple(sections),
        files=tuple(files),
        properties=properties,
    )


def _valid_indent(value: str) -> int | None:
    """Parse an ASCII decimal indent width inside ``_INDENT_DOMAIN``."""
    if not (value.isascii() and value.isdigit()):
        return None
    number = int(value)
    low, high = _INDENT_DOMAIN
    return number if low <= number <= high else None


def _bool_value(value: str) -> bool | None:
    """Parse an exact lowercase ``true`` / ``false`` policy value."""
    if value == "true":
        return True
    if value == "false":
        return False
    return None


def map_editorconfig_sections(resolved: ResolvedEditorConfig) -> EditorConfigValues:
    """Map resolved sections to yate values using the domain rules.

    Sections are processed farthest to nearest.  Within one section an
    explicit numeric ``tab_width`` wins over ``indent_size``; invalid values
    leave the current field untouched so an earlier section still applies.
    """
    use_spaces: bool | None = None
    tab_width: int | None = None
    eol: str | None = None
    encoding: str | None = None
    trim_trailing_whitespace: bool | None = None
    insert_final_newline: bool | None = None
    max_line_length: int | None = None
    for _, section in resolved.sections:
        props = dict(section.properties)
        style = props.get("indent_style")
        if style == "space":
            use_spaces = True
        elif style == "tab":
            use_spaces = False
        explicit_width = _valid_indent(props.get("tab_width", ""))
        indent_size = props.get("indent_size")
        if explicit_width is not None:
            tab_width = explicit_width
        elif indent_size == "tab":
            tab_width = _valid_indent(props.get("tab_width", "")) or 4
        elif indent_size is not None:
            indent_width = _valid_indent(indent_size)
            if indent_width is not None:
                tab_width = indent_width
        mapped_eol = _EOLS.get(props.get("end_of_line", ""))
        if mapped_eol is not None:
            eol = mapped_eol
        mapped_charset = _CHARSETS.get(props.get("charset", ""))
        if mapped_charset is not None:
            encoding = mapped_charset
        trim = _bool_value(props.get("trim_trailing_whitespace", ""))
        if trim is not None:
            trim_trailing_whitespace = trim
        newline = _bool_value(props.get("insert_final_newline", ""))
        if newline is not None:
            insert_final_newline = newline
        raw_max = props.get("max_line_length")
        if raw_max == "off":
            max_line_length = None
        elif raw_max is not None and raw_max.isascii() and raw_max.isdigit():
            number = int(raw_max)
            if number > 0:
                max_line_length = number
    return EditorConfigValues(
        use_spaces=use_spaces,
        tab_width=tab_width,
        eol=eol,
        encoding=encoding,
        trim_trailing_whitespace=trim_trailing_whitespace,
        insert_final_newline=insert_final_newline,
        max_line_length=max_line_length,
        sources=resolved.files,
    )


def resolve_editorconfig_values(path: Path) -> EditorConfigValues:
    """Resolve and map all EditorConfig values applying to *path*."""
    return map_editorconfig_sections(resolve_editorconfig(path))
