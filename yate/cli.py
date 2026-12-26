"""Command line entry point for yate.

Usage::

    yate                 # start with an empty buffer
    yate path/to/file    # open a file
    yate path/to/dir     # open a directory in the explorer
"""

from __future__ import annotations

import argparse
import platform
import sys
from collections.abc import Sequence
from pathlib import Path
from types import MappingProxyType

from yate import __description__, __version__
from yate.logs import tracing

#: Module logger (R12).  ``yate.logs`` is stdlib-only, so this import keeps
#: ``--help`` / ``--version`` free of TUI-side imports.
log = tracing.get_logger(__name__)


# ------------------------------------------------------------------ version

def version_lines() -> str:
    """yate / description / Python / platform information (``--version``).

    Lives here instead of :mod:`yate.diagnostics` so ``--version`` only pays
    for this leaf module: since the snapshot decoupling, diagnostics no
    longer imports ``yate.editor`` (the report consumes a frozen
    DiagnosticsInput snapshot), but rendering it still needs a fully built
    app, which drags in the TUI stack.
    """
    impl = platform.python_implementation()
    return (
        f"yate {__version__} — {__description__}\n"
        f"Python {platform.python_version()} ({impl})\n"
        f"{platform.platform()}"
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the :mod:`argparse` parser for every option, flag and default."""
    parser = argparse.ArgumentParser(
        prog="yate",
        description=f"yate - {__description__}",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  yate                      start with an empty buffer\n"
            "  yate README.md            edit a file\n"
            "  yate ./src                browse a directory\n"
            "  yate --keymap vim .       start with the vim key map\n"
            "  yate -u ~/.yate/yaterc    use a specific config file\n"
            "  yate -u NONE              start without loading any yaterc\n"
            "  yate --ext mytool.py      load an extension script (repeatable)\n"
            "  yate --ext-dir myexts     load every extension in a directory\n"
            "  yate --theme-dir mythemes load custom color themes from a dir\n"
            "  yate --theme my-mocha     start with a (custom) color theme\n"
            "  yate --changelog zh       print the changelog (en|zh) and exit\n"
            "  yate --install-font       install the bundled Nerd Font and exit\n"
            "  yate --diag               print the environment & config report and exit\n"
            "  yate --install-extension FILE   install a .yxp extension package\n"
            "                            (repeatable), then exit\n"
            "  yate --install-extension FILE --allow-unverified\n"
            "                            install a package without a checksum\n"
            "                            member (unverified), then exit\n"
            "  yate --uninstall-extension N\n"
            "                            remove an installed package (repeatable)\n"
            "  yate --list-extensions    show installed extension packages\n"
            "  yate --diff old.py new.py compare two files in the diff view\n"
            "  yate --setup-defaults     create ~/.yate with a default yaterc\n"
            "                            and bundled *.example templates, then exit\n"
            "  yate --cleanup-defaults   remove ~/.yate config (data/ kept unless\n"
            "                            --include-data), then exit\n"
        ),
    )
    parser.add_argument("path", nargs="?", help="file or directory to open")
    parser.add_argument(
        "--readonly",
        action="store_true",
        help="open the file argument read-only (edits and saves are "
             "refused; ignored when the argument is a directory)",
    )
    parser.add_argument(
        "--keymap",
        choices=["vsc", "vim", "normal"],
        default=None,
        help="key map to start with (vsc = VS Code style; overrides yaterc; "
             "'normal' is accepted as an alias for vsc)",
    )
    parser.add_argument(
        "-u",
        "--yaterc",
        metavar="FILE",
        default=None,
        help="config file to load (vim-style -u); 'NONE' skips all yaterc "
             "loading. Without this flag yate reads ~/.yate/yaterc then a "
             "project-level ./yaterc (project wins)",
    )
    parser.add_argument(
        "--ext",
        dest="ext_files",
        action="append",
        default=[],
        metavar="FILE",
        help="load a Python extension script (repeatable)",
    )
    parser.add_argument(
        "--ext-dir",
        dest="ext_dirs",
        action="append",
        default=[],
        metavar="DIR",
        help="load all *.py extensions from a directory (repeatable)",
    )
    parser.add_argument(
        "--theme-dir",
        dest="theme_dirs",
        action="append",
        default=[],
        metavar="DIR",
        help="load custom *.py color themes from a directory or from a single "
             "*.py file (repeatable); defaults to ./themes and ~/.yate/themes "
             "when present",
    )
    parser.add_argument(
        "--theme",
        dest="theme",
        default=None,
        metavar="NAME",
        help="color theme to start with (a built-in name or a custom theme "
             "registered from yaterc/theme dirs; overrides the yaterc theme)",
    )
    parser.add_argument(
        "--install-font",
        action="store_true",
        help="install the bundled Nerd Font for the current user, configure "
             "Windows Terminal if possible, then exit",
    )
    pkg_group = parser.add_mutually_exclusive_group()
    pkg_group.add_argument(
        "--install-extension",
        dest="install_extensions",
        action="append",
        default=[],
        metavar="FILE",
        help="install a .yxp extension package into ~/.yate/extensions "
             "(repeatable), then exit",
    )
    pkg_group.add_argument(
        "--uninstall-extension",
        dest="uninstall_extensions",
        action="append",
        default=[],
        metavar="NAME",
        help="remove an installed extension package by name (repeatable), "
             "then exit",
    )
    pkg_group.add_argument(
        "--list-extensions",
        action="store_true",
        help="print the installed extension packages and exit",
    )
    parser.add_argument(
        "--allow-unverified",
        action="store_true",
        help="install .yxp packages without a checksum member "
             "(unverified executable code; use only for packages you built "
             "yourself)",
    )
    setup_group = parser.add_mutually_exclusive_group()
    setup_group.add_argument(
        "--setup-defaults",
        action="store_true",
        help="create ~/.yate with a default yaterc and the bundled theme/"
             "extension *.example templates (rename one to *.py to activate), "
             "then exit",
    )
    setup_group.add_argument(
        "--cleanup-defaults",
        action="store_true",
        help="remove ~/.yate configuration (yaterc, themes, extensions; "
             "data/ kept unless --include-data), asking for confirmation, "
             "then exit",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="with --setup-defaults: replace an existing yaterc (a .yate-bak "
             "backup is kept); with --cleanup-defaults: skip confirmation",
    )
    parser.add_argument(
        "--include-data",
        action="store_true",
        help="with --cleanup-defaults: also delete the ~/.yate/data crash logs",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="print yate / Python / platform version information and exit",
    )
    parser.add_argument(
        "--changelog",
        nargs="?",
        const="en",
        choices=["en", "zh"],
        default=None,
        metavar="LANG",
        help="print the changelog (en|zh, default en) and exit",
    )
    parser.add_argument(
        "--diag",
        action="store_true",
        help="print a full environment & configuration diagnostics report "
             "(extensions, LSP, fonts, ...) and exit",
    )
    diff_group = parser.add_mutually_exclusive_group()
    diff_group.add_argument(
        "--2way",
        dest="two_way",
        action="store_true",
        help="with --diff: force two-way compare (default)",
    )
    diff_group.add_argument(
        "--3way",
        dest="three_way",
        action="store_true",
        help="with --diff: three-way compare (base local remote)",
    )
    parser.add_argument(
        "--diff",
        dest="diff_files",
        nargs="+",
        metavar="FILE",
        help="open the diff view instead of the editor: 2 files = two-way, "
             "3 files = three-way (base local remote)",
    )
    parser.add_argument(
        "--hex",
        dest="hex_file",
        metavar="FILE",
        help="open a file in hex view (read-only hex dump)",
    )
    parser.add_argument(
        "--file-manager",
        dest="file_manager",
        nargs="?",
        const=".",
        metavar="PATH",
        help="open the lf-style file manager ([PATH], default cwd)",
    )
    return parser


# ------------------------------------------------------- side commands

def _validate_diff_args(
    parser: argparse.ArgumentParser, args: argparse.Namespace
) -> None:
    """Validate the ``--diff`` combination rules up front.

    ``parser.error`` exits with code 2, like every other argparse rejection.
    """
    if args.diff_files:
        if args.path:
            parser.error("--diff cannot be combined with a startup path argument")
        if len(args.diff_files) not in (2, 3):
            parser.error("--diff expects 2 or 3 files")
        if len(args.diff_files) == 2 and args.three_way:
            parser.error("--3way requires three files")
        if len(args.diff_files) == 3 and args.two_way:
            parser.error("--2way requires exactly two files")
    elif args.two_way or args.three_way:
        parser.error("--2way/--3way require --diff")


def _validate_hex_args(
    parser: argparse.ArgumentParser, args: argparse.Namespace
) -> None:
    """Validate the ``--hex`` combination rules up front.

    ``parser.error`` exits with code 2, like every other argparse rejection.
    """
    if args.hex_file:
        if args.path:
            parser.error("--hex cannot be combined with a startup path argument")
        if args.diff_files:
            parser.error("--hex cannot be combined with --diff")
        if args.diag:
            parser.error("--hex cannot be combined with --diag")


def _validate_file_manager_args(
    parser: argparse.ArgumentParser, args: argparse.Namespace
) -> None:
    """Validate the ``--file-manager`` combination rules up front.

    ``parser.error`` exits with code 2, like every other argparse rejection.
    """
    if args.file_manager is not None:
        if args.path:
            parser.error("--file-manager and positional PATH are mutually exclusive")
        if args.diff_files:
            parser.error("--file-manager cannot be combined with --diff")
        if args.hex_file:
            parser.error("--file-manager cannot be combined with --hex")
        if args.diag:
            parser.error("--file-manager cannot be combined with --diag")


def _manage_extensions(args: argparse.Namespace) -> int:
    """Install / uninstall / list extension packages without launching the TUI.

    Runs without loading any configuration.  Reports go to stdout, failures
    to stderr; the exit code reflects whether any operation failed.

    Division of labour (audit IL3XKW m6): install / uninstall / list are the
    product install surface -- what an end user does with a finished
    ``.yxp``.  Authoring (create / pack / verify) lives in the dev tool
    surface, ``python -m tools.yxp``.  Both sides share the
    :mod:`yate.services.yxp` primitives, so the validation semantics must
    never fork between the two CLIs.
    """
    from yate.services import yxp  # pylint: disable=import-outside-toplevel

    failures = 0
    for package_path in args.install_extensions:
        try:
            print(
                yxp.format_install_report(
                    yxp.install_package(
                        Path(package_path).expanduser(),
                        allow_unverified=args.allow_unverified,
                    )
                )
            )
        except yxp.YxpError as exc:
            print(f"error: {exc}", file=sys.stderr)
            failures += 1
    for name in args.uninstall_extensions:
        try:
            print(yxp.format_uninstall_report(yxp.uninstall_package(name)))
        except yxp.YxpError as exc:
            print(f"error: {exc}", file=sys.stderr)
            failures += 1
    if args.list_extensions:
        print(yxp.format_package_list(yxp.list_packages()))
    return 1 if failures else 0


def main(argv: Sequence[str] | None = None) -> int:
    """Handle the side commands first, then build and run the TUI app.

    Returns the process exit code: ``1`` when a side command reports
    errors, ``2`` when a cleanup confirmation was declined.
    """
    # Best-effort native-crash / uncaught-exception log (~/.yate/data/).
    # First line so even startup failures are covered.  (tracing itself is
    # imported at module scope -- stdlib-only -- and configured here.)
    from yate.logs import crash  # pylint: disable=import-outside-toplevel

    crash.install()
    # Trace pass 1: environment only (YATE_TRACE / YATE_TRACE_LEVEL), so
    # startup itself is observable. Pass 2 after load_config() merges the
    # yaterc options yate_trace / yate_trace_level.
    tracing.install()

    parser = build_parser()
    args = parser.parse_args(argv)

    # --diff validates its own combination rules up front (parser.error exits
    # with code 2, like every other argparse rejection).
    _validate_diff_args(parser, args)
    _validate_hex_args(parser, args)
    _validate_file_manager_args(parser, args)

    # --version prints basic information without loading any configuration
    # or touching the terminal. Handle it first so it stays instant.
    if args.version:
        print(version_lines())
        return 0

    # --changelog prints the bundled changelog and exits. Like --version it
    # only reads importlib.resources: no config, no app, no terminal.
    if args.changelog is not None:
        # Lazy import keeps --help/--version free of TUI-side imports.
        from yate.editor_components.manual import (  # pylint: disable=import-outside-toplevel
            load_changelog_markdown,
        )

        print(load_changelog_markdown(args.changelog))
        return 0

    # Font setup runs without launching the TUI.
    if args.install_font:
        # Lazy import: font tooling is irrelevant to --help/--version paths.
        from yate.services import fonts  # pylint: disable=import-outside-toplevel

        status = fonts.font_status()
        if status.has_nerd_font:
            print(f"Nerd Font already available: {', '.join(status.installed_fonts[:3])}")
        result = fonts.ensure_font()
        print(result.detail)
        return 0 if result.has_nerd_font else 1

    # Extension-package management runs without launching the TUI (and
    # without loading any configuration).  Reports go to stdout, failures
    # to stderr; the exit code reflects whether any operation failed.
    if (
        args.install_extensions
        or args.uninstall_extensions
        or args.list_extensions
    ):
        return _manage_extensions(args)

    # User-directory initialization/cleanup runs without launching the TUI
    # and without loading any configuration.
    if args.setup_defaults:
        from yate.services import user_setup  # pylint: disable=import-outside-toplevel

        report = user_setup.setup_defaults(force=args.force)
        print(user_setup.format_setup_report(report))
        return 1 if report.errors else 0

    if args.cleanup_defaults:
        from yate.services import user_setup  # pylint: disable=import-outside-toplevel

        # The crash handler keeps data/crash-*.err open for the process
        # lifetime; on Windows that handle blocks removing data/. Release it
        # before deleting (no diagnostics are needed for an exit-only CLI).
        # Same for an open trace log under data/logs/.
        if args.include_data:
            from yate.logs import crash  # pylint: disable=import-outside-toplevel

            crash.uninstall()
            tracing.uninstall()
        try:
            report = user_setup.cleanup_defaults(
                force=args.force, include_data=args.include_data
            )
        except user_setup.ConfirmationRequiredError as exc:
            print(str(exc))
            return 2
        print(user_setup.format_cleanup_report(report))
        return 1 if report.errors else 0

    # Resolve configuration (yaterc) before importing the TUI app.
    from yate.yaterc import default_rc_paths, load_config
    from yate.editor_components import theme as theme_mod

    # Expand "~" on every user path like the theme_dirs pass below:
    # PowerShell/cmd pass it through literally and neither the app nor the
    # open flows re-expand it, so a literal "~" would silently miss or
    # create a bogus directory in the cwd.
    target = Path(args.path).expanduser() if args.path else None
    # CLI --file-manager request: resolved to an absolute directory here so
    # the app receives a concrete Path ("." = the cwd, per the argparse const).
    fm_dir = (
        Path(args.file_manager).expanduser().resolve()
        if args.file_manager is not None
        else None
    )
    # user-visible notes from the rc discovery (an untrusted project rc skip)
    rc_notes: list[str] = []
    if args.yaterc == "NONE":
        rc_paths: list[Path] = []
    elif args.yaterc:
        rc_paths = [Path(args.yaterc).expanduser()]
    else:
        rc_paths = default_rc_paths(target, rc_notes)

    # Theme load priority (later wins on name collision, like rc files):
    # built-ins < default dirs < yaterc theme_dirs < explicit --theme-dir.
    default_errors: list[str] = []
    theme_mod.load_theme_paths(theme_mod.default_theme_dirs(default_errors), default_errors)
    # Theme callbacks are injected (N30): the L0 config loader must not
    # import the L2 UI package itself.
    config = load_config(
        rc_paths,
        register_theme=theme_mod.register_theme,
        load_theme_paths=theme_mod.load_theme_paths,
    )
    config.errors = default_errors + rc_notes + config.errors
    # Expand "~" here: unlike POSIX shells, PowerShell/cmd pass it through
    # literally and Path("~")/is_dir() would silently skip the directory.
    theme_mod.load_theme_paths(
        [Path(p).expanduser() for p in args.theme_dirs], config.errors
    )

    # Trace pass 2: yaterc's yate_trace / yate_trace_level are known now.
    # An environment variable still wins over the rc files. configure() is
    # the rc-stage spelling of install(): the level name is resolved inside
    # the service, not here.
    tracing.configure(
        yate_trace=config.yate_trace,
        yate_trace_level=config.yate_trace_level,
    )
    log.info("startup: argv=%r cwd=%s", sys.argv, Path.cwd())
    log.info(
        "rc files: %s",
        [str(p) for p in config.sources] or "<none>",
    )
    log.info(
        "resolved: keymap=%s theme=%s tab_width=%s use_spaces=%s "
        "yate_trace=%s yate_trace_level=%s support_mouse=%s",
        config.keymap, config.theme, config.tab_width, config.use_spaces,
        config.yate_trace, config.yate_trace_level, config.support_mouse,
    )
    if config.errors:
        log.warning("config errors: %s", "; ".join(config.errors))

    # Imported lazily so ``--help`` / ``--version`` work without a terminal.
    from yate.app import YateApp

    keymap = None
    if args.keymap is not None:
        keymap = "vsc" if args.keymap == "normal" else args.keymap

    # --diag builds the app through the exact same constructor path as a
    # normal run so the report reflects what would actually be loaded, but
    # never enters the TUI.  ExtensionFlows.load_extensions() /
    # register_configured_servers() are headless-safe.
    if args.diag:
        from yate import diagnostics
        from yate.editor import Editor

        def _diagnostics_input(editor: Editor) -> diagnostics.DiagnosticsInput:
            """Freeze the editor state the diagnostics report reads.

            Defined here (not at module level) so the ``yate.editor`` /
            TUI-side imports stay inside the ``--diag`` branch and
            ``--help`` / ``--version`` keep paying only for leaf modules.
            """
            sources, option_sources = diagnostics.option_sources_for_path(
                target, editor.config
            )
            return diagnostics.DiagnosticsInput(
                config=editor.config,
                ext_dirs=tuple(editor.ext_dirs),
                ext_files=tuple(editor.ext_files),
                loaded_extensions=tuple(editor.extension_loader.loaded),
                lsp_configs=tuple(editor.lsp.configs()),
                lsp_states=MappingProxyType(dict(editor.lsp.states())),
                editorconfig_sources=sources,
                option_sources=option_sources,
            )

        app = YateApp(
            target=target,
            keymap=keymap,
            theme_name=args.theme,
            config=config,
            readonly=args.readonly,
            ext_files=[Path(p).expanduser() for p in args.ext_files]
            if args.ext_files
            else None,
            ext_dirs=[Path(d).expanduser() for d in args.ext_dirs]
            if args.ext_dirs
            else None,
            diff_files=[Path(p).expanduser() for p in args.diff_files]
            if args.diff_files
            else None,
        )
        app.editor.extension_flows.load_extensions()
        app.editor.extension_flows.register_configured_servers()
        diagnostics.print_report(_diagnostics_input(app.editor))
        return 0

    app = YateApp(
        target=target,
        keymap=keymap,
        theme_name=args.theme,
        config=config,
        readonly=args.readonly,
        ext_files=[Path(p).expanduser() for p in args.ext_files]
        if args.ext_files
        else None,
        ext_dirs=[Path(d).expanduser() for d in args.ext_dirs]
        if args.ext_dirs
        else None,
        diff_files=[Path(p).expanduser() for p in args.diff_files]
        if args.diff_files
        else None,
        hex_file=Path(args.hex_file).expanduser() if args.hex_file else None,
        file_manager_dir=fm_dir,
    )
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
