"""The places of a batch, counted from its people and from what each of its fields needs (UC-07).

The cases take the figures of the use case. The property fills a batch one person at a time and
finds that the places are neither too few for its answers nor one too many (D-541, D-901).
"""

import uuid
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.limits import PeopleNeed, count_places
from pacha.annotation.domain import BatchPeople
from pacha.shared_kernel.identifiers import PersonId

_WANDA, _IKER, _GRETA, _PETRA = (PersonId(uuid.UUID(int=number)) for number in range(1, 5))
_ANNOTATORS: Final = frozenset({_WANDA, _IKER, _GRETA})
_NOBODY: Final = BatchPeople()


@pytest.mark.parametrize(
    ("people", "needs", "places"),
    [
        pytest.param(_NOBODY, [PeopleNeed(3)] * 100, 3, id="a fresh batch of 100 sequences"),
        pytest.param(
            BatchPeople(holders=_ANNOTATORS),
            [PeopleNeed(3)],
            3,
            id="three holders who have not answered fill every place (E7)",
        ),
        pytest.param(
            _NOBODY,
            [PeopleNeed(1)] * 13 + [PeopleNeed(2)] * 8,
            2,
            id="21 doubtful fields, 13 that take one expert and 8 that take two (V3)",
        ),
        pytest.param(
            BatchPeople(holders=frozenset({_PETRA})),
            [PeopleNeed(1, frozenset({_PETRA})), PeopleNeed(2)],
            2,
            id="an expert who answered one field still answers the more demanding one",
        ),
        pytest.param(
            BatchPeople(finished=_ANNOTATORS),
            [PeopleNeed(1, _ANNOTATORS)],
            4,
            id="three who finished and left one field a person short (V8)",
        ),
        pytest.param(
            BatchPeople(holders=_ANNOTATORS),
            [PeopleNeed(1, _ANNOTATORS), PeopleNeed(1, frozenset({_WANDA, _IKER}))],
            4,
            id="three holders whose answers already differ on one field",
        ),
        pytest.param(
            BatchPeople(finished=_ANNOTATORS),
            [PeopleNeed(1, frozenset({_WANDA, _GRETA}))],
            4,
            id="a finished person whose answers were discarded (V5)",
        ),
        pytest.param(
            BatchPeople(holders=frozenset({_IKER}), finished=frozenset({_WANDA, _GRETA})),
            [PeopleNeed(1, frozenset({_WANDA, _GRETA}))],
            3,
            id="the same person once she holds the batch again (V5)",
        ),
        pytest.param(
            BatchPeople(finished=_ANNOTATORS), [], 3, id="every field Final, so no place is added"
        ),
        pytest.param(
            BatchPeople(holders=_ANNOTATORS),
            [PeopleNeed(1)],
            3,
            id="more holders than the field takes leave it no place, and lose none",
        ),
    ],
)
def test_a_batch_has_the_places_its_neediest_field_leaves_free_beside_its_people(
    people: BatchPeople, needs: list[PeopleNeed], places: int
) -> None:
    assert count_places(people, needs) == places


def test_a_person_who_finished_and_holds_the_batch_again_fills_one_place() -> None:
    parted = BatchPeople.of([(_WANDA, True), (_IKER, True), (_WANDA, False), (_IKER, True)])

    assert (parted, len(parted)) == (BatchPeople(frozenset({_WANDA}), frozenset({_IKER})), 2)


def test_a_person_who_finished_becomes_a_holder_when_she_is_named_again() -> None:
    before = BatchPeople(finished=frozenset({_WANDA, _IKER}))

    named = before.with_holder(_WANDA)

    assert named == BatchPeople(frozenset({_WANDA}), frozenset({_IKER}))


def test_a_person_never_counts_both_as_a_holder_and_as_finished() -> None:
    with pytest.raises(ValueError, match="no longer counts as finished"):
        BatchPeople(frozenset({_WANDA}), frozenset({_WANDA, _IKER}))


@pytest.mark.parametrize(("answered", "more_people"), [(0, 3), (2, 1), (4, 0)])
def test_a_field_whose_answers_have_no_vote_yet_takes_only_the_people_its_answers_lack(
    answered: int, more_people: int
) -> None:
    given_by = frozenset([_WANDA, _IKER, _GRETA, _PETRA][:answered])

    need = PeopleNeed(3, _ANNOTATORS).once_answers_count(given_by)

    # The people who answered the field on any animal stay as they are.
    assert need == PeopleNeed(more_people, _ANNOTATORS)


# --- A property of every batch

_EVERYBODY: Final = tuple(PersonId(uuid.UUID(int=number)) for number in range(1, 9))
_GROUPS: Final = st.frozensets(st.sampled_from(_EVERYBODY))


@st.composite
def _batches(draw: st.DrawFn) -> tuple[BatchPeople, list[PeopleNeed]]:
    holders = draw(_GROUPS)
    people = BatchPeople(holders, draw(_GROUPS) - holders)
    needs = st.builds(PeopleNeed, st.integers(min_value=0, max_value=6), _GROUPS)
    return people, draw(st.lists(needs, max_size=8))


@given(_batches())
def test_newcomers_who_fill_the_places_are_just_enough_for_every_field(
    batch: tuple[BatchPeople, list[PeopleNeed]],
) -> None:
    people, needs = batch
    places = count_places(people, needs)

    short: list[bool] = []
    while len(people) < places:
        short.append(any(_still_needed(need, people) > 0 for need in needs))
        people = people.with_holder(PersonId(uuid.uuid4()))

    # Each newcomer entered while a field was short of people, and no field is short at the end.
    # The places stay the same while they enter, so any two computers that count between two takes
    # find the same limit.
    assert all(short)
    assert all(_still_needed(need, people) <= 0 for need in needs)
    assert count_places(people, needs) == places


def _still_needed(need: PeopleNeed, people: BatchPeople) -> int:
    # Written apart from free_places, by asking each holder whether she will answer.
    will_answer = [person for person in people.holders if person not in need.asked_no_more]
    return need.more_people - len(will_answer)
