"""The contract bindings of the box commands of UC-02 and of close_guide.

The world is the boxed scene of tests/support/boxes.py. Each exception clause breaks one
condition of the contract and leaves the others true, and each postcondition is read from the
rows that the subscriber derived from the act's records, as the author's computer shows them
(tests/contracts/operations/contract.py).
"""

import datetime as dt
import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

from pacha.shared_kernel.dtos import BoxDeletion, BoxPlacement, FrameRef
from pacha.shared_kernel.enumerations import DeletionReach
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import TrackId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.boxes import BOX, BoxScene

_NEW_ANIMAL = frozenset({f"Q{n}" for n in range(1, 14)})
# Each operation numbers its own clauses, so each maps its numbers to the answer's checks:
# place_box and give_stretch open the answer at Q9 to Q13, and join_tracks at Q1 to Q5.
_NEW_ANIMAL_ANSWER = {
    "Q9": "made",
    "Q10": "author",
    "Q11": "field",
    "Q12": "assignment",
    "Q13": "timestamp",
}
_JOINED_ANSWER = {
    "Q1": "made",
    "Q2": "author",
    "Q3": "field",
    "Q4": "assignment",
    "Q5": "timestamp",
}
_REACH = {
    "Q1": DeletionReach.ONE_FRAME,
    "Q2": DeletionReach.FROM_FRAME_ON,
    "Q3": DeletionReach.STRETCH,
}
_CLIP_INSTANT = dt.timedelta(seconds=7, milliseconds=500)


@dataclass
class BoxBinding:
    """Arranges and reads the clauses of one box command, or of close_guide.

    Attributes:
        scene: The boxed scene.
        operation: The operation that the binding serves.
        tracks: The tracks of the sequence before the call.
        other: The second track of join_tracks, which the detector found.
    """

    scene: BoxScene
    operation: str
    tracks: frozenset[str] = frozenset()
    other: TrackId | None = field(default=None)

    @classmethod
    def opener(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the open_world of one operation's binding."""

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                yield cls(BoxScene.boxed(world), operation)

        return open_world

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the clause: an exception breaks one condition, a guard picks the arguments.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        answers = self.scene.answers
        if clause.identifier == "X1":
            self._close_assignment()
        if clause.identifier == "X2":
            self._free_sequence()
        if self.operation == "close_guide":
            return Call(self.world.service, {"annotator": answers.holder})
        arguments: dict[str, object] = {"annotator": answers.holder, "sequence": answers.sequence}
        arguments.update(self._arguments(clause.identifier))
        self.tracks = frozenset(str(row[0]) for row in self.world.rows("SELECT id FROM track"))
        return Call(self.world.service, arguments)

    def _arguments(self, identifier: str) -> dict[str, object]:
        scene = self.scene
        track = scene.answers.track
        if self.operation == "place_box":
            # Every clause starts a new animal, whose one box the reads find; the box on a track
            # that she already boxed is the unit tests' case (fragment F3, lane 2).
            instant = _CLIP_INSTANT if identifier == "Q19" else None
            frame = FrameRef(medium=scene.media[0], instant=instant)
            return {"placement": BoxPlacement(track=None, frame=frame, box=BOX)}
        if self.operation == "delete_boxes":
            reach = _REACH.get(identifier, DeletionReach.WHOLE_ANIMAL)
            if identifier == "Q6":
                self._give_span()
            return {
                "deletion": BoxDeletion(
                    reach=reach,
                    track=track,
                    from_frame=FrameRef(medium=scene.media[1], instant=None),
                    stretch=scene.stretch(0, 1),
                )
            }
        if self.operation == "fill_stretch":
            return {"stretch": scene.stretch(0, 2)}
        if self.operation == "give_stretch":
            return {"stretch": scene.stretch(1, 2), "receiving_track": None}
        self.other = scene.detected_track()
        return {"first_track": self.other, "second_track": track}

    def _close_assignment(self) -> None:
        # A closing task writes the state; until it exists the test writes it (UC-05).
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET state = 'Handed back' WHERE id = ?",
                (str(self.scene.answers.assignment),),
            )

    def _free_sequence(self) -> None:
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE batch_membership SET freed_because = 'freed by a coordinator'"
                " WHERE sequence = ?",
                (str(self.scene.answers.sequence),),
            )

    def _give_span(self) -> None:
        # No record of this task writes a span, so the test seeds one on her answer (UC-02 V13).
        answer = self.scene.type_answers_on(self.scene.answers.track)[0]
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO behaviour_span (id, span, observation, value) VALUES (?, '[]', ?, ?)",
                (str(uuid.uuid4()), answer, str(self.scene.answers.values[1])),
            )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        answers = self.scene.answers
        found = precondition.identifier
        if found == "P1":
            return answers.holder in self.world.people.readings
        if found == "P2":
            return answers.sequence in self.world.reads.facts
        if found == "P3":
            rows = self.world.rows(
                "SELECT holder FROM assignment WHERE id = ?", str(answers.assignment)
            )
            return rows == [(str(answers.holder),)]
        named = [
            value
            for key, value in call.arguments.items()
            if key in {"first_track", "second_track", "receiving_track"} and value is not None
        ]
        return all(str(track) in self.tracks for track in named) and self._names_its_frames(call)

    def _names_its_frames(self, call: Call) -> bool:
        media = {str(medium) for medium in self.scene.media}
        placement = call.arguments.get("placement")
        if isinstance(placement, BoxPlacement):
            return str(placement.frame.medium) in media and (
                placement.track is None or str(placement.track) in self.tracks
            )
        deletion = call.arguments.get("deletion")
        if isinstance(deletion, BoxDeletion):
            return deletion.from_frame is not None and deletion.stretch is not None
        return True

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows after the call.

        Args:
            clause: The postcondition to read.
            call: The call that was made.
            result: What the call returned, always None.

        Returns:
            True when the rows show it.
        """
        assert result is None
        if self.operation == "close_guide":
            return call.arguments["annotator"] in self.world.work.guides_closed
        reader = {
            "place_box": self._placed,
            "delete_boxes": self._deleted,
            "fill_stretch": self._filled,
            "give_stretch": self._given,
            "join_tracks": self._joined,
        }[self.operation]
        return reader(clause.identifier, call)

    def _new_track(self) -> tuple[str, int, str, str]:
        rows = self.world.rows("SELECT id, number, origin, sequence FROM track")
        new = [row for row in rows if str(row[0]) not in self.tracks]
        assert len(new) == 1, new
        identifier, number, origin, sequence = new[0]
        return str(identifier), int(str(number)), str(origin), str(sequence)

    def _new_answer(self, track: str) -> tuple[object, ...]:
        rows = self.world.rows(
            "SELECT a.classified_by, f.track, a.assignment, o.classification_timestamp, f.field,"
            " f.sequence, a.id FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.track = ?",
            track,
        )
        assert len(rows) == 1, rows
        return rows[0]

    def _answer_holds(self, check: str, track: str) -> bool:
        answers = self.scene.answers
        classified_by, on_track, assignment, made_at, type_field, _, _ = self._new_answer(track)
        checks = {
            "made": True,
            "author": classified_by == str(answers.holder),
            "field": on_track == track and type_field == str(self.scene.type_field),
            "assignment": assignment == str(answers.assignment),
            "timestamp": made_at == str(to_column(self.world.clock.now())),
        }
        return checks[check]

    def _new_field_holds(self, identifier: str, track: str) -> bool:
        _, on_track, _, _, type_field, sequence, _ = self._new_answer(track)
        checks = {
            "Q1": True,
            "Q2": sequence == str(self.scene.answers.sequence),
            "Q5": True,
            "Q6": sequence == str(self.scene.answers.sequence),
            "Q7": type_field == str(self.scene.type_field),
            "Q8": on_track == track,
        }
        return checks[identifier]

    def _new_animal_holds(self, identifier: str) -> bool:
        track, number, origin, _ = self._new_track()
        if identifier == "Q3":
            return number == len(self.tracks) + 1
        if identifier == "Q4":
            return origin == "drawn"
        if identifier in _NEW_ANIMAL_ANSWER:
            return self._answer_holds(_NEW_ANIMAL_ANSWER[identifier], track)
        return self._new_field_holds(identifier, track)

    def _placed(self, identifier: str, call: Call) -> bool:
        if identifier in _NEW_ANIMAL:
            return self._new_animal_holds(identifier)
        placement = call.arguments["placement"]
        assert isinstance(placement, BoxPlacement)
        track = self._new_track()[0]
        rows = self.world.rows(
            "SELECT b.box, b.kind, b.instant, b.medium, b.observation, a.classified_by"
            " FROM bounding_box b JOIN answer a ON a.id = b.observation WHERE b.track = ?",
            track,
        )
        if len(rows) != 1:
            return False
        box, kind, instant, medium, observation, author = rows[0]
        checks = {
            "Q14": True,
            "Q15": author == str(self.scene.answers.holder)
            and [str(observation)] == self.scene.type_answers_on(_track(track)),
            "Q16": medium == str(placement.frame.medium),
            "Q17": box == "[0.2, 0.3, 0.25, 0.2]",
            "Q18": kind == "placed",
            "Q19": instant == _CLIP_INSTANT // dt.timedelta(microseconds=1),
        }
        return checks[identifier]

    def _deleted(self, identifier: str, call: Call) -> bool:
        del call
        track = self.scene.answers.track
        left = [medium for medium, _ in self.scene.boxes_of(track)]
        media = [str(medium) for medium in self.scene.media]
        expected = {
            "Q1": sorted((media[0], media[2])),
            "Q2": [media[0]],
            "Q3": [media[2]],
        }
        if identifier in expected:
            return left == expected[identifier]
        if identifier == "Q5":
            return not self.scene.type_answers_on(track)
        if identifier == "Q6":
            return not self.world.rows(
                "SELECT 1 FROM behaviour_span WHERE id NOT IN (SELECT removed FROM removal_record)"
            )
        return not left

    def _filled(self, identifier: str, call: Call) -> bool:
        del identifier, call
        left = [medium for medium, _ in self.scene.boxes_of(self.scene.answers.track)]
        return left == sorted((str(self.scene.media[0]), str(self.scene.media[2])))

    def _given(self, identifier: str, call: Call) -> bool:
        del call
        if identifier != "Q14":
            return self._new_animal_holds(identifier)
        track = _track(self._new_track()[0])
        moved = self.scene.boxes_of(track)
        media = sorted(str(medium) for medium in self.scene.media[1:])
        answers = {answer for _, answer in moved}
        return [m for m, _ in moved] == media and [*answers] == self.scene.type_answers_on(track)

    def _joined(self, identifier: str, call: Call) -> bool:
        del call
        assert self.other is not None
        first = str(self.other)
        if identifier in _JOINED_ANSWER:
            return self._answer_holds(_JOINED_ANSWER[identifier], first)
        moved = self.scene.boxes_of(self.other)
        answer = self.scene.type_answers_on(self.other)
        left = self.scene.boxes_of(self.scene.answers.track)
        joined = len(moved) == len(self.scene.media) and {a for _, a in moved} == set(answer)
        return joined and not left

    def snapshot(self) -> bytes:
        """Digest the module's file, the records that the outbox received and the guide marks."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        digest.update(str(sorted(map(str, self.world.work.guides_closed))).encode())
        return digest.digest()


def _track(text: str) -> TrackId:
    """Read a track's identifier from its column."""
    return TrackId(uuid.UUID(text))
