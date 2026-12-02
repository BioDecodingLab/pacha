"""Tests of the table of the operations that write each record type (D-370)."""

import ast

from tools.role_matrix.writers import render_writers, writers_of


def test_each_type_lists_the_sorted_operations_whose_contracts_write_it_and_skips_the_others() -> (
    None
):
    contracts: list[dict[str, object]] = [
        {"op": "update_person", "records": [{"type": "Person"}, {"type": "RoleGrant"}]},
        {"op": "create_person", "records": [{"type": "Person"}]},
        {"op": "list_people", "records": None},
    ]

    assert writers_of(contracts) == {
        "Person": ("create_person", "update_person"),
        "RoleGrant": ("update_person",),
    }


def test_the_rendered_module_reads_back_as_the_same_table() -> None:
    writers = {"Person": ("create_person", "update_person"), "RoleGrant": ("update_person",)}

    module = ast.parse(render_writers(writers))

    (call,) = [node for node in ast.walk(module) if isinstance(node, ast.Dict)]
    assert ast.literal_eval(call) == writers
