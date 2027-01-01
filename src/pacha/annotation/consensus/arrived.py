"""What had arrived of a field by one arrival, which one reading of the consensus rule weighs.

pacha.annotation.consensus.judgement follows a field through its arrivals. Each arrival adds an
answer or a box of the detector, or moves the votes of an individual that a merge absorbed.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Final

from pacha.annotation.consensus.cases import Waiver
from pacha.annotation.consensus.rule import CountedAnswer, casts_vote, current
from pacha.annotation.merges import Sent, follow_merges


@dataclass(frozen=True)
class Arrived:
    """What had arrived of a field by one arrival: its counted answers and the detector's boxes.

    Attributes:
        given: The counted answers that had arrived, in arrival order.
        boxed: Whether a box of the detector had arrived.
        expert_answered: Whether this arrival is an expert's or a specialist's answer.
        sent: Each option that a standing merge absorbed, with the option it went to.
    """

    given: tuple[CountedAnswer, ...]
    boxed: bool
    expert_answered: bool
    sent: Sent = ()

    @property
    def waiver(self) -> Waiver:
        """The waiver of this reading, which the newest answer's experts on hand decide (D-947)."""
        return Waiver.at(self.given[-1].on_hand if self.given else None)

    def voting(self) -> tuple[Sequence[CountedAnswer], list[CountedAnswer]]:
        """Give the current answers of the field, and those among them that vote.

        Returns:
            Each author's newest answer, and each one that votes with the option that the
            standing merges give it.
        """
        kept, _ = current(self.given)
        return kept, [_after_merges(given, self.sent) for given in kept if casts_vote(given)]


NOTHING_ARRIVED: Final = Arrived((), boxed=False, expert_answered=False)
"""A field before its first arrival."""


@dataclass(frozen=True)
class Box:
    """The arrival of one box of the detector on the field's sequence, which may dispute a blank.

    The box has a type of its own, so no empty value stands for it in the course of a field (C7
    of D-1066).
    """


BOX: Final = Box()
"""The one value of a box's arrival, since every box disputes a blank alike."""


def _after_merges(given: CountedAnswer, sent: Sent) -> CountedAnswer:
    # An answer on the individual field votes for the individual it names, or for the code that
    # the standing merges lead that individual to (UC-49 V1.1).
    table = dict(sent)
    return replace(given, values=frozenset(follow_merges(table, value) for value in given.values))
