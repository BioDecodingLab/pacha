"""Three computers that hold the same records derive the same state for every field (QA-4).

The first computer is the one where the answers were made; the second rebuilds its file from
the records in arrival order; the third receives the record files in another order, so late
records make it replay (D-694, C52 of D-1079). The batch asks two fields that the founding gives,
one value per answer and several values per answer (D-688), so the replay rebuilds every row
that the rule reads. A doubt flags one answer, so a computer that lands the answer before its doubt
must judge the field again when the doubt lands (D-246). The digests of the three files must match,
since the consensus rule runs on every computer and stores no state of its own (D-235, D-1044).
The digests cover the rows of the values that each Final field took and of each rank at which a
species field is Final (D-293), so all three computers keep the same values and ranks too.

Two annotators may also answer one track on two computers before an exchange, and each of them then
creates the track's fields. Every computer keeps one row for each field, with both answers (I-24).
A replay clears the fields and rebuilds them, since a late file may change a verdict (D-370).

A field whose record waits is on its author's computer alone. The records that arrive meanwhile
must therefore give the same rows there as on every other computer (D-370, D-1085).

A review batch holds one row of a field that is answered per animal. Its author's computer picks the
row while the batch waits, and the others pick it later, so every computer must keep the same row.

A late file may refuse the act that created a field after other people answered it. Their answers
count on every computer, so the field must still reach an expert (D-370, UC-16 main.3).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import pytest

from pacha.annotation.defaults import DEFAULT_RULE, FieldRole
from pacha.shared_kernel.dtos import Answer
from pacha.shared_kernel.enumerations import AnswerKind, ReviewReason, Role
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId, TrackId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import check_every_landing, copy_seeded_rows, replayed_digest
from tests.support.answers import give_facts, given_value
from tests.support.bus import arrival, stamp_at
from tests.support.consensus import (
    FoundedBatch,
    Voter,
    draw_nothing,
    land_waiting,
    open_track,
    record_track,
    take_batch,
)
from tests.support.fields import EXPERT
from tests.support.take import Scene
from tests.support.value_tables import species_row, species_table

_CATS = species_table(
    species_row("Tigrillo", "Leopardus tigrinus", order="Carnivora", family="Felidae"),
    species_row("Margay", "Leopardus wiedii", order="Carnivora", family="Felidae"),
    species_row("Gato manchado", "Leopardus", order="Carnivora", family="Felidae"),
)


def _vote(batch: FoundedBatch) -> list[Record]:
    """Let four annotators answer, one of them twice, and a fifth flag the observation type.

    Returns:
        Every arrived record, in arrival order.
    """
    voters = [batch.take() for _ in range(5)]
    batch.arrive_waiting()
    batch.answer(voters[0], "Animal", "Camina", "Olfatea")
    batch.arrive_waiting()
    batch.answer(voters[0], "Animal", "Camina")
    for voter, behaviours in zip(
        voters[1:4], (("Camina",), ("Camina",), ("Camina", "Olfatea")), strict=True
    ):
        batch.answer(voter, "Animal", *behaviours)
    batch.flag(voters[4], "Camina")
    batch.arrive_waiting()
    return _arrived(batch.world)


def _arrived(world: PartitionWorld) -> list[Record]:
    # The world's history holds the founding and the partition's records too, in arrival order.
    history = world.history.arrivals
    return [history[key].record for key in sorted(history)]


def _name_cats(world: PartitionWorld) -> list[Record]:
    """Let an expert fill the species list and four annotators name the cat of one track.

    Two answer Leopardus tigrinus, one Leopardus wiedii and one the genus Leopardus.

    Returns:
        Every arrived record, in arrival order.
    """
    founding = founding_record(world.clock)
    world.arrive(founding)
    species = ObservationFieldId(
        uuid.uuid5(founding.identifier, f"annotation: observation field: {FieldRole.SPECIES.value}")
    )
    world.people.give(EXPERT, Role.EXPERT)
    world.service.add_field_values(EXPERT, species, _CATS)
    land_waiting(world)
    values = {
        str(name): str(value)
        for name, value in world.rows("SELECT scientific_name, id FROM species")
    }
    offer = Scene(world).annotation_batch(sequences=1, founded=(species,))
    world.media.sizes[offer.batch] = 1_000
    track = open_track(world, offer.sequences[0])
    voters = [take_batch(world, offer) for _ in range(4)]
    land_waiting(world)
    names = ("Leopardus tigrinus", "Leopardus tigrinus", "Leopardus wiedii", "Leopardus")
    for voter, name in zip(voters, names, strict=True):
        record_track(world, voter, offer.sequences[0], track, given_value(species, values[name]))
    land_waiting(world)
    return _arrived(world)


def test_three_computers_with_the_same_records_derive_the_same_states(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = FoundedBatch.found(world)
        records = _vote(batch)
        states = batch.states()
        final_values = world.rows(
            "SELECT f.field, v.field_value FROM field_of_a_sequence_final_values v"
            " JOIN field_of_a_sequence f ON f.id = v.field_of_a_sequence"
        )
        first = database_digest(world.own.connection)

        second = replayed_digest(tmp_path / "second", records, live=world)
        late_first = list(reversed(range(len(records))))
        third = replayed_digest(tmp_path / "third", records, live=world, landing=late_first)

    # The flag holds the observation type Open while no expert answered. Nobody flagged the
    # behaviour, which becomes Final with «Olfatea» absent by four answers to one.
    assert states == [("Open", 5.545176), ("Final", 4.158882)]
    assert final_values == [(str(batch.behaviours[0]), str(batch.behaviours[1]["Camina"]))]
    assert first == second == third


def test_any_order_of_receiving_the_records_gives_the_same_file(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        records = _vote(FoundedBatch.found(world))

        check_every_landing(tmp_path, records, world)


def test_three_computers_with_the_same_records_derive_the_same_ranks(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        records = _name_cats(world)
        ranks = world.rows(
            "SELECT r.rank, r.taxon, s.scientific_name FROM field_of_a_sequence_final_ranks r"
            " LEFT JOIN species s ON s.id = r.field_value"
        )
        states = world.rows("SELECT state FROM field_of_a_sequence")
        first = database_digest(world.own.connection)

        second = replayed_digest(tmp_path / "second", records, live=world)
        late_first = list(reversed(range(len(records))))
        third = replayed_digest(tmp_path / "third", records, live=world, landing=late_first)
        check_every_landing(tmp_path, records, world)

    # Four agree on the genus, and the species that leads is 1.39 points ahead. No version accepts
    # the genus, so the field stays Open while its genus, family and order are Final.
    assert states == [("Open",)]
    assert sorted(ranks) == [
        ("family", "family felidae", None),
        ("genus", "genus leopardus", "Leopardus"),
        ("order", "order carnivora", None),
    ]
    assert first == second == third


@contextmanager
def _another_computer(folder: Path, first: PartitionWorld) -> Iterator[PartitionWorld]:
    """Open the file of a computer where every record that reached the first one arrived too."""
    with PartitionWorld.open(folder) as computer:
        copy_seeded_rows(first.own, computer.own)
        computer.people.readings = first.people.readings  # One organisation's people and roles.
        computer.history.land(*first.history.arrivals.values())
        computer.bus.catch_up()
        yield computer


def _land_file(computer: PartitionWorld, act: list[Record], minute: int) -> None:
    computer.history.land(*(arrival(record, minute) for record in act))
    computer.bus.catch_up()


def _land_everywhere(computers: Sequence[PartitionWorld], act: list[Record], minute: int) -> None:
    for computer in computers:
        _land_file(computer, act, minute)


def _answer_before_an_exchange(
    batch: FoundedBatch, she: Voter, he: Voter, his: PartitionWorld
) -> tuple[list[Record], list[Record]]:
    """Let two annotators answer one track, each on a computer that lacks the other's answers.

    Args:
        batch: The batch, on her computer.
        she: The annotator of the batch's computer.
        he: The other annotator.
        his: The other annotator's computer.

    Returns:
        The records of her act, then those of his act.
    """
    with batch.world.outbox.held() as held:
        batch.answer(he, "Animal", "Camina")
    his_act = list(held)  # pylint: disable=not-an-iterable  # held() yields a list.
    his.outbox.append(*his_act)
    batch.answer(she, "Animal", "Camina")
    return list(batch.world.outbox.appended[-1]), his_act


def _creations(act: list[Record]) -> set[str]:
    return {str(record.identifier) for record in act if record.type == "FieldOfASequence"}


def test_two_computers_that_answer_one_track_before_an_exchange_share_its_fields(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "hers") as hers:
        batch = FoundedBatch.found(hers)
        voters = batch.take(), batch.take()
        batch.arrive_waiting()
        with (
            _another_computer(tmp_path / "his", hers) as his,
            _another_computer(tmp_path / "third", hers) as third,
        ):
            her_act, his_act = _answer_before_an_exchange(batch, *voters, his)
            sent_first = hers.minutes + 1

            # Her file is stamped first. The third computer receives it last.
            for computer in (hers, his):
                _land_file(computer, her_act, sent_first)
                _land_file(computer, his_act, sent_first + 1)
            _land_file(third, his_act, sent_first + 1)
            _land_file(third, her_act, sent_first)

            digests = {database_digest(each.own.connection) for each in (hers, his, third)}
            states = batch.states()
            arrivals = third.rows("SELECT arrived_at FROM field_of_a_sequence")

    # Each act created both fields, and no two records share an identifier, since a reused one
    # would count once (UC-10 E17.2, D-583).
    assert (len(_creations(her_act)), len(_creations(his_act))) == (2, 2)
    assert not _creations(her_act) & _creations(his_act)
    # The two rows, one per field, keep the arrival of her file, which is the earlier (D-1091).
    assert arrivals == [(to_column(stamp_at(sent_first)),)] * 2
    # Both answers count on each row, since two weights of 1.386294 give its lead (D-235).
    assert states == [("Open", 2.772588), ("Open", 2.772588)]
    assert len(digests) == 1


@pytest.mark.parametrize(
    ("before", "after"),
    [(Verdict.COUNTS, Verdict.NOT_COUNTED), (Verdict.NOT_COUNTED, Verdict.COUNTS)],
)
def test_a_late_file_that_changes_the_verdict_on_a_field_changes_its_row_on_every_computer(
    tmp_path: Path, before: Verdict, after: Verdict
) -> None:
    with PartitionWorld.open(tmp_path / "first") as first:
        batch = FoundedBatch.found(first)
        she = batch.take()
        batch.arrive_waiting()
        with _another_computer(tmp_path / "second", first) as second:
            batch.take()
            late = arrival(first.outbox.appended[-1][0], first.minutes + 1)
            batch.answer(she, "Animal", "Camina")
            act, sent = first.outbox.appended[-1], first.minutes + 2
            judged_again = [arrival(record, sent, after) for record in act]

            # The late file changes who may answer, so the exchange judges her act again (D-370).
            first.history.land(*(arrival(record, sent, before) for record in act))
            first.bus.catch_up()
            first.history.arrivals.update({each.key: each for each in judged_again})
            first.history.land(late)
            first.bus.catch_up()
            second.history.land(late, *judged_again)
            second.bus.catch_up()

            rows = first.rows("SELECT arrived_at, refused FROM field_of_a_sequence")
            digests = {database_digest(each.own.connection) for each in (first, second)}

    counted = (to_column(stamp_at(sent)), 0)
    assert rows == [counted if after is Verdict.COUNTS else (None, 1)] * 2
    assert len(digests) == 1


def _agree_while_her_answer_waits(
    batch: FoundedBatch, she: Voter, others: Sequence[Voter], computers: Sequence[PartitionWorld]
) -> list[Record]:
    """Let her answer a second animal, and let the others agree on the first one elsewhere.

    The files of the others reach every computer. Her file stays on her computer, whose
    subscriber has already handled its records, so the second animal has fields there alone.

    Args:
        batch: The batch, on her computer.
        she: The annotator whose answer waits.
        others: The annotators who agree on the first animal.
        computers: Her computer and another one, which both hold the track of the second animal.

    Returns:
        The records of her act.
    """
    ((second_animal,),) = batch.world.rows(
        "SELECT id FROM track WHERE sequence = ? AND id != ?",
        str(batch.sequence),
        str(batch.track),
    )
    with_second_animal = dataclasses.replace(batch, track=TrackId(uuid.UUID(str(second_animal))))
    with_second_animal.answer(she, "Animal", "Olfatea")
    her_act = list(batch.world.outbox.appended[-1])
    for minute, other in enumerate(others, start=batch.world.minutes + 1):
        with batch.world.outbox.held() as held:
            batch.answer(other, "Animal", "Camina")
        act = list(held)  # pylint: disable=not-an-iterable  # held() yields a list.
        _land_everywhere(computers, act, minute)
    return her_act


def _free_unanswered(batch: FoundedBatch) -> list[Record]:
    """Let a new coordinator free the sequences that nobody answered.

    Args:
        batch: The batch, on the coordinator's computer.

    Returns:
        The records of the freeing.
    """
    batch.world.service.free_unanswered_sequences(
        batch.world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR),
        batch.offer.batch,
        "nobody answered it",
        warning_confirmed=True,
    )
    return list(batch.world.outbox.appended[-1])


def test_a_field_that_waits_leaves_the_same_random_check_on_every_computer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The founding's rule draws every Final sequence.
    drawing = dataclasses.replace(DEFAULT_RULE, random_check_share=1.0)
    monkeypatch.setattr("pacha.annotation.subscriber.DEFAULT_RULE", drawing)
    with PartitionWorld.open(tmp_path / "hers") as hers:
        batch = FoundedBatch.found(hers)
        open_track(hers, batch.sequence)
        she, *others = [batch.take() for _ in range(4)]
        batch.arrive_waiting()
        with _another_computer(tmp_path / "other", hers) as other:
            computers = (hers, other)
            her_act = _agree_while_her_answer_waits(batch, she, others, computers)
            drawn = [
                each.rows("SELECT reason, waiting FROM review_queue_entry") for each in computers
            ]
            _land_everywhere(computers, her_act, hers.minutes + 4)
            digests = {database_digest(each.own.connection) for each in computers}

    # Both fields of the first animal are Final, so the draw takes the sequence without waiting
    # for a field that only her computer holds (D-1085).
    assert drawn == [[("random check", 1)] * 2] * 2
    assert len(digests) == 1


# Three annotators who agree complete the first sequence, so the annotator who answered nothing has
# nothing left once the second sequence is free (UC-06 V8.2). One annotator leaves the first
# sequence incomplete. The annotator whose answer waits then still owes it when the freeing arrives,
# since no other computer has her answer yet (D-370).
@pytest.mark.parametrize(
    ("agreeing", "whose", "state"), [(3, "idle", "Complete"), (1, "waiting", "Being worked")]
)
def test_an_answer_that_waits_leaves_a_freeing_the_same_assignments_on_every_computer(
    tmp_path: Path, agreeing: int, whose: str, state: str
) -> None:
    with PartitionWorld.open(tmp_path / "hers") as hers:
        batch = FoundedBatch.found(hers, sequences=2)
        open_track(hers, batch.sequence)
        she, idle, *others = [batch.take() for _ in range(2 + agreeing)]
        batch.arrive_waiting()
        holder = {"idle": idle, "waiting": she}[whose].person
        with _another_computer(tmp_path / "other", hers) as other:
            computers = (hers, other)
            her_act = _agree_while_her_answer_waits(batch, she, others, computers)
            _land_everywhere(computers, _free_unanswered(batch), hers.minutes + 4)
            _land_everywhere(computers, her_act, hers.minutes + 5)
            states = [
                each.rows("SELECT state FROM assignment WHERE holder = ?", str(holder))
                for each in computers
            ]
            digests = {database_digest(each.own.connection) for each in computers}

    assert states == [[(state,)]] * 2
    assert len(digests) == 1


# The first animal is answered first, and the row of the second has the lower identifier. The second
# row therefore holds the doubt when the files of both answers share one stamp.
@pytest.mark.parametrize(
    ("minutes_apart", "holder"),
    [(1, 0), (0, 1)],
    ids=["two stamps", "one stamp"],
)
def test_a_review_batch_that_waits_holds_the_same_row_on_every_computer(
    tmp_path: Path, minutes_apart: int, holder: int
) -> None:
    with PartitionWorld.open(tmp_path / "coordinator") as coordinator:
        batch = FoundedBatch.found(coordinator)
        animals = batch.with_more_animals(1)
        she, he = batch.take(), batch.take()
        batch.arrive_waiting()
        with _another_computer(tmp_path / "other", coordinator) as other:
            computers = (coordinator, other)
            minute = coordinator.minutes + 1
            animals[0].answer(she, "Animal", "Camina")
            _land_everywhere(computers, list(coordinator.outbox.appended[-1]), minute)
            Scene(coordinator).review_batch_over(
                ((batch.sequence, batch.kinds[0]),), ReviewReason.FLAG
            )
            lock_and_cut = coordinator.outbox.appended[-2:]
            # The batch waits while the first answer to the other animal arrives. That answer comes
            # a second later, so its records sort after hers under one stamp (D-1091).
            coordinator.clock.advance(dt.timedelta(seconds=1))
            animals[1].answer(he, "Animal", "Camina")
            _land_everywhere(
                computers, list(coordinator.outbox.appended[-1]), minute + minutes_apart
            )
            _land_everywhere(computers, list(lock_and_cut[0]), minute + 2)
            _land_everywhere(computers, list(lock_and_cut[1]), minute + 3)

            held = [each.rows("SELECT field_of_a_sequence FROM held_field") for each in computers]
            digests = {database_digest(each.own.connection) for each in computers}

    assert held == [[(str(animals[holder].kind_row),)]] * 2
    assert len(digests) == 1


def test_an_expert_takes_a_review_batch_whose_flagged_animals_wait_beside_a_final_one(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = FoundedBatch.found(world)
        final, *flagged = batch.with_more_animals(2)
        # A Final animal that the random check drew would wait for her too.
        draw_nothing(world)
        voters = [batch.take() for _ in range(5)]
        for voter in voters[:3]:
            final.answer(voter, "Animal", "Camina")
        for animal, voter in zip(flagged, voters[3:], strict=True):
            animal.flag(voter, "Camina")
        batch.arrive_waiting()
        review = Scene(world).review_batch_over(
            ((batch.sequence, batch.kinds[0]),), ReviewReason.FLAG
        )
        batch.arrive_waiting()
        held = world.rows("SELECT field_of_a_sequence FROM held_field")

        needs = world.service.list_batch_field_needs(
            world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR), review.batch
        )
        expert = world.people.give(PersonId(uuid.uuid4()), Role.EXPERT)
        taken = take_batch(world, review, expert)

        holders = world.rows("SELECT holder FROM assignment WHERE id = ?", str(taken.assignment))

    # The batch holds the Final row, and the two flagged animals still wait for her (UC-16 V4).
    assert held == [(str(final.kind_row),)]
    assert {str(each.sequence_field) for each in needs if each.agreeing_answers_needed > 0} == {
        str(animal.kind_row) for animal in flagged
    }
    assert holders == [(str(expert),)]


def _cut_and_take(batch: FoundedBatch, minute: int) -> Voter:
    """Cut a review batch over the observation type of the first sequence and let an expert take it.

    Args:
        batch: The annotation batch, on the coordinator's computer.
        minute: The minute at which the lock arrives; the cut and the take follow it.

    Returns:
        The expert and her assignment.
    """
    world = batch.world
    review = Scene(world).review_batch_over(((batch.sequence, batch.kinds[0]),), ReviewReason.FLAG)
    lock, cut = world.outbox.appended[-2:]
    _land_file(world, list(lock), minute)
    _land_file(world, list(cut), minute + 1)
    expert = take_batch(world, review, world.people.give(PersonId(uuid.uuid4()), Role.EXPERT))
    _land_file(world, list(world.outbox.appended[-1]), minute + 2)
    return expert


def _land_late(world: PartitionWorld, late: Record, act: list[Record], minute: int) -> None:
    """Land a late file that changes who may answer, so the exchange refuses an earlier act (D-370).

    Args:
        world: The computer that receives the file.
        late: The record of the late file.
        act: The records of the act, which counted until now.
        minute: The minute of the act's stamp; the late file's stamp is a minute earlier.
    """
    refused = [arrival(record, minute, Verdict.NOT_COUNTED) for record in act]
    world.history.arrivals.update({each.key: each for each in refused})
    _land_file(world, [late], minute - 1)


@pytest.mark.parametrize("cut_first", [False, True], ids=["before the cut", "after the take"])
def test_a_flagged_field_whose_record_a_late_file_refused_still_reaches_an_expert(
    tmp_path: Path,
    cut_first: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    with PartitionWorld.open(tmp_path / "world") as world:
        batch = FoundedBatch.found(world)
        give_facts(world, [batch.sequence])
        she, flagger = batch.take(), batch.take()
        batch.arrive_waiting()
        minute = world.minutes
        batch.take()
        late = world.outbox.appended[-1][0]
        batch.answer(she, "Animal", "Camina")
        her_act = list(world.outbox.appended[-1])
        _land_file(world, her_act, minute + 2)
        batch.flag(flagger, "Camina")
        _land_file(world, list(world.outbox.appended[-1]), minute + 3)

        expert = _cut_and_take(batch, minute + 4) if cut_first else None
        _land_late(world, late, her_act, minute + 2)
        expert = expert or _cut_and_take(batch, minute + 4)

        shown = world.service.get_next_doubtful_field(
            expert.person, expert.assignment, local_media_only=False
        )
        assert shown is not None
        answer = Answer(
            kind=AnswerKind.VALUE,
            value=str(batch.kinds[1]["Animal"]),
            rank=None,
            count=None,
            comment=None,
            tracks=(),
        )
        world.service.record_answer(expert.person, batch.kind_row, answer)
        _land_file(world, list(world.outbox.appended[-1]), minute + 7)
        with _another_computer(tmp_path / "other", world) as other:
            digests = {database_digest(each.own.connection) for each in (world, other)}
        fields = world.rows("SELECT DISTINCT arrived_at, refused FROM field_of_a_sequence")

    # The refused fields keep the arrival of the flagger's file, whose answers count.
    assert [each.field for each in shown.fields] == [batch.kind_row]
    assert fields == [(to_column(stamp_at(minute + 3)), 1)]
    assert len(digests) == 1
