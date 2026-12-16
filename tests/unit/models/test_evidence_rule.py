"""The rule that selects the answers of a dataset version by their evidence level.

Each test names the level that it checks and arranges the facts of a few answers in invented
sequences (UC-08 main.1, D-529, D-530). The species gate has its own tests, and Hypothesis checks
the rules over generated facts (D-1047).
"""

import uuid
from collections.abc import Iterable

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.models.evidence import AnswerFact, select_answers
from pacha.shared_kernel.enumerations import EvidenceLevel, FieldState
from pacha.shared_kernel.identifiers import ObservationFieldId, ObservationId, SequenceId

_SPECIES = ObservationFieldId(uuid.UUID(int=1))
_COUNT = ObservationFieldId(uuid.UUID(int=2))  # Depends on the species (D-510).
_BEHAVIOUR = ObservationFieldId(uuid.UUID(int=3))  # Depends on no other field.
_DEPENDENT = {_COUNT}

_FINAL = EvidenceLevel.FINAL_FIELDS
_EXPERT = EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS
_EVERY = EvidenceLevel.EVERY_HUMAN_ANSWER
_LEVELS = [_FINAL, _EXPERT, _EVERY]


def _answer(number: int) -> ObservationId:
    return ObservationId(uuid.UUID(int=100 + number))


def _sequence(number: int) -> SequenceId:
    return SequenceId(uuid.UUID(int=200 + number))


def _fact(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A test shapes any part of it.
    number: int,
    *,
    sequence: int = 1,
    field: ObservationFieldId = _SPECIES,
    state: FieldState = FieldState.FINAL,
    by_expert: bool = False,
    leads: bool = True,
) -> AnswerFact:
    """Build the fact of the answer that a test names by its number."""
    return AnswerFact(
        answer=_answer(number),
        sequence=_sequence(sequence),
        field=field,
        state=state,
        by_expert=by_expert,
        leads=leads,
        depends_on_species=field in _DEPENDENT,
    )


def _selected(facts: Iterable[AnswerFact], level: EvidenceLevel) -> set[int]:
    """Select at a level and give the numbers of the answers that enter."""
    chosen = select_answers(facts, level, _SPECIES)
    return {number for number in range(1, 40) if _answer(number) in chosen}


@pytest.mark.parametrize("level", _LEVELS)
def test_a_final_field_enters_at_every_level_with_the_answers_that_lead(
    level: EvidenceLevel,
) -> None:
    facts = [
        _fact(1, field=_BEHAVIOUR),
        _fact(2, field=_BEHAVIOUR),
        _fact(3, field=_BEHAVIOUR, leads=False),  # A person who disagreed with the Final value.
    ]

    assert _selected(facts, level) == {1, 2}


def test_an_open_field_stays_out_at_the_first_level() -> None:
    facts = [_fact(1, field=_BEHAVIOUR, state=FieldState.OPEN, by_expert=True)]

    assert _selected(facts, _FINAL) == set()


def test_an_open_field_that_an_expert_answered_enters_at_the_second_level() -> None:
    facts = [
        _fact(1, field=_BEHAVIOUR, state=FieldState.OPEN, by_expert=True),
        _fact(2, field=_BEHAVIOUR, state=FieldState.OPEN, leads=False),
    ]

    assert _selected(facts, _EXPERT) == {1}


def test_an_open_field_that_no_expert_answered_stays_out_at_the_second_level() -> None:
    facts = [_fact(1, field=_BEHAVIOUR, state=FieldState.OPEN)]

    assert _selected(facts, _EXPERT) == set()


def test_an_open_field_enters_at_the_third_level_with_the_answer_that_leads() -> None:
    facts = [
        _fact(1, field=_BEHAVIOUR, state=FieldState.OPEN),
        _fact(2, field=_BEHAVIOUR, state=FieldState.OPEN, leads=False),
    ]

    assert _selected(facts, _EVERY) == {1}


@pytest.mark.parametrize("level", _LEVELS)
def test_a_field_whose_answers_tie_stays_out_at_every_level(level: EvidenceLevel) -> None:
    facts = [
        _fact(n, field=_BEHAVIOUR, state=FieldState.OPEN, by_expert=True, leads=False)
        for n in (1, 2)
    ]

    assert _selected(facts, level) == set()


@pytest.mark.parametrize("level", _LEVELS)
def test_models_alone_give_a_dataset_nothing(level: EvidenceLevel) -> None:
    facts = [_fact(1, field=_BEHAVIOUR)]

    assert _selected(facts, EvidenceLevel.MODELS_ONLY) == set()
    assert _selected(facts, level) == {1}  # The same facts enter at every level of people.


@pytest.mark.parametrize("level", _LEVELS)
def test_a_field_enters_on_its_own_even_where_another_field_of_the_sequence_stays_out(
    level: EvidenceLevel,
) -> None:
    facts = [
        _fact(1, field=_BEHAVIOUR),
        _fact(2, field=_SPECIES, state=FieldState.OPEN, leads=False),  # A tie on the species.
    ]

    assert _selected(facts, level) == {1}


@pytest.mark.parametrize("level", _LEVELS)
def test_a_field_that_depends_on_the_species_enters_with_the_species(level: EvidenceLevel) -> None:
    facts = [_fact(1, field=_SPECIES), _fact(2, field=_COUNT)]

    assert _selected(facts, level) == {1, 2}


@pytest.mark.parametrize("level", _LEVELS)
def test_a_field_that_depends_on_the_species_stays_out_without_the_species(
    level: EvidenceLevel,
) -> None:
    facts = [_fact(1, field=_COUNT), _fact(2, field=_BEHAVIOUR)]

    assert _selected(facts, level) == {2}


def test_a_final_count_stays_out_while_the_species_is_open_at_the_first_level() -> None:
    facts = [_fact(1, field=_SPECIES, state=FieldState.OPEN), _fact(2, field=_COUNT)]

    assert _selected(facts, _FINAL) == set()
    assert _selected(facts, _EVERY) == {1, 2}  # The same count enters when the species enters.


def test_a_count_waits_for_the_species_of_its_own_sequence() -> None:
    facts = [
        _fact(1, sequence=1, field=_SPECIES),
        _fact(2, sequence=1, field=_COUNT),
        _fact(3, sequence=2, field=_COUNT),  # Its sequence has no species.
        _fact(4, sequence=3, field=_SPECIES, state=FieldState.OPEN, leads=False),
        _fact(5, sequence=3, field=_COUNT),  # Its species is a tie.
    ]

    assert _selected(facts, _EVERY) == {1, 2}


def test_the_order_of_the_facts_never_changes_the_answers_that_enter() -> None:
    facts = [_fact(1, field=_COUNT), _fact(2, field=_SPECIES), _fact(3, field=_BEHAVIOUR)]

    assert _selected(facts, _FINAL) == _selected(list(reversed(facts)), _FINAL) == {1, 2, 3}


_fields = st.sampled_from([_SPECIES, _COUNT, _BEHAVIOUR])
_facts = st.lists(
    st.tuples(
        st.integers(min_value=1, max_value=3),  # The sequence.
        _fields,
        st.sampled_from(list(FieldState)),
        st.booleans(),  # Whether an expert gave the answer.
        st.booleans(),  # Whether the answer leads.
    ),
    max_size=24,
)


def _build(
    shapes: list[tuple[int, ObservationFieldId, FieldState, bool, bool]],
) -> list[AnswerFact]:
    return [
        _fact(n, sequence=sequence, field=field, state=state, by_expert=expert, leads=leads)
        for n, (sequence, field, state, expert, leads) in enumerate(shapes, start=1)
    ]


@settings(max_examples=100, deadline=None)
@given(shapes=_facts, level=st.sampled_from(_LEVELS))
def test_no_field_that_depends_on_the_species_enters_without_the_species(
    shapes: list[tuple[int, ObservationFieldId, FieldState, bool, bool]], level: EvidenceLevel
) -> None:
    facts = _build(shapes)
    chosen = select_answers(facts, level, _SPECIES)

    entered = [fact for fact in facts if fact.answer in chosen]
    with_species = {fact.sequence for fact in entered if fact.field == _SPECIES}
    assert all(fact.leads for fact in entered)
    for fact in entered:
        assert not fact.depends_on_species or fact.sequence in with_species


@settings(max_examples=100, deadline=None)
@given(shapes=_facts)
def test_a_higher_level_keeps_every_answer_that_a_lower_level_takes(
    shapes: list[tuple[int, ObservationFieldId, FieldState, bool, bool]],
) -> None:
    facts = _build(shapes)

    first = select_answers(facts, _FINAL, _SPECIES)
    second = select_answers(facts, _EXPERT, _SPECIES)
    third = select_answers(facts, _EVERY, _SPECIES)

    assert first <= second <= third
    assert select_answers(facts, EvidenceLevel.MODELS_ONLY, _SPECIES) == frozenset()
