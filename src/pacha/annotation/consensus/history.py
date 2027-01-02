"""When a field became Final and when it waited for an expert, which the review queue reads.

The judge follows a field through its arrivals, and each arrival may send the field to the experts
or end its wait. This module keeps the latest stretch of arrivals for each reason of the queue, a
spell, with the arrival at which it began.

Example: an annotator flags her answer at 10:00, a second one agrees at 10:05, and an expert's
answer makes the field Final at 11:00. The spell of the flag began at 10:00 and holds no more.

The finer rank of a species field goes to the experts while only a coarser rank is Final. Its wait
outlasts that moment, so the module also keeps which answers caused it (`FinerRankWait`).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from pacha.annotation.consensus.rule import EXPERT_ROLES, CountedAnswer
from pacha.shared_kernel.values import ArrivalKey


@dataclass(frozen=True)
class Spell:
    """The latest stretch of a field's arrivals during which it waited for an expert for one reason.

    Attributes:
        since: The arrival at which the stretch began.
        holds: Whether the field still waits after the last arrival.
    """

    since: ArrivalKey
    holds: bool


@dataclass(frozen=True)
class FieldHistory:
    """What the review queue reads of a field's arrivals, in the order every computer shares.

    Attributes:
        final_since: The arrival at which the field last became Final, or None while it is
            not Final. The draw of the random check reads it (D-1085).
        flag: The latest spell in which a flag, or an answer coarser than PACHA asks, made the
            field wait for an expert, or None. The field waits while either stands and the field
            is not Final, even after an expert answered it (UC-06 V5). While the rule waives that
            expert, an Open field waits only from the arrival at which a coarser rank than PACHA
            asks is Final, since the finer rank then goes to the experts (UC-37 main.1). A field
            that stays Final under the waiver waits until an expert's or a specialist's answer
            arrives (D-251, D-273).
        sensitive: The latest spell in which a sensitive species' species made the field wait
            for the experts, or None. The field waits once the annotators who agree on it sent
            it to them (D-944), and while it stays Final under the waiver of the experts
            (D-273, UC-16 pre).
        disagreement: The latest spell in which the field waited because its answers disagreed, or
            None. For a species field (`ranks.answers_disagree`), it begins when only a coarser
            rank is Final, such as the genus of two species, since the finer rank then goes to the
            experts (D-293, D-702), and it ends once the answers disagree no more. A field of any
            kind has two more beginnings. The first comes while the field is not Final and an
            expert is on hand, once it holds the annotators' answers that the rule grants before
            the experts (UC-06 V5, D-986). The second comes when an answer of an expert or a
            specialist takes the field out of Final (UC-19 E7.1, D-943). Either of these spells
            ends once a discard takes away the answers it rests on. Every spell ends when the
            field becomes Final. Every spell ends too when a flag, an answer coarser than its own
            group accepts or a sensitive species gives the reason instead, since one reason is
            enough.
        disputed: The latest spell in which the field held a blank that an animal disputed and no
            expert or specialist had answered, or None. The blank sweep asks an expert whatever the
            annotators answer, so the spell runs on once the field is Final, as a blank or as an
            animal (D-277, UC-02 V6).
        reopened_by_expert: Whether an answer of an expert or a specialist took the field out of
            Final, which it has not reached again. Such a field waits for the other experts and
            takes no annotator, whichever reason the queue gives (D-943).
    """

    final_since: ArrivalKey | None = None
    flag: Spell | None = None
    sensitive: Spell | None = None
    disagreement: Spell | None = None
    disputed: Spell | None = None
    reopened_by_expert: bool = False


NO_HISTORY: Final = FieldHistory()
"""The history of a field with no arrival."""


@dataclass(frozen=True)
class Waits:
    """For which reasons a field waits for an expert after one arrival (UC-06 V5, UC-16 pre).

    Attributes:
        flag: For a flag, or for a rank finer than the answers name.
        sensitive: For a sensitive species' species.
        disagreement: For answers that disagree on the animal, from the arrival at which only a
            coarser rank than PACHA asks is Final, for a field that is still not Final after the
            number of annotators' answers that the rule sets (D-986), and for a field that an
            expert's or a specialist's answer took out of Final, until it is Final again (UC-19
            E7.1, D-943).
        disputed: For a blank that an animal disputes, until an expert or a specialist answers
            (D-277).
    """

    flag: bool
    sensitive: bool
    disagreement: bool
    disputed: bool

    @staticmethod
    def for_the_blank_sweep(answers: Iterable[CountedAnswer], *, disputed: bool) -> bool:
        """Tell whether a disputed blank still waits for the one expert whom the sweep asks (D-277).

        Args:
            answers: The answers that had arrived.
            disputed: Whether an animal disputed a blank among them.

        Returns:
            True until an expert or a specialist answers the field, whatever her answer.
        """
        return disputed and not any(given.role in EXPERT_ROLES for given in answers)


@dataclass(frozen=True)
class FinerRankWait:
    """Which answers keep the finer rank of an Open species field with the experts.

    The finer rank goes to the experts while only a coarser rank than PACHA asks is Final (D-293,
    UC-37 main.1). One more answer may then leave no rank Final. The finer rank stays with the
    experts all the same while the answers that made it doubtful stand (UC-06 V5). Three causes
    make it doubtful, and each keeps a wait of its own, so the wait of a corrected answer never
    passes to another cause.

    Example: no expert is active, and the genus is enough for a big cat. One annotator answers
    the genus Puma and two answer Leopardus tigrinus, so only their family is Final and the
    answers disagree. The first annotator then corrects her genus to a flagged tigrinus. No rank
    is Final any more, so the flag begins no wait, and the field leaves the experts.

    Attributes:
        disagreement: The finer rank waits because the answers disagree on the animal
            (`ranks.answers_disagree`). Not visible and unknown name none.
        flag: The finer rank waits because an answer carries a flag, or is coarser than PACHA
            asks of the animal it names (UC-02 V3).
        coarser_answer: The finer rank waits because a complete answer, whose own species group
            accepts its rank, stands beside another answer for its taxon, and no single group
            holds the two. PACHA then asks the species, which the complete answer does not name.
    """

    disagreement: bool = False
    flag: bool = False
    coarser_answer: bool = False

    def after(
        self, *, coarser_rank_final: bool, several_taxa: bool, flagged: bool, coarser_answer: bool
    ) -> "FinerRankWait":
        """Follow the three waits through one more arrival that leaves the field Open.

        Args:
            coarser_rank_final: Whether a coarser rank than PACHA asks is Final, without which
                no wait begins.
            several_taxa: Whether the current answers disagree on the animal
                (`ranks.answers_disagree`).
            flagged: Whether a current answer carries a flag, or is coarser than PACHA asks of
                the animal it names.
            coarser_answer: Whether a complete answer leaves the species open beside another
                answer for its taxon (`ranks.complete_answer_leaves_species_open`).

        Returns:
            The waits after the arrival; each ends once its own cause stands no more.
        """
        # A complete answer sends the species only where nobody disagrees (UC-02 V3). A wait begun
        # beside a disagreement would stay hidden until a later correction ended the disagreement.
        sends_species = coarser_rank_final and not several_taxa
        return FinerRankWait(
            disagreement=several_taxa and (coarser_rank_final or self.disagreement),
            flag=flagged and (coarser_rank_final or self.flag),
            coarser_answer=coarser_answer and (sends_species or self.coarser_answer),
        )


def waits_for_a_second_expert(history: FieldHistory, kept: Iterable[CountedAnswer]) -> bool:
    """Tell whether a species that went to the experts as sensitive still needs one of them.

    The first expert who agrees ends the spell, because annotators may then answer again (D-741,
    D-944). Her agreement alone makes no sensitive species Final, so another expert still has to
    answer the field (UC-07 V3).

    Example: two annotators name a tapir, a sensitive species, two name a deer and one expert
    agrees on the tapir. The lead of 3.48 points misses the 4.18 that the species needs.

    Args:
        history: The history of a field that is not Final.
        kept: The field's current answers.

    Returns:
        True when the field once waited as a sensitive species and an answer of an expert or a
        specialist stands on it.
    """
    return history.sensitive is not None and any(given.role in EXPERT_ROLES for given in kept)


def latest_spell(arrivals: Iterable[tuple[ArrivalKey, bool]]) -> Spell | None:
    """Find the last run of arrivals after each of which a field waited.

    Args:
        arrivals: Each arrival of the field, in the order every computer shares (D-1091), with
            whether the field waited after it.

    Returns:
        The spell that began at the first arrival of that run and holds when the run reaches the
        last arrival; None when the field never waited.
    """
    since: ArrivalKey | None = None
    waited = False
    for key, waits in arrivals:
        if waits and not waited:
            since = key
        waited = waits
    return None if since is None else Spell(since, holds=waited)
