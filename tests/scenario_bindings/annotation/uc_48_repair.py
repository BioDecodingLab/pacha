"""The steps of UC-48 E7, where a view of an animal fails to open.

The world is the expert's review batch over two sequences that Media imported from a card, with a
bear in each (tests/support/media_beside.py). Media reads the files, writes the records of the
repair and restores a file from the backup, and Annotation receives those records as the cloud
store hands them to every computer (D-370). Each step is a function that a table lists by its text.
"""

import re
import uuid
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Final, Self

from pacha.media import records
from pacha.shared_kernel.dtos import AnimalToIdentify, IndividualAnswer, UnsavedWork
from pacha.shared_kernel.enumerations import IndividualAnswerKind, NoticeKind, Role
from pacha.shared_kernel.identifiers import FieldOfASequenceId, MediaId, PersonId, TrackId
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.answers import give_facts
from tests.support.desktop_shell import person_named
from tests.support.identification_queries import IdentifyingScene
from tests.support.media_beside import FIRST, SECOND, MediaBeside
from tests.support.review_answers import ReviewScene
from tests.support.scenario_worlds import unknown_step

_THIRD: Final = "IMG_0003.JPG"
"""The photo of the card's second sequence."""
_VALERIA: Final = person_named("Valeria Montes")


@dataclass
class RepairFlow:
    """An expert's batch with a bear in each of two sequences of a card that Media imported.

    Attributes:
        scene: The batch, its catalogue and the votes of other people.
        beside: Media and the coordinator's computer, beside the Annotation world.
        second: The row of the individual field of the bear in the second sequence.
        track: The track of that bear.
        next: What the last request for the next animal returned.
        seeded: The rows of the annotators' answers as the Given steps left them.
    """

    scene: IdentifyingScene
    beside: MediaBeside
    second: FieldOfASequenceId
    track: TrackId
    next: AnimalToIdentify | None = None
    seeded: list[tuple[object, ...]] = field(default_factory=list)

    @classmethod
    def on(cls, world: PartitionWorld, folder: Path, stack: ExitStack) -> Self:
        """Import the card with Media and let the expert take a batch of its two sequences.

        Args:
            world: A fresh world.
            folder: The scenario's folder, which holds Media's world beside the Annotation one.
            stack: Keeps Media's world open until the scenario ends.

        Returns:
            The world of flow E7.
        """
        beside = MediaBeside.open(world, folder, stack, coordinator=_VALERIA)
        review = ReviewScene.take(
            world,
            doubts=2,
            held=(beside.sequence_of(FIRST), beside.sequence_of(_THIRD)),
            media=(beside.medium_of(FIRST), beside.medium_of(SECOND)),
        )
        scene = IdentifyingScene.take(world, review)
        second, track = review.fields[1], TrackId(uuid.uuid4())
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 1, 'animal', 'drawn', ?, NULL)",
                (str(track), str(review.offer.sequences[1])),
            )
            connection.execute(
                "UPDATE field_of_a_sequence SET track = ? WHERE id = ?", (str(track), str(second))
            )
        scene.scene.settle_species(track)
        scene.wait_in_queue(second)
        give_facts(world, [review.offer.sequences[1]])
        world.media.orders[review.offer.sequences[1]] = (beside.medium_of(_THIRD),)
        scene.scene.film([beside.medium_of(_THIRD)], track=track)
        beside.media.people.give(review.expert, Role.EXPERT)
        beside.media.people.give(_VALERIA, Role.COORDINATOR)
        return cls(scene, beside, second, track)

    @property
    def expert(self) -> PersonId:
        """The expert who holds the batch."""
        return self.scene.scene.expert

    def run(self, step: Step) -> bool | None:
        """Carry out one step, or read it for a Then step.

        Args:
            step: The step.

        Returns:
            For a Then step, whether it holds.
        """
        for pattern, handler in _STEPS:
            if pattern.fullmatch(step.text) is not None:
                return handler(self)
        return unknown_step("UC-48", step)

    def offered(self) -> TrackId | None:
        """Read the animal that PACHA offers the expert now."""
        found = self.scene.scene.world.service.get_next_animal_to_identify(self.expert)
        return None if found is None else found.animal

    def damage_the_first_photo(self) -> None:
        """Lose the copy of the first photo on her computer, while the cloud keeps it whole."""
        medium = self.beside.medium_of(FIRST)
        with self.beside.media.own.bound():
            path = PurePosixPath(records.media_named([medium])[0].store_path)
        self.beside.media.cloud.files[medium] = self.beside.media.store.copies.pop(path)
        # Both bears hold an annotator's answer. Two agree on the second bear, so its larger lead
        # puts the first bear before it.
        bear = self.scene.scene.individual("Bear 1")
        lorena = self.scene.person("Lorena Castillo", Role.ANNOTATOR)
        samuel = self.scene.person("Samuel", Role.ANNOTATOR)
        self.scene.vote(lorena, None, role=Role.ANNOTATOR)
        self.scene.vote(lorena, bear, role=Role.ANNOTATOR, row=self.second)
        self.scene.vote(samuel, bear, role=Role.ANNOTATOR, row=self.second)
        self.seeded = self.annotators_answers()

    def open_the_bear(self) -> None:
        """Ask for the next animal, as the screen does when she opens one."""
        self.next = self.scene.scene.world.service.get_next_animal_to_identify(self.expert)

    def fetched_again(self) -> bool:
        """Tell whether Media fetches the lost photo from the cloud store and opens it."""
        photo = self.beside.medium_of(FIRST)
        return self.beside.media.service.get_medium(self.expert, photo).opens

    def still_the_first_bear(self) -> bool:
        """Tell whether the first bear stays in front of her."""
        return self.next is not None and self.next.animal == self.scene.scene.track

    def break_the_third_photo(self) -> None:
        """Make the second bear's photo fail to open, also after PACHA fetches it again."""
        self.beside.break_photo(_THIRD)

    def open_the_second_bear(self) -> None:
        """Open the second bear, whose photo fails, and set the animal aside in repair."""
        # She sets the first bear aside, so PACHA offers her the second one next (UC-48 V5).
        self.scene.scene.world.service.set_aside_field(
            self.expert,
            self.scene.scene.review.field,
            UnsavedWork(tracks=(), track_answers=(), chosen_value=None),
        )
        self.open_the_bear()
        assert self.next is not None
        assert self.next.animal == self.track
        photo: MediaId = self.beside.medium_of(_THIRD)
        if not self.beside.media.service.get_medium(self.expert, photo).opens:
            self.beside.media.service.send_track_to_repair(self.expert, self.track, photo, None)
            self.beside.carry()

    def set_aside_in_repair(self) -> bool:
        """Tell whether the second bear's sequence waits in repair."""
        rows = self.scene.scene.world.rows(
            "SELECT in_repair FROM sequence_repair WHERE sequence = ?",
            str(self.scene.scene.review.offer.sequences[1]),
        )
        return rows == [(1,)]

    def coordinator_told(self) -> bool:
        """Tell whether the coordinator holds one notice of the missing photo."""
        told = [n for n in self.beside.notices() if n.kind is NoticeKind.MEDIUM_MISSING_OR_ALTERED]
        return len(told) == 1

    def shows_the_first_bear(self) -> bool:
        """Tell whether PACHA offers the other bear of the batch."""
        return self.offered() == self.scene.scene.track

    def restore(self) -> None:
        """Restore the file from the backup, once she finished with the first bear."""
        self.scene.scene.world.service.record_individual_answer(
            self.expert,
            self.scene.scene.track,
            IndividualAnswer(
                kind=IndividualAnswerKind.NOT_IDENTIFIABLE, individual=None, views=frozenset()
            ),
        )
        self.scene.land()
        self.beside.restore()

    def second_bear_returns(self) -> bool:
        """Tell whether PACHA offers her the second bear again."""
        return not self.set_aside_in_repair() and self.offered() == self.track

    def annotators_answers(self) -> list[tuple[object, ...]]:
        """Read the answers of every person but the expert."""
        return self.scene.scene.world.rows(
            "SELECT a.id, o.named_individual, a.state, a.counted FROM answer a"
            " JOIN observation o ON o.id = a.id WHERE a.classified_by != ? ORDER BY a.id",
            str(self.expert),
        )

    def answers_unchanged(self) -> bool:
        """Tell whether the annotators' answers on both bears stay as they were."""
        return self.annotators_answers() == self.seeded


_STEPS: Final[tuple[tuple[re.Pattern[str], Callable[[RepairFlow], bool | None]], ...]] = tuple(
    (re.compile(pattern), handler)
    for pattern, handler in (
        (
            r"a photo of the bear filmed at EST07 is damaged on the computer of .+, an expert",
            RepairFlow.damage_the_first_photo,
        ),
        (r"[\w ]+ opens the bear", RepairFlow.open_the_bear),
        (
            r"PACHA fetches the photo again from the cloud store and shows it",
            RepairFlow.fetched_again,
        ),
        (r"[\w ]+ goes on comparing that bear", RepairFlow.still_the_first_bear),
        (
            r"a photo of the bear filmed at EST13 still fails after PACHA fetches it again",
            RepairFlow.break_the_third_photo,
        ),
        (r"[\w ]+ opens that bear", RepairFlow.open_the_second_bear),
        (r"PACHA sends the bear to repair", RepairFlow.set_aside_in_repair),
        (r"PACHA tells [\w ]+, a coordinator", RepairFlow.coordinator_told),
        (
            r"PACHA shows [\w ]+ the next animal of the review batch",
            RepairFlow.shows_the_first_bear,
        ),
        (r"[\w ]+ restores the file from the verified backup \(UC-14 V5\)", RepairFlow.restore),
        (
            r"the bear filmed at EST13 returns to the review batch of .+",
            RepairFlow.second_bear_returns,
        ),
        (r"the answers already given on both bears do not change", RepairFlow.answers_unchanged),
    )
)
