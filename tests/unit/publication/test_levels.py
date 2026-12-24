"""Unit and property tests of what each level of evidence lets a field give (UC-11 main.1, main.2).

The rules pick among the values that Annotation kept on each field, so each test hands them the
facts of a field and reads the fields that come out. No test counts an answer, because the rules
count none (D-1046). The levels that count people's answers read the values ahead of a field that
is not Final (D-530), and the level «models only» reads the labels of automated categories alone
(D-316, D-839).
"""

import datetime as dt
import math
import random
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.publication.levels import (
    NO_AUTOMATION,
    FieldReading,
    Outcome,
    ProposedLabel,
    level_name,
    model_labels,
    people_fields,
)
from pacha.publication.rows import FieldFacts, FieldValues, ValueFacts
from pacha.shared_kernel.enumerations import ClassificationMethod, EvidenceLevel, FinalKind
from pacha.shared_kernel.identifiers import (
    ModelId,
    ObservationId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.model_results import AutomatedCategories
from tests.support.publication_facts import field_facts, value_facts

EXPERTS = EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS
EVERYONE = EvidenceLevel.EVERY_HUMAN_ANSWER
SEQUENCE = SequenceId(uuid.UUID(int=2))
OTHER_SEQUENCE = SequenceId(uuid.UUID(int=3))
TRACK = TrackId(uuid.UUID(int=4))
NOON = dt.datetime(2025, 3, 3, 12, 0, tzinfo=dt.UTC)


SPECIES = field_facts("Species", "scientificName")
COUNT = field_facts("Count", "count")
TYPE = field_facts("Observation type", "observationType")
TAPIR = value_facts("Mountain tapir", scientific_name="Tapirus pinchaque")
DEER = value_facts("Deer", scientific_name="Odocoileus")
BLANK = value_facts("Blank", term="blank")
THRESHOLD = 0.9
"""The threshold that the acceptance fixed for each category of the models below."""
SURE = 0.95
"""A probability above that threshold, which a proposal has unless a test says otherwise."""


def _outcome(*values: ValueFacts, number: float | None = None) -> Outcome:
    return Outcome(FinalKind.VALUE, number, values)


def _reading(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per fact of a reading.
    field: FieldFacts = SPECIES,
    *,
    final: Outcome | None = None,
    ahead: Outcome | None = None,
    answered: bool = True,
    expert: bool = False,
    sequence: SequenceId = SEQUENCE,
    track: TrackId | None = None,
) -> FieldReading:
    return FieldReading(
        sequence=sequence,
        track=track,
        field=field,
        final=final,
        ahead=ahead,
        answered=answered,
        expert_answered=expert,
    )


def _the_one(given_fields: list[FieldValues]) -> FieldValues:
    """Give the one field that a rule gave, so that a test of its parts reads it by name."""
    assert len(given_fields) == 1
    return given_fields[0]


def _names(given_fields: list[FieldValues]) -> list[list[str]]:
    return [[value.name for value in item.values] for item in given_fields]


@pytest.mark.parametrize("level", [EXPERTS, EVERYONE])
def test_a_final_field_gives_the_values_it_took_at_each_level_that_counts_people(
    level: EvidenceLevel,
) -> None:
    final = Outcome(FinalKind.VALUE, 2.0, (TAPIR,))
    reading = _reading(COUNT, final=final, answered=False, track=TRACK)

    given = _the_one(people_fields(level, [reading]))

    assert (given.sequence, given.track, given.field) == (SEQUENCE, TRACK, COUNT)
    assert (given.kind, given.number, given.values) == (FinalKind.VALUE, 2.0, (TAPIR,))
    assert given.method is ClassificationMethod.HUMAN


@pytest.mark.parametrize("level", [EXPERTS, EVERYONE])
def test_a_field_that_became_final_as_unknown_gives_that_kind_and_no_value(
    level: EvidenceLevel,
) -> None:
    final = Outcome(FinalKind.UNKNOWN, None, ())

    given = _the_one(people_fields(level, [_reading(TYPE, final=final)]))

    assert (given.kind, given.values) == (FinalKind.UNKNOWN, ())


@pytest.mark.parametrize("level", [EXPERTS, EVERYONE])
def test_a_field_that_an_expert_answered_takes_its_values_ahead_from_the_second_level(
    level: EvidenceLevel,
) -> None:
    reading = _reading(ahead=_outcome(DEER), expert=True)

    assert _names(people_fields(level, [reading])) == [["Deer"]]


def test_a_field_that_only_an_annotator_answered_waits_for_the_third_level() -> None:
    reading = _reading(ahead=_outcome(DEER), expert=False)

    assert not people_fields(EXPERTS, [reading])
    assert _names(people_fields(EVERYONE, [reading])) == [["Deer"]]


@pytest.mark.parametrize("level", [EXPERTS, EVERYONE])
def test_a_tied_field_stays_out_whoever_answered_it(level: EvidenceLevel) -> None:
    tied = _reading(ahead=None, answered=True, expert=True)

    assert not people_fields(level, [tied])


def test_a_field_that_nobody_answered_stays_out_even_with_a_lead_that_the_detector_gave() -> None:
    reading = _reading(TYPE, ahead=_outcome(BLANK), answered=False)

    assert not people_fields(EVERYONE, [reading])


def test_a_number_ahead_goes_out_as_the_number_of_the_field() -> None:
    reading = _reading(COUNT, ahead=Outcome(FinalKind.VALUE, 3.0, ()))

    given = _the_one(people_fields(EVERYONE, [reading]))

    assert (given.kind, given.number, given.values) == (FinalKind.VALUE, 3.0, ())


def test_a_species_that_is_not_final_goes_out_at_the_rank_that_leads() -> None:
    genus = value_facts("Tapirs", scientific_name="Tapirus")

    given = _the_one(people_fields(EVERYONE, [_reading(SPECIES, ahead=_outcome(genus))]))

    assert [value.scientific_name for value in given.values] == ["Tapirus"]


def test_the_fields_come_out_in_the_order_of_the_readings() -> None:
    readings = [
        _reading(SPECIES, final=_outcome(TAPIR), sequence=OTHER_SEQUENCE),
        _reading(COUNT, ahead=Outcome(FinalKind.VALUE, 1.0, ())),
        _reading(TYPE, final=_outcome(DEER), track=TRACK),
    ]

    given = people_fields(EVERYONE, readings)

    assert [(item.sequence, item.field.name) for item in given] == [
        (OTHER_SEQUENCE, "Species"),
        (SEQUENCE, "Count"),
        (SEQUENCE, "Observation type"),
    ]


@pytest.mark.parametrize("level", [EvidenceLevel.FINAL_FIELDS, EvidenceLevel.MODELS_ONLY])
def test_a_level_that_does_not_pick_among_people_s_answers_is_refused(
    level: EvidenceLevel,
) -> None:
    with pytest.raises(ValueError, match="does not pick among people's answers"):
        people_fields(level, [])


def test_a_field_that_is_final_and_has_a_value_ahead_is_refused() -> None:
    with pytest.raises(ValueError, match="no value ahead"):
        _reading(final=_outcome(TAPIR), ahead=_outcome(DEER))


def test_a_field_that_an_expert_answered_and_nobody_answered_is_refused() -> None:
    with pytest.raises(ValueError, match="somebody answered"):
        _reading(answered=False, expert=True)


_FIELDS = st.sampled_from([SPECIES, COUNT, TYPE])
_OUTCOMES = st.builds(
    Outcome,
    kind=st.sampled_from(FinalKind),
    number=st.none() | st.floats(min_value=0, max_value=50, allow_nan=False),
    values=st.lists(st.sampled_from([TAPIR, DEER, BLANK]), max_size=2, unique=True).map(tuple),
)


@st.composite
def _readings(draw: st.DrawFn) -> FieldReading:
    answered = draw(st.booleans())
    return FieldReading(
        sequence=draw(st.sampled_from([SEQUENCE, OTHER_SEQUENCE])),
        track=draw(st.sampled_from([None, TRACK])),
        field=draw(_FIELDS),
        final=None,
        ahead=draw(st.none() | _OUTCOMES),
        answered=answered,
        expert_answered=answered and draw(st.booleans()),
    )


@st.composite
def _final_readings(draw: st.DrawFn) -> FieldReading:
    return FieldReading(
        sequence=draw(st.sampled_from([SEQUENCE, OTHER_SEQUENCE])),
        track=draw(st.sampled_from([None, TRACK])),
        field=draw(_FIELDS),
        final=draw(_OUTCOMES),
        ahead=None,
        answered=draw(st.booleans()),
        expert_answered=False,
    )


_ANY_READINGS = st.lists(_readings() | _final_readings(), max_size=12)


@given(_ANY_READINGS)
def test_each_field_that_the_second_level_gives_the_third_level_gives_too(
    readings: list[FieldReading],
) -> None:
    experts, everyone = people_fields(EXPERTS, readings), people_fields(EVERYONE, readings)

    assert all(item in everyone for item in experts)


@given(_ANY_READINGS)
def test_a_final_field_gives_the_same_values_at_both_levels_whoever_answered_it(
    readings: list[FieldReading],
) -> None:
    for level in (EXPERTS, EVERYONE):
        given_fields = people_fields(level, readings)
        for reading in readings:
            if reading.final is not None:
                assert _given_by(reading, reading.final) in given_fields


def _given_by(reading: FieldReading, outcome: Outcome) -> FieldValues:
    return FieldValues(
        sequence=reading.sequence,
        track=reading.track,
        field=reading.field,
        kind=outcome.kind,
        number=outcome.number,
        values=outcome.values,
    )


def _label(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword per fact of a proposal.
    model: ModelId,
    *values: ValueFacts,
    field: FieldFacts = SPECIES,
    proposal: int = 1,
    made_at: dt.datetime = NOON,
    sequence: SequenceId = SEQUENCE,
    track: TrackId | None = None,
    probability: float | None = SURE,
) -> ProposedLabel:
    return ProposedLabel(
        proposal=ObservationId(uuid.UUID(int=proposal)),
        sequence=sequence,
        track=track,
        field=field,
        model=model,
        made_at=made_at,
        values=values,
        probability=probability,
    )


DETECTOR = ModelId(uuid.UUID(int=51))
CLASSIFIER = ModelId(uuid.UUID(int=52))
RIVAL = ModelId(uuid.UUID(int=53))


def _automates(**categories: list[ValueFacts]) -> AutomatedCategories:
    """Give each named model the threshold of the acceptance for each category that it lists."""
    models = {"classifier": CLASSIFIER, "rival": RIVAL, "detector": DETECTOR}
    return {
        models[name]: {value.id: THRESHOLD for value in values}
        for name, values in categories.items()
    }


def _labels(proposals: list[ProposedLabel], automated: AutomatedCategories) -> list[FieldValues]:
    return list(model_labels(proposals, automated).fields)


def test_a_label_in_an_automated_category_goes_out_classified_by_a_machine() -> None:
    given = _the_one(
        _labels([_label(CLASSIFIER, TAPIR, track=TRACK)], _automates(classifier=[TAPIR, DEER]))
    )

    assert (given.sequence, given.track, given.field) == (SEQUENCE, TRACK, SPECIES)
    assert (given.kind, given.number, given.values) == (FinalKind.VALUE, None, (TAPIR,))
    assert given.method is ClassificationMethod.MACHINE


def test_a_label_in_a_category_that_the_model_did_not_automate_stays_out() -> None:
    assert not _labels([_label(CLASSIFIER, DEER)], _automates(classifier=[TAPIR]))


def test_a_model_that_automated_nothing_gives_no_label() -> None:
    assert not _labels([_label(CLASSIFIER, TAPIR)], NO_AUTOMATION)
    assert not _labels([_label(CLASSIFIER, TAPIR)], _automates(rival=[TAPIR]))


def test_a_proposal_of_several_values_keeps_the_automated_ones_alone() -> None:
    given = _the_one(_labels([_label(CLASSIFIER, TAPIR, DEER)], _automates(classifier=[DEER])))

    assert given.values == (DEER,)


def test_a_blank_never_counts_even_when_the_model_automated_it() -> None:
    labels = [_label(DETECTOR, BLANK, field=TYPE)]

    assert not _labels(labels, _automates(detector=[BLANK]))


@pytest.mark.parametrize(
    ("probability", "counts"),
    [
        (math.nextafter(THRESHOLD, 0.0), False),
        (THRESHOLD, True),
        (math.nextafter(THRESHOLD, 1.0), True),
        (None, False),
    ],
    ids=[
        "just below the threshold",
        "at the threshold",
        "just above the threshold",
        "no probability",
    ],
)
def test_a_label_counts_only_when_its_probability_reaches_the_threshold(
    *, probability: float | None, counts: bool
) -> None:
    labels = [_label(CLASSIFIER, TAPIR, probability=probability)]

    assert bool(_labels(labels, _automates(classifier=[TAPIR]))) is counts


def test_each_category_has_the_threshold_of_its_own() -> None:
    automated = {CLASSIFIER: {TAPIR.id: 0.9, DEER.id: 0.5}}

    assert not _labels([_label(CLASSIFIER, TAPIR, probability=0.6)], automated)
    assert _names(_labels([_label(CLASSIFIER, DEER, probability=0.6)], automated)) == [["Deer"]]


def test_a_model_counts_by_its_latest_proposal() -> None:
    earlier = _label(CLASSIFIER, TAPIR, proposal=2, made_at=NOON)
    later = _label(CLASSIFIER, DEER, proposal=1, made_at=NOON + dt.timedelta(minutes=1))
    automated = _automates(classifier=[TAPIR, DEER])

    assert _names(_labels([later, earlier], automated)) == [["Deer"]]


def test_a_later_proposal_in_a_category_that_is_not_automated_leaves_the_field_out() -> None:
    earlier = _label(CLASSIFIER, TAPIR, proposal=2, made_at=NOON)
    later = _label(CLASSIFIER, DEER, proposal=1, made_at=NOON + dt.timedelta(minutes=1))

    assert not _labels([earlier, later], _automates(classifier=[TAPIR]))


def test_two_proposals_of_the_same_moment_go_by_the_order_of_their_identifiers() -> None:
    first = _label(CLASSIFIER, TAPIR, proposal=1)
    second = _label(CLASSIFIER, DEER, proposal=2)

    assert _names(_labels([second, first], _automates(classifier=[TAPIR, DEER]))) == [["Deer"]]


def test_models_that_agree_give_the_label_once() -> None:
    labels = [_label(CLASSIFIER, TAPIR, proposal=1), _label(RIVAL, TAPIR, proposal=2)]

    given = _labels(labels, _automates(classifier=[TAPIR], rival=[TAPIR]))

    assert _names(given) == [["Mountain tapir"]]


def test_models_that_disagree_leave_the_field_out_for_a_person() -> None:
    labels = [_label(CLASSIFIER, TAPIR, proposal=1), _label(RIVAL, DEER, proposal=2)]

    assert not _labels(labels, _automates(classifier=[TAPIR], rival=[DEER]))


def test_a_covering_model_that_proposes_another_value_makes_the_field_stay_out() -> None:
    labels = [_label(CLASSIFIER, TAPIR, proposal=1), _label(RIVAL, DEER, proposal=2)]

    assert not _labels(labels, _automates(classifier=[TAPIR], rival=[TAPIR]))


def test_a_covering_model_below_its_threshold_makes_the_field_stay_out() -> None:
    labels = [
        _label(CLASSIFIER, TAPIR, proposal=1),
        _label(RIVAL, TAPIR, proposal=2, probability=0.5),
    ]

    assert not _labels(labels, _automates(classifier=[TAPIR], rival=[TAPIR]))


def test_a_model_whose_category_is_not_automated_does_not_make_the_others_disagree() -> None:
    labels = [_label(CLASSIFIER, TAPIR, proposal=1), _label(RIVAL, DEER, proposal=2)]

    given = _labels(labels, _automates(classifier=[TAPIR], rival=[]))

    assert _names(given) == [["Mountain tapir"]]


def test_a_model_under_its_threshold_in_another_category_does_not_make_others_disagree() -> None:
    labels = [
        _label(CLASSIFIER, TAPIR, proposal=1),
        _label(RIVAL, DEER, proposal=2, probability=0.5),
    ]

    given = _labels(labels, _automates(classifier=[TAPIR], rival=[DEER]))

    assert _names(given) == [["Mountain tapir"]]


def test_a_model_with_no_proposal_on_the_field_takes_no_part_in_its_agreement() -> None:
    given = _labels([_label(CLASSIFIER, TAPIR)], _automates(classifier=[TAPIR], rival=[TAPIR]))

    assert _names(given) == [["Mountain tapir"]]


def test_each_field_of_each_sequence_and_track_is_judged_on_its_own() -> None:
    labels = [
        _label(CLASSIFIER, TAPIR, proposal=1, sequence=OTHER_SEQUENCE),
        _label(CLASSIFIER, DEER, proposal=2, track=TRACK),
        _label(CLASSIFIER, TAPIR, proposal=3),
        _label(CLASSIFIER, DEER, proposal=4, field=COUNT, track=TRACK),
    ]

    given = _labels(labels, _automates(classifier=[TAPIR, DEER]))

    assert {(item.sequence, item.track, item.field.name): _names([item]) for item in given} == {
        (OTHER_SEQUENCE, None, "Species"): [["Mountain tapir"]],
        (SEQUENCE, TRACK, "Species"): [["Deer"]],
        (SEQUENCE, None, "Species"): [["Mountain tapir"]],
        (SEQUENCE, TRACK, "Count"): [["Deer"]],
    }


def test_the_labels_come_out_by_sequence_then_track_with_the_whole_sequence_first() -> None:
    labels = [
        _label(CLASSIFIER, TAPIR, proposal=1, sequence=OTHER_SEQUENCE),
        _label(CLASSIFIER, TAPIR, proposal=2, track=TRACK),
        _label(CLASSIFIER, TAPIR, proposal=3),
    ]

    given = _labels(labels, _automates(classifier=[TAPIR]))

    assert [(item.sequence, item.track) for item in given] == [
        (SEQUENCE, None),
        (SEQUENCE, TRACK),
        (OTHER_SEQUENCE, None),
    ]


@pytest.mark.parametrize(
    ("proposals", "automated"),
    [
        ([_label(CLASSIFIER, DEER)], _automates(classifier=[TAPIR])),
        ([_label(CLASSIFIER, TAPIR)], NO_AUTOMATION),
        ([_label(DETECTOR, BLANK, field=TYPE)], _automates(detector=[BLANK])),
        ([_label(CLASSIFIER, TAPIR, probability=0.5)], _automates(classifier=[TAPIR])),
        (
            [_label(CLASSIFIER, TAPIR, proposal=1), _label(RIVAL, DEER, proposal=2)],
            _automates(classifier=[TAPIR], rival=[DEER]),
        ),
        ([_label(CLASSIFIER)], _automates(classifier=[TAPIR])),
    ],
    ids=[
        "a category that is not automated",
        "a model that is not in the mapping",
        "a blank",
        "a probability under the threshold",
        "models that disagree",
        "a proposal with no value",
    ],
)
def test_a_sequence_that_no_label_classifies_goes_out_as_unclassified(
    proposals: list[ProposedLabel], automated: AutomatedCategories
) -> None:
    given = model_labels(proposals, automated)

    assert not given.fields
    assert given.unclassified == {SEQUENCE}


def test_a_sequence_with_a_label_is_classified_whatever_its_other_fields_gave() -> None:
    labels = [
        _label(CLASSIFIER, TAPIR, proposal=1),
        _label(CLASSIFIER, DEER, proposal=2, field=COUNT),
        _label(CLASSIFIER, DEER, proposal=3, sequence=OTHER_SEQUENCE),
    ]

    given = model_labels(labels, _automates(classifier=[TAPIR]))

    assert [item.sequence for item in given.fields] == [SEQUENCE]
    assert given.unclassified == {OTHER_SEQUENCE}


def test_a_sequence_that_no_proposal_covers_is_not_unclassified() -> None:
    assert model_labels([], _automates(classifier=[TAPIR])).unclassified == frozenset()


_PROPOSALS = st.builds(
    _label,
    st.sampled_from([DETECTOR, CLASSIFIER, RIVAL]),
    st.sampled_from([TAPIR, DEER, BLANK]),
    field=_FIELDS,
    proposal=st.integers(min_value=1, max_value=40),
    made_at=st.sampled_from([NOON, NOON + dt.timedelta(minutes=1)]),
    sequence=st.sampled_from([SEQUENCE, OTHER_SEQUENCE]),
    track=st.sampled_from([None, TRACK]),
    probability=st.sampled_from([None, 0.5, THRESHOLD, SURE]),
)


@given(st.lists(_PROPOSALS, max_size=10, unique_by=lambda item: item.proposal), st.randoms())
def test_the_labels_do_not_depend_on_the_order_in_which_the_proposals_arrive(
    proposals: list[ProposedLabel], shuffler: random.Random
) -> None:
    automated = _automates(classifier=[TAPIR, BLANK], rival=[TAPIR, DEER], detector=[BLANK])
    shuffled = list(proposals)
    shuffler.shuffle(shuffled)

    assert model_labels(shuffled, automated) == model_labels(proposals, automated)


def test_the_models_level_is_named_model_only_and_every_other_level_by_its_value() -> None:
    names = {level: level_name(level) for level in EvidenceLevel}

    assert names == {
        EvidenceLevel.FINAL_FIELDS: "Final fields",
        EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS: "Final fields and expert answers",
        EvidenceLevel.EVERY_HUMAN_ANSWER: "every human answer",
        EvidenceLevel.MODELS_ONLY: "model-only",
    }
