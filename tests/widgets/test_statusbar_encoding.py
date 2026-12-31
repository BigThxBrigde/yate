"""L2 status-bar encoding and line-ending indicator (file encoding wave-2 plan-c).

Tests construct a fresh, unmounted ``StatusBar`` over the concrete
collaborators of a running ``YateApp`` status bar (the pattern
``tests/widgets/test_git_statusbar.py`` uses) and assert on ``bar.render()`` text.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path

import pytest

from yate.app import YateApp
from yate.editor_core import Document
from yate.editor_components.statusbar import StatusBar


def _target(tmp_path: Path, name: str, raw: bytes) -> Path:
    """A scratch file with exact bytes for a ``YateApp`` target."""
    path = tmp_path / name
    path.write_bytes(raw)
    return path


async def _rendered(
    target: Path, tweak: Callable[[StatusBar], None] | None = None
) -> str:
    """Render a standalone status bar over *target* after applying *tweak*."""
    app = YateApp(target=target)
    async with app.run_test(size=(160, 24)) as pilot:
        await pilot.pause()
        real = app.editor.status_bar
        bar = StatusBar(real.session, real.lsp, real.keymaps, real.prompt)
        bar.refresh_status()
        if tweak is not None:
            tweak(bar)
            bar.refresh_status()
        return str(bar.render())


def test_statusbar_shows_crlf_for_pure_crlf_document(tmp_path: Path) -> None:
    """A pure CRLF file paints ``CRLF`` alongside its decoded encoding."""

    async def scenario() -> None:
        target = _target(tmp_path, "crlf.txt", b"alpha\r\nbeta\r\n")
        rendered = await _rendered(target)
        assert "CRLF" in rendered
        assert "utf-8" in rendered

    asyncio.run(scenario())


def test_statusbar_shows_lf_for_pure_lf_document(tmp_path: Path) -> None:
    """A pure LF file paints ``LF`` and never ``MIXED``."""

    async def scenario() -> None:
        target = _target(tmp_path, "lf.txt", b"alpha\nbeta\n")
        rendered = await _rendered(target)
        assert "LF" in rendered
        assert "CRLF" not in rendered
        assert "MIXED" not in rendered

    asyncio.run(scenario())


def test_statusbar_shows_mixed_for_mixed_eol_document(tmp_path: Path) -> None:
    """A file mixing CRLF and LF paints ``MIXED``."""

    async def scenario() -> None:
        target = _target(tmp_path, "mixed.txt", b"alpha\r\nbeta\ngamma\r\n")
        rendered = await _rendered(target)
        assert "MIXED" in rendered

    asyncio.run(scenario())


def test_statusbar_shows_cr_for_cr_only_document(tmp_path: Path) -> None:
    """A legacy CR-only file paints ``CR``."""

    async def scenario() -> None:
        target = _target(tmp_path, "cr.txt", b"alpha\rbeta\r")
        rendered = await _rendered(target)
        assert "· CR" in rendered
        assert "CRLF" not in rendered
        assert "MIXED" not in rendered

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("encoding", "raw"),
    [
        ("utf-8-sig", b"\xef\xbb\xbf" + "hello\n".encode("utf-8")),
        ("utf-16-le", b"\xff\xfe" + "hello\n".encode("utf-16-le")),
        ("gbk", "中文\n".encode("gbk")),
    ],
)
def test_statusbar_shows_decoded_encoding_name(
    tmp_path: Path, encoding: str, raw: bytes
) -> None:
    """The decoded canonical encoding name appears in the rendered bar."""

    async def scenario() -> None:
        target = _target(tmp_path, f"{encoding}.txt", raw)
        rendered = await _rendered(target)
        assert encoding in rendered

    asyncio.run(scenario())


def test_statusbar_refreshes_when_eol_or_encoding_changes(
    tmp_path: Path,
) -> None:
    """EOL changes enter the fingerprint and force a repaint."""

    async def scenario() -> None:
        target = _target(tmp_path, "switch.txt", b"alpha\n")
        app = YateApp(target=target)
        async with app.run_test(size=(160, 24)) as pilot:
            await pilot.pause()
            real = app.editor.status_bar
            bar = StatusBar(real.session, real.lsp, real.keymaps, real.prompt)
            doc: Document = bar.session.doc
            doc.eol = "\r\n"
            doc.eol_mixed = False
            bar.refresh_status()
            first = str(bar.render())
            assert "CRLF" in first
            doc.eol = "\n"
            bar.refresh_status()
            second = str(bar.render())
            assert "· LF" in second
            assert "CRLF" not in second

    asyncio.run(scenario())


def test_statusbar_follows_real_set_commands(tmp_path: Path) -> None:
    """Real :set fileformat / :set fileencoding dispatch repaints the bar."""

    async def scenario() -> None:
        target = _target(tmp_path, "live.txt", b"alpha\nbeta\n")
        app = YateApp(target=target)
        async with app.run_test(size=(160, 24)) as pilot:
            await pilot.pause()
            bar = app.editor.status_bar
            entry = app.editor.commands.get("set")
            assert entry is not None
            assert "· LF" in str(bar.render())
            entry.func("fileformat=CRLF")
            assert "· CRLF" in str(bar.render())
            entry.func("fileencoding=utf-16-le")
            assert "utf-16-le" in str(bar.render())

    asyncio.run(scenario())
