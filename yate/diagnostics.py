"""One-shot environment/configuration diagnostics for ``yate --diag``.

All values are read from existing modules' real interfaces -- nothing is
re-detected here.  Every section is best-effort: a failure in one probe
prints a single ``<probe failed: ...>`` line and the report keeps going, so
a buggy environment never hides the rest of the picture.

Output is plain text with a fixed section order, suitable for redirection
to a file or pasting into an issue. When stdout is a terminal the report
is styled with ANSI colors; redirected output stays clean plain text.
"""

from __future__ import annotations

import os
import platform
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Callable

from yate import __version__
from yate.config import YateConfig
from yate.dist_meta import requirement_groups
from yate.editorconfig import resolve_editorconfig, resolve_editorconfig_values
from yate.editor_lsp.client import ServerConfig, ServerState
from yate.logs import tracing
from yate.services.extensions import LoadedExtension

log = tracing.get_logger(__name__)


# ------------------------------------------------------------- report input

@dataclass(frozen=True)
class DiagnosticsInput:
    """Frozen snapshot of everything the ``--diag`` report reads.

    The report never touches a live editor: the caller (L4, :mod:`yate.cli`)
    builds this snapshot right after extensions and LSP servers are loaded,
    and every section renders from these fields alone.  Field types are the
    concrete leaf types (:class:`YateConfig`, :class:`LoadedExtension`,
    :class:`ServerConfig`, :class:`ServerState`) instead of a narrow
    Protocol -- their owning modules are lower layers, so the imports are
    cycle-free and stay at module top level (R6: no deferred typing
    imports, no narrow Protocol, no ``Any``).
    """

    config: YateConfig
    ext_dirs: tuple[Path, ...]
    ext_files: tuple[Path, ...]
    loaded_extensions: tuple[LoadedExtension, ...]
    lsp_configs: tuple[ServerConfig, ...]
    lsp_states: Mapping[str, ServerState]
    editorconfig_sources: tuple[Path, ...] = ()
    option_sources: Mapping[str, str] = field(default_factory=dict[str, str])

#: Terminal environment variables worth surfacing.  Values are shown for the
# descriptive ones; opaque session ids are reported as ``<set>`` / ``<unset>``.
_TERMINAL_ENV: tuple[str, ...] = (
    "TERM",
    "COLORTERM",
    "TERM_PROGRAM",
    "TERM_PROGRAM_VERSION",
)
_OPAQUE_TERMINAL_ENV: tuple[str, ...] = ("WT_SESSION",)


# ------------------------------------------------------------------- color

# ANSI SGR codes; the report stays plain text whenever stdout is not a
# terminal (``format_report(color=False)``), so redirection / issue pasting
# never carries escape sequences.
_ANSI_RESET: str = "\x1b[0m"
_ANSI_BOLD: str = "\x1b[1m"
_ANSI_DIM: str = "\x1b[2m"
_ANSI_CYAN: str = "\x1b[36m"
_ANSI_BOLD_CYAN: str = "\x1b[1;36m"
_ANSI_GREEN: str = "\x1b[32m"
_ANSI_RED: str = "\x1b[31m"

#: ``  key: value`` / ``    key: value`` -- the unified key-value shape every
#: section uses (keys never start with a space or hyphen, so bullets and
#: list items are excluded).
_KV_LINE_RE: re.Pattern[str] = re.compile(r"^( +)([^ -].*?): (.+)$")
#: ``  label:`` -- a sub-header that introduces an indented list below it.
_LABEL_LINE_RE: re.Pattern[str] = re.compile(r"^( +)(\S.*):$")
#: Tooling extras kept out of the diagnostics inventory: their members are
#: development / build machinery, not runtime packages (user decision on
#: issue IKJJFI). Membership still comes from metadata -- only the display
#: of these extra groups is filtered.
_SKIPPED_EXTRAS: frozenset[str] = frozenset({"dev", "build"})

#: Shown before any section so users know the report identifies their machine.
_PRIVACY_NOTE: str = (
    "note: this report contains absolute paths, interpreter details and "
    "terminal environment values; review it before sharing."
)

_SECTION_TITLE_RE: re.Pattern[str] = re.compile(r"^\[[a-z]+\]$")


#: One diagnostics section: collect its lines on demand (at report time, not
#: import time -- several sections read the snapshot fields).
type SectionFn = Callable[[], list[str]]


# ------------------------------------------------------------------ report

def format_report(snapshot: DiagnosticsInput, *, color: bool = False) -> str:
    """Collect every diagnostic section and return the report text.

    With ``color=True`` the lines carry ANSI styling (section titles, keys,
    errors); callers pass ``sys.stdout.isatty()`` so redirected output
    stays clean plain text.

    The report is designed for pasting into an issue: its header warns the
    user to review machine-identifying details before sharing.
    """
    sections: list[tuple[str, SectionFn]] = [
        ("system", _section_system),
        ("terminal", _section_terminal),
        ("shell", _section_shell),
        ("paths", _section_paths),
        ("yaterc", lambda: _section_yaterc(snapshot)),
        ("config", lambda: _section_config(snapshot)),
        ("themes", _section_themes),
        ("syntax", _section_syntax),
        ("extensions", lambda: _section_extensions(snapshot)),
        ("lsp", lambda: _section_lsp(snapshot)),
        ("fonts", _section_fonts),
        ("packages", _section_packages),
    ]

    lines: list[str] = [
        f"yate {__version__} — diagnostics",
        "=" * 40,
        "",
        _PRIVACY_NOTE,
        "",
    ]
    for title, builder in sections:
        lines.append(f"[{title}]")
        try:
            body = builder()
        except Exception as exc:  # noqa: BLE001 - best-effort downgrade
            body = [f"  <probe failed: {type(exc).__name__}: {exc}>"]
        if body:
            lines.extend(body)
        else:
            lines.append("  (none)")
        lines.append("")
    text = "\n".join(lines).rstrip()
    if color:
        text = "\n".join(_colorize_line(line) for line in text.splitlines())
    return text + "\n"


def print_report(snapshot: DiagnosticsInput) -> None:
    """Print the report to stdout, colored when stdout is a terminal."""
    color = sys.stdout.isatty()
    if color:
        _enable_windows_ansi()
    print(format_report(snapshot, color=color))


def _enable_windows_ansi() -> None:
    """Enable ANSI escape processing on legacy Windows consoles (best effort).

    Windows Terminal / VS Code / iTerm render ANSI natively; plain conhost
    needs ``ENABLE_VIRTUAL_TERMINAL_PROCESSING`` turned on first.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes  # pylint: disable=import-outside-toplevel; Windows only

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)  # noqa: PLR2004
    except Exception:  # noqa: BLE001 - best-effort, never block the report
        log.debug("SetConsoleMode failed", exc_info=True)


def _colorize_line(line: str) -> str:
    """Wrap one plain report line in ANSI styling (rules in priority order)."""
    if line.startswith("=="):
        return f"{_ANSI_DIM}{line}{_ANSI_RESET}"
    if _SECTION_TITLE_RE.match(line):
        return f"{_ANSI_BOLD_CYAN}{line}{_ANSI_RESET}"
    if line.startswith("yate ") and line.endswith("diagnostics"):
        return f"{_ANSI_BOLD}{line}{_ANSI_RESET}"
    if "<probe failed:" in line or "[error]" in line:
        return f"{_ANSI_RED}{line}{_ANSI_RESET}"
    if "[ok]" in line:
        return f"{_ANSI_GREEN}{line}{_ANSI_RESET}"
    match = _KV_LINE_RE.match(line)
    if match:
        indent, key, value = match.groups()
        return f"{_ANSI_CYAN}{indent}{key}: {_ANSI_RESET}{value}"
    if _LABEL_LINE_RE.match(line):
        return f"{_ANSI_CYAN}{line}{_ANSI_RESET}"
    return line


# -------------------------------------------------------------- formatting

def _kv(key: str, value: object, *, width: int = 18) -> str:
    """``  key : value`` with the key padded to *width* characters."""
    return f"  {key.ljust(width)}: {value}"


# ----------------------------------------------------------------- system

def _section_system() -> list[str]:
    frozen = "yes" if getattr(sys, "frozen", False) else "no"
    return [
        _kv("platform", platform.platform()),
        _kv("machine", platform.machine()),
        _kv("python", f"{platform.python_version()} ({platform.python_implementation()})"),
        _kv("executable", sys.executable),
        _kv("prefix", sys.prefix),
        _kv("frozen", frozen),
    ]


# --------------------------------------------------------------- terminal

def _section_terminal() -> list[str]:
    from yate.services import fonts

    detected = fonts.detect_terminal()
    lines = [
        _kv("detected", detected),
        _kv("isatty", "yes (stdout)" if sys.stdout.isatty() else "no"),
    ]
    for name in _TERMINAL_ENV:
        value = os.environ.get(name)
        lines.append(_kv(name, value if value else "<unset>", width=20))
    for name in _OPAQUE_TERMINAL_ENV:
        value = os.environ.get(name)
        lines.append(_kv(name, "<set>" if value else "<unset>", width=20))
    return lines


# ------------------------------------------------------------------ shell

def _section_shell() -> list[str]:
    from yate.editor_term.shells import resolve_shell
    from yate.services.shell import shell_name

    integrated = resolve_shell()
    return [
        _kv("integrated", " ".join(integrated)),
        _kv(":! default", shell_name()),
    ]


# ------------------------------------------------------------------ paths

def _section_paths() -> list[str]:
    from yate.logs import crash, crash_data_dir
    from yate.paths import bundled_extensions_dir, package_root, yate_home

    user_dir = yate_home()
    crash_dir = crash_data_dir()
    current_crash = crash.current_crash_file()
    all_crashes = sorted(crash_dir.glob("crash-*.err")) if crash_dir.is_dir() else []
    # Exclude this process's own header-only placeholder: it is not a
    # previous crash report and gets deleted on clean shutdown.
    crash_files = [f for f in all_crashes if current_crash is None or f != current_crash]
    crash_note = (
        f"{len(crash_files)} .err file(s)"
        if crash_files else "(no crash reports)"
    )
    lines = [
        _kv("package root", package_root()),
        _kv("bundled extensions", bundled_extensions_dir()),
        _kv("user dir (~/.yate)", user_dir),
        _kv("crash data dir", f"{crash_dir} ({crash_note})"),
    ]
    if crash_files:
        recent = crash_files[-5:]
        lines.append("  recent crash reports:")
        for f in recent:
            lines.append(f"    - {f.name}")
    return lines


# ------------------------------------------------------------------ yaterc

def _section_yaterc(snapshot: DiagnosticsInput) -> list[str]:
    from yate.yaterc import find_project_config, user_config_path

    config = snapshot.config
    user_rc = user_config_path()
    user_note = "exists" if user_rc.is_file() else "missing"
    project_rc = find_project_config()
    project_note = str(project_rc) if project_rc is not None else "not found"

    lines = [
        _kv("user rc", f"{user_rc} ({user_note})"),
        _kv("project rc", project_note),
        "  load order:",
    ]
    if config.sources:
        for src in config.sources:
            lines.append(f"    - {src}")
    else:
        lines.append("    (no yaterc loaded)")
    lines.append("  load errors:")
    if config.errors:
        for err in config.errors:
            lines.append(f"    - {err}")
    else:
        lines.append("    none")
    return lines


# ------------------------------------------------------------------ config

def option_sources_for_path(
    path: Path | None, config: YateConfig
) -> tuple[tuple[Path, ...], dict[str, str]]:
    """Resolve the EditorConfig chain and provenance labels for *path*.

    *config* supplies the yaterc defaults (``config.tab_width`` and
    ``config.use_spaces``); it stays as an extension point for yaterc-level
    encoding and EOL settings, which :class:`YateConfig` does not hold yet.
    Existing files report their encoding and line ending as ``detected``,
    while new files fall back to the EditorConfig / yaterc defaults.
    """
    if path is None:
        return (), {}

    values = resolve_editorconfig_values(path)
    detected = path.exists()
    explicit_off = resolve_editorconfig(path).properties.get("max_line_length") == "off"
    if values.max_line_length is not None:
        max_line_length = "editorconfig"
    elif explicit_off:
        max_line_length = "editorconfig (off)"
    else:
        max_line_length = "yaterc (default: off)"

    return values.sources, {
        "tab_width": "editorconfig" if values.tab_width is not None else "yaterc",
        "use_spaces": "editorconfig" if values.use_spaces is not None else "yaterc",
        "trim_trailing_whitespace": (
            "editorconfig"
            if values.trim_trailing_whitespace is not None
            else "yaterc (default: off)"
        ),
        "insert_final_newline": (
            "editorconfig"
            if values.insert_final_newline is not None
            else "yaterc (default: off)"
        ),
        "max_line_length": max_line_length,
        "fileencoding": (
            "detected"
            if detected
            else (
                "editorconfig"
                if values.encoding is not None
                else "yaterc (default: utf-8)"
            )
        ),
        "fileformat": (
            "detected"
            if detected
            else ("editorconfig" if values.eol is not None else "yaterc (default: LF)")
        ),
    }


def _section_config(snapshot: DiagnosticsInput) -> list[str]:
    c = snapshot.config
    shell_value = c.shell if c.shell else "(default)"
    lines = [
        _kv("keymap", c.keymap, width=19),
        _kv("theme", c.theme, width=19),
        _kv("tab_width", c.tab_width, width=19),
        _kv("use_spaces", c.use_spaces, width=19),
        _kv("shell", shell_value, width=19),
        _kv("terminal_height", c.terminal_height, width=19),
        _kv("show_hidden", c.show_hidden, width=19),
        _kv("disabled_extensions", c.disabled_extensions, width=19),
        _kv("extension_paths", [str(p) for p in c.extension_paths], width=19),
        _kv("theme_dirs", [str(p) for p in c.theme_dirs], width=19),
    ]
    if snapshot.editorconfig_sources:
        lines.append("  editorconfig chain:")
        for source in snapshot.editorconfig_sources:
            lines.append(f"    - {source}")
    if snapshot.option_sources:
        lines.append("  option sources:")
        for name in (
            "tab_width", "use_spaces", "fileencoding", "fileformat",
            "max_line_length", "trim_trailing_whitespace", "insert_final_newline",
        ):
            if name in snapshot.option_sources:
                lines.append(f"    {name}: {snapshot.option_sources[name]}")
    return lines


# ------------------------------------------------------------------ themes

def _section_themes() -> list[str]:
    from yate.editor_components import theme as theme_mod

    return [_kv("available themes", ", ".join(theme_mod.available()), width=18)]


# ------------------------------------------------------------------ syntax

def _section_syntax() -> list[str]:
    from yate.editor_syntax import format_filetype_candidates, resolve_filetype
    from yate.editor_syntax.ts_backend import available_for, ts_available
    from yate.editor_syntax.ts_backend.languages import BUILTIN_PACKS

    lines: list[str] = []
    if ts_available():
        grammars: list[str] = []
        for name in BUILTIN_PACKS:
            ft = resolve_filetype(name)
            if ft is not None and available_for(ft):
                grammars.append(name)
        ts_version = _package_version("tree_sitter") or "?"
        grammar_str = ", ".join(grammars) if grammars else "none"
        lines.append(_kv(
            "tree-sitter",
            f"available (tree-sitter {ts_version}; grammars: {grammar_str})",
            width=14,
        ))
    else:
        lines.append(_kv("tree-sitter", "not available (tree_sitter not installed)", width=14))

    lines.append(
        _kv("regex languages", format_filetype_candidates(), width=14)
    )
    return lines


# -------------------------------------------------------------- extensions

def _section_extensions(snapshot: DiagnosticsInput) -> list[str]:
    from yate.paths import bundled_extensions_dir, yate_home

    lines: list[str] = ["  candidate dirs:"]

    def _dir_line(label: str, path: Path) -> None:
        if path.is_dir():
            count = len(list(path.glob("*.py")))
            lines.append(f"    {label:8}: {path} ({count} script(s))")
        else:
            lines.append(f"    {label:8}: {path} (missing)")

    # rc-declared extension paths
    for p in snapshot.config.extension_paths:
        _dir_line("rc", p)
    _dir_line("bundled", bundled_extensions_dir())
    for d in snapshot.ext_dirs:
        _dir_line("ext-dir", d)
    _dir_line("project", Path.cwd() / "extensions")
    _dir_line("user", yate_home() / "extensions")
    for f in snapshot.ext_files:
        if f.is_file():
            lines.append(f"    ext-file: {f}")
        else:
            lines.append(f"    ext-file: {f} (missing)")

    lines.append("  loaded:")
    loaded = snapshot.loaded_extensions
    if not loaded:
        lines.append("    (none)")
        return lines
    for record in loaded:
        if record.error:
            lines.append(f"    [error] {record.name}")
            lines.append(f"            {record.path}")
            lines.append(f"            {record.error}")
        else:
            lines.append(f"    [ok]    {record.name}")
            lines.append(f"            {record.path}")
    return lines


# --------------------------------------------------------------------- lsp

def _section_lsp(snapshot: DiagnosticsInput) -> list[str]:
    configs = snapshot.lsp_configs
    states = snapshot.lsp_states
    if not configs:
        return ["  (no LSP servers registered)"]

    lines: list[str] = []
    for cfg in configs:
        state = states.get(cfg.name)
        state_name = state.value if state is not None else "unknown"
        env_keys = sorted(cfg.env.keys()) if cfg.env else []
        env_note = ", ".join(env_keys) if env_keys else "(none)"
        filetypes = ", ".join(cfg.filetypes)
        lang_ids = ", ".join(f"{k}:{v}" for k, v in cfg.language_ids.items())
        root_markers = ", ".join(cfg.root_markers)
        lines.append(f"  {cfg.name}")
        lines.append(f"    command      : {cfg.command or '(none)'}")
        lines.append(f"    args         : {cfg.args}")
        lines.append(f"    filetypes    : {filetypes}")
        lines.append(f"    language_ids : {{{lang_ids}}}")
        lines.append(f"    root markers : {root_markers}")
        lines.append(f"    state        : {state_name}")
        lines.append(f"    env keys     : {env_note}")
    return lines


# ------------------------------------------------------------------- fonts

def _section_fonts() -> list[str]:
    from yate.services import fonts

    status = fonts.font_status()
    installed = ", ".join(status.installed_fonts) if status.installed_fonts else "(none)"
    return [
        _kv("nerd font", "yes" if status.has_nerd_font else "no"),
        _kv("installed", installed),
        _kv("terminal", status.terminal),
    ]


# ---------------------------------------------------------------- packages

def _section_packages() -> list[str]:
    """Derive the package inventory from yate's own dist metadata.

    Single source of truth (issue IKJJFI): hatchling bakes pyproject.toml's
    dependencies and extras into the installed dist-info (Requires-Dist
    headers), so the report always matches what was declared at build time
    -- no hand-kept list to drift. Core requirements render under a
    ``core:`` label first, then one label per extra in name order; the
    tooling extras in :data:`_SKIPPED_EXTRAS` stay out of the report.
    """
    groups = requirement_groups()
    ordered = ["core"] + sorted(
        name for name in groups if name != "core" and name not in _SKIPPED_EXTRAS
    )
    # "core" leads unconditionally but may be empty (every requirement
    # carries an extra marker); drop empty groups before rendering.
    ordered = [name for name in ordered if groups.get(name)]
    if not ordered:
        return []
    width = max(len(name) for group in ordered for name in groups[group].values())
    lines: list[str] = []
    for group in ordered:
        lines.append(f"  {group}:")
        for name in sorted(groups[group].values()):
            version = _package_version(name)
            display = version if version is not None else "not installed"
            lines.append(f"    {name.ljust(width)}: {display}")
    return lines


def _package_version(name: str) -> str | None:
    """Distribution version of *name*, or ``None`` if not installed."""
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return None
