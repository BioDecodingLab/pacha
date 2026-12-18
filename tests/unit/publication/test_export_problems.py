"""Tests of the problems that stop an export: the metadata check and the log of the last run."""

import errno
import uuid
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from pacha.publication.checks import Problem
from pacha.publication.destination import no_room_error
from pacha.publication.package import OrganisationChoices
from pacha.publication.problems import (
    LastRuns,
    coordinate_problems,
    metadata_problems,
    stopped_problem,
    validation_problems,
)
from pacha.publication.survey_reads import SurveyFacts
from pacha.shared_kernel.dtos import ExportProblem
from pacha.shared_kernel.enumerations import ExportProblemKind, ExportPurpose, SamplingDesign
from pacha.shared_kernel.identifiers import SurveyId
from tests.support.package_sources import request

PASSWORD = "an invented password"  # noqa: S105  # A test value, never a secret.
_KIND = ExportProblemKind
_SURVEY = SurveyFacts(
    survey=SurveyId(uuid.UUID(int=1)),
    name="Carrion survey 2025",
    design=SamplingDesign.SIMPLE_RANDOM,
    contributors=2,
)


def _fields(problems: list[ExportProblem]) -> list[tuple[ExportProblemKind, str | None]]:
    return [(problem.kind, problem.field) for problem in problems]


def test_complete_metadata_give_no_problem() -> None:
    assert not metadata_problems(request(), [_SURVEY], OrganisationChoices())


def test_a_survey_without_contributors_is_named_with_its_name() -> None:
    bare = SurveyFacts(_SURVEY.survey, _SURVEY.name, _SURVEY.design, contributors=0)

    problems = metadata_problems(request(), [bare], OrganisationChoices())

    assert _fields(problems) == [(_KIND.METADATA_INCOMPLETE, "contributors")]
    assert "Carrion survey 2025" in problems[0].message


def test_a_survey_without_a_sampling_design_is_named() -> None:
    bare = SurveyFacts(_SURVEY.survey, _SURVEY.name, design=None, contributors=1)

    problems = metadata_problems(request(), [bare], OrganisationChoices())

    assert _fields(problems) == [(_KIND.METADATA_INCOMPLETE, "sampling design")]


def test_a_blank_title_and_blank_licences_are_each_named() -> None:
    blank = request(title="  ", data_licence="", media_licence=" ")

    problems = metadata_problems(blank, [_SURVEY], OrganisationChoices())

    assert _fields(problems) == [
        (_KIND.METADATA_INCOMPLETE, "title"),
        (_KIND.METADATA_INCOMPLETE, "data licence"),
        (_KIND.METADATA_INCOMPLETE, "media licence"),
    ]


def test_a_blank_data_licence_of_a_publication_is_missing_and_not_also_refused() -> None:
    asked = request(purpose=ExportPurpose.PUBLICATION, data_licence="  ")

    problems = metadata_problems(asked, [_SURVEY], OrganisationChoices())

    assert _fields(problems) == [(_KIND.METADATA_INCOMPLETE, "data licence")]


def test_a_licence_that_gbif_does_not_accept_names_the_three_that_it_does_in_order() -> None:
    asked = request(purpose=ExportPurpose.PUBLICATION, data_licence="CC BY-SA 4.0")

    problems = metadata_problems(asked, [_SURVEY], OrganisationChoices())

    assert [item.message for item in problems] == [
        "CC BY-SA 4.0 is a licence that GBIF does not accept; use CC BY 4.0, CC BY-NC 4.0, CC0"
    ]


def test_the_problems_of_the_request_come_before_the_organisation_s_and_the_survey_s() -> None:
    bare = SurveyFacts(
        survey=SurveyId(uuid.UUID(int=2)),
        name="Carrion survey 2025",
        design=None,
        contributors=0,
    )
    asked = request(title=" ", people_files=True, password=PASSWORD)

    problems = metadata_problems(asked, [bare], OrganisationChoices(people_media=False))

    assert [item.field for item in problems] == [
        "title",
        "people files",
        "sampling design",
        "contributors",
    ]


def test_a_package_for_publication_takes_only_the_three_licences_that_gbif_accepts() -> None:
    accepted = ("CC0", "CC BY 4.0", "CC BY-NC 4.0")
    for licence in (*accepted, "CC BY-SA 4.0"):
        asked = request(purpose=ExportPurpose.PUBLICATION, data_licence=licence)

        problems = metadata_problems(asked, [_SURVEY], OrganisationChoices())

        expected = [] if licence in accepted else [(_KIND.LICENCE_NOT_ACCEPTED, "data licence")]
        assert _fields(problems) == expected


def test_an_internal_package_takes_any_licence() -> None:
    internal = request(purpose=ExportPurpose.INTERNAL, data_licence="CC BY-SA 4.0")

    assert not metadata_problems(internal, [_SURVEY], OrganisationChoices())


def test_a_typed_version_that_is_no_number_is_named_for_a_publication_only() -> None:
    typed = {"version": "one point five"}

    published = metadata_problems(
        request(purpose=ExportPurpose.PUBLICATION, **typed), [_SURVEY], OrganisationChoices()
    )
    internal = metadata_problems(request(**typed), [_SURVEY], OrganisationChoices())

    assert _fields(published) == [(_KIND.METADATA_INCOMPLETE, "version")]
    assert not internal


def test_the_files_of_people_need_the_organisation_s_choice_and_a_password() -> None:
    asked = request(people_files=True)

    problems = metadata_problems(asked, [_SURVEY], OrganisationChoices(people_media=False))
    allowed = metadata_problems(asked, [_SURVEY], OrganisationChoices(people_media=True))
    locked = metadata_problems(
        request(people_files=True, password=PASSWORD),
        [_SURVEY],
        OrganisationChoices(people_media=True),
    )

    assert _fields(problems) == [
        (_KIND.METADATA_INCOMPLETE, "people files"),
        (_KIND.METADATA_INCOMPLETE, "password"),
    ]
    assert _fields(allowed) == [(_KIND.METADATA_INCOMPLETE, "password")]
    assert not locked


def test_exact_places_need_a_password_in_an_internal_package_only() -> None:
    internal = request(exact_places=True)
    published = request(exact_places=True, purpose=ExportPurpose.PUBLICATION)

    asked = metadata_problems(internal, [_SURVEY], OrganisationChoices())
    rounded = metadata_problems(published, [_SURVEY], OrganisationChoices())

    assert _fields(asked) == [(_KIND.METADATA_INCOMPLETE, "password")]
    assert not rounded


def test_a_validation_problem_names_its_file_its_column_its_row_and_its_subject() -> None:
    found = Problem("deployments.csv", 2, "cameraTilt", "deployment ST04_R1", "must be at most 90")

    (problem,) = validation_problems([found])

    assert problem == ExportProblem(
        kind=_KIND.VALIDATION_ERROR,
        file="deployments.csv",
        field="cameraTilt",
        message="row 2 (deployment ST04_R1): must be at most 90",
    )


def test_a_problem_of_a_whole_file_keeps_its_message_alone() -> None:
    found = Problem("datapackage.json", None, None, None, "cannot be read as JSON")

    (problem,) = coordinate_problems([found])

    assert (problem.kind, problem.field, problem.message) == (
        _KIND.EXACT_COORDINATE_FOUND,
        None,
        "cannot be read as JSON",
    )


def test_a_destination_without_room_is_told_apart_from_any_other_failure() -> None:
    full = stopped_problem(OSError(errno.ENOSPC, "no space left"))
    broken = stopped_problem(OSError(errno.EIO, "input/output error"))
    cancelled = stopped_problem(None)

    assert full.kind is _KIND.DESTINATION_LACKS_ROOM
    assert "no space left" in full.message
    assert broken.kind is _KIND.EXPORT_STOPPED
    assert "input/output error" in broken.message
    assert cancelled.kind is _KIND.EXPORT_STOPPED
    assert "nothing was left" in cancelled.message


def test_a_destination_that_knows_its_room_says_it_in_gigabytes_with_one_decimal() -> None:
    gigabyte = 1024**3
    error = no_room_error(Path("/media/usb"), round(5.94 * gigabyte), 14 * gigabyte)

    problem = stopped_problem(error)

    assert error.errno == errno.ENOSPC
    assert problem.kind is _KIND.DESTINATION_LACKS_ROOM
    assert problem.message == (
        "the destination lacks room: the destination has 5.9 GB free and the package needs 14.0 GB"
    )


def test_the_log_gives_the_last_problems_of_a_request_and_none_for_a_request_that_never_ran() -> (
    None
):
    runs = LastRuns()
    stopped = stopped_problem(None)

    runs.note(request(), [stopped])

    assert runs.of(request()) == [stopped]
    assert not runs.of(request(title="Another title"))


def test_a_run_that_ends_clears_what_stopped_the_one_before() -> None:
    runs = LastRuns()
    runs.note(request(), [stopped_problem(None)])

    runs.note(request(), [])

    assert not runs.of(request())


def test_the_log_forgets_the_oldest_request_beyond_its_limit() -> None:
    runs = LastRuns()
    for number in range(17):
        runs.note(request(title=f"Survey {number}"), [stopped_problem(None)])

    assert not runs.of(request(title="Survey 0"))
    assert runs.of(request(title="Survey 1"))
    assert runs.of(request(title="Survey 16"))


def test_a_run_that_ends_takes_no_place_from_the_requests_that_stopped() -> None:
    runs = LastRuns()
    for number in range(16):
        runs.note(request(title=f"Survey {number}"), [stopped_problem(None)])

    runs.note(request(title="Survey 16"), [])

    assert runs.of(request(title="Survey 0"))


@given(password=st.one_of(st.none(), st.text(min_size=1, max_size=40)))
def test_the_log_never_keeps_a_password_and_finds_the_request_whatever_the_password(
    password: str | None,
) -> None:
    runs = LastRuns()
    noted = request(exact_places=True, password=password)
    runs.note(noted, [stopped_problem(None)])

    kept = list(runs._found)  # noqa: SLF001  # pylint: disable=protected-access  # The privacy rule is what is under test.

    assert all(key.password is None for key in kept)
    assert runs.of(noted)
    assert runs.of(request(exact_places=True, password=None)) == runs.of(noted)
