"""Tests of tools/role_matrix, which writes the role matrix from the contracts' preconditions.

The tests of the use cases' source and of the expected matrix are in test_expected_role_matrix.py.
"""

import json
import runpy
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import Role
from tools.role_matrix import (
    MATRIX_FILE,
    Requirement,
    kept_by_operations,
    matrix_of,
    people_of,
    read_actors,
    read_contracts,
    render,
    requirements_of,
)
from tools.role_matrix import __main__ as command
from tools.role_matrix.expected import EXPECTED_FILE, read_expected
from tools.role_matrix.expected_records import EXPECTED_RECORDS_FILE, read_record_authors
from tools.role_matrix.use_cases import Callers
from tools.role_matrix.writers import WRITERS_FILE

COORDINATOR_ONLY: Final = (
    "PeopleView[coordinator]->notEmpty() and "
    "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
)
EXPERT_OR_COORDINATOR: Final = (
    "PeopleView[member]->notEmpty() and "
    "PeopleView[member].rolesInForce->exists(r | r = #Expert or r = #Coordinator)"
)
BOTH: Final = (
    "PeopleView[coordinator]->notEmpty() and "
    "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator) and "
    "PeopleView[coordinator].rolesInForce->exists(r | r = #Expert)"
)
# A coordinator may change anything; anyone else only the design: the input decides (D-606).
DEPENDS_ON_INPUT: Final = (
    "not PeopleView[member].rolesInForce->includes(#coordinator) implies changes.name->isEmpty()"
)
# The contracts often read the actor's row once, in a definition, and name it in the conditions.
THE_ACTOR_S_ROW: Final = [{"name": "a_person", "expr": "PeopleView[expert]"}]
# The quoted reason holds «or», which belongs to the literal and makes nothing conditional.
EXPERT_AND_INPUT: Final = (
    "a_person.rolesInForce->includes(#expert) and a_field.state <> #Final and "
    "doubt.reason = #'doubted or unclear'"
)
# The keeper of a backup place is a coordinator, whoever records the place.
KEEPER_ROW: Final = [{"name": "a_keeper", "expr": "PeopleView[keeper]"}]
KEEPER_IS_A_COORDINATOR: Final = (
    "a_keeper->notEmpty() and a_keeper.rolesInForce->includes(#Coordinator)"
)


def _contract(
    operation: str, *ocl: str, definitions: list[dict[str, str]] | None = None
) -> dict[str, object]:
    preconditions = [{"id": f"P{n}", "ocl": text} for n, text in enumerate(ocl, start=1)]
    return {"op": operation, "def": definitions or [], "pre": preconditions}


def _only(ocl: str) -> list[Requirement]:
    requirements = requirements_of(ocl)
    assert requirements
    return requirements


def test_a_precondition_of_one_role_names_that_role() -> None:
    (requirement,) = _only(COORDINATOR_ONLY)

    assert (requirement.person, requirement.roles) == ("coordinator", frozenset({Role.COORDINATOR}))


def test_a_precondition_of_alternatives_names_each_role() -> None:
    (requirement,) = _only(EXPERT_OR_COORDINATOR)

    assert requirement.roles == {Role.EXPERT, Role.COORDINATOR}


def test_the_ml_practitioner_literal_reads_as_its_role() -> None:
    ocl = "people[ml_practitioner].rolesInForce()->includes(#MLPractitioner)"

    (requirement,) = _only(ocl)

    assert requirement.roles == {Role.ML_PRACTITIONER}


@pytest.mark.parametrize(
    "ocl",
    [
        DEPENDS_ON_INPUT,
        "member = holder or PeopleView[member].rolesInForce->includes(#coordinator)",
        (
            "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->includes(#expert) "
            "xor changes->isEmpty()"
        ),
        (
            "if owner->notEmpty() then PeopleView[member].rolesInForce->includes(#coordinator) "
            "else true endif"
        ),
    ],
)
def test_a_role_asked_under_a_condition_is_left_to_the_operation(ocl: str) -> None:
    assert not requirements_of(ocl)


def test_an_and_inside_brackets_asks_nothing_of_the_actor() -> None:
    every_expert = (
        "setting.experts->forAll(e | PeopleView[e]->notEmpty() and "
        "PeopleView[e].rolesInForce->exists(r | r = #Expert or r = #Specialist))"
    )

    assert not requirements_of(every_expert)


def test_an_alternative_inside_brackets_leaves_the_other_conjuncts_unconditional() -> None:
    ocl = (
        "(PeopleView[member].rolesInForce->includes(#expert) or changes->isEmpty()) and "
        "PeopleView[member].rolesInForce->includes(#coordinator)"
    )

    (requirement,) = _only(ocl)

    assert requirement.roles == {Role.COORDINATOR}


def test_a_definition_names_the_person_whose_roles_a_condition_reads() -> None:
    people = people_of({"def": [*THE_ACTOR_S_ROW, {"name": "a_field", "expr": "fields[f]"}]})

    (requirement,) = requirements_of("a_person.rolesInForce->includes(#expert)", people)

    assert people == {"a_person": "expert"}
    assert (requirement.person, requirement.roles) == ("expert", frozenset({Role.EXPERT}))


def test_a_name_that_no_definition_gives_a_row_asks_nothing() -> None:
    assert not requirements_of("an_owner.rolesInForce->includes(#coordinator)", {})


def test_a_role_read_through_a_definition_gives_its_operation_a_row() -> None:
    contract = _contract(
        "erase_message_text",
        "a_person.rolesInForce->includes(#coordinator)",
        definitions=[{"name": "a_person", "expr": "PeopleView[coordinator]"}],
    )

    matrix = matrix_of([contract], {"erase_message_text": "coordinator"})

    assert matrix == {"erase_message_text": (frozenset({Role.COORDINATOR}),)}


def test_the_role_conjunct_of_a_conjunction_gives_the_row_and_leaves_the_rest() -> None:
    contracts = [_contract("doubt_field", EXPERT_AND_INPUT, definitions=THE_ACTOR_S_ROW)]
    actors = {"doubt_field": "expert"}

    assert matrix_of(contracts, actors) == {"doubt_field": (frozenset({Role.EXPERT}),)}
    assert not kept_by_operations(contracts, actors)


def test_two_role_conjuncts_ask_for_both_sets() -> None:
    matrix = matrix_of(
        [_contract("get_field_disagreements", BOTH)], {"get_field_disagreements": "coordinator"}
    )

    assert matrix == {
        "get_field_disagreements": (frozenset({Role.COORDINATOR}), frozenset({Role.EXPERT})),
    }


def test_an_operation_without_a_role_precondition_has_no_row() -> None:
    contracts = [
        _contract("create_person", COORDINATOR_ONLY, "person.full_name <> ''"),
        _contract("list_background_tasks", "PeopleView[member]->notEmpty()"),
        _contract("update_survey", DEPENDS_ON_INPUT),
    ]
    actors = {
        "create_person": "coordinator",
        "list_background_tasks": "member",
        "update_survey": "member",
    }

    assert matrix_of(contracts, actors) == {"create_person": (frozenset({Role.COORDINATOR}),)}


def test_a_role_precondition_on_another_person_stays_in_its_operation() -> None:
    contracts = [
        _contract("record_backup_keeper", KEEPER_IS_A_COORDINATOR, definitions=KEEPER_ROW),
        _contract("update_survey", "PeopleView[member]->notEmpty()", DEPENDS_ON_INPUT),
    ]
    actors = {"record_backup_keeper": "coordinator", "update_survey": "member"}

    assert not matrix_of(contracts, actors)
    assert kept_by_operations(contracts, actors) == ["record_backup_keeper P1", "update_survey P2"]


def test_the_rendered_module_builds_the_same_matrix(tmp_path: Path) -> None:
    matrix = {
        "create_person": (frozenset({Role.COORDINATOR}),),
        "add_field_values": (frozenset({Role.EXPERT, Role.COORDINATOR}),),
    }
    module = tmp_path / "role_matrix.py"
    module.write_text(render(matrix), encoding="utf-8")

    built = runpy.run_path(str(module))

    assert built["ROLE_MATRIX"].rows == matrix


def test_the_design_files_and_the_ledger_feed_the_generator(tmp_path: Path) -> None:
    folder = tmp_path / "p4" / "design"
    folder.mkdir(parents=True)
    contracts = {"contracts": [_contract("create_person", COORDINATOR_ONLY)]}
    (folder / "contracts_BC2.json").write_text(json.dumps(contracts), encoding="utf-8")
    ledger = tmp_path / "tools" / "skeletons" / "operations.json"
    ledger.parent.mkdir(parents=True)
    entries = {
        "create_person": {"params": [["coordinator", "pacha.shared_kernel.identifiers.PersonId"]]},
        "sign_up": {"params": [["storage_account", "StorageAccountId | None"]]},
    }
    ledger.write_text(json.dumps(entries), encoding="utf-8")

    matrix = matrix_of(read_contracts(tmp_path), read_actors(tmp_path))

    assert matrix == {"create_person": (frozenset({Role.COORDINATOR}),)}
    assert read_actors(tmp_path)["sign_up"] is None


def test_the_command_writes_each_matrix_and_names_what_the_planner_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    design = tmp_path / "design"
    (design / "p4" / "design").mkdir(parents=True)
    contracts = {
        "contracts": [
            _contract("create_person", COORDINATOR_ONLY) | {"records": [{"type": "Person"}]},
            _contract("record_backup_keeper", KEEPER_IS_A_COORDINATOR, definitions=KEEPER_ROW),
        ],
    }
    (design / "p4" / "design" / "contracts_BC2.json").write_text(
        json.dumps(contracts), encoding="utf-8"
    )
    (design / "ssd").mkdir()
    catalog = {
        "operations": [
            {"name": "create_person", "called_by": ["UC-36 main-create.1"]},
            {"name": "record_backup_keeper", "called_by": ["UC-36 main.1"]},
            {"name": "change_language", "called_by": ["UC-36 V8.1"]},
        ],
    }
    (design / "ssd" / "ops_catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    (design / "in" / "uc").mkdir(parents=True)
    actors = "Actors: Coordinator; any person, for her own computers (V6) and her language (V8)\n"
    (design / "in" / "uc" / "UC-36.md").write_text(actors, encoding="utf-8")
    ledger = tmp_path / "tools" / "skeletons" / "operations.json"
    ledger.parent.mkdir(parents=True)
    person = "pacha.shared_kernel.identifiers.PersonId"
    entries = {
        "create_person": {"params": [["coordinator", person]]},
        "record_backup_keeper": {"params": [["coordinator", person], ["keeper", person]]},
        "change_language": {"params": [["person", person]]},
    }
    ledger.write_text(json.dumps(entries), encoding="utf-8")
    (tmp_path / MATRIX_FILE).parent.mkdir(parents=True)
    (tmp_path / EXPECTED_FILE).parent.mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    # The core's own table names contract types that this small design does not hold.
    monkeypatch.setattr(command, "WRITTEN_AS", {"PersonForCoordinators": ("Person",)})

    status = command.main([str(design)])

    built = runpy.run_path(str(tmp_path / MATRIX_FILE))
    coordinators = (frozenset({Role.COORDINATOR}),)
    assert status == 0
    assert built["ROLE_MATRIX"].rows == {
        "create_person": coordinators,
        "record_backup_keeper": coordinators,
    }
    assert sorted(read_expected(tmp_path / EXPECTED_FILE)) == [
        "change_language",
        "create_person",
        "record_backup_keeper",
    ]
    assert read_record_authors(tmp_path / EXPECTED_RECORDS_FILE) == {
        "Person": Callers(frozenset({Role.COORDINATOR})),
        "PersonForCoordinators": Callers(frozenset({Role.COORDINATOR})),
    }
    assert capsys.readouterr().out.splitlines()[2:] == [
        f"{EXPECTED_RECORDS_FILE}: 2 record types",
        "Preconditions on roles that stay in their operations: 1",
        "  record_backup_keeper P1",
        "Contradictions between a contract and its use cases: 1",
        "  record_backup_keeper: contract any person, use cases coordinator, kept coordinator",
        "Operations that any person may call: 1",
        "  change_language",
        "Operations that take no person: 0",
    ]


def test_the_command_starts_while_the_modules_that_it_writes_are_missing() -> None:
    # Two branches that each add an operation meet in a merge conflict in these modules, and
    # running the command again resolves it. Python refuses to import a module that sys.modules
    # holds as None, as it refuses a missing one.
    written = [
        ".".join(path.relative_to("src").with_suffix("").parts)
        for path in (MATRIX_FILE, WRITERS_FILE)
    ]
    script = (
        f"import runpy, sys; sys.modules.update(dict.fromkeys({written!r}));"
        " runpy.run_module('tools.role_matrix', run_name='__main__')"
    )

    result = subprocess.run(  # noqa: S603 -- the test runs this interpreter on a script of its own.
        [sys.executable, "-c", script],
        cwd=Path(__file__).parents[3],
        capture_output=True,
        text=True,
        check=False,
    )

    # Without a design folder the command shows its use and writes nothing.
    assert (result.returncode, result.stderr.splitlines()) == (
        2,
        ["Write the role matrices from the design: python -m tools.role_matrix DESIGN."],
    )


def test_the_command_without_its_design_folder_answers_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = command.main([])

    assert status == 2
    assert "DESIGN" in capsys.readouterr().err


def test_the_command_takes_an_option_for_no_design_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)

    status = command.main(["--help"])

    # «--help» names no folder, so the command writes no matrix and shows its use.
    assert status == 2
    assert "DESIGN" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())
