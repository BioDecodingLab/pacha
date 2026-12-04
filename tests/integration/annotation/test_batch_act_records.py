"""A coordinator's acts on batches against the real SQLite file, the bus and the record files.

The tests run the commands of UC-06 through the real outbox and subscriber, then check what
arrival does with the records: that a replay of the arrived records rebuilds the live rows in
every order the records may reach a computer (C52 of D-1079, D-694), that an act that lost on
arrival rebuilds as it lost, and that the records of an act leave in a signed record file that
the Rust check accepts (D-581, D-1046).
"""

import uuid
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.annotation.domain import BatchAssignment
from pacha.shared_kernel.enumerations import AnswerDisposition, ChangeKind, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.batch_acts import ActScene, batch_change
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test


def _check_every_order_of_the_last_act(folder: Path, world: PartitionWorld) -> None:
    # The records of one act share a file, and a file's records sort at random (D-1091), so a
    # replay that hands them in any order must rebuild the live rows. The earlier acts keep
    # their order, because the fields that the world seeds by hand would not survive a replay
    # from the middle (tests/support/annotation_records.py).
    *earlier, last = world.outbox.appended
    before = [record for act in earlier for record in act]
    digest = database_digest(world.own.connection)

    @settings(max_examples=12, deadline=None)
    @given(order=st.permutations(last))
    def check(order: list[Record]) -> None:
        fresh = folder / str(uuid.uuid4())
        assert replayed_digest(fresh, [*before, *order], live=world, one_file=last) == digest

    folder.mkdir()
    check()  # pylint: disable=no-value-for-parameter  # Hypothesis supplies the cases.


def test_a_cancellation_that_discards_rebuilds_in_any_order_of_the_acts_records(
    tmp_path: Path,
) -> None:
    """The cancellation, its closings and its discard rebuild the live rows, whatever the order."""
    with PartitionWorld.open(tmp_path / "live") as world:
        act = ActScene.taken(world, sequences=2, together=False)
        act.answer()
        world.service.cancel_batch(
            act.coordinator, act.offer.batch, "a faulty model", AnswerDisposition.DISCARD
        )
        act.together = True
        act.land()
        assert act.state()[0] == "Cancelled"
        assert world.rows("SELECT DISTINCT counted FROM answer") == [(0,)]

        _check_every_order_of_the_last_act(tmp_path / "orders", world)


def test_a_freeing_that_cancels_rebuilds_in_any_order_of_the_acts_records(tmp_path: Path) -> None:
    """The freeing, the ending of the batch and the closings rebuild the live rows, any order."""
    with PartitionWorld.open(tmp_path / "live") as world:
        act = ActScene.taken(world, sequences=2, together=False)
        world.service.free_unanswered_sequences(
            act.coordinator, act.offer.batch, "nobody came", warning_confirmed=True
        )
        act.together = True
        act.land()
        assert act.state()[0] == "Cancelled"
        assert world.rows("SELECT state FROM assignment") == [("Cancelled",)]

        _check_every_order_of_the_last_act(tmp_path / "orders", world)


def test_a_freeing_that_completes_an_assignment_rebuilds_as_it_completed(tmp_path: Path) -> None:
    """The narrowed coverage and the stamp of the completion rebuild alike on every computer."""
    with PartitionWorld.open(tmp_path / "live") as world:
        act = ActScene.taken(world, sequences=3, together=False)
        act.answer()
        world.service.free_unanswered_sequences(
            act.coordinator, act.offer.batch, "away", warning_confirmed=True
        )
        act.together = True
        act.land()
        assert world.rows("SELECT state FROM assignment") == [("Complete",)]

        _check_every_order_of_the_last_act(tmp_path / "orders", world)


def test_a_take_that_arrived_after_a_freeing_rebuilds_as_the_freeing_narrowed_it(
    tmp_path: Path,
) -> None:
    """The take waited in her outbox while the freeing arrived, and a replay narrows it alike."""
    with PartitionWorld.open(tmp_path / "live") as world:
        act = ActScene.taken(world, sequences=3, together=False)
        act.answer()
        person = act.scene.person("second annotator", Role.ANNOTATOR)
        written = len(world.outbox.appended)
        world.service.take_batch(person, act.offer.batch)
        world.service.free_unanswered_sequences(
            act.coordinator, act.offer.batch, "away", warning_confirmed=True
        )
        act.land(written + 1)
        act.land(written)
        first = act.offer.sequences[0]
        (column,) = world.rows(
            "SELECT b.covered_sequences FROM batch_assignment b JOIN assignment a ON a.id = b.id"
            " WHERE a.holder = ?",
            str(person),
        )[0]
        assert BatchAssignment.read_column(str(column))[0] == {first}

        # The records reach a replay in arrival order: the freeing first, then the take.
        *earlier, take, freeing = world.outbox.appended
        records = [record for appended in (*earlier, freeing, take) for record in appended]
        replayed = replayed_digest(tmp_path / "replay", records, live=world)
        assert replayed == database_digest(world.own.connection)


def test_a_split_rebuilds_in_any_order_of_the_acts_records(tmp_path: Path) -> None:
    """A split's new batches, memberships and deletion rebuild the live rows in any order."""
    with PartitionWorld.open(tmp_path / "live") as world:
        act = ActScene.cut(world, sequences=3, together=False)
        lock = act.lock()
        first, second = act.offer.sequences[:1], act.offer.sequences[1:]
        change = batch_change(ChangeKind.SPLIT, (act.offer.batch,), parts=(first, second))
        world.service.change_batch(act.coordinator, lock, change)
        act.together = True
        act.land()
        assert len(act.open_batches()) == 2

        _check_every_order_of_the_last_act(tmp_path / "orders", world)


def test_a_freeing_that_lost_rebuilds_as_it_lost(tmp_path: Path) -> None:
    """The answer reached the store first, so the freeing frees nothing, on every computer."""
    with PartitionWorld.open(tmp_path / "live") as world:
        act = ActScene.taken(world, together=False)
        answered = act.free_while_an_answer_is_in_flight()
        world.arrive(*answered)
        act.land()
        assert act.held() == set(act.offer.sequences)
        *earlier, freeing = world.outbox.appended
        records = [*(r for a in earlier for r in a), *answered, *freeing]

        replayed = replayed_digest(tmp_path / "replay", records, live=world)
        assert replayed == database_digest(world.own.connection)


def test_a_split_that_lost_to_a_take_out_rebuilds_as_it_lost(tmp_path: Path) -> None:
    """The take-out reached the store first, so the split changes nothing, on every computer."""
    with PartitionWorld.open(tmp_path / "live") as world:
        act = ActScene.cut(world, sequences=4, together=False)
        lock = act.lock()
        out, *kept = act.offer.sequences
        take_out = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=(out,), reason="a wrong card"
        )
        split = batch_change(
            ChangeKind.SPLIT, (act.offer.batch,), parts=((out, kept[0]), tuple(kept[1:]))
        )
        world.service.change_batch(act.coordinator, lock, take_out)
        world.service.change_batch(act.coordinator, lock, split)
        act.land()
        assert act.held() == set(kept)
        assert len(act.open_batches()) == 1
        records = [record for appended in world.outbox.appended for record in appended]

        replayed = replayed_digest(tmp_path / "replay", records, live=world)
        assert replayed == database_digest(world.own.connection)


def test_the_records_of_an_act_leave_in_a_signed_file_that_the_rust_check_accepts(
    tmp_path: Path,
) -> None:
    """A cancellation's three kinds of record travel in one signed file (D-581, D-1046)."""
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        act = ActScene.taken(world)
        act.answer()
        other = act.scene.person("second coordinator", Role.COORDINATOR)
        world.service.cancel_batch(other, act.offer.batch, "wrong cut", AnswerDisposition.DISCARD)

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.lines == checked.waiting
    types = {record.type for record in checked.waiting}
    assert {"AnnotationBatch", "Cancellation", "Discard"} <= types
    ending = [
        r for r in checked.waiting if r.type == "AnnotationBatch" and "cancel_reason" in r.body
    ]
    assert [r.superseded_record is not None for r in ending] == [True]
