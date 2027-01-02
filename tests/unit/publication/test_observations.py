"""Unit and property tests of the rule that turns what the fields gave into observations.

The rule places values that a level of evidence already picked, so each test hands it the values
of fields, such as the values that Annotation kept for each Final field, and reads the rows that
come out (UC-11 main.2, D-688, D-808, D-1046). No test counts an answer, because the rule counts
none.
"""

import dataclasses
import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.publication.observations import observations_of
from pacha.publication.rows import (
    FieldFacts,
    FieldValues,
    ObservationRow,
    ObservationTag,
    ObservationType,
    SequenceRow,
    SpanRow,
    TrackRow,
    ValueFacts,
)
from pacha.shared_kernel.enumerations import ClassificationMethod, FinalKind, TrackKind
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    MediaId,
    SequenceId,
    TrackId,
)
from tests.support.publication_facts import field_facts, value_facts

DEPLOYMENT = DeploymentId(uuid.UUID(int=1))
START = dt.datetime(2025, 3, 3, 14, 0, tzinfo=dt.UTC)
SEQUENCE = SequenceRow(
    id=SequenceId(uuid.UUID(int=2)),
    deployment=DEPLOYMENT,
    start=START,
    end=START + dt.timedelta(seconds=5),
    media=(MediaId(uuid.UUID(int=3)),),
)


def _track(
    number: int, kind: TrackKind = TrackKind.ANIMAL, individual: str | None = None
) -> TrackRow:
    return TrackRow(
        id=TrackId(uuid.UUID(int=100 + number)),
        sequence=SEQUENCE.id,
        number=number,
        kind=kind,
        individual=individual,
    )


def _gave(  # pylint: disable=too-many-arguments  # One keyword per fact of a field.
    field: FieldFacts,
    *values: ValueFacts,
    track: TrackRow | None = None,
    kind: FinalKind = FinalKind.VALUE,
    number: float | None = None,
    method: ClassificationMethod = ClassificationMethod.HUMAN,
) -> FieldValues:
    return FieldValues(
        sequence=SEQUENCE.id,
        track=None if track is None else track.id,
        field=field,
        kind=kind,
        number=number,
        values=values,
        method=method,
    )


SPECIES = field_facts("Species", "scientificName")
COUNT = field_facts("Count", "count")
TYPE = field_facts("Observation type", "observationType")
SEX = field_facts("Sex", "sex")
LIFE_STAGE = field_facts("Life stage", "lifeStage")
BEHAVIOUR = field_facts("Behaviour", "behavior")
TAPIR = value_facts("Mountain tapir", scientific_name="Tapirus pinchaque")


def _one(*fields: FieldValues, tracks: tuple[TrackRow, ...] = ()) -> ObservationRow:
    rows = observations_of([SEQUENCE], tracks, fields)
    assert len(rows) == 1
    return rows[0]


def test_a_species_that_became_final_as_a_genus_goes_out_at_that_rank() -> None:
    genus = value_facts("Tapirs", scientific_name="Tapirus")

    row = _one(_gave(SPECIES, genus))

    assert (row.scientific_name, row.observation_type) == ("Tapirus", ObservationType.ANIMAL)


def test_an_observation_carries_its_sequence_as_the_event_and_its_deployment() -> None:
    row = _one(_gave(SPECIES, TAPIR))

    assert (row.sequence, row.deployment, row.event_start, row.event_end) == (
        SEQUENCE.id,
        DEPLOYMENT,
        SEQUENCE.start,
        SEQUENCE.end,
    )


def test_each_column_takes_the_term_or_the_number_of_its_field() -> None:
    adult = value_facts("Adult", term="adult")
    male = value_facts("Male", term="male")

    row = _one(
        _gave(SPECIES, TAPIR), _gave(COUNT, number=2.0), _gave(LIFE_STAGE, adult), _gave(SEX, male)
    )

    assert (row.count, row.life_stage, row.sex) == (2, "adult", "male")


@pytest.mark.parametrize(("number", "count"), [(2.0, 2), (2.5, 2), (3.5, 4), (2.6, 3)])
def test_a_count_that_is_no_whole_number_rounds_to_the_nearest_animal(
    number: float, count: int
) -> None:
    row = _one(_gave(SPECIES, TAPIR), _gave(COUNT, number=number))

    assert row.count == count


def test_a_value_with_no_term_leaves_its_column_empty() -> None:
    # Camtrap DP has no word for an unknown life stage, so the column stays empty (D-353).
    row = _one(_gave(SPECIES, TAPIR), _gave(LIFE_STAGE, value_facts("Not sure")))

    assert row.life_stage is None


def test_a_list_field_that_took_two_values_gives_one_observation_for_each() -> None:
    walks, eats = value_facts("Walks"), value_facts("Eats")

    rows = observations_of([SEQUENCE], [], [_gave(SPECIES, TAPIR), _gave(BEHAVIOUR, walks, eats)])

    assert [(row.behavior, row.scientific_name) for row in rows] == [
        ("Eats", "Tapirus pinchaque"),
        ("Walks", "Tapirus pinchaque"),
    ]
    assert rows[0].observation_id != rows[1].observation_id


def test_a_behaviour_that_nobody_gave_leaves_one_observation_with_no_behaviour() -> None:
    row = _one(_gave(SPECIES, TAPIR), _gave(BEHAVIOUR, kind=FinalKind.NOT_VISIBLE))

    assert row.behavior is None


def _span(track: TrackRow, value: ValueFacts, first: int, last: int) -> SpanRow:
    moment = START + dt.timedelta(seconds=first)
    return SpanRow(track.id, value.id, moment, START + dt.timedelta(seconds=last))


def test_each_span_of_a_behaviour_gives_one_observation_from_its_start_to_its_end() -> None:
    walks, eats, track = value_facts("Walks"), value_facts("Eats"), _track(1)
    # The two spans of walking start together, and the later one comes first in the list.
    spans = [_span(track, walks, 1, 4), _span(track, walks, 1, 2)]
    fields = [_gave(SPECIES, TAPIR, track=track), _gave(BEHAVIOUR, walks, eats, track=track)]

    rows = observations_of([SEQUENCE], [track], fields, spans=spans)

    assert [(row.behavior, row.event_start, row.event_end) for row in rows] == [
        ("Eats", SEQUENCE.start, SEQUENCE.end),
        ("Walks", spans[1].start, spans[1].end),
        ("Walks", spans[0].start, spans[0].end),
    ]
    assert len({row.observation_id for row in rows}) == 3
    assert rows == observations_of([SEQUENCE], [track], fields, spans=spans)


def test_the_span_of_a_behaviour_that_no_field_gives_adds_no_observation() -> None:
    walks, eats, track = value_facts("Walks"), value_facts("Eats"), _track(1)
    other = _track(2)
    # One span is of a value that stays out, as a restricted field's is, and the other is of
    # another animal.
    spans = [_span(track, eats, 1, 2), _span(other, walks, 1, 2)]

    rows = observations_of([SEQUENCE], [track], [_gave(BEHAVIOUR, walks)], spans=spans)

    assert [(row.event_start, row.event_end) for row in rows] == [(SEQUENCE.start, SEQUENCE.end)]


def test_two_spans_of_a_behaviour_that_end_together_get_different_identifiers() -> None:
    walks, track = value_facts("Walks"), _track(1)
    spans = [_span(track, walks, 1, 9), _span(track, walks, 7, 9)]

    rows = observations_of([SEQUENCE], [track], [_gave(BEHAVIOUR, walks, track=track)], spans=spans)

    assert len({row.observation_id for row in rows}) == 2


def test_a_behaviour_that_the_period_cut_away_leaves_its_animal_a_row_without_it() -> None:
    walks, first, second = value_facts("Walks"), _track(1), _track(2)
    # One field of the whole sequence gives both animals the behaviour, and the period cut away
    # only the first one's spans.
    fields = [_gave(COUNT, number=2), _gave(BEHAVIOUR, walks)]

    rows = observations_of([SEQUENCE], [first, second], fields, cut_away={(first.id, walks.id)})

    assert [(row.track, row.behavior, row.count) for row in rows] == [
        (first.id, None, 2),
        (second.id, "Walks", 2),
    ]


def test_two_sequences_with_the_same_facts_get_different_identifiers() -> None:
    other = dataclasses.replace(SEQUENCE, id=SequenceId(uuid.UUID(int=9)))
    fields = [
        _gave(SPECIES, TAPIR),
        dataclasses.replace(_gave(SPECIES, TAPIR), sequence=other.id),
    ]

    rows = observations_of([SEQUENCE, other], [], fields)

    assert len({row.observation_id for row in rows}) == 2


def test_the_identifiers_repeat_on_every_export_of_the_same_facts() -> None:
    fields = [_gave(SPECIES, TAPIR)]

    first = observations_of([SEQUENCE], [], fields)
    again = observations_of([SEQUENCE], [], fields)

    assert [row.observation_id for row in first] == [row.observation_id for row in again]


def test_a_number_field_and_a_list_field_with_no_column_go_out_as_tags() -> None:
    tail, coat = field_facts("Tail"), field_facts("Coat")

    row = _one(
        _gave(SPECIES, TAPIR),
        _gave(tail, number=12.5),
        _gave(coat, value_facts("Wet"), value_facts("Dark")),
    )

    assert row.tags == (
        ObservationTag("Coat", "Dark", coat.id),
        ObservationTag("Coat", "Wet", coat.id),
        ObservationTag("Tail", "12.5", tail.id),
    )


@pytest.mark.parametrize(
    ("number", "text"), [(2.0, "2"), (12.5, "12.5"), (0.1, "0.1"), (1234567.0, "1234567")]
)
def test_a_number_goes_out_as_a_tag_without_a_trailing_zero_or_an_exponent(
    number: float, text: str
) -> None:
    tail = field_facts("Tail")

    row = _one(_gave(SPECIES, TAPIR), _gave(tail, number=number))

    assert row.tags == (ObservationTag("Tail", text, tail.id),)


def test_a_field_that_was_not_visible_or_unknown_gives_no_tag() -> None:
    coat, tail = field_facts("Coat"), field_facts("Tail")

    # A field answered without value holds no value in Annotation; the rule does not rely on it.
    row = _one(
        _gave(SPECIES, TAPIR),
        _gave(coat, value_facts("Wet"), kind=FinalKind.UNKNOWN),
        _gave(tail, number=3.0, kind=FinalKind.NOT_VISIBLE),
    )

    assert row.tags == ()


def test_a_field_with_a_column_that_no_task_fills_leaves_no_trace() -> None:
    # The standard has a column for the field, so it is no tag; no rule fills the column yet.
    row = _one(
        _gave(SPECIES, TAPIR), _gave(field_facts("Individual position", "individualPositionRadius"))
    )

    assert (row.tags, row.comments) == ((), None)


@pytest.mark.parametrize(
    ("term", "expected"),
    [
        ("animal", ObservationType.ANIMAL),
        ("human", ObservationType.HUMAN),
        ("vehicle", ObservationType.VEHICLE),
        ("blank", ObservationType.BLANK),
    ],
)
def test_the_type_is_the_term_of_the_value_that_the_type_field_took(
    term: str, expected: ObservationType
) -> None:
    row = _one(_gave(TYPE, value_facts("Type", term=term)))

    assert row.observation_type is expected


@pytest.mark.parametrize("kind", [FinalKind.NOT_VISIBLE, FinalKind.UNKNOWN])
def test_a_type_that_was_not_visible_or_unknown_goes_out_as_unknown(kind: FinalKind) -> None:
    row = _one(_gave(SPECIES, TAPIR), _gave(TYPE, kind=kind))

    assert (row.observation_type, row.scientific_name) == (
        ObservationType.UNKNOWN,
        "Tapirus pinchaque",
    )


def test_a_species_with_no_type_is_an_animal_and_nothing_else_is_unclassified() -> None:
    animal = _one(_gave(SPECIES, TAPIR))
    nothing = _one(_gave(COUNT, number=1.0))

    assert (animal.observation_type, nothing.observation_type) == (
        ObservationType.ANIMAL,
        ObservationType.UNCLASSIFIED,
    )


def test_a_value_with_a_term_that_the_standard_lacks_leaves_the_type_to_the_species() -> None:
    row = _one(_gave(SPECIES, TAPIR), _gave(TYPE, value_facts("Other", term="ghost")))

    assert row.observation_type is ObservationType.ANIMAL


@pytest.mark.parametrize("kind", [FinalKind.NOT_VISIBLE, FinalKind.UNKNOWN])
def test_a_species_that_nobody_could_name_goes_out_as_unknown_without_a_scientific_name(
    kind: FinalKind,
) -> None:
    # The species field keeps a value here, to show that the answer decides and not the value.
    row = _one(_gave(SPECIES, TAPIR, kind=kind), _gave(COUNT, number=1.0))

    assert (row.scientific_name, row.observation_type) == (None, ObservationType.UNKNOWN)


def test_a_type_value_decides_ahead_of_a_species_that_nobody_could_name() -> None:
    row = _one(
        _gave(SPECIES, kind=FinalKind.UNKNOWN), _gave(TYPE, value_facts("Person", term="human"))
    )

    assert row.observation_type is ObservationType.HUMAN


@pytest.mark.parametrize(
    ("field", "first", "second", "column", "expected"),
    [
        (
            LIFE_STAGE,
            value_facts("Adult"),
            value_facts("Juvenile", term="juvenile"),
            "life_stage",
            "juvenile",
        ),
        (SPECIES, value_facts("Animal"), TAPIR, "scientific_name", "Tapirus pinchaque"),
    ],
)
def test_a_value_with_no_term_or_scientific_name_gives_way_to_the_next_one_that_has_it(
    field: FieldFacts, first: ValueFacts, second: ValueFacts, column: str, expected: str
) -> None:
    # The first value comes first by name and holds neither a term nor a scientific name, so only
    # the skip reaches the second.
    row = _one(_gave(field, first, second))

    assert getattr(row, column) == expected


def test_a_count_that_was_not_visible_or_unknown_gives_no_count() -> None:
    row = _one(_gave(SPECIES, TAPIR), _gave(COUNT, number=2.0, kind=FinalKind.UNKNOWN))

    assert row.count is None


def test_a_field_of_the_whole_sequence_applies_to_each_track_and_a_track_field_to_its_own() -> None:
    first, second = _track(1, individual="T-001"), _track(2)

    rows = observations_of(
        [SEQUENCE],
        [second, first],
        [_gave(TYPE, value_facts("Animal", term="animal")), _gave(SPECIES, TAPIR, track=first)],
    )

    assert [(row.individual, row.scientific_name) for row in rows] == [
        ("T-001", "Tapirus pinchaque"),
        (None, None),
    ]


def test_a_track_that_no_field_reached_gives_no_observation() -> None:
    first, second = _track(1, individual="T-001"), _track(2, individual="T-002")

    rows = observations_of([SEQUENCE], [first, second], [_gave(SPECIES, TAPIR, track=second)])

    assert [row.individual for row in rows] == ["T-002"]


def test_an_observation_names_a_machine_only_when_every_field_that_gave_it_came_from_a_model() -> (
    None
):
    machine = ClassificationMethod.MACHINE

    by_models = _one(
        _gave(SPECIES, TAPIR, method=machine), _gave(COUNT, number=2.0, method=machine)
    )
    by_both = _one(_gave(SPECIES, TAPIR, method=machine), _gave(COUNT, number=2.0))
    by_people = _one(_gave(SPECIES, TAPIR))

    assert [row.classification_method for row in (by_models, by_both, by_people)] == [
        ClassificationMethod.MACHINE,
        ClassificationMethod.HUMAN,
        ClassificationMethod.HUMAN,
    ]


def test_a_sequence_that_no_field_reached_gives_no_observation() -> None:
    with_a_track = observations_of([SEQUENCE], [_track(1)], [])
    without_a_track = observations_of([SEQUENCE], [], [])

    assert (with_a_track, without_a_track) == ([], [])


def test_a_sequence_that_a_level_names_as_unclassified_gives_one_machine_observation() -> None:
    tracks = [_track(1, individual="T-01"), _track(2)]

    rows = observations_of([SEQUENCE], tracks, [], unclassified={SEQUENCE.id})

    assert [
        (row.observation_type, row.scientific_name, row.individual, row.classification_method)
        for row in rows
    ] == [(ObservationType.UNCLASSIFIED, None, None, ClassificationMethod.MACHINE)]


def test_a_sequence_that_a_field_reached_gives_its_own_rows_when_named_unclassified() -> None:
    fields = [_gave(SPECIES, TAPIR, method=ClassificationMethod.MACHINE)]

    rows = observations_of([SEQUENCE], [], fields, unclassified={SEQUENCE.id})

    assert [(row.observation_type, row.scientific_name) for row in rows] == [
        (ObservationType.ANIMAL, "Tapirus pinchaque")
    ]


def test_a_sequence_that_a_level_does_not_name_as_unclassified_still_gives_none() -> None:
    other = dataclasses.replace(SEQUENCE, id=SequenceId(uuid.UUID(int=9)))

    rows = observations_of([SEQUENCE, other], [], [], unclassified={other.id})

    assert [row.sequence for row in rows] == [other.id]


def test_a_sequence_with_no_track_gives_one_observation_with_no_individual() -> None:
    row = _one(_gave(TYPE, value_facts("Blank", term="blank")))

    assert (row.observation_type, row.individual) == (ObservationType.BLANK, None)


def test_the_observations_follow_the_order_of_the_sequences_then_of_the_tracks() -> None:
    later = SequenceRow(
        id=SequenceId(uuid.UUID(int=9)),
        deployment=DEPLOYMENT,
        start=START + dt.timedelta(days=1),
        end=START + dt.timedelta(days=1),
        media=(),
    )
    tracks = [_track(2, individual="T-002"), _track(1, individual="T-001")]
    fields = [
        _gave(SPECIES, TAPIR),
        FieldValues(later.id, None, SPECIES, FinalKind.VALUE, None, (TAPIR,)),
    ]

    rows = observations_of([SEQUENCE, later], tracks, fields)

    assert [(row.sequence, row.individual) for row in rows] == [
        (SEQUENCE.id, "T-001"),
        (SEQUENCE.id, "T-002"),
        (later.id, None),
    ]
    assert len({row.observation_id for row in rows}) == 3


_ADULT = value_facts("Adult", term="adult")
_STAGES = [
    _ADULT,
    value_facts("Juvenile", term="juvenile"),
    value_facts("Subadult", term="subadult"),
]


@given(st.permutations(_STAGES))
def test_a_field_that_took_several_values_gives_the_term_of_the_first_by_name(
    shuffled: list[ValueFacts],
) -> None:
    row = _one(_gave(SPECIES, TAPIR), _gave(LIFE_STAGE, *shuffled))

    assert row.life_stage == "adult"


_TRACK = _track(1)
# Five fields of one animal: a species, a count, two behaviours, two tags and a number tag.
_FIELDS = [
    _gave(SPECIES, TAPIR, track=_TRACK),
    _gave(COUNT, number=2.0, track=_TRACK),
    _gave(BEHAVIOUR, value_facts("Walks"), value_facts("Eats"), track=_TRACK),
    _gave(field_facts("Coat"), value_facts("Wet"), value_facts("Dark")),
    _gave(field_facts("Tail"), number=12.5, track=_TRACK),
]


@given(st.permutations(_FIELDS))
def test_the_order_in_which_the_fields_arrive_changes_no_observation(
    shuffled: list[FieldValues],
) -> None:
    expected = observations_of([SEQUENCE], [_TRACK], _FIELDS)

    assert observations_of([SEQUENCE], [_TRACK], shuffled) == expected
