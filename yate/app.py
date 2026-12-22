"""The yate application: the Textual shell that hosts the editor.

:class:`YateApp` is deliberately thin: it owns the Textual lifecycle (theme
bridge, CSS, mount/unmount, key forwarding) and nothing else.  Every editor
operation lives on :class:`~yate.editor.Editor`, which the shell builds and
forwards to; the built-in action / command tables are loaded here too (the
table modules import the editor, so the editor must not import them back).
"""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path
from typing import override

from textual import events
from textual.app import App, ComposeResult
from textual.driver import Driver
from textual.events import Key
from textual.worker import Worker, WorkType

from yate import __version__
from yate.actions import populate
from yate.commands import register_commands
from yate.config import YateConfig
from yate.editor import Editor
from yate.editor_sprites.characters import character_names
from yate.editor_components import theme
from yate.editor_components.screensaver import ScreensaverScreen
from yate.keyproto.key_codec import textual_key_to_raw
from yate.logs import LOGGER_NAME, create_devtools_bridge, tracing
from yate.paths import load_tcss
from yate.services.idle_tracker import IdleTracker

# `textual_key_to_raw` lives in the L0 keyproto leaf (no import cycles) and
# is re-exported here for convenience/tests.
__all__ = ["textual_key_to_raw", "YateApp"]

#: Upper bound for waiting on background workers during unmount.
_WORKER_DRAIN_TIMEOUT_S: float = 2.0

log = tracing.get_logger(__name__)


class YateApp(App[None]):
    """The yate Textual application: theme bridge, CSS, lifecycle, keys."""

    # ctrl+p is yate's own command prompt -- disable Textual's palette.
    ENABLE_COMMAND_PALETTE = False

    #: R12 devtools bridge, mounted in :meth:`on_mount` and detached by
    #: identity in :meth:`on_unmount`; ``None`` while not mounted.  The
    #: tracing-gated handler is built by :func:`yate.logs.create_devtools_bridge`.
    _devtools_bridge: logging.Handler | None = None

    #: Idle-input tracker for the screensaver trigger; ``None`` while
    #: ``screen_saver.enable`` is off.  Poked from :meth:`on_event`, polled
    #: once a second from :meth:`on_mount`.  Read tests through the
    #: :attr:`idle_tracker` property; this attribute stays private.
    _idle: IdleTracker | None = None

    #: Set for good on the first ``on_unmount``: from then on
    #: :meth:`run_worker` registers workers without starting them, so a
    #: spawn racing the teardown (a debounced query firing inside the
    #: shutdown window) can no longer create a task that outlives the
    #: drain snapshot and dies pending at loop close.
    _shutdown_started: bool = False

    @property
    def idle_tracker(self) -> IdleTracker | None:
        """The active idle tracker, or ``None`` when the screensaver is off."""
        return self._idle

    @override
    def get_driver_class(self) -> type[Driver]:
        """Pick the chord-aware driver on Windows unless yaterc opts out.

        The stock Windows driver reduces every key record to its character,
        losing the virtual key and modifier state -- ctrl+digit never arrives
        and ctrl+`/ctrl+space collapse into one NUL byte.  The chord driver
        synthesizes canonical key names from the console records instead
        (headless/pilot runs are unaffected: they request HeadlessDriver
        explicitly).  ``key_protocol = "legacy"`` in yaterc restores the
        stock driver; non-Windows platforms keep Textual's platform default.
        """
        if sys.platform == "win32" and self.config.key_protocol != "legacy":
            from yate.keyproto.driver_windows import YateWindowsDriver

            return YateWindowsDriver
        return super().get_driver_class()

    #: Shell stylesheet, a bundled resource (see :func:`yate.paths.load_tcss`).
    CSS = load_tcss("app.tcss")

    def __init__(
        self,
        target: str | Path | None = None,
        *,
        keymap: str | None = None,
        theme_name: str | None = None,
        config: YateConfig | None = None,
        readonly: bool = False,
        ext_files: list[str | Path] | None = None,
        ext_dirs: list[str | Path] | None = None,
        diff_files: list[Path] | None = None,
        hex_file: Path | None = None,
        file_manager_dir: Path | None = None,
    ) -> None:
        # self.config must exist before super().__init__(): App.__init__
        # resolves the driver class, which consults config.key_protocol.
        self.config = config if config is not None else YateConfig()
        super().__init__()
        self.title = f"yate {__version__}"

        # The color theme is process-global state (like vim's colorscheme).
        # An explicit selection (--theme) wins over the yaterc option; both
        # are normalized to match set_theme's own lookup spelling.
        wanted_theme = (
            theme_name if theme_name is not None else self.config.theme
        ).strip().lower()
        try:
            theme.set_theme(wanted_theme)
            log.debug("theme set: %s", wanted_theme)
        except KeyError:
            log.warning("unknown theme: %s", wanted_theme)
            self.config.errors.append(f"unknown theme: {wanted_theme!r}")
        # Bridge every yate theme into a Textual theme (``yate-<name>``) so
        # the app's design tokens always match the active yate palette and
        # every overlay (help, manual, changelog, palette, ...) is on-theme
        # with zero per-screen theme switching.  super().__init__() already
        # seeded Textual's built-in themes; we register the bridges before
        # assigning the reactive (its validator requires the theme to exist).
        for yt in theme.THEMES.values():
            try:
                self.register_theme(theme.to_textual_theme(yt))
            except Exception as exc:  # noqa: BLE001 - never fatal at startup
                self.config.errors.append(
                    f"yate theme '{yt.name}': {type(exc).__name__}: {exc}"
                )
        # Set the app's Textual theme to the bridge of the active yate theme;
        # fall back to yate-mocha if the selected theme's bridge is unusable
        # (the reactive validator would raise InvalidThemeError otherwise).
        wanted_textual = theme.textual_theme_name(theme.active().name)
        if self.get_theme(wanted_textual) is None:
            log.warning(
                "theme '%s' has no usable bridge; falling back to mocha",
                theme.active().name,
            )
            self.config.errors.append(
                f"theme '{theme.active().name}' has no usable bridge; "
                f"falling back to mocha"
            )
            theme.set_theme("mocha")
            self.theme = theme.textual_theme_name("mocha")
        else:
            self.theme = wanted_textual

        # Idle screensaver trigger: input activity pokes the tracker (see
        # on_event) and a once-a-second poll in on_mount starts the
        # screensaver when the configured interval elapses.  Unknown rc
        # character names are reported here, before the Editor snapshot of
        # ``config.errors`` so they reach the startup warning banner like
        # every other yaterc error (config.py deliberately stays
        # sprite-pack free, so the roster is knowable only in the shell).
        self._idle = IdleTracker() if self.config.screen_saver.enable else None
        self._report_unknown_screen_saver_characters()

        # Issue section 3 (goal 2): the default-slot auto-restore only runs
        # for a plain startup AND only when the user opted in
        # (``session_restore``); an explicit path or a CLI mode (--diff/--hex/
        # --file-manager) takes precedence.  The editor still loads the MRU
        # list on the skipped path, so the exit-time save never loses
        # persisted entries.
        restore_session = (
            target is None
            and diff_files is None
            and hex_file is None
            and file_manager_dir is None
            and self.config.session_restore
        )
        self.editor = Editor(
            self,
            self.config,
            target=target,
            keymap=keymap,
            readonly=readonly,
            ext_files=ext_files,
            ext_dirs=ext_dirs,
            restore_session=restore_session,
        )
        # Bind the shutdown query onto the editor (bind_file_manager_exit
        # precedent): the editor owns the semantic callable the widget
        # factories inject as the gated-spawn gate (worker_spawn.py).
        self.editor.bind_shutdown_gate(self.is_shutting_down)
        # --file-manager suppresses the one-time welcome page from the very
        # first frame: the fullscreen FM screen is the first visible frame;
        # the flag governs what the base screen shows after the FM pops and
        # keeps :welcome / :enew semantics intact.  The flag is owned by L1
        # EditorSession; setting it here (before mount/render) is safe.
        if file_manager_dir is not None:
            self.editor.session.welcome_visible = False
        # The built-in tables are loaded by the shell (R7): the table modules
        # import the editor, so the editor must never import them back.
        populate(self.editor.actions, self.editor)
        register_commands(self.editor.commands, self.editor)
        # CLI --diff request: handed to the overlay flow once mounted.  The
        # 2way/3way mode is derived from the file count by open_diff itself.
        self._diff_files = diff_files
        # CLI --hex request: handed to the overlay flow once mounted (same
        # deferred-handoff shape as --diff).
        self._hex_file = hex_file
        # CLI --file-manager request: pushed directly in on_mount (before
        # the first paint); the flag only carries the dir across construction.
        self._file_manager_dir = file_manager_dir

    @override
    def compose(self) -> ComposeResult:
        """Compose the shell's widget tree (delegates to the editor)."""
        yield from self.editor.compose()

    def watch_theme(self) -> None:
        """Repaint the base screen background with the active yate palette.

        The screen is the one surface the shell owns; every other widget
        paints itself via the :mod:`yate.editor_components.theme` broadcast.
        """
        if self.screen_stack:
            self.screen.styles.background = theme.active().bg

    async def on_mount(self) -> None:
        """Attach the devtools bridge, start the idle poll, mount the editor."""
        # R12: mirror tracing records into the Textual devtools console so
        # no yate module ever needs the devtools channel (``app.log`` /
        # widget ``self.log``) directly -- this bridge is the only sanctioned
        # path.  Mounted here (not __init__) so the handler follows the app
        # lifecycle, and detached by identity in on_unmount so concurrent
        # app instances never strip each other's bridge.
        yate_root = logging.getLogger(LOGGER_NAME)
        if self._devtools_bridge is not None:
            # Defensive: a remount without an unmount would otherwise leak
            # the previous handler.
            yate_root.removeHandler(self._devtools_bridge)
        self._devtools_bridge = create_devtools_bridge(stderr=False, stdout=False)
        yate_root.addHandler(self._devtools_bridge)
        log.info("app mounted: theme=%s version=%s", theme.active().name, __version__)
        # watch_theme skips pre-mount assignments (no screen yet); paint once
        # here so the startup screen background matches the active palette.
        self.screen.styles.background = theme.active().bg
        self.set_interval(1.0, self.poll_idle)
        await self.editor.on_mount()
        if self._diff_files:
            # call_after_refresh lets the base screen finish its first layout
            # pass before the modal diff screen is pushed (same layer of
            # safety as the poll_idle screen-type check).
            self.call_after_refresh(
                self.editor.overlays.open_diff, self._diff_files
            )
        # CLI --hex request: same deferred-handoff shape as --diff, so the
        # modal screen is pushed only after the base screen has laid out.
        if self._hex_file:
            self.call_after_refresh(
                self.editor.overlays.open_hex_view, self._hex_file
            )
        # CLI --file-manager request: bind the fullscreen exit verb before
        # the screen is pushed, then open the file manager fullscreen right
        # here.  on_mount runs inside Textual's startup batch_update
        # (textual/app.py _process_messages) which suspends every repaint,
        # so a screen pushed here is already on the stack top before the
        # first paint: the first visible frame is the fullscreen file
        # manager (IL1416 follow-up).  No call_after_refresh handoff here
        # (unlike --diff/--hex): deferring would paint the empty base
        # screen first -- the flash this removes.
        if self._file_manager_dir is not None:
            self.editor.bind_file_manager_exit(self.exit)
            self.editor.file_manager_flows.open_fullscreen(self._file_manager_dir)

    async def on_unmount(self) -> None:
        """Detach the devtools bridge, tear the editor down, drain workers."""
        # Arm the spawn gate before any teardown step: every flow's
        # ``spawn=app.run_worker`` goes through :meth:`run_worker`, so a
        # debounced spawn firing mid-teardown is registered but never
        # started (no task to leak past the drain or the loop close).
        self._shutdown_started = True
        # Detach the R12 bridge by identity (see on_mount): removing only
        # our own handler keeps a concurrently mounted app's bridge intact.
        if self._devtools_bridge is not None:
            logging.getLogger(LOGGER_NAME).removeHandler(self._devtools_bridge)
            self._devtools_bridge = None
        log.debug("app unmount")
        await self.editor.on_unmount()
        await self._drain_workers()

    async def _drain_workers(self) -> None:
        """Cancel and await background workers while the loop is alive.

        Textual's ``workers.cancel_all()`` only requests cancellation, so an
        app can finish unmounting while a worker is still inside
        :meth:`textual.app.App._context`. Awaiting the worker tasks here lets
        their ContextVar tokens reset in the Context where they were created.
        :meth:`textual.worker.Worker.wait` raises for cancelled or failed
        workers, so exceptions are collected instead of aborting teardown.
        """
        workers = list(self.workers)
        for worker in workers:
            worker.cancel()
        if not workers:
            return
        waits = [worker.wait() for worker in workers]
        try:
            await asyncio.wait_for(
                asyncio.gather(*waits, return_exceptions=True),
                timeout=_WORKER_DRAIN_TIMEOUT_S,
            )
        except TimeoutError:
            log.warning("timed out draining %d worker(s)", len(workers))

    def is_shutting_down(self) -> bool:
        """Whether teardown has begun (``on_unmount`` arms the gate).

        Public query method (rules section 3.4 read/query split), bound
        onto the editor at construction for the L2 gated widget spawn
        (``editor_components.worker_spawn``): lower layers must not read
        the private ``_shutdown_started`` directly.
        """
        return self._shutdown_started

    @override
    def run_worker[ResultType](
        self,
        work: WorkType[ResultType],
        name: str | None = "",
        group: str = "default",
        description: str = "",
        exit_on_error: bool = True,
        start: bool = True,
        exclusive: bool = False,
        thread: bool = False,
    ) -> Worker[ResultType]:
        """Start a worker, or a never-started stand-in once teardown began.

        After :meth:`on_unmount` sets :attr:`_shutdown_started`, spawns are
        registered with ``start=False``: Textual keeps the bookkeeping but
        creates no task, so nothing can run -- or stay pending -- when the
        event loop closes.  Before the flag, the only consumers of
        teardown-time spawns were the drain-cancellable workers anyway.
        """
        if self._shutdown_started:
            start = False
        return super().run_worker(
            work,
            name=name,
            group=group,
            description=description,
            exit_on_error=exit_on_error,
            start=start,
            exclusive=exclusive,
            thread=thread,
        )

    @override
    async def on_event(self, event: events.Event) -> None:
        """Poke the idle tracker on every input event, then dispatch normally.

        ``App.on_event`` sees every Key / Mouse record before the focused
        widget does -- including records a widget then consumes -- which
        makes it the only reliable "user is active" probe.  Only
        ``InputEvent`` subclasses count as activity; every event continues
        through the normal dispatch either way.

        ``support_mouse = False`` drops every mouse record right here,
        before Textual forwards it to the screen: this is the single gate
        for the whole app (built-in widgets included), and it also
        suppresses Textual's Click synthesis, which runs inside
        ``App.on_event`` (issue IKJRFK).
        """
        if self._idle is not None and isinstance(event, events.InputEvent):
            self._idle.poke()
        if not self.config.support_mouse and isinstance(event, events.MouseEvent):
            event.stop()
            event.prevent_default()
            return
        await super().on_event(event)

    def poll_idle(self) -> None:
        """Start the idle screensaver once ``screen_saver.interval`` elapses.

        Public so tests can drive the poll deterministically instead of
        waiting on the real one-second interval.  (Named to avoid Textual's
        own ``MessagePump.check_idle``, which this must not shadow.)  The
        poll keeps firing while no input arrives, so it must skip when the
        screensaver is already up: otherwise the toggle action would push
        and immediately pop in a one-second loop, and a manually started
        screensaver would never survive continued idle.  (The registered
        ``toggle_screensaver`` re-checks the screen type too, which keeps
        the palette / extension paths safe the same way.)  An empty screen
        stack (teardown race: the one-second poll timer can fire after the
        last screen is popped) is skipped silently too -- under coverage
        instrumentation 3/3 full pytest runs hit ``ScreenStackError: No
        screens on stack`` here (failures only in pilot cases of untouched
        files).
        """
        if self._idle is None or self.config.screen_saver.interval <= 0:
            return
        if not self.screen_stack:
            # Teardown race: the one-second poll timer can fire after the
            # last screen has been popped; there is nothing to inspect then.
            return
        if isinstance(self.screen, ScreensaverScreen):
            return
        if self._idle.due(self.config.screen_saver.interval):
            self.editor.execute_action("toggle_screensaver")

    def _report_unknown_screen_saver_characters(self) -> None:
        """Report rc whitelist names outside the roster as config errors.

        Runs from ``__init__`` before the Editor snapshots
        ``config.errors``, so the names reach the startup warning banner
        like every other yaterc error.  The roster lives in the sprite
        pack, which config.py deliberately knows nothing about, so the
        shell -- the only layer that sees both -- does the membership
        check here.
        """
        known = set(character_names())
        for name in self.config.screen_saver.characters:
            if name not in known:
                self.config.errors.append(
                    f"unknown screensaver character: {name!r}"
                )

    def on_key(self, event: Key) -> None:
        """Fallback routing: keys not consumed by a focused widget."""
        log.debug("key fallback: %s", event.key)
        if self.editor.handle_key(event):
            event.stop()
            event.prevent_default()

    @override
    def get_theme_variable_defaults(self) -> dict[str, str]:
        """Provide defaults for the custom doc-hit CSS variables.

        The manual/changelog viewer references ``$doc-hit-background`` and
        ``$doc-hit-current-background`` in its CSS.  The bridged yate themes
        override these, but Textual's CSS parser needs a default value
        available at parse time for any theme that doesn't define them, so
        they are derived from the active yate theme's yellow accent.
        """
        t = theme.active()
        return {
            "doc-hit-background": f"{t.yellow} 12%",
            "doc-hit-current-background": f"{t.yellow} 40%",
        }

    @override
    async def action_quit(self) -> None:
        """Textual's ctrl+q priority binding — route through the registry.

        Dispatches the registered ``quit`` action (same path as the palette
        and extensions) instead of calling :meth:`Editor.quit` directly, so
        the registry entry is not dead weight and stays observable.
        """
        log.debug("quit via registry")
        self.editor.execute_action("quit")
