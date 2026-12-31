"""The answers of people who boxed one animal apart count on one track (UC-37 main.1, UC-02 V17).

Each test runs over the real SQLite files of the computers, whose service writes every record.
"""

import dataclasses
import uuid
from pathlib import Path

import pytest

from pacha.annotation.consult_reads import ConsultRows
from pacha.annotation.prioritising import unannotated_among
from pacha.annotation.review_reads import ReviewReads
from pacha.annotation.sequence_fields import field_identifier, insert_field_row
from pacha.shared_kernel.dtos import BoxAgreement
from pacha.shared_kernel.enumerations import BatchFilter, FieldProgress, FieldState, Role
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
)
from pacha.shared_kernel.records import new_record_id
from tests.support.animals_apart import AnimalsApart, box_of, digests_of, sign_overlap
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import check_every_landing, copy_seeded_rows
from tests.support.answers import give_facts
from tests.support.bus import arrival, stamp_at
from tests.support.clock import START
from tests.support.discards import discard_record
from tests.support.rule_contract import bare_parameters
from tests.support.rule_versions import COORDINATOR
from tests.support.shown_fields import OPEN_SCOPE


def _box_agreement(scene: AnimalsApart) -> BoxAgreement | None:
    """Give the box score of UC-09 on the first computer, as if the batch were blind."""
    world = scene.computers[0]
    with world.own.transaction() as connection:
        connection.execute("UPDATE annotation_batch SET blind = 1")
    world.people.give(COORDINATOR, Role.COORDINATOR)
    world.reads.agreed[OPEN_SCOPE] = frozenset(scene.sequences)
    asked = {scene.batch.kinds[0]}
    return world.service.get_agreement_figures(COORDINATOR, OPEN_SCOPE, asked, None).box_agreement


@dataclasses.dataclass(frozen=True)
class _FieldReads:
    """What the reads of the module show of one field of an animal.

    Attributes:
        rows: The state of each row that a coordinator sees, with the answers it still needs.
        progress: How far the field has got in the batch.
        need: What the field still needs on the annotator's screen.
        waits: Whether the batch's coordinator reads that the field still waits for answers.
        meets_at: The state of the row at which the field's messages meet, or None when they
            meet at the row of a track that joined another.
        coordinator_reads: The messages that a coordinator reads on the field.
        expert_reads: The messages that an expert reads on it.
    """

    rows: list[tuple[FieldState, int]]
    progress: FieldProgress
    need: tuple[FieldState, int]
    waits: bool
    meets_at: FieldState | None
    coordinator_reads: list[str | None]
    expert_reads: list[str | None]


@dataclasses.dataclass(frozen=True)
class _SequenceReads:
    """What the reads show of a sequence, the same whatever identifiers its rows have.

    Attributes:
        kind: The reads of the observation type.
        behaviour: The reads of the behaviour.
        on_offer: Whether a new annotator is offered the batch, which holds only this sequence.
        unannotated: Whether the sequence can enter a new set of unannotated ones.
        waiting_for_expert: How many fields would wait for an expert if the rule asked for five
            people who agree (UC-37 E4.1).
    """

    kind: _FieldReads
    behaviour: _FieldReads
    on_offer: bool
    unannotated: bool
    waiting_for_expert: int


def _reads_of(scene: AnimalsApart) -> _SequenceReads:
    """Read the first sequence on the first computer, once the batch holds no other."""
    world, batch, sequence = scene.computers[0], scene.batch.offer.batch, scene.sequences[0]
    # Nobody answers the sequence that the batch's own support made, so its open fields would hide
    # whether the batch still offers this one.
    with world.by_hand() as rows:
        rows.execute("DELETE FROM batch_membership WHERE sequence <> ?", (str(sequence),))
    give_facts(world, scene.sequences)
    world.reads.codes.update({each.deployment: "INV01" for each in world.reads.facts.values()})
    newcomer = world.people.give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
    offers = world.service.list_offered_batches(newcomer, BatchFilter.ALL)
    kind, behaviour = (
        _field_reads(scene, field) for field in (scene.batch.kinds[0], scene.batch.behaviours[0])
    )
    ((organisation,),) = world.rows("SELECT organisation_ruled FROM consensus_rule")
    world.people.organisation = OrganisationId(uuid.UUID(str(organisation)))
    warning = world.service.get_rule_feasibility_warning(
        world.people.give(COORDINATOR, Role.COORDINATOR),
        bare_parameters(minimum_agreeing_people=5),
    )
    return _SequenceReads(
        kind=kind,
        behaviour=behaviour,
        on_offer=batch in {offer.batch for offer in offers},
        unannotated=sequence in unannotated_among(world.own.connection, {sequence}),
        waiting_for_expert=0 if warning is None else warning.fields_waiting_for_expert,
    )


def _field_reads(scene: AnimalsApart, field: ObservationFieldId) -> _FieldReads:
    world, batch, sequence = scene.computers[0], scene.batch.offer.batch, scene.sequences[0]
    service, consulted = world.service, ConsultRows(world.own.connection)
    coordinator = world.people.give(COORDINATOR, Role.COORDINATOR)
    expert = world.people.give(PersonId(uuid.uuid4()), Role.EXPERT)
    rows = [row for row in consulted.fields_of({sequence}) if row.field == field]
    asked = sorted((scene.batch.kinds[0], scene.batch.behaviours[0]), key=str)
    progress = dict(zip(asked, consulted.field_progress(batch), strict=True))
    needs = {
        each.field: (each.state, each.answers_still_needed)
        for each in service.list_field_needs(scene.voters[0].person, sequence)
    }
    # The animal has one track, so the messages on its field are those of one row.
    (animal,) = scene.animals()
    on_the_animal = field_identifier(sequence, field, animal)
    return _FieldReads(
        rows=sorted((row.state, row.still_needed) for row in rows),
        progress=progress[field],
        need=needs[field],
        waits=any(
            field in each.waiting_fields
            for each in service.list_waiting_sequences(coordinator, batch)
        ),
        meets_at=_state_where_the_messages_meet(scene, field, on_the_animal),
        coordinator_reads=[each.text for each in consulted.messages_of(on_the_animal)],
        expert_reads=[
            each.text
            for each in ReviewReads(world.own.connection).messages_on(on_the_animal, expert)
        ],
    )


def _state_where_the_messages_meet(
    scene: AnimalsApart, field: ObservationFieldId, on_the_animal: FieldOfASequenceId
) -> FieldState | None:
    """Let a coordinator open a field's messages, which PACHA refuses on a Final row."""
    world = scene.computers[0]
    try:
        world.service.open_field_messages(COORDINATOR, scene.sequences[0], field)
    except InvalidInputError:
        return FieldState.FINAL
    (shown,) = world.outbox.appended[-1]
    return FieldState.OPEN if shown.body["field_of_a_sequence"] == str(on_the_animal) else None


def test_three_people_who_box_the_same_animals_apart_make_each_field_final_everywhere(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path, people=3, sequences=3) as scene:
        for who, share in enumerate((1.0, 0.9, 0.8)):
            for sequence in range(3):
                drawn = scene.box(who, share, sequence=sequence)
                scene.answer(who, drawn, "Camina", sequence=sequence)

        scene.exchange()

        places = [(computer, sequence) for computer in range(3) for sequence in range(3)]
        animals = [len(scene.animals(*place)) for place in places]
        states = [scene.states(*place) for place in places]
        digests = digests_of(scene)

    # Three weights of 1.386294 lead by 4.158882, which the default rule accepts (D-235).
    assert animals == [1] * 9
    assert states == [["Final", "Final"]] * 9
    assert len(digests) == 1


@pytest.mark.parametrize(
    ("behaviours", "doubt"),
    [
        (("Camina", "Camina", "Camina"), None),
        (("Camina", "Camina", "Camina"), "una sombra"),
        (("Camina", "Olfatea", "Corre"), None),
    ],
    ids=["they agree", "one flags the animal with a doubt", "they differ on the behaviour"],
)
def test_an_animal_boxed_apart_reads_as_one_that_three_people_answered_on_a_shared_track(
    tmp_path: Path, behaviours: tuple[str, str, str], doubt: str | None
) -> None:
    found = {}
    for boxed in ("apart", "on a shared track"):
        with AnimalsApart.open(tmp_path / boxed, people=3) as scene:
            first = scene.box(0)
            if boxed == "on a shared track":
                scene.exchange()
            tracks = [
                first,
                *(
                    scene.box(who, share, track=None if boxed == "apart" else first)
                    for who, share in ((1, 0.9), (2, 0.8))
                ),
            ]
            # The first person answers last, so the behaviour's row on her track, which stays,
            # arrives after the rows of the two tracks that join it.
            for who in (1, 2):
                scene.answer(who, tracks[who], behaviours[who], doubt=doubt if who == 2 else None)
            scene.exchange()
            scene.answer(0, first, behaviours[0])
            scene.exchange()
            found[boxed] = _reads_of(scene)

    assert found["apart"] == found["on a shared track"]
    assert found["apart"].kind.expert_reads == ([] if doubt is None else [doubt])


def test_a_match_leaves_out_no_field_of_a_whole_sequence_or_of_a_track_that_a_person_joined(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path, sequences=2) as scene:
        first, second = scene.sequences
        # Her join moves the box of the second track to the first one, which has none left, and
        # ends the second track (UC-02 V7.4).
        kept, ended = scene.box(0), scene.box(0, 0.4)
        scene.delete_animal(0, kept)
        scene.computers[0].service.join_tracks(scene.voters[0].person, first, kept, ended)
        stays, _ = (scene.box(who, share, sequence=1) for who, share in enumerate((1.0, 0.9)))
        scene.exchange()
        kind, behaviour = scene.batch.kinds[0], scene.batch.behaviours[0]
        connection = scene.computers[0].own.connection
        whole = field_identifier(second, behaviour, None)
        with scene.computers[0].by_hand():
            insert_field_row(connection, whole, (second, behaviour, None), "[]")

        shown = ConsultRows(connection).fields_of({first, second})

    # The match took one field out, that of the second person's track in the second sequence.
    assert {row.row for row in shown} == {
        field_identifier(first, kind, kept),
        field_identifier(first, kind, ended),
        field_identifier(second, kind, stays),
        whole,
    }


def test_any_order_of_receiving_the_records_gives_the_same_animals(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path / "scene", people=2) as scene:
        for who, share in enumerate((1.0, 0.9)):
            scene.answer(who, scene.box(who, share), "Camina")
        scene.exchange()
        shown = scene.animals(1)[0]
        scene.answer(1, shown, "Olfatea")
        scene.exchange()
        records, first = scene.records(), scene.computers[0]
        with PartitionWorld.open(tmp_path / "live") as live:
            copy_seeded_rows(first.own, live.own)
            live.people.readings = first.people.readings
            live.arrive(*records)
            matched = live.rows("SELECT counts_on FROM removal_record WHERE counts_on IS NOT NULL")

            check_every_landing(tmp_path, records, live)

    assert matched == [(str(shown),)]


def test_a_later_box_and_answer_name_her_own_track_and_the_match_stays(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        tracks = [scene.box(who, share) for who, share in enumerate((1.0, 0.9))]
        scene.answer(0, tracks[0], "Camina")
        scene.exchange()
        shown = scene.animals(1)

        named = scene.box(1, 0.95, track=shown[0])
        scene.answer(1, shown[0], "Olfatea")
        created = [
            record.body["track"]
            for record in scene.computers[1].outbox.appended[-1]
            if record.type == "FieldOfASequence"
        ]
        waiting = scene.animals(1)
        joined_at = "SELECT arrived_at FROM removal_record WHERE counts_on IS NOT NULL"
        before = scene.computers[0].rows(joined_at)
        scene.exchange()

        # The later records leave the arrival that joined the tracks, which the draw reads (D-1085).
        assert scene.computers[0].rows(joined_at) == before
        after = [scene.animals(computer) for computer in range(2)]
        leads = scene.computers[0].rows(
            "SELECT state, lead FROM field_of_a_sequence WHERE track = ? ORDER BY lead DESC",
            str(tracks[0]),
        )
        digests = digests_of(scene)

    # Her screen shows the other person's track, which arrived first, and her records go on
    # naming her own. Her track had no behaviour field, so her act also creates it there.
    assert shown == waiting == [tracks[0]]
    assert named == tracks[1]
    assert created == [str(tracks[1])]
    assert after == [[tracks[0]]] * 2
    # Both people say «Animal», and their two behaviours differ, so only one field has a lead.
    assert leads == [("Open", 2.772588), ("Open", 0.0)]
    assert len(digests) == 1


def test_a_record_that_waits_joins_no_track(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        hers = scene.box(0)
        scene.exchange()
        his = scene.box(1, 0.9)

        waiting = scene.animals(1)
        scene.exchange()

        arrived = scene.animals(1)

    assert waiting == sorted((hers, his))
    assert arrived == [hers]


def test_a_new_version_of_the_rule_parts_two_tracks_that_overlap_by_less(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        tracks = [scene.box(who, share) for who, share in enumerate((1.0, 0.55))]
        for who, track in enumerate(tracks):
            scene.answer(who, track, "Camina")
        scene.exchange()
        joined = scene.animals()
        # Each field has a record of its own, so the match lends no arrival.
        lent = scene.computers[0].rows(
            "SELECT id FROM field_of_a_sequence WHERE arrived_by_match IS NOT NULL"
        )

        # A version that keeps the overlap comes first, so only the last two versions tell.
        sign_overlap(scene, 0.50)
        sign_overlap(scene, 0.60)
        parted = scene.animals()
        fields = scene.states()
        rows = scene.computers[0].rows(
            "SELECT COUNT(drawn_track) + (SELECT COUNT(named_field) FROM observation)"
            " FROM bounding_box"
        )
        digests = digests_of(scene)

    assert joined == [tracks[0]]
    assert lent == []
    assert parted == sorted(tracks)
    # Each track has its own two fields again, with one answer each.
    assert fields == ["Open"] * 4
    assert rows == [(0,)]
    assert len(digests) == 1


@pytest.mark.parametrize("who", [0, 1], ids=["the track that stayed", "the track that joined"])
def test_a_person_who_deletes_her_boxes_leaves_the_animal_to_the_other_person(
    tmp_path: Path, who: int
) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        tracks = [scene.box(each, share) for each, share in enumerate((1.0, 0.9))]
        scene.exchange()

        scene.delete_animal(who, tracks[0])
        scene.exchange()

        world = scene.computers[0]
        boxes = world.rows("SELECT track, drawn_track FROM bounding_box")
        votes = world.rows(
            "SELECT f.track, a.classified_by FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
        )
        digests = digests_of(scene)

    # The other person's box and answer lie on the track that her records name.
    other = 1 - who
    assert boxes == [(str(tracks[other]), None)]
    assert votes == [(str(tracks[other]), str(scene.voters[other].person))]
    assert len(digests) == 1


@pytest.mark.parametrize(
    ("score", "threshold", "joins"),
    [(0.9, 0.5, True), (0.4, 0.5, False)],
    ids=["a box she saw and kept", "a box under the threshold, hidden from her"],
)
def test_the_box_of_a_blind_person_matches_the_detectors_box_that_another_person_kept(
    tmp_path: Path, *, score: float, threshold: float, joins: bool
) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        detected = scene.detect(0.9, score)
        for computer in scene.computers:
            computer.models.detector_threshold = threshold
        scene.answer(0, detected, "Camina")
        drawn = scene.box(1)
        scene.answer(1, drawn, "Camina")

        scene.exchange(in_order=True)

        animals = [scene.animals(computer) for computer in range(2)]

    assert animals == [[detected] if joins else sorted((detected, drawn))] * 2


def test_a_detectors_box_that_nobody_answered_or_that_its_author_moved_matches_nobody(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        detected = scene.detect(1.0, 0.9)
        drawn = scene.box(1)
        scene.answer(1, drawn, "Camina")
        scene.exchange(in_order=True)
        unanswered = scene.animals()

        scene.box(0, 0.4, track=detected)
        scene.answer(0, detected, "Camina")
        scene.exchange(in_order=True)

        moved = scene.animals()

    assert unanswered == moved == sorted((detected, drawn))


def test_a_discarded_answer_and_its_boxes_match_nobody(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        tracks = [scene.box(who, share) for who, share in enumerate((1.0, 0.9))]
        scene.exchange()
        joined = scene.animals()
        ((hers,),) = scene.computers[0].rows(
            "SELECT id FROM answer WHERE classified_by = ?", str(scene.voters[0].person)
        )

        scene.land_everywhere(discard_record(scene.computers[0], COORDINATOR, hers))

        parted = scene.animals()
        digests = digests_of(scene)

    assert joined == [tracks[0]]
    assert parted == sorted(tracks)
    assert len(digests) == 1


@pytest.mark.parametrize(("placed", "filled", "joins"), [(0.9, 0.3, True), (0.3, 0.9, False)])
def test_the_box_that_a_person_placed_stands_before_the_one_that_pacha_filled(
    tmp_path: Path, *, placed: float, filled: float, joins: bool
) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        tracks = [scene.box(who, share) for who, share in enumerate((1.0, placed))]
        (his,) = [
            record
            for record in scene.computers[1].outbox.appended[-1]
            if record.type == "BoundingBox"
        ]
        scene.exchange()

        box = box_of(filled)
        rectangle = [box.bbox_x, box.bbox_y, box.bbox_width, box.bbox_height]
        body = {**his.body, "kind": "filled", "score": 0.8, "box": rectangle}
        later = {"identifier": new_record_id(START), "body": body}
        scene.land_everywhere(his.model_copy(update=later))

        animals = scene.animals()

    assert animals == ([tracks[0]] if joins else sorted(tracks))


def test_a_final_field_whose_track_joins_the_detectors_track_tells_nobody_that_it_reopened(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path, people=4) as scene:
        detected = scene.detect(1.0, 0.9)
        for computer in scene.computers:
            computer.models.detector_threshold = 0.5
        drawn = scene.box(0, 0.9)
        scene.exchange(in_order=True)
        for who in range(3):
            scene.answer(who, drawn, "Camina")
        scene.exchange(in_order=True)
        world = scene.computers[0]
        final = "SELECT track FROM field_of_a_sequence WHERE state = 'Final'"
        before = world.rows(final)

        scene.answer(3, detected, "Camina")
        scene.exchange(in_order=True)

        after = world.rows(final + " AND track = ?", str(detected))
        told = world.rows("SELECT field_of_a_sequence FROM reopened_field")

    assert before == [(str(drawn),)] * 2
    assert after == [(str(detected),)] * 2
    assert told == []


def test_a_person_whose_answer_was_discarded_no_longer_tells_two_animals_apart(
    tmp_path: Path,
) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        hers = scene.box(0)
        scene.exchange()
        scene.answer(1, hers, "Camina")
        his = scene.box(1, 0.9)
        scene.exchange()
        apart = scene.animals()
        given = scene.computers[0].rows(
            "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE a.classified_by = ? AND f.track = ?",
            str(scene.voters[1].person),
            str(hers),
        )

        answers = [answer for (answer,) in given]
        scene.land_everywhere(discard_record(scene.computers[0], COORDINATOR, *answers))

        joined = scene.animals()

    assert apart == sorted((hers, his))
    assert joined == [hers]


def test_a_replay_joins_a_track_from_the_arrival_of_its_own_record_on(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path) as scene:
        scene.box(0)
        scene.box(1, 0.9)
        scene.box(0, 0.1)
        first, second = scene.computers
        his_act = list(second.outbox.appended[-1])
        her_acts = first.outbox.appended[-2:]
        start = scene.minute + 1
        files = [
            (start, list(her_acts[0])),
            (start + 1, list(her_acts[1])),
            (start + 2, [record for record in his_act if record.type != "Track"]),
            (start + 3, [record for record in his_act if record.type == "Track"]),
        ]

        # The second computer receives one file last, so it replays the two that follow it.
        for computer, order in ((first, (0, 1, 2, 3)), (second, (0, 2, 3, 1))):
            for place in order:
                minute, records = files[place]
                computer.history.land(*(arrival(record, minute) for record in records))
                computer.bus.catch_up()

        joined = first.rows("SELECT arrived_at FROM removal_record WHERE counts_on IS NOT NULL")
        digests = digests_of(scene)

    assert joined == [(to_column(stamp_at(start + 3)),)]
    assert len(digests) == 1


def test_the_box_score_stays_the_same_when_two_tracks_become_one_animal(tmp_path: Path) -> None:
    with AnimalsApart.open(tmp_path, sequences=2) as scene:
        sign_overlap(scene, 0.95)
        shares = (1.0, 0.9)
        drawn = [
            [scene.box(who, share, sequence=sequence) for sequence in range(2)]
            for who, share in enumerate(shares)
        ]
        scene.exchange()
        apart, before = len(scene.animals()), _box_agreement(scene)

        with scene.computers[0].own.transaction() as connection:
            connection.execute("UPDATE consensus_rule SET box_match_overlap = 0.5")
        for who, share in enumerate(shares):
            scene.box(who, share, track=drawn[who][0])
        scene.exchange()
        joined, after = len(scene.animals()), _box_agreement(scene)

    assert (apart, joined) == (2, 1)
    assert before is not None
    assert before.blind_batch_scores
    assert before == after
