"""The steps of UC-16 E4, where an expert reviews with no connection to the cloud store.

Her review batch of six doubtful fields has the photos of two on her computer, and a second batch
of hers has all its photos there. Annotation serves the fields and keeps her answers, and a second
computer of Synchronisation and membership holds her outbox and counts her time offline. Media
counts the fields that wait, reading the assignments through Annotation's own views (D-1057). The
binding copies the other photos to her computer once the store answers, as Media's exchange would.
"""

import dataclasses
import datetime as dt
import re
import uuid
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Final

from pacha.media.adapters import ADAPTERS
from pacha.media.service import MediaService
from pacha.media.tables import CardMediumRow, MediaRow
from pacha.shared_kernel.dtos import OutboxSummary, SequenceUnderReview
from pacha.shared_kernel.enumerations import ReviewReason
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.views import AssignmentView, BatchView, OwnerFile
from tests.scenario_bindings.annotation.step_tables import TabledSteps
from tests.support.answers import give_facts
from tests.support.exchange_world import PERSON, Computer, World, world_in
from tests.support.media_world import FIRST_PHOTO, MediaWorld, burst

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_16 import ReviewWorld

FLOWS: Final = frozenset({"E4"})
"""The flows whose steps this module performs."""
_HERE: Final = 2
_AWAY: Final = 4
_CARD: Final = "CARD"
_ROW_OF: Final = "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?"


class OfflineSteps(TabledSteps):  # pylint: disable=too-many-instance-attributes  # One stretch offline.
    """Performs the steps of UC-16 E4 over one scenario's world."""

    FLOWS = FLOWS

    def __init__(self, world: "ReviewWorld") -> None:
        """Keep the world.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._sync: World | None = None
        self._computer: Computer | None = None
        self._other: AssignmentId | None = None
        self._media: MediaWorld | None = None
        self._away: list[PurePosixPath] = []
        self._queued: list[RecordId] = []

    @property
    def _sending(self) -> Computer:
        assert self._computer is not None, "the connection dropped on a computer"
        return self._computer

    def _six_fields(self) -> None:
        self._world.take_batch(_HERE + _AWAY)

    def _four_without_photos(self) -> None:
        sequences = self._world.queue_now.scene.offer.sequences
        self._world.world.media.here.update(sequences[:_HERE])
        folder, stack = self._world.folder, self._world.stack
        assert folder is not None
        assert stack is not None, "the world opens with a folder and a stack"
        (folder / "media").mkdir()
        self._media = stack.enter_context(MediaWorld.open(folder / "media"))
        self._media.source.add_card(_CARD, burst(FIRST_PHOTO, []))
        self._media.import_card(_CARD)
        owner = OwnerFile.of(folder, Module.ANNOTATION)
        self._media.ports = dataclasses.replace(
            self._media.ports,
            assignments=ADAPTERS.assignments(AssignmentView(owner), BatchView(owner)),
        )
        self._away = [self._photo_of(sequence) for sequence in sequences[_HERE:]]

    def _photo_of(self, sequence: SequenceId) -> PurePosixPath:
        # Media's rows of one photo of the sequence, copied from a photo of Media's own card, with
        # no file on her computer.
        media = self._media
        assert media is not None, "the laptop's Media is open"
        card, photo = media.card_media()[0], media.media()[0]
        medium = str(uuid.uuid4())
        path = f"away/{medium}.jpg"
        with media.own.transaction():
            row = {**card.__data__, "id": medium, "sequence": str(sequence)}
            # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
            CardMediumRow.insert({**row, "file_name": path, "store_path": path}).execute()
            # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
            MediaRow.insert({**photo.__data__, "id": medium}).execute()
        return PurePosixPath(path)

    def _another_batch(self) -> None:
        world, queue = self._world.world, self._world.queue_now
        offer = queue.scene.scene.review_batch(doubts=_HERE)
        world.service.take_batch(queue.scene.expert, offer.batch)
        self._other = AssignmentId(queue.scene.scene.written()[-1].identifier)
        # The take counts, and the batch is hers to open, once its record arrives.
        world.arrive(*world.outbox.appended[-1])
        give_facts(world, offer.sequences)
        for sequence in offer.sequences:
            ((row,),) = world.rows(_ROW_OF, str(sequence), str(offer.fields[0]))
            queue.queue(FieldOfASequenceId(uuid.UUID(str(row))), ReviewReason.ANSWERS_DISAGREE)
        world.media.here.update(offer.sequences)

    def _drops(self) -> None:
        # One exchange reaches the store before the connection drops, from which the outbox counts
        # her time offline.
        folder, stack = self._world.folder, self._world.stack
        assert folder is not None
        assert stack is not None, "the world opens with a folder and a stack"
        (folder / "sync").mkdir()
        self._sync = stack.enter_context(world_in(folder / "sync"))
        self._computer = self._sync.computer("olga")
        self._computer.synchronise()
        self._sync.store.unreachable = True
        self._sync.advance(1)
        # She goes on with a field whose photos are here, and its answer waits on her computer.
        self._answer_one_here()

    def _next(self, assignment: AssignmentId) -> SequenceUnderReview | None:
        return self._world.world.service.get_next_doubtful_field(
            self._world.queue_now.scene.expert, assignment, local_media_only=True
        )

    def _answer_one_here(self) -> None:
        # One record on her computer stands for each answer, since its exchange sends the records
        # of its own computer alone.
        scene, world = self._world.queue_now.scene, self._world.world
        under = self._next(scene.assignment)
        assert under is not None, "a field with its photos is left"
        world.service.record_answer(scene.expert, under.fields[0].field, scene.value_answer())
        (record,) = self._sending.append(1)
        self._queued.append(record.identifier)

    def _waiting_fields(self) -> int:
        assert self._media is not None, "the laptop's Media is open"
        service = MediaService(self._media.own, self._media.ports)
        return service.count_fields_waiting_for_media(self._world.queue_now.scene.expert)

    def _summary(self) -> OutboxSummary:
        return self._sending.service.get_outbox_summary(PERSON)

    def _gives_a_field_here(self) -> bool:
        under = self._next(self._world.queue_now.scene.assignment)
        return under is not None and under.sequence in self._world.world.media.here

    def _answers_wait(self) -> bool:
        summary = self._summary()
        return summary.answers_waiting == len(self._queued) and summary.offline_for > dt.timedelta(
            0
        )

    def _an_hour(self) -> None:
        assert self._sync is not None, "the connection dropped"
        self._sync.advance(60)

    def _reminds(self) -> bool:
        return self._summary().reminder_due

    def _no_field_left(self) -> None:
        self._answer_one_here()
        assert self._next(self._world.queue_now.scene.assignment) is None, "none is left here"

    def _says_four_wait(self) -> bool:
        return self._waiting_fields() == _AWAY

    def _offers_the_other(self) -> bool:
        holder = self._world.queue_now.scene.expert
        offered = self._world.world.service.list_open_assignments(holder, holder)
        return self._other in {each.assignment for each in offered}

    def _chooses(self) -> None:
        assert self._other is not None, "she holds a second batch"
        assert self._next(self._other) is not None, "its photos are on her computer"

    def _returns(self) -> None:
        assert self._sync is not None, "the connection dropped"
        self._sync.store.unreachable = False
        self._sending.synchronise()
        # Media's exchange brings the photos once the store answers, which its own tests cover.
        assert self._media is not None, "the laptop's Media is open"
        self._media.store.copies.update(dict.fromkeys(self._away, b"an invented photo"))
        self._world.world.media.here.update(self._world.queue_now.scene.offer.sequences)

    def _go_in_one_send(self) -> bool:
        arrived = {arrival.record.identifier for arrival in self._sending.arrived()}
        return arrived >= set(self._queued) != set() and not self._sending.waiting()

    def _photos_arrive(self) -> bool:
        return self._waiting_fields() == 0 and self._gives_a_field_here()

    # The tables stand after the methods that they name.
    _GIVEN = (
        (re.compile(r"Olga, an expert, works at a field station"), _six_fields),
        (
            re.compile(
                r"the photos of 4 doubtful fields of her review batch have not reached her computer"
            ),
            _four_without_photos,
        ),
        (
            re.compile(
                r"the photos of review batch CAM13-0812-c4d1, which Olga also holds, are on her"
                r" laptop"
            ),
            _another_batch,
        ),
    )
    _WHEN = (
        (re.compile(r"the connection drops"), _drops),
        (re.compile(r"Olga has been offline for an hour"), _an_hour),
        (re.compile(r"no field with its photos is left for Olga"), _no_field_left),
        (re.compile(r"Olga chooses CAM13-0812-c4d1"), _chooses),
        (re.compile(r"the connection returns"), _returns),
    )
    _THEN = (
        (
            re.compile(
                r"PACHA gives Olga the next field whose photos are on her computer, naming no files"
            ),
            _gives_a_field_here,
        ),
        (
            re.compile(
                r"Olga's answers wait «por enviar», and the top bar shows how long she has been"
                r" offline"
            ),
            _answers_wait,
        ),
        (
            re.compile(
                r"a line under the photos reminds her once that her answers count only when they"
                r" arrive"
            ),
            _reminds,
        ),
        (
            re.compile(
                r"the line reminds her that a change to her review batch meanwhile can leave them"
                r" uncounted"
            ),
            _reminds,
        ),
        (re.compile(r"PACHA says that 4 fields wait for their photos"), _says_four_wait),
        (
            re.compile(r"PACHA offers to continue in review batch CAM13-0812-c4d1"),
            _offers_the_other,
        ),
        (re.compile(r"Olga's answers go out in one send"), _go_in_one_send),
        (re.compile(r"the photos of the 4 fields arrive"), _photos_arrive),
    )
