"""Unit tests of the second expert that a sensitive species needs (UC-07 V3).

A field needs another expert once the annotators sent it to the experts as a sensitive species and
the agreement of one expert or specialist left it Open (D-944). Either half alone sends it to no
coordinator, because annotators may still make the field Final (D-941).
"""

import uuid
from typing import Final

import pytest

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import judge
from pacha.annotation.consensus.rule import CountedAnswer, FieldShape, Rule
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import FieldKind, FieldState, Role
from pacha.shared_kernel.identifiers import FieldValueId, PersonId
from tests.support.votes import vote

TAPIR: Final = FieldValueId(uuid.UUID(int=741))
DEER: Final = FieldValueId(uuid.UUID(int=742))
SPECIES: Final = FieldShape(
    FieldKind.SPECIES, several_values=False, sensitive_values=frozenset({TAPIR})
)
EXPERT: Final = 1
CHANGED: Final = 2
ONE_EXPERT: Final = ExpertsOnHand(
    experts=frozenset({PersonId(uuid.UUID(int=EXPERT))}), specialists=frozenset()
)
SPECIALIST: Final = 3
ONE_SPECIALIST: Final = ExpertsOnHand(
    experts=frozenset(), specialists=frozenset({PersonId(uuid.UUID(int=SPECIALIST))})
)
NOBODY: Final = ExpertsOnHand(experts=frozenset(), specialists=frozenset())


def test_a_sensitive_species_that_its_only_specialist_agreed_on_needs_another_expert() -> None:
    """A specialist's answer counts as an expert's, so the coordinators learn of it (D-941)."""
    annotators = [vote(name, on_hand=ONE_SPECIALIST) for name in (TAPIR, TAPIR, DEER, DEER)]
    agreeing = vote(TAPIR, role=Role.SPECIALIST, author=SPECIALIST, on_hand=ONE_SPECIALIST)

    judged = judge([*annotators, agreeing], SPECIES, Rule.of(DEFAULT_RULE))

    assert (judged.state, judged.needs_another_expert) == (FieldState.OPEN, True)


@pytest.mark.parametrize(
    "answers",
    [
        # The only expert answered a field that never waited as a sensitive species.
        [vote(DEER), vote(TAPIR, role=Role.EXPERT, author=EXPERT, on_hand=ONE_EXPERT)],
        # The field waited until one of its annotators changed her answer, and no expert answered.
        [
            vote(TAPIR, on_hand=ONE_EXPERT),
            vote(TAPIR, author=CHANGED, on_hand=ONE_EXPERT),
            vote(DEER, author=CHANGED, on_hand=NOBODY),
        ],
    ],
    ids=["never sent to the experts", "never answered by an expert"],
)
def test_a_field_without_a_half_agreed_sensitive_species_needs_no_other_expert(
    answers: list[CountedAnswer],
) -> None:
    judged = judge(answers, SPECIES, Rule.of(DEFAULT_RULE))

    assert (judged.state, judged.needs_another_expert) == (FieldState.OPEN, False)
