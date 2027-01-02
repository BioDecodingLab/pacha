"""The kernel tells which sequences a person still has to answer (D-1018).

``sequences_left_to`` hides a Final value from a reader who still has to answer the sequence, in
Annotation's reads and in the report of an exchange. Each case changes rows of a founded batch in
Annotation's real file, and the statement then tells whether the sequence waits for her.
"""

import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from pacha.annotation.sequence_fields import field_identifier, insert_field_row
from pacha.shared_kernel.enumerations import FieldReaders, FieldState, ReviewReason, Role
from pacha.shared_kernel.field_reading import sequences_left_to
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId, SequenceId, TrackId
from pacha.shared_kernel.views import OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.consensus import FakeExperts, FoundedBatch, Voter, open_track

_ANNOTATOR = frozenset({Role.ANNOTATOR})


@dataclass(frozen=True)
class _Scene:
    """A founded batch of one sequence, whose reader took it, and whose first answer is another's.

    Attributes:
        batch: The batch, which asks the observation type and the behaviour.
        reader: The annotator who reads, who has not answered.
    """

    batch: FoundedBatch
    reader: Voter

    def change(self, statement: str, *values: object) -> None:
        """Change rows of Annotation's file as no record of the scene does."""
        with self.batch.world.own.transaction() as connection:
            connection.execute(statement, values)

    def she_answers(self) -> None:
        """Land her answer to both fields of the sequence."""
        self.batch.answer(self.reader, "Animal", "Camina")
        self.batch.arrive_waiting()

    def left(self, roles: frozenset[Role] = _ANNOTATOR) -> list[SequenceId]:
        """Read the sequences left to her through the kernel's statement."""
        file = OwnerFile.of(self.batch.world.folder, Module.ANNOTATION)
        rows = file.rows(*sequences_left_to(self.reader.person, roles))
        return [SequenceId(uuid.UUID(str(sequence))) for (sequence,) in rows]


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[_Scene]:
    with PartitionWorld.open(tmp_path, experts=FakeExperts()) as world:
        batch = FoundedBatch.found(world)
        reader, other = batch.take(), batch.take()
        batch.answer(other, "Animal", "Camina")
        batch.arrive_waiting()
        yield _Scene(batch, reader)


def _nothing(scene: _Scene) -> None:
    del scene  # The untouched scene leaves the sequence to her.


def _no_answer_yet(scene: _Scene) -> None:
    scene.change("DELETE FROM field_of_a_sequence")


def _one_field_is_final(scene: _Scene) -> None:
    scene.change(
        "UPDATE field_of_a_sequence SET state = ? WHERE id = ?",
        FieldState.FINAL.value,
        str(scene.batch.kind_row),
    )


def _the_other_field_has_no_row_yet(scene: _Scene) -> None:
    _one_field_is_final(scene)
    scene.change("DELETE FROM field_of_a_sequence WHERE id <> ?", str(scene.batch.kind_row))


def _only_a_field_closed_to_her_is_open(scene: _Scene) -> None:
    scene.change(
        "UPDATE field_of_a_sequence SET state = ? WHERE id <> ?",
        FieldState.FINAL.value,
        str(scene.batch.kind_row),
    )
    scene.change(
        "UPDATE observation_field SET readers = ? WHERE id = ?",
        FieldReaders.COORDINATORS_ONLY.value,
        str(scene.batch.kinds[0]),
    )


def _every_field_is_final(scene: _Scene) -> None:
    scene.change(
        "UPDATE field_of_a_sequence SET state = ? WHERE sequence = ?",
        FieldState.FINAL.value,
        str(scene.batch.sequence),
    )


def _the_rows_of_another_animal_are_not_final(scene: _Scene) -> TrackId:
    _every_field_is_final(scene)
    sequence, track = scene.batch.sequence, open_track(scene.batch.world, scene.batch.sequence)
    for field in (scene.batch.kinds[0], scene.batch.behaviours[0]):
        with scene.batch.world.own.transaction() as connection:
            insert_field_row(
                connection, field_identifier(sequence, field, track), (sequence, field, track), "[]"
            )
    return track


def _only_the_rows_of_a_joined_track_are_not_final(scene: _Scene) -> None:
    joined = _the_rows_of_another_animal_are_not_final(scene)
    scene.change(
        "INSERT INTO removal_record (id, removed, counts_on) VALUES (?, ?, ?)",
        str(uuid.uuid4()),
        str(joined),
        str(scene.batch.track),
    )


def _remove(scene: _Scene, track: TrackId) -> None:
    # No arrival: her own removal takes effect on her computer while its record still waits (D-577).
    scene.change(
        "INSERT INTO removal_record (id, removed) VALUES (?, ?)", str(uuid.uuid4()), str(track)
    )


def _only_the_rows_of_a_removed_animal_are_not_final(scene: _Scene) -> None:
    _remove(scene, _the_rows_of_another_animal_are_not_final(scene))


def _the_only_animal_with_rows_is_removed(scene: _Scene) -> None:
    _every_field_is_final(scene)
    _remove(scene, scene.batch.track)


def _a_removed_animal_waits_for_the_experts(scene: _Scene) -> None:
    removed = _the_rows_of_another_animal_are_not_final(scene)
    _the_rows_of_another_animal_are_not_final(scene)
    _queued(scene, ReviewReason.SENSITIVE_SPECIES, waiting=True)
    scene.change(
        "DELETE FROM review_queue_entry WHERE field_of_a_sequence IN"
        " (SELECT id FROM field_of_a_sequence WHERE track IS NOT ?)",
        str(removed),
    )
    _remove(scene, removed)


def _an_expert_reopened_every_field(scene: _Scene) -> None:
    scene.change("UPDATE field_of_a_sequence SET state = ?, reopened_by_expert = 1", "Open")


def _no_answer_on_the_animal_stands(scene: _Scene) -> None:
    scene.change("UPDATE field_of_a_sequence SET state = ?", FieldState.UNANNOTATED.value)


def _type_is_final(scene: _Scene, row: FieldOfASequenceId, *, blank: bool) -> None:
    scene.change(
        "UPDATE field_of_a_sequence SET state = ?, final_blank = ? WHERE id = ?",
        FieldState.FINAL.value,
        blank,
        str(row),
    )


def _the_whole_sequence_is_a_blank(scene: _Scene) -> None:
    sequence, field = scene.batch.sequence, scene.batch.kinds[0]
    row = field_identifier(sequence, field, None)
    with scene.batch.world.own.transaction() as connection:
        insert_field_row(connection, row, (sequence, field, None), "[]")
    _type_is_final(scene, row, blank=True)


def _the_sequence_is_final_as_blank(scene: _Scene) -> None:
    _no_answer_on_the_animal_stands(scene)
    _the_whole_sequence_is_a_blank(scene)


def _an_animal_stands_beside_the_final_blank(scene: _Scene) -> None:
    # The rows of the animal hold another person's answer, so they stay Open.
    _the_whole_sequence_is_a_blank(scene)


def _an_animal_is_final_beside_the_blank(scene: _Scene) -> None:
    # Nobody answered the behaviour of an animal whose type is Final.
    _no_answer_on_the_animal_stands(scene)
    _type_is_final(scene, scene.batch.kind_row, blank=False)
    _the_whole_sequence_is_a_blank(scene)


def _a_final_animal_was_removed_beside_the_blank(scene: _Scene) -> None:
    _an_animal_is_final_beside_the_blank(scene)
    _remove(scene, scene.batch.track)


def _only_a_removed_track_was_final_as_blank(scene: _Scene) -> None:
    _no_answer_on_the_animal_stands(scene)
    _type_is_final(scene, scene.batch.kind_row, blank=True)
    _remove(scene, scene.batch.track)


def _only_the_behaviour_is_answered_beside_the_blank(scene: _Scene) -> None:
    # A coordinator discarded the type alone, so the answer on the behaviour stands.
    scene.change(
        "UPDATE field_of_a_sequence SET state = ? WHERE id = ?",
        FieldState.UNANNOTATED.value,
        str(scene.batch.kind_row),
    )
    _the_whole_sequence_is_a_blank(scene)


def _only_a_behaviour_closed_to_her_is_answered_beside_the_blank(scene: _Scene) -> None:
    _only_the_behaviour_is_answered_beside_the_blank(scene)
    scene.change(
        "UPDATE observation_field SET readers = ? WHERE id = ?",
        FieldReaders.COORDINATORS_ONLY.value,
        str(scene.batch.behaviours[0]),
    )


def _the_behaviour_is_final_beside_the_blank(scene: _Scene) -> None:
    _only_the_behaviour_is_answered_beside_the_blank(scene)
    scene.change(
        "UPDATE field_of_a_sequence SET state = ? WHERE field = ?",
        FieldState.FINAL.value,
        str(scene.batch.behaviours[0]),
    )


def _the_answered_behaviour_is_of_a_removed_animal(scene: _Scene) -> None:
    _only_the_behaviour_is_answered_beside_the_blank(scene)
    _remove(scene, scene.batch.track)


def _the_field_has_no_row_yet(scene: _Scene) -> None:
    scene.change("DELETE FROM observation_field")


def _her_answer_is_discarded(scene: _Scene) -> None:
    scene.she_answers()
    scene.change(
        "INSERT INTO discard_discarded_answers SELECT ?, id FROM answer WHERE classified_by = ?",
        str(uuid.uuid4()),
        str(scene.reader.person),
    )


def _one_of_her_answers_is_discarded(scene: _Scene) -> None:
    scene.she_answers()
    scene.change(
        "INSERT INTO discard_discarded_answers"
        " SELECT ?, w.id FROM answer w JOIN observation n ON n.id = w.id"
        " WHERE w.classified_by = ? AND n.field_of_a_sequence = ?",
        str(uuid.uuid4()),
        str(scene.reader.person),
        str(scene.batch.kind_row),
    )


def _she_answered_and_another_batch_asks_another_field(scene: _Scene) -> None:
    scene.she_answers()
    another_batch = str(uuid.uuid4())
    scene.change(
        "INSERT INTO batch_membership (id, period, held, sequence, batch, arrived)"
        " SELECT ?, period, 1, sequence, ?, 1 FROM batch_membership",
        str(uuid.uuid4()),
        another_batch,
    )
    scene.change(
        "INSERT INTO annotation_batch_asked_fields VALUES (?, ?)", another_batch, str(uuid.uuid4())
    )


def _her_answer_was_superseded(scene: _Scene) -> None:
    scene.she_answers()
    scene.change(
        "UPDATE answer SET state = 'Superseded' WHERE classified_by = ?", str(scene.reader.person)
    )


def _the_sequence_is_in_repair(scene: _Scene) -> None:
    scene.change(
        "INSERT INTO sequence_repair (sequence, in_repair) VALUES (?, 1)", str(scene.batch.sequence)
    )


def _the_sequence_came_back_from_repair(scene: _Scene) -> None:
    scene.change(
        "INSERT INTO sequence_repair (sequence, in_repair) VALUES (?, 0)", str(scene.batch.sequence)
    )


def _the_batch_freed_the_sequence(scene: _Scene) -> None:
    scene.change("UPDATE batch_membership SET held = 0")


def _her_assignment_covers_another_sequence(scene: _Scene) -> None:
    scene.change(
        "UPDATE batch_assignment SET covered_sequences ="
        " json_set(covered_sequences, '$.sequences', json_array(?)) WHERE id = ?",
        str(uuid.uuid4()),
        str(scene.reader.assignment),
    )


def _her_assignment_ended(scene: _Scene) -> None:
    scene.change(
        "UPDATE assignment SET state = 'Completed' WHERE id = ?", str(scene.reader.assignment)
    )


def _queued(scene: _Scene, reason: ReviewReason, *, waiting: bool) -> None:
    scene.change("DELETE FROM review_queue_entry")
    scene.change(
        "INSERT INTO review_queue_entry"
        " (id, reason, entered_queue_at, waiting, field_of_a_sequence)"
        " SELECT id || '-queued', ?, ?, ?, id FROM field_of_a_sequence WHERE sequence = ?",
        reason.value,
        to_column(scene.batch.world.clock.now()),
        int(waiting),
        str(scene.batch.sequence),
    )


def _every_field_waits_for_the_experts(scene: _Scene) -> None:
    _queued(scene, ReviewReason.SENSITIVE_SPECIES, waiting=True)


def _one_field_waits_for_the_experts(scene: _Scene) -> None:
    _every_field_waits_for_the_experts(scene)
    scene.change(
        "DELETE FROM review_queue_entry WHERE field_of_a_sequence <> ?", str(scene.batch.kind_row)
    )


def _the_experts_answered_the_sensitive_species(scene: _Scene) -> None:
    _queued(scene, ReviewReason.SENSITIVE_SPECIES, waiting=False)


def _every_field_is_flagged(scene: _Scene) -> None:
    _queued(scene, ReviewReason.FLAG, waiting=True)


@pytest.mark.parametrize(
    ("change", "waits"),
    [
        (_nothing, True),
        (_no_answer_yet, True),
        (_one_field_is_final, True),
        (_the_other_field_has_no_row_yet, True),
        (_only_a_field_closed_to_her_is_open, False),
        (_every_field_is_final, False),
        (_the_rows_of_another_animal_are_not_final, True),
        (_only_the_rows_of_a_joined_track_are_not_final, False),
        (_only_the_rows_of_a_removed_animal_are_not_final, False),
        (_the_only_animal_with_rows_is_removed, True),
        (_a_removed_animal_waits_for_the_experts, True),
        (_an_expert_reopened_every_field, True),
        (_the_sequence_is_final_as_blank, False),
        (_an_animal_stands_beside_the_final_blank, False),
        (_an_animal_is_final_beside_the_blank, True),
        (_a_final_animal_was_removed_beside_the_blank, False),
        (_only_a_removed_track_was_final_as_blank, True),
        (_only_the_behaviour_is_answered_beside_the_blank, False),
        (_only_a_behaviour_closed_to_her_is_answered_beside_the_blank, False),
        (_the_behaviour_is_final_beside_the_blank, False),
        (_the_answered_behaviour_is_of_a_removed_animal, False),
        (_the_field_has_no_row_yet, True),
        (_Scene.she_answers, False),
        (_her_answer_is_discarded, True),
        (_one_of_her_answers_is_discarded, True),
        (_she_answered_and_another_batch_asks_another_field, False),
        (_her_answer_was_superseded, True),
        (_the_sequence_is_in_repair, False),
        (_the_sequence_came_back_from_repair, True),
        (_the_batch_freed_the_sequence, False),
        (_her_assignment_covers_another_sequence, False),
        (_her_assignment_ended, False),
        (_every_field_waits_for_the_experts, False),
        (_one_field_waits_for_the_experts, True),
        (_the_experts_answered_the_sensitive_species, True),
        (_every_field_is_flagged, True),
    ],
    ids=lambda case: getattr(case, "__name__", str(case)).strip("_"),
)
def test_a_sequence_is_left_to_its_reader_while_a_field_of_her_batch_waits_for_her(
    scene: _Scene, change: Callable[[_Scene], object], *, waits: bool
) -> None:
    change(scene)

    assert scene.left() == ([scene.batch.sequence] if waits else [])


@pytest.mark.parametrize(
    "end_the_work",
    [_every_field_is_final, _every_field_waits_for_the_experts, _Scene.she_answers],
    ids=lambda case: case.__name__.strip("_"),
)
def test_a_sequence_with_no_work_left_for_her_keeps_the_other_one_of_the_batch_waiting(
    tmp_path: Path, end_the_work: Callable[[_Scene], object]
) -> None:
    with PartitionWorld.open(tmp_path, experts=FakeExperts()) as world:
        first, second = FoundedBatch.found(world, sequences=2).with_the_next_sequence()
        reader, other = first.take(), first.take()
        for batch in (first, second):
            batch.answer(other, "Animal", "Camina")
        first.arrive_waiting()
        scene = _Scene(second, reader)

        end_the_work(scene)

        assert scene.left() == [first.sequence]


def test_a_take_leaves_her_a_sequence_only_once_it_arrived(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        batch = FoundedBatch.found(world)
        scene = _Scene(batch, batch.take())
        while_it_waits = scene.left()

        batch.arrive_waiting()

        # A take counts from its arrival (D-370).
        assert while_it_waits == []
        assert scene.left() == [batch.sequence]


@pytest.mark.parametrize(
    ("roles", "waits"), [({Role.ANNOTATOR}, False), ({Role.ANNOTATOR, Role.COORDINATOR}, True)]
)
def test_a_restricted_field_leaves_a_sequence_only_to_those_who_may_answer_it(
    scene: _Scene, roles: set[Role], *, waits: bool
) -> None:
    scene.change("UPDATE observation_field SET readers = ?", FieldReaders.COORDINATORS_ONLY.value)

    assert scene.left(frozenset(roles)) == ([scene.batch.sequence] if waits else [])
