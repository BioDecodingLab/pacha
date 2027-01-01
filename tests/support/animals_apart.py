"""People who box the same animals apart, each on a computer of her own (UC-02 V17, UC-10).

Before an exchange nobody sees another person's track, so the people each start a track of their
own for every animal. The scene gives each person a computer that lacks the others' work, and lets
the record files of all of them reach every computer, each computer in another order.
"""

import contextlib
import dataclasses
import datetime as dt
import json
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.annotation.defaults import DEFAULT_RULE, FieldRole
from pacha.annotation.ports import ExchangesOfRecords
from pacha.annotation.sequence_fields import field_identifier, insert_field_row
from pacha.shared_kernel.dtos import Answer, Box, BoxDeletion, BoxPlacement, FrameRef
from pacha.shared_kernel.enumerations import AnswerKind, DeletionReach, Role
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    MediaId,
    ModelId,
    OrganisationId,
    PersonId,
    RuleVersionNumber,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record, make_record, new_record_id
from tests.support.annotation import KEY, PartitionWorld
from tests.support.annotation_records import another_computer
from tests.support.answers import answer_on, flagged, given_value
from tests.support.bus import arrival
from tests.support.clock import START
from tests.support.consensus import FoundedBatch, Voter, draw_nothing
from tests.support.rule_versions import FIRST, record_of

DETECTOR: Final = ModelId(uuid.UUID(int=77))
"""The model whose boxes the scene seeds."""
APART: Final = 0.1
"""The share of the first box of S, which matches no other."""
CLOSE: Final = 0.9
"""The share of the later box of S, which matches the whole box of J."""
_SEEDED: Final = "2030-01-01T00:00:00.000000+00:00"


def box_of(share: float) -> Box:
    """Give a box that shares this part of its area with the whole box, ``box_of(1.0)``.

    Args:
        share: The overlap with the whole box, from 0 to 1.

    Returns:
        A box with the left, the top and the width of the whole one.
    """
    return Box(bbox_x=0.2, bbox_y=0.3, bbox_width=0.4, bbox_height=0.4 * share)


@dataclass
class AnimalsApart:
    """A batch that several people annotate, each on her own computer.

    Attributes:
        batch: The batch on the first computer.
        computers: One computer for each person, in the same order.
        voters: The people and their assignments.
        sequences: The sequences that they annotate, two photos each.
        sent: How many acts of each computer already left for the others.
        minute: The minute of the last file's stamp.
        media: The two photos of each sequence.
    """

    batch: FoundedBatch
    computers: tuple[PartitionWorld, ...]
    voters: tuple[Voter, ...]
    sequences: tuple[SequenceId, ...]
    sent: list[int]
    minute: int
    media: dict[SequenceId, tuple[MediaId, MediaId]] = dataclasses.field(default_factory=dict)

    @classmethod
    @contextlib.contextmanager
    def open(
        cls,
        folder: Path,
        *,
        people: int = 2,
        sequences: int = 1,
        further: tuple[FieldRole, ...] = (),
        exchanges: ExchangesOfRecords | None = None,
    ) -> Iterator[Self]:
        """Found the organisation, let each person take the batch, and open the computers.

        Args:
            folder: A folder of the test's own, which holds one folder for each computer.
            people: How many people annotate the batch.
            sequences: How many sequences they annotate.
            further: The roles of the fields that the batch asks beside the observation type and
                the behaviour.
            exchanges: Tells the first computer which exchange brought a record, or None to note
                no changed field.

        Yields:
            The scene; no person has boxed or answered yet.
        """
        with contextlib.ExitStack() as opened:
            first = opened.enter_context(PartitionWorld.open(folder / "0", exchanges=exchanges))
            # The batch's own support gives its first sequence a track, so the scene leaves that
            # sequence alone.
            batch = FoundedBatch.found(first, sequences=sequences + 1, further=further)
            annotated = batch.offer.sequences[1:]
            media = {
                sequence: (MediaId(uuid.uuid4()), MediaId(uuid.uuid4())) for sequence in annotated
            }
            first.media.orders.update(media)
            voters = tuple(batch.take() for _ in range(people))
            batch.arrive_waiting()
            others = [
                opened.enter_context(another_computer(folder / str(number), first))
                for number in range(1, people)
            ]
            for computer in others:
                computer.media.orders = first.media.orders
            # The random check draws a sequence by its identifier, which differs in every run, and a
            # drawn field waits for an expert (D-1085). A scene of a match draws none.
            for computer in (first, *others):
                draw_nothing(computer)
            sent = [len(first.outbox.appended), *(0 for _ in others)]
            yield cls(batch, (first, *others), voters, annotated, sent, first.minutes, media)

    def box(  # A box has a person, a size and a place, and most tests give one.
        self,
        who: int,
        share: float = 1.0,
        *,
        sequence: int = 0,
        track: TrackId | None = None,
        photo: int = 0,
    ) -> TrackId:
        """Let a person place her box on the photo of a sequence.

        Args:
            who: The place of the person.
            share: How much of the whole box hers shares.
            sequence: The place of the sequence.
            track: The track that her screen shows, or None to start an animal.
            photo: The place of the photo in the sequence.

        Returns:
            The track that the box's record names.
        """
        where = self.sequences[sequence]
        frame = FrameRef(medium=self.media[where][photo], instant=None)
        self.computers[who].service.place_box(
            self.voters[who].person,
            where,
            BoxPlacement(track=track, frame=frame, box=box_of(share)),
        )
        ((named, *_),) = [
            [record.body["track"] for record in self._last_act(who) if record.type == "BoundingBox"]
        ]
        return TrackId(uuid.UUID(str(named)))

    def answer(
        self,
        who: int,
        track: TrackId,
        behaviour: str,
        *,
        sequence: int = 0,
        doubt: str | None = None,
    ) -> None:
        """Let a person say that the animal of a track does something.

        Args:
            who: The place of the person.
            track: The track that her screen shows.
            behaviour: The Spanish name of the behaviour she chooses.
            sequence: The place of the sequence.
            doubt: The words with which she flags the observation type, or None when she is sure
                that the track shows an animal.
        """
        voter, where, batch = self.voters[who], self.sequences[sequence], self.batch
        given = (
            given_value(batch.kinds[0], str(batch.kinds[1]["Animal"]))
            if doubt is None
            else flagged(batch.kinds[0], doubt),
            given_value(batch.behaviours[0], str(batch.behaviours[1][behaviour])),
        )
        self.computers[who].service.record_sequence_answers(
            voter.person, voter.assignment, where, answer_on(where, track, *given)
        )

    def delete_animal(self, who: int, track: TrackId) -> None:
        """Let a person delete every box of hers on an animal of the first sequence.

        Args:
            who: The place of the person.
            track: The track that her screen shows.
        """
        deletion = BoxDeletion(
            reach=DeletionReach.WHOLE_ANIMAL, track=track, from_frame=None, stretch=None
        )
        self.computers[who].service.delete_boxes(
            self.voters[who].person, self.sequences[0], deletion
        )

    def exchange(self, *, in_order: bool = False) -> None:
        """Let each act that has not left yet reach every computer as one file with its stamp.

        Each computer receives the files in another order, so a file that comes late makes it
        replay the later ones (D-597, D-1091).

        Args:
            in_order: Whether every computer receives the files in the order of their stamps. A
                scene with ``detect`` needs it, since no record brings the detector's rows back
                after a replay.
        """
        acts: list[list[Record]] = []
        for place, computer in enumerate(self.computers):
            written = computer.outbox.appended
            acts.extend(list(act) for act in written[self.sent[place] :])
            self.sent[place] = len(written)
        files = list(enumerate(acts, start=self.minute + 1))
        self.minute += len(files)
        for place, computer in enumerate(self.computers):
            first = 0 if in_order else place
            for minute, act in files[first:] + files[:first]:
                computer.history.land(*(arrival(record, minute) for record in act))
                computer.bus.catch_up()
            computer.minutes = self.minute

    def withhold(self, who: int, count: int = 1) -> list[list[Record]]:
        """Take the last acts of a person out of the next exchange.

        Args:
            who: The place of the person.
            count: How many acts to take.

        Returns:
            The records of each act, oldest act first.
        """
        acts = [list(act) for act in self.computers[who].outbox.appended[-count:]]
        self.sent[who] += count
        return acts

    def land_act_of(self, who: int) -> None:
        """Let every computer receive the last act of a person as one file, before the others."""
        (act,) = self.withhold(who)
        self.land(act)

    def land(self, act: list[Record]) -> None:
        """Let every computer receive some records as one file.

        Args:
            act: The records.
        """
        self.minute += 1
        for computer in self.computers:
            computer.history.land(*(arrival(record, self.minute) for record in act))
            computer.bus.catch_up()

    def pass_a_minute(self) -> None:
        """Move the clock of every computer, so that the next act is later than the ones before."""
        for computer in self.computers:
            computer.clock.advance(dt.timedelta(minutes=1))

    def land_everywhere(self, record: Record) -> None:
        """Let one record that no person of the scene wrote reach every computer.

        Args:
            record: The record, such as a coordinator's version of the consensus rule.
        """
        self.minute += 1
        for computer in self.computers:
            computer.history.land(arrival(record, self.minute))
            computer.bus.catch_up()
            computer.minutes = self.minute

    def animals(self, computer: int = 0, sequence: int = 0) -> list[TrackId]:
        """Read the tracks of a sequence that a computer counts as animals, by identifier.

        Args:
            computer: The place of the computer.
            sequence: The place of the sequence.

        Returns:
            The tracks that no removal and no match left out.
        """
        rows = self.computers[computer].rows(
            "SELECT id FROM track WHERE sequence = ?"
            " AND id NOT IN (SELECT removed FROM removal_record) ORDER BY id",
            str(self.sequences[sequence]),
        )
        return [TrackId(uuid.UUID(str(track))) for (track,) in rows]

    def states(self, computer: int = 0, sequence: int = 0) -> list[str]:
        """Read the state of each field that a computer shows on the animals of a sequence.

        Args:
            computer: The place of the computer.
            sequence: The place of the sequence.

        Returns:
            The states, the fields in the order of their animals and identifiers.
        """
        shown = json.dumps([str(track) for track in self.animals(computer, sequence)])
        rows = self.computers[computer].rows(
            "SELECT state FROM field_of_a_sequence"
            " WHERE track IN (SELECT value FROM json_each(?)) ORDER BY track, id",
            shown,
        )
        return [str(state) for (state,) in rows]

    def field(self, track: TrackId, *, behaviour: bool = False) -> FieldOfASequenceId:
        """Name a field of an animal of the first sequence.

        Args:
            track: The animal's track.
            behaviour: Whether to name its behaviour in place of its observation type.

        Returns:
            The field, which has a row once a record or a match made it.
        """
        asked = self.batch.behaviours if behaviour else self.batch.kinds
        return field_identifier(self.sequences[0], asked[0], track)

    def records(self) -> list[Record]:
        """Give every record that arrived, in arrival order."""
        history = self.computers[0].history.arrivals
        return [history[key].record for key in sorted(history)]

    def detect(self, share: float, score: float) -> TrackId:
        """Seed on every computer an animal that the detector boxed on the first sequence.

        Args:
            share: How much of the whole box the detector's box shares.
            score: The detector's confidence in the box.

        Returns:
            The detector's track.
        """
        track, proposal, version, run = (str(uuid.uuid4()) for _ in range(4))
        where, box = self.sequences[0], box_of(share)
        rectangle = json.dumps([box.bbox_x, box.bbox_y, box.bbox_width, box.bbox_height])
        for computer in self.computers:
            with computer.by_hand() as rows:
                rows.execute(
                    "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                    " VALUES (?, 1, 'animal', 'detected', ?, NULL)",
                    (track, str(where)),
                )
                insert_field_row(
                    computer.own.connection,
                    field_identifier(where, self.batch.kinds[0], TrackId(uuid.UUID(track))),
                    (where, self.batch.kinds[0], TrackId(uuid.UUID(track))),
                    "[]",
                )
                rows.execute(
                    "INSERT INTO observation (id, classification_method, classification_timestamp,"
                    " arrived_at, sequence, field_of_a_sequence)"
                    " VALUES (?, 'machine', ?, ?, ?, '')",
                    (proposal, _SEEDED, _SEEDED, str(where)),
                )
                rows.execute(
                    "INSERT INTO proposal (id, proposed_by, inference_run) VALUES (?, ?, ?)",
                    (proposal, str(DETECTOR), run),
                )
                rows.execute(
                    "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
                    " track) VALUES (?, ?, 'detected', ?, NULL, ?, ?, ?)",
                    (version, rectangle, score, str(self.media[where][0]), proposal, track),
                )
        return TrackId(uuid.UUID(track))

    def _last_act(self, who: int) -> list[Record]:
        return list(self.computers[who].outbox.appended[-1])


def digests_of(scene: AnimalsApart) -> set[str]:
    """Give the digest of each computer's file, one when they all derived the same rows."""
    return {database_digest(each.own.connection) for each in scene.computers}


def overlap_version(scene: AnimalsApart, overlap: float) -> Record:
    """Make a version of the rule whose boxes match from another overlap on.

    Args:
        scene: The scene. The version follows the last one that its first computer holds.
        overlap: The least overlap of two boxes of one animal.

    Returns:
        The version's record, which reached no computer yet.
    """
    ((organisation, last),) = scene.computers[0].rows(
        "SELECT organisation, MAX(number) FROM consensus_rule GROUP BY organisation"
    )
    version = dataclasses.replace(
        FIRST,
        id=new_record_id(START),
        number=RuleVersionNumber(int(str(last)) + 1),
        organisation=OrganisationId(uuid.UUID(str(organisation))),
        values=dataclasses.replace(DEFAULT_RULE, box_match_overlap=overlap),
    )
    return record_of(version)


def sign_overlap(scene: AnimalsApart, overlap: float) -> None:
    """Land a version of the rule whose boxes match from another overlap on."""
    scene.land_everywhere(overlap_version(scene, overlap))


def draw_apart(scene: AnimalsApart) -> tuple[TrackId, TrackId]:
    """Let two people draw S and J, which do not match yet, on every computer.

    Args:
        scene: The scene.

    Returns:
        The track S of the first person, then the track J of the second.
    """
    stays, joined = scene.box(0, APART), scene.box(1)
    scene.exchange()
    return stays, joined


def redraw_to_match(scene: AnimalsApart, stays: TrackId) -> None:
    """Redraw the box of S close to that of J, so that J joins S on every computer.

    Args:
        scene: The scene.
        stays: The track S.
    """
    scene.pass_a_minute()
    scene.box(0, CLOSE, track=stays)
    scene.exchange()
    assert scene.animals() == [stays]


def new_person(scene: AnimalsApart, role: Role) -> PersonId:
    """Give the organisation a person who holds one role.

    Args:
        scene: The scene.
        role: Her role.

    Returns:
        The person.
    """
    return scene.computers[0].people.give(PersonId(uuid.uuid4()), role)


def value_of(scene: AnimalsApart, name: str) -> Answer:
    """Give an expert's answer that chooses a behaviour or an observation type.

    Args:
        scene: The scene.
        name: The value's Spanish name.

    Returns:
        The answer, with no box.
    """
    return Answer(
        kind=AnswerKind.VALUE,
        value=str({**scene.batch.behaviours[1], **scene.batch.kinds[1]}[name]),
        rank=None,
        count=None,
        comment=None,
        tracks=(),
    )


def land_escalation(
    scene: AnimalsApart,
    *fields: FieldOfASequenceId,
    holder: PersonId | None = None,
    sender: PersonId | None = None,
) -> tuple[PersonId, AssignmentId]:
    """Land an expert's escalation of some fields, which every computer receives.

    Args:
        scene: The scene, whose batch no expert reviews.
        fields: The fields, as ``escalation_of`` takes them.
        holder: The specialist who receives the fields, a new one when None.
        sender: The expert who hands them on, a new one when None.

    Returns:
        The specialist and her assignment.
    """
    escalation = escalation_of(scene, *fields, holder=holder, sender=sender)
    scene.land_everywhere(escalation)
    specialist = PersonId(uuid.UUID(str(escalation.body["holder"])))
    return specialist, AssignmentId(escalation.identifier)


def escalation_of(
    scene: AnimalsApart,
    *fields: FieldOfASequenceId,
    holder: PersonId | None = None,
    sender: PersonId | None = None,
) -> Record:
    """Write an expert's escalation of some fields, which reached no computer yet.

    Args:
        scene: The scene, whose batch no expert reviews.
        fields: The fields that the expert's screen showed. One is of a joined track when her
            computer lacked the file that matched the tracks.
        holder: The specialist who receives the fields, a new one when None.
        sender: The expert who hands them on, a new one when None.

    Returns:
        The escalation's record, whose identifier names the specialist's assignment.
    """
    world = scene.computers[0]
    sender = sender or world.people.give(PersonId(uuid.uuid4()), Role.EXPERT)
    specialist = holder or world.people.give(PersonId(uuid.uuid4()), Role.EXPERT)
    return make_record(
        world.clock,
        record_type="Escalation",
        version=1,
        author=sender,
        key=KEY,
        body={
            "holder": str(specialist),
            "assigned_by": str(sender),
            "issued_at": str(to_column(world.clock.now())),
            "escalated_fields": [str(field) for field in fields],
        },
    )
