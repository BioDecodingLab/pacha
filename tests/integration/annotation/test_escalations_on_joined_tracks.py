"""An escalation or a review batch that holds a joined track's field holds the animal (UC-19).

Each scene joins the track J, which the second person drew, to the track S, which the first person
drew before. An escalation may name the fields of both. It then holds the animal's field once, and
every computer keeps the same rows, whatever arrived first (D-694).
"""

import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Literal

import pytest

from pacha.annotation.assignment_reports import AssignmentReads
from pacha.annotation.batch_changes import BatchChangeReads
from pacha.annotation.escalation_records import held_fields
from pacha.annotation.review_reads import ReviewReads
from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import AssignmentState, NoticeKind, ReviewReason, Role
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    PersonId,
    TrackId,
)
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.views import AssignmentView, OwnerFile
from tests.support.animals_apart import (
    APART,
    CLOSE,
    AnimalsApart,
    digests_of,
    draw_apart,
    escalation_of,
    land_escalation,
    new_person,
    redraw_to_match,
    sign_overlap,
    value_of,
)
from tests.support.annotation import KEY
from tests.support.clock import START
from tests.support.scenario_worlds import ShellBeside

IN_AN_ANALYSIS = Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=None)


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[AnimalsApart]:
    """Give four people on four computers."""
    with AnimalsApart.open(tmp_path, people=4) as scene:
        yield scene


def _rows_of(scene: AnimalsApart, escalation: AssignmentId) -> set[tuple[object, ...]]:
    """Read the field on which each row of an escalation counts, and the other field it names."""
    statement = (
        "SELECT field_of_a_sequence, named_field FROM escalation_escalated_fields"
        " WHERE escalation = ?"
    )
    return set(scene.computers[0].rows(statement, str(escalation)))


def _held(scene: AnimalsApart, escalation: AssignmentId) -> set[str]:
    connection = scene.computers[0].own.connection
    return {field for _, field, *_ in held_fields(connection, escalation=str(escalation))}


def _state_of(scene: AnimalsApart, assignment: AssignmentId) -> object:
    ((state,),) = scene.computers[0].rows(
        "SELECT state FROM assignment WHERE id = ?", str(assignment)
    )
    return state


def _drawn_so_that_s_has(
    scene: AnimalsApart, field: Literal["the higher type", "the lower behaviour"]
) -> tuple[TrackId, TrackId, int]:
    """Let two people draw S and J, whose identifiers would otherwise fall in any order.

    Args:
        scene: The scene.
        field: Which field of S gets the higher or the lower identifier of the two.

    Returns:
        The track S, the track J and the place of the author of S.
    """
    authors = {scene.box(0, APART): 0, scene.box(1): 1}
    behaviour = field == "the lower behaviour"
    stays, joined = sorted(
        authors,
        key=lambda track: str(scene.field(track, behaviour=behaviour)),
        reverse=not behaviour,
    )
    # The track that arrives first stays.
    scene.land_act_of(authors[stays])
    scene.land_act_of(authors[joined])
    return stays, joined, authors[stays]


def _match(scene: AnimalsApart, stays: TrackId, author: int) -> None:
    """Let the author of S redraw her box close to the one of J, so that J joins S."""
    scene.pass_a_minute()
    scene.box(author, CLOSE if author == 0 else 0.11, track=stays)
    scene.exchange()
    assert scene.animals() == [stays]


def _send_later(scene: AnimalsApart, record: Record) -> list[Record]:
    """Let a record wait on the fourth person's computer, and keep it from the others."""
    scene.computers[3].outbox.append(record)
    (act,) = scene.withhold(3)
    return act


@pytest.mark.parametrize("first", ["S", "J"])
def test_an_escalation_of_both_animals_that_arrives_after_the_match_loses_no_field(
    scene: AnimalsApart, first: str
) -> None:
    stays, joined = draw_apart(scene)
    fields = [scene.field(stays), scene.field(joined)]
    record = escalation_of(scene, *(fields if first == "S" else reversed(fields)))
    escalation = AssignmentId(record.identifier)
    # Her computer writes the rows before the match, and the other three after it.
    waiting = _send_later(scene, record)
    redraw_to_match(scene, stays)

    scene.land(waiting)
    matched, held = _rows_of(scene, escalation), _held(scene, escalation)
    digests = digests_of(scene)
    sign_overlap(scene, 0.95)

    assert matched == {(str(field), None) for field in fields}
    assert held == {str(scene.field(stays))}
    assert len(digests) == 1
    # The specialist holds both animals again once the tracks part.
    assert _held(scene, escalation) == {str(field) for field in fields}
    assert len(digests_of(scene)) == 1


def test_an_escalation_of_a_joined_track_takes_the_place_of_no_other_escalation(
    scene: AnimalsApart,
) -> None:
    stays, joined, third = scene.box(0), scene.box(1, APART), scene.box(2, 0.4)
    scene.exchange()
    for who, track in ((1, joined), (2, third)):
        scene.pass_a_minute()
        scene.box(who, track=track)
        scene.exchange()
    lowest, highest = sorted((scene.field(joined), scene.field(third)), key=str)

    of_the_highest = land_escalation(scene, highest)[1]
    of_the_lowest = land_escalation(scene, lowest)[1]

    # The lowest identifier takes the animal's field among the fields of one escalation alone.
    animal = str(scene.field(stays))
    assert _rows_of(scene, of_the_highest) == {(animal, str(highest))}
    assert _rows_of(scene, of_the_lowest) == {(animal, str(lowest))}


@pytest.mark.parametrize("joins_first", ["the lowest", "the highest"])
def test_of_two_joined_fields_the_lowest_one_takes_the_animals_field_whichever_joined_first(
    scene: AnimalsApart, joins_first: str
) -> None:
    stays = scene.box(0, APART)
    # Each of the other two tracks has its author and the share of her box.
    others = {scene.box(1): (1, 1.0), scene.box(2, 0.4): (2, 0.4)}
    scene.exchange()
    in_order = sorted(others, key=lambda track: str(scene.field(track)))
    lowest, highest = map(scene.field, in_order)
    record = escalation_of(scene, lowest, highest)
    escalation = AssignmentId(record.identifier)
    waiting = _send_later(scene, record)
    # The first person redraws her box close to one of the two, whose track joins hers. The
    # author of the other then redraws hers too.
    first, last = in_order if joins_first == "the lowest" else reversed(in_order)
    for author, track in ((0, stays), (others[last][0], last)):
        scene.pass_a_minute()
        scene.box(author, others[first][1], track=track)
        scene.exchange()

    scene.land(waiting)

    assert scene.animals() == [stays]
    assert _rows_of(scene, escalation) == {
        (str(scene.field(stays)), str(lowest)),
        (str(highest), None),
    }
    assert _held(scene, escalation) == {str(scene.field(stays))}
    assert len(digests_of(scene)) == 1


def test_a_specialist_who_gave_back_every_field_of_two_animals_hands_the_escalation_back(
    scene: AnimalsApart,
) -> None:
    stays, joined = draw_apart(scene)
    scene.answer(1, joined, "Olfatea")
    scene.exchange()
    fields = [scene.field(stays), scene.field(joined), scene.field(joined, behaviour=True)]
    expert = new_person(scene, Role.EXPERT)
    service = scene.computers[0].service
    for field in fields:
        service.doubt_field(expert, field, IN_AN_ANALYSIS)
    scene.exchange()
    specialist, escalation = land_escalation(scene, *fields, sender=expert)
    # She gives back the observation type of both animals, and then the behaviour of the one that
    # the match left.
    for field in fields[:2]:
        service.give_back_field(specialist, field, "unsure")
    scene.exchange()
    redraw_to_match(scene, stays)
    before = _state_of(scene, escalation)

    service.give_back_field(specialist, scene.field(stays, behaviour=True), "unsure")
    scene.exchange()

    assert before == AssignmentState.ISSUED.value
    assert _state_of(scene, escalation) == AssignmentState.HANDED_BACK.value
    assert len(digests_of(scene)) == 1


@pytest.mark.parametrize("given_back", ["S", "J"])
def test_a_match_that_leaves_the_field_she_gave_back_hands_the_escalation_back(
    scene: AnimalsApart, given_back: str
) -> None:
    stays, joined = draw_apart(scene)
    fields = {"S": scene.field(stays), "J": scene.field(joined)}
    expert, service = new_person(scene, Role.EXPERT), scene.computers[0].service
    for field in fields.values():
        service.doubt_field(expert, field, IN_AN_ANALYSIS)
    scene.exchange()
    specialist, escalation = land_escalation(scene, *fields.values(), sender=expert)
    service.give_back_field(specialist, fields[given_back], "unsure")
    scene.exchange()
    before = _state_of(scene, escalation)

    redraw_to_match(scene, stays)

    # The order of her return and the match changes nothing (UC-19 E8.2).
    assert before == AssignmentState.ISSUED.value
    assert _state_of(scene, escalation) == AssignmentState.HANDED_BACK.value
    settled = "SELECT settled_by FROM escalation WHERE id = ?"
    assert scene.computers[0].rows(settled, str(escalation)) == [(None,)]
    assert len(digests_of(scene)) == 1


@pytest.mark.parametrize("act", ["gives it back", "hands it on", "is replaced"])
def test_what_follows_from_an_escalation_goes_back_with_the_track_that_it_names(
    scene: AnimalsApart, act: str
) -> None:
    stays, joined = draw_apart(scene)
    animal, named = scene.field(stays), scene.field(joined)
    expert, other = (new_person(scene, Role.EXPERT) for _ in range(2))
    scene.computers[0].service.doubt_field(expert, named, IN_AN_ANALYSIS)
    scene.exchange()
    held = land_escalation(scene, named, sender=expert)
    redraw_to_match(scene, stays)

    _follow(scene, act, held, animal, other)
    scene.exchange()
    sign_overlap(scene, 0.95)

    after = set() if act == "gives it back" else {(str(other), str(named))}
    assert _holders(scene) == after
    doubts = scene.computers[0].rows("SELECT field_of_a_sequence FROM message WHERE text <> ''")
    assert doubts == ([(str(named),)] if act == "hands it on" else [])
    assert len(digests_of(scene)) == 1


@pytest.mark.parametrize("escalated_first", ["S", "J"])
@pytest.mark.parametrize("act", ["gives it back", "hands it on", "is replaced"])
def test_what_follows_from_each_of_two_escalations_of_an_animal_goes_back_with_its_own_track(
    scene: AnimalsApart, act: str, escalated_first: str
) -> None:
    stays, joined = draw_apart(scene)
    animal = scene.field(stays)
    fields = (animal, scene.field(joined))
    expert = new_person(scene, Role.EXPERT)
    for field in fields:
        scene.computers[0].service.doubt_field(expert, field, IN_AN_ANALYSIS)
    scene.exchange()
    in_order = fields if escalated_first == "S" else fields[::-1]
    held = {field: land_escalation(scene, field, sender=expert) for field in in_order}
    redraw_to_match(scene, stays)

    others = {field: new_person(scene, Role.EXPERT) for field in fields}
    for field in fields:
        _follow(scene, act, held[field], animal, others[field])
    scene.exchange()
    sign_overlap(scene, 0.95)

    # Each person who took over holds the field of the escalation that she took over, alone.
    after = {(str(others[field]), str(field)) for field in fields}
    assert _holders(scene) == (set() if act == "gives it back" else after)
    assert len(digests_of(scene)) == 1


def _follow(
    scene: AnimalsApart,
    act: str,
    held: tuple[PersonId, AssignmentId],
    animal: FieldOfASequenceId,
    other: PersonId,
) -> None:
    """Let the holder of an escalation act on the animal's field, or let a coordinator replace her.

    Args:
        scene: The scene.
        act: What happens to the holder's hold on the field.
        held: The holder and her escalation.
        animal: The field of the track that stays, which her screen shows.
        other: The person who takes the field over, unless the holder gives it back.
    """
    holder, escalation = held
    service = scene.computers[0].service
    if act == "gives it back":
        service.give_back_field(holder, animal, "unsure")
    elif act == "hands it on":
        service.escalate_fields(holder, {animal}, Doubt(reason=None, text="una sombra"), other)
    else:
        coordinator = new_person(scene, Role.COORDINATOR)
        service.reassign_assignment(coordinator, escalation, other, "de viaje", set())


def _holders(scene: AnimalsApart) -> set[tuple[str, str]]:
    """Read who holds which field through an escalation that no replacement closed."""
    # The escalation that a replacement closed keeps its rows and holds nothing.
    return {
        (who, field)
        for _, field, who, state in held_fields(scene.computers[0].own.connection)
        if state != AssignmentState.REASSIGNED.value
    }


def test_a_match_that_completes_an_escalation_tells_its_holder_and_the_expert(
    scene: AnimalsApart, tmp_path: Path
) -> None:
    stays, joined = draw_apart(scene)
    fields = (scene.field(stays), scene.field(joined))
    expert = new_person(scene, Role.EXPERT)
    service = scene.computers[0].service
    for field in fields:
        service.doubt_field(expert, field, IN_AN_ANALYSIS)
    scene.exchange()
    specialist, escalation = land_escalation(scene, *fields, sender=expert)
    service.record_answer(specialist, fields[0], value_of(scene, "Animal"))
    scene.exchange()

    with ShellBeside.beside(scene.computers[0], tmp_path / "shell") as shell:
        told = {person: _completed(shell, person) for person in (specialist, expert)}
        # J joins S, so the field that she had left to answer is the one that she answered.
        redraw_to_match(scene, stays)
        told_after = {person: _completed(shell, person) for person in (specialist, expert)}

    assert told == {specialist: [], expert: []}
    assert told_after == {specialist: [escalation], expert: [escalation]}


def _completed(shell: ShellBeside, person: PersonId) -> list[AssignmentId | None]:
    """List the assignments whose completion the shell told a person."""
    notices = shell.notices_of(person)
    return [each.assignment for each in notices if each.kind is NoticeKind.COMPLETED]


@pytest.mark.parametrize("escalated", ["S and J", "J alone"])
@pytest.mark.parametrize("closed", ["before the match", "after the match"])
def test_a_replacement_tells_of_each_animal_once(
    scene: AnimalsApart, closed: str, escalated: str
) -> None:
    stays, joined = draw_apart(scene)
    animal = scene.field(stays)
    fields = {"S and J": (animal, scene.field(joined)), "J alone": (scene.field(joined),)}
    expert, coordinator = (new_person(scene, role) for role in (Role.EXPERT, Role.COORDINATOR))
    world = scene.computers[0]
    for field in fields[escalated]:
        world.service.doubt_field(expert, field, IN_AN_ANALYSIS)
    scene.exchange()
    _, escalation = land_escalation(scene, *fields[escalated], sender=expert)
    named = new_person(scene, Role.EXPERT)
    world.service.reassign_assignment(coordinator, escalation, named, "de viaje", set())
    (act,) = scene.withhold(0)

    if closed == "before the match":
        scene.land(act)
    redraw_to_match(scene, stays)
    if closed == "after the match":
        scene.land(act)

    # The Desktop shell writes one notice for each field that it reads here (UC-19 E10.1).
    told = AssignmentView(OwnerFile.of(world.folder, Module.ANNOTATION)).closed_by(
        act[0].identifier
    )
    assert told is not None
    assert told.fields == (animal,)
    assert told.successor_fields == (animal,)


@pytest.mark.parametrize("act", ["answers", "gives back"])
def test_an_escalation_of_two_animals_that_became_one_counts_one_field(
    scene: AnimalsApart, act: str
) -> None:
    # The field left on J has the lower identifier, so a read that took it would show it first.
    stays, joined, author = _drawn_so_that_s_has(scene, "the higher type")
    animal = scene.field(stays)
    expert = new_person(scene, Role.EXPERT)
    service = scene.computers[0].service
    service.doubt_field(expert, animal, IN_AN_ANALYSIS)
    scene.exchange()
    specialist, escalation = land_escalation(scene, animal, scene.field(joined))
    _match(scene, stays, author)
    listed = service.list_review_assignments(specialist)

    if act == "answers":
        service.record_answer(specialist, animal, value_of(scene, "Animal"))
    else:
        service.give_back_field(specialist, animal, "unsure")
    scene.exchange()

    reads = AssignmentReads(scene.computers[0].own.connection)
    ((answered, total),) = [reads.progress(line) for line in reads.lines(specialist, None)]
    assert [each.field for each in listed] == [animal]
    assert (answered, total) == (int(act == "answers"), 1)
    expected = AssignmentState.COMPLETE if act == "answers" else AssignmentState.HANDED_BACK
    assert _state_of(scene, escalation) == expected.value


def test_an_escalation_of_a_final_animal_that_arrives_after_the_match_waits_for_nobody(
    scene: AnimalsApart,
) -> None:
    stays, joined = draw_apart(scene)
    redraw_to_match(scene, stays)
    for who in (0, 2, 3):
        scene.answer(who, stays, "Camina")
    scene.exchange()

    _, escalation = land_escalation(scene, scene.field(joined), scene.field(stays))

    assert scene.states() == ["Final", "Final"]
    assert _state_of(scene, escalation) == AssignmentState.COMPLETE.value


def _holding(scene: AnimalsApart, batch: BatchId, since: str) -> Record:
    """Write a coordinator's holding of the behaviour of the first sequence by a review batch."""
    return make_record(
        scene.computers[0].clock,
        record_type="HeldField",
        version=1,
        author=new_person(scene, Role.COORDINATOR),
        key=KEY,
        body={
            "review_batch": str(batch),
            "sequence": str(scene.sequences[0]),
            "field": str(scene.batch.behaviours[0]),
            "period": {"start": since, "end": None},
        },
    )


def _batches_of_a_split(scene: AnimalsApart, split_at: str) -> tuple[BatchId, BatchId]:
    """Seed on every computer a review batch that a split ended, and the one that it made."""
    ended, made = BatchId(uuid.uuid4()), BatchId(uuid.uuid4())
    for computer in scene.computers:
        with computer.by_hand() as rows:
            for batch, code, deleted_at in ((ended, "REV-1", split_at), (made, "REV-2", None)):
                rows.execute(
                    "INSERT INTO batch (id, code, deleted_at, computed_difficulty, state,"
                    " on_offer, coordinators_only) VALUES (?, ?, ?, 'Easy', 'Open', 0, 0)",
                    (str(batch), code, deleted_at),
                )
    return ended, made


def _ending(scene: AnimalsApart, holding: Record) -> Record:
    """Write the expert's pass that ends a holding, which supersedes the holding's record."""
    since = holding.body["period"]
    assert isinstance(since, dict)
    now = str(to_column(scene.computers[0].clock.now()))
    return make_record(
        scene.computers[0].clock,
        record_type="HeldField",
        version=1,
        author=new_person(scene, Role.EXPERT),
        key=KEY,
        body={**holding.body, "period": {**since, "end": now}},
        superseded_record=holding.identifier,
    )


def test_a_holding_whose_pass_arrives_first_goes_back_with_the_joined_track(
    scene: AnimalsApart,
) -> None:
    stays, joined = draw_apart(scene)
    scene.answer(1, joined, "Olfatea")
    scene.exchange()
    redraw_to_match(scene, stays)
    holding = _holding(scene, BatchId(uuid.uuid4()), str(to_column(START)))

    scene.land_everywhere(_ending(scene, holding))
    sign_overlap(scene, 0.95)

    statement = "SELECT field_of_a_sequence, named_field, held FROM held_field"
    named = str(scene.field(joined, behaviour=True))
    assert scene.computers[0].rows(statement) == [(named, None, 0)]
    scene.land_everywhere(holding)
    assert scene.computers[0].rows(statement) == [(named, None, 0)]
    assert len(digests_of(scene)) == 1


def test_a_holding_that_waited_names_the_field_that_every_computer_picks_at_its_arrival(
    scene: AnimalsApart,
) -> None:
    # The match makes the behaviour of S for the answer on J, and the holding waits on that row.
    stays, joined, author = _drawn_so_that_s_has(scene, "the lower behaviour")
    _match(scene, stays, author)
    scene.answer(1 - author, joined, "Olfatea")
    scene.exchange(in_order=True)
    waiting = _send_later(scene, _holding(scene, BatchId(uuid.uuid4()), str(to_column(START))))
    statement = "SELECT DISTINCT field_of_a_sequence, named_field FROM held_field"
    animal, other_field = (str(scene.field(each, behaviour=True)) for each in (stays, joined))
    picked_first = scene.computers[3].rows(statement)
    # The answer on S arrives with the same stamp, and its field has the lower identifier.
    scene.pass_a_minute()
    scene.answer(author, stays, "Olfatea")
    scene.minute -= 1
    scene.land_act_of(author)

    scene.land(waiting)

    assert picked_first == [(animal, other_field)]
    assert scene.computers[3].rows(statement) == [(animal, None)]
    assert len(digests_of(scene)) == 1
    sign_overlap(scene, 0.95)
    assert scene.computers[3].rows(statement) == [(animal, None)]
    assert len(digests_of(scene)) == 1


@pytest.mark.parametrize("answered", ["J alone", "J and then S"])
def test_a_holding_that_arrives_after_the_match_lies_where_the_first_batch_holds_the_animal(
    scene: AnimalsApart, answered: str
) -> None:
    # The behaviour of S gets the lower identifier. The match lends it the arrival of J's, so the
    # two would tie if a lent arrival counted.
    stays, joined, author = _drawn_so_that_s_has(scene, "the lower behaviour")
    for who, track in ((1 - author, joined), (author, stays)):
        if track == joined or answered == "J and then S":
            scene.answer(who, track, "Olfatea")
            scene.exchange()
    split_at = str(to_column(scene.computers[0].clock.now()))
    ended, made = _batches_of_a_split(scene, split_at)
    scene.land_everywhere(_holding(scene, ended, str(to_column(START))))
    waiting = _send_later(scene, _holding(scene, made, split_at))
    _match(scene, stays, author)

    scene.land(waiting)

    statement = "SELECT DISTINCT field_of_a_sequence, named_field FROM held_field"
    animal, named = (str(scene.field(track, behaviour=True)) for track in (stays, joined))
    changes = BatchChangeReads(scene.computers[0].own.connection)
    assert scene.computers[0].rows(statement) == [(animal, named)]
    assert changes.created_from(ended) == [made]
    assert len(digests_of(scene)) == 1
    sign_overlap(scene, 0.95)
    assert scene.computers[0].rows(statement) == [(named, None)]
    assert changes.created_from(ended) == [made]
    assert len(digests_of(scene)) == 1


def test_a_review_batch_counts_an_animal_that_its_holder_escalated_once(
    scene: AnimalsApart,
) -> None:
    stays, joined = draw_apart(scene)
    expert, batch = new_person(scene, Role.EXPERT), BatchId(uuid.uuid4())
    review = AssignmentId(uuid.uuid4())
    scene.land_everywhere(_holding(scene, batch, str(to_column(START))))
    with scene.computers[0].by_hand() as rows:
        rows.execute(
            "INSERT INTO batch_assignment (id, covered_sequences, batch) VALUES (?, '[]', ?)",
            (str(review), str(batch)),
        )
        rows.execute(
            "INSERT INTO held_field (id, period, held, review_batch, field_of_a_sequence)"
            " VALUES ('1', '{}', 0, ?, ?)",
            (str(batch), str(scene.field(joined))),
        )
    land_escalation(scene, scene.field(stays), scene.field(joined), sender=expert)
    reads = ReviewReads(scene.computers[0].own.connection)
    apart = reads.progress_of(review, expert)

    redraw_to_match(scene, stays)

    assert apart == (0, 2)
    assert reads.progress_of(review, expert) == (0, 1)
