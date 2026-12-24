"""Unit tests of a sequence withdrawn from annotation, which the run after an import skips.

Media withdraws a sequence when a coordinator marks one of its media lost and chooses to
withdraw it, or when its last medium is lost; it writes the sequence's Sequence record again
with ``withdrawn`` set (D-302; UC-14 E13.2). That record is no signal that an import ended (IR1
in docs/design/models-and-datasets.md). Each test arranges the records in its own folder, over
the real SQLite file of Models and datasets, and acts through the bus and ``start_owed``.
"""

import functools
import json
import logging
from collections.abc import Callable

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.models.run_bodies import InferenceRunBody
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import ComputerKeyId, SequenceId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.bus import arrival
from tests.support.classification import (
    KEY,
    OTHER_KEY,
    ModelsWorld,
    add_current_detector,
    card_records,
)


def _sequence_record(
    world: ModelsWorld, sequence: SequenceId, withdrawn: int, key: ComputerKeyId = KEY
) -> Record:
    return world.record("Sequence", {"id": str(sequence), "withdrawn": withdrawn}, key=key)


def _withdraw_here(world: ModelsWorld, sequence: SequenceId) -> None:
    world.outbox.append(_sequence_record(world, sequence, 1))


def _withdraw_elsewhere(world: ModelsWorld, sequence: SequenceId) -> None:
    world.land([_sequence_record(world, sequence, 1, OTHER_KEY)], minute=2)


def _keep_a_detector(world: ModelsWorld) -> None:
    # No record of the test gives the detector, so it comes back at every replay (C52 of D-1079).
    add_current_detector(world.own)
    world.history.at_replay = functools.partial(add_current_detector, world.own)


_WITHDRAWALS = pytest.mark.parametrize(
    "withdraw", [_withdraw_here, _withdraw_elsewhere], ids=["here", "elsewhere"]
)


def _runs(world: ModelsWorld) -> list[InferenceRunBody]:
    return [
        InferenceRunBody.model_validate_json(json.dumps(record.body))
        for record in world.made("InferenceRun")
    ]


def _owed(world: ModelsWorld) -> list[tuple[object, ...]]:
    return world.own.connection.execute(
        "SELECT sequence, taken FROM classification_owed ORDER BY sequence"
    ).fetchall()


def _withdrawn(world: ModelsWorld) -> list[tuple[object, ...]]:
    return world.own.connection.execute(
        "SELECT record, sequence FROM withdrawn_sequence ORDER BY record"
    ).fetchall()


def test_a_record_that_withdraws_a_sequence_owes_it_no_run(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        add_current_detector(world.own)
        imported = card_records(world, [2], key=OTHER_KEY)
        world.land(imported.records, minute=1)

        _withdraw_here(world, imported.sequences[0])
        started = world.classifications.start_owed()

        assert not started
        assert not world.fake_worker.submitted
        assert not world.tasks()
        assert not _owed(world)


def test_a_withdrawn_sequence_alone_makes_no_look_wait_for_the_weights(
    tmp_path_factory: pytest.TempPathFactory, caplog: pytest.LogCaptureFixture
) -> None:
    # Its mark stays for good, so each look would tell of a wait that no run has (D-302).
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        add_current_detector(world.own)
        world.files.weights.clear()
        imported = world.import_here([1])
        _withdraw_here(world, imported.sequences[0])

        with caplog.at_level(logging.INFO, logger="pacha.models.classification"):
            world.classifications.start_owed()

        assert not caplog.records


def test_a_sequence_record_that_keeps_its_sequence_in_annotation_still_owes_a_run(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        add_current_detector(world.own)
        imported = card_records(world, [2], key=OTHER_KEY)
        world.land(imported.records, minute=1)

        world.outbox.append(_sequence_record(world, imported.sequences[0], 0))
        started = world.classifications.start_owed()

        (run,) = _runs(world)
        assert len(started) == 1
        assert run.sent_sequences == (imported.sequences[0],)


@_WITHDRAWALS
def test_an_owed_sequence_withdrawn_before_its_run_is_sent_to_none(
    tmp_path_factory: pytest.TempPathFactory,
    withdraw: Callable[[ModelsWorld, SequenceId], None],
) -> None:
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        add_current_detector(world.own)
        imported = world.import_here([2, 1])
        withdraw(world, imported.sequences[0])

        started = world.classifications.start_owed()

        (sheet,) = world.fake_worker.submitted
        (run,) = _runs(world)
        assert len(started) == 1
        assert run.sent_sequences == (imported.sequences[1],)
        assert len(sheet.media_paths) == 1


@_WITHDRAWALS
def test_a_card_whose_every_sequence_is_withdrawn_gets_no_run(
    tmp_path_factory: pytest.TempPathFactory,
    withdraw: Callable[[ModelsWorld, SequenceId], None],
) -> None:
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        add_current_detector(world.own)
        imported = world.import_here([1, 2])
        for sequence in imported.sequences:
            withdraw(world, sequence)

        started = world.classifications.start_owed()

        assert not started
        assert not world.fake_worker.submitted
        assert not world.tasks()


def test_a_withdrawal_handed_twice_changes_no_row(tmp_path_factory: pytest.TempPathFactory) -> None:
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        add_current_detector(world.own)
        imported = world.import_here([1, 1])
        _withdraw_here(world, imported.sequences[0])
        before = database_digest(world.own.connection)

        world.outbox.bus.hand_on_waiting(world.outbox.waiting.made)

        assert database_digest(world.own.connection) == before


def test_a_withdrawal_that_arrives_after_its_waiting_handing_changes_no_row(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        add_current_detector(world.own)
        imported = world.import_here([1, 1])
        _withdraw_here(world, imported.sequences[0])
        owed, withdrawn = _owed(world), _withdrawn(world)

        world.land(world.outbox.waiting.made, minute=3)
        world.outbox.bus.catch_up()

        assert (_owed(world), _withdrawn(world)) == (owed, withdrawn)
        assert [row[1] for row in withdrawn] == [str(imported.sequences[0])]


def test_a_refused_withdrawal_leaves_its_sequence_owed(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        _keep_a_detector(world)
        imported = world.import_here([1, 1])
        withdrawal = _sequence_record(world, imported.sequences[0], 1)
        world.outbox.append(withdrawal)

        # The arrival check refuses the record, so the sequence stays in annotation (D-370).
        world.history.land(arrival(withdrawal, 3, Verdict.NOT_COUNTED))
        world.outbox.bus.catch_up()
        started = world.classifications.start_owed()

        (run,) = _runs(world)
        assert len(started) == 1
        assert set(run.sent_sequences) == set(imported.sequences)
        assert not _withdrawn(world)


def test_a_refused_withdrawal_keeps_another_computers_withdrawal_of_its_sequence(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        _keep_a_detector(world)
        imported = world.import_here([1, 1])
        withdrawal = _sequence_record(world, imported.sequences[0], 1)
        world.outbox.append(withdrawal)
        _withdraw_elsewhere(world, imported.sequences[0])

        # Two computers withdrew the sequence before they synchronised, and the arrival check
        # refuses only this computer's record. The other withdrawal still counts, so the
        # sequence stays out of annotation and out of the run (D-302, D-370).
        world.history.land(arrival(withdrawal, 3, Verdict.NOT_COUNTED))
        world.outbox.bus.catch_up()
        started = world.classifications.start_owed()

        (run,) = _runs(world)
        assert len(started) == 1
        assert run.sent_sequences == (imported.sequences[1],)
        assert [row[1] for row in _withdrawn(world)] == [str(imported.sequences[0])]


def test_a_replay_drops_the_withdrawal_of_a_record_taken_back(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        imported = world.import_here([1, 1])
        withdrawal = _sequence_record(world, imported.sequences[0], 1)
        world.outbox.append(withdrawal)
        world.outbox.retract([withdrawal])
        other = card_records(world, [1], key=OTHER_KEY)
        world.land(other.records[1:], minute=5)

        # A record that lands before the checkpoint makes the subscriber clear its derived rows
        # and replay the records that remain (D-694). The replay would clear a detector arranged
        # without its records, so the test arranges it afterwards.
        world.land(other.records[:1], minute=1)
        add_current_detector(world.own)
        started = world.classifications.start_owed()

        (run,) = _runs(world)
        assert len(started) == 1
        assert set(run.sent_sequences) == set(imported.sequences)


def test_a_replaced_file_keeps_a_withdrawal_that_arrived_before_the_import_did(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        imported = world.import_here([1, 1])
        _withdraw_elsewhere(world, imported.sequences[0])

        # The replay hands the arrived withdrawal before the import's records, which still
        # wait, so the import marks the withdrawn sequence owed again (S2 of D-1061).
        with world.replaced_file() as (own, classifications, worker):
            add_current_detector(own)
            started = classifications.start_owed()

        (sheet,) = worker.submitted
        assert len(started) == 1
        assert len(sheet.media_paths) == 1
        assert sheet.subject == str(started[0])


@settings(max_examples=20, deadline=None)
@given(
    sequences=st.lists(st.tuples(st.integers(1, 3), st.booleans()), min_size=1, max_size=4),
    withdraw=st.sampled_from([_withdraw_here, _withdraw_elsewhere]),
)
def test_a_run_sends_exactly_the_sequences_that_stay_in_annotation(
    tmp_path_factory: pytest.TempPathFactory,
    sequences: list[tuple[int, bool]],
    withdraw: Callable[[ModelsWorld, SequenceId], None],
) -> None:
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        add_current_detector(world.own)
        imported = world.import_here([size for size, _ in sequences])
        kept = set(imported.sequences)
        for sequence, (_, withdrawn) in zip(imported.sequences, sequences, strict=True):
            if withdrawn:
                withdraw(world, sequence)
                kept.discard(sequence)

        started = world.classifications.start_owed()

        sent = {sequence for run in _runs(world) for sequence in run.sent_sequences}
        assert sent == kept
        assert len(started) == (1 if kept else 0)
