"""Lupa-backed Lua runtime bridge for ``*.lua`` extension scripts.

This module is the single place in yate that touches the ``lupa`` package:
lupa itself ships no ``py.typed``, so it is imported dynamically through
:func:`importlib.import_module`, and the typeshed ``types-lupa`` stubs (a
``dev`` dependency, present without the optional ``lupa`` extra) provide
the annotation names below.  There is no static ``import lupa`` -- the
``from __future__ import annotations`` lazy annotations make the
``try/except`` import annotation-only, so an installation without lupa
imports this module (and :mod:`yate.services.extensions`) at zero cost,
and only the optional ``yate[lua]`` extra needs the real package.

Shape of the bridge (the library itself lives in
``yate/extensions/_yate.lua``):

* :func:`create_runtime` builds one Lua runtime per extension (scripts are
  isolated from each other), exposes the concrete
  :class:`~yate.services.extensions.ExtensionAPI` object as the ``api``
  global, compiles the bundled Lua API library with the Lua-native
  ``assert(load(source, chunkname))`` and publishes the returned module
  table as ``package.preload["yate"]`` plus the global ``yate``;
* :func:`run_extension` executes a user chunk and mirrors the Python hook
  model across three entry forms, in precedence order: a returned module
  table (``local mod = {} ... return mod`` with ``mod.setup(api)``), an
  explicit global ``setup(api)``, or the legacy top-level-is-setup chunk;
  the unload hook comes from ``mod.teardown`` or the global ``teardown``.

The ``api`` parameter is typed ``object`` on purpose: this module never
calls into it (only Lua code consumes it), so ``object`` is the precise
"opaque handoff" type, not an ``Any`` escape hatch.

Trust model: this is *extension-to-extension isolation*, not a security
sandbox.  The Lua 5.4 standard libraries (``io`` / ``os`` / ``package`` /
``debug``) and the Python bridge stay fully available, and ``.lua`` and
``.py`` extensions are equally fully trusted code (matching the "Trust
model" section of ``yate/docs/extensions.en.md``).
"""

from __future__ import annotations

import importlib
import re
from collections.abc import Callable, Mapping
from typing import cast

# Annotation-only import of the stubbed lupa types (same pattern as the
# tree_sitter backend): the lazy annotations never evaluate these names at
# runtime, so a missing lupa install stays safe.
try:
    from lupa import LuaRuntime
except ImportError:  # pragma: no cover - optional dependency
    pass

#: Lua module name the bundled API library is registered under: every
#: extension runtime can ``require("yate")`` and read the global ``yate``.
_LIBRARY_MODULE: str = "yate"

#: Prefix of the chunkname given to a shared module, e.g. ``=lib.game_engine``.
#: The name part is validated by :data:`_MODULE_NAME_RE` so it is a legal Lua
#: identifier (usable as ``require("<name>")``); chunknames themselves are
#: never interpolated into Lua string literals -- they are passed as values.
_MODULE_CHUNK_PREFIX: str = "lib."

#: A shared module name (``lib/*.lua`` file stem) that is a legal Lua
#: identifier, so scripts can load it with ``require("<name>")``.
_MODULE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

#: Global the chunk source is parked in while Lua-native ``load`` compiles
#: it (cleared right after, so user chunks never see it).
_CHUNK_SOURCE_GLOBAL: str = "_YATE_CHUNK_SOURCE"

#: Global the chunkname is parked in alongside the source; both parking
#: globals are cleared in the ``finally`` of :func:`_compile_chunk`.
_CHUNK_NAME_GLOBAL: str = "_YATE_CHUNK_NAME"

#: Compile expression used by :func:`_compile_chunk` -- a constant string
#: with no interpolation; both operands reach ``load`` as Lua values via
#: the two parking globals above.
_COMPILE_EXPR: str = "assert(load(_YATE_CHUNK_SOURCE, _YATE_CHUNK_NAME))"

#: Lua chunknames (the ``=`` prefix marks a custom name shown in traces);
#: passed to ``load`` as plain string values, never as string-literal text.
_LIBRARY_CHUNK_NAME: str = "=yate.api"
_EXTENSION_CHUNK_NAME: str = "=extension"


def _compile_chunk(
    runtime: LuaRuntime,
    source: str,
    chunkname: str,
) -> Callable[..., object]:
    """Compile a Lua source string into a callable chunk (Lua-native load).

    The source and the chunkname are both parked in globals and read back
    by the constant expression ``assert(load(_YATE_CHUNK_SOURCE,
    _YATE_CHUNK_NAME))`` -- neither is interpolated into Lua text, so any
    chunkname is safe to pass.  ``load`` fails lazily, so ``assert`` turns
    a syntax error into a :class:`lupa.LuaError` naming the chunk.  Both
    parking globals are cleared again in the ``finally`` block, so user
    chunks never observe them.

    The result is always a compiled-and-asserted chunk, i.e. callable; the
    cast only restates that contract over ``LuaRuntime.eval``'s ``object``
    return.
    """
    globals_ = runtime.globals()
    globals_[_CHUNK_SOURCE_GLOBAL] = source
    globals_[_CHUNK_NAME_GLOBAL] = chunkname
    try:
        return cast(Callable[..., object], runtime.eval(_COMPILE_EXPR))
    finally:
        globals_[_CHUNK_SOURCE_GLOBAL] = None  # assigning nil removes it
        globals_[_CHUNK_NAME_GLOBAL] = None


def create_runtime(
    api: object,
    library_source: str,
    modules: Mapping[str, str] | None = None,
) -> LuaRuntime:
    """Create an isolated Lua runtime with the yate API library preloaded.

    Every extension gets its own runtime (scripts cannot see each other's
    globals).  The concrete :class:`~yate.services.extensions.ExtensionAPI`
    object is exposed as the ``api`` global for Lua code to call, and the
    compiled library module table is published twice: as
    ``package.preload["yate"]`` (so ``require("yate")`` works) and as the
    global ``yate``.

    *modules* maps shared Lua module names to their source (the bundled
    ``extensions/lib/*.lua`` files, read by
    :func:`yate.services.extensions.lua.library.lua_module_sources`).  Each is
    compiled here and published under ``package.preload[<name>]``, so a script
    uses ``require("<name>")`` and receives a copy private to its own runtime
    -- scripts still cannot observe each other's state.  ``package.preload``
    is the only module-resolution channel yate provides (no ``package.path``
    entry, which keeps resolution working in frozen builds); it does *not*
    disable the standard libraries -- ``io``, ``os`` and friends stay
    available, and this isolation is not a sandbox.

    The runtime is pinned to the Lua 5.4 build: under the Lua 5.5 runtime
    (lupa's default when shipped) the generational GC can collect a Python
    wrapper while a Lua callback is still using it -- observed as ``api.data``
    spontaneously reading as an unrelated bound method mid-game, which made
    every per-turn save fail.  Lua 5.4 does not have that defect.
    """
    lupa = importlib.import_module("lupa")
    runtime = lupa.lua54.LuaRuntime(unpack_returned_tuples=True)
    globals_ = runtime.globals()
    globals_["api"] = api
    # The compiled library chunk doubles as the require() loader (preload
    # entries must be callable); requiring it once caches the module table
    # in package.loaded and publishes the global alias.  The assignment is
    # parenthesized: Lua 5.5 require returns a second "stop" value which
    # must be truncated before the table is stored.
    preload = _compile_chunk(runtime, library_source, _LIBRARY_CHUNK_NAME)
    globals_["package"]["preload"][_LIBRARY_MODULE] = preload
    runtime.execute(f'{_LIBRARY_MODULE} = (require("{_LIBRARY_MODULE}"))')
    preload_table = globals_["package"]["preload"]
    shared: Mapping[str, str] = modules if modules is not None else {}
    for name in sorted(shared):
        if _MODULE_NAME_RE.match(name) is None:
            raise ValueError(f"invalid shared Lua module name: {name!r}")
        chunkname = f"={_MODULE_CHUNK_PREFIX}{name}"
        preload_table[name] = _compile_chunk(runtime, shared[name], chunkname)
    return runtime


def run_extension(
    runtime: LuaRuntime,
    source: str,
) -> Callable[[object], None] | None:
    """Execute a user chunk, mirroring the Python setup/teardown hook model.

    Entry forms, in precedence order (first match wins):

    1. The chunk returns a table -- the module-table contract: its callable
       ``setup`` is called with the runtime's ``api`` global and its
       callable ``teardown`` becomes the unload hook.  A returned table
       without a callable ``setup`` is a loud authoring error (returning a
       table signals module intent, so a missing setup is a typo, not a
       reason to fall back silently).
    2. A callable global ``setup`` -- called with the ``api`` global after
       the top level has run.
    3. No setup anywhere -- the legacy behavior where the top-level code
       *is* the setup.

    The loader's rollback scope covers the setup call, so a failing setup
    undoes its registrations.  Stale ``setup`` / ``teardown`` globals are
    dropped before the chunk runs, so the extraction only ever sees what
    *this* chunk defined.  A failing chunk or setup raises the original
    :class:`lupa.LuaError`; the loader records it on the extension record.
    """
    runtime.execute("teardown = nil; setup = nil")  # a previous chunk must not leak its hooks
    chunk = _compile_chunk(runtime, source, _EXTENSION_CHUNK_NAME)
    module: object = chunk()
    # Table detection via a Lua-side helper: nil, numbers, strings and
    # wrapped Python objects all read as non-tables, so only a real Lua
    # table enters the module contract.  The eval result is that one-shot
    # predicate; the cast restates its callable shape.
    is_table = cast(
        Callable[[object], bool],
        runtime.eval("function(v) return type(v) == 'table' end"),
    )
    setup: object
    teardown: object
    if is_table(module):
        # A Lua table read through the bridge exposes its fields as
        # attributes; getattr keeps the access honest on the ``object``
        # module slot instead of widening the variable to ``Any``.
        setup = getattr(module, "setup")
        teardown = getattr(module, "teardown")
        if not callable(setup):
            raise RuntimeError(
                "extension module table has no setup(api) function; "
                "define mod.setup(api) or drop the return value"
            )
    else:
        setup = runtime.eval("setup")
        teardown = runtime.eval("teardown")
    if callable(setup):
        api: object = runtime.eval("api")
        setup(api)
    if callable(teardown):
        return cast(Callable[[object], None], teardown)
    return None
