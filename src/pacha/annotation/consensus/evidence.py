"""What judging one field of a sequence reads, whole or as PACHA knew it at an earlier arrival.

A field's state follows from its answers, the versions of the rule with the calibrations, the
detector's boxes and the merges, each at its arrival (D-694). Leaving out what arrived after an
instant therefore gives the state that the field had at that instant. The review screen asks
whether a field was Final before an answer, a calibration's result asks which fields it changed,
and the validation report asks what the rule knew when a field became Final (D-740).
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from pacha.annotation.consensus.detector import Detector
from pacha.annotation.consensus.experts import Availability
from pacha.annotation.consensus.judgement import FieldJudgement, RuleVersions, judge
from pacha.annotation.consensus.restricted import by_agreement
from pacha.annotation.consensus.rule import (
    CountedAnswer,
    FieldShape,
    NotCountedAnswer,
    arrival_order,
    current,
)
from pacha.annotation.merges import OptionMove
from pacha.shared_kernel.identifiers import ObservationFieldId, OrganisationId, SequenceId
from pacha.shared_kernel.values import ArrivalKey


@dataclass(frozen=True)
class FieldPlace:
    """Where a field of a sequence stands.

    Attributes:
        organisation: The organisation whose rule judges it.
        observation_field: The observation field that it asks.
        sequence: Its sequence.
    """

    organisation: OrganisationId
    observation_field: ObservationFieldId
    sequence: SequenceId


@dataclass(frozen=True)
class FieldEvidence:  # pylint: disable=too-many-instance-attributes  # One per kind of arrival.
    """What judging one field reads: the parts that the file holds for it.

    Attributes:
        place: Where the field stands.
        shape: The observation field behind the field of the sequence.
        versions: Every version of the organisation's rule, with its arrival.
        answers: The counted answers that arrived, in arrival order.
        not_counted: The answers that arrived and do not count.
        detector: What the detector gave the field's sequence.
        moves: The merges of two individuals that arrived and counted, which only an individual
            field reads.
        waits_for_species: Whether the species of the field's animal is not Final yet, so the
            answers on its individual are left out of ``answers``.
        agreeing_answers: The agreeing answers that make a restricted field Final (D-955), or None
            for a field that every member reads, which votes by points.
        waiting: The answers that wait for that species, in arrival order.
    """

    place: FieldPlace
    shape: FieldShape
    versions: RuleVersions
    answers: tuple[CountedAnswer, ...]
    not_counted: tuple[NotCountedAnswer, ...]
    detector: Detector
    moves: tuple[OptionMove, ...] = ()
    waits_for_species: bool = False
    agreeing_answers: int | None = None
    waiting: tuple[CountedAnswer, ...] = ()

    def judged(self, availability: Availability | None = None) -> FieldJudgement:
        """Judge the field from this evidence.

        A restricted field counts the people who agree in place of the points (D-955). Every
        reading of a field judges it here, so the review screen, a calibration's result and the
        validation report follow the same vote as the field's state.

        Args:
            availability: Who could still take the field now, or None.

        Returns:
            The judgement that the rule derives.
        """
        judgement = judge(
            self.answers,
            self.shape,
            self.versions,
            self.not_counted,
            self.detector,
            moves=self.moves,
            availability=availability,
        )
        if self.waits_for_species:
            # A person's newer answer still replaces her earlier one while both wait (D-241).
            _, superseded = current(self.waiting, self.not_counted)
            judgement = replace(judgement, superseded=superseded)
        if self.agreeing_answers is None:
            return judgement
        return by_agreement(judgement, self.answers, self.agreeing_answers, self.moves)

    def current_answers(self) -> list[CountedAnswer]:
        """Give each author's newest counted answer, which the vote reads (D-241).

        Returns:
            The current answers, in arrival order.
        """
        kept, _ = current(self.answers, self.not_counted)
        return kept

    def before(self, instant: ArrivalKey) -> "FieldEvidence":
        """Keep only what had arrived before an arrival.

        Args:
            instant: The arrival, which stays out with everything after it.

        Returns:
            The evidence as it stood just before the arrival.
        """
        return self._arrived(lambda arrival: arrival_order(arrival) < arrival_order(instant))

    def until(self, instant: ArrivalKey) -> "FieldEvidence":
        """Keep only what had arrived up to an arrival.

        Args:
            instant: The arrival, which stays in.

        Returns:
            The evidence as it stood once the arrival was handled.
        """
        return self._arrived(lambda arrival: arrival_order(arrival) <= arrival_order(instant))

    def _arrived(self, had: Callable[[ArrivalKey], bool]) -> "FieldEvidence":
        # Each arrival reads the version in force at it, so the versions that arrived later stay
        # out too (D-1095). The detector's boxes stay whole: a box that arrived later only
        # disputes a blank that was Final before it, and the blank stays Final (D-247).
        return replace(
            self,
            versions=RuleVersions(
                self.versions.first,
                tuple((key, version) for key, version in self.versions.later if had(key)),
            ),
            answers=tuple(given for given in self.answers if had(given.arrival)),
            not_counted=tuple(given for given in self.not_counted if had(given.arrival)),
            moves=tuple(move for move in self.moves if had(move.arrival)),
        )
