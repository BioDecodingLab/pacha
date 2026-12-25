"""The subscriber writes the review queue beside each field's state (D-246, D-721, D-944, D-1085).

The annotators answer through the real service and their records land through the real bus, so
each entry is the one that every computer derives from the same records. The scene's batch asks
a list field and a count, so its sequence is Final once both fields are.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.consensus.draw import draw
from pacha.annotation.consensus.review_queue import ReviewQueue
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import AssignmentKind, FieldState, ReviewReason, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId, RecordId, TrackId
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import check_every_landing
from tests.support.clock import START
from tests.support.consensus import FakeExperts, FoundedBatch, Voter, VoteScene


@pytest.fixture
def experts() -> FakeExperts:
    """The people view's grants: one expert on hand from the start."""
    on_hand = FakeExperts()
    on_hand.grant(Role.EXPERT, START)
    return on_hand


@pytest.fixture
def scene(tmp_path: Path, experts: FakeExperts) -> Iterator[VoteScene]:
    """A founded organisation whose batch of one sequence its first annotator took."""
    with PartitionWorld.open(tmp_path / "world", experts=experts) as world:
        yield VoteScene.found(world)


@pytest.fixture
def unstaffed(tmp_path: Path) -> Iterator[tuple[VoteScene, FakeExperts]]:
    """An organisation with no active expert yet, and the grants that a test may add (D-273)."""
    nobody = FakeExperts()
    with PartitionWorld.open(tmp_path / "world", experts=nobody) as world:
        yield VoteScene.found(world), nobody


def _queue(scene: VoteScene) -> set[tuple[object, ...]]:
    rows = scene.world.rows(
        "SELECT f.field, q.reason, q.entered_queue_at, q.waiting FROM review_queue_entry q"
        " JOIN field_of_a_sequence f ON f.id = q.field_of_a_sequence"
    )
    return {tuple(row) for row in rows}


def _set_shares(scene: VoteScene, random_check: float, blank_audit: float) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE consensus_rule SET random_check_share = ?, blank_audit_share = ?",
            (random_check, blank_audit),
        )


def _answer(scene: VoteScene, voters: list[Voter], value: int = 0) -> None:
    for voter in voters:
        scene.answer(voter, scene.answers.values[value])
    scene.arrive_written()


def _voters(scene: VoteScene, count: int) -> list[Voter]:
    return [scene.first, *(scene.annotator() for _ in range(count - 1))]


def _arrival_of_flag(scene: VoteScene) -> str:
    ((stamp,),) = scene.world.rows(
        "SELECT o.arrived_at FROM observation o JOIN answer a ON a.id = o.id WHERE a.flagged = 1"
    )
    return str(stamp)


def _last_final(scene: VoteScene) -> str:
    ((stamp,),) = scene.world.rows("SELECT MAX(final_stamp) FROM field_of_a_sequence")
    return str(stamp)


def _last_final_record(scene: VoteScene) -> str:
    ((record,),) = scene.world.rows(
        "SELECT final_record FROM field_of_a_sequence ORDER BY final_stamp DESC, final_record DESC"
        " LIMIT 1"
    )
    return str(record)


def _both_fields(
    scene: VoteScene, reason: ReviewReason, entered: str, *, waiting: int
) -> set[tuple[object, ...]]:
    fields = (str(scene.answers.listed), str(scene.answers.number))
    return {(field, reason.value, entered, waiting) for field in fields}


def _add_version(
    scene: VoteScene,
    arrived: str,
    record: str,
    random_check: float,
    *,
    organisation: uuid.UUID | None = None,
) -> None:
    # A later version as the task that signs versions will keep it: the next number, with its
    # own shares and arrival, and out of force for the judge, which reads the version in force
    # now. Only the founding's version 1 is copied, so a test can add two versions in turn. A
    # given organisation makes it that organisation's version instead of the scene's.
    with scene.world.own.transaction() as connection:
        connection.execute(
            "CREATE TEMP TABLE copied AS SELECT * FROM consensus_rule WHERE number = 1"
        )
        connection.execute(
            "UPDATE copied SET id = ?, number = (SELECT MAX(number) + 1 FROM consensus_rule),"
            " arrived_at = ?, arrived_record = ?, random_check_share = ?,"
            " blank_audit_share = 0.0, organisation_ruled = NULL, replaces = id,"
            " organisation = COALESCE(?, organisation)",
            (
                str(uuid.uuid4()),
                arrived,
                record,
                random_check,
                None if organisation is None else str(organisation),
            ),
        )
        connection.execute("INSERT INTO consensus_rule SELECT * FROM copied")
        connection.execute("DROP TABLE copied")


@pytest.mark.parametrize("reason", [ReviewReason.FLAG, ReviewReason.SENSITIVE_SPECIES])
def test_a_field_made_final_under_the_waiver_waits_until_the_first_expert_answers(
    unstaffed: tuple[VoteScene, FakeExperts], reason: ReviewReason
) -> None:
    scene, experts = unstaffed
    _set_shares(scene, random_check=0.0, blank_audit=0.0)
    expert = scene.annotator(AssignmentKind.REVIEW)
    voters = _voters(scene, 4)
    if reason is ReviewReason.FLAG:
        scene.flag(scene.annotator())
    else:
        scene.make_species(sensitive=True)

    _answer(scene, voters)
    made, waiting = scene.field_row(), _queue(scene)
    # She joins a second after the arrival that made the field Final, and answers after that.
    joined = dt.datetime.fromisoformat(str(made["final_stamp"])) + dt.timedelta(seconds=1)
    experts.grant(Role.EXPERT, joined)
    _answer(scene, [expert])

    # D-251 and D-273: the field stays Final in the first expert's queue until she answers.
    assert (made["state"], made["final_under_waiver"]) == (FieldState.FINAL.value, 1)
    entry = (str(scene.answers.listed), reason.value, made["final_stamp"])
    assert waiting == {(*entry, 1)}
    assert _queue(scene) == {(*entry, 0)}


def test_a_flagged_field_that_an_expert_answered_waits_until_it_becomes_final(
    scene: VoteScene,
) -> None:
    # UC-06 V5: a field stays in the queue until it becomes Final, so a second expert and a review
    # batch cut from the queue still find it. The draws are off, since a random check that took the
    # field once it is Final would add a second row to the queue (D-1085).
    _set_shares(scene, random_check=0.0, blank_audit=0.0)
    expert = scene.annotator(AssignmentKind.REVIEW)
    scene.flag(scene.annotator())
    _answer(scene, [expert])
    listed = str(scene.answers.listed)
    flagged = _arrival_of_flag(scene)

    open_after_her = {row for row in _queue(scene) if row[0] == listed}
    _answer(scene, [scene.first])
    final_after_agreement = {row for row in _queue(scene) if row[0] == listed}

    entry = (listed, ReviewReason.FLAG.value, flagged)
    assert open_after_her == {(*entry, 1)}
    assert final_after_agreement == {(*entry, 0)}


def test_a_field_made_final_under_the_waiver_waits_while_no_expert_answers(
    unstaffed: tuple[VoteScene, FakeExperts],
) -> None:
    scene, _ = unstaffed
    _set_shares(scene, random_check=0.0, blank_audit=0.0)
    late = scene.annotator()
    scene.flag(scene.annotator())

    _answer(scene, _voters(scene, 4))
    made = scene.field_row()
    _answer(scene, [late])

    listed = str(scene.answers.listed)
    assert _queue(scene) == {(listed, ReviewReason.FLAG.value, made["final_stamp"], 1)}


def test_two_annotators_on_a_sensitive_species_send_it_to_the_experts(scene: VoteScene) -> None:
    voters = _voters(scene, 2)
    scene.make_species(sensitive=True)

    _answer(scene, voters[:1])
    alone = _queue(scene)
    _answer(scene, voters[1:])

    listed = str(scene.answers.listed)
    # The second species answer arrived last on the species field, whose count lands apart.
    ((second,),) = scene.world.rows(
        "SELECT MAX(o.arrived_at) FROM observation o"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.field = ?",
        listed,
    )
    assert alone == set()
    assert _queue(scene) == {(listed, ReviewReason.SENSITIVE_SPECIES.value, str(second), 1)}


# The draw of the random check and the blank sweep (D-721, D-277, D-1085, D-1095).


@pytest.mark.parametrize(("share", "drawn"), [(1.0, True), (0.0, False)])
def test_a_final_sequence_below_the_share_sends_each_field_to_the_random_check(
    scene: VoteScene, share: float, *, drawn: bool
) -> None:
    _set_shares(scene, random_check=share, blank_audit=0.0)

    _answer(scene, _voters(scene, 3))

    last = _last_final(scene)
    fields = (str(scene.answers.listed), str(scene.answers.number))
    expected = {(field, ReviewReason.RANDOM_CHECK.value, last, 1) for field in fields}
    assert _queue(scene) == (expected if drawn else set())


def test_a_sequence_with_an_open_field_stays_out_of_the_draw(scene: VoteScene) -> None:
    _set_shares(scene, random_check=1.0, blank_audit=1.0)

    # The three counts lie more than 10% apart, so the count stays Open beside a Final list.
    for voter, count in zip(_voters(scene, 3), ("1", "6", "11"), strict=True):
        scene.answer(voter, count=count)
    scene.arrive_written()

    assert (scene.state()[0], scene.state(count=True)[0]) == ("Final", "Open")
    assert _queue(scene) == set()


# The rows of a track that a counted removal ended leave the draw (UC-02 V7.4, D-1085).


def _open_animal(scene: VoteScene, number: int = 2) -> TrackId:
    # Another animal that she drew, whose list and count nobody answers.
    track = TrackId(uuid.uuid4())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, ?, 'animal', 'drawn', ?, NULL)",
            (str(track), number, str(scene.answers.sequence)),
        )
    for observation_field in (scene.answers.listed, scene.answers.number):
        scene.answers.give_row(observation_field, track, scene.answers.sequence)
    return track


def _removal(scene: VoteScene, track: TrackId, voter: Voter) -> Record:
    # The removal that her give writes for an animal left without boxes, through her assignment.
    made = scene.world.clock.now()
    return Record(
        identifier=RecordId(new_record_id(made)),
        type="RemovalRecord",
        version=1,
        author=voter.person,
        key=scene.arrived[-1].key,
        time=made,
        superseded_record=None,
        body={"removed": str(track), "removes": "Track", "assignment": str(voter.assignment)},
    )


def _entries_on(scene: VoteScene, track: TrackId) -> int:
    ((count,),) = scene.world.rows(
        "SELECT COUNT(*) FROM review_queue_entry q"
        " JOIN field_of_a_sequence f ON f.id = q.field_of_a_sequence WHERE f.track = ?",
        str(track),
    )
    return int(str(count))


def _ended_at(scene: VoteScene, track: TrackId) -> str:
    ((stamp,),) = scene.world.rows(
        "SELECT arrived_at FROM removal_record WHERE removed = ? AND arrived_at IS NOT NULL",
        str(track),
    )
    return str(stamp)


def test_an_ended_track_s_unanswered_rows_leave_the_sequence_drawn(scene: VoteScene) -> None:
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    ended = _open_animal(scene)
    scene.arrive([_removal(scene, ended, scene.first)])

    _answer(scene, _voters(scene, 3))

    # Nobody answers the ended animal's rows, so the draw reads only the list and the count.
    states = scene.world.rows("SELECT state FROM field_of_a_sequence WHERE track = ?", str(ended))
    assert states == [(FieldState.UNANNOTATED.value,)] * 2
    assert _queue(scene) == _both_fields(
        scene, ReviewReason.RANDOM_CHECK, _last_final(scene), waiting=1
    )


def test_a_removal_that_arrives_last_draws_the_sequence_at_its_arrival(scene: VoteScene) -> None:
    remover = scene.annotator()
    expert = scene.annotator(AssignmentKind.REVIEW)
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    ended = _open_animal(scene)
    _answer(scene, _voters(scene, 3))
    left_out = _queue(scene)
    # An expert agrees before the removal arrives, while no draw had taken the sequence.
    _answer(scene, [expert])

    scene.arrive([_removal(scene, ended, remover)])

    # The fields enter at the removal's arrival, so her earlier answer checks nothing (D-731).
    assert left_out == set()
    assert _queue(scene) == _both_fields(
        scene, ReviewReason.RANDOM_CHECK, _ended_at(scene, ended), waiting=1
    )


def test_the_latest_of_two_removals_draws_the_sequence_at_its_arrival(scene: VoteScene) -> None:
    removers = (scene.annotator(), scene.annotator())
    expert = scene.annotator(AssignmentKind.REVIEW)
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    second, third = _open_animal(scene, 2), _open_animal(scene, 3)
    _answer(scene, _voters(scene, 3))
    scene.arrive([_removal(scene, second, removers[0])])
    # The third animal still keeps the sequence out of the draw when the expert agrees.
    left_out = _queue(scene)
    _answer(scene, [expert])

    scene.arrive([_removal(scene, third, removers[1])])

    # Only the later removal ends the last animal that nobody answered, so both fields enter at
    # its arrival, and her answer before it checks nothing (D-731).
    ended = [dt.datetime.fromisoformat(_ended_at(scene, track)) for track in (second, third)]
    assert left_out == set()
    assert ended[0] < ended[1]
    assert _queue(scene) == _both_fields(
        scene, ReviewReason.RANDOM_CHECK, _ended_at(scene, third), waiting=1
    )


@pytest.mark.parametrize(("above", "drawn"), [(1e-9, True), (0.0, False)])
def test_a_removal_that_arrives_last_leaves_the_draw_hashing_the_last_final_arrival(
    scene: VoteScene, above: float, *, drawn: bool
) -> None:
    remover = scene.annotator()
    ended = _open_animal(scene)
    _answer(scene, _voters(scene, 3))
    stamp = dt.datetime.fromisoformat(_last_final(scene))
    _set_shares(scene, draw(scene.answers.sequence, 1, stamp) + above, blank_audit=0.0)

    scene.arrive([_removal(scene, ended, remover)])

    assert bool(_queue(scene)) is drawn


def test_a_waiting_removal_leaves_the_sequence_out_of_the_draw_until_it_arrives(
    scene: VoteScene,
) -> None:
    remover = scene.annotator()
    late = scene.annotator()
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    ended = _open_animal(scene)
    _answer(scene, _voters(scene, 3))
    removal = _removal(scene, ended, remover)
    scene.world.outbox.append(removal)
    # A later answer draws the sequence again while the removal waits for its notary stamp.
    scene.answer(late)
    scene.arrive([record for record in scene.unarrived() if record != removal])
    waiting = _queue(scene)

    scene.arrive([removal])

    # A waiting record has no place yet in the arrival order that every computer shares.
    assert waiting == set()
    assert _queue(scene) == _both_fields(
        scene, ReviewReason.RANDOM_CHECK, _ended_at(scene, ended), waiting=1
    )


def test_an_ended_track_s_rows_lose_their_drawn_entries_once_its_removal_arrives(
    scene: VoteScene,
) -> None:
    remover = scene.annotator()
    voters = _voters(scene, 3)
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    ended = _open_animal(scene)
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET state = 'Final', final_stamp = ?, final_record = ?,"
            " final_blank = 0 WHERE track = ?",
            (to_column(START), str(uuid.uuid4()), str(ended)),
        )
    removal = _removal(scene, ended, remover)
    scene.world.outbox.append(removal)
    for voter in voters:
        scene.answer(voter)
    scene.arrive([record for record in scene.unarrived() if record != removal])
    drawn = _entries_on(scene, ended)
    drawn_at = _last_final(scene)

    scene.arrive([removal])

    # While the removal waits, the draw reads the second animal's Final rows. Once it arrives,
    # nobody answers those rows, so they lose their entries, while the list and the count of
    # the first animal stayed Final and keep the draw's entries (D-731, D-1091).
    assert drawn == 2
    assert _entries_on(scene, ended) == 0
    assert _queue(scene) == _both_fields(scene, ReviewReason.RANDOM_CHECK, drawn_at, waiting=1)


def _other_waits(entries: set[tuple[object, ...]]) -> set[tuple[object, ...]]:
    drawn = ReviewReason.RANDOM_CHECK.value
    return {(field, reason, waiting) for field, reason, _, waiting in entries if reason != drawn}


def _draws_of(entries: set[tuple[object, ...]]) -> set[tuple[object, ...]]:
    # A field that five annotators left not Final also waits for the experts for that reason.
    return {entry for entry in entries if entry[1] == ReviewReason.RANDOM_CHECK.value}


def _entries(
    scene: VoteScene, entered: str, *, listed: int, number: int
) -> set[tuple[object, ...]]:
    # The random check's entries of the list and the count, each with its own wait.
    reason = ReviewReason.RANDOM_CHECK.value
    return {
        (str(scene.answers.listed), reason, entered, listed),
        (str(scene.answers.number), reason, entered, number),
    }


def test_a_drawn_field_that_stays_final_keeps_waiting_once_another_field_leaves_final(
    scene: VoteScene,
) -> None:
    # The later annotators take the batch first: a take refuses a batch with nothing left to answer.
    late = [scene.annotator() for _ in range(4)]
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 3))
    drawn = _queue(scene)
    drawn_at = _last_final(scene)

    _answer(scene, late, value=1)

    # D-731 and D-935: the count, still Final, waits for its expert; the reopened list waits no
    # more, and both keep the draw's arrival.
    assert drawn == _both_fields(scene, ReviewReason.RANDOM_CHECK, drawn_at, waiting=1)
    assert (scene.state()[0], scene.state(count=True)[0]) == ("Open", "Final")
    assert _draws_of(_queue(scene)) == _entries(scene, drawn_at, listed=0, number=1)
    listed = str(scene.answers.listed)
    assert _other_waits(_queue(scene)) == {(listed, ReviewReason.ANSWERS_DISAGREE.value, 1)}


def test_a_field_drawn_twice_keeps_its_second_draw_while_another_field_leaves_and_returns(
    scene: VoteScene,
) -> None:
    late = [scene.annotator() for _ in range(6)]
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 3))
    first = _last_final(scene)
    # One dissent reopens the list, and one more agreement makes it Final again.
    _answer(scene, late[:1], value=1)
    _answer(scene, late[1:2])
    second = _last_final(scene)
    # Five people counted 2, so three dissents reopen the count, and one more agreement ends that.
    for dissenting in late[2:5]:
        scene.answer(dissenting, count="9")
    scene.arrive_written()
    while_open = _queue(scene)
    _answer(scene, late[5:])
    third = _last_final(scene)

    # D-731 and D-935: the list stayed Final from the second draw on, so it waits from there while
    # the count is open, and the third draw gives a new entry to the count alone.
    reason = ReviewReason.RANDOM_CHECK.value
    listed, number = str(scene.answers.listed), str(scene.answers.number)
    assert first < second < third
    assert _draws_of(while_open) == {(listed, reason, second, 1), (number, reason, first, 0)}
    assert _draws_of(_queue(scene)) == {(listed, reason, second, 1), (number, reason, third, 1)}
    disagree = ReviewReason.ANSWERS_DISAGREE.value
    assert _other_waits(while_open) == {(number, disagree, 1)}
    assert _other_waits(_queue(scene)) == {(number, disagree, 0)}


def test_an_expert_s_answer_that_disputes_one_drawn_field_ends_the_wait_of_both(
    scene: VoteScene,
) -> None:
    expert = scene.annotator(AssignmentKind.REVIEW)
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 3))
    drawn_at = _last_final(scene)

    # She answers the list with the other value and gives the annotators' count.
    _answer(scene, [expert], value=1)

    # D-935: her answer checks both fields, and the list that it reopened keeps its entry. That
    # list then goes to another expert, so it also waits as «answers disagree» from the arrival of
    # her answer to it (UC-16 E6.1, D-943).
    ((answered_at,),) = scene.world.rows(
        "SELECT MAX(o.arrived_at) FROM observation o JOIN answer a ON a.id = o.id"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.field = ?",
        str(scene.answers.listed),
    )
    reopened = (str(scene.answers.listed), ReviewReason.ANSWERS_DISAGREE.value, answered_at, 1)
    assert (scene.state()[0], scene.state(count=True)[0]) == ("Open", "Final")
    assert _queue(scene) == _entries(scene, drawn_at, listed=0, number=0) | {reopened}


def test_an_expert_s_answer_after_the_draw_ends_the_wait_of_the_drawn_fields(
    scene: VoteScene,
) -> None:
    expert = scene.annotator(AssignmentKind.REVIEW)
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 3))
    drawn_at = _last_final(scene)

    _answer(scene, [expert])

    # Her agreeing answer leaves the arrival that made the fields Final as it was (D-731).
    assert _queue(scene) == _both_fields(scene, ReviewReason.RANDOM_CHECK, drawn_at, waiting=0)


def test_a_specialist_s_answer_after_the_draw_ends_the_wait_as_an_expert_s_does(
    scene: VoteScene,
) -> None:
    specialist = scene.annotator(AssignmentKind.REVIEW)
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 3))
    drawn_at = _last_final(scene)
    _answer(scene, [specialist])

    # An escalation gives her answers her own role, which this scene writes by hand (D-270).
    with scene.world.by_hand() as rows:
        rows.execute(
            "UPDATE answer SET author_role = ? WHERE author_role = ?",
            (Role.SPECIALIST.value, Role.EXPERT.value),
        )
    _draw_again(scene)

    assert _queue(scene) == _both_fields(scene, ReviewReason.RANDOM_CHECK, drawn_at, waiting=0)


@pytest.mark.parametrize(
    ("kind", "verdict"),
    [(AssignmentKind.ANNOTATION, Verdict.COUNTS), (AssignmentKind.REVIEW, Verdict.NOT_COUNTED)],
)
def test_an_annotator_s_later_answer_or_an_expert_s_that_does_not_count_leaves_the_wait(
    scene: VoteScene,
    monkeypatch: pytest.MonkeyPatch,
    kind: AssignmentKind,
    verdict: Verdict,
) -> None:
    late = scene.annotator(kind)
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    # The refusal starts a replay, which makes the rule of the founding record again (D-694).
    drawing = dataclasses.replace(DEFAULT_RULE, random_check_share=1.0, blank_audit_share=0.0)
    monkeypatch.setattr("pacha.annotation.subscriber.DEFAULT_RULE", drawing)
    _answer(scene, _voters(scene, 3))
    drawn_at = _last_final(scene)

    scene.answer(late)
    scene.arrive_written(verdict)

    assert _queue(scene) == _both_fields(scene, ReviewReason.RANDOM_CHECK, drawn_at, waiting=1)


def test_the_expert_s_answer_that_makes_the_sequence_final_leaves_its_draw_waiting(
    scene: VoteScene,
) -> None:
    expert = scene.annotator(AssignmentKind.REVIEW)
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 2))
    before = _queue(scene)

    _answer(scene, [expert])

    # Only an expert's answer that arrives after the draw's record checks the field (D-731).
    assert before == set()
    last = _last_final(scene)
    assert _queue(scene) == _both_fields(scene, ReviewReason.RANDOM_CHECK, last, waiting=1)


def test_a_second_expert_s_answer_after_the_draw_ends_the_wait_that_the_first_left(
    scene: VoteScene,
) -> None:
    first = scene.annotator(AssignmentKind.REVIEW)
    second = scene.annotator(AssignmentKind.REVIEW)
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 2))
    _answer(scene, [first])
    drawn_at = _last_final(scene)

    _answer(scene, [second])

    # The latest expert's answer decides the wait: the first made the fields Final and drew the
    # sequence, and the second, after the draw, checks both fields (D-731, D-935).
    assert _queue(scene) == _both_fields(scene, ReviewReason.RANDOM_CHECK, drawn_at, waiting=0)


def test_the_rule_keeps_an_entry_that_names_who_raised_it(scene: VoteScene) -> None:
    late = scene.annotator()
    scene.flag(scene.annotator())
    _answer(scene, _voters(scene, 3))
    ((field,),) = scene.world.rows(
        "SELECT id FROM field_of_a_sequence WHERE field = ?", str(scene.answers.listed)
    )
    doubt = (str(uuid.uuid4()), ReviewReason.DOUBTED_IN_AN_ANALYSIS.value, START.isoformat(), 1)
    raised = (*doubt, str(uuid.uuid4()), str(field))
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting, raised_by,"
            " field_of_a_sequence) VALUES (?, ?, ?, ?, ?, ?)",
            raised,
        )

    _answer(scene, [late])

    # An expert's doubt from an analysis comes from her own record, and it still waits while its
    # field is Open (A105, D-1014, D-731).
    kept = scene.world.rows(
        "SELECT id, reason, entered_queue_at, waiting, raised_by, field_of_a_sequence"
        " FROM review_queue_entry WHERE raised_by IS NOT NULL"
    )
    assert [tuple(row) for row in kept] == [raised]


def test_a_final_blank_below_the_blank_share_enters_the_blank_sweep(scene: VoteScene) -> None:
    scene.term_blank_and_animal()
    _set_shares(scene, random_check=0.0, blank_audit=1.0)

    _answer(scene, _voters(scene, 5))

    listed = str(scene.answers.listed)
    expected = (listed, ReviewReason.BLANK_DRAWN_FOR_THE_AUDIT.value, _last_final(scene), 1)
    assert _queue(scene) == {expected}


def test_a_drawn_blank_that_a_later_animal_answer_disputes_stays_in_the_blank_sweep(
    scene: VoteScene,
) -> None:
    scene.term_blank_and_animal()
    late = scene.annotator()
    _set_shares(scene, random_check=0.0, blank_audit=1.0)
    _answer(scene, _voters(scene, 5))
    drawn_at = _last_final(scene)

    _answer(scene, [late], value=1)

    # D-247 keeps a disputed blank Final as blank, so the blank sweep still waits for it (D-277).
    made = scene.field_row()
    assert (made["state"], made["disputed_blank"]) == (FieldState.FINAL.value, 1)
    listed = str(scene.answers.listed)
    expected = (listed, ReviewReason.BLANK_DRAWN_FOR_THE_AUDIT.value, drawn_at, 1)
    assert _queue(scene) == {expected}


@pytest.mark.parametrize(("above", "drawn"), [(1e-9, True), (0.0, False)])
def test_the_draw_hashes_the_sequence_the_version_and_the_last_final_arrival(
    scene: VoteScene, above: float, *, drawn: bool
) -> None:
    _answer(scene, _voters(scene, 3))
    stamp = dt.datetime.fromisoformat(_last_final(scene))
    # The founding gives version 1, which is in force at that arrival (D-1095).
    value = draw(scene.answers.sequence, 1, stamp)
    _set_shares(scene, random_check=value + above, blank_audit=0.0)

    _draw_again(scene)

    assert bool(_queue(scene)) is drawn


def test_a_draw_again_at_the_same_arrival_under_a_lower_share_leaves_no_entry(
    scene: VoteScene,
) -> None:
    # The draw at an arrival decides its own entries afresh, so the shares in force at that
    # arrival rewrite every field's drawn entries (D-1095).
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 3))
    drawn = _queue(scene)
    _set_shares(scene, random_check=0.0, blank_audit=0.0)

    _draw_again(scene)

    assert drawn
    assert _queue(scene) == set()


def test_a_version_that_arrives_later_leaves_the_draw_as_it_was(scene: VoteScene) -> None:
    _set_shares(scene, random_check=1.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 3))
    drawn = _queue(scene)
    later = dt.datetime.fromisoformat(_last_final(scene)) + dt.timedelta(minutes=1)
    _add_version(scene, later.isoformat(timespec="microseconds"), str(uuid.uuid4()), 0.0)

    _draw_again(scene)

    assert drawn
    assert _queue(scene) == drawn


@pytest.mark.parametrize(("above", "drawn"), [(1e-9, True), (0.0, False)])
def test_the_draw_reads_the_latest_version_that_arrived_before_the_last_final_arrival(
    scene: VoteScene, above: float, *, drawn: bool
) -> None:
    # Version 1, from the founding, draws nothing; version 2 arrived a second after it.
    _set_shares(scene, random_check=0.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 3))
    ((founded,),) = scene.world.rows("SELECT arrived_at FROM consensus_rule WHERE number = 1")
    second = dt.datetime.fromisoformat(str(founded)) + dt.timedelta(seconds=1)
    value = draw(scene.answers.sequence, 2, dt.datetime.fromisoformat(_last_final(scene)))
    _add_version(scene, second.isoformat(timespec="microseconds"), str(uuid.uuid4()), value + above)

    _draw_again(scene)

    # D-1095: the draw hashes version 2's number and compares with version 2's share.
    assert bool(_queue(scene)) is drawn


@pytest.mark.parametrize(("step", "drawn"), [(-1, True), (0, True), (1, False)])
def test_a_version_that_shares_the_last_final_stamp_counts_up_to_that_record(
    scene: VoteScene, step: int, *, drawn: bool
) -> None:
    # Records of one file share a stamp, and their identifiers order them (D-1091). A version is
    # in force from its own arrival (D-1095), as when its own record makes the last field Final.
    _set_shares(scene, random_check=0.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 3))
    record = uuid.UUID(int=uuid.UUID(_last_final_record(scene)).int + step)
    _add_version(scene, _last_final(scene), str(record), 1.0)

    _draw_again(scene)

    assert bool(_queue(scene)) is drawn


@pytest.mark.parametrize(
    ("second_share", "third_share", "drawn"), [(0.0, 1.0, True), (1.0, 0.0, False)]
)
def test_of_two_versions_in_one_file_the_later_record_decides_the_draw(
    scene: VoteScene, second_share: float, third_share: float, *, drawn: bool
) -> None:
    # A coordinator who signs versions 2 and 3 offline sends both in one file, so they share a
    # stamp and their records order them: version 3 is in force at every later arrival (D-1091,
    # D-1095). Version 2 lands first, so a draw that ordered by the stamp alone would read it.
    _set_shares(scene, random_check=0.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 3))
    ((founded,),) = scene.world.rows("SELECT arrived_at FROM consensus_rule WHERE number = 1")
    one_file = dt.datetime.fromisoformat(str(founded)) + dt.timedelta(seconds=1)
    stamp = one_file.isoformat(timespec="microseconds")
    _add_version(scene, stamp, str(uuid.UUID(int=2)), second_share)
    _add_version(scene, stamp, str(uuid.UUID(int=3)), third_share)

    _draw_again(scene)

    checks = _both_fields(scene, ReviewReason.RANDOM_CHECK, _last_final(scene), waiting=1)
    assert _queue(scene) == (checks if drawn else set())


def test_two_fields_made_final_by_one_file_draw_at_its_later_record(scene: VoteScene) -> None:
    # Version 1 draws nothing, and version 2, which draws everything, arrives with the later of
    # the two records that make the fields Final.
    _set_shares(scene, random_check=0.0, blank_audit=0.0)
    voters = _voters(scene, 3)
    _answer(scene, voters[:2])
    scene.answer(voters[2])
    third = scene.unarrived()
    scene.world.arrive_in_one_file(*third)
    scene.arrived.extend(third)
    # Records of one file share a stamp, and their identifiers order them (D-1091). The field
    # that the draw reads first takes the earlier record, so a draw that compared the stamps
    # alone would stop at that record and miss version 2.
    rows = scene.world.rows("SELECT id, final_stamp, final_record FROM field_of_a_sequence")
    fields = sorted(str(row[0]) for row in rows)
    earlier, later = sorted(str(row[2]) for row in rows)
    with scene.world.own.transaction() as connection:
        for field, record in zip(fields, (earlier, later), strict=True):
            connection.execute(
                "UPDATE field_of_a_sequence SET final_record = ? WHERE id = ?", (record, field)
            )
    _add_version(scene, _last_final(scene), later, 1.0)

    _draw_again(scene)

    assert len({row[1] for row in rows}) == 1
    drawn_at = _last_final(scene)
    assert _queue(scene) == _both_fields(scene, ReviewReason.RANDOM_CHECK, drawn_at, waiting=1)


def test_another_organisation_s_version_leaves_the_draw_as_it_was(scene: VoteScene) -> None:
    # Each organisation keeps its own rule (D-1098). This one's version 1 draws nothing, and
    # another organisation's version, which draws everything, arrives a second after it.
    _set_shares(scene, random_check=0.0, blank_audit=0.0)
    _answer(scene, _voters(scene, 3))
    ((founded,),) = scene.world.rows("SELECT arrived_at FROM consensus_rule WHERE number = 1")
    second = dt.datetime.fromisoformat(str(founded)) + dt.timedelta(seconds=1)
    arrived = second.isoformat(timespec="microseconds")
    _add_version(scene, arrived, str(uuid.uuid4()), 1.0, organisation=uuid.uuid4())

    _draw_again(scene)

    assert _queue(scene) == set()


def _draw_again(scene: VoteScene) -> None:
    rows = scene.world.rows("SELECT id FROM field_of_a_sequence")
    with scene.world.own.transaction() as connection:
        fields = [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in rows]
        ReviewQueue(connection).draw_sequences_of(fields)


# Every computer that holds the same records holds the same queue (C52 of D-1079, D-1091).


@pytest.mark.parametrize(
    ("staffed", "reasons"),
    [
        # An expert on hand: the flag holds the observation type Open, so nothing is drawn.
        (True, [(ReviewReason.FLAG, 1)]),
        # No expert: the type becomes Final under the waiver, and the draw takes the sequence.
        (
            False,
            [
                (ReviewReason.FLAG, 1),
                (ReviewReason.RANDOM_CHECK, 1),
                (ReviewReason.RANDOM_CHECK, 1),
            ],
        ),
    ],
)
def test_any_order_of_receiving_the_records_gives_the_same_queue(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    reasons: list[tuple[ReviewReason, int]],
    *,
    staffed: bool,
) -> None:
    # The founding's rule draws every Final sequence, so every landing compares drawn entries
    # and their arrival stamps too; each fresh file rebuilds the rule from the founding.
    drawing = dataclasses.replace(DEFAULT_RULE, random_check_share=1.0)
    monkeypatch.setattr("pacha.annotation.subscriber.DEFAULT_RULE", drawing)
    experts = FakeExperts()
    if staffed:
        experts.grant(Role.EXPERT, START)
    with PartitionWorld.open(tmp_path / "world", experts=experts) as world:
        batch = FoundedBatch.found(world)
        voters = [batch.take() for _ in range(5)]
        batch.arrive_waiting()
        batch.flag(voters[0], "Camina")
        for voter in voters[1:]:
            batch.answer(voter, "Animal", "Camina")
        batch.arrive_waiting()
        queued = world.rows("SELECT reason, waiting FROM review_queue_entry ORDER BY reason")
        history = world.history.arrivals
        records = [history[key].record for key in sorted(history)]

        check_every_landing(tmp_path, records, world)

    expected = sorted((reason.value, waiting) for reason, waiting in reasons)
    assert [tuple(row) for row in queued] == expected
