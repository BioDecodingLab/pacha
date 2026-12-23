"""Tests of the expected matrix by record type, which the test of threat RF-6 reads (D-370)."""

import tempfile
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import Role
from tools.role_matrix.expected import ExpectedRow, Source
from tools.role_matrix.expected_records import (
    read_record_authors,
    record_authors,
    render_record_authors,
    with_own_names,
)
from tools.role_matrix.use_cases import EVERYONE, NOBODY, Callers

COORDINATORS: Final = Callers(frozenset({Role.COORDINATOR}))
EXPERTS: Final = Callers(frozenset({Role.EXPERT}))
ROWS: Final = {
    "found_organisation": ExpectedRow(EVERYONE, Source.NO_PERSON),
    "create_person": ExpectedRow(COORDINATORS, Source.CONTRACT),
    "change_display_name": ExpectedRow(EVERYONE, Source.USE_CASES),
    "record_answer": ExpectedRow(Callers(frozenset({Role.ANNOTATOR})), Source.CONTRACT),
    "supersede_earlier_answer": ExpectedRow(EXPERTS, Source.USE_CASES),
}


def test_a_type_takes_the_roles_of_every_operation_that_writes_it() -> None:
    writers = {"Answer": ("record_answer", "supersede_earlier_answer")}

    authors = record_authors(writers, ROWS)

    assert authors == {"Answer": Callers(frozenset({Role.ANNOTATOR, Role.EXPERT}))}


def test_a_type_of_one_operation_for_a_role_and_one_for_any_person_keeps_both() -> None:
    writers = {"Person": ("change_display_name", "create_person")}

    authors = record_authors(writers, ROWS)

    assert authors == {"Person": Callers(frozenset({Role.COORDINATOR}), any_person=True)}


def test_the_founding_opens_no_type_to_a_member() -> None:
    writers = {
        "FoundingRecord": ("found_organisation",),
        "RoleGrant": ("create_person", "found_organisation"),
    }

    authors = record_authors(writers, ROWS)

    assert authors == {"FoundingRecord": NOBODY, "RoleGrant": COORDINATORS}


def test_a_type_of_a_modules_own_name_takes_the_people_of_every_type_it_stands_for() -> None:
    authors = {"HeldField": EXPERTS, "ReviewBatch": COORDINATORS, "Visit": COORDINATORS}
    written_as = {"HeldField": ("HeldField", "ReviewBatch"), "VisitRemoval": ("Visit",)}

    rows = with_own_names(authors, written_as)

    assert rows == {
        "HeldField": Callers(frozenset({Role.EXPERT, Role.COORDINATOR})),
        "ReviewBatch": COORDINATORS,
        "Visit": COORDINATORS,
        "VisitRemoval": COORDINATORS,
    }


def test_a_type_that_stands_for_a_name_no_contract_writes_is_an_error() -> None:
    with pytest.raises(KeyError, match="Visit"):
        with_own_names({"Station": COORDINATORS}, {"VisitRemoval": ("Visit",)})


def test_the_data_file_gives_each_type_one_line_in_the_order_of_the_names() -> None:
    authors = {
        "Visit": Callers(frozenset({Role.COORDINATOR, Role.EXPERT})),
        "Person": Callers(frozenset({Role.COORDINATOR}), any_person=True),
    }

    text = render_record_authors(authors)

    assert text == (
        "{\n"
        '  "Person": {"roles": ["coordinator"], "any_person": true},\n'
        '  "Visit": {"roles": ["expert", "coordinator"], "any_person": false}\n'
        "}\n"
    )


def test_a_row_that_names_an_unknown_role_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "expected_record_matrix.json"
    path.write_text('{"Visit": {"roles": ["guest"], "any_person": false}}', encoding="utf-8")

    with pytest.raises(ValueError, match="guest"):
        read_record_authors(path)


@given(
    st.dictionaries(
        st.from_regex(r"[A-Z][a-z]+( [a-z]+)*", fullmatch=True),
        st.builds(Callers, st.frozensets(st.sampled_from(Role)), st.booleans()),
    )
)
def test_the_data_file_of_record_types_reads_back_every_row_it_writes(
    authors: dict[str, Callers],
) -> None:
    text = render_record_authors(authors)

    # Hypothesis runs many examples in one test, so each example takes a folder of its own.
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "expected_record_matrix.json"
        path.write_text(text, encoding="utf-8")
        assert read_record_authors(path) == authors
