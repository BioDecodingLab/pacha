"""The main journey of D-1071 on five computers, each a running core of its own.

The founder's computer, ``office``, founds an invented organisation, registers a camera's visit,
imports an invented card, cuts it into a batch and exports the package. Three annotators and one
expert each sign up on a computer of their own. Every act goes through the local API, and every
record travels through the shared folder with two notary stamps, so the test writes no record
itself (UC-10, UC-14, UC-01, UC-02, UC-16, UC-11, D-1047). At the end, the test compares what the
record files derive on every computer (QA-4). ``tests/support/main_journey.py`` holds the steps,
which the window's journey shares.
"""

from collections.abc import Iterable
from pathlib import Path

from pacha.shared_kernel import dtos, enumerations
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import FieldOfASequenceId
from tests.support.main_journey import (
    ANIMAL,
    ANNOTATORS,
    CARD,
    EXPERT,
    annotate,
    check_package,
    converge,
    cut_one_batch,
    export_the_survey,
    import_the_card,
    observation_type,
    open_the_uploaded_photos,
    read_the_survey_to_export,
    register_a_visit,
    review_the_doubtful_field,
)
from tests.support.organisation_members import (
    NOTARY_LISTINGS,
    Member,
    found_organisation,
    sign_up_members,
)
from tests.support.running_cores import playing


def test_five_computers_run_the_main_journey_and_derive_the_same_state(
    tmp_path: Path, duckdb_extensions: Path
) -> None:
    # The export reads through DuckDB's sqlite extension, which the office's data folder holds.
    office_data = tmp_path / "office"
    office_data.mkdir()
    (office_data / "duckdb-extensions").symlink_to(duckdb_extensions)

    with playing(tmp_path, listings=NOTARY_LISTINGS) as computers:
        founder = found_organisation(computers)
        members = sign_up_members(
            computers,
            founder,
            tmp_path,
            dict.fromkeys(ANNOTATORS, enumerations.Role.ANNOTATOR)
            | {EXPERT: enumerations.Role.EXPERT},
        )
        survey = register_a_visit(founder)
        photos = import_the_card(founder, tmp_path / "cards" / CARD)
        field = observation_type(founder)
        cut_one_batch(founder, survey, field, enumerations.BatchKind.ANNOTATION)
        founder.synchronise()
        open_the_uploaded_photos(founder, [members["nadia"], members[EXPERT]], photos)
        annotate([members[name] for name in ANNOTATORS], field)
        founder.synchronise()
        cut_one_batch(founder, survey, field, enumerations.BatchKind.REVIEW)
        founder.synchronise()
        doubtful = review_the_doubtful_field(members[EXPERT], field.values[ANIMAL])
        converge(founder, list(members.values()))

        assert _state_of(members[EXPERT], doubtful) is enumerations.FieldState.FINAL
        read_the_survey_to_export(founder, survey)
        package = export_the_survey(founder, survey, tmp_path / "export")
        check_package(package, title="Invented river survey")
        converge(founder, list(members.values()))
        assert _differing_from(founder, members.values()) == []


def _differing_from(founder: Member, members: Iterable[Member]) -> list[str]:
    """Name each module's file that differs from the founder's in what records give (QA-4)."""
    return [
        f"{member.computer.name}: {module.value}"
        for member in members
        for module in Module
        if member.computer.derived_digest_of(module) != founder.computer.derived_digest_of(module)
    ]


def _state_of(member: Member, field: FieldOfASequenceId) -> enumerations.FieldState:
    """Read the state of a field that the expert answered, on the expert's computer (UC-16)."""
    view = member.call("get_answered_field", member=member.person, field_of_a_sequence=field)
    assert isinstance(view, dtos.AnsweredFieldView)
    return view.outcome.state
