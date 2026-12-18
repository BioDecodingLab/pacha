"""Tests of the points that a calibration gives each answer in the vote (D-695, D-715, D-723).

The rule is the default rule of UC-37: an annotator starts at 0.80 and an expert at 0.97, and a
blank weighs half an animal answer. One annotator holds figures; everyone else holds none.
"""

import datetime as dt
import uuid
from dataclasses import replace

import pytest

from pacha.annotation.consensus.rule import (
    CountedAnswer,
    FigurePoints,
    LearnedPoints,
    Rule,
    ToleratedNumber,
    points_of,
)
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import AnswerKind, Role
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ObservationId,
    PersonId,
    RecordId,
    SpeciesGroupId,
)
from pacha.shared_kernel.values import ArrivalKey

FIRST_ANNOTATOR = PersonId(uuid.uuid4())
NEW_ANNOTATOR = PersonId(uuid.uuid4())
DEER = FieldValueId(uuid.uuid4())
UNGROUPED = FieldValueId(uuid.uuid4())
MAMMALS = SpeciesGroupId(uuid.uuid4())
WHEN = dt.datetime(2026, 10, 19, 9, 0, tzinfo=dt.UTC)
STARTING = Rule.of(DEFAULT_RULE)
CALIBRATED = replace(
    STARTING,
    learned=LearnedPoints(
        fields={FIRST_ANNOTATOR: FigurePoints(points_of(0.88), points_of(0.88, 0.5))},
        groups={(FIRST_ANNOTATOR, MAMMALS): points_of(0.93)},
        group_of={DEER: MAMMALS},
    ),
)


def _answer(
    author: PersonId,
    *values: FieldValueId,
    role: Role = Role.ANNOTATOR,
    number: float | None = None,
) -> CountedAnswer:
    return CountedAnswer(
        answer=ObservationId(uuid.uuid4()),
        author=author,
        arrival=ArrivalKey(WHEN, RecordId(uuid.uuid4())),
        role=role,
        kind=AnswerKind.VALUE,
        values=frozenset(values),
        number=number,
        flagged=False,
        made_at=WHEN,
        raised_by_hand=number is not None,
    )


@pytest.mark.parametrize(
    ("values", "kind", "reliability", "weight"),
    [
        ((DEER,), "animal", 0.93, 1.0),
        ((UNGROUPED,), "animal", 0.88, 1.0),
        ((UNGROUPED,), "blank", 0.88, 0.5),
    ],
)
def test_an_answer_counts_at_her_figure_for_its_group_or_field_at_the_weight_of_its_kind(
    values: tuple[FieldValueId, ...], kind: str, reliability: float, weight: float
) -> None:
    points = CALIBRATED.points_of(_answer(FIRST_ANNOTATOR, *values), blank=kind == "blank")

    assert points == points_of(reliability, weight)


@pytest.mark.parametrize(
    ("role", "kind", "reliability", "weight"),
    [
        (Role.ANNOTATOR, "animal", 0.80, 1.0),
        (Role.ANNOTATOR, "blank", 0.80, 0.5),
        (Role.EXPERT, "animal", 0.97, 1.0),
        (Role.SPECIALIST, "blank", 0.97, 0.5),
    ],
)
def test_a_person_without_a_figure_counts_at_her_roles_starting_value(
    role: Role, kind: str, reliability: float, weight: float
) -> None:
    """No checked answer of hers moved her, so the calibration leaves her where she began."""
    points = CALIBRATED.points_of(
        _answer(NEW_ANNOTATOR, UNGROUPED, role=role), blank=kind == "blank"
    )

    assert points == points_of(reliability, weight)


def test_a_species_answer_without_her_group_figure_never_borrows_her_field_figure() -> None:
    learned = CALIBRATED.learned
    assert learned is not None
    no_group = replace(CALIBRATED, learned=replace(learned, groups={}))

    assert no_group.points_of(_answer(FIRST_ANNOTATOR, DEER)) == points_of(0.80)


@pytest.mark.parametrize(
    ("counts", "agreed"),
    [
        # Her 10 at 0.99 outweighs the other three at 0.80, so the median falls to 10 and only
        # the 11 lies within its reach of one animal. At equal points the median would be 11,
        # whose reach of 1.1 takes in all four.
        ((10.0, 11.0, 12.0, 12.0), (10.0, 2)),
        # All three agree within two animals of the median, and her 20 outweighs the two 21s
        # in the median of the agreeing counts, which equal points would put at 21.
        ((20.0, 21.0, 21.0), (20.0, 3)),
    ],
)
def test_a_calibration_moves_the_weighted_medians_of_a_count_raised_by_hand(
    counts: tuple[float, ...], agreed: tuple[float, int]
) -> None:
    """D-715: the median and the agreeing number weigh each count at its author's figure."""
    heavy, *light = counts
    votes = [
        _answer(FIRST_ANNOTATOR, number=heavy),
        *(_answer(PersonId(uuid.uuid4()), number=each) for each in light),
    ]
    rule = replace(
        STARTING,
        learned=LearnedPoints(
            fields={FIRST_ANNOTATOR: FigurePoints(points_of(0.99), points_of(0.99, 0.5))},
            groups={},
            group_of={},
        ),
    )

    (standing,) = ToleratedNumber().standings(votes, rule)

    assert (standing.number, standing.people) == agreed
