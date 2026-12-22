"""Which-key flow: keymap state translated into panel pushes (L3).

The editor constructs this module with the active :class:`KeymapSet`, a
read-only probe of the vim ``ctrl+w`` chord state, a source of canonical
``ctrl+w`` chord rows (single-sourced in :mod:`yate.flows.window_flows`),
the panel update verbs (R11 repayment: clear / show_entries injected by
the shell), the message line and two constructor-injected
predicates: the ``which_key`` master switch and the ``which_key_auto``
auto-trigger switch.  :meth:`WhichKeyFlows.refresh` recomputes
the panel after every dispatch: pinned full sheet, the auto-trigger gate,
``ctrl+w`` chord, pending-chord candidates, otherwise hidden.  Both predicates are read on
every entry (so a mid-session ``:set`` takes effect on the next refresh);
the master switch short-circuits all branches, while the auto gate sits
after the pinned branch, so pinning is unaffected by the auto switch and
``toggle()`` is constrained by the master switch alone.  The ``ctrl+w``
``on_chord_change`` notification and the per-key ``refresh_ui`` path share
this single decision point.  No rendering here
(the panel owns that) and no App handle (capability injection, issue
IKJB0Q).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from yate.flows import MessageFn, StateQuery
from yate.keymaps.base import ChordEntry
from yate.keymaps.conflicts import find_key_conflicts, format_conflicts
from yate.keymaps.keys import key_name
from yate.keymaps.registry import KeymapSet
from yate.logs import tracing

log = tracing.get_logger(__name__)


#: Predicate over a which-key switch, read on every
#: :meth:`WhichKeyFlows.refresh` / :meth:`WhichKeyFlows.toggle` entry
#: so a mid-session ``:set which_key=off`` takes effect immediately.
#:
#: The two predicates have distinct effects when they return ``False``:
#: the ``which_key`` master predicate short-circuits every refresh
#: branch and makes F9 a no-op (the pinned state is preserved,
#: re-enabling restores it); the ``which_key_auto`` predicate
#: suppresses only the ``ctrl+w`` chord / pending-candidate branches,
#: while ``toggle()`` and the pinned sheet are unaffected.
type EnabledPredicate = Callable[[], bool]

#: ``panel_show(header, entries)`` -- push one which-key grid onto the
#: panel (R11 repayment verb: the flow holds no widget handle; the panel
#: owns the rendering).
type PanelShowFn = Callable[[str, Sequence[ChordEntry]], None]

#: ``panel_clear()`` -- hide the which-key panel.
type PanelClearFn = Callable[[], None]


#: Source of the canonical ctrl+w chord rows; backed by the single-source
#: table in :mod:`yate.flows.window_flows` (``WINDOW_CHORD_TABLE``).
type WindowChordHintsFn = Callable[[], tuple[tuple[str, str], ...]]


def _spec_label(spec: str) -> str:
    """Panel label for one binding spec: raw bytes humanized, else verbatim.

    A raw (non-printable-leading) spec is one chord step and reads through
    :func:`~yate.keymaps.keys.key_name` (``\\x04`` becomes ``<ctrl-d>``);
    a printable spec is a typed sequence shown exactly as written (``dd``),
    which is also the form the candidate matcher compares against.
    """
    first = spec[:1]
    return key_name(spec) if first and not first.isprintable() else spec


class WhichKeyFlows:
    """Drives the which-key panel from the active keymap's state."""

    def __init__(
        self,
        keymaps: KeymapSet,
        window_pending: StateQuery,
        window_chord_hints: WindowChordHintsFn,
        panel_show: PanelShowFn,
        panel_clear: PanelClearFn,
        message: MessageFn,
        which_key_enabled: EnabledPredicate,
        which_key_auto_enabled: EnabledPredicate,
    ) -> None:
        self.keymaps = keymaps
        # Read-only probe: the ctrl+w chord state lives in window_flows.
        self._window_pending = window_pending
        # Canonical ctrl+w chord rows (single source: window_flows' table);
        # the panel entry construction stays local to this module.
        self._window_chord_hints = window_chord_hints
        # Panel verbs injected by the shell (R11 repayment): the flow
        # sequences clear / show, the panel owns the rendering.
        self._panel_show = panel_show
        self._panel_clear = panel_clear
        # Editor-owned message line, injected for user-facing notices.
        self._message = message
        # Master switch predicate (lambda over ``editor.config.which_key``).
        self._enabled = which_key_enabled
        # Auto-trigger switch predicate (lambda over
        # ``editor.config.which_key_auto``); required, no default, so a
        # missing wiring fails loudly at construction time.
        self._auto_enabled = which_key_auto_enabled
        self._pinned = False

    def refresh(self) -> None:
        """Recompute panel visibility after one dispatch (called per key).

        Master-switch short-circuit: with ``which_key = False`` the panel is
        hidden unconditionally (no-op regardless of pending chord / ctrl+w /
        pin state).  The branches are otherwise mutually exclusive,
        first hit wins: the pinned full sheet, the auto-trigger gate (with
        ``which_key_auto = False`` the auto branches -- ``ctrl+w`` chord
        and pending-chord candidates -- hide while the pinned sheet is
        untouched, since the gate sits after the pinned branch), the
        pending ``ctrl+w`` window chord, the pending-chord candidates; with
        none of them the panel hides.
        """
        if not self._enabled():
            self._panel_clear()
            return
        if self._pinned:
            self._panel_show(self.keymaps.name, self._sheet_entries())
            return
        if not self._auto_enabled():
            self._panel_clear()
            return
        if self._window_pending():
            entries = [ChordEntry(k, d) for k, d in self._window_chord_hints()]
            self._panel_show("ctrl+w", tuple(entries))
            return
        if pending := self.keymaps.active.pending_prefix():
            self._panel_show(pending, self._candidates(pending))
            return
        self._panel_clear()

    def toggle(self) -> None:
        """Pin / unpin the full keymap sheet (the <f9> / action entry).

        Master-switch short-circuit: with ``which_key = False`` this is a
        no-op (the pinned state is preserved so re-enabling restores the
        sheet).  The auto-trigger switch does not participate in the
        toggle decision.
        """
        if not self._enabled():
            return
        self._pinned = not self._pinned
        self.refresh()

    def clear(self) -> None:
        """Hide the panel unconditionally (used by ``:set which_key=off``).

        Public entry point so ``commands._apply_which_key`` can hide the
        panel without reaching for ``panel`` (the flow module owns the panel
        reference).
        """
        self._panel_clear()

    def conflicts_report(self) -> str:
        """The :check-keys report body for the active keymap.

        Each keymap carries its own reserved-key set
        (:attr:`~yate.keymaps.base.Keymap.reserved_keys` -- the raw keys its
        hardcoded dispatch branches consume); table-driven keymaps hold an
        empty set and scan duplicates alone.
        """
        conflicts = find_key_conflicts(
            self.keymaps.active, reserved=self.keymaps.active.reserved_keys
        )
        return format_conflicts(self.keymaps.name, conflicts)

    # -------------------------------------------------------------- internals

    def _candidates(self, pending: str) -> list[ChordEntry]:
        """Next-key rows for the chord typed so far (*pending*).

        A pending chord is always printable (registers, counts, operators
        and motion prefixes are typed characters), so a raw-byte spec --
        function keys, control chords -- can never be its continuation and
        never qualifies here; those humanized labels belong to the pinned
        sheet.

        Two sources merge into one grid, table rows first:

        - a binding row qualifies iff *pending* is a literal prefix of the
          spec and the spec is strictly longer
          (``spec.startswith(pending) and len(spec) > len(pending)``) --
          placeholders ``{...}`` only appear after the first character, so
          the literal-prefix test is safe;
        - the active keymap's :meth:`~yate.keymaps.base.Keymap.chord_hints`
          rows describe what its hardcoded branches consume next (an armed
          operator's motions, a find prefix's ``{char}`` follower, ...);
          a table-driven keymap contributes none.

        Rows dedupe on the label (the first occurrence wins), so a table
        entry shadows a hint row with the same label.
        """
        entries: list[ChordEntry] = []
        seen: set[str] = set()
        for binding in self.keymaps.active.bindings:
            spec = binding.key
            if not (spec.startswith(pending) and len(spec) > len(pending)):
                continue
            if spec in seen:
                continue
            seen.add(spec)
            entries.append(
                ChordEntry(spec, binding.description or str(binding.action))
            )
        for label, desc in self.keymaps.active.chord_hints():
            if label not in seen:
                seen.add(label)
                entries.append(ChordEntry(label, desc))
        return entries

    def _sheet_entries(self) -> list[ChordEntry]:
        """The whole binding table grouped by category (pinned sheet).

        Descriptions fall back to ``str(binding.action)`` exactly like the
        HelpScreen, so a description-less binding still reads on the sheet.
        """
        return [
            ChordEntry(
                _spec_label(binding.key),
                binding.description or str(binding.action),
                binding.category,
            )
            for binding in self.keymaps.active.bindings
        ]
