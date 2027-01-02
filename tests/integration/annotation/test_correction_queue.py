"""The wait of an individual to confirm, over Annotation's real file (D-865).

The scenario of UC-18 V4 ends while the individual waits. These tests carry the field on until it
is Final again, and arrange the animals whose individual nobody has to confirm.
"""

import datetime as dt
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

from pacha.annotation.consensus.corrections import CorrectionQueue
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.history import FieldHistory, Spell
from pacha.annotation.consensus.judgement import DiscardedAnswers
from pacha.annotation.consensus.review_queue import QueueEntry, ReviewQueue
from pacha.shared_kernel.enumerations import FieldState, ReviewReason
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    IndividualId,
    ObservationId,
    RecordId,
    SequenceId,
    SpeciesId,
    TrackId,
)
from pacha.shared_kernel.values import ArrivalKey
from tests.support.annotation import PartitionWorld
from tests.support.catalogue import give_species
from tests.support.catalogue_scene import answered, final_species, species_stops
from tests.support.open_judgements import OPEN_JUDGEMENT
from tests.support.records import sample_record

_AT = ArrivalKey(dt.datetime(2030, 1, 6, tzinfo=dt.UTC), RecordId(uuid.UUID(int=1)))
_WAITS: list[tuple[object, ...]] = [("individual to confirm", 1)]
_ENDED: list[tuple[object, ...]] = [("individual to confirm", 0)]


def _corrected_animal(world: PartitionWorld) -> FieldOfASequenceId:
    """Arrange an individual field whose animal is Final on a species that the individual is not."""
    species = SpeciesId(uuid.uuid4())
    give_species(world.own, species)
    individual, track = IndividualId(uuid.uuid4()), TrackId(uuid.uuid4())
    sequence = SequenceId(uuid.uuid4())
    answered(world, individual, track=track, sequence=sequence)
    final_species(world, track, sequence, str(species))
    with world.own.transaction() as connection:
        connection.execute("UPDATE species SET identified_individually = 1")
        connection.execute(
            "INSERT INTO individual (id, code, confirmed, state, sighting_count, species,"
            " version, record) VALUES (?, 'Oso 1', 1, 'Confirmed', 0, ?, 1, ?)",
            (str(individual), str(uuid.uuid4()), str(sample_record().identifier)),
        )
    ((row,),) = world.rows(
        "SELECT f.id FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
        " WHERE o.kind = 'individual'"
    )
    return FieldOfASequenceId(uuid.UUID(str(row)))


def _kept(
    world: PartitionWorld,
    field: FieldOfASequenceId,
    *,
    confirming: bool = False,
    at: ArrivalKey = _AT,
) -> list[tuple[object, ...]]:
    """Keep the waits of the field, which annotators may have agreed on, and read them."""
    history = FieldHistory(to_confirm=Spell(_AT, holds=confirming))
    ((state,),) = world.rows("SELECT state FROM field_of_a_sequence WHERE id = ?", str(field))
    judged = {field: replace(OPEN_JUDGEMENT, history=history, state=FieldState(str(state)))}
    with world.own.transaction() as connection:
        CorrectionQueue(connection, None, FieldStates(connection).judged_before).keep(judged, at)
    return world.rows("SELECT reason, waiting FROM review_queue_entry")


def _leave_final(world: PartitionWorld, field: FieldOfASequenceId, *, final: bool) -> None:
    """Write whether an individual field is Final, which ends the wait of a corrected species."""
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET state = ? WHERE id = ?",
            ((FieldState.FINAL if final else FieldState.OPEN).value, str(field)),
        )


def _began(world: PartitionWorld) -> list[tuple[object, ...]]:
    return world.rows("SELECT entered_queue_at, entered_queue_record FROM review_queue_entry")


def _minute(number: int) -> ArrivalKey:
    return ArrivalKey(_AT.stamp + dt.timedelta(minutes=number), RecordId(uuid.UUID(int=number)))


def test_an_individual_to_confirm_waits_while_its_field_is_not_final(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        field = _corrected_animal(world)
        waits = []

        for final in (False, True, False):
            _leave_final(world, field, final=final)
            waits.append(_kept(world, field))

    assert waits == [_WAITS, _ENDED, _WAITS]


def test_an_individual_to_confirm_waits_until_its_last_cause_ends(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        # The species was corrected, and annotators then agree on an individual that an expert
        # confirms (UC-18 V4, D-286). A Final field asks no individual again, so the state of the
        # field ends the first cause alone.
        field = _corrected_animal(world)
        waits = []

        for final, confirming in ((False, False), (False, True), (True, True), (True, False)):
            _leave_final(world, field, final=final)
            waits.append(_kept(world, field, confirming=confirming))

    assert waits == [_WAITS, _WAITS, _WAITS, _ENDED]


def test_a_later_record_leaves_the_start_of_a_wait_and_a_new_wait_starts_anew(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        field = _corrected_animal(world)
        began = []

        for minute, confirming in enumerate((False, False, True), start=1):
            _kept(world, field, confirming=confirming, at=_minute(minute))
            began.append(_began(world))
        _leave_final(world, field, final=True)
        _kept(world, field, at=_minute(4))
        _kept(world, field, confirming=True, at=_minute(5))
        began.append(_began(world))

    first, fifth = ([(key.stamp.isoformat(), str(key.record))] for key in (_minute(1), _minute(5)))
    assert began == [first, first, first, fifth]


def test_an_answer_that_the_species_stopped_still_makes_pacha_ask_the_individual_again(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        field = _corrected_animal(world)
        ((named,),) = world.rows("SELECT id FROM individual")
        species_stops(world, IndividualId(uuid.UUID(str(named))))

        assert _kept(world, field) == _WAITS


def test_a_discard_of_its_last_answer_will_leave_no_individual_to_confirm(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        field = _corrected_animal(world)
        _kept(world, field)
        ((answer,),) = world.rows("SELECT id FROM answer")
        left = {field: OPEN_JUDGEMENT}
        queue = ReviewQueue(world.own.connection)

        kept = queue.entries_without(DiscardedAnswers(judged=left))
        discarded = frozenset({ObservationId(uuid.UUID(str(answer)))})
        gone = queue.entries_without(DiscardedAnswers(discarded, left))

        # The entry keeps the start of its wait, which the species' correction gave it.
        to_confirm = ReviewReason.INDIVIDUAL_TO_CONFIRM
        assert kept[field] == (QueueEntry(to_confirm, _AT.stamp, _AT.record, waiting=True),)
        assert gone[field] == ()


def test_a_discard_that_leaves_the_rule_waiting_for_the_expert_keeps_the_start_of_that_wait(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        field = _corrected_animal(world)
        ((answer,),) = world.rows("SELECT id FROM answer")
        discarded = frozenset({ObservationId(uuid.UUID(str(answer)))})
        spell = FieldHistory(to_confirm=Spell(_AT, holds=True))
        judged = {field: replace(OPEN_JUDGEMENT, history=spell)}

        left = ReviewQueue(world.own.connection).entries_without(
            DiscardedAnswers(discarded, judged)
        )

        to_confirm = ReviewReason.INDIVIDUAL_TO_CONFIRM
        assert left[field] == (QueueEntry(to_confirm, _AT.stamp, _AT.record, waiting=True),)


def test_a_discard_that_opens_a_final_individual_will_leave_it_to_confirm(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        field = _corrected_animal(world)
        _leave_final(world, field, final=True)
        # PACHA counts an answer from its arrival on, which this scene writes by hand.
        with world.own.transaction() as connection:
            connection.execute("UPDATE observation SET arrived_at = ?", (to_column(_AT.stamp),))
        ((answer,),) = world.rows("SELECT id FROM observation")

        # The file keeps the field Final until the discard arrives, and its judgement is Open.
        left = ReviewQueue(world.own.connection).entries_without(
            DiscardedAnswers(judged={field: OPEN_JUDGEMENT})
        )

        latest = RecordId(uuid.UUID(str(answer)))
        to_confirm = ReviewReason.INDIVIDUAL_TO_CONFIRM
        assert left[field] == (QueueEntry(to_confirm, _AT.stamp, latest, waiting=True),)


def test_a_discard_that_keeps_the_individual_final_will_leave_none_to_confirm(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        field = _corrected_animal(world)
        kept = replace(OPEN_JUDGEMENT, state=FieldState.FINAL)

        entries = ReviewQueue(world.own.connection).entries_without(
            DiscardedAnswers(judged={field: kept})
        )

        assert entries[field] == ()


def test_a_wait_for_the_expert_that_ended_leaves_no_individual_to_confirm(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        field = _corrected_animal(world)
        ((answer,),) = world.rows("SELECT id FROM answer")
        discarded = frozenset({ObservationId(uuid.UUID(str(answer)))})
        ended = FieldHistory(to_confirm=Spell(_AT, holds=False))
        judged = {field: replace(OPEN_JUDGEMENT, history=ended)}

        left = ReviewQueue(world.own.connection).entries_without(
            DiscardedAnswers(discarded, judged)
        )

        assert left[field] == ()


def test_a_change_of_the_experts_leaves_the_individual_that_waits_to_be_confirmed(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        field = _corrected_animal(world)
        _leave_final(world, field, final=True)
        _kept(world, field, confirming=True)

        with world.own.transaction() as connection:
            states = FieldStates(connection)
            CorrectionQueue(connection, None, states.judged_before).keep_corrections([field], _AT)

        assert world.rows("SELECT reason, waiting FROM review_queue_entry") == _WAITS


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE species SET identified_individually = 0",
        "UPDATE answer SET counted = 0",
        "UPDATE individual SET species = v.field_value FROM field_of_a_sequence_final_values v",
        "UPDATE field_of_a_sequence SET track = 'another' WHERE state = 'Final'",
    ],
    ids=[
        "PACHA tells no individuals of the species apart",
        "the answer does not count",
        "the individual is of the species",
        "the species is another animal's",
    ],
)
def test_no_individual_waits_to_be_confirmed_unless_its_animal_left_its_species(
    tmp_path: Path, change: str
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        field = _corrected_animal(world)
        with world.own.transaction() as connection:
            connection.execute(change)

        assert not _kept(world, field)
