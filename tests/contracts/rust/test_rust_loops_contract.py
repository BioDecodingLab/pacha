"""Tests that the three Rust loops take bytes and arrays, return arrays and open no database.

Rust implements the record-file check, the consensus vote and the media digests, and the core
calls them through PyO3. The Rust code never opens the database: it takes bytes and arrays and
returns arrays (D-1046). The tasks that fill the loops may refine their signatures in the stub
``rust/pacha_loops.pyi``, which stubtest compares with the built module; these tests keep every
signature inside that rule and keep every database crate out of both lock files.
"""

import ast
import inspect
import tomllib
from pathlib import Path
from typing import Final

import pacha_loops
import pytest

RUST: Final = Path(__file__).resolve().parents[3] / "rust"
STUB: Final = RUST / "pacha_loops.pyi"
LOOP_COUNT: Final = 3
# A loop's input holds bytes and numbers only, alone or in a sequence, so no Python object
# such as a path, a connection or a model crosses into Rust.
ITEMS: Final = frozenset({"bytes", "int", "float"})
INPUT_SEQUENCES: Final = frozenset({"Sequence", "list"})
OUTPUT_ARRAYS: Final = frozenset({"list", "tuple"})
_ITEM_AND_ELLIPSIS: Final = 2
# These crates open SQLite, DuckDB or another database. cargo-deny bans them in rust/deny.toml,
# and this list keeps the ban from shrinking.
DATABASE_CRATES: Final = frozenset(
    {
        "diesel",
        "duckdb",
        "libduckdb-sys",
        "libsqlite3-sys",
        "postgres",
        "rusqlite",
        "sea-orm",
        "sled",
        "sqlx",
    },
)


def _loops() -> list[ast.FunctionDef]:
    tree = ast.parse(STUB.read_text(encoding="utf-8"))
    return [node for node in tree.body if isinstance(node, ast.FunctionDef)]


def _is_item(node: ast.expr) -> bool:
    return isinstance(node, ast.Name) and node.id in ITEMS


def _is_input(node: ast.expr | None) -> bool:
    if node is None:
        return False
    if _is_item(node):
        return True
    return (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Name)
        and node.value.id in INPUT_SEQUENCES
        and _is_item(node.slice)
    )


def _is_array(node: ast.expr | None) -> bool:
    if not isinstance(node, ast.Subscript) or not isinstance(node.value, ast.Name):
        return False
    if node.value.id not in OUTPUT_ARRAYS:
        return False
    items = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
    # ``tuple[int, ...]`` is a tuple of any length, so its ellipsis is no item of its own; any
    # other constant, such as a quoted class name or None, would let other values out.
    variadic = node.value.id == "tuple" and len(items) == _ITEM_AND_ELLIPSIS
    if variadic and isinstance(items[1], ast.Constant) and items[1].value is Ellipsis:
        items = items[:1]
    return all(_is_item(item) for item in items)


def _loop_ids() -> list[str]:
    return [loop.name for loop in _loops()]


def test_the_stub_declares_three_loops_and_exports_each() -> None:
    names = _loop_ids()

    assert len(names) == LOOP_COUNT
    assert sorted(pacha_loops.__all__) == sorted(names)


@pytest.mark.parametrize("loop", _loops(), ids=_loop_ids())
def test_each_loop_takes_only_bytes_numbers_and_their_sequences(loop: ast.FunctionDef) -> None:
    arguments = loop.args

    assert not arguments.vararg
    assert not arguments.kwarg
    assert all(_is_input(argument.annotation) for argument in arguments.args)
    assert all(_is_input(argument.annotation) for argument in arguments.kwonlyargs)


@pytest.mark.parametrize("loop", _loops(), ids=_loop_ids())
def test_each_loop_returns_an_array_of_bytes_or_numbers(loop: ast.FunctionDef) -> None:
    assert _is_array(loop.returns)


@pytest.mark.parametrize("loop", _loops(), ids=_loop_ids())
def test_the_built_loop_takes_the_parameters_of_its_stub(loop: ast.FunctionDef) -> None:
    built = inspect.signature(getattr(pacha_loops, loop.name))

    assert list(built.parameters) == [argument.arg for argument in loop.args.args]


@pytest.mark.parametrize("annotation", ["bytes", "int", "Sequence[int]", "list[float]"])
def test_the_input_rule_accepts_bytes_numbers_and_their_sequences(annotation: str) -> None:
    assert _is_input(ast.parse(annotation, mode="eval").body)


@pytest.mark.parametrize(
    "annotation",
    ["str", "Path", "Sequence[str]", "dict[str, int]", "sqlite3.Connection"],
)
def test_the_input_rule_refuses_every_other_type(annotation: str) -> None:
    assert not _is_input(ast.parse(annotation, mode="eval").body)


@pytest.mark.parametrize(
    "annotation",
    ["list[bytes]", "tuple[bytes, bytes, bytes, bytes]", "tuple[int, ...]"],
)
def test_the_output_rule_accepts_arrays_of_bytes_and_numbers(annotation: str) -> None:
    assert _is_array(ast.parse(annotation, mode="eval").body)


@pytest.mark.parametrize(
    "annotation",
    [
        "bytes",
        "int",
        "list[str]",
        "dict[str, bytes]",
        'list["Path"]',
        'tuple[bytes, "Connection"]',
        "list[None]",
        "list[...]",
        "tuple[bytes, ..., int]",
    ],
)
def test_the_output_rule_refuses_every_other_type(annotation: str) -> None:
    assert not _is_array(ast.parse(annotation, mode="eval").body)


def _banned() -> set[str]:
    settings = tomllib.loads((RUST / "deny.toml").read_text(encoding="utf-8"))
    return {entry["crate"] for entry in settings["bans"]["deny"]}


def test_cargo_deny_bans_every_database_crate() -> None:
    assert _banned() >= DATABASE_CRATES


@pytest.mark.parametrize("lock", ["Cargo.lock", "fuzz/Cargo.lock"])
def test_no_database_crate_enters_a_lock_file(lock: str) -> None:
    packages = tomllib.loads((RUST / lock).read_text(encoding="utf-8"))["package"]

    assert {package["name"] for package in packages}.isdisjoint(DATABASE_CRATES | _banned())
