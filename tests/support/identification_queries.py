"""The world of the queries that an expert asks while she identifies an animal (UC-48).

The scene is the expert's review batch of tests/support/identification.py, whose first animal has
its species Final on a species identified individually. Other people's answers arrive as the rows
that their records give, and the consensus rule judges the field again after each one, so the
points that a query shows are the ones that the rule gives (tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Related bindings share the shape that the contracts call.

import datetime as dt
import uuid
from collections.abc import Callable, Iterable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final, Self

from pacha.annotation.consensus.field_states import FieldStates
from pacha.shared_kernel.dtos import (
    AnimalToIdentify,
    FieldStanding,
    IndividualCandidate,
    IndividualOutcome,
    IndividualStatus,
    ViewFlank,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    FieldState,
    Flank,
    IndividualState,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    IndividualId,
    MediaId,
    ObservationId,
    PersonId,
    SequenceId,
    TrackId,
)
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import give_facts
from tests.support.bus import stamp_at
from tests.support.identification import IdentificationScene, left_and_right, marked_in_turn
from tests.support.identification_contract import IdentificationBinding
from tests.support.review_answers import ReviewScene

FIRST_CODE: Final = "Bear 1"
"""The code of the invented individual that the annotator and the expert name."""

SECOND_CODE: Final = "Bear 2"
"""The code of the invented individual that nobody names."""

COMMENT: Final = "a pale band on the chest"
"""The comment of the annotator's answer."""


@dataclass
class IdentifyingScene:
    """The expert's batch with a catalogue of two bears, and a way to cast other people's votes.

    Attributes:
        scene: The expert's review batch and the catalogue.
        minute: The minutes after the start at which the last vote arrived.
        landed: How many acts of the outbox arrived already.
    """

    scene: IdentificationScene
    minute: int = 0
    landed: int = 0

    @classmethod
    def take(cls, world: PartitionWorld, review: ReviewScene | None = None) -> Self:
        """Found the organisation, take the review batch and queue the animal's individual field.

        Args:
            world: A fresh world.
            review: A review batch that the caller took; a batch of one doubtful field when None.

        Returns:
            The scene, whose first animal has a box on both photos of its sequence.
        """
        world.arrive(founding_record(world.clock))
        made = cls(IdentificationScene.take(world, review))
        made.wait_in_queue()
        give_facts(world, [made.scene.sequence])
        made.scene.film(made.scene.views)
        return made

    def person(self, name: str, role: Role) -> PersonId:
        """Make an active person whom the screen calls by a name.

        Args:
            name: Her display name.
            role: The role she holds.

        Returns:
            Her identifier.
        """
        found = self.scene.world.people.give(PersonId(uuid.uuid4()), role)
        self.scene.world.people.names[found] = name
        return found

    def vote(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One answer has these parts.
        self,
        person: PersonId,
        individual: IndividualId | None,
        *,
        role: Role,
        comment: str | None = None,
        views: Iterable[MediaId] = (),
        flanks: Iterable[ViewFlank] = (),
        discarded: bool = False,
        flagged: bool = False,
        row: FieldOfASequenceId | None = None,
    ) -> ObservationId:
        """Seed an answer on an animal's individual field, which arrives after the last.

        The rule judges the field again, as the subscriber does when the record arrives.

        Args:
            person: Who answered.
            individual: The individual she named, or None for «not identifiable».
            role: The role that her assignment gave her answer.
            comment: Her comment, or None.
            views: The views that she picked.
            flanks: The flank that she marked on each view.
            discarded: Whether a coordinator discarded the answer.
            flagged: Whether she flagged her answer as doubtful.
            row: The field's row; the first animal's when None.

        Returns:
            The answer's identifier.
        """
        world, field = self.scene.world, row or self.scene.review.field
        self.minute += 1
        # Each later answer takes a lower identifier, so that an order by identifier reverses the
        # order that the writing time gives.
        answer = ObservationId(uuid.UUID(int=(1 << 100) - self.minute))
        ((sequence,),) = world.rows(
            "SELECT sequence FROM field_of_a_sequence WHERE id = ?", str(field)
        )
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO observation (id, classification_method, classification_timestamp,"
                " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
                " VALUES (?, 'human', ?, ?, NULL, ?, ?, ?)",
                (
                    str(answer),
                    stamp_at(self.minute).isoformat(),
                    to_column(stamp_at(self.minute)),
                    str(sequence),
                    str(field),
                    None if individual is None else str(individual),
                ),
            )
            connection.execute(
                "INSERT INTO answer (id, answer_kind, flagged, comment, time_taken, time_estimated,"
                " author_role, not_counted_reason, counted_later_at, counted, accepted_proposal,"
                " reply_opened_at, locked, not_blind, blanked, state, classified_by, picked_views,"
                " assignment, accepted_from) VALUES (?, ?, ?, ?, NULL, 0, ?, NULL, NULL, ?, 0,"
                " NULL, 0, 0, 0, 'Current', ?, ?, NULL, '[]')",
                (
                    str(answer),
                    (AnswerKind.UNKNOWN if individual is None else AnswerKind.VALUE).value,
                    int(flagged),
                    comment,
                    role.value,
                    int(not discarded),
                    str(person),
                    to_column(frozenset(views)),
                ),
            )
            connection.executemany(
                "INSERT INTO answer_view_flank (answer, medium, flank) VALUES (?, ?, ?)",
                [(str(answer), str(mark.medium), mark.flank.value) for mark in flanks],
            )
            if discarded:
                connection.execute(
                    "INSERT INTO discard_discarded_answers (discard, answer) VALUES (?, ?)",
                    (str(uuid.uuid4()), str(answer)),
                )
            FieldStates(connection, world.experts).derive(field)
        return answer

    def answer_as_expert(self, individual: IndividualId) -> None:
        """Let the expert answer through the service, and land her record as it arrives."""
        self.scene.answer(individual)
        self.scene.world.arrive(*self.scene.world.outbox.appended[-1])

    def land(self) -> None:
        """Land every act that the service wrote and that has not arrived, in the order written.

        A record that arrives alone replays the arrived history, so an act that rests on an
        earlier one, such as the deletion of a bear that a catalogue act created, lands with it.
        """
        world = self.scene.world
        for act in world.outbox.appended[self.landed :]:
            world.arrive(*act)
        self.landed = len(world.outbox.appended)

    def wait_in_queue(self, row: FieldOfASequenceId | None = None) -> None:
        """Let an animal's individual field wait for an expert in the review queue.

        Args:
            row: The field's row; the first animal's when None.
        """
        with self.scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting, raised_by,"
                " field_of_a_sequence) VALUES (?, ?, ?, 1, NULL, ?)",
                (
                    str(uuid.uuid4()),
                    ReviewReason.INDIVIDUAL_TO_CONFIRM.value,
                    stamp_at(0).isoformat(timespec="microseconds"),
                    str(row or self.scene.review.field),
                ),
            )

    def put_bear_in(self, sequence: SequenceId, row: FieldOfASequenceId, track: TrackId) -> None:
        """Draw a bear in another sequence, whose individual field then waits for an expert.

        Args:
            sequence: The sequence that shows the bear.
            row: The row of the sequence's individual field.
            track: The track that the bear takes.
        """
        with self.scene.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 1, 'animal', 'drawn', ?, NULL)",
                (str(track), str(sequence)),
            )
            connection.execute(
                "UPDATE field_of_a_sequence SET track = ? WHERE id = ?", (str(track), str(row))
            )
        self.scene.settle_species(track)
        self.wait_in_queue(row)

    def wait_for_the_second_animal(self) -> FieldOfASequenceId:
        """Let the second animal wait for an expert too, with its species Final.

        Returns:
            The row of the second animal's individual field.
        """
        scene = self.scene
        (found,) = scene.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE track = ? AND field = ?",
            str(scene.second_track),
            str(scene.review.observation_field),
        )
        row = FieldOfASequenceId(uuid.UUID(str(found[0])))
        scene.settle_species(scene.second_track)
        self.wait_in_queue(row)
        return row

    def list_reference_photos(self) -> None:
        """Let a sequence list the reference photos beside the animal's media, as Media's view does.

        Media finds the file state of a reference photo through the sequence that lists it.
        """
        scene = self.scene
        photos = tuple(
            MediaId(uuid.UUID(str(row[0])))
            for row in scene.world.rows("SELECT medium FROM reference_photo ORDER BY id")
        )
        scene.world.media.orders[scene.sequence] = (*scene.views, *photos)

    def sighted(self, individual: IndividualId, *, here: bool, days: float) -> None:
        """Give the individual a sighting in a new sequence, at the animal's station or another.

        Args:
            individual: The individual that a track names there.
            here: Whether the sequence lies at the station of the first animal.
            days: How many days before the first animal's sequence it was filmed.
        """
        world, mine = self.scene.world, self.scene.sequence
        sequence = SequenceId(uuid.uuid4())
        give_facts(world, [sequence])
        facts = world.reads.facts[sequence]
        here_facts = world.reads.facts[mine]
        world.reads.facts[sequence] = replace(
            facts,
            station=here_facts.station if here else facts.station,
            captured_at=here_facts.captured_at - dt.timedelta(days=days),
        )
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 1, 'animal', 'drawn', ?, ?)",
                (str(uuid.uuid4()), str(sequence), str(individual)),
            )


@dataclass
class IdentifyingQueryBinding(IdentificationBinding):
    """The contract binding of the six queries that an expert asks about an animal's individual.

    Attributes:
        operation: The query under test.
        first: The individual that the annotator and the expert name, once arranged.
        second: The individual that nobody names, which a sighting puts at the station.
    """

    operation: str = ""
    first: IndividualId | None = None
    second: IndividualId | None = None

    @classmethod
    def opening(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the function that opens a fresh world for one query.

        Args:
            operation: The query's name.

        Returns:
            The binding's open_world.
        """

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                yield cls(IdentifyingScene.take(world).scene, operation=operation)

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the catalogue, the views and the votes that the query reads, and give its call.

        Args:
            clause: The clause; every clause shares the same state.

        Returns:
            The service and the query's arguments.
        """
        del clause
        scene = IdentifyingScene(self.scene)
        self.first = self.scene.individual(FIRST_CODE, flanks=left_and_right())
        self.second = self.scene.individual(SECOND_CODE)
        # A sighting on the second animal's track puts the second bear at the animal's station.
        self.scene.appear(self.second, self.scene.second_track)
        scene.list_reference_photos()
        scene.vote(
            scene.person("Ana", Role.ANNOTATOR),
            self.first,
            role=Role.ANNOTATOR,
            comment=COMMENT,
            flanks=marked_in_turn(self.scene.views),
        )
        if self.operation not in {"get_next_animal_to_identify", "list_candidate_individuals"}:
            scene.answer_as_expert(self.first)
        return Call(self.world.service, self._arguments())

    def _arguments(self) -> dict[str, object]:
        track, member = self.scene.track, self.scene.expert
        arguments: dict[str, dict[str, object]] = {
            "get_next_animal_to_identify": {"member": member},
            "list_candidate_individuals": {
                "member": member,
                "track": track,
                "characteristics": set(),
            },
            "get_individual_outcome": {"member": member, "track": track},
            "get_field_standing": {"member": member, "track": track},
            "get_individual_status": {"member": member, "individual": self.first},
            "get_track_answered_with_individual": {
                "member": member,
                "track": self.scene.second_track,
                "individual": self.first,
            },
        }
        return arguments[self.operation]

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        rows = self.world.rows
        match precondition.param:
            case "member":
                # P1 of get_field_standing asks only that she exist; the other queries ask for
                # the expert role, which she holds.
                return self.expert_holds_role(Role.EXPERT)
            case "track":
                return bool(rows("SELECT 1 FROM track WHERE id = ?", str(call.arguments["track"])))
            case "individual":
                return bool(rows("SELECT 1 FROM individual WHERE id = ?", str(self.first)))
            case "characteristics":
                return True
            case _:
                # P3 of get_individual_outcome and get_field_standing: she saved an answer.
                return bool(
                    rows("SELECT 1 FROM answer WHERE classified_by = ?", str(self.scene.expert))
                )

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the query's result against what the arrangement made.

        Args:
            clause: The result clause.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when the result says what the world holds.
        """
        del clause, call
        checks: dict[str, Callable[[object], bool]] = {
            "get_next_animal_to_identify": self._next_animal,
            "list_candidate_individuals": self._candidates,
            "get_individual_outcome": self._outcome,
            "get_field_standing": self._standing,
            "get_individual_status": self._status,
            "get_track_answered_with_individual": lambda found: found == self.scene.track,
        }
        return checks[self.operation](result)

    def _next_animal(self, result: object) -> bool:
        return (
            isinstance(result, AnimalToIdentify)
            and result.animal == self.scene.track
            and result.field == self.scene.review.field
            and [(view.medium, view.flank) for view in result.views]
            == list(zip(self.scene.views, (Flank.LEFT, Flank.RIGHT), strict=True))
            and [each.individual for each in result.candidates] == [self.second, self.first]
        )

    def _candidates(self, result: object) -> bool:
        # The second bear was seen at the station of the animal, so it comes first (D-450).
        return isinstance(result, list) and [
            (each.individual, each.seen_at_this_station)
            for each in result
            if isinstance(each, IndividualCandidate)
        ] == [(self.second, True), (self.first, False)]

    def _standing(self, result: object) -> bool:
        return (
            isinstance(result, FieldStanding)
            and result.state in {FieldState.OPEN, FieldState.FINAL}
            and bool(result.options)
            and result.options[0].option.individual == self.first
            and result.options[0].points > 0
            and result.lead_needed > 0
        )

    def _outcome(self, result: object) -> bool:
        return (
            isinstance(result, IndividualOutcome)
            and result.answer.individual == self.first
            and [each.comment for each in result.earlier_answers] == [COMMENT]
            and self._standing(result.standing)
        )

    def _status(self, result: object) -> bool:
        return (
            isinstance(result, IndividualStatus)
            and result.individual == self.first
            and (result.state, result.merged_into) == (IndividualState.CONFIRMED, None)
        )
