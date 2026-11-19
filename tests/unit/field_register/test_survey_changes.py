"""The pure rules and domain steps of the survey commands: nights, digests, restores (UC-35).

The last tests read the body of a deployment's record, which names only the survey links that
its act adds and removes (D-609).
"""

import dataclasses
import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.domain import (
    Camera,
    Contributor,
    Deployment,
    Station,
    Survey,
    SurveyRegrouping,
    SurveyRestore,
)
from pacha.field_register.records import ADDED_SURVEYS, REMOVED_SURVEYS, body_of
from pacha.field_register.rules import (
    grouping_digest,
    nights_between,
    nights_inside,
    working_nights,
)
from pacha.shared_kernel.enumerations import ContributorKind, SamplingDesign
from pacha.shared_kernel.identifiers import DeploymentId, OrganisationId, RecordId, SurveyId
from pacha.shared_kernel.values import Interval

DELETED_AT = dt.datetime(2026, 10, 3, 9, 0, tzinfo=dt.UTC)
ORGANISATION = OrganisationId(uuid.UUID(int=7))
MARCH = Interval(dt.date(2026, 3, 1), dt.date(2026, 3, 31))
_DAYS = st.dates(min_value=dt.date(2025, 1, 1), max_value=dt.date(2027, 12, 31))


def _survey(deleted_at: dt.datetime | None = None, record: RecordId | None = None) -> Survey:
    survey = Survey.create(
        "Pilot 2024",
        "PIL24",
        Interval(dt.date(2024, 1, 1), dt.date(2024, 12, 31)),
        ORGANISATION,
        SamplingDesign.SYSTEMATIC_RANDOM,
    )
    return dataclasses.replace(survey, deleted_at=deleted_at, record=record)


def _deployment(number: int) -> DeploymentId:
    return DeploymentId(uuid.UUID(int=number))


def _survey_id(number: int) -> SurveyId:
    return SurveyId(uuid.UUID(int=number))


_SURVEYS = st.frozensets(st.sampled_from([_survey_id(number) for number in range(1, 6)]))


def _placed(surveys: set[Survey]) -> Deployment:
    """Place CAM 207 at ST22 on 15 May 2026, in the surveys given."""
    return Deployment.create(
        "ST22-CAM207-20260515",
        Interval(dt.datetime(2026, 5, 15, 15, tzinfo=dt.UTC), None),
        dt.timedelta(hours=-5),
        Camera.create("CAM 207", ORGANISATION),
        Station.create("ST22", ORGANISATION),
        surveys=surveys,
    )


def _listed(body: dict[str, object], key: str) -> set[str]:
    listed = body.get(key, [])
    assert isinstance(listed, list)  # body_of writes each change of links as a list.
    return {str(item) for item in listed}


def test_a_period_without_work_leaves_its_nights_out_up_to_its_last_day() -> None:
    idle = [Interval(dt.date(2026, 3, 4), dt.date(2026, 3, 6))]

    nights = working_nights(dt.date(2026, 3, 1), dt.date(2026, 3, 11), idle)

    assert [night.day for night in nights] == [1, 2, 3, 6, 7, 8, 9, 10]


def test_an_open_period_without_work_leaves_out_every_night_after_its_start() -> None:
    idle = [Interval(dt.date(2026, 3, 4), None)]

    nights = working_nights(dt.date(2026, 3, 1), dt.date(2026, 3, 11), idle)

    assert [night.day for night in nights] == [1, 2, 3]


@given(_DAYS, st.integers(0, 60), st.lists(st.tuples(_DAYS, st.integers(0, 30)), max_size=3))
def test_working_nights_are_the_stay_s_nights_outside_every_idle_period(
    first: dt.date, length: int, spans: list[tuple[dt.date, int]]
) -> None:
    idle = [Interval(start, start + dt.timedelta(days=days)) for start, days in spans]

    nights = working_nights(first, first + dt.timedelta(days=length), idle)

    every = nights_between(first, first + dt.timedelta(days=length))
    assert set(nights) <= set(every)
    for night in set(every) - set(nights):
        assert any(p.start <= night < (p.end or dt.date.max) for p in idle)


@pytest.mark.parametrize(
    ("night", "counted"),
    [
        (dt.date(2026, 2, 28), 0),
        (dt.date(2026, 3, 1), 1),
        (dt.date(2026, 3, 31), 1),
        (dt.date(2026, 4, 1), 0),
    ],
)
def test_a_survey_counts_a_night_on_both_days_of_its_period_and_none_outside(
    night: dt.date, counted: int
) -> None:
    assert nights_inside([night], MARCH) == counted


def test_a_deployment_across_two_surveys_counts_in_each_only_inside_its_period() -> None:
    nights = nights_between(dt.date(2025, 10, 20), dt.date(2026, 1, 20))

    in_2025 = nights_inside(nights, Interval(dt.date(2025, 2, 1), dt.date(2025, 10, 31)))
    in_2026 = nights_inside(nights, Interval(dt.date(2026, 1, 12), dt.date(2026, 11, 30)))

    assert (in_2025, in_2026) == (12, 8)


@given(st.lists(_DAYS, max_size=40), _DAYS, st.integers(0, 400), st.integers(0, 30))
def test_a_longer_period_never_counts_fewer_nights(
    nights: list[dt.date], start: dt.date, length: int, more: int
) -> None:
    shorter = Interval(start, start + dt.timedelta(days=length))
    longer = Interval(start, start + dt.timedelta(days=length + more))

    assert nights_inside(nights, shorter) <= nights_inside(nights, longer)
    assert nights_inside(nights, Interval(start, None)) >= nights_inside(nights, longer)


@given(st.sets(st.uuids(), max_size=12))
def test_the_digest_of_a_survey_s_deployments_ignores_their_order(found: set[uuid.UUID]) -> None:
    listed = sorted(found, key=str)

    assert grouping_digest(listed) == grouping_digest(list(reversed(listed)))


def test_one_deployment_swapped_for_another_changes_the_digest() -> None:
    before = grouping_digest([_deployment(1), _deployment(2)])

    after = grouping_digest([_deployment(1), _deployment(3)])

    assert before != after


def test_a_change_that_adds_and_removes_the_same_deployment_is_refused() -> None:
    with pytest.raises(ValueError, match="both adds and removes"):
        SurveyRegrouping(frozenset({_deployment(1)}), frozenset({_deployment(1), _deployment(2)}))


def test_a_revision_keeps_what_the_change_leaves_out_and_carries_its_links() -> None:
    survey = _survey()

    revised = survey.revise(None, None, SamplingDesign.TARGETED, {_deployment(1)}, None)

    assert (revised.name, revised.period) == (survey.name, survey.period)
    assert revised.sampling_design is SamplingDesign.TARGETED
    assert revised.regrouping == SurveyRegrouping(frozenset({_deployment(1)}), frozenset())
    assert revised == dataclasses.replace(survey, sampling_design=SamplingDesign.TARGETED)


def test_a_restore_keeps_the_deletion_the_name_and_the_record_it_replaced() -> None:
    record = RecordId(uuid.UUID(int=40))
    survey = _survey(deleted_at=DELETED_AT, record=record)

    restored = survey.restore(None, "Pilot 2024 (restored)", grouped="ab")

    assert (restored.deleted_at, restored.name) == (None, "Pilot 2024 (restored)")
    kept = SurveyRestore(deleted_at=DELETED_AT, name="Pilot 2024", record=record, grouped="ab")
    assert restored.last_restore == kept


def test_a_restore_without_a_fix_keeps_the_name() -> None:
    restored = _survey(deleted_at=DELETED_AT).restore(None, None, grouped="ab")

    assert restored.name == "Pilot 2024"


def test_a_survey_that_is_not_deleted_has_nothing_to_restore() -> None:
    with pytest.raises(ValueError, match="not deleted"):
        _survey().restore(None, None, grouped="ab")


def test_the_undo_puts_back_the_deletion_and_the_name_and_forgets_the_restore() -> None:
    restored = _survey(deleted_at=DELETED_AT).restore(None, "Pilot 2024 (restored)", grouped="ab")
    before = restored.record_before_restore()

    undone = restored.undo_restore(before.deleted_at, before.name)

    assert (undone.deleted_at, undone.name, undone.last_restore) == (DELETED_AT, "Pilot 2024", None)
    with pytest.raises(LookupError, match="no restore"):
        undone.record_before_restore()


def test_a_removed_contributor_keeps_everything_but_gains_its_removal_time() -> None:
    contributor = Contributor.create("field", ContributorKind.PERSON, _survey(), "Dara Quill", None)

    removed = contributor.destroy(DELETED_AT)

    assert removed == dataclasses.replace(contributor, removed_at=DELETED_AT)
    assert contributor.removed_at is None


def test_a_new_deployment_s_record_adds_it_to_each_of_its_surveys() -> None:
    surveys = {_survey(), _survey()}

    body = body_of(_placed(surveys))

    assert body[ADDED_SURVEYS] == sorted(str(survey.id) for survey in surveys)
    assert body[REMOVED_SURVEYS] == []


def test_an_act_that_keeps_the_surveys_it_read_writes_no_change_of_links() -> None:
    placed = _placed({_survey()})
    read = dataclasses.replace(placed, surveys_read=placed.surveys)

    body = body_of(dataclasses.replace(read, camera_height=1.2))

    assert ADDED_SURVEYS not in body
    assert REMOVED_SURVEYS not in body


@given(read=_SURVEYS, written=_SURVEYS)
def test_a_deployment_s_record_names_only_the_links_its_act_changes(
    read: frozenset[SurveyId], written: frozenset[SurveyId]
) -> None:
    deployment = dataclasses.replace(_placed(set()), surveys=written, surveys_read=read)

    body: dict[str, object] = dict(body_of(deployment))

    added, removed = _listed(body, ADDED_SURVEYS), _listed(body, REMOVED_SURVEYS)
    assert added == {str(item) for item in written - read}
    assert removed == {str(item) for item in read - written}
    assert (ADDED_SURVEYS in body) == (read != written)
