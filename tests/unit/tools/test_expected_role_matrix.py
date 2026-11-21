"""Tests of the expected role matrix, which the test of threat LA-6 reads (QA-5).

The use cases' lines «Actors:» below are short invented ones in the design's form.
"""

import tempfile
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import Role
from tools.role_matrix.expected import (
    Contradiction,
    ExpectedMatrix,
    ExpectedRow,
    Source,
    code_matrix,
    describe,
    expected_matrix,
    read_expected,
    render_expected,
)
from tools.role_matrix.use_cases import (
    EVERYONE,
    OPENED_FLOWS,
    Callers,
    UseCase,
    callers_of,
    clauses_of,
    read_use_cases,
    use_case_of,
)

COORDINATORS: Final = Callers(frozenset({Role.COORDINATOR}))
EXPERTS: Final = Callers(frozenset({Role.EXPERT}))
ANNOTATORS: Final = Callers(frozenset({Role.ANNOTATOR}))
EXPERT_COORDINATORS: Final = Callers(
    frozenset(), combined=frozenset({frozenset({Role.EXPERT, Role.COORDINATOR})})
)
COORDINATOR_ONLY: Final = (
    "PeopleView[coordinator]->notEmpty() and "
    "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
)
# Anyone may list her own assignments; only a coordinator lists another person's.
OWN_OR_COORDINATOR: Final = (
    "member = holder or PeopleView[member].rolesInForce->includes(#coordinator)"
)
USE_CASES: Final = {
    "UC-01": use_case_of(
        "Actors: Annotator, that is, any person who holds the annotator role: a volunteer, or "
        "an expert or a coordinator who holds it too; and an Expert, when she takes a review "
        "batch (V1)\n"
    ),
    "UC-12": use_case_of("Actors: Coordinator\n"),
    "UC-13": use_case_of("Actors: Coordinator\n"),
    "UC-09": use_case_of(
        "Actors: Coordinator or ML practitioner\n"
        "V3: A coordinator who is also an expert asks to see the disagreements\n"
        "1. Coordinator asks to see them.\n"
    ),
    "UC-10": use_case_of(
        "Actors: Annotator, Expert, Specialist, Coordinator, ML practitioner: each person "
        "synchronises her own computer\n"
        "E30: The last trusted coordinator's computer is gone\n"
        "1. System says so.\n2. Actor, the coordinator, types the recovery code.\n"
    ),
    "UC-25": use_case_of(
        "Actors: Expert\n### 25.1 Main flow\n1. Expert accepts the model. [V2]\n"
        "V2: She does not trust the model\n1. Coordinator opens the targets.\n"
        "V5: The coordinator changes the targets\n1. Coordinator opens the targets.\n"
        "2. System shows them.\n"
    ),
    "UC-35": use_case_of(
        "Actors: Coordinator; Expert, for a survey's design only\n"
        "### 35.1 Main flow\n1. Actor selects the survey.\n"
    ),
    "UC-36": use_case_of(
        "Actors: Coordinator; any person, for her own computers (V6) and her language (V8)\n"
    ),
    "UC-45": use_case_of(
        "Actors: Expert, Specialist or Coordinator; an Annotator writes only the doubt of her "
        "own flag\n### 45.1 Main flow\n1. Actor writes a message. [V3]\n"
        "V3: The annotator reads the answer to her doubt\n"
        "1. System tells her that her doubt was answered. [E5]\n2. Annotator opens it.\n"
        "E4: The coordinator erased the message\n1. System says so.\n"
        "E5: The field became Final without a reply\n1. System tells her.\n"
    ),
    "UC-51": use_case_of(
        "Actors: Annotator, Expert, Specialist, Coordinator, ML practitioner: each sees what "
        "awaits her\n"
    ),
}
ACTORS: Final = {
    "create_person": "coordinator",
    "list_cameras": "member",
    "change_language": "person",
    "take_batch": "member",
    "list_open_assignments": "member",
    "get_acceptance_targets": "coordinator",
    "sign_up": None,
}


def _contract(operation: str, ocl: str) -> dict[str, object]:
    return {"op": operation, "def": [], "pre": [{"id": "P1", "ocl": ocl}]}


def _matrix(catalog: dict[str, list[str]], *contracts: dict[str, object]) -> dict[str, ExpectedRow]:
    return dict(expected_matrix(catalog, list(contracts), ACTORS, USE_CASES).rows)


def test_a_contract_with_a_role_precondition_gives_the_row() -> None:
    catalog = {"create_person": ["UC-36 main-create.1"]}

    rows = _matrix(catalog, _contract("create_person", COORDINATOR_ONLY))

    assert rows == {"create_person": ExpectedRow(COORDINATORS, Source.CONTRACT)}


def test_an_operation_without_a_role_precondition_takes_the_actors_of_its_use_case() -> None:
    rows = _matrix({"list_cameras": ["UC-12 main.create.1"]})

    assert rows == {"list_cameras": ExpectedRow(COORDINATORS, Source.USE_CASES)}


def test_the_table_opens_the_list_and_retrieve_of_cameras_and_deployments() -> None:
    readers = Callers(frozenset({Role.EXPERT, Role.SPECIALIST, Role.COORDINATOR}))

    opened = {(flow.use_case, flow.flow): (flow.callers, flow.decision) for flow in OPENED_FLOWS}

    assert opened == {
        ("UC-12", "main.list"): (EVERYONE, "D-635"),
        ("UC-12", "main.retrieve"): (EVERYONE, "D-635"),
        ("UC-13", "main.list"): (readers, "D-672"),
        ("UC-13", "main.retrieve"): (readers, "D-672"),
    }


def test_an_opened_flow_adds_its_roles_to_the_line_of_actors() -> None:
    readers = Callers(frozenset({Role.EXPERT, Role.SPECIALIST, Role.COORDINATOR}))

    listing = callers_of(["UC-13 main.list.1"], USE_CASES)
    updating = callers_of(["UC-13 main.update.2"], USE_CASES)
    unopened = callers_of(["UC-13 main.list.1"], USE_CASES, opened=())

    assert listing == readers
    assert updating == COORDINATORS
    assert unopened == COORDINATORS


def test_a_flow_opened_to_every_role_admits_a_person_without_a_role() -> None:
    callers = callers_of(["UC-12 main.create.2", "UC-12 main.retrieve.1"], USE_CASES)

    assert callers == EVERYONE
    assert callers.admits(None)


def test_an_operation_that_several_use_cases_call_takes_the_actors_of_each() -> None:
    rows = _matrix({"take_batch": ["UC-01 main.1", "UC-12 V2.1"]})

    expected = Callers(frozenset({Role.ANNOTATOR, Role.COORDINATOR}))
    assert rows == {"take_batch": ExpectedRow(expected, Source.USE_CASES)}


def test_a_flow_that_a_clause_names_takes_that_clause_alone() -> None:
    # UC-01 gives V1 to the expert, so the annotator of the clause without a flow stays out.
    catalog = {"take_batch": ["UC-01 V1.2"], "list_cameras": ["UC-01 main.3"]}

    rows = _matrix(catalog)

    assert rows["take_batch"].callers == EXPERTS
    assert rows["list_cameras"].callers == ANNOTATORS


def test_the_explanation_after_a_colon_names_no_actor() -> None:
    # UC-01 explains the annotator with the words «any person», «expert» and «coordinator».
    clauses = clauses_of(
        "Actors: Annotator, that is, any person who holds the annotator role: an expert; "
        "and an Expert (V1)"
    )

    main, review = clauses[0], clauses[1]
    assert len(clauses) == 2
    assert (main.callers, main.flows) == (Callers(frozenset({Role.ANNOTATOR})), frozenset())
    assert (review.callers, review.flows) == (EXPERTS, frozenset({"V1"}))


def test_any_person_for_her_own_things_admits_a_person_without_a_role() -> None:
    rows = _matrix({"change_language": ["UC-36 V8.1"]})

    assert rows["change_language"].callers.admits(None)


def test_a_clause_that_names_every_role_admits_a_member_awaiting_a_role() -> None:
    callers = callers_of(["UC-51 V5.1"], USE_CASES)

    assert callers == EVERYONE


def test_a_variant_whose_title_names_a_role_gives_the_flow_to_that_role_alone() -> None:
    callers = callers_of(["UC-25 V5.2"], USE_CASES)

    assert callers == COORDINATORS


def test_the_role_that_opens_a_step_joins_a_flow_that_names_no_actor() -> None:
    callers = callers_of(["UC-25 V2.1"], USE_CASES)

    assert callers == Callers(frozenset({Role.EXPERT, Role.COORDINATOR}))
    assert USE_CASES["UC-25"].callers_of("main") == EXPERTS


def test_a_title_s_also_gives_the_flow_to_one_person_who_holds_both_roles() -> None:
    found = expected_matrix({"take_batch": ["UC-09 V3.1"]}, [], ACTORS, USE_CASES)

    assert found.rows["take_batch"].callers == EXPERT_COORDINATORS
    assert not any(found.rows["take_batch"].callers.admits(role) for role in Role)
    assert code_matrix(found, {}) == {
        "take_batch": (frozenset({Role.EXPERT}), frozenset({Role.COORDINATOR}))
    }


def test_a_kind_of_person_that_holds_another_adds_nothing_to_the_code_s_row() -> None:
    # An expert passes alone, so the expert who also coordinates asks for nothing more.
    row = EXPERTS | EXPERT_COORDINATORS
    found = ExpectedMatrix({"take_batch": ExpectedRow(row, Source.USE_CASES)}, [])

    assert code_matrix(found, {}) == {"take_batch": (frozenset({Role.EXPERT}),)}


def test_use_cases_that_ask_for_two_roles_together_are_stricter_than_one_role() -> None:
    catalog = {"get_acceptance_targets": ["UC-09 V3.1"]}
    contract = _contract("get_acceptance_targets", COORDINATOR_ONLY)

    found = expected_matrix(catalog, [contract], ACTORS, USE_CASES)

    kept = ExpectedRow(EXPERT_COORDINATORS, Source.USE_CASES)
    assert found.rows["get_acceptance_targets"] == kept
    assert found.contradictions == [
        Contradiction(
            "get_acceptance_targets", COORDINATORS, EXPERT_COORDINATORS, EXPERT_COORDINATORS
        )
    ]


def test_a_step_that_names_the_actor_gives_the_flow_to_her_alone() -> None:
    # UC-10's clause names every role, which alone would admit any person.
    callers = callers_of(["UC-10 E30.2"], USE_CASES)

    assert callers == COORDINATORS


def test_an_exception_takes_the_actors_of_the_flow_that_leads_to_it() -> None:
    callers = callers_of(["UC-45 E5.1"], USE_CASES)

    assert callers == ANNOTATORS


def test_an_exception_s_title_names_no_actor() -> None:
    # «The coordinator erased the message» states what happened to the person who writes.
    callers = callers_of(["UC-45 E4.1"], USE_CASES)

    assert callers == Callers(frozenset({Role.EXPERT, Role.SPECIALIST, Role.COORDINATOR}))


def test_a_clause_limited_in_words_covers_only_the_flows_that_name_its_role() -> None:
    use_case = USE_CASES["UC-45"]

    assert use_case.callers_of("V3") == ANNOTATORS
    assert not use_case.callers_of("main").admits(Role.ANNOTATOR)


def test_a_clause_limited_in_words_covers_every_flow_when_no_flow_names_its_role() -> None:
    callers = USE_CASES["UC-35"].callers_of("main")

    assert callers == Callers(frozenset({Role.COORDINATOR, Role.EXPERT}))


def test_an_operation_without_a_person_admits_every_caller() -> None:
    rows = _matrix({"sign_up": ["UC-12 main.1"]})

    assert rows == {"sign_up": ExpectedRow(EVERYONE, Source.NO_PERSON)}


def test_a_contract_whose_roles_its_use_cases_never_name_keeps_its_row_and_is_named() -> None:
    catalog = {"get_acceptance_targets": ["UC-25 main.2"]}
    contract = _contract("get_acceptance_targets", COORDINATOR_ONLY)

    found = expected_matrix(catalog, [contract], ACTORS, USE_CASES)

    assert found.rows["get_acceptance_targets"] == ExpectedRow(COORDINATORS, Source.CONTRACT)
    assert found.contradictions == [
        Contradiction("get_acceptance_targets", COORDINATORS, EXPERTS, COORDINATORS)
    ]


def test_use_cases_stricter_than_a_conditional_contract_give_the_row_and_are_named() -> None:
    catalog = {"list_open_assignments": ["UC-12 main.1"]}
    contract = _contract("list_open_assignments", OWN_OR_COORDINATOR)

    found = expected_matrix(catalog, [contract], ACTORS, USE_CASES)

    assert found.rows["list_open_assignments"] == ExpectedRow(COORDINATORS, Source.USE_CASES)
    assert found.contradictions == [
        Contradiction("list_open_assignments", EVERYONE, COORDINATORS, COORDINATORS)
    ]


def test_the_code_s_matrix_leaves_out_the_operations_that_any_person_may_call() -> None:
    catalog = {
        "create_person": ["UC-36 main-create.1"],
        "list_cameras": ["UC-12 main.create.1"],
        "change_language": ["UC-36 V8.1"],
        "sign_up": ["UC-36 main.1"],
    }
    asked = {"create_person": (frozenset({Role.COORDINATOR}),)}
    found = expected_matrix(
        catalog, [_contract("create_person", COORDINATOR_ONLY)], ACTORS, USE_CASES
    )

    matrix = code_matrix(found, asked)

    assert matrix == {
        "create_person": asked["create_person"],
        "list_cameras": (COORDINATORS.roles,),
    }


@given(
    st.dictionaries(
        st.from_regex(r"[a-z]+(_[a-z]+)*", fullmatch=True),
        st.builds(
            ExpectedRow,
            st.builds(Callers, st.frozensets(st.sampled_from(Role)), st.booleans()),
            st.sampled_from(Source),
        ),
    ),
)
def test_the_data_file_reads_back_every_row_it_writes(rows: dict[str, ExpectedRow]) -> None:
    text = render_expected(rows)

    assert _read_back(text) == rows


def _read_back(text: str) -> dict[str, ExpectedRow]:
    # Hypothesis runs many examples in one test, so each example takes a folder of its own
    # instead of pytest's one folder per test.
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "expected_role_matrix.json"
        path.write_text(text, encoding="utf-8")
        return read_expected(path)


ROLE_SETS: Final = st.frozensets(st.sampled_from(Role))
# The code's row of three kinds of person who hold several roles has at most 125 picks, while
# twenty kinds would have millions; the design holds one such kind per row.
ROWS: Final = st.builds(
    Callers,
    ROLE_SETS,
    st.booleans(),
    st.frozensets(st.frozensets(st.sampled_from(Role), min_size=2), max_size=3),
)


@given(ROWS, ROWS, st.one_of(st.none(), st.sampled_from(Role)))
def test_two_joined_rows_admit_whom_either_admits(
    first: Callers, second: Callers, role: Role | None
) -> None:
    assert (first | second).admits(role) == (first.admits(role) or second.admits(role))


@given(ROWS.filter(lambda row: not row.any_person and bool(row.kinds)), ROLE_SETS)
def test_the_code_s_row_lets_through_whom_the_use_cases_name(
    row: Callers, held: frozenset[Role]
) -> None:
    # A person who holds several roles passes the code's row when she meets every one of its
    # sets, and the use cases name her when she holds every role of one kind of person.
    found = ExpectedMatrix({"take_batch": ExpectedRow(row, Source.USE_CASES)}, [])

    sets = code_matrix(found, {})["take_batch"]

    assert all(held & roles for roles in sets) == any(kind <= held for kind in row.kinds)


def test_the_report_names_a_person_who_must_hold_two_roles() -> None:
    assert describe(ANNOTATORS | EXPERT_COORDINATORS) == "annotator or expert with coordinator"


def test_a_use_case_without_a_line_of_actors_stops_the_reading(tmp_path: Path) -> None:
    (tmp_path / "in" / "uc").mkdir(parents=True)
    (tmp_path / "in" / "uc" / "UC-99.md").write_text("### 99.1 Main flow\n", encoding="utf-8")

    with pytest.raises(ValueError, match="names no actors"):
        read_use_cases(tmp_path)


def test_a_call_without_a_flow_stops_the_reading() -> None:
    with pytest.raises(ValueError, match="names no use case and flow"):
        callers_of(["step 3"], USE_CASES)


def test_the_design_files_feed_the_use_cases(tmp_path: Path) -> None:
    (tmp_path / "in" / "uc").mkdir(parents=True)
    text = "Actors: Coordinator\n"
    (tmp_path / "in" / "uc" / "UC-12.md").write_text(text, encoding="utf-8")

    use_cases = read_use_cases(tmp_path)

    assert use_cases == {"UC-12": UseCase(tuple(clauses_of(text)), {})}
