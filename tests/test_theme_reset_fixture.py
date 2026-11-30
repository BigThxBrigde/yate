"""Pin the conftest autouse theme-state reset (worker-parallel isolation).

``yate.editor_components.theme`` keeps the active theme in module globals, so
a test that switches themes would otherwise leak into every later test of the
same xdist worker whenever the autouse ``reset_theme_state`` fixture in
``conftest.py`` stops restoring the default after every test.  Three layers
pin that after M14 / D-16:

* the fixture's own teardown half is driven as a generator: deleting the
  reset call from ``reset_theme_state`` turns this red in every mode;
* a two-test pair asserts the real ordering -- a theme leaked by the test
  above is gone when the next one starts.  Under ``--dist load`` the pair
  may land on separate workers, where the second assertion degrades to the
  harmless "worker starts pristine" check, never a false red;
* the subscriber-list reset is observed through the public surface (a
  dropped listener misses the next broadcast) instead of poking the private
  ``theme._listeners`` global.
"""

# _theme_state_teardown is the module-private seam the fixture delegates to
# (pytest 9 forbids calling fixtures directly, m24; the wiring test below
# therefore advances the fixture's *original* generator -- its declared
# _fixture_function -- one step past its yield: introspection, not a
# fixture call).
# pyright: reportPrivateUsage=false

from __future__ import annotations

import pytest
from conftest import _theme_state_teardown, reset_theme_state
from yate.editor_components import theme


def test_theme_state_is_reset_after_each_test() -> None:
    """Switch themes, then verify the teardown helper undid it."""
    seen: list[int] = []
    theme.subscribe(lambda: seen.append(1))
    theme.set_theme("latte")
    assert theme.active().name == "latte"
    assert seen == [1]
    # Drive the teardown exactly as the fixture does after this test body:
    # listeners cleared first, then the default restored (unbroadcast).
    _theme_state_teardown()
    assert theme.active().name == theme.DEFAULT_THEME
    # Public sentinel for the cleared subscriber list (D-16): a dropped
    # listener cannot receive the next broadcast.
    theme.set_theme("latte")
    assert seen == [1]


def test_fixture_teardown_half_restores_the_theme() -> None:
    """The real fixture's teardown half restores the theme (M14 wiring pin).

    Driving ``reset_theme_state`` one step past its yield is exactly what
    pytest runs in teardown; deleting the helper call from the fixture body
    turns this red even when xdist splits the ordering pair below across
    workers.
    """
    theme.set_theme("latte")
    assert theme.active().name == "latte"
    teardown = reset_theme_state._fixture_function()
    next(teardown)  # setup half: nothing runs before the yield
    with pytest.raises(StopIteration):
        next(teardown)  # teardown half: the fixture's own reset
    assert theme.active().name == theme.DEFAULT_THEME


def test_pair_a_theme_switch_leaks_until_teardown() -> None:
    """Test A of the ordering pair: leak a non-default theme (M14)."""
    theme.set_theme("latte")
    assert theme.active().name == "latte"


def test_pair_b_autouse_fixture_reset_the_leak() -> None:
    """Test B of the ordering pair: the autouse fixture undid A's leak.

    When both tests share a worker this asserts the real ordering -- the
    leak from the test above was restored before this one started.  Under
    ``--dist load`` the pair may land on separate workers; then this
    process never leaked and the default-theme assertion still holds, so
    the pair can never produce a false red.
    """
    assert theme.active().name == theme.DEFAULT_THEME
