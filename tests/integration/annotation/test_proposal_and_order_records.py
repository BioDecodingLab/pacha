"""The records of an acceptance and of an answer's ordering, against the real SQLite file.

The tests run against the module's real SQLite file and the Rust check of a record file, with one
folder per test. Each shows that the author's computer and a computer that replays the arrived
records, in any order that files reach it, hold the same rows (UC-02 V5.3, V6.1, E12; QA-4,
C52 of D-1079, D-694).
"""

import datetime as dt
import json
import uuid
from pathlib import Path

import pytest

from pacha.annotation.domain import Answer
from pacha.shared_kernel.dtos import ProposalAcceptance
from pacha.shared_kernel.enumerations import AcceptanceScope
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import ModelId, PersonId
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import (
    check_every_landing,
    replayed_digest,
    write_and_check,
)
from tests.support.answers import AnswerScene, accepted_value
from tests.support.boxes import BoxScene
from tests.support.consensus import FoundedBatch
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test

_AN_HOUR = dt.timedelta(hours=1)


def _written(world: PartitionWorld, *, first: int = 0) -> list[Record]:
    return [record for act in world.outbox.appended[first:] for record in act]


def test_an_acceptance_leaves_in_a_signed_file_and_a_replay_rebuilds_the_same_rows(
    tmp_path: Path,
) -> None:
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        scene = AnswerScene.take(world)
        proposals = {
            scene.propose(scene.values[0], 0.9, ModelId(uuid.uuid4())),
            scene.propose(scene.values[0], 0.8, ModelId(uuid.uuid4())),
        }
        world.service.accept_proposals(
            scene.holder,
            scene.sequence,
            ProposalAcceptance(
                scope=AcceptanceScope.AGREED_VALUES, track=None, field=None, value=None, model=None
            ),
        )

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")
        records = _written(world)
        world.arrive(*records)
        accepted = {
            str(row[0]) for row in world.rows("SELECT proposal FROM answer_accepted_proposals")
        }
        live = database_digest(world.own.connection)
        replayed = replayed_digest(tmp_path / "replay", records, live=world)

    assert checked.verdict is FileVerdict.ACCEPTED
    assert "Answer" in {record.type for record in checked.waiting}
    assert accepted == proposals
    assert replayed == live


def test_a_replay_rebuilds_the_models_that_an_answer_saved_with_an_accepted_value_names(
    tmp_path: Path,
) -> None:
    """UC-02 V5.4: the row keeps the models of the first record, which a later version copies."""
    model = ModelId(uuid.uuid4())
    with PartitionWorld.open(tmp_path / "world") as world:
        scene = AnswerScene.take(world)
        scene.record(scene.answer(accepted_value(scene.listed, str(scene.values[0]), model)))
        records = _written(world)
        world.arrive(*records)
        kept = world.rows("SELECT accepted_from FROM answer WHERE accepted_proposal = 1")
        live = database_digest(world.own.connection)
        replayed = replayed_digest(tmp_path / "replay", records, live=world)

    assert [json.loads(str(row[0])) for row in kept] == [[str(model)]]
    assert replayed == live


def test_clearing_the_proposals_leaves_in_a_signed_file_and_a_replay_rebuilds_the_same_rows(
    tmp_path: Path,
) -> None:
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        scene = BoxScene.boxed(world)
        scene.answers.record()
        world.service.clear_proposals(scene.answers.holder, scene.answers.sequence)

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")
        world.arrive(*_written(world))
        # The scene's founding record arrived before the acts, so the history holds all of them.
        history = world.history.arrivals
        records = [history[key].record for key in sorted(history)]
        ended = {str(row[0]) for row in world.rows("SELECT removed FROM removal_record")}
        live = database_digest(world.own.connection)
        replayed = replayed_digest(tmp_path / "replay", records, live=world)

    assert checked.verdict is FileVerdict.ACCEPTED
    assert str(scene.answers.track) in ended
    assert replayed == live


def test_the_later_answer_stays_current_in_every_order_that_the_laptops_records_arrive(
    tmp_path: Path,
) -> None:
    """UC-02 E12: the laptop's answer, written offline, arrives after the desktop's answer."""
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        batch = FoundedBatch.found(world)
        voter = batch.take()
        batch.arrive_waiting()
        first, second = sorted(batch.kinds[1])[:2]
        before = len(world.outbox.appended)
        # Monday night, offline: she answers, and her computer marks the time of the answer.
        batch.answer(voter, first, "Camina")
        world.service.mark_time_estimated(voter.person, batch.sequence, batch.kinds[0])
        # Tuesday morning, on the desktop: she answers the same field again.
        world.clock.advance(_AN_HOUR)
        batch.answer(voter, second, "Camina")
        acts = world.outbox.appended
        laptop = [record for act in acts[before : before + 2] for record in act]
        desktop = [record for act in acts[before + 2 :] for record in act]
        # Her laptop connects at noon, so its records arrive after the desktop's.
        world.arrive(*desktop)
        world.arrive(*laptop)
        history = world.history.arrivals
        records = [history[key].record for key in sorted(history)]
        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")
        rows = world.rows(
            "SELECT a.state, a.time_estimated FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE f.field = ? ORDER BY o.classification_timestamp",
            str(batch.kinds[0]),
        )
        check_every_landing(tmp_path, records, world)

    assert checked.verdict is FileVerdict.ACCEPTED
    assert rows == [("Superseded", 1), ("Current", 0)]
    assert Answer.record_type in {record.type for record in laptop}


@pytest.mark.parametrize(
    "mark_first", [True, False], ids=["the mark arrives first", "the refused version arrives first"]
)
def test_a_refused_version_leaves_every_computer_with_the_same_rows_in_either_arrival_order(
    tmp_path: Path, *, mark_first: bool
) -> None:
    """The version that names the later answer copies her mark, and its refusal takes back none."""
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = FoundedBatch.found(world)
        voter = batch.take()
        batch.arrive_waiting()
        first, second = sorted(batch.kinds[1])[:2]
        batch.answer(voter, first, "Camina")
        world.service.mark_time_estimated(voter.person, batch.sequence, batch.kinds[0])
        world.clock.advance(_AN_HOUR)
        batch.answer(voter, second, "Camina")
        world.service.supersede_earlier_answer(voter.person, batch.sequence, batch.kinds[0])
        acts = world.outbox.appended
        laptop, marked, desktop, superseding = (acts[position] for position in range(-4, 0))
        assert superseding[-1].body["time_estimated"] is True
        world.arrive(*desktop)
        world.arrive(*laptop)
        if mark_first:
            world.arrive(*marked)
            world.arrive(*superseding, verdict=Verdict.NOT_COUNTED)
        else:
            world.arrive(*superseding, verdict=Verdict.NOT_COUNTED)
            world.arrive(*marked)
        records = [arrived.record for _, arrived in sorted(world.history.arrivals.items())]
        marks = world.rows(
            "SELECT a.time_estimated FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE f.field = ? ORDER BY o.classification_timestamp",
            str(batch.kinds[0]),
        )
        check_every_landing(tmp_path, records, world, refused=superseding)

    assert marks == [(1,), (0,)]


def test_a_version_from_another_person_leaves_every_computer_with_the_rows_of_her_records(
    tmp_path: Path,
) -> None:
    """Her answer keeps its author and value, whether the stranger's version lands first or last."""
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = FoundedBatch.found(world)
        voter = batch.take()
        batch.arrive_waiting()
        first, second = sorted(batch.kinds[1])[:2]
        before = len(world.outbox.appended)
        batch.answer(voter, first, "Camina")
        (hers,) = [
            record
            for act in world.outbox.appended[before:]
            for record in act
            if record.type == Answer.record_type and record.body["field"] == str(batch.kinds[0])
        ]
        # Another person writes a version of her answer that names her and another value.
        forged = hers.model_copy(
            update={
                "identifier": new_record_id(world.clock.now()),
                "author": PersonId(uuid.uuid4()),
                "superseded_record": hers.identifier,
                "body": {
                    **hers.body,
                    "values": [str(batch.kinds[1][second])],
                    "time_estimated": True,
                },
            }
        )
        world.arrive(forged)
        world.arrive(*(record for act in world.outbox.appended[before:] for record in act))
        records = [arrived.record for _, arrived in sorted(world.history.arrivals.items())]
        rows = world.rows(
            "SELECT a.classified_by, a.time_estimated, v.field_value FROM answer a"
            " JOIN observation_values v ON v.observation = a.id WHERE a.id = ?",
            str(hers.identifier),
        )
        check_every_landing(tmp_path, records, world)

    assert rows == [(str(voter.person), 0, str(batch.kinds[1][first]))]
