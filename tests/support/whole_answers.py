"""The scenes of an answer to a whole sequence: a blank, its animals, and a count raised by hand."""

import datetime as dt
import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final, Self

from pacha.annotation.checked_answers import CheckedAnswers
from pacha.annotation.consensus.evidence import FieldEvidence
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.defaults import DEFAULT_RULE, FieldRole
from pacha.shared_kernel.dtos import FieldAnswer, SequenceAnswer
from pacha.shared_kernel.enumerations import AssignmentKind, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    ObservationId,
    OrganisationId,
    TrackId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.views import AnswerView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.answers import answer_on, blank_answer, give_facts, given_value, unseen
from tests.support.consensus import FoundedBatch, Voter, VoteScene, open_track
from tests.support.fields import EXPERT
from tests.support.value_tables import numbered_species, species_table

BLANK: Final = "Vacía"
"""The type of observation that says that a sequence, or one track of it, shows nothing."""
MINUTE: Final = dt.timedelta(minutes=1)
QUEUE: Final = "SELECT reason, waiting FROM review_queue_entry ORDER BY reason"
"""Reads each reason of the review queue, and whether its entry still waits."""


def written(world: PartitionWorld) -> list[Record]:
    """List every record that the world wrote, the oldest first."""
    return [record for batch in world.outbox.appended for record in batch]


class AnsweredSequence:
    """One sequence with one track, which annotators answer whole."""

    def __init__(
        self,
        world: PartitionWorld,
        folder: Path,
        *,
        further: tuple[FieldRole, ...] = (),
        others: int = 0,
    ) -> None:
        """Found the organisation and offer its first batch.

        Args:
            world: A fresh world.
            folder: The world's folder, whose file of Annotation the view reads.
            further: The fields that the batch asks beside the type and the behaviour.
            others: How many more sequences the batch holds, which nobody answers.
        """
        self.world = world
        self.batch = FoundedBatch.found(world, sequences=1 + others, further=further)
        give_facts(world, self.batch.offer.sequences)
        self.answers = AnswerView(OwnerFile.of(folder, Module.ANNOTATION))

    @classmethod
    def counting(cls, world: PartitionWorld, folder: Path) -> Self:
        """Offer a batch that also asks the species, with two species to name, and the count.

        Args:
            world: A fresh world.
            folder: The world's folder.

        Returns:
            The sequence, whose people save with ``save_counted``.
        """
        sequence = cls(world, folder, further=(FieldRole.SPECIES, FieldRole.COUNT))
        world.people.give(EXPERT, Role.EXPERT)
        listed = sequence.batch.further[FieldRole.SPECIES][0]
        world.service.add_field_values(EXPERT, listed, species_table(*numbered_species(2)))
        return sequence

    def save(
        self, voter: Voter, kind: str, *, setup: bool = False, also: TrackId | None = None
    ) -> None:
        """Save a blank for «Vacía», and else the type of the track.

        Args:
            voter: Who answers.
            kind: The type of observation.
            setup: Whether she marks the sequence as the setup of its camera.
            also: Another track of the sequence to give the same type, or None.
        """
        if kind == BLANK:
            self.record(voter, blank_answer(self.batch.sequence, setup=setup))
            return
        tracks = (self.batch.track,) if also is None else (self.batch.track, also)
        self.save_tracks(voter, dict.fromkeys(tracks, kind), setup=setup)

    def save_tracks(
        self, voter: Voter, kinds: Mapping[TrackId, str | None], *, setup: bool = False
    ) -> None:
        """Save the type of each track with a behaviour, all in one answer.

        Args:
            voter: Who answers.
            kinds: The type of each track. None says that neither its type nor its behaviour is
                visible.
            setup: Whether she marks the sequence as the setup of its camera.
        """
        hidden = (unseen(self.batch.kinds[0]), unseen(self.batch.behaviours[0]))
        self._save_given(
            voter,
            {track: hidden if kind is None else self._seen(kind) for track, kind in kinds.items()},
            setup=setup,
        )

    def save_counted(self, voter: Voter, track: TrackId, species: int, count: str) -> None:
        """Save an animal on one track, with its species and its count.

        Args:
            voter: Who answers.
            track: The animal's track.
            species: The place of its species in the list.
            count: The count that she gives.
        """
        (named, _), (counted, _) = (
            self.batch.further[role] for role in (FieldRole.SPECIES, FieldRole.COUNT)
        )
        listed = self.world.rows("SELECT id FROM species ORDER BY scientific_name")
        given = (given_value(named, str(listed[species][0])), given_value(counted, count))
        self._save_given(voter, {track: (*self._seen("Animal"), *given)})

    def _seen(self, kind: str) -> tuple[FieldAnswer, FieldAnswer]:
        field, values = self.batch.kinds
        behaviour, behaviours = self.batch.behaviours
        return (
            given_value(field, str(values[kind])),
            given_value(behaviour, str(next(iter(behaviours.values())))),
        )

    def _save_given(
        self,
        voter: Voter,
        given: Mapping[TrackId, tuple[FieldAnswer, ...]],
        *,
        setup: bool = False,
    ) -> None:
        answers = [answer_on(self.batch.sequence, track, *each) for track, each in given.items()]
        tracks = tuple(track for answer in answers for track in answer.track_answers)
        self.record(
            voter,
            answers[0].model_copy(update={"track_answers": tracks, "marked_camera_setup": setup}),
        )

    def record(self, voter: Voter, answer: SequenceAnswer) -> None:
        """Save any answer to the sequence, a minute after the last one.

        Args:
            voter: Who answers.
            answer: Her answer.
        """
        self.world.clock.advance(MINUTE)
        self.world.service.record_sequence_answers(
            voter.person, voter.assignment, self.batch.sequence, answer
        )

    @property
    def organisation(self) -> OrganisationId:
        """The organisation that the scene founded."""
        ((found,),) = self.world.rows(
            "SELECT organisation FROM observation_field WHERE id = ?", str(self.batch.kinds[0])
        )
        return OrganisationId(uuid.UUID(str(found)))

    def take_as_expert(self) -> Voter:
        """Let an expert take the batch for review, so that her answers weigh as an expert's."""
        voter = self.batch.take()
        self.world.people.give(voter.person, Role.ANNOTATOR, Role.EXPERT)
        self.batch.arrive_waiting()
        with self.world.by_hand() as rows:
            rows.execute(
                "UPDATE assignment SET kind = ? WHERE id = ?",
                (AssignmentKind.REVIEW.value, str(voter.assignment)),
            )
        return voter

    def another_track(self) -> TrackId:
        """Open one more track on the sequence."""
        return open_track(self.world, self.batch.sequence)

    def evidence(
        self, track: TrackId | None = None, without: frozenset[ObservationId] = frozenset()
    ) -> FieldEvidence:
        """Read what the judge reads of the type of a track, or of the whole sequence.

        Args:
            track: The track, or None for the field that a blank answers.
            without: The answers to leave out, as a preview of their discard does.

        Returns:
            The evidence of the field.
        """
        ((row,),) = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE field = ? AND COALESCE(track, '') = ?",
            str(self.batch.kinds[0]),
            "" if track is None else str(track),
        )
        return _evidence(self.world, str(row), without)

    def answers_of(self, voter: Voter) -> frozenset[ObservationId]:
        """Name every answer of a person."""
        rows = self.world.rows("SELECT id FROM answer WHERE classified_by = ?", str(voter.person))
        return frozenset(ObservationId(uuid.UUID(str(answer))) for (answer,) in rows)

    def rows(self, people: Sequence[Voter]) -> tuple[object, ...]:
        """Read every derived row with no random identifier, so that two worlds compare."""
        names = {str(voter.person): position for position, voter in enumerate(people)}
        answers = self.world.rows(
            "SELECT a.classified_by, o.classification_timestamp, f.camtrap_column, s.track IS NULL,"
            " a.state, a.counted, a.marked_camera_setup FROM answer a"
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " JOIN observation_field f ON f.id = s.field ORDER BY 2, 3, 4"
        )
        return (
            [(names[str(row[0])], *row[1:]) for row in answers],
            self.world.rows(
                "SELECT f.camtrap_column, s.track IS NULL, s.state, s.lead, s.final_blank,"
                " s.disputed_blank, s.answers_still_needed, s.final_stamp"
                " FROM field_of_a_sequence s JOIN observation_field f ON f.id = s.field"
                " ORDER BY 1, 2"
            ),
            self.world.rows(QUEUE),
            len(self.answers.sequences_of_camera_setup()),
        )

    def counts(
        self, people: Sequence[Voter], tracks: Sequence[TrackId]
    ) -> list[list[tuple[int, float | None, bool]]]:
        """Read, for each track, who counts how many animals and whether she raised the count."""
        places = {voter.person: place for place, voter in enumerate(people)}
        read = []
        for track in tracks:
            found = self.world.rows(
                "SELECT id FROM field_of_a_sequence WHERE field = ? AND track = ?",
                str(self.batch.further[FieldRole.COUNT][0]),
                str(track),
            )
            read.append(
                [
                    (places[each.author], each.number, each.raised_by_hand)
                    for (row,) in found
                    for each in _evidence(self.world, str(row)).current_answers()
                ]
            )
        return read


class CountVote:
    """A vote on one count, whose animal each annotator also names."""

    def __init__(self, world: PartitionWorld) -> None:
        """Found the organisation, with a field of the species and a field of the count.

        Args:
            world: A fresh world.
        """
        self.scene = VoteScene.found(world, sequences=2)
        answers = self.scene.answers
        with world.by_hand() as rows:
            for field, column in ((answers.listed, "scientificName"), (answers.number, "count")):
                rows.execute(
                    "UPDATE observation_field SET camtrap_column = ? WHERE id = ?",
                    (column, str(field)),
                )

    def state(self) -> tuple[object, object]:
        """Read the count's state and its final number."""
        row = self.scene.field_row(count=True)
        return row["state"], row["final_number"]

    def named(self, species: FieldValueId, count: str) -> tuple[FieldAnswer, FieldAnswer]:
        """Write the species of one animal and its count."""
        answers = self.scene.answers
        return answers.chose(species), given_value(answers.number, count)

    def save(
        self, voter: Voter, tracks: Mapping[TrackId, tuple[FieldAnswer, ...]]
    ) -> SequenceAnswer:
        """Save answers on several animals, a minute after the last save, and read them back.

        Args:
            voter: Who answers.
            tracks: Her answers on each animal.

        Returns:
            Her current answer, as the screen reads it back.
        """
        self.scene.world.clock.advance(MINUTE)
        self.scene.record(voter, self.scene.answers.answer_tracks(tracks))
        return self.saved(voter)

    def saved(self, voter: Voter) -> SequenceAnswer:
        """Read a person's current answer to the sequence."""
        answer = self.scene.world.service.get_current_answer(
            voter.person, self.scene.answers.sequence
        )
        assert answer is not None
        return answer

    def blank(self, voter: Voter) -> None:
        """Save that the sequence shows nothing, a minute after the last save."""
        self.scene.world.clock.advance(MINUTE)
        self.scene.record(voter, blank_answer(self.scene.answers.sequence))

    def evidence(
        self,
        *,
        track: TrackId | None = None,
        without: frozenset[ObservationId] = frozenset(),
    ) -> FieldEvidence:
        """Read what the judge reads of the count of an animal.

        Args:
            track: The animal, or None for the first one.
            without: The answers to leave out, as a preview of their discard does.

        Returns:
            The evidence of the count.
        """
        answers = self.scene.answers
        row = answers.row_of(answers.number, track=track)
        return _evidence(self.scene.world, row, without)

    def species_answer(self, voter: Voter, track: TrackId) -> ObservationId:
        """Name a person's only answer on the species of an animal."""
        answers = self.scene.answers
        ((answer,),) = self.scene.world.rows(
            "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE a.classified_by = ? AND o.field_of_a_sequence = ?",
            str(voter.person),
            answers.row_of(answers.listed, track=track),
        )
        return ObservationId(uuid.UUID(str(answer)))

    def right(self, voter: Voter) -> int:
        """Learn the calibration, and tell how many of her counts were right."""
        answers = self.scene.answers
        ((organisation,),) = self.scene.world.rows(
            "SELECT organisation FROM observation_field WHERE id = ?", str(answers.number)
        )
        learned = CheckedAnswers(self.scene.world.own.connection).learn(
            OrganisationId(uuid.UUID(str(organisation))), DEFAULT_RULE
        )
        record = learned.records[voter.person, answers.number]
        return record.easy.right + record.hard.right

    def confirm(self, count: str) -> None:
        """Let two experts give one count, and land every waiting record."""
        for _ in range(2):
            self.scene.answer(self.scene.annotator(AssignmentKind.REVIEW), count=count)
        self.scene.arrive_written()


def _evidence(
    world: PartitionWorld, row: str, without: frozenset[ObservationId] = frozenset()
) -> FieldEvidence:
    field = FieldOfASequenceId(uuid.UUID(row))
    found = FieldStates(world.own.connection).evidence(field, without)
    assert found is not None
    return found
