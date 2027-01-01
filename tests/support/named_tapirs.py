"""An annotation batch that asks the species and the individual of two tapirs (UC-02 V15).

The invented tapir is a species identified individually. The batch of ``tests/support/answers.py``
asks a list and a number, and this scene turns the two fields into the species and the individual.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.dtos import IndividualAnswer, SequenceAnswer
from pacha.shared_kernel.enumerations import IndividualAnswerKind
from pacha.shared_kernel.identifiers import IndividualId, SpeciesId, TrackId
from tests.support.answers import AnswerScene
from tests.support.catalogue import Catalogue
from tests.support.identification import marked_in_turn

UNSURE = IndividualAnswer(
    kind=IndividualAnswerKind.NOT_IDENTIFIABLE, individual=None, views=frozenset()
)
"""The answer «not identifiable», which is a vote of an annotator too (UC-02 V15.2)."""


@dataclass
class TapirScene:
    """The annotator's batch with two tracks of a tapir and the catalogue of its species.

    Attributes:
        answers: The taken batch.
        catalogue: The tapirs known by sight.
        second_track: The track of the second animal; the scene's own track is the first.
    """

    answers: AnswerScene
    catalogue: Catalogue
    second_track: TrackId

    @classmethod
    def over(cls, answers: AnswerScene) -> Self:
        """Make a taken batch ask the species and the individual, and add the second track.

        Args:
            answers: The taken batch, with no answer yet.

        Returns:
            The scene.
        """
        with answers.world.by_hand() as rows:
            rows.execute(
                "UPDATE observation_field SET kind = 'species', several_values = 0 WHERE id = ?",
                (str(answers.listed),),
            )
            rows.execute(
                "UPDATE observation_field SET kind = 'individual' WHERE id = ?",
                (str(answers.number),),
            )
            rows.execute("UPDATE track SET kind = 'animal' WHERE id = ?", (str(answers.track),))
        answers.world.media.orders[answers.sequence] = answers.media
        catalogue = Catalogue(answers.world, SpeciesId(answers.values[0]))
        return cls(answers, catalogue, answers.add_track())

    def tapir(self, code: str) -> IndividualId:
        """Put a known tapir in the catalogue.

        Args:
            code: Its code.

        Returns:
            Its identifier.
        """
        return self.catalogue.individual(self.catalogue.draft(code))

    def proposal(self) -> IndividualAnswer:
        """Give the answer that proposes a new tapir from the two views of the sequence."""
        flanks = marked_in_turn(self.answers.media)
        views = frozenset(self.answers.media)
        kind = IndividualAnswerKind.NEW_INDIVIDUAL
        return IndividualAnswer(kind=kind, individual=None, views=views, flanks=flanks)

    def naming(self, individuals: Mapping[TrackId, IndividualAnswer | None]) -> SequenceAnswer:
        """Give her answer to the sequence: a tapir on each track, with its individual.

        Args:
            individuals: Her answer on the individual of each track that she answers; None leaves
                the field without an answer.

        Returns:
            The answer.
        """
        species = self.answers.chose(self.answers.values[0])
        answer = self.answers.answer_tracks(dict.fromkeys(individuals, (species,)))
        named = tuple(
            each.model_copy(update={"individual": individuals[each.track]})
            for each in answer.track_answers
        )
        return answer.model_copy(update={"track_answers": named})


def known(individual: IndividualId) -> IndividualAnswer:
    """Give the answer that names an individual of the catalogue.

    Args:
        individual: The individual.

    Returns:
        The answer.
    """
    return IndividualAnswer(
        kind=IndividualAnswerKind.CATALOGUE_INDIVIDUAL, individual=individual, views=frozenset()
    )
