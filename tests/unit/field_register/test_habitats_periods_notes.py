"""Tests of the rules and values behind habitats, periods without work, distances and notes."""

import datetime as dt
import math
import uuid

import pydantic
import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.bodies import NotesAnswerBody
from pacha.field_register.domain import (
    Habitat,
    HabitatId,
    KeptAnswer,
    KeptAnswerId,
    ReferenceDistance,
    Station,
)
from pacha.field_register.records import (
    COORDINATORS_ONLY,
    ONLY_FOR_COORDINATORS,
    ROW_OF,
)
from pacha.field_register.rules import (
    PeriodFit,
    checked_distance,
    fit_of,
    next_number,
    nights_in,
    stay_in,
)
from pacha.shared_kernel.dtos import Period
from pacha.shared_kernel.enumerations import FileState, RegisterNotesAnswer
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import MediaId, OrganisationId, VisitId
from pacha.shared_kernel.values import Interval

OFFSET = dt.timedelta(hours=-5)
LOCAL = dt.timezone(OFFSET)
# Placed at 09:00 on 15 May 2026, local time; retrieved at 10:00 on 30 June 2026.
PLACED = dt.datetime(2026, 5, 15, 9, 0, tzinfo=LOCAL)
RETRIEVED = dt.datetime(2026, 6, 30, 10, 0, tzinfo=LOCAL)
ENDED = Interval(PLACED, RETRIEVED)
RUNNING = Interval(PLACED, None)
NOW = dt.datetime(2026, 10, 19, 15, 0, tzinfo=dt.UTC)
ORGANISATION = OrganisationId(uuid.UUID(int=7))


def _days(first: tuple[int, int], last: tuple[int, int]) -> Period:
    return Period(start=dt.date(2026, *first), end=dt.date(2026, *last))


@pytest.mark.parametrize(
    ("period", "deployment", "fit"),
    [
        (_days((5, 15), (5, 20)), ENDED, PeriodFit.INSIDE),
        (_days((5, 14), (5, 20)), ENDED, PeriodFit.OUTSIDE),
        (_days((6, 25), (6, 30)), ENDED, PeriodFit.INSIDE),
        (_days((6, 25), (7, 1)), ENDED, PeriodFit.OUTSIDE),
        (_days((10, 12), (10, 19)), RUNNING, PeriodFit.INSIDE),
        (_days((10, 12), (10, 20)), RUNNING, PeriodFit.OUTSIDE),
        (_days((6, 1), (6, 1)), ENDED, PeriodFit.NO_NIGHT),
        (_days((6, 2), (6, 1)), ENDED, PeriodFit.NO_NIGHT),
    ],
    ids=[
        "from the placement day",
        "from the day before the placement",
        "up to the retrieval day",
        "up to the day after the retrieval",
        "up to today while it runs",
        "up to tomorrow while it runs",
        "one day, no night",
        "its end before its start",
    ],
)
def test_a_period_fits_by_the_local_days_of_its_deployment(
    period: Period, deployment: Interval[dt.datetime], fit: PeriodFit
) -> None:
    assert fit_of(period, deployment, OFFSET, NOW) is fit


def test_the_local_day_decides_where_a_utc_instant_falls() -> None:
    # 02:00 UTC on 15 May is 21:00 on 14 May at UTC-5, so the deployment starts on 14 May.
    late = Interval(dt.datetime(2026, 5, 15, 2, 0, tzinfo=dt.UTC), None)

    assert fit_of(_days((5, 14), (5, 16)), late, OFFSET, NOW) is PeriodFit.INSIDE


def test_seven_nights_run_from_the_first_midnight_to_the_last() -> None:
    stay = stay_in(_days((9, 20), (9, 27)), RUNNING, OFFSET)

    assert stay == Interval(
        dt.datetime(2026, 9, 20, tzinfo=LOCAL), dt.datetime(2026, 9, 27, tzinfo=LOCAL)
    )
    assert nights_in(stay, OFFSET) == 7


def test_a_period_from_the_placement_day_starts_at_the_placement() -> None:
    stay = stay_in(_days((5, 15), (5, 20)), ENDED, OFFSET)

    assert stay.start == PLACED
    assert nights_in(stay, OFFSET) == 5


@given(
    first=st.integers(min_value=0, max_value=45),
    length=st.integers(min_value=1, max_value=46),
)
def test_every_fitting_period_keeps_its_nights_inside_the_deployment(
    first: int, length: int
) -> None:
    start = PLACED.date() + dt.timedelta(days=first)
    period = Period(start=start, end=start + dt.timedelta(days=length))
    if fit_of(period, ENDED, OFFSET, NOW) is not PeriodFit.INSIDE:
        assert period.end > RETRIEVED.date()
        return

    stay = stay_in(period, ENDED, OFFSET)

    assert stay.start >= PLACED
    assert stay.end is not None
    assert stay.end <= RETRIEVED
    assert nights_in(stay, OFFSET) == length


@pytest.mark.parametrize(
    ("numbers", "number"), [([], 1), ([1], 2), ([1, 2, 5], 6)], ids=["first", "second", "gap"]
)
def test_a_new_habitat_takes_one_after_the_highest_number(numbers: list[int], number: int) -> None:
    assert next_number(numbers) == number


@given(st.sets(st.integers(min_value=1, max_value=10_000)))
def test_a_new_number_is_held_by_no_habitat(numbers: set[int]) -> None:
    number = next_number(numbers)

    assert number not in numbers
    assert all(number > held for held in numbers)


@pytest.mark.parametrize("distance", [0.0, -1.5, math.nan, math.inf])
def test_a_distance_that_no_photo_has_is_refused_at_its_parameter(distance: float) -> None:
    with pytest.raises(InvalidInputError, match="positive number of metres") as refused:
        checked_distance(distance)

    assert refused.value.location == "distance"
    assert str(distance) not in str(refused.value)


@given(st.floats(min_value=1e-6, max_value=1e6, allow_nan=False))
def test_a_positive_distance_passes_unchanged(distance: float) -> None:
    assert checked_distance(distance) == distance


def test_a_reference_distance_checks_its_metres() -> None:
    medium = MediaId(uuid.UUID(int=3))

    assert ReferenceDistance.create(medium, 2.5).distance_metres == 2.5
    with pytest.raises(InvalidInputError, match="positive number of metres"):
        ReferenceDistance.create(medium, -2.5)


def test_a_habitat_needs_a_name_to_be_found_by() -> None:
    habitat = Habitat.create(3, "páramo", ORGANISATION)

    assert (habitat.number, habitat.name, habitat.organisation) == (3, "páramo", ORGANISATION)
    with pytest.raises(ValueError, match="needs a name"):
        Habitat.create(4, "  ", ORGANISATION)


def test_a_station_adds_its_first_habitat_and_replaces_a_later_one() -> None:
    station = Station.create("ST06", ORGANISATION)
    first = Habitat(id=HabitatId(uuid.UUID(int=1)), number=1, name="a", organisation=ORGANISATION)
    second = Habitat(id=HabitatId(uuid.UUID(int=2)), number=2, name="b", organisation=ORGANISATION)

    placed = station.add_habitat(first)
    replaced = placed.replace_habitat(second)

    assert (placed.habitat, replaced.habitat) == (first.id, second.id)
    with pytest.raises(ValueError, match="has a habitat already"):
        placed.add_habitat(second)
    with pytest.raises(ValueError, match="no habitat to replace"):
        station.replace_habitat(second)


def test_a_kept_answer_enters_the_bin_with_its_time() -> None:
    kept = KeptAnswer(
        id=KeptAnswerId(uuid.UUID(int=5)),
        question="Observaciones",
        text="Rain since dawn",
        recording=None,
        file_state=FileState.AVAILABLE,
        file_state_since=None,
        visit=VisitId(uuid.UUID(int=6)),
    )

    binned = kept.send_to_bin(FileState.IN_THE_RECYCLE_BIN, NOW)

    assert (binned.file_state, binned.file_state_since) == (FileState.IN_THE_RECYCLE_BIN, NOW)
    assert (binned.text, binned.id) == (kept.text, kept.id)


@pytest.mark.parametrize(
    ("answer", "binned_at", "kept"),
    [
        (RegisterNotesAnswer.ERASE, None, ()),
        (RegisterNotesAnswer.STILL_NEEDED, NOW, ()),
        (RegisterNotesAnswer.STILL_NEEDED, None, (KeptAnswerId(uuid.UUID(int=5)),)),
    ],
    ids=["erase without its time", "still needed with a time", "still needed that bins"],
)
def test_an_answer_body_that_breaks_its_rule_is_refused(
    answer: RegisterNotesAnswer, binned_at: dt.datetime | None, kept: tuple[KeptAnswerId, ...]
) -> None:
    with pytest.raises(pydantic.ValidationError, match="only an answer of Erase"):
        NotesAnswerBody(answer=answer, binned_at=binned_at, kept_answers=kept)


# A type that travels only to the coordinators' folder has no shared record, so no member's
# computer writes its row.
@pytest.mark.parametrize("record_type", sorted(COORDINATORS_ONLY.keys() - ONLY_FOR_COORDINATORS))
def test_every_column_kept_for_coordinators_admits_null(record_type: str) -> None:
    # A member's computer writes the row from the shared record, which leaves these columns out.
    # pylint: disable-next=protected-access  # Peewee keeps a model's fields in _meta.
    fields = ROW_OF[record_type]._meta.fields  # noqa: SLF001  # Peewee keeps them there.

    assert all(fields[column].null for column in COORDINATORS_ONLY[record_type])
