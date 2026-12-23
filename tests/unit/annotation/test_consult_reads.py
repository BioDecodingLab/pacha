"""Unit tests of ConsultRows, the reads of Annotation's own file behind Consult sequences.

Each test arranges the invented world of ``ConsultScene`` (three batches, eight sequences, three
queued fields), changes the rows that its rule reads with plain SQL, and asks one read (UC-52,
D-1057). The service tests of the queries check what the screens show; these tests check which
rows each read keeps and in which order.
"""

import datetime as dt
import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.consult_reads import ConsultRows
from pacha.shared_kernel.enumerations import (
    FieldProgress,
    FieldReaders,
    FieldState,
    MembershipEnd,
    NotCountedReason,
)
from pacha.shared_kernel.identifiers import AssignmentId, BatchId, MediaId, SequenceId, TrackId
from tests.support.consult_scene import ConsultScene

_WHEN = dt.datetime(2030, 2, 1, 8, 0, tzinfo=dt.UTC)


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[ConsultScene]:
    with ConsultScene.open(tmp_path) as opened:
        yield opened


def _sql(scene: ConsultScene, statement: str, *parameters: object) -> None:
    scene.world.own.connection.execute(statement, parameters)


def _reads(scene: ConsultScene) -> ConsultRows:
    return ConsultRows(scene.world.own.connection)


def test_an_entry_that_no_longer_waits_leaves_the_queue(scene: ConsultScene) -> None:
    before = _reads(scene).waiting_queue()
    _sql(
        scene,
        "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?",
        str(before[0].row),
    )

    after = _reads(scene).waiting_queue()

    assert {row.row for row in after} == {row.row for row in before[1:]}


def test_the_queue_lists_the_longest_waiting_entry_first(scene: ConsultScene) -> None:
    # The entries enter in the reverse order of their identifiers, so a list that follows the
    # identifiers instead of the time would come out the other way round.
    entries = scene.world.rows(
        "SELECT id, field_of_a_sequence FROM review_queue_entry WHERE waiting = 1 ORDER BY id"
    )
    for minute, (entry, _) in enumerate(reversed(entries)):
        _sql(
            scene,
            "UPDATE review_queue_entry SET entered_queue_at = ? WHERE id = ?",
            (_WHEN + dt.timedelta(minutes=minute)).isoformat(),
            str(entry),
        )

    listed = [str(row.row) for row in _reads(scene).waiting_queue()]

    assert listed == [str(row) for _, row in reversed(entries)]


def test_entries_that_entered_the_queue_together_list_in_the_order_of_their_identifiers(
    scene: ConsultScene,
) -> None:
    # The rows are written in one order and their identifiers run the other way, so a list in the
    # order of the rows would come out the other way round.
    entries = scene.world.rows(
        "SELECT rowid, field_of_a_sequence FROM review_queue_entry WHERE waiting = 1 ORDER BY rowid"
    )
    for place, (rowid, _) in enumerate(entries):
        _sql(
            scene,
            "UPDATE review_queue_entry SET id = ?, entered_queue_at = ? WHERE rowid = ?",
            str(uuid.UUID(int=len(entries) - place)),
            _WHEN.isoformat(),
            rowid,
        )

    listed = [str(row.row) for row in _reads(scene).waiting_queue()]

    assert listed == [str(row) for _, row in reversed(entries)]


@pytest.mark.parametrize(
    "ending",
    [
        "UPDATE batch SET state = 'Complete' WHERE id = ?",
        "UPDATE held_field SET held = 0 WHERE review_batch = ?",
    ],
)
def test_a_field_leaves_its_review_batch_when_the_batch_closes_or_lets_it_go(
    scene: ConsultScene, ending: str
) -> None:
    review = scene.assign.review.batch
    held = [row for row in _reads(scene).waiting_queue() if row.review_batch == review]
    assert len(held) == 2  # The scene holds two doubtful fields in its review batch.

    _sql(scene, ending, str(review))

    assert all(row.review_batch is None for row in _reads(scene).waiting_queue())


def test_an_answer_carries_its_batch_its_blindness_and_the_moment_its_reply_opened(
    scene: ConsultScene,
) -> None:
    answers = _reads(scene).answers_of(set(scene.sequences))
    plain, blind, opened, loose = answers[0], answers[1], answers[2], answers[3]
    assert {a.batch for a in answers} == {scene.assign.answered.batch}
    _sql(scene, "UPDATE answer SET not_blind = 1 WHERE id = ?", str(blind.answer))
    _sql(
        scene,
        "UPDATE answer SET reply_opened_at = ? WHERE id = ?",
        _WHEN.isoformat(),
        str(opened.answer),
    )
    _sql(scene, "UPDATE answer SET assignment = NULL WHERE id = ?", str(loose.answer))

    after = {a.answer: a for a in _reads(scene).answers_of(set(scene.sequences))}

    assert not after[plain.answer].not_blind
    assert after[blind.answer].not_blind
    assert after[opened.answer].reply_opened_at == _WHEN
    assert after[plain.answer].reply_opened_at is None
    assert (after[loose.answer].assignment, after[loose.answer].batch) == (None, None)
    assert after[plain.answer].batch == scene.assign.answered.batch


def test_an_answer_that_gives_a_number_carries_it(scene: ConsultScene) -> None:
    answers = _reads(scene).answers_of(set(scene.sequences))
    numbered, named = answers[0], answers[1]
    _sql(scene, "UPDATE observation SET number_value = 2.5 WHERE id = ?", str(numbered.answer))

    after = {a.answer: a for a in _reads(scene).answers_of(set(scene.sequences))}

    assert after[numbered.answer].number == pytest.approx(2.5)
    assert after[named.answer].number is None


def test_a_field_that_two_open_review_batches_hold_names_the_batch_with_the_smaller_code(
    scene: ConsultScene,
) -> None:
    # Several open review batches may hold one field (UC-06 V5), so the read names the one with the
    # smaller code, and every computer names the same. The codes swap within one scene, so neither
    # the order of the rows nor the order of the identifiers can pick the right batch twice.
    review, other = scene.assign.review.batch, scene.assign.fresh.batch
    held = next(row for row in _reads(scene).waiting_queue() if row.review_batch == review)
    _sql(
        scene,
        "INSERT INTO held_field (id, period, held, review_batch, field_of_a_sequence)"
        " VALUES (?, ?, 1, ?, ?)",
        str(uuid.UUID(int=1)),
        json.dumps({"start": _WHEN.isoformat(), "end": None}),
        str(other),
        str(held.row),
    )

    def named_with_the_smaller_code(smaller: BatchId, larger: BatchId) -> BatchId | None:
        _sql(scene, "UPDATE batch SET code = 'A-first' WHERE id = ?", str(smaller))
        _sql(scene, "UPDATE batch SET code = 'B-second' WHERE id = ?", str(larger))
        return {row.row: row.review_batch for row in _reads(scene).waiting_queue()}[held.row]

    assert named_with_the_smaller_code(other, review) == other
    assert named_with_the_smaller_code(review, other) == review


def test_a_discarded_answer_does_not_count_and_says_who_discarded_it(scene: ConsultScene) -> None:
    answers = _reads(scene).answers_of(set(scene.sequences))
    discarded, kept = answers[0], answers[1]
    assert discarded.counted
    _sql(
        scene,
        "INSERT INTO discard_discarded_answers (discard, answer) VALUES (?, ?)",
        str(uuid.uuid4()),
        str(discarded.answer),
    )

    after = {a.answer: a for a in _reads(scene).answers_of(set(scene.sequences))}

    assert not after[discarded.answer].counted
    assert after[discarded.answer].not_counted_reason == NotCountedReason.DISCARDED_BY_A_COORDINATOR
    assert after[kept.answer].counted
    assert after[kept.answer].not_counted_reason is None


def test_a_discarded_answer_keeps_the_reason_that_its_row_already_gave(scene: ConsultScene) -> None:
    answer = _reads(scene).answers_of(set(scene.sequences))[0]
    _sql(
        scene,
        "UPDATE answer SET counted = 0, not_counted_reason = ? WHERE id = ?",
        NotCountedReason.ASSIGNMENT_CLOSED.value,
        str(answer.answer),
    )
    _sql(
        scene,
        "INSERT INTO discard_discarded_answers (discard, answer) VALUES (?, ?)",
        str(uuid.uuid4()),
        str(answer.answer),
    )

    after = {a.answer: a for a in _reads(scene).answers_of(set(scene.sequences))}

    assert after[answer.answer].not_counted_reason == NotCountedReason.ASSIGNMENT_CLOSED.value


def test_a_sequence_whose_answers_were_all_replaced_carries_no_current_answer(
    scene: ConsultScene,
) -> None:
    first = scene.sequences[0]
    assert first in _reads(scene).answered_among(set(scene.sequences))
    _sql(
        scene,
        "UPDATE answer SET state = 'Superseded' WHERE id IN"
        " (SELECT id FROM observation WHERE sequence = ?)",
        str(first),
    )

    answered = _reads(scene).answered_among(set(scene.sequences))

    assert first not in answered
    assert answered == set(scene.assign.answered.sequences) - {first}


def test_a_sequence_is_identified_when_one_of_its_tracks_names_an_individual(
    scene: ConsultScene,
) -> None:
    named, unnamed = scene.sequences[0], scene.sequences[1]
    for sequence, individual in ((named, str(uuid.uuid4())), (unnamed, None)):
        _sql(
            scene,
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 1, 'animal', 'detected', ?, ?)",
            str(uuid.uuid4()),
            str(sequence),
            individual,
        )

    identified = _reads(scene).identified(set(scene.sequences))

    assert identified == {named}


def test_a_field_is_restricted_when_fewer_than_every_member_read_it(scene: ConsultScene) -> None:
    open_field, restricted = scene.assign.answered.fields[0], scene.assign.review.fields[0]
    _sql(
        scene,
        "UPDATE observation_field SET readers = ? WHERE id = ?",
        FieldReaders.COORDINATORS_ONLY.value,
        str(restricted),
    )

    found = _reads(scene).readers_of({open_field, restricted})

    assert found == {open_field: False, restricted: True}


def test_a_message_names_who_escalated_it_and_who_holds_the_escalation(
    scene: ConsultScene,
) -> None:
    sender, holder = scene.assign.wanda, scene.assign.iker
    escalation = AssignmentId(uuid.uuid4())
    _sql(
        scene,
        "INSERT INTO assignment (id, issued_at, kind, state, holder, assigned_by)"
        " VALUES (?, ?, 'review', 'Issued', ?, ?)",
        str(escalation),
        _WHEN.isoformat(),
        str(holder),
        str(sender),
    )
    _sql(
        scene,
        "UPDATE message SET escalation = ? WHERE id = ?",
        str(escalation),
        str(scene.messages[1]),
    )
    row = _reads(scene).fields_of({scene.sequences[0]})[0].row

    plain, escalated = _reads(scene).messages_of(row)

    assert (plain.escalated_from, plain.holder) == (None, None)
    assert (escalated.escalated_from, escalated.holder) == (sender, holder)


def test_the_messages_of_a_row_leave_out_those_of_another_animal_on_the_same_field(
    scene: ConsultScene,
) -> None:
    sequence = scene.sequences[0]
    first = _reads(scene).fields_of({sequence})[0]
    second = scene.add_animal(sequence, first.field, FieldState.OPEN, "other animal")

    of_first = _reads(scene).messages_of(first.row)
    of_second = _reads(scene).messages_of(second)

    assert [m.text for m in of_first] == ["a", "b"]
    assert [(m.text, m.field) for m in of_second] == [("other animal", first.field)]


def test_a_membership_says_whether_its_batch_is_still_open(scene: ConsultScene) -> None:
    ended, open_batch = scene.assign.answered.batch, scene.assign.fresh.batch
    _sql(scene, "UPDATE batch SET state = 'Complete' WHERE id = ?", str(ended))
    both = {*scene.assign.answered.sequences, *scene.assign.fresh.sequences}

    found = _reads(scene).memberships_of(both)

    assert {(m.batch, m.open_batch) for m in found} == {(ended, False), (open_batch, True)}


def _progress(scene: ConsultScene) -> tuple[FieldProgress, ...]:
    return _reads(scene).field_progress(scene.assign.answered.batch)


def _free(scene: ConsultScene, sequence: SequenceId, reason: MembershipEnd) -> None:
    _sql(
        scene,
        "UPDATE batch_membership SET held = 0, freed_because = ? WHERE batch = ? AND sequence = ?",
        reason.value,
        str(scene.assign.answered.batch),
        str(sequence),
    )


def test_an_annotation_batch_counts_the_sequences_it_holds_and_those_it_freed_as_complete(
    scene: ConsultScene,
) -> None:
    _, second, third = scene.assign.answered.sequences
    assert _progress(scene) == (FieldProgress.ANSWERED,)  # One Final, two Open.

    _free(scene, second, MembershipEnd.MOVED_OUT_BY_A_COORDINATOR)
    _free(scene, third, MembershipEnd.WITHDRAWN_FROM_ANNOTATION)
    assert _progress(scene) == (FieldProgress.DONE,)  # Only the Final one counts.

    _free(scene, second, MembershipEnd.COMPLETE)
    assert _progress(scene) == (FieldProgress.ANSWERED,)


def test_a_batch_that_holds_no_sequence_has_nothing_done_on_its_asked_fields(
    scene: ConsultScene,
) -> None:
    for sequence in scene.assign.answered.sequences:
        _free(scene, sequence, MembershipEnd.MOVED_OUT_BY_A_COORDINATOR)

    assert _progress(scene) == (FieldProgress.MISSING,)


def test_a_review_batch_counts_only_the_doubtful_fields_that_it_still_holds(
    scene: ConsultScene,
) -> None:
    review = scene.assign.review.batch
    assert _reads(scene).field_progress(review) == (FieldProgress.ANSWERED,)

    _sql(scene, "UPDATE held_field SET held = 0 WHERE review_batch = ?", str(review))

    assert not _reads(scene).field_progress(review)


def test_a_review_batch_lists_the_progress_of_its_fields_in_the_order_of_their_identifiers(
    scene: ConsultScene,
) -> None:
    review = scene.assign.review.batch
    held = scene.world.rows(
        "SELECT field_of_a_sequence FROM held_field WHERE review_batch = ? ORDER BY rowid",
        str(review),
    )
    (first,), (second,) = held
    # The field of the second row takes the smallest identifier, so a list that follows the rows
    # would put the Open field before the Final one.
    _sql(scene, "UPDATE field_of_a_sequence SET state = 'Open' WHERE id = ?", str(first))
    _sql(
        scene,
        "UPDATE field_of_a_sequence SET state = 'Final', field = ? WHERE id = ?",
        str(uuid.UUID(int=1)),
        str(second),
    )

    assert _reads(scene).field_progress(review) == (FieldProgress.DONE, FieldProgress.ANSWERED)


def test_the_memberships_of_a_sequence_come_oldest_first_and_say_whether_their_batch_holds_it(
    scene: ConsultScene,
) -> None:
    answered, fresh, review = (
        scene.assign.answered.batch,
        scene.assign.fresh.batch,
        scene.assign.review.batch,
    )
    sequence = scene.assign.answered.sequences[0]
    # The oldest membership gets the identifier that sorts last, so an order by identifier breaks.
    for number, batch, held, minute in ((1, fresh, True, 9), (2, review, False, 5)):
        _sql(
            scene,
            "INSERT INTO batch_membership (id, rank, period, held, freed_because, sequence, batch,"
            " freeing, arrived) VALUES (?, NULL, ?, ?, NULL, ?, ?, NULL, 1)",
            str(uuid.UUID(int=number)),
            json.dumps({"start": (_WHEN + dt.timedelta(minutes=minute)).isoformat(), "end": None}),
            int(held),
            str(sequence),
            str(batch),
        )
    _sql(
        scene,
        "UPDATE batch_membership SET period = ? WHERE sequence = ? AND batch = ?",
        json.dumps({"start": (_WHEN + dt.timedelta(minutes=7)).isoformat(), "end": None}),
        str(sequence),
        str(answered),
    )

    found = _reads(scene).memberships_of({sequence})

    assert [(m.batch, m.held) for m in found] == [(review, False), (answered, True), (fresh, True)]


def test_the_answers_of_a_sequence_come_in_the_order_they_were_given(scene: ConsultScene) -> None:
    sequence = scene.sequences[0]
    ids = [
        str(row[0])
        for row in scene.world.rows(
            "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id WHERE o.sequence = ?"
            " ORDER BY a.id",
            str(sequence),
        )
    ]
    # The last identifier answers first, so an order by identifier comes out reversed.
    for minute, answer in enumerate(reversed(ids)):
        _sql(
            scene,
            "UPDATE observation SET classification_timestamp = ? WHERE id = ?",
            (_WHEN + dt.timedelta(minutes=minute)).isoformat(),
            answer,
        )

    found = [str(answer.answer) for answer in _reads(scene).answers_of({sequence})]

    assert found == list(reversed(ids))
    assert len(ids) > 1


def test_the_boxes_of_a_medium_come_in_the_order_of_their_instants(scene: ConsultScene) -> None:
    sequence, medium = scene.sequences[0], MediaId(uuid.uuid4())
    track = TrackId(uuid.uuid4())
    _sql(
        scene,
        "INSERT INTO track (id, number, kind, origin, sequence, individual)"
        " VALUES (?, 1, 'animal', 'detected', ?, NULL)",
        str(track),
        str(sequence),
    )
    # The first identifier holds the last frame, so an order by identifier comes out reversed.
    for number, microseconds in ((1, 3_000_000), (2, 1_000_000), (3, 2_000_000)):
        _sql(
            scene,
            "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation, track)"
            " VALUES (?, '[0.1,0.1,0.2,0.2]', 'detected', NULL, ?, ?, ?, ?)",
            str(uuid.UUID(int=number)),
            microseconds,
            str(medium),
            str(uuid.uuid4()),
            str(track),
        )

    found = _reads(scene).boxes_of(sequence, ())

    assert [(str(box), found_track) for box, found_track in found[medium]] == [
        (str(uuid.UUID(int=number)), track) for number in (2, 3, 1)
    ]


def test_a_message_at_an_instant_of_a_clip_says_how_far_into_it_the_instant_lies(
    scene: ConsultScene,
) -> None:
    _sql(scene, "UPDATE message SET instant = 1500000 WHERE id = ?", str(scene.messages[0]))
    row = _reads(scene).fields_of({scene.sequences[0]})[0].row

    plain, clip = _reads(scene).messages_of(row)[::-1]

    assert (clip.instant, plain.instant) == (dt.timedelta(seconds=1.5), None)


def test_a_proposal_that_names_only_the_models_category_has_no_value(scene: ConsultScene) -> None:
    sequence = scene.sequences[1]
    row = scene.assign.row_of(sequence)
    proposal = uuid.uuid4()
    _sql(
        scene,
        "INSERT INTO observation (id, classification_method, classification_timestamp, arrived_at,"
        " number_value, sequence, field_of_a_sequence, named_individual)"
        " VALUES (?, 'machine', ?, NULL, NULL, ?, ?, NULL)",
        str(proposal),
        _WHEN.isoformat(),
        str(sequence),
        row,
    )
    _sql(
        scene,
        "INSERT INTO proposal (id, classification_probability, model_category, proposed_by,"
        " inference_run) VALUES (?, 0.4, 'bird', ?, ?)",
        str(proposal),
        str(uuid.uuid4()),
        str(uuid.uuid4()),
    )

    (found,) = _reads(scene).proposals_of({sequence})

    assert (found.value, found.category, found.confidence) == (None, "bird", 0.4)
