"""The steps of UC-48 E8, where a reference photo was erased and a view is in «Papelera».

Media imports a card with three sequences: the bear filmed at EST07, the bear filmed at EST10, and
an old sighting whose photo became a reference photo of «Oso andino 1». Media signs the acts on the
files, and Annotation and the coordinator's computer receive its records (D-370).
"""

import datetime as dt
import uuid
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.media.recycle_bin import RecycleBin
from pacha.shared_kernel.dtos import (
    AnimalToIdentify,
    IndividualAnswer,
    MediaSelection,
    PhotoUpload,
)
from pacha.shared_kernel.enumerations import (
    FileState,
    Flank,
    IndividualAnswerKind,
    LostMediumSequenceDecision,
    NoticeKind,
    Role,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    IndividualId,
    PersonId,
    SequenceId,
    TrackId,
)
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.answers import give_facts
from tests.support.desktop_shell import person_named
from tests.support.identification import marked_in_turn
from tests.support.identification_queries import IdentifyingScene
from tests.support.media_beside import FIRST, SECOND, MediaBeside
from tests.support.media_world import burst, local
from tests.support.review_answers import ReviewScene
from tests.support.scenario_worlds import unknown_step
from tests.support.store_check import StoreScene

_VIEW, _OTHER_VIEW, _REFERENCE = "IMG_0003.JPG", "IMG_0004.JPG", "IMG_0005.JPG"
"""The two views of the bear filmed at EST10, and the photo of the old sighting."""
_VALERIA: Final = person_named("Valeria Montes")
_CODE: Final = "Oso andino 1"
_REASON: Final = "muestra la cara de una guardaparque"


@dataclass
# pylint: disable-next=too-many-instance-attributes  # One field per part that a Then step reads.
class GoneFileFlow:
    """An expert's batch with a bear in each of two sequences, beside Media and a coordinator.

    Attributes:
        scene: The batch, its catalogue and the review queue.
        beside: Media and the coordinator's computer, beside the Annotation world.
        second: The row of the individual field of the bear filmed at EST10.
        track: The track of that bear.
        bear: The individual «Oso andino 1», with two reference photos.
        work: The choice that she had made on the second bear when it went to repair.
        next: What the last request for the next animal returned.
        before: The erased photo's record and the first bear's views, before her answer.
    """

    scene: IdentifyingScene
    beside: MediaBeside
    second: FieldOfASequenceId
    track: TrackId
    bear: IndividualId
    work: IndividualAnswer
    next: AnimalToIdentify | None = None
    before: list[object] = field(default_factory=list)

    @classmethod
    # pylint: disable-next=too-many-locals  # One local per part of the card, batch and catalogue.
    def on(cls, world: PartitionWorld, folder: Path, stack: ExitStack) -> Self:
        """Import the card with Media and let the expert take a batch of its first two sequences.

        Args:
            world: A fresh world.
            folder: The scenario's folder, which holds Media's world beside the Annotation one.
            stack: Keeps Media's world open until the scenario ends.

        Returns:
            The world of flow E8.
        """
        files = burst(local(2025, 10, 5, 10, 0), [2, 120, 2, 120])
        beside = MediaBeside.open(world, folder, stack, files=files, coordinator=_VALERIA)
        review = ReviewScene.take(
            world,
            doubts=2,
            held=(beside.sequence_of(FIRST), beside.sequence_of(_VIEW)),
            media=(beside.medium_of(FIRST), beside.medium_of(SECOND)),
        )
        scene = IdentifyingScene.take(world, review)
        second, track = review.fields[1], TrackId(uuid.uuid4())
        photos = (
            PhotoUpload(file="left-flank.jpg", flank=Flank.LEFT),
            PhotoUpload(file="right-flank.jpg", flank=Flank.RIGHT),
        )
        bear = scene.scene.individual(_CODE, flanks=photos)
        scene.put_bear_in(review.offer.sequences[1], second, track)
        # Two annotators agree on the second bear, so its larger lead puts the first one before it.
        lorena = scene.person("Lorena Castillo", Role.ANNOTATOR)
        samuel = scene.person("Samuel", Role.ANNOTATOR)
        scene.vote(lorena, None, role=Role.ANNOTATOR)
        scene.vote(lorena, bear, role=Role.ANNOTATOR, row=second)
        scene.vote(samuel, bear, role=Role.ANNOTATOR, row=second)
        give_facts(world, [review.offer.sequences[1]])
        views = (beside.medium_of(_VIEW), beside.medium_of(_OTHER_VIEW))
        world.media.orders[review.offer.sequences[1]] = views
        scene.scene.film(views, track=track)
        beside.media.people.give(review.expert, Role.EXPERT)
        # The computer of Media's world is the coordinator's own, so it empties the bin.
        StoreScene.over(beside.media)
        beside.media.people.give(_VALERIA, Role.COORDINATOR)
        work = IndividualAnswer(
            kind=IndividualAnswerKind.CATALOGUE_INDIVIDUAL,
            individual=bear,
            views=frozenset({views[1]}),
            flanks=marked_in_turn(views[1:]),
        )
        return cls(scene, beside, second, track, bear, work)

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
        handler = _STEPS.get(step.text)
        return unknown_step("UC-48", step) if handler is None else handler(self)

    def _carry(self) -> None:
        """Hand Media's records on, and let the Annotation world read the files' new states."""
        self.beside.media.shell.later()
        self.beside.carry()
        self._link_the_reference_photo()
        names = (FIRST, SECOND, _VIEW, _OTHER_VIEW, _REFERENCE)
        self.scene.scene.world.media.states.update(
            {
                self.beside.medium_of(name): FileState(self.beside.scene.row(name).file_state)
                for name in names
            }
        )

    def _link_the_reference_photo(self) -> None:
        # One of the bear's two photos comes from the old sighting, so Media holds its file. A
        # record that arrives replays the catalogue, which writes the photo that she uploaded.
        with self.scene.scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE reference_photo SET medium = ?"
                " WHERE id = (SELECT min(id) FROM reference_photo)",
                (str(self.beside.medium_of(_REFERENCE)),),
            )
        self.scene.list_reference_photos()

    def _send_to_the_bin(self, name: str) -> None:
        photo = MediaSelection(
            media=frozenset({self.beside.medium_of(name)}), card=None, deployment=None
        )
        self.beside.media.service.change_file_state(
            _VALERIA, photo, FileState.IN_THE_RECYCLE_BIN, _REASON
        )
        self._carry()

    def _open_next(self) -> AnimalToIdentify:
        self.next = self.scene.scene.world.service.get_next_animal_to_identify(self.expert)
        assert self.next is not None, "her batch holds a bear that waits for her"
        return self.next

    def _opens_for_her(self, name: str) -> bool:
        medium = self.beside.medium_of(name)
        return self.beside.media.service.get_medium(self.expert, medium).content is not None

    def _repairs(self) -> list[tuple[object, ...]]:
        return self.scene.scene.world.rows(
            "SELECT sequence FROM sequence_repair WHERE in_repair ORDER BY sequence"
        )

    def _told(self) -> int:
        kinds = [notice.kind for notice in self.beside.notices()]
        return kinds.count(NoticeKind.MEDIUM_MISSING_OR_ALTERED)

    # --- The first case: a reference photo that was erased

    def the_photo_shows_a_face(self) -> None:
        """Make the photo of the old sighting one of the bear's two reference photos."""
        self._link_the_reference_photo()
        rows = self.scene.scene.world.rows("SELECT medium FROM reference_photo")
        assert (str(self.beside.medium_of(_REFERENCE)),) in rows
        assert len(rows) == 2

    def erase_after_thirty_days(self) -> None:
        """Send the photo to «Papelera» and let PACHA empty the bin 30 days later."""
        self._send_to_the_bin(_REFERENCE)
        media = self.beside.media
        media.shell.clock.advance(dt.timedelta(days=30))
        assert RecycleBin(media.own, media.ports, media.service.change_file_state).erase_due() == 1
        self._carry()

    def open_the_first_bear(self) -> None:
        """Open the bear filmed at EST07, whose own views are whole."""
        assert self._open_next().animal == self.scene.scene.track
        self.before = self._records()

    def shows_the_mark_of_the_erased_photo(self) -> bool:
        """Tell whether «Oso andino 1» shows its other photo and the state of the erased one."""
        scene = self.scene.scene
        candidates = scene.world.service.list_candidate_individuals(self.expert, scene.track, set())
        (bear,) = [each for each in candidates if each.code == _CODE]
        states = {photo.medium: photo.file_state for photo in bear.reference_photos}
        erased = self.beside.medium_of(_REFERENCE)
        return (
            states.pop(erased) is FileState.ERASED
            and list(states.values()) == [FileState.AVAILABLE]
            and not self._opens_for_her(_REFERENCE)
        )

    def fetches_nothing(self) -> bool:
        """Tell whether Media asked the cloud store for no file."""
        return not self.beside.media.cloud.fetched

    def repairs_nothing(self) -> bool:
        """Tell whether no sequence waits in repair and the coordinator holds no notice of one."""
        return not self._repairs() and self._told() == 0

    def choose_the_bear(self) -> None:
        """Name «Oso andino 1» for the first bear, by both of its own views."""
        views = (self.beside.medium_of(FIRST), self.beside.medium_of(SECOND))
        self.scene.scene.world.service.record_individual_answer(
            self.expert,
            self.scene.scene.track,
            IndividualAnswer(
                kind=IndividualAnswerKind.CATALOGUE_INDIVIDUAL,
                individual=self.bear,
                views=frozenset(views),
                flanks=marked_in_turn(views),
            ),
        )
        self.scene.land()

    def answer_saved(self) -> bool:
        """Tell whether her answer names the bear."""
        scene = self.scene.scene
        outcome = scene.world.service.get_individual_outcome(self.expert, scene.track)
        return outcome.answer.individual == self.bear

    def _records(self) -> list[object]:
        media = self.beside.scene
        shown = self.scene.scene.world.rows(
            "SELECT medium FROM bounding_box WHERE track = ? ORDER BY medium",
            str(self.scene.scene.track),
        )
        return [repr(media.row(name).__data__) for name in (_REFERENCE, FIRST, SECOND)] + [shown]

    def records_unchanged(self) -> bool:
        """Tell whether the erased photo's record and the first bear's views stay as they were."""
        return self._records() == self.before

    # --- The second case: a view in «Papelera»

    def bin_a_view(self) -> None:
        """Send one of the two views of the bear filmed at EST10 to «Papelera»."""
        self._send_to_the_bin(_VIEW)

    def open_the_second_bear(self) -> None:
        """Open that bear, whose view shows a mark, and let the window send it to repair."""
        assert self._open_next().animal == self.track
        media = self.beside.media.service
        view = self.beside.medium_of(_VIEW)
        if not media.get_medium(self.expert, view).opens:
            media.send_track_to_repair(self.expert, self.track, view, self.work)
            self._carry()

    def shows_the_mark_of_the_view(self) -> bool:
        """Tell whether the view gives its state and no file, and PACHA fetched nothing.

        The window sent the bear to repair as it opened, so ``next`` holds what she saw then, and
        the bear is no longer the next one that PACHA offers.
        """
        assert self.next is not None
        assert self._offered() != self.track
        states = [view.file_state for view in self.next.views]
        return (
            states == [FileState.IN_THE_RECYCLE_BIN, FileState.AVAILABLE]
            and not self._opens_for_her(_VIEW)
            and self.fetches_nothing()
        )

    def set_aside_and_told(self) -> bool:
        """Tell whether the second bear's sequence waits in repair and the coordinator knows."""
        waiting = [(str(self._second_sequence()),)]
        return self._repairs() == waiting and self._told() == 1 and self._offered() is None

    def _second_sequence(self) -> SequenceId:
        return self.scene.scene.review.offer.sequences[1]

    def _offered(self) -> TrackId | None:
        found = self.scene.scene.world.service.get_next_animal_to_identify(self.expert)
        return None if found is None else found.animal

    def answer_from_the_rest(self) -> None:
        """Have the bear answered from its remaining view, as from a sequence with a lost file."""
        self.beside.media.service.mark_medium_lost(
            _VALERIA,
            self.beside.medium_of(_VIEW),
            _REASON,
            LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA,
        )
        self._carry()

    def comes_back_with_her_work(self) -> bool:
        """Tell whether PACHA offers the bear again, its sequence incomplete and her work usable.

        Her choice stays on her screen (RP6 in docs/design/media.md), so it returns with the bear
        while the view that she picked still opens.
        """
        picked = {self.beside.medium_of(_OTHER_VIEW)}
        return (
            self._offered() == self.track
            and bool(self.beside.scene.sequence_of(_VIEW).incomplete)
            and self.work.views == picked
            and self._opens_for_her(_OTHER_VIEW)
        )


_STEPS: Final[dict[str, Callable[[GoneFileFlow], bool | None]]] = {
    "a reference photo of «Oso andino 1» also showed a ranger's face": (
        GoneFileFlow.the_photo_shows_a_face
    ),
    "a coordinator sent the photo to «Papelera» with a reason, and PACHA erased the file 30 days"
    " later, its record staying marked «borrado»": GoneFileFlow.erase_after_thirty_days,
    "Irene Vásquez, an expert, opens the bear filmed at EST07": GoneFileFlow.open_the_first_bear,
    "PACHA shows «Oso andino 1» with its other reference photos and the mark «borrado» in place of"
    " the erased photo": GoneFileFlow.shows_the_mark_of_the_erased_photo,
    "PACHA does not fetch the file from the cloud store": GoneFileFlow.fetches_nothing,
    "PACHA does not send the bear to repair and sends the coordinator no repair notice": (
        GoneFileFlow.repairs_nothing
    ),
    "Irene Vásquez compares the chest marks on the other photos and chooses «Oso andino 1»": (
        GoneFileFlow.choose_the_bear
    ),
    "PACHA shows the answer saved": GoneFileFlow.answer_saved,
    "the record of the erased photo and the bear's own views do not change": (
        GoneFileFlow.records_unchanged
    ),
    "in a second case a view of the bear filmed at EST10 is in «Papelera»": GoneFileFlow.bin_a_view,
    "Irene Vásquez opens the bear filmed at EST10": GoneFileFlow.open_the_second_bear,
    "PACHA shows a mark in place of the view, never the file": (
        GoneFileFlow.shows_the_mark_of_the_view
    ),
    "PACHA sets the bear aside in repair and tells Valeria Montes, a coordinator": (
        GoneFileFlow.set_aside_and_told
    ),
    "Valeria Montes chooses, while the batch of Irene Vásquez is open, to have the bear answered"
    " from its remaining views, marked incomplete": GoneFileFlow.answer_from_the_rest,
    "the bear comes back at the end of the batch with the work of Irene Vásquez": (
        GoneFileFlow.comes_back_with_her_work
    ),
}
