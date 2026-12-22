"""Shell and font flows: run commands with editor UI feedback.

Extracted from :mod:`yate.editor` (review 20260926 #5).  The synchronous
runner (extension API), the worker-based async runner, the output overlay
and the ``:font`` installer are one flow that only needs the collaborators
given to :class:`ShellFlows`.  Like :class:`~yate.flows.completion_flows.CompletionFlows`
this module is constructed by the editor and never imports upward.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from functools import partial
from pathlib import Path

from textual.screen import Screen

from yate.flows import MessageFn, OverlayPusher, SpawnFn, StateQuery
from yate.logs import tracing
from yate.services import fonts
from yate.services.shell import ShellResult, run_shell, shell_cwd, shell_name
from yate.services.workspace import Workspace
from yate.session import EditorSession

log = tracing.get_logger(__name__)

#: ``prompt_active_mode()`` -- the prompt bar's current mode query (the
#: ``str | None`` attribute read at call time).
type PromptModeFn = Callable[[], str | None]

#: ``prompt_activate_shell(on_submit)`` -- open the prompt in shell mode
#: with the standard placeholder (R11 repayment verb: the flow holds no
#: widget handle; the bar owns the rendering).
type PromptActivateShellFn = Callable[[Callable[[str], None]], None]

#: ``output_screen(title, output, returncode)`` -- the output overlay
#: factory (R11 repayment verb: the shell injects the screen class; the
#: flow only sequences it behind ``push_overlay``).
type OutputScreenFactory = Callable[[str, str, int], Screen[None]]


class ShellFlows:
    """Runs shell commands and the font installer, reporting on the UI."""

    def __init__(
        self,
        spawn: SpawnFn,
        session: EditorSession,
        workspace: Workspace,
        prompt_active_mode: PromptModeFn,
        prompt_idle: Callable[[], None],
        prompt_activate_shell: PromptActivateShellFn,
        output_screen: OutputScreenFactory,
        message: MessageFn,
        mounted: StateQuery,
        focus_editor: Callable[[], None],
        refresh: Callable[[], None],
        push_overlay: OverlayPusher,
    ) -> None:
        self._spawn = spawn
        self.session = session
        self.workspace = workspace
        # Prompt verbs injected by the shell (R11 repayment): the flow
        # queries the mode, idles the bar and opens the shell prompt
        # without holding the widget handle.
        self._prompt_mode = prompt_active_mode
        self._prompt_idle = prompt_idle
        self._prompt_activate_shell = prompt_activate_shell
        self._output_screen = output_screen
        self._message = message
        self._mounted = mounted
        self._focus_editor = focus_editor
        self._refresh = refresh
        self._push_overlay = push_overlay

    def run(self, command: str, show_output: bool = True) -> ShellResult | None:
        """Run a shell command synchronously and capture its output.

        Blocking: used by the (synchronous) extension API.  Interactive
        callers go through :meth:`run_later` so the TUI stays responsive
        while the command runs.
        """
        command = command.strip()
        if not command:
            return None
        cwd = self._cwd()
        result = run_shell(command, cwd=cwd)
        if show_output and self._mounted():
            self._show_result(command, result, cwd)
        return result

    def run_later(self, command: str) -> None:
        """Schedule a non-blocking shell run from a sync handler."""
        command = command.strip()
        if not command:
            return
        # the prompt bar stays in its active mode until a command messages
        # back; the background job only reports when it finishes, so close
        # the prompt up front (otherwise focus vanishes when it hides)
        if self._prompt_mode() in ("shell", "command"):
            self._prompt_idle()
            self._focus_editor()
            self._refresh()
        self._spawn(
            partial(self.run_async, command),
            group="shell", exclusive=False, exit_on_error=False,
        )

    def open_prompt(self) -> None:
        """Open the shell prompt (``:!`` / F2)."""
        self._prompt_activate_shell(self.run_later)

    async def run_async(
        self, command: str, show_output: bool = True
    ) -> ShellResult | None:
        """Run a shell command in a worker thread (UI keeps responding)."""
        command = command.strip()
        if not command:
            return None
        cwd = self._cwd()
        self._message(f"running: {command}", "info")
        result = await asyncio.to_thread(run_shell, command, cwd=cwd)
        if show_output and self._mounted():
            self._show_result(command, result, cwd)
        return result

    def _cwd(self) -> Path:
        """The working directory for shell commands (workspace / file / cwd)."""
        doc = self.session.doc
        return shell_cwd(
            self.workspace.root,
            doc.path.parent if doc.path is not None else None,
        )

    def _show_result(self, command: str, result: ShellResult, cwd: Path) -> None:
        """Show a finished command's output on the full-screen overlay."""
        body = (
            f"(cwd: {cwd} · {shell_name()})\n\n"
            f"{result.output or '(no output)'}"
        )
        self._push_overlay(
            self._output_screen(f"$ {command}", body, result.returncode)
        )

    def install_font(self) -> None:
        """``:font``: install the bundled Nerd Font (off the event loop)."""
        # registry lookups / font registration touch subprocess and would
        # freeze the TUI on some systems; run off the event loop
        self._message("checking Nerd Font…", "info")
        self._spawn(
            self._font_async, group="font",
            exclusive=True, exit_on_error=False,
        )

    async def _font_async(self) -> None:
        """Install the font in a worker thread, then report the outcome."""
        try:
            status = await asyncio.to_thread(fonts.ensure_font)
        except Exception as exc:  # noqa: BLE001 - report instead of dying silently
            # The worker is spawned with exit_on_error=False, so an escaping
            # exception would vanish and leave the "checking…" message up.
            log.warning("font setup failed: %s", exc)
            if self._mounted():
                self._message(f"font setup failed: {exc}", "error")
            return
        if self._mounted():
            self._message(
                status.detail or ("Nerd Font ready" if status.has_nerd_font
                                  else "font setup failed"),
                "ok" if status.has_nerd_font else "error",
            )
