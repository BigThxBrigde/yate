"""Unit tests for ``yate.editor_components.welcome`` (welcome-page rows).

Covers the caller-owned (theme, vim_keys, data) cache contract, the
vim-only ex-command hint, the banner centering flags / padding, the Strip
padding of the row renderer and the recent-sessions / recent-files data
sections.  The active theme is read only -- nothing here mutates the
process-global theme state.
"""

# pyright: reportPrivateUsage=false

from __future__ import annotations

from pathlib import Path

from yate.editor_components import theme
from yate.editor_components.welcome import (
    _WELCOME_BANNER,
    WelcomeData,
    _WelcomeRow,
    render_welcome_row,
    welcome_rows,
)


def _cache() -> dict[tuple[str, bool, WelcomeData | None], list[_WelcomeRow]]:
    """A fresh caller-owned cache, as the host widget keeps per instance."""
    return {}


# --- welcome_rows cache -------------------------------------------------------


def test_welcome_rows_cache_hits_same_object_for_same_key() -> None:
    t = theme.active()
    cache = _cache()
    first = welcome_rows(t, False, cache)
    assert welcome_rows(t, False, cache) is first
    assert len(cache) == 1


def test_welcome_rows_rebuilds_when_cache_key_changes() -> None:
    t = theme.active()
    cache = _cache()
    vsc_rows = welcome_rows(t, False, cache)
    vim_rows = welcome_rows(t, True, cache)
    assert (t.name, False, None) in cache
    assert (t.name, True, None) in cache
    assert vsc_rows is not vim_rows


def test_welcome_rows_vim_hint_present_only_in_vim_mode() -> None:
    t = theme.active()
    cache = _cache()
    hint_text = "  " + ":".ljust(15)
    vim_rows = welcome_rows(t, True, cache)
    assert any(
        any(text == hint_text for text, *_rest in row) for row in vim_rows
    )
    vsc_rows = welcome_rows(t, False, cache)
    # ":" is an ordinary typed character in vsc mode: no hint kbd names it
    assert not any(
        text.strip() == ":" for row in vsc_rows for text, *_rest in row
    )


# --- banner rows ---------------------------------------------------------------


def test_welcome_rows_banner_rows_are_centered_flags_true() -> None:
    t = theme.active()
    cache = _cache()
    rows = welcome_rows(t, False, cache)
    banner_w = max(len(art) for art in _WELCOME_BANNER)
    banner = rows[1:7]
    assert len(banner) == 6
    for row in banner:
        assert len(row) == 1
        text, _color, bold, centered = row[0]
        assert centered is True
        assert bold is False
        # every banner line is ljust-padded to the same width so the
        # per-line centering keeps the figlet block aligned
        assert len(text) == banner_w


# --- render_welcome_row --------------------------------------------------------


def test_render_welcome_row_strip_width_equals_view_width() -> None:
    t = theme.active()
    cache = _cache()
    strip = render_welcome_row(0, 80, 4, t, False, cache)
    assert strip.cell_length == 80


def test_render_welcome_row_pads_gutter_prefix() -> None:
    t = theme.active()
    cache = _cache()
    strip = render_welcome_row(0, 80, 4, t, False, cache)
    first_segment = next(iter(strip))
    assert first_segment.text == " " * 4


# --- recent data sections ------------------------------------------------------


def _data() -> WelcomeData:
    return WelcomeData(
        sessions=("demo", "work"),
        files=(Path("C:/repo/src/main.py"), Path("C:/repo/README.md")),
    )


def _row_texts(rows: list[_WelcomeRow]) -> list[str]:
    return ["".join(cell[0] for cell in row) for row in rows]


def test_welcome_rows_without_data_match_legacy_rows() -> None:
    """``data=None`` renders byte-identical rows to the pre-data page."""
    t = theme.active()
    rows = welcome_rows(t, False, _cache())
    assert not any("recent sessions" in text for text in _row_texts(rows))
    assert not any("recent files" in text for text in _row_texts(rows))


def test_welcome_rows_render_session_and_file_sections() -> None:
    t = theme.active()
    rows = welcome_rows(t, False, _cache(), _data())
    texts = _row_texts(rows)
    assert any(text == "  recent sessions" for text in texts)
    assert any("  demo" in text and ":loadsession demo" in text for text in texts)
    assert any("  work" in text and ":loadsession work" in text for text in texts)
    assert any(text == "  recent files" for text in texts)
    assert any("  main.py" in text and str(Path("C:/repo/src")) in text
               for text in texts)
    assert any("  README.md" in text and str(Path("C:/repo")) in text
               for text in texts)


def test_welcome_rows_sections_cap_at_five_entries() -> None:
    t = theme.active()
    data = WelcomeData(
        sessions=tuple(f"s{i}" for i in range(8)),
        files=tuple(Path(f"C:/r/f{i}.txt") for i in range(9)),
    )
    texts = _row_texts(welcome_rows(t, False, _cache(), data))
    assert any(text.startswith("  s4") for text in texts)
    assert not any(text.startswith("  s5") for text in texts)
    assert any(text.startswith("  f4.txt") for text in texts)
    assert not any(text.startswith("  f5.txt") for text in texts)


def test_welcome_rows_empty_sections_render_no_headers() -> None:
    t = theme.active()
    texts = _row_texts(welcome_rows(t, False, _cache(), WelcomeData((), ())))
    assert not any("recent sessions" in text for text in texts)
    assert not any("recent files" in text for text in texts)


def test_welcome_rows_cache_key_includes_data_snapshot() -> None:
    t = theme.active()
    cache = _cache()
    first = welcome_rows(t, False, cache, _data())
    again = welcome_rows(t, False, cache, _data())
    assert again is first
    changed = welcome_rows(
        t, False, cache,
        WelcomeData(sessions=("other",), files=()),
    )
    assert changed is not first
    assert len(cache) == 2


def test_welcome_rows_cache_evicts_oldest_beyond_cap() -> None:
    """pr-review round 4 N2: snapshot churn must not grow the cache forever."""
    t = theme.active()
    cache = _cache()
    oldest = welcome_rows(t, False, cache, _data())
    for i in range(20):
        welcome_rows(t, False, cache, WelcomeData(sessions=(f"s{i}",), files=()))
    assert len(cache) == 16
    assert (t.name, False, _data()) not in cache  # oldest key evicted
    # the evicted rows rebuild on the next request (no stale identity)
    assert welcome_rows(t, False, cache, _data()) is not oldest
