"""Annotation's reactions to Media's records: sequences in repair and withdrawn sequences.

Each test cuts its batches through the coordinator's commands, lands Media's records through the
real bus and asserts what the batches still offer (C18 of D-1066). Nobody answers from damaged
media, so a sequence in repair leaves the work of its batch until no medium of it is unreadable
(D-301, UC-02 E1.2, UC-48 E7.2). A lost medium leaves its sequence to the media that remain, and a
withdrawn sequence leaves every batch that holds it (D-302, D-537, UC-02 E14.2, UC-14 E13.2).
"""

import datetime as dt
import tempfile
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import peewee
import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.annotation import errors
from pacha.annotation.media_records import (
    MediumRepairHandler,
    RepairState,
    SequenceWithdrawalHandler,
)
from pacha.annotation.tables import open_own_file
from pacha.media.records import TABLES_OF
from pacha.shared_kernel.enumerations import FileState, MembershipEnd, Role
from pacha.shared_kernel.file_standing import NamedAct
from pacha.shared_kernel.files import OwnFile, database_digest, to_column
from pacha.shared_kernel.identifiers import BatchId, MediaId, PersonId, SequenceId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.views import HELD_SEQUENCES
from tests.support.annotation import PartitionWorld
from tests.support.bus import arrival
from tests.support.clock import START, FakeClock
from tests.support.derived_state import rows_digest
from tests.support.media_facts import MediaFacts, medium_record
from tests.support.take import Offer, Scene

# The columns of a doubtful field that a second computer must keep before a review batch's
# records arrive, since the scene writes those rows without records.
_FIELD_COLUMNS = (
    "SELECT id, state, lead, answers_still_needed, needs_another_expert, final_under_waiver,"
    " names_sensitive_species, disputed_blank, refused, arrived_at, sequence, shown_by, field"
    " FROM field_of_a_sequence"
)
_GIVE_FIELD = (
    "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
    " needs_another_expert, final_under_waiver, names_sensitive_species, disputed_blank,"
    " refused, arrived_at, sequence, shown_by, field)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)

# Two media that two sequences share in the property test, so a record may move a medium.
_SEQUENCES = (SequenceId(uuid.UUID(int=1)), SequenceId(uuid.UUID(int=2)))
_MEDIA = (MediaId(uuid.UUID(int=11)), MediaId(uuid.UUID(int=12)))
_FILE_STATES = (FileState.AVAILABLE, FileState.UNREADABLE, FileState.LOST)


@dataclass
class _Stage:
    """A world with its take scene and the maker of Media's records."""

    scene: Scene
    media: MediaFacts

    @property
    def world(self) -> PartitionWorld:
        return self.scene.world

    def annotator(self) -> PersonId:
        return self.scene.person(f"annotator {len(self.scene.people)}", Role.ANNOTATOR)

    def expert(self) -> PersonId:
        return self.scene.person(f"expert {len(self.scene.people)}", Role.EXPERT)

    def arrive(self, *records: Record) -> None:
        self.world.arrive(*records)

    def repair(self, sequence: SequenceId, number: int = 0) -> Record:
        return self.media.medium(
            self.media.medium_of(sequence, number), sequence, FileState.UNREADABLE
        )

    def file_back(self, sequence: SequenceId, state: FileState, number: int = 0) -> Record:
        return self.media.medium(self.media.medium_of(sequence, number), sequence, state)

    def repair_row(self, sequence: SequenceId) -> list[tuple[object, ...]]:
        return self.world.rows(
            "SELECT in_repair, returned_at FROM sequence_repair WHERE sequence = ?", str(sequence)
        )

    def held(self, batch: BatchId) -> set[str]:
        return {str(row[0]) for row in self.world.rows(HELD_SEQUENCES, str(batch), str(batch))}

    def taken(self, holder: PersonId, offer: Offer) -> bool:
        try:
            self.world.service.take_batch(holder, offer.batch)
        except errors.BatchNothingLeftForHolder:
            return False
        return True


@pytest.fixture(name="stage")
def _stage(tmp_path: Path) -> Iterator[_Stage]:
    with PartitionWorld.open(tmp_path) as opened:
        yield _Stage(Scene(opened), MediaFacts(opened))


def _hand_again(stage: _Stage, record: Record) -> None:
    """Hand an arrived record to its handler a second time, as a restart may (C52 of D-1079)."""
    arrived = next(
        item
        for item in stage.world.history.arrivals.values()
        if item.record.identifier == record.identifier
    )
    handler = (MediumRepairHandler if record.type == "CardMedium" else SequenceWithdrawalHandler)(
        stage.world.own
    )
    with stage.world.own.transaction():
        handler.handle(arrived.record, arrived.key)


def test_a_batch_whose_one_sequence_is_in_repair_offers_her_nothing_to_take(
    stage: _Stage,
) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences

    stage.arrive(stage.repair(sequence))

    assert not stage.taken(stage.annotator(), offer)
    assert stage.repair_row(sequence) == [(1, None)]
    # The batch still holds the sequence, so whoever takes it after the repair answers it.
    assert stage.held(offer.batch) == {str(sequence)}


def test_a_restored_medium_returns_its_sequence_with_the_time_of_the_restore(
    stage: _Stage,
) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    stage.arrive(stage.repair(sequence))
    restored = stage.file_back(sequence, FileState.AVAILABLE)

    stage.arrive(restored)

    assert stage.repair_row(sequence) == [(0, to_column(restored.time))]
    assert stage.taken(stage.annotator(), offer)


def test_a_sequence_stays_in_repair_until_its_last_unreadable_medium_is_restored_or_lost(
    stage: _Stage,
) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    stage.arrive(stage.repair(sequence, 0), stage.repair(sequence, 1))

    stage.arrive(stage.file_back(sequence, FileState.AVAILABLE, 0))
    still = stage.repair_row(sequence)
    lost = stage.file_back(sequence, FileState.LOST, 1)
    stage.arrive(lost)

    assert still == [(1, None)]
    # The coordinator chose the media that remain, so the sequence returns, incomplete (D-302).
    assert stage.repair_row(sequence) == [(0, to_column(lost.time))]
    assert stage.taken(stage.annotator(), offer)


def test_an_animal_in_repair_leaves_the_review_batch_until_its_view_opens(
    stage: _Stage,
) -> None:
    offer = stage.scene.review_batch(doubts=1)
    (sequence,) = offer.sequences
    stage.arrive(stage.repair(sequence))
    expert = stage.expert()
    refused = not stage.taken(expert, offer)

    stage.arrive(stage.file_back(sequence, FileState.AVAILABLE))

    assert refused
    assert stage.taken(expert, offer)


def test_a_withdrawn_sequence_leaves_its_annotation_batch_closed_at_the_withdrawal(
    stage: _Stage,
) -> None:
    offer = stage.scene.annotation_batch(sequences=2)
    gone, kept = offer.sequences
    withdrawal = stage.media.sequence(gone, withdrawn=True)

    stage.arrive(withdrawal)

    assert stage.held(offer.batch) == {str(kept)}
    rows = stage.world.rows(
        "SELECT held, freed_because, json_extract(period, '$.end') FROM batch_membership"
        " WHERE sequence = ?",
        str(gone),
    )
    assert rows == [(0, MembershipEnd.WITHDRAWN_FROM_ANNOTATION.value, to_column(withdrawal.time))]


def test_a_field_of_a_withdrawn_sequence_leaves_its_review_batch(stage: _Stage) -> None:
    offer = stage.scene.review_batch(doubts=2)
    gone, kept = offer.sequences

    stage.arrive(stage.media.sequence(gone, withdrawn=True))

    assert stage.held(offer.batch) == {str(kept)}


def test_a_membership_that_arrives_after_the_withdrawal_is_never_held(
    stage: _Stage, tmp_path: Path
) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    # Another computer withdrew the sequence an hour before the batch was cut, and its record
    # reaches the second computer before the batch's records do.
    withdrawal = stage.media.sequence(sequence, withdrawn=True)
    earlier = withdrawal.model_copy(update={"time": START - dt.timedelta(hours=1)})

    with PartitionWorld.open(tmp_path / "second computer") as second:
        second.arrive(earlier, *stage.scene.written())
        rows = second.rows(
            "SELECT held, freed_because,"
            " json_extract(period, '$.end') = json_extract(period, '$.start')"
            " FROM batch_membership"
        )

    # The membership ends where it starts, since the batch never held the sequence (D-537).
    assert rows == [(0, MembershipEnd.WITHDRAWN_FROM_ANNOTATION.value, 1)]


def test_a_held_field_that_arrives_after_the_withdrawal_is_never_held(
    stage: _Stage, tmp_path: Path
) -> None:
    offer = stage.scene.review_batch(doubts=1)
    (sequence,) = offer.sequences
    # Another computer withdrew the sequence an hour before the review batch was cut, and its
    # record reaches the second computer before the batch's records do. The second computer
    # already keeps the doubtful field that the batch holds.
    withdrawal = stage.media.sequence(sequence, withdrawn=True)
    earlier = withdrawal.model_copy(update={"time": START - dt.timedelta(hours=1)})
    fields = stage.world.rows(_FIELD_COLUMNS)

    with PartitionWorld.open(tmp_path / "second computer") as second:
        with second.own.transaction() as connection:
            connection.executemany(_GIVE_FIELD, fields)
        second.arrive(earlier, *stage.scene.written())
        rows = second.rows(
            "SELECT held, json_extract(period, '$.end') = json_extract(period, '$.start')"
            " FROM held_field"
        )

    # The held field ends where it starts, since the batch never held the field (D-537).
    assert rows == [(0, 1)]


def test_a_second_withdrawal_of_the_same_sequence_keeps_the_first(stage: _Stage) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    # Two computers withdrew the sequence before either received the other's record.
    first = stage.media.sequence(sequence, withdrawn=True)
    second = stage.media.sequence(sequence, withdrawn=True)

    stage.arrive(first, second)

    # The first withdrawal in arrival order took the sequence out of annotation, so a batch
    # whose record arrives later closes at that time on every computer (D-537, D-694).
    kept = stage.world.rows("SELECT withdrawn_at, record FROM sequence_withdrawal")
    assert kept == [(to_column(first.time), str(first.identifier))]


def test_a_record_that_waits_or_that_the_arrival_refuses_changes_nothing(
    stage: _Stage,
) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    before = rows_digest(stage.world.own.connection)
    repair, withdrawal = stage.repair(sequence), stage.media.sequence(sequence, withdrawn=True)

    stage.world.outbox.append(repair, withdrawal)
    waiting = rows_digest(stage.world.own.connection)
    stage.world.arrive(repair, withdrawal, verdict=Verdict.NOT_COUNTED)

    assert waiting == before
    assert stage.repair_row(sequence) == []
    assert stage.held(offer.batch) == {str(sequence)}


def test_a_record_handed_twice_changes_nothing(stage: _Stage) -> None:
    offer = stage.scene.annotation_batch(sequences=2)
    first, second = offer.sequences
    repair, withdrawal = stage.repair(first), stage.media.sequence(second, withdrawn=True)
    stage.arrive(repair, withdrawal)
    before = database_digest(stage.world.own.connection)

    _hand_again(stage, repair)
    _hand_again(stage, withdrawal)

    assert database_digest(stage.world.own.connection) == before


def test_an_older_record_of_a_medium_that_arrives_later_changes_nothing(stage: _Stage) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    older = stage.file_back(sequence, FileState.AVAILABLE)
    stage.arrive(stage.repair(sequence))

    stage.arrive(older)

    # The later record keeps the medium's state, as D-371 orders two acts by their time.
    assert stage.repair_row(sequence) == [(1, None)]


def test_a_late_copy_of_the_damage_puts_no_sequence_back_in_repair(stage: _Stage) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    damage = stage.repair(sequence)
    restore = stage.file_back(sequence, FileState.AVAILABLE)
    # Greta's computer corrects the card's clock before the restore reaches it, so her record
    # repeats the damage with the damage's own time (UC-14 E19).
    copy = stage.media.copy_of(damage)

    stage.arrive(damage, restore, copy)

    assert stage.repair_row(sequence) == [(0, to_column(restore.time))]


def test_a_sequence_that_waits_for_a_photo_waits_on_while_the_photo_is_in_papelera(
    stage: _Stage,
) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    medium = stage.media.medium_of(sequence)
    stage.arrive(stage.repair(sequence))
    stage.arrive(stage.media.medium(medium, sequence, FileState.IN_THE_RECYCLE_BIN))
    waiting = stage.repair_row(sequence)
    decision = stage.media.named(
        medium, sequence, FileState.IN_THE_RECYCLE_BIN, NamedAct.DECIDED_AS_LOST
    )

    stage.arrive(decision)

    # Nobody answers the sequence before the coordinator decides on it (UC-16 E10.2).
    assert waiting == [(1, None)]
    assert stage.repair_row(sequence) == [(0, to_column(decision.time))]


def test_a_photo_back_from_papelera_ends_the_wait_of_its_sequence(stage: _Stage) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    medium = stage.media.medium_of(sequence)
    binned = stage.media.medium(medium, sequence, FileState.IN_THE_RECYCLE_BIN)
    repair = stage.media.named(
        medium, sequence, FileState.IN_THE_RECYCLE_BIN, NamedAct.SEQUENCE_TO_REPAIR
    )
    stage.arrive(binned, repair)
    waiting = stage.repair_row(sequence)
    restored = stage.media.named(medium, sequence, FileState.AVAILABLE, NamedAct.RESTORED_FROM_BIN)

    stage.arrive(restored)

    assert waiting == [(1, None)]
    assert stage.repair_row(sequence) == [(0, to_column(restored.time))]


def test_a_damaged_medium_moved_to_another_sequence_takes_the_repair_along(
    stage: _Stage,
) -> None:
    offer = stage.scene.annotation_batch(sequences=2)
    left, joined = offer.sequences
    medium = stage.media.medium_of(left)
    stage.arrive(stage.media.medium(medium, left, FileState.UNREADABLE))
    moved = stage.media.medium(medium, joined, FileState.UNREADABLE)

    stage.arrive(moved)

    assert stage.repair_row(left) == [(0, to_column(moved.time))]
    assert stage.repair_row(joined) == [(1, None)]


@pytest.mark.parametrize("state", [FileState.AVAILABLE, FileState.LOST])
def test_a_later_record_of_the_medium_that_arrives_before_the_repair_ends_it(
    stage: _Stage, state: FileState
) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    # An annotator sends the sequence to repair while her record waits on her computer. A
    # coordinator then restores or marks lost the same medium, and that record arrives first.
    repair = stage.repair(sequence)
    later = stage.file_back(sequence, state)

    stage.arrive(later, repair)

    # The later record holds the medium, as in Media's read model (D-371, D-694).
    assert stage.repair_row(sequence) == [(0, to_column(later.time))]
    assert stage.taken(stage.annotator(), offer)


def test_two_records_of_a_medium_at_one_instant_follow_the_order_of_their_identifiers(
    stage: _Stage,
) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    one, other = stage.repair(sequence), stage.repair(sequence)
    first, second = sorted(
        (one, other.model_copy(update={"time": one.time})), key=lambda made: str(made.identifier)
    )
    restore = {**second.body, "file_state": FileState.AVAILABLE.value}

    stage.arrive(second.model_copy(update={"body": restore}), first)

    # D-1091 orders two records of one instant by their identifiers, so the restore comes last.
    assert stage.repair_row(sequence) == [(0, to_column(first.time))]


def test_two_records_of_a_medium_within_one_millisecond_follow_their_times(
    stage: _Stage,
) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    medium, clock = stage.media.medium_of(sequence), stage.world.clock
    repair = medium_record(clock, medium, sequence, FileState.UNREADABLE)
    clock.advance(dt.timedelta(microseconds=1))
    restore = medium_record(clock, medium, sequence, FileState.AVAILABLE)
    # Both identifiers start with the same millisecond, and their random bits order them either
    # way. The restore takes the smaller one, so only its time can put it last.
    smaller, larger = sorted((repair.identifier, restore.identifier), key=str)

    stage.arrive(
        repair.model_copy(update={"identifier": larger}),
        restore.model_copy(update={"identifier": smaller}),
    )

    # D-371 orders two acts by their trusted times, which keep the microsecond.
    assert stage.repair_row(sequence) == [(0, to_column(restore.time))]


def test_records_that_neither_damage_nor_withdraw_set_nothing_aside(stage: _Stage) -> None:
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    unreadable = stage.repair(sequence)

    stage.arrive(
        stage.file_back(sequence, FileState.AVAILABLE),
        stage.media.sequence(sequence, withdrawn=False),
        unreadable.model_copy(update={"body": {"id": "not an identifier"}}),
    )

    kept = stage.world.rows(
        "SELECT 'repair' FROM sequence_repair"
        " UNION ALL SELECT 'withdrawal' FROM sequence_withdrawal"
    )
    assert kept == []
    # The available record stays, since an earlier unreadable record may still arrive (D-371).
    states = stage.world.rows("SELECT file_state FROM medium_file_state")
    assert states == [(FileState.AVAILABLE.value,)]
    assert stage.held(offer.batch) == {str(sequence)}


@pytest.mark.parametrize(
    ("key", "wrong"),
    [
        ("imported_at", "no time"),
        ("imported_at", "2030-13-01"),
        ("imported_at", 12),
        # Pydantic takes both texts for a time, and Python's reading of an ISO time refuses them.
        ("file_state_since", "1700000000"),
        ("file_state_since", "2030-01-07T09:30:00z"),
        # In UTC this instant falls before the year 1, which Python cannot write.
        ("file_state_since", "0001-01-01T00:00:00+05:00"),
    ],
)
def test_a_medium_whose_time_cannot_be_read_holds_no_later_record_back(
    stage: _Stage, key: str, wrong: JsonValue
) -> None:
    offer = stage.scene.annotation_batch(sequences=2)
    damaged, other = offer.sequences
    repair = stage.repair(damaged)
    unread = repair.model_copy(update={"body": {**repair.body, key: wrong}})

    stage.arrive(unread, stage.repair(other))

    assert (stage.repair_row(damaged), stage.repair_row(other)) == ([], [(1, None)])
    assert stage.world.rows("SELECT count(*) FROM medium_file_state") == [(1,)]


@pytest.mark.parametrize("lacking", ["card", "fingerprint"])
def test_a_medium_without_the_keys_that_tell_a_copy_holds_no_later_record_back(
    stage: _Stage, lacking: str
) -> None:
    # A record without a time is a copy or an import, which these two keys tell apart (D-370).
    offer = stage.scene.annotation_batch(sequences=1)
    (sequence,) = offer.sequences
    whole = stage.media.whole(stage.media.medium_of(sequence), sequence)
    body = {key: value for key, value in whole.body.items() if key != lacking}

    stage.arrive(whole.model_copy(update={"body": body}), stage.repair(sequence))

    assert stage.repair_row(sequence) == [(1, None)]
    assert stage.world.rows("SELECT count(*) FROM medium_file_state") == [(1,)]


def test_the_keys_that_annotation_reads_are_columns_of_medias_records() -> None:
    def columns(record_type: str, *names: str) -> set[str]:
        return {
            name
            for model in TABLES_OF[record_type]
            for name in names
            if isinstance(getattr(model, name, None), peewee.Field)
        }

    of_a_medium = {"id", "sequence", "card", "fingerprint", "imported_at"}
    of_a_medium |= {"file_state", "file_state_since"}
    assert columns("CardMedium", *of_a_medium) == of_a_medium
    assert columns("Sequence", "id", "withdrawn") == {"id", "withdrawn"}


@given(steps=st.lists(st.booleans(), max_size=12))
def test_a_repair_returns_at_the_record_that_ends_it_and_a_repeat_changes_nothing(
    steps: list[bool],
) -> None:
    state, expected = RepairState(), None
    for minute, in_repair in enumerate(steps):
        at = START + dt.timedelta(minutes=minute)
        if state.in_repair and not in_repair:
            expected = at
        following = state.after(in_repair=in_repair, at=at)
        assert following.after(in_repair=in_repair, at=at + dt.timedelta(seconds=1)) == following
        state = following

    assert state.in_repair is (steps[-1] if steps else False)
    assert state.returned_at == expected


def _repair_after(own: OwnFile, records: Sequence[Record]) -> list[tuple[object, ...]]:
    """Hand the records to the handler in the given order, on emptied tables, and read the repair.

    Args:
        own: Annotation's own file.
        records: The records, in the order in which they arrive.

    Returns:
        Each row of ``sequence_repair``, by sequence.
    """
    with own.transaction() as connection:
        connection.execute("DELETE FROM medium_file_state")
        connection.execute("DELETE FROM sequence_repair")
        handler = MediumRepairHandler(own)
        for minute, record in enumerate(records):
            arrived = arrival(record, minute)
            handler.handle(arrived.record, arrived.key)
        rows = connection.execute(
            "SELECT sequence, in_repair, returned_at FROM sequence_repair ORDER BY sequence"
        )
        return [tuple(row) for row in rows]


@given(
    steps=st.lists(
        st.tuples(
            st.sampled_from(_MEDIA),
            st.sampled_from(_SEQUENCES),
            st.sampled_from(_FILE_STATES),
            st.booleans(),
        ),
        min_size=1,
        max_size=8,
    ),
    data=st.data(),
)
def test_the_repair_is_the_same_in_whatever_order_the_records_of_the_media_arrive(
    steps: list[tuple[MediaId, SequenceId, FileState, bool]], data: st.DataObject
) -> None:
    clock, made = FakeClock(), []
    for medium, sequence, state, same_act in steps:
        # The records of one act share its time, and their identifiers order them (D-1091).
        clock.advance(dt.timedelta(0) if same_act else dt.timedelta(minutes=1))
        made.append(medium_record(clock, medium, sequence, state))
    shuffled = data.draw(st.permutations(made))

    with tempfile.TemporaryDirectory() as folder, open_own_file(Path(folder)) as own:
        in_time = _repair_after(own, made)
        out_of_time = _repair_after(own, shuffled)

    assert out_of_time == in_time
