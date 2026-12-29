"""A file backed :class:`~yate.editor_core.buffer.TextBuffer`."""

from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import tempfile
from pathlib import Path

from yate.editor_core.buffer import BufferReadOnlyError, TextBuffer
from yate.editor_core.chunked import CHUNK_SIZE, ChunkedTextFile
from yate.editor_core.encoding import analyze_eol, decode_bytes, encode_text, line_endings

#: Bytes read from the file head for the chunked-open EOL probe (64 KiB,
#: the encoding probe size used by :mod:`yate.editor_core.chunked`).
_EOL_PROBE_BYTES: int = 65_536


def _current_umask() -> int:
    """The process umask, read without leaving it changed."""
    value = os.umask(0)
    os.umask(value)
    return value


def _stat_fingerprint(path: Path) -> tuple[float, int] | None:
    """Return the (mtime, size) fingerprint of *path*; ``None`` on OSError.

    The pair is the on-disk identity the watcher compares against -- the
    same (mtime, size) shape the hex view's write-back gate uses.  A
    vanished or unreadable file reads as ``None`` (nothing to watch yet).
    """
    try:
        stat = path.stat()
    except OSError:
        return None
    return (stat.st_mtime, stat.st_size)


def _apply_trailing_whitespace(text: str) -> str:
    """Strip trailing spaces and tabs from each LF-separated line of *text*."""
    return "\n".join(line.rstrip(" \t") for line in text.split("\n"))


def _apply_final_newline(text: str, insert: bool) -> str:
    """Ensure *text* ends with exactly one newline, or with none."""
    if insert:
        return text.rstrip("\n") + "\n"
    return text.rstrip("\n")


class Document:
    """A :class:`TextBuffer` paired with a file path and persistence."""

    _uid_counter: int = 0

    def __init__(
        self,
        path: Path | str | None = None,
        buffer: TextBuffer | None = None,
        *,
        encoding: str = "utf-8",
        chunked: ChunkedTextFile | None = None,
    ) -> None:
        Document._uid_counter += 1
        self.uid: int = Document._uid_counter
        self._path: Path | None = Path(path) if path is not None else None
        # Memoized ``Path.resolve()`` of the current *path* (see
        # :attr:`resolved_path`); the ``path`` setter invalidates it.
        self._resolved: Path | None = None
        self.buffer: TextBuffer = buffer or TextBuffer()
        self.encoding = encoding
        # Chunked-file reader for very large files (``None`` = a plain,
        # fully loaded document).  Chunked documents carry a locked buffer
        # filled progressively by the chunked flows; see :meth:`open_chunked`
        # and :meth:`promote_to_full`.
        self.chunked: ChunkedTextFile | None = chunked
        # Explicit read-only *intent* (``-R`` / ``:set readonly=``).
        # :meth:`open_chunked` *forces* the buffer read-only as a structural
        # guard -- placeholder content must never reach the writer -- which
        # is not user intent; :meth:`promote_to_full` restores editability
        # unless this flag says a session lock asked for read-only.
        self.read_only_pinned: bool = False
        # Dominant line ending of the file as opened (``\r\n`` / ``\n`` /
        # ``\r``); ``save()`` converts the buffer's LF newlines back to it.
        # New buffers keep LF.  See :meth:`open` and :meth:`_analyze_eol`.
        self.eol: str = "\n"
        # Whether the file as opened mixed two or more line-ending kinds;
        # the status bar shows MIXED until :set fileformat selects one.
        self.eol_mixed: bool = False
        # Per-line EOLs captured on opening a mixed-EOL file, used only by
        # save() while the buffer is unmodified so the original bytes survive
        # a no-op save.  Cleared on edit-driven save or explicit EOL change.
        self._original_eols: tuple[str, ...] | None = None
        # Manual syntax/filetype override (`:set filetype=...`); ``None``
        # means the type is detected from the path suffix.
        self.filetype_override: str | None = None
        # Buffer edit count at the last save.  ``modified`` compares the
        # O(1) counter only: every content commit bumps the counter and
        # undo/redo move it back exactly (a coalesced step records the
        # number of folded commits as its weight), so the counter alone
        # decides dirtiness -- no line-list fallback needed.
        self._saved_edits = self.buffer.content_edits
        # Memoized ``modified`` verdict, keyed on the buffer's edit counter:
        # ``(edits at query time, verdict)``.  ``save()`` clears it (the
        # baseline moves); undo/redo rewinds the counter, which simply misses
        # the cache and recomputes, so a stale verdict can never be served.
        self._modified_cache: tuple[int, bool] | None = None
        # On-disk fingerprint (mtime, size) of the file as last read or
        # written by this document.  Captured *before* every disk read
        # (open/chunked/reload) and advanced *after* every successful write
        # (save), so yate's own saves never read as external changes (the
        # hex view's write_hex_edits post-write fingerprint contract).
        # ``None`` = no disk state yet (unnamed buffer, or a path with no
        # file behind it -- the watcher skips documents without a baseline).
        self.fingerprint: tuple[float, int] | None = None
        # Per-file EditorConfig save/display policies resolved at open time;
        # ``None`` / ``()`` means no matching config, keeping legacy behaviour.
        self.trim_trailing_whitespace: bool | None = None
        self.insert_final_newline: bool | None = None
        self.max_line_length: int | None = None

    # ------------------------------------------------------------- factories

    @classmethod
    def open(cls, path: Path | str) -> Document:
        """Load *path* from disk, sniffing the encoding on failure."""
        p = Path(path)
        fingerprint = _stat_fingerprint(p)
        raw = p.read_bytes()
        text, encoding = cls._decode(raw)
        # Remember the file's dominant line ending (and whether endings are
        # mixed), then normalize: the buffer always works with LF, and
        # saving converts back to the recorded EOL (see save()), so a CRLF
        # file from Windows stays CRLF.
        eol, mixed = cls._analyze_eol(text)
        original_eols = line_endings(text) if mixed else None
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        doc = cls(p, TextBuffer(text), encoding=encoding)
        doc.eol = eol
        doc.eol_mixed = mixed
        doc._original_eols = original_eols
        doc.fingerprint = fingerprint
        doc.buffer.move_doc_start()
        return doc

    @classmethod
    async def open_async(cls, path: Path | str) -> Document:
        """Off-loop variant of :meth:`open` (file read runs in a thread)."""
        return await asyncio.to_thread(cls.open, path)

    @classmethod
    def open_chunked(
        cls, path: Path | str, chunk_size: int = CHUNK_SIZE
    ) -> Document:
        """Open *path* as a locked, progressively filled chunked document.

        The buffer starts as empty placeholders (``locked`` /
        ``read_only``): the first chunk and later rows are filled by
        :class:`~yate.flows.chunked_flows.ChunkedFlows` (first chunk on
        attach, the rest on demand as rows render).  Raises
        :class:`ChunkedFallback` when the file cannot be chunk-aligned
        (CR-only line endings); the caller falls back to :meth:`open`.
        The recorded ``eol`` comes from the file-head probe (the dominant
        ending of the first block, same semantics as :meth:`open`'s
        whole-file count on every file that fits one probe).
        """
        p = Path(path)
        fingerprint = _stat_fingerprint(p)
        chunked_file = ChunkedTextFile(p, chunk_size)
        doc = cls(p, TextBuffer(), encoding=chunked_file.encoding,
                  chunked=chunked_file)
        doc.buffer.locked = True
        doc.buffer.read_only = True
        with p.open("rb") as handle:
            probe = handle.read(_EOL_PROBE_BYTES)
        text, _ = cls._decode(probe)
        eol, mixed = cls._analyze_eol(text)
        doc.eol = eol
        doc.eol_mixed = mixed
        doc._original_eols = line_endings(text) if mixed else None
        doc.fingerprint = fingerprint
        doc.buffer.move_doc_start()
        return doc

    @staticmethod
    def _decode(raw: bytes) -> tuple[str, str]:
        """Decode *raw* via the shared L0 encoding detector."""
        return decode_bytes(raw)

    @staticmethod
    def _analyze_eol(text: str) -> tuple[str, bool]:
        """Return ``(dominant_eol, mixed)`` of *text* via the shared detector."""
        return analyze_eol(text)

    def set_eol(self, eol: str) -> None:
        """Select the line ending used by the next save (``:set fileformat``).

        Clears the mixed-EOL indicator and any recorded per-line endings so
        an explicit format choice takes effect even on an unmodified buffer.
        """
        self.eol = eol
        self.eol_mixed = False
        self._original_eols = None

    # ------------------------------------------------------------ properties

    @property
    def modified(self) -> bool:
        """Whether the buffer differs from the last saved state.

        The verdict is memoized on the buffer's edit counter: an unchanged
        counter (the status bar queries this once per keystroke) returns the
        cached verdict in O(1).  A counter that moved -- forward on edits,
        backward on undo -- recomputes from the saved edit counter, which is
        exact: undo/redo restore the counter to its pre-edit value (the
        counter decrement is the folded commit weight), so
        ``edits == saved`` iff the text was brought back to the saved state.
        """
        edits = self.buffer.content_edits
        cached = self._modified_cache
        if cached is not None and cached[0] == edits:
            return cached[1]
        verdict = edits != self._saved_edits
        self._modified_cache = (edits, verdict)
        return verdict

    @property
    def path(self) -> Path | None:
        """The file this document is bound to (``None`` = unnamed scratch)."""
        return self._path

    @path.setter
    def path(self, value: Path | None) -> None:
        self._path = value
        self._resolved = None
        # A retargeted chunked document must read its remaining chunks from
        # the new location, not the pre-rename path still held by the
        # chunked source.
        if self.chunked is not None and value is not None:
            self.chunked.path = value

    @property
    def resolved_path(self) -> Path | None:
        """``path`` fully resolved, computed once per path value.

        :class:`~yate.session.EditorSession` compares documents by resolved
        path on every open / retarget / close-under; resolving is a syscall
        chain, so the result is memoized and invalidated by the
        :attr:`path` setter (e.g. a retarget or save-as).
        """
        if self._path is not None and self._resolved is None:
            self._resolved = self._path.resolve()
        return self._resolved

    @property
    def name(self) -> str:
        """Return the file name, or ``[no name]`` for an unsaved document."""
        return self.path.name if self.path is not None else "[no name]"

    @property
    def filetype(self) -> str:
        """Effective type (extension-key form, e.g. ``py``).

        A manual override set via ``:set filetype=`` wins; otherwise the type
        is detected from the path suffix.
        """
        if self.filetype_override is not None:
            return self.filetype_override
        if self.path is None:
            return "plaintext"
        suffix = self.path.suffix.lower().lstrip(".")
        return suffix or "plaintext"

    @property
    def display_path(self) -> str:
        """Return the full path as text, or ``[no name]`` for an unsaved document."""
        return str(self.path) if self.path is not None else "[no name]"

    # -------------------------------------------------------------- persist

    def promote_to_full(self) -> None:
        """Replace a chunked document with a fully loaded editable buffer.

        No-op for plain documents.  The whole file is re-read through
        :meth:`open` (same decode/EOL path), so the promoted buffer
        matches the disk contents exactly and editing is unlocked; the
        indentation options carried by the locked buffer are preserved.
        The structural read-only guard of the chunked buffer is *not*
        carried over (that would make promotion useless); an explicit
        session lock -- recorded as :attr:`read_only_pinned` by ``-R`` or
        ``:set readonly=`` -- keeps the promoted buffer read-only.
        """
        path = self.path
        if self.chunked is None or path is None:
            return
        old = self.buffer
        full = Document.open(path)
        buf = full.buffer
        buf.tab_width = old.tab_width
        buf.use_spaces = old.use_spaces
        buf.read_only = self.read_only_pinned
        self.buffer = buf
        self.encoding = full.encoding
        self.eol = full.eol
        self.eol_mixed = full.eol_mixed
        self._original_eols = full._original_eols
        self.fingerprint = full.fingerprint
        self.chunked = None
        self._saved_edits = buf.content_edits
        self._modified_cache = None

    def reload(self) -> None:
        """Re-read *path* from disk into this document (local edits lost).

        The whole file goes through :meth:`open` (same decode/EOL/normal
        pipeline), then the fresh buffer is swapped in place -- the
        :meth:`promote_to_full` preservation shape: indent options carried
        over, the explicit read-only intent (:attr:`read_only_pinned`)
        restored onto the new buffer, the cursor clamped into the new
        bounds (a stale selection anchor is dropped).  ``modified`` is
        ``False`` afterwards (the saved-edit baseline moves to the re-read
        state) and :attr:`fingerprint` advances to the re-read stat.
        Raises ``OSError`` when the file cannot be read (the caller
        reports it) and ``RuntimeError`` for chunked documents (no
        editable full buffer to rebuild; the watcher only prompts those).
        """
        if self.chunked is not None:
            raise RuntimeError(
                "cannot reload a chunked document; promote it with :fullload first"
            )
        path = self.path
        if path is None:
            raise ValueError("cannot reload a document without a path")
        old = self.buffer
        row, col = old.cursor
        full = Document.open(path)
        buf = full.buffer
        buf.tab_width = old.tab_width
        buf.use_spaces = old.use_spaces
        buf.read_only = self.read_only_pinned
        # Clamp the cursor into the new buffer's bounds; set_cursor drops
        # the selection anchor (stale spans of the replaced content).
        clamped_row = min(row, buf.line_count - 1)
        clamped_col = min(col, len(buf.lines[clamped_row]))
        buf.set_cursor((clamped_row, clamped_col))
        self.buffer = buf
        self.encoding = full.encoding
        self.eol = full.eol
        self.eol_mixed = full.eol_mixed
        self._original_eols = full._original_eols
        self.fingerprint = full.fingerprint
        self._saved_edits = buf.content_edits
        self._modified_cache = None

    def save(self, path: Path | str | None = None) -> Path:
        """Write the buffer to disk and clear the modified flag.

        The write is atomic: the encoded text lands in a sibling temporary
        file first and then replaces the target in one ``os.replace`` call,
        so a crash (or a full disk) mid-write can never destroy the previous
        on-disk contents.  Encoding also happens before anything is written,
        so an unencodable character still leaves the file untouched.  The
        BOM required by *encoding* (UTF-8 BOM or UTF-16 LE/BE) is prefixed
        by :func:`~yate.editor_core.encoding.encode_text`.

        Line endings follow the file's original dominant EOL, recorded when
        :meth:`open` loaded it (CRLF / LF / CR; brand-new buffers keep LF):
        the buffer works in LF internally and ``save`` converts on the way
        out, so a Windows CRLF file round-trips as CRLF.  The recorded EOL
        is the one detected at open time -- re-rolling the file to different
        line endings externally between open and save does not change what
        the next save writes.

        ``os.replace`` swaps the inode, so the target's permission bits (and,
        where the platform exposes them, its extended attributes -- which is
        how POSIX ACLs are carried) are copied onto the temporary file first;
        without that a restricted mode such as ``0600`` would come back as the
        process umask.  A brand-new file instead lands with the umask default
        (usually ``0644``), like any other tool writes it.  The timestamps are
        deliberately *not* inherited: the saved file must look freshly written
        to build tools and file watchers.

        The replacement targets the *path*: a symbolic link is swapped for a
        regular file (no write-through), and other hard links to the previous
        inode keep the old contents.  On Windows the swap needs the target to
        be share-deletable by whoever holds it open, so a scanner or preview
        holding a non-shared handle makes the save fail with
        ``PermissionError`` -- the previous contents survive.

        Returns the path that was written.
        """
        # Defensive guard: a chunked document is read-only until promoted
        # (:fullload); its placeholder buffer must never reach the writer.
        if self.chunked is not None:
            raise RuntimeError(
                "cannot save a chunked document; promote it with :fullload first"
            )
        # L0 guard: the read-only flag is enforced at every write boundary,
        # so extensions cannot bypass it via ``api.doc.save()``.  Deliberate
        # persistence goes through :saveas, which lifts the flag first.
        if self.buffer.read_only:
            raise BufferReadOnlyError("buffer is read-only")
        # The recorded path only advances after a successful write: a failed
        # save-as must leave the document still bound to its previous path.
        target = Path(path) if path is not None else self.path
        if target is None:
            raise ValueError("cannot save a document without a path")
        text = self.buffer.get_text()
        # EditorConfig save policies apply to written bytes only; the buffer
        # itself and its edit baseline stay untouched.
        if self.trim_trailing_whitespace is True:
            text = _apply_trailing_whitespace(text)
        if self.insert_final_newline is True:
            text = _apply_final_newline(text, True)
        elif self.insert_final_newline is False:
            text = _apply_final_newline(text, False)
        # Write back with the EOL recorded at open time (new buffers default
        # to LF): the buffer works in LF, so CRLF/CR files convert on the
        # way out.  See the ``eol`` attribute for the detection boundary.
        # An unmodified mixed-EOL file reproduces its original per-line
        # endings so a no-op save stays byte for byte identical; any edit or
        # explicit :set fileformat falls back to the single dominant EOL.
        # Save policies may change the line count, in which case per-line EOL
        # replay no longer aligns and the dominant EOL is used instead.
        original = self._original_eols
        # Split at most once, and only when the replay branch can consume
        # the result: modified documents and fresh files must not pay for a
        # full split whose output is discarded.
        lines: list[str] | None = None
        if original is not None and not self.modified:
            lines = text.split("\n")
        if lines is not None and original is not None and len(original) == len(lines):
            text = "".join(line + eol for line, eol in zip(lines, original))
        elif self.eol != "\n":
            text = text.replace("\n", self.eol)
        data = encode_text(text, self.encoding)
        # A unique sibling temp file avoids collisions between concurrent
        # saves; mkstemp creates it owner-only, which is fixed up below.
        fd, tmp_name = tempfile.mkstemp(
            dir=target.parent, prefix=target.name + ".yate-tmp-"
        )
        tmp = Path(tmp_name)
        try:
            # ``fdopen`` takes ownership of ``fd``: the sentinel keeps the
            # error path from closing a descriptor the handle already owns.
            with os.fdopen(fd, "wb") as fh:
                fd = -1
                fh.write(data)
            if target.exists():
                # Inherit the permission bits and, on POSIX, the xattrs that
                # carry ACLs -- but not the timestamps: a saved file must look
                # freshly written to build tools and file watchers, so put
                # them back to now (copystat copies atime/mtime as well).
                shutil.copystat(target, tmp)
                os.utime(tmp)
            elif os.name == "posix":
                # A new file gets the umask default, not mkstemp's 0600.
                os.chmod(tmp, 0o666 & ~_current_umask())
            os.replace(tmp, target)
        except BaseException:  # noqa: BLE001 - re-raises after best-effort cleanup
            # Wide on purpose: this path only re-raises after a best-effort
            # cleanup, so no failure is ever swallowed.  Cleanup must not
            # replace the original exception either.
            if fd >= 0:
                with contextlib.suppress(OSError):
                    os.close(fd)
            with contextlib.suppress(OSError):
                tmp.unlink(missing_ok=True)
            raise
        self._saved_edits = self.buffer.content_edits
        self._modified_cache = None
        self._original_eols = None
        self.path = target
        self.fingerprint = _stat_fingerprint(target)
        return self.path
