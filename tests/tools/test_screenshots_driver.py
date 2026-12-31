"""Regression tests for the screenshot driver's subprocess timeout (m21).

Pins review finding m21 only: the ``fontTools.subset`` subprocess carries a
wall-clock timeout, and the post-processing steps (``scrub_svg`` /
``embed_icon_font``) run inside the awaited ``wait_for`` budget instead of
after it -- a hung font subsetting subprocess previously stalled the
screenshot tool indefinitely.
"""

# embed_icon_font's subprocess boundary and _run_one's post-processing
# timing are the contracts under test (module-private seams, same convention
# tests/tools/test_screenshots_tool.py uses).
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from tools.screenshots import driver
from tools.screenshots import __main__ as screenshots_main
from tools.screenshots.scenarios import Scenario


@pytest.fixture
def svg_with_icon_glyphs(tmp_path: Path) -> Path:
    """An SVG whose style block contains a private-use-area icon glyph."""
    path = tmp_path / "probe.svg"
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg">\n'
        "<style>text { font-family: mono; }</style>\n"
        f"<text>\ue0b0</text>\n"
        "</svg>\n",
        encoding="utf-8",
    )
    return path


def test_embed_icon_font_bounds_the_font_subset_subprocess(
    monkeypatch: pytest.MonkeyPatch, svg_with_icon_glyphs: Path
) -> None:
    """The fontTools.subset call carries a timeout (m21)."""
    captured: dict[str, Any] = {}

    def fake_run(args: list[str], **kwargs: Any) -> Any:
        captured.update(kwargs)
        captured["args"] = args
        return type("Proc", (), {"returncode": 1, "stderr": b"stubbed"})()

    monkeypatch.setattr(driver.subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match="font subset failed"):
        driver.embed_icon_font(svg_with_icon_glyphs)

    assert captured.get("timeout") == driver._FONT_SUBSET_TIMEOUT_S
    assert any("fontTools.subset" == part for part in captured["args"])


def test_scrub_and_embed_run_inside_the_wait_for_budget(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Post-processing is awaited inside _run_one's timeout (m21).

    Behavioural replacement for the old source-text pin: the seams record
    their real call order, and a tiny budget with a blocked embed proves the
    steps share the ``wait_for`` -- a regression that moves them after it
    turns this red without any real sleep.
    """
    svg = tmp_path / "probe.svg"
    order: list[str] = []

    async def fake_driver(path: Path, fixtures: Path) -> None:
        order.append("driver")
        path.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg"></svg>\n', encoding="utf-8"
        )

    def fake_scrub(path: Path) -> None:
        order.append("scrub")

    def fake_embed(path: Path) -> None:
        order.append("embed")

    monkeypatch.setattr(screenshots_main, "scrub_svg", fake_scrub)
    monkeypatch.setattr(screenshots_main, "embed_icon_font", fake_embed)
    scenario = Scenario(
        name="probe",
        title_en="probe",
        title_zh="探针",
        desc_en="probe",
        desc_zh="探针",
        size=(80, 24),
        driver=fake_driver,
    )

    screenshots_main._run_one(scenario, svg)
    assert order == ["driver", "scrub", "embed"]

    # Containment: with a tiny budget, a post-processing step that never
    # finishes must raise TimeoutError -- it is awaited inside the wait_for,
    # not after it.  The step is made loop-native through a to_thread spy,
    # so cancellation is clean and no real sleep is involved.
    async def fake_to_thread(fn: Any, *args: Any) -> None:
        order.append("scrub" if fn is fake_scrub else "embed")
        if fn is fake_embed:
            await asyncio.sleep(3600)

    monkeypatch.setattr(asyncio, "to_thread", fake_to_thread)
    monkeypatch.setattr(screenshots_main, "_PILOT_TIMEOUT_S", 0.05)
    order.clear()
    with pytest.raises(asyncio.TimeoutError):
        screenshots_main._run_one(scenario, svg)
    assert order == ["driver", "scrub", "embed"]
