"""Protocol and typing guards (R2, R6, callable aliases)."""

from __future__ import annotations

import ast

from tests.architecture._support import (
    ALLOWED_PROTOCOLS,
    YATE,
    alias_binding_statements,
    assigns_callable_alias,
    protocol_classes,
    python_files,
    yate_files,
)


def test_no_app_protocol() -> None:
    """The one-size-fits-all ``AppProtocol`` must not come back (R2 / R7)."""
    for path in python_files():
        assert "AppProtocol" not in path.read_text(encoding="utf-8"), path


def test_interfaces_module_is_gone() -> None:
    """No central interface module: ``yate/interfaces.py`` stays deleted (R2)."""
    assert not (YATE / "interfaces.py").exists()


def test_no_new_protocols() -> None:
    """Shared state travels as concrete objects: no new ``Protocol`` beyond
    the frozen whitelist (R2)."""
    for path in yate_files():
        key = path.relative_to(YATE).as_posix()
        for name in protocol_classes(path):
            assert name in ALLOWED_PROTOCOLS.get(key, set()), (key, name)


def test_no_type_checking() -> None:
    """Type-only import blocks are banned; local protocols replace them (R6)."""
    for path in python_files():
        assert "TYPE_CHECKING" not in path.read_text(encoding="utf-8"), path


def test_callable_aliases_use_type_statements() -> None:
    """Callback aliases are ``type`` statements, not assignments (IKJUWP)."""
    offenders: list[tuple[str, int]] = []
    for path in yate_files():
        rel = path.relative_to(YATE).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in alias_binding_statements(tree.body):
            if assigns_callable_alias(node):
                offenders.append((rel, node.lineno))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module == "typing"
                and any(a.name in ("TypeAlias", "TypeAliasType") for a in node.names)
            ):
                offenders.append((rel, node.lineno))
    assert not offenders, offenders
