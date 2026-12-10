"""Per-scenario user-home isolation for the smoke harness.

Yate resolves the per-user root (``~/.yate``) through ``Path.home()``, so a
smoke scenario would otherwise read and write the runner's real user state --
session persistence (``~/.yate/data/sessions/default.json``) saved by one
scenario is restored by the next, and user rc/themes/extensions leak into
runs.  :func:`isolated_home` mirrors tests/conftest.py's autouse
``isolated_home`` fixture for the in-process harness instead.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def isolated_home(home: Path) -> Generator[None]:
    """Redirect home (Path.home + USERPROFILE/HOME) for one scenario.

    *home* must live OUTSIDE the scenario workspace directory (scenarios
    assert on its directory listings); the runner passes a sibling scratch
    path.  Nothing survives across scenarios.
    """
    home.mkdir(parents=True, exist_ok=True)

    def _fake_home(cls: type[Path]) -> Path:
        return home

    saved_home = Path.home
    saved_userprofile = os.environ.get("USERPROFILE")
    saved_home_env = os.environ.get("HOME")
    setattr(Path, "home", classmethod(_fake_home))
    os.environ["USERPROFILE"] = str(home)
    os.environ["HOME"] = str(home)
    try:
        yield
    finally:
        setattr(Path, "home", saved_home)
        if saved_userprofile is None:
            os.environ.pop("USERPROFILE", None)
        else:
            os.environ["USERPROFILE"] = saved_userprofile
        if saved_home_env is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = saved_home_env
