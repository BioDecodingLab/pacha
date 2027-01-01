"""An exchange's report lists the fields whose state it changed, from Annotation's notes (UC-10).

The answers of a founded batch go through the service, the outbox and the bus into Annotation's
real file, and a fake says which exchange brought each record. ``FieldView`` then reads the list
from the file, as Synchronisation and membership does for ``get_exchange_report`` (D-1057, D-1114).
"""

import uuid
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import Answer, FieldNeed, FieldStateChange
from pacha.shared_kernel.enumerations import AnswerKind, FieldReaders, FieldState, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.views import ExchangeLog, FieldView, OwnerFile
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import copy_seeded_rows
from tests.support.bus import arrival
from tests.support.consensus import FakeExperts, FoundedBatch, Voter
from tests.support.exchanges_of_records import FakeExchanges

_ANIMAL, _PERSON, _VEHICLE, _WALKS = "Animal", "Persona", "Vehículo", "Camina"
_ANNOTATOR: Final = frozenset({Role.ANNOTATOR})


@pytest.fixture(name="exchanges")
def _exchanges() -> FakeExchanges:
    return FakeExchanges()


@pytest.fixture(name="world")
def _world(tmp_path: Path, exchanges: FakeExchanges) -> Iterator[PartitionWorld]:
    with PartitionWorld.open(
        tmp_path / "world", experts=FakeExperts(), exchanges=exchanges
    ) as world:
        yield world


def _taken(world: PartitionWorld, people: int) -> tuple[FoundedBatch, list[Voter]]:
    # Everyone takes the batch first, since a batch with nothing open takes nobody.
    batch = FoundedBatch.found(world)
    voters = [batch.take() for _ in range(people)]
    batch.arrive_waiting()
    return batch, voters


def _taken_over_two_sequences(
    world: PartitionWorld, people: int
) -> tuple[FoundedBatch, FoundedBatch, list[Voter]]:
    first, second = FoundedBatch.found(world, sequences=2).with_the_next_sequence()
    voters = [first.take() for _ in range(people)]
    first.arrive_waiting()
    return first, second, voters


def _answers(
    batch: FoundedBatch, kind: str, *voters: Voter, behaviour: str = _WALKS
) -> list[Record]:
    # The records of the answers, which wait until an exchange brings them.
    records: list[Record] = []
    for voter in voters:
        batch.answer(voter, kind, behaviour)
        records += batch.world.outbox.appended[-1]
    return records


def _answer_of_an_expert(batch: FoundedBatch, kind: str) -> list[Record]:
    # An expert answers the observation type alone, on a Final field too (UC-18 main.1).
    expert = batch.world.people.give(PersonId(uuid.uuid4()), Role.EXPERT)
    value = str(batch.kinds[1][kind])
    answer = Answer(
        kind=AnswerKind.VALUE, value=value, rank=None, count=None, comment=None, tracks=()
    )
    batch.world.service.record_answer(expert, batch.kind_row, answer)
    return list(batch.world.outbox.appended[-1])


def _bring(
    world: PartitionWorld, exchanges: FakeExchanges, records: Sequence[Record]
) -> ExchangeLog:
    exchange = exchanges.bring(*records)
    world.arrive(*records)
    return exchange


def _kinds_changed(
    batch: FoundedBatch,
    exchanges: ExchangeLog | Sequence[ExchangeLog],
    reader: PersonId | None = None,
    roles: frozenset[Role] = _ANNOTATOR,
    *,
    file_of: PartitionWorld | None = None,
) -> list[FieldStateChange]:
    # The changes of the observation type alone, over one exchange or several. A reader left out
    # holds no batch.
    reader = PersonId(uuid.uuid4()) if reader is None else reader
    view = FieldView(OwnerFile.of((file_of or batch.world).folder, Module.ANNOTATION))
    covered = [exchanges] if isinstance(exchanges, ExchangeLog) else exchanges
    changes = view.changed_by(covered, reader, roles)
    return [change for change in changes if change.observation_field == batch.kinds[0]]


def _final(batch: FoundedBatch, value: str | None) -> FieldStateChange:
    return FieldStateChange(
        sequence=batch.sequence,
        observation_field=batch.kinds[0],
        state=FieldState.FINAL,
        final_value=value,
        still_needed=None,
    )


def _open(batch: FoundedBatch, needed: int) -> FieldStateChange:
    need = FieldNeed(field=batch.kinds[0], state=FieldState.OPEN, answers_still_needed=needed)
    return FieldStateChange(
        sequence=batch.sequence,
        observation_field=batch.kinds[0],
        state=FieldState.OPEN,
        final_value=None,
        still_needed=need,
    )


def test_an_exchange_lists_each_field_that_became_final_once_with_its_value(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, voters = _taken(world, 3)
    first = _bring(world, exchanges, _answers(batch, _ANIMAL, voters[0]))
    after_one_answer = _kinds_changed(batch, first)

    last = _bring(world, exchanges, _answers(batch, _ANIMAL, *voters[1:]))

    view = FieldView(OwnerFile.of(world.folder, Module.ANNOTATION))
    listed = view.changed_by([last], PersonId(uuid.uuid4()), _ANNOTATOR)
    assert after_one_answer == [_open(batch, 2)]
    assert sorted((change.observation_field, change.final_value) for change in listed) == sorted(
        [(batch.kinds[0], _ANIMAL), (batch.behaviours[0], _WALKS)]
    )
    assert _kinds_changed(batch, last) == [_final(batch, _ANIMAL)]


def test_an_exchange_that_leaves_a_field_as_it_found_it_does_not_list_the_field(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, voters = _taken(world, 3)
    _bring(world, exchanges, _answers(batch, _ANIMAL, voters[0]))

    second = _bring(world, exchanges, _answers(batch, _ANIMAL, voters[1]))

    assert batch.states()[0][0] == FieldState.OPEN.value
    assert not _kinds_changed(batch, second)


def test_two_fields_that_an_exchange_leaves_in_different_states_each_keep_their_own(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, voters = _taken(world, 4)
    # The behaviours differ, so the exchange leaves the type Final and the behaviour Open.
    records = [
        record
        for voter, behaviour in zip(voters[:3], (_WALKS, "Corre", "Come"), strict=True)
        for record in _answers(batch, _ANIMAL, voter, behaviour=behaviour)
    ]
    _bring(world, exchanges, records)
    after_the_first = [state for state, _ in batch.states()]

    exchange = _bring(world, exchanges, _answers(batch, _ANIMAL, voters[3], behaviour="Olfatea"))

    view = FieldView(OwnerFile.of(world.folder, Module.ANNOTATION))
    assert after_the_first == [FieldState.FINAL.value, FieldState.OPEN.value]
    assert [state for state, _ in batch.states()] == after_the_first
    assert not view.changed_by([exchange], PersonId(uuid.uuid4()), _ANNOTATOR)


def test_an_animal_that_an_exchange_brings_as_final_leaves_a_final_field_out_of_the_report(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, voters = _taken(world, 3)
    first, second = batch.with_more_animals(1)
    _bring(world, exchanges, _answers(first, _ANIMAL, *voters))
    records = _answers(second, _ANIMAL, *voters)

    exchange = _bring(world, exchanges, records)

    # The record of the second animal's field comes first. Its row was not there before it, so the
    # field was Final and stays Final (D-269).
    assert records[0].type == "FieldOfASequence"
    assert not _kinds_changed(batch, exchange)


def test_an_exchange_lists_only_the_sequence_whose_field_it_changed(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    first, second, voters = _taken_over_two_sequences(world, 4)
    earlier = [*_answers(first, _ANIMAL, *voters[:3]), *_answers(second, _ANIMAL, voters[0])]
    _bring(world, exchanges, earlier)

    answers = [*_answers(first, _ANIMAL, voters[3]), *_answers(second, _ANIMAL, *voters[1:3])]
    exchange = _bring(world, exchanges, answers)

    # The first sequence was Final and stays Final, and the exchange brought an answer to both.
    assert _kinds_changed(first, exchange) == [_final(second, _ANIMAL)]


@pytest.mark.parametrize("at_once", [True, False], ids=["one exchange", "two exchanges"])
def test_a_field_that_leaves_final_and_returns_is_listed_only_when_an_exchange_ends_between(
    world: PartitionWorld, exchanges: FakeExchanges, *, at_once: bool
) -> None:
    batch, voters = _taken(world, 8)
    _bring(world, exchanges, _answers(batch, _ANIMAL, *voters[:3]))
    dissent = _answers(batch, _PERSON, voters[3])
    agreeing = _answers(batch, _ANIMAL, *voters[4:])

    if at_once:
        later = [_bring(world, exchanges, [*dissent, *agreeing])]
    else:
        later = [_bring(world, exchanges, records) for records in (dissent, agreeing)]

    expected = [] if at_once else [_final(batch, _ANIMAL)]
    assert batch.states()[0][0] == FieldState.FINAL.value
    assert [_kinds_changed(batch, exchange) for exchange in later] == [expected] * len(later)


def test_several_exchanges_list_what_differs_before_the_first_and_after_the_last(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, voters = _taken(world, 8)
    # The three behaviours differ, so the behaviour stays Open when the type becomes Final.
    answers = [
        _answers(batch, _ANIMAL, voter, behaviour=behaviour)
        for voter, behaviour in zip(voters[:3], (_WALKS, "Corre", "Come"), strict=True)
    ]
    opened = _bring(world, exchanges, [*answers[0], *answers[1]])
    closed = _bring(world, exchanges, answers[2])
    disputed = _bring(world, exchanges, _answers(batch, _PERSON, voters[3]))
    agreed = _bring(world, exchanges, _answers(batch, _ANIMAL, *voters[4:]))

    from_nothing = _kinds_changed(batch, [opened, closed])
    view = FieldView(OwnerFile.of(world.folder, Module.ANNOTATION))
    at_last = view.changed_by([disputed, agreed], PersonId(uuid.uuid4()), _ANNOTATOR)
    of_all = _kinds_changed(batch, [agreed, opened, disputed, closed])

    assert from_nothing == of_all == [_final(batch, _ANIMAL)]
    # The type left Final and returned to it, and the behaviour became Final.
    assert [(change.observation_field, change.final_value) for change in at_last] == [
        (batch.behaviours[0], _WALKS)
    ]


def test_a_file_that_comes_late_changes_only_the_list_of_the_exchange_that_brought_it(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, voters = _taken(world, 3)
    early = _answers(batch, _ANIMAL, *voters[1:])
    first_answer = _answers(batch, _ANIMAL, voters[0])
    # The two early answers take earlier stamps than the first one that reaches this computer.
    stamps = range(world.minutes + 1, world.minutes + 1 + len(early))
    world.minutes += len(early)
    monday = _bring(world, exchanges, first_answer)

    tuesday = exchanges.bring(*early)
    world.history.land(
        *(arrival(record, minute) for record, minute in zip(early, stamps, strict=True))
    )
    world.bus.catch_up()

    # The replay in the order of the stamps makes the field Final at Monday's record, and still
    # Tuesday's exchange is the one that changed what the person saw.
    assert _kinds_changed(batch, monday) == [_final(batch, _ANIMAL)]
    assert _kinds_changed(batch, tuesday) == [_final(batch, _ANIMAL)]


def test_a_replay_gives_every_exchange_the_same_list(
    world: PartitionWorld, exchanges: FakeExchanges, tmp_path: Path
) -> None:
    batch, voters = _taken(world, 9)
    answers = [_answers(batch, _ANIMAL, *voters[:3]), _answers(batch, _PERSON, voters[3])]
    answers += [_answers(batch, _ANIMAL, *voters[4:])]
    brought = [_bring(world, exchanges, records) for records in answers]
    before = [_kinds_changed(batch, exchange) for exchange in brought]

    with PartitionWorld.open(
        tmp_path / "rebuilt", experts=world.experts, exchanges=exchanges
    ) as rebuilt:
        copy_seeded_rows(world.own, rebuilt.own)
        rebuilt.people.readings = world.people.readings
        rebuilt.history.land(*world.history.arrivals.values())
        rebuilt.bus.catch_up()
        from_an_empty_file = [
            _kinds_changed(batch, exchange, file_of=rebuilt) for exchange in brought
        ]
    # A record that lands before the last one makes the live file replay every record.
    world.receive(_answers(batch, _ANIMAL, voters[3]), (1, 0))

    assert before == [[_final(batch, _ANIMAL)]] * 3
    assert from_an_empty_file == before
    assert [_kinds_changed(batch, exchange) for exchange in brought] == before


def test_a_late_answer_that_leaves_a_final_field_as_it_was_is_not_listed(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, voters = _taken(world, 4)
    answers = [_answers(batch, _ANIMAL, voter) for voter in voters]
    late = answers.pop(1)
    # The late answer takes the stamps between the first answer and the second one that came.
    first = world.minutes + 1
    stamped = {
        record.identifier: arrival(record, first + place)
        for place, record in enumerate([*answers[0], *late, *answers[1], *answers[2]])
    }
    monday = [record for act in answers for record in act]
    exchanges.bring(*monday)
    world.history.land(*(stamped[record.identifier] for record in monday))
    world.bus.catch_up()

    tuesday = exchanges.bring(*late)
    world.history.land(*(stamped[record.identifier] for record in late))
    world.bus.catch_up()

    # The replay passes the late answer while the field is Open, and the person saw it Final.
    assert batch.states()[0][0] == FieldState.FINAL.value
    assert not _kinds_changed(batch, tuesday)


@pytest.mark.parametrize(
    "elsewhere", [True, False], ids=["another sequence", "another field of the sequence"]
)
def test_an_exchange_of_other_fields_keeps_the_last_state_of_a_field_for_a_late_answer(
    world: PartitionWorld, exchanges: FakeExchanges, *, elsewhere: bool
) -> None:
    first, second, voters = _taken_over_two_sequences(world, 10)
    _bring(world, exchanges, _answers(first, _ANIMAL, *voters[:3]))
    dissent = _answers(first, _PERSON, voters[3], behaviour="Corre")
    late = _answers(first, _ANIMAL, voters[4])
    agreeing = _answers(first, _ANIMAL, *voters[5:9])
    # One exchange opens both fields and makes them Final again. The late answer has the stamps
    # between the dissent and the answers that agree.
    exchanges.bring(*dissent, *agreeing)
    world.arrive(*dissent)
    after_the_dissent = [state for state, _ in first.states()]
    between = range(world.minutes + 1, world.minutes + 1 + len(late))
    world.minutes += len(late)
    world.arrive(*agreeing)
    others = (
        _answers(second, _ANIMAL, voters[9]) if elsewhere else _answer_of_an_expert(first, _ANIMAL)
    )
    _bring(world, exchanges, others)

    last = exchanges.bring(*late)
    world.history.land(
        *(arrival(record, minute) for record, minute in zip(late, between, strict=True))
    )
    world.bus.catch_up()

    # The replay passes the late answer while the fields are Open, and the person saw them Final.
    view = FieldView(OwnerFile.of(world.folder, Module.ANNOTATION))
    assert after_the_dissent == [FieldState.OPEN.value] * 2
    assert [state for state, _ in first.states()] == [FieldState.FINAL.value] * 2
    assert not view.changed_by([last], PersonId(uuid.uuid4()), _ANNOTATOR)


def test_files_of_one_exchange_that_land_out_of_order_leave_the_state_that_all_of_them_give(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, voters = _taken(world, 8)
    _bring(world, exchanges, _answers(batch, _ANIMAL, *voters[:3]))
    agreeing = _answers(batch, _ANIMAL, *voters[4:])
    dissent = _answers(batch, _PERSON, voters[3])
    records = [*agreeing, *dissent]
    exchange = exchanges.bring(*records)

    # The dissent has the last stamps and lands first, so the field is Open until the rest lands.
    order = [*range(len(agreeing), len(records)), *range(len(agreeing))]
    world.receive(records, order)

    assert batch.states()[0][0] == FieldState.FINAL.value
    assert not _kinds_changed(batch, exchange)


def test_a_field_that_stays_as_it_was_keeps_one_note_however_many_exchanges_touch_it(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, voters = _taken(world, 3)
    _bring(world, exchanges, _answers(batch, _ANIMAL, voters[0]))
    _bring(world, exchanges, _answers(batch, _PERSON, voters[1]))
    last = _bring(world, exchanges, _answers(batch, _VEHICLE, voters[2]))

    noted = world.rows(
        "SELECT exchange, state_before, state_after FROM field_state_change"
        " WHERE sequence = ? AND field = ? ORDER BY started_at",
        str(batch.sequence),
        str(batch.kinds[0]),
    )
    # The first exchange opened the field, and the last note says where the next one starts.
    assert [(before, after) for _, before, after in noted] == [
        (FieldState.UNANNOTATED.value, FieldState.OPEN.value),
        (FieldState.OPEN.value, FieldState.OPEN.value),
    ]
    assert noted[-1][0] == str(last.identifier)


def test_a_field_answered_per_animal_is_listed_once_when_its_last_animal_becomes_final(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, voters = _taken(world, 3)
    first, second = batch.with_more_animals(1)
    answers = [*_answers(first, _ANIMAL, *voters[:2]), *_answers(second, _ANIMAL, voters[0])]
    opened = _bring(world, exchanges, answers)
    while_both_wait = _kinds_changed(batch, opened)

    one_final = _bring(world, exchanges, _answers(first, _ANIMAL, voters[2]))
    while_one_waits = _kinds_changed(batch, one_final)
    both_final = _bring(world, exchanges, _answers(second, _ANIMAL, *voters[1:]))

    # The field needs what its animal with the fewest answers needs, and it is Final only when it
    # is for every animal. Both animals show one value (D-269).
    assert while_both_wait == [_open(batch, 2)]
    assert not while_one_waits
    assert _kinds_changed(batch, both_final) == [_final(batch, _ANIMAL)]


def test_a_field_with_several_final_values_shows_them_as_annotation_does(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, voters = _taken(world, 3)
    names = (_WALKS, "Corre", "Come", "Olfatea")
    for voter in voters:
        batch.answer(voter, _ANIMAL, *names)
    records = [record for act in world.outbox.appended[-3:] for record in act]
    exchange = _bring(world, exchanges, records)

    view = FieldView(OwnerFile.of(world.folder, Module.ANNOTATION))
    listed = view.changed_by([exchange], PersonId(uuid.uuid4()), _ANNOTATOR)

    by_identifier = sorted(names, key=lambda name: str(batch.behaviours[1][name]))
    assert [
        change.final_value for change in listed if change.observation_field == batch.behaviours[0]
    ] == [", ".join(by_identifier)]


def test_a_final_field_whose_value_the_list_lacks_names_no_value(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, voters = _taken(world, 3)
    exchange = _bring(world, exchanges, _answers(batch, _ANIMAL, *voters))

    # A species field may be Final at a genus that the species list does not hold (D-293).
    with world.own.transaction() as connection:
        connection.execute("DELETE FROM field_of_a_sequence_final_values")

    assert _kinds_changed(batch, exchange) == [_final(batch, None)]


def test_a_final_value_stays_out_until_the_reader_has_answered_the_sequence(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    batch, (*voters, reader) = _taken(world, 4)
    # The three behaviours differ, so the behaviour stays Open and still asks her (D-1018).
    for voter, behaviour in zip(voters, (_WALKS, "Corre", "Come"), strict=True):
        batch.answer(voter, _ANIMAL, behaviour)
    exchange = _bring(
        world, exchanges, [record for act in world.outbox.appended[-3:] for record in act]
    )
    to_another = _kinds_changed(batch, exchange)
    before_her_answer = _kinds_changed(batch, exchange, reader.person)

    world.arrive(*_answers(batch, _ANIMAL, reader))

    assert to_another == [_final(batch, _ANIMAL)]
    assert before_her_answer == [_final(batch, None)]
    assert _kinds_changed(batch, exchange, reader.person) == [_final(batch, _ANIMAL)]


def test_a_sequence_left_to_the_reader_hides_no_final_value_of_another_sequence(
    world: PartitionWorld, exchanges: FakeExchanges
) -> None:
    first, second, (*voters, reader) = _taken_over_two_sequences(world, 4)
    records = _answers(first, _ANIMAL, *voters)
    # The behaviours of the second sequence differ, so that sequence alone still asks her.
    for voter, behaviour in zip(voters, (_WALKS, "Corre", "Come"), strict=True):
        records += _answers(second, _ANIMAL, voter, behaviour=behaviour)

    exchange = _bring(world, exchanges, records)

    in_order = sorted(
        [_final(first, _ANIMAL), _final(second, None)], key=lambda change: str(change.sequence)
    )
    assert _kinds_changed(first, exchange, reader.person) == in_order


@pytest.mark.parametrize(
    ("readers", "roles", "listed"),
    [
        (FieldReaders.COORDINATORS_ONLY, {Role.ANNOTATOR, Role.EXPERT}, False),
        (FieldReaders.COORDINATORS_ONLY, {Role.COORDINATOR}, True),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, {Role.ANNOTATOR}, False),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, {Role.EXPERT}, True),
    ],
)
def test_a_restricted_field_is_listed_only_for_the_roles_that_may_read_it(
    world: PartitionWorld,
    exchanges: FakeExchanges,
    readers: FieldReaders,
    roles: set[Role],
    *,
    listed: bool,
) -> None:
    batch, voters = _taken(world, 3)
    exchange = _bring(world, exchanges, _answers(batch, _ANIMAL, *voters))
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET readers = ? WHERE id = ?",
            (readers.value, str(batch.kinds[0])),
        )

    found = _kinds_changed(batch, exchange, roles=frozenset(roles))

    assert found == ([_final(batch, _ANIMAL)] if listed else [])
