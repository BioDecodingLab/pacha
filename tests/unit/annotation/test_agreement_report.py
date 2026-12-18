"""The rules of the agreement report that a reading of invented answers settles (UC-09 rules).

A reading is what Annotation's file holds about one field over a scope, so each test builds it
from invented answers and measures it without the file (D-795, D-688).
"""

import datetime as dt
import uuid
from collections.abc import Sequence

from pacha.annotation.agreement_report import (
    FieldReading,
    Given,
    ListedValue,
    alpha_figures,
    disagreements,
)
from pacha.shared_kernel.enumerations import AnswerKind, LevelOfMeasurement
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)

FIELD = ObservationFieldId(uuid.UUID(int=1))
ADDED = dt.datetime(2030, 1, 1, tzinfo=dt.UTC)
PEOPLE = (PersonId(uuid.UUID(int=11)), PersonId(uuid.UUID(int=12)))
VALUES = {name: FieldValueId(uuid.UUID(int=place)) for place, name in enumerate("abcz", start=21)}


def listed(*names: str, added_at: dt.datetime = ADDED) -> tuple[ListedValue, ...]:
    """Make the field's list, each value added at the time given."""
    return tuple(ListedValue(VALUES[name], name, added_at) for name in names)


def given(
    place: int,
    person: int,
    *names: str,
    kind: AnswerKind = AnswerKind.VALUE,
    number: float | None = None,
    at: dt.datetime = ADDED,
) -> Given:
    """Make the answer of one of the two people on the field row of sequence number ``place``."""
    return Given(
        row=FieldOfASequenceId(uuid.UUID(int=1000 + place)),
        sequence=SequenceId(uuid.UUID(int=2000 + place)),
        author=PEOPLE[person],
        kind=kind,
        number=number,
        values=frozenset(VALUES[name] for name in names),
        given_at=at,
    )


def reading_of(
    answers: Sequence[Given],
    *,
    level: LevelOfMeasurement = LevelOfMeasurement.NOMINAL,
    several_values: bool = False,
    values: tuple[ListedValue, ...] = (),
) -> FieldReading:
    """Make the reading of a field whose answers all count."""
    return FieldReading(
        field=FIELD,
        level=level,
        several_values=several_values,
        values=values or listed("a", "b", "c", "z"),
        answers=tuple(answers),
        discarded=0,
        left_out=0,
        labels={},
    )


def balanced(count: int) -> list[Given]:
    """Make two people who answer ``count`` sequences, a and b in turn, and who agree on each."""
    return [given(place, person, "ab"[place % 2]) for place in range(count) for person in (0, 1)]


def test_the_least_frequent_value_is_read_over_the_sequences_with_several_answers() -> None:
    """Thirty sequences give «a» and «b» each half the time, and that is enough for an interval.

    A thirty-first sequence has one answer, «z», which is no pair and so no part of the share. If
    it counted, «z» would be rare and ask for more sequences than the scope holds (UC-09 rules).
    """
    answers = [*balanced(30), given(30, 0, "z")]
    [figure] = alpha_figures(reading_of(answers), None, {})
    assert figure.sequences_with_several_answers == 30
    assert figure.interval_low is not None
    assert figure.mark is not None


def test_the_rarest_of_three_values_sets_the_sample_that_an_interval_needs() -> None:
    """Shares of 0.5, 0.3 and 0.2 ask for 41.9 sequences, and the 0.5 alone would ask for 26.8.

    Thirty sequences are too few for the rarest value, and fifty are enough (D-795).
    """

    def agreeing(count: int) -> list[Given]:
        names = "a" * (count // 2) + "b" * (count * 3 // 10) + "c" * (count // 5)
        return [given(place, person, name) for place, name in enumerate(names) for person in (0, 1)]

    [few] = alpha_figures(reading_of(agreeing(30)), None, {})
    [enough] = alpha_figures(reading_of(agreeing(50)), None, {})
    assert (few.sequences_with_several_answers, few.interval_low) == (30, None)
    assert enough.interval_low is not None


def test_a_value_given_at_the_moment_it_was_added_counts_and_one_given_before_does_not() -> None:
    """The answers of a sequence stay out of a value's alpha when they precede its addition (D-688).

    Everyone answered at the moment that «a» was added, which counts, and a microsecond before
    «b» was added, which leaves the answers out of the alpha of «b».
    """
    answers = [given(place, person, "a") for place in range(3) for person in (0, 1)]
    values = (
        ListedValue(VALUES["a"], "a", ADDED),
        ListedValue(VALUES["b"], "b", ADDED + dt.timedelta(microseconds=1)),
    )
    figures = {
        each.value: each
        for each in alpha_figures(reading_of(answers, several_values=True, values=values), None, {})
    }
    assert figures["a"].sequences_with_several_answers == 3
    assert figures["b"].sequences_with_several_answers == 0


def test_a_count_with_no_number_gives_no_value_to_its_unit() -> None:
    """A person who says «not visible» on a count gave no number, so her sequence keeps one."""
    answers = [
        given(0, 0, number=2.0),
        given(0, 1, number=2.0),
        given(1, 0, number=4.0),
        given(1, 1, kind=AnswerKind.NOT_VISIBLE),
    ]
    [figure] = alpha_figures(reading_of(answers, level=LevelOfMeasurement.RATIO), None, {})
    assert (figure.sequences_with_several_answers, figure.sequences_with_one_answer) == (1, 1)


def test_a_field_with_no_answer_has_no_share_of_unknown_or_of_not_visible_answers() -> None:
    """With no answer to divide by, both shares read 0, and a nominal field shows no second one."""
    [ordinal] = alpha_figures(reading_of([], level=LevelOfMeasurement.ORDINAL), None, {})
    assert (ordinal.unknown_share, ordinal.not_visible_share) == (0.0, 0.0)
    [nominal] = alpha_figures(reading_of([]), None, {})
    assert (nominal.unknown_share, nominal.not_visible_share) == (0.0, None)


def test_two_pairs_that_explain_as_many_sequences_come_in_the_order_of_their_values() -> None:
    """«a» against «c» is met first and «a» against «b» second, and each explains one sequence.

    A list that names no label for a value gives the value's identifier, which the pairs sort by.
    """
    answers = [
        given(0, 0, "a"),
        given(0, 1, "c"),
        given(1, 0, "a"),
        given(1, 1, "b"),
    ]
    _, pairs = disagreements(reading_of(answers), None, {})
    assert [(each.value_a, each.value_b, each.sequences_explained) for each in pairs] == [
        (str(VALUES["a"]), str(VALUES["b"]), 1),
        (str(VALUES["a"]), str(VALUES["c"]), 1),
    ]
