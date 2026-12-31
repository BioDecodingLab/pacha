"""The records that name a field of a joined track count on the animal's field (UC-37 main.1).

Each scene joins the track J, which the second person drew, to the track S, which the first person
drew before. The boxes overlap too little at first, and she redraws hers when the scene needs the
match. An answer, a doubt, an escalation or an opened answer then follows the animal.
"""

import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from pacha.annotation.consult_reads import ConsultRows
from pacha.annotation.defaults import FieldRole
from pacha.annotation.domain import Audit, AuditDisagreement, GiveBack
from pacha.annotation.matched_tracks import AnimalsOfASequence, MatchedTracks
from pacha.annotation.review_reads import ReviewReads
from pacha.annotation.sequence_fields import count_rows_elsewhere, field_identifier
from pacha.shared_kernel.dtos import Doubt, FieldAnswer, MessageDraft
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    AuditModel,
    NoticeKind,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldValueId,
    MessageId,
    OrganisationId,
    RecordId,
    SpeciesId,
    TrackId,
)
from pacha.shared_kernel.records import Record, Verdict, make_record
from tests.support.animals_apart import (
    APART,
    CLOSE,
    AnimalsApart,
    digests_of,
    draw_apart,
    land_escalation,
    new_person,
    overlap_version,
    redraw_to_match,
    sign_overlap,
    value_of,
)
from tests.support.annotation import KEY
from tests.support.answers import answer_on, give_facts, given_value, write_value_list
from tests.support.bus import arrival, stamp_at
from tests.support.catalogue import give_species
from tests.support.clock import START
from tests.support.scenario_worlds import ShellBeside

if TYPE_CHECKING:
    from pydantic import JsonValue

DOUBT = "una sombra"


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[AnimalsApart]:
    """Give four people on four computers."""
    with AnimalsApart.open(tmp_path, people=4) as scene:
        yield scene


def _behaviours(scene: AnimalsApart) -> set[tuple[str, int, str]]:
    """Read the track, the author's place and the value of each behaviour that a person gave."""
    names = {str(value): name for name, value in scene.batch.behaviours[1].items()}
    people = {str(voter.person): place for place, voter in enumerate(scene.voters)}
    rows = scene.computers[0].rows(
        "SELECT f.track, a.classified_by, v.field_value FROM answer a"
        " JOIN observation o ON o.id = a.id JOIN observation_values v ON v.observation = a.id"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE f.field = ?",
        str(scene.batch.behaviours[0]),
    )
    return {(str(track), people[str(by)], names[str(value)]) for track, by, value in rows}


def _land_one_by_one(scene: AnimalsApart, records: list[Record]) -> None:
    for record in records:
        scene.land_everywhere(record)


def test_an_answer_that_arrives_before_the_record_of_its_field_goes_back_to_her_animal(
    scene: AnimalsApart,
) -> None:
    detected = scene.detect(0.95, 0.9)
    stays, joined = scene.box(0), scene.box(1, 0.8)
    scene.exchange(in_order=True)
    before = scene.animals()
    scene.answer(1, stays, "Olfatea")
    scene.answer(1, detected, "Corre")
    acts = [list(act) for act in scene.computers[1].outbox.appended[-2:]]
    scene.sent[1] += len(acts)
    # The records of one act share one time, so her answer on J may come before the record of its
    # field, and her answer on D between the two. D is closer to S, so S then joins D.
    of_a_field = [record for record in acts[0] if record.type == "FieldOfASequence"]
    others = [record for record in acts[0] if record.type != "FieldOfASequence"]

    _land_one_by_one(scene, [*others, *acts[1], *of_a_field])

    assert before == sorted((detected, stays))
    assert scene.animals() == sorted((detected, joined))
    assert _behaviours(scene) == {(str(joined), 1, "Olfatea"), (str(detected), 1, "Corre")}


@pytest.mark.parametrize("answers_as", ["annotator", "expert", "expert who corrects"])
def test_an_answer_on_a_field_that_only_the_match_made_keeps_it_when_a_late_file_parts_the_tracks(
    scene: AnimalsApart, answers_as: str
) -> None:
    early = overlap_version(scene, 0.60)
    scene.minute += 1
    earlier = scene.minute  # The stamp of the version, which arrives last.
    stays, joined = scene.box(0), scene.box(1, 0.55)
    scene.answer(1, joined, "Camina")
    scene.exchange()
    behaviour = scene.field(stays, behaviour=True)
    world = scene.computers[0]
    coordinator = new_person(scene, Role.COORDINATOR)
    world.service.open_field_answers(coordinator, {behaviour})
    if answers_as == "annotator":
        scene.answer(0, stays, "Corre")
    elif answers_as == "expert who corrects":
        # The field waits for an expert, and none holds it, so any expert may answer (UC-18 V1).
        expert = new_person(scene, Role.EXPERT)
        doubt = Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=None)
        world.service.doubt_field(new_person(scene, Role.EXPERT), behaviour, doubt)
        scene.exchange()
        world.service.record_answer(expert, behaviour, value_of(scene, "Corre"))
    else:
        expert, _ = land_escalation(scene, behaviour)
        world.service.record_answer(expert, behaviour, value_of(scene, "Corre"))
    made = [each for each in world.outbox.appended[-1] if each.type == "FieldOfASequence"]
    scene.exchange()

    for computer in scene.computers:
        computer.history.land(arrival(early, earlier))
        computer.bus.catch_up()

    rows = world.rows(
        "SELECT f.id, f.arrived_at IS NOT NULL, f.state, f.shown_by FROM answer a"
        " JOIN observation o ON o.id = a.id JOIN observation_values v ON v.observation = a.id"
        " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence WHERE v.field_value = ?",
        str(scene.batch.behaviours[1]["Corre"]),
    )
    assert scene.animals() == sorted((stays, joined))
    assert rows == [(str(behaviour), 1, "Open", json.dumps([str(coordinator)]))]
    # An act of the review writes no record of a field, and her answer alone brings the field.
    assert len(made) == int(answers_as == "annotator")
    assert len(digests_of(scene)) == 1


def _state_of(scene: AnimalsApart, assignment: AssignmentId) -> object:
    ((state,),) = scene.computers[0].rows(
        "SELECT state FROM assignment WHERE id = ?", str(assignment)
    )
    return state


@pytest.mark.parametrize(
    "order", ["shared track", "before the match", "after the match", "both animals before it"]
)
def test_an_escalation_of_a_joined_tracks_field_asks_for_the_animals_field_until_it_is_answered(
    scene: AnimalsApart, order: str
) -> None:
    stays, joined = draw_apart(scene)
    named = stays if order == "shared track" else joined
    scene.answer(1, named, "Olfatea", doubt=DOUBT)
    scene.exchange()
    if order == "after the match":
        redraw_to_match(scene, stays)
    fields = [scene.field(named)]
    if order == "both animals before it":
        fields.append(scene.field(stays))
    specialist, assignment = land_escalation(scene, *fields)
    if order in {"before the match", "both animals before it"}:
        redraw_to_match(scene, stays)
    world = scene.computers[0]
    give_facts(world, scene.sequences)
    world.reads.codes.update({each.deployment: "INV01" for each in world.reads.facts.values()})
    service = world.service
    issued = _state_of(scene, assignment)

    asked = service.get_next_doubtful_field(specialist, assignment, local_media_only=False)
    service.record_answer(specialist, scene.field(stays), value_of(scene, "Animal"))
    scene.exchange()

    assert issued == "Issued"
    assert asked is not None
    assert [each.field for each in asked.fields] == [scene.field(stays)]
    assert _state_of(scene, assignment) == "Complete"
    assert len(digests_of(scene)) == 1


def test_every_record_that_names_a_field_follows_the_match_and_goes_back_when_the_tracks_part(
    scene: AnimalsApart,
) -> None:
    stays, joined = draw_apart(scene)
    scene.answer(1, joined, "Olfatea", doubt=DOUBT)
    scene.exchange()
    kind = scene.field(joined)
    expert, coordinator = new_person(scene, Role.EXPERT), new_person(scene, Role.COORDINATOR)
    service = scene.computers[0].service
    in_an_analysis = Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=None)
    service.doubt_field(expert, kind, in_an_analysis)
    service.open_field_answers(coordinator, {kind})
    scene.exchange()
    land_escalation(scene, kind)
    # Three kinds of record need a season of reviews, so the scene writes their rows.
    with scene.computers[0].by_hand() as rows:
        rows.execute(
            "INSERT INTO held_field (id, period, held, review_batch, field_of_a_sequence)"
            " VALUES ('1', '2', 1, '4', ?)",
            (str(kind),),
        )
        rows.execute(
            "INSERT INTO give_back (id, given_back_at, reason, escalation, field)"
            " VALUES ('1', ?, 'unsure', '5', ?)",
            (to_column(START), str(kind)),
        )
        rows.execute(
            "INSERT INTO audit_disagreement (id, found_by, confidence, field_of_a_sequence,"
            " preferred_value, audit)"
            " VALUES ('1', 'MACE', 0.8, ?, '6', '7')",
            (str(kind),),
        )
        rows.execute(
            "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting,"
            " field_of_a_sequence, entered_queue_record) VALUES ('1', ?, ?, 1, ?, '7')",
            (ReviewReason.DISAGREEMENT_OF_THE_AUDIT.value, to_column(START), str(kind)),
        )
    names = {str(kind), str(scene.field(stays))}
    apart = _named_rows(scene, names)

    redraw_to_match(scene, stays)
    matched = _named_rows(scene, names)
    sign_overlap(scene, 0.95)
    parted = _named_rows(scene, names)

    assert apart == {name: {str(kind)} for name in _ROWS}
    assert matched == {name: {str(scene.field(stays))} for name in _ROWS}
    assert parted == apart


_ROWS = {
    "answer": "SELECT field_of_a_sequence FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE a.classified_by = ?1",
    "message": "SELECT field_of_a_sequence FROM message WHERE ?1 IS NOT NULL",
    "escalation": "SELECT field_of_a_sequence FROM escalation_escalated_fields"
    " WHERE ?1 IS NOT NULL",
    "doubt": "SELECT field_of_a_sequence FROM review_queue_entry WHERE raised_by IS NOT NULL"
    " AND ?1 IS NOT NULL",
    "opened answers": "SELECT field_of_a_sequence FROM shown_field WHERE ?1 IS NOT NULL",
    "experts' check": "SELECT field_of_a_sequence FROM held_field WHERE ?1 IS NOT NULL",
    "return": "SELECT field FROM give_back WHERE ?1 IS NOT NULL",
    "audit": "SELECT field_of_a_sequence FROM audit_disagreement WHERE ?1 IS NOT NULL",
    "audit's entry": "SELECT field_of_a_sequence FROM review_queue_entry"
    " WHERE reason = 'disagreement of the audit' AND ?1 IS NOT NULL",
}
"""The field on which each kind of record that names one counts, for the answers of one person."""


def _named_rows(scene: AnimalsApart, kinds: set[str]) -> dict[str, set[str]]:
    """Read which of the observation types' fields the rows of each kind of record count on."""
    author = str(scene.voters[1].person)
    return {
        name: {str(field) for (field,) in scene.computers[0].rows(statement, author)} & kinds
        for name, statement in _ROWS.items()
    }


def test_a_doubt_from_an_analysis_sends_the_animals_field_to_the_experts(
    scene: AnimalsApart,
) -> None:
    stays, joined = draw_apart(scene)
    doubt = Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=None)
    expert = new_person(scene, Role.EXPERT)
    scene.computers[0].service.doubt_field(expert, scene.field(joined), doubt)
    scene.exchange()

    redraw_to_match(scene, stays)

    waiting = "SELECT field_of_a_sequence FROM review_queue_entry WHERE waiting = 1"
    assert scene.computers[0].rows(waiting) == [(str(scene.field(stays)),)]


def test_a_record_that_names_a_joined_tracks_field_counts_on_the_animal_when_it_arrives_later(
    scene: AnimalsApart,
) -> None:
    # pylint: disable=too-many-locals  # The scene makes one act for each kind of record.
    stays, joined = draw_apart(scene)
    kind = scene.field(joined)
    expert, coordinator = new_person(scene, Role.EXPERT), new_person(scene, Role.COORDINATOR)
    # Every act below names J, since its author's computer lacks the box that matched the tracks.
    scene.pass_a_minute()
    scene.box(0, CLOSE, track=stays)
    scene.answer(1, joined, "Olfatea", doubt=DOUBT)
    service = scene.computers[3].service
    in_an_analysis = Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=None)
    service.doubt_field(expert, kind, in_an_analysis)
    service.open_field_answers(coordinator, {kind})
    scene.exchange()
    specialist, escalation = land_escalation(scene, kind)
    clock = scene.computers[0].clock
    returned: dict[str, JsonValue] = {
        "escalation": str(escalation),
        "field": str(kind),
        "given_back_at": str(to_column(clock.now())),
        "reason": "unsure",
    }
    disagreement = AuditDisagreement(
        found_by=AuditModel.MACE,
        confidence=0.8,
        field_of_a_sequence=kind,
        preferred_value=scene.batch.kinds[1]["Persona"],
    )
    ((organisation, rule),) = scene.computers[0].rows("SELECT organisation, id FROM consensus_rule")
    audit = Audit(
        id=RecordId(uuid.uuid4()),
        organisation=OrganisationId(uuid.UUID(str(organisation))),
        made_at=clock.now(),
        ran_under=RecordId(uuid.UUID(str(rule))),
        disagreements=(disagreement,),
    )
    for kind_of_record, author, body in (
        (GiveBack.record_type, specialist, returned),
        (Audit.record_type, coordinator, audit.body()),
    ):
        scene.land_everywhere(
            make_record(
                clock, record_type=kind_of_record, version=1, author=author, key=KEY, body=body
            )
        )

    fields = {str(kind), str(scene.field(stays))}
    found = _named_rows(scene, fields)
    digests = digests_of(scene)
    sign_overlap(scene, 0.95)
    parted = _named_rows(scene, fields)

    # The review batch holds the track whose field arrived first, and that track need not be the one
    # that stays. The test of the holding that arrives after the match compares its rows.
    del found["experts' check"], parted["experts' check"]
    assert found == {name: {str(scene.field(stays))} for name in found}
    assert len(digests) == 1
    assert parted == {name: {str(kind)} for name in found}


@pytest.mark.parametrize(
    "answers",
    ["before the match", "after the match", "on S before it", "after the opening came late"],
)
def test_the_answers_that_a_coordinator_opened_on_a_joined_track_close_the_animal_to_her(
    scene: AnimalsApart, answers: str
) -> None:
    her = scene.voters[2].person
    scene.computers[0].people.give(her, Role.COORDINATOR, Role.ANNOTATOR)
    stays, joined = draw_apart(scene)
    scene.answer(1, joined, "Olfatea")
    if answers == "before the match":
        scene.answer(2, joined, "Corre")
    scene.exchange()
    fields = {scene.field(joined), scene.field(joined, behaviour=True)}

    scene.pass_a_minute()
    scene.computers[2].service.open_field_answers(her, fields)
    if answers == "after the opening came late":
        # The box that matches the tracks arrives first, and her screen still showed J.
        redraw_to_match(scene, stays)
    scene.exchange()
    if answers == "on S before it":
        scene.pass_a_minute()
        scene.answer(2, stays, "Corre")
        scene.exchange()
    if answers != "after the opening came late":
        redraw_to_match(scene, stays)
    if answers in {"after the match", "after the opening came late"}:
        scene.answer(2, stays, "Corre")
        scene.exchange()

    shown_by = scene.computers[0].rows(
        "SELECT shown_by FROM field_of_a_sequence WHERE id = ?", str(scene.field(stays))
    )
    assert shown_by == [(json.dumps([str(her)]),)]
    flags = scene.computers[0].rows(
        "SELECT DISTINCT locked, not_blind FROM answer WHERE classified_by = ?", str(her)
    )
    # She saw the others' answers, so she may change hers no more, and one that she gives now is
    # not blind (UC-52 main.4a). S had a field that she did not open, which left the reads.
    assert flags == [(1, int(answers != "before the match"))]
    assert len(digests_of(scene)) == 1


def test_a_match_that_opens_a_final_field_again_tells_its_authors_and_the_coordinators(
    scene: AnimalsApart, tmp_path: Path
) -> None:
    stays, joined = draw_apart(scene)
    coordinator = new_person(scene, Role.COORDINATOR)
    for who in (1, 2, 3):
        scene.answer(who, joined, "Camina")
    scene.answer(0, stays, "Corre")
    scene.exchange()

    with ShellBeside.beside(scene.computers[0], tmp_path / "shell") as shell:
        shell.audience.coordinator_set = frozenset({coordinator})
        redraw_to_match(scene, stays)
        told = {
            person: [
                (each.field, each.text)
                for each in shell.notices_of(person)
                if each.kind is NoticeKind.FIELD_REOPENED
            ]
            for person in (coordinator, *(voter.person for voter in scene.voters))
        }

    behaviour = scene.field(stays, behaviour=True)
    state = "SELECT state FROM field_of_a_sequence WHERE id = ?"
    assert scene.computers[0].rows(state, str(behaviour)) == [("Open",)]
    # An author reads which field to check again, and a coordinator how many left Final (D-943).
    of_the_authors = {voter.person: [(behaviour, None)] for voter in scene.voters}
    assert told == {coordinator: [(None, "1")], **of_the_authors}


def test_a_version_that_parts_the_tracks_of_a_final_field_tells_the_authors_on_every_track(
    scene: AnimalsApart,
) -> None:
    tracks = [scene.box(who, share) for who, share in enumerate((1.0, 0.9, 0.8))]
    for who, track in enumerate(tracks):
        scene.answer(who, track, "Camina")
    scene.exchange()

    sign_overlap(scene, 0.95)

    assert _told(scene) == {
        str(scene.field(track, behaviour=behaviour)): {str(scene.voters[who].person)}
        for who, track in enumerate(tracks)
        for behaviour in (False, True)
    }


def _told(scene: AnimalsApart) -> dict[str, set[str]]:
    """Read who is told of each field that left Final."""
    rows = scene.computers[0].rows("SELECT * FROM reopened_field")
    return {str(field): set(json.loads(str(authors))) for _, field, authors in rows}


@pytest.mark.parametrize("flagged", ["before the match", "after the match"])
def test_the_doubt_of_a_flag_goes_back_with_her_answer_when_the_tracks_part(
    scene: AnimalsApart, flagged: str
) -> None:
    stays, joined = scene.box(0), scene.box(1, 0.55)
    if flagged == "after the match":
        scene.exchange()
    scene.answer(1, stays if flagged == "after the match" else joined, "Corre", doubt=DOUBT)
    scene.exchange()
    expert = new_person(scene, Role.EXPERT)
    connection = scene.computers[0].own.connection
    fields = [scene.field(stays), scene.field(joined)]

    def words() -> list[list[str | None]]:
        return [
            [each.text for each in ReviewReads(connection).messages_on(field, expert)]
            + [each.text for each in ConsultRows(connection).messages_of(field)]
            for field in fields
        ]

    matched = words()
    sign_overlap(scene, 0.60)

    # The expert and the coordinator read the doubt beside the answer that raised it.
    assert matched[0] == [DOUBT] * 2
    assert words() == [[], [DOUBT] * 2]


def test_a_reply_goes_back_with_the_message_that_it_answers_when_the_tracks_part(
    scene: AnimalsApart,
) -> None:
    stays, joined = draw_apart(scene)
    scene.answer(1, joined, "Olfatea", doubt=DOUBT)
    scene.exchange()
    coordinator = new_person(scene, Role.COORDINATOR)
    redraw_to_match(scene, stays)
    world = scene.computers[0]
    ((doubt,),) = world.rows("SELECT id FROM message")
    reply = MessageDraft(
        sequence=scene.sequences[0],
        field=scene.batch.kinds[0],
        text="es un tronco",
        addressed_to=None,
        reply_to=MessageId(uuid.UUID(str(doubt))),
        reference=None,
    )
    world.service.write_message(coordinator, reply)
    scene.exchange()

    def texts(track: TrackId) -> list[str | None]:
        messages = world.service.list_conversation_messages(coordinator, scene.field(track))
        return [each.text for each in messages]

    on_the_animal = texts(stays)
    sign_overlap(scene, 0.95)

    # A conversation stays whole on the row of the message that opened it (UC-52 V7).
    assert on_the_animal == [DOUBT, "es un tronco"]
    assert (texts(stays), texts(joined)) == ([], [DOUBT, "es un tronco"])
    assert len(digests_of(scene)) == 1


def test_a_field_that_her_waiting_answer_makes_on_the_animal_tells_what_it_still_needs(
    scene: AnimalsApart,
) -> None:
    stays, joined = scene.box(0), scene.box(1, CLOSE)
    scene.exchange()

    scene.answer(1, stays, "Olfatea")

    own = scene.computers[1].own.connection
    row = own.execute(
        "SELECT answers_still_needed > 0, arrived_at, arrived_by_match FROM field_of_a_sequence"
        " WHERE id = ?",
        (str(scene.field(stays, behaviour=True)),),
    ).fetchall()
    assert row == [(1, None, None)]
    # Every field has its row now, and a record that waits changes no state (D-370).
    standing = {joined: stays}
    animals = [AnimalsOfASequence(scene.sequences[0], standing, standing)]
    assert MatchedTracks(own, None).fields_of(animals, None) == []


@pytest.mark.parametrize("answers", [Verdict.COUNTS, Verdict.NOT_COUNTED])
@pytest.mark.parametrize("first", ["FieldOfASequence", "Answer"])
def test_a_refused_record_of_her_field_leaves_the_same_field_on_the_animal_everywhere(
    scene: AnimalsApart, first: str, answers: Verdict
) -> None:
    stays, _ = scene.box(0), scene.box(1, CLOSE)
    scene.exchange()
    scene.answer(1, stays, "Olfatea")
    (act,) = scene.withhold(1)

    act.sort(key=lambda record: record.type != first)
    for computer in scene.computers:
        computer.history.land(
            *(
                arrival(
                    record,
                    minute,
                    Verdict.NOT_COUNTED if record.type == "FieldOfASequence" else answers,
                )
                for minute, record in enumerate(act, scene.minute + 1)
            )
        )
        computer.bus.catch_up()
    scene.minute += len(act)

    # An answer that counts brings the field that it names, which lends its arrival to the
    # animal's field.
    rows = scene.computers[0].rows(
        "SELECT arrived_at IS NOT NULL FROM field_of_a_sequence WHERE id = ?",
        str(scene.field(stays, behaviour=True)),
    )
    assert rows == [(int(answers is Verdict.COUNTS),)]
    assert len(digests_of(scene)) == 1
    # No record made that field, so the first person to answer it on her own track writes one.
    scene.answer(0, stays, "Corre")
    (first_answer,) = scene.withhold(0)
    assert "FieldOfASequence" in {record.type for record in first_answer}


def _answer_every_field(
    scene: AnimalsApart, who: int, track: TrackId, *further: FieldAnswer
) -> None:
    """Let a person answer an animal that walks, with the fields that only some batches ask."""
    voter, where = scene.voters[who], scene.sequences[0]
    kinds, behaviours = scene.batch.kinds, scene.batch.behaviours
    given = answer_on(
        where,
        track,
        given_value(kinds[0], str(kinds[1]["Animal"])),
        given_value(behaviours[0], str(behaviours[1]["Camina"])),
        *further,
    )
    scene.computers[who].service.record_sequence_answers(
        voter.person, voter.assignment, where, given
    )


def _land_judged(
    scene: AnimalsApart, act: list[Record], verdict: Verdict, *, fields: Verdict
) -> None:
    """Let every computer receive an act whose records of a field have a verdict of their own."""
    scene.minute += 1
    for computer in scene.computers:
        computer.history.land(
            *(
                arrival(each, scene.minute, fields if each.type == "FieldOfASequence" else verdict)
                for each in act
            )
        )
        computer.bus.catch_up()


def _matched_in_order(scene: AnimalsApart) -> tuple[TrackId, TrackId]:
    """Let J join S, with every file received in the order of its stamp."""
    stays = scene.box(0)
    scene.exchange(in_order=True)
    joined = scene.box(1, 0.95)
    scene.exchange(in_order=True)
    return stays, joined


def test_two_people_who_answer_an_animal_at_once_leave_the_same_field_on_every_computer(
    scene: AnimalsApart,
) -> None:
    stays, joined = _matched_in_order(scene)

    # Her answer waits, so a match made the field of S on her computer before its record comes.
    scene.answer(1, joined, "Olfatea")
    scene.answer(0, stays, "Olfatea")
    scene.exchange(in_order=True)

    assert len(digests_of(scene)) == 1


def test_a_field_that_a_match_made_for_a_waiting_answer_goes_when_the_tracks_part(
    scene: AnimalsApart,
) -> None:
    stays, joined = _matched_in_order(scene)
    scene.answer(1, joined, "Olfatea")
    scene.pass_a_minute()
    scene.box(0, 0.1, track=stays)

    scene.exchange(in_order=True)

    assert len(scene.animals()) == 2
    assert len(digests_of(scene)) == 1


@pytest.mark.parametrize("answer", [Verdict.COUNTS, Verdict.NOT_COUNTED])
def test_a_field_that_the_match_made_on_every_computer_stays_when_the_tracks_part(
    scene: AnimalsApart, answer: Verdict
) -> None:
    stays, joined = _matched_in_order(scene)
    scene.answer(1, joined, "Olfatea")
    (act,) = scene.withhold(1)
    _land_judged(scene, act, answer, fields=answer)

    scene.pass_a_minute()
    scene.box(0, 0.1, track=stays)
    scene.exchange(in_order=True)

    # An expert may have doubted the field while the animal had it, so each computer keeps the row.
    row = "SELECT 1 FROM field_of_a_sequence WHERE id = ?"
    behaviour = str(scene.field(stays, behaviour=True))
    assert len(scene.animals()) == 2
    assert [each.rows(row, behaviour) for each in scene.computers] == [[(1,)]] * 4
    assert len(digests_of(scene)) == 1


@pytest.mark.parametrize("fields", [Verdict.COUNTS, Verdict.NOT_COUNTED])
def test_a_record_of_a_field_that_a_match_made_here_keeps_it_when_the_tracks_part(
    scene: AnimalsApart, fields: Verdict
) -> None:
    stays, joined = _matched_in_order(scene)
    scene.answer(1, joined, "Olfatea")
    hers = scene.withhold(1)
    # A person with no track of her own answers S on her computer, so her act names the field of S.
    scene.answer(2, stays, "Olfatea")
    (thirds,) = scene.withhold(2)
    _land_judged(scene, thirds, Verdict.COUNTS, fields=fields)
    scene.pass_a_minute()
    scene.box(0, 0.1, track=stays)
    scene.exchange(in_order=True)

    scene.land(*hers)

    assert len(scene.animals()) == 2
    assert len(digests_of(scene)) == 1


@pytest.mark.parametrize("arrived", ["the answer", "nothing"])
def test_a_field_that_an_expert_answers_after_a_match_made_it_here_stays_once_her_answer_arrives(
    scene: AnimalsApart, arrived: str
) -> None:
    stays, joined = _matched_in_order(scene)
    behaviour = scene.field(stays, behaviour=True)
    expert, _ = land_escalation(scene, behaviour)
    scene.answer(1, joined, "Olfatea")
    waiting = scene.withhold(1)
    # Her operation writes no record of a field, so her answer brings the field of S (UC-16).
    scene.computers[1].service.record_answer(expert, behaviour, value_of(scene, "Corre"))
    hers = scene.withhold(1)
    if arrived == "the answer":
        scene.land(hers.pop())
    scene.pass_a_minute()
    scene.box(0, 0.1, track=stays)
    scene.exchange(in_order=True)

    for act in (*hers, *waiting):
        scene.land(act)

    assert len(scene.animals()) == 2
    assert len(digests_of(scene)) == 1


def _animal_whose_ids_sort(scene: AnimalsApart, first: FieldRole, second: FieldRole) -> TrackId:
    """Let the second person start an animal whose first field has the lower identifier."""
    where, asked = scene.sequences[0], scene.batch.further
    # Each animal lies on the second photo, where no other person's box can match hers.
    while True:
        track = scene.box(1, photo=1)
        ids = [str(field_identifier(where, asked[role][0], track)) for role in (first, second)]
        if ids == sorted(ids):
            return track


def _list_a_species(scene: AnimalsApart) -> str:
    """List an invented species in the species field, on every computer."""
    species, *others = (FieldValueId(uuid.uuid4()) for _ in range(3))
    for computer in scene.computers:
        give_species(computer.own, SpeciesId(species))
        with computer.by_hand() as rows:
            listed = scene.batch.further[FieldRole.SPECIES][0]
            write_value_list(rows, listed, (species, others[0]), others[1])
    return str(species)


@pytest.mark.parametrize(
    ("first", "second"), [(FieldRole.SPECIES, FieldRole.SEX), (FieldRole.SEX, FieldRole.SPECIES)]
)
def test_a_final_sex_stays_final_on_an_animal_whose_species_a_match_brings(
    tmp_path: Path, first: FieldRole, second: FieldRole
) -> None:
    asks = (FieldRole.SPECIES, FieldRole.SEX)
    with AnimalsApart.open(tmp_path, people=4, further=asks) as scene:
        (species_field, _), (sex_field, sexes) = (scene.batch.further[role] for role in asks)
        further = (
            given_value(species_field, _list_a_species(scene)),
            given_value(sex_field, str(sexes["Hembra"])),
        )
        # The author of S only boxed the animal, so S has no field of the species yet.
        stays = scene.box(0, APART)
        scene.exchange(in_order=True)
        joined = _animal_whose_ids_sort(scene, first, second)
        scene.box(1, track=joined)
        scene.exchange(in_order=True)
        for who in (1, 2, 3):
            _answer_every_field(scene, who, joined, *further)
        scene.exchange(in_order=True)

        scene.pass_a_minute()
        scene.box(0, CLOSE, track=stays)
        scene.exchange(in_order=True)

        # PACHA judges the sex after the species, so nobody hears that the sex opened again
        # (D-865, D-943).
        sex = str(field_identifier(scene.sequences[0], sex_field, stays))
        state = "SELECT state FROM field_of_a_sequence WHERE id = ?"
        assert joined not in scene.animals()
        assert scene.computers[0].rows(state, sex) == [("Final",)]
        assert _told(scene) == {}
        assert len(digests_of(scene)) == 1


def test_the_own_record_of_the_animals_field_takes_the_place_of_an_arrival_that_a_match_lent(
    scene: AnimalsApart,
) -> None:
    stays, _ = scene.box(0), scene.box(1, CLOSE)
    scene.exchange()
    scene.answer(0, stays, "Corre")
    scene.answer(1, stays, "Olfatea")
    row = "SELECT arrived_at, arrived_by_match FROM field_of_a_sequence WHERE id = ?"
    behaviour = str(scene.field(stays, behaviour=True))

    scene.land_act_of(1)
    lent = scene.computers[0].rows(row, behaviour)
    scene.land_act_of(0)

    assert lent == [(to_column(stamp_at(scene.minute - 1)), 1)]
    assert scene.computers[0].rows(row, behaviour) == [(to_column(stamp_at(scene.minute)), None)]
    assert len(digests_of(scene)) == 1


def test_a_track_keeps_the_arrivals_of_its_own_fields_when_another_track_parts_from_it(
    scene: AnimalsApart,
) -> None:
    stays, joined = draw_apart(scene)
    scene.answer(0, stays, "Corre")
    scene.answer(1, joined, "Corre")
    scene.exchange()
    arrivals = "SELECT id, arrived_at FROM field_of_a_sequence WHERE track IN (?, ?) ORDER BY id"
    apart = scene.computers[0].rows(arrivals, str(stays), str(joined))
    redraw_to_match(scene, stays)

    sign_overlap(scene, 0.95)

    # An expert is offered only a field that arrived.
    assert scene.computers[0].rows(arrivals, str(stays), str(joined)) == apart
    assert len(apart) == 4
    assert None not in {arrived for _, arrived in apart}


def test_only_the_queue_entries_that_a_record_raised_move_with_a_match(scene: AnimalsApart) -> None:
    stays, joined = draw_apart(scene)
    named, counted_on = scene.field(joined), scene.field(stays)
    with scene.computers[0].by_hand() as rows:
        for reason in ReviewReason:
            rows.execute(
                "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting,"
                " field_of_a_sequence, entered_queue_record) VALUES (?1, ?1, ?2, 1, ?3, '7')",
                (reason.value, to_column(START), str(named)),
            )

    with scene.computers[0].own.transaction() as connection:
        count_rows_elsewhere(connection, named, counted_on)

    moved = scene.computers[0].rows(
        "SELECT reason FROM review_queue_entry WHERE field_of_a_sequence = ? ORDER BY reason",
        str(counted_on),
    )
    # The judge derives the other entries again from the answers and the draws of each field.
    assert moved == [("disagreement of the audit",), ("doubted in an analysis",)]


@pytest.mark.parametrize("names", ["the shared track", "her joined track"])
def test_an_expert_who_hands_the_animals_field_on_holds_it_no_more(
    scene: AnimalsApart, names: str
) -> None:
    stays, joined = draw_apart(scene)
    redraw_to_match(scene, stays)
    expert, assignment = land_escalation(scene, scene.field(stays))

    named = stays if names == "the shared track" else joined
    land_escalation(scene, scene.field(named), sender=expert)

    assert _state_of(scene, assignment) == "Complete"


def test_a_doubt_on_a_joined_tracks_field_waits_for_nobody_once_the_animals_field_is_final(
    scene: AnimalsApart,
) -> None:
    stays, joined = draw_apart(scene)
    expert = new_person(scene, Role.EXPERT)
    scene.pass_a_minute()
    scene.box(0, CLOSE, track=stays)
    for who, track in enumerate((stays, joined, stays)):
        scene.answer(who, track, "Camina")
    # Her computer lacks the answers and the box that matched the tracks.
    doubt = Doubt(reason=ReviewReason.DOUBTED_IN_AN_ANALYSIS, text=None)
    scene.computers[3].service.doubt_field(expert, scene.field(joined), doubt)

    scene.exchange(in_order=True)

    entry = scene.computers[0].rows(
        "SELECT f.state, q.waiting FROM review_queue_entry q"
        " JOIN field_of_a_sequence f ON f.id = q.field_of_a_sequence WHERE q.raised_by = ?",
        str(expert),
    )
    assert entry == [("Final", 0)]


def test_a_review_answer_whose_parts_name_another_field_brings_none(scene: AnimalsApart) -> None:
    stays, _ = draw_apart(scene)
    behaviour = scene.field(stays, behaviour=True)
    expert, _ = land_escalation(scene, scene.field(stays))
    scene.computers[0].service.record_answer(expert, scene.field(stays), value_of(scene, "Animal"))
    (act,) = scene.withhold(0)
    (answer,) = [record for record in act if record.type == "Answer"]
    # A modified program could write the identifier of one field with the parts of another.
    body = {**answer.body, "field_of_a_sequence": str(behaviour)}

    scene.land_everywhere(answer.model_copy(update={"body": body}))

    row = "SELECT id FROM field_of_a_sequence WHERE id = ?"
    assert scene.computers[1].rows(row, str(behaviour)) == []


def test_the_review_batch_of_an_expert_holds_no_field_of_a_joined_track(
    scene: AnimalsApart,
) -> None:
    stays, _ = draw_apart(scene)
    redraw_to_match(scene, stays)
    expert = new_person(scene, Role.EXPERT)
    with scene.computers[0].by_hand() as rows:
        rows.execute(
            "INSERT INTO assignment (id, issued_at, kind, state, holder, assigned_by)"
            " VALUES (?1, ?2, ?3, ?4, ?5, ?5)",
            (
                str(uuid.UUID(int=1)),
                to_column(START),
                AssignmentKind.REVIEW.value,
                AssignmentState.ISSUED.value,
                str(expert),
            ),
        )
        rows.execute(
            "INSERT INTO batch_assignment (id, covered_sequences, batch)"
            ' VALUES (?, \'{"arrival": "1"}\', ?)',
            (str(uuid.UUID(int=1)), str(uuid.UUID(int=2))),
        )
        rows.execute(
            "INSERT INTO held_field (id, period, held, review_batch, field_of_a_sequence)"
            " VALUES ('1', '2', 1, ?, ?)",
            (str(uuid.UUID(int=2)), str(scene.field(stays))),
        )

    held = ReviewReads(scene.computers[0].own.connection).held_rows(expert)

    assert [row.field for row in held] == [scene.field(stays)]
