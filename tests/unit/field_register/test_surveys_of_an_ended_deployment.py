"""The surveys that a deployment started by a swap or a relocation takes from the one it ends.

The rule copies the ended deployment's links of association A2 except a deleted survey's, and the
new deployment's record adds each of them as a new link (D-609, D-613, D-228). These tests build
the domain objects alone; the tests of add_visit_by_hand on the real SQLite file sit in
tests/integration/field_register.
"""

import dataclasses
import datetime as dt
import uuid

from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.domain import Camera, Deployment, Station
from pacha.field_register.records import ADDED_SURVEYS, REMOVED_SURVEYS, body_of
from pacha.shared_kernel.identifiers import OrganisationId, SurveyId
from pacha.shared_kernel.values import Interval

ORGANISATION = OrganisationId(uuid.UUID(int=7))
PLACED = dt.datetime(2026, 5, 15, 15, 0, tzinfo=dt.UTC)
SWAPPED = dt.datetime(2026, 6, 16, 15, 0, tzinfo=dt.UTC)
UTC_MINUS_5 = dt.timedelta(hours=-5)
_SURVEYS = st.frozensets(st.builds(SurveyId, st.uuids()), max_size=4)


def _deployment(camera: str, start: dt.datetime) -> Deployment:
    """Give a deployment of the camera at ST22, in no survey, from the start given."""
    return Deployment.create(
        f"ST22 {camera} {start.date()}",
        Interval(start, None),
        UTC_MINUS_5,
        Camera.create(camera, ORGANISATION),
        Station.create("ST22", ORGANISATION),
    )


def _in_surveys(surveys: frozenset[SurveyId]) -> Deployment:
    """Give CAM 207's deployment as read from the register, linked to the surveys given."""
    placed = _deployment("CAM 207", PLACED)
    return dataclasses.replace(placed, surveys=surveys, surveys_read=surveys)


@st.composite
def _surveys_and_deleted(draw: st.DrawFn) -> tuple[frozenset[SurveyId], frozenset[SurveyId]]:
    """Draw the ended deployment's surveys and the part of them that this computer deleted."""
    surveys = draw(_SURVEYS)
    deleted = draw(st.frozensets(st.sampled_from(sorted(surveys)))) if surveys else frozenset()
    return surveys, deleted


@given(_SURVEYS)
def test_the_new_deployment_holds_every_survey_of_the_ended_one(
    surveys: frozenset[SurveyId],
) -> None:
    ended = _in_surveys(surveys)

    started = _deployment("CAM 216", SWAPPED).add_surveys_of(ended, deleted=frozenset())

    assert started.surveys == surveys
    assert ended.surveys == surveys


@given(_surveys_and_deleted())
def test_the_new_deployment_leaves_out_each_deleted_survey_that_the_ended_one_keeps(
    drawn: tuple[frozenset[SurveyId], frozenset[SurveyId]],
) -> None:
    surveys, deleted = drawn
    ended = _in_surveys(surveys)

    started = _deployment("CAM 216", SWAPPED).add_surveys_of(ended, deleted=deleted)

    assert started.surveys == surveys - deleted
    assert ended.surveys == surveys


@given(_SURVEYS.filter(bool))
def test_the_new_deployment_s_record_adds_each_survey_and_removes_none(
    surveys: frozenset[SurveyId],
) -> None:
    started = _deployment("CAM 216", SWAPPED).add_surveys_of(
        _in_surveys(surveys), deleted=frozenset()
    )

    body = body_of(started)

    added = body[ADDED_SURVEYS]
    assert isinstance(added, list)  # body_of writes each change of links as a list.
    assert sorted(str(item) for item in added) == sorted(str(survey) for survey in surveys)
    assert body[REMOVED_SURVEYS] == []


def test_a_deployment_of_no_survey_starts_one_whose_record_names_no_survey() -> None:
    started = _deployment("CAM 216", SWAPPED).add_surveys_of(
        _in_surveys(frozenset()), deleted=frozenset()
    )

    body = body_of(started)

    assert started.surveys == frozenset()
    assert ADDED_SURVEYS not in body
    assert REMOVED_SURVEYS not in body


def test_only_an_ended_deployment_with_a_reason_has_a_stay_without_media() -> None:
    still_open = dataclasses.replace(
        _deployment("CAM 207", PLACED), no_media_reason="the card cracked"
    )
    ended = dataclasses.replace(still_open, period=Interval(PLACED, SWAPPED))

    assert ended.stay_without_media == Interval(PLACED, SWAPPED)
    assert still_open.stay_without_media is None
    assert dataclasses.replace(ended, no_media_reason=None).stay_without_media is None
