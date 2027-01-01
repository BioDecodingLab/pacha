"""A coordinator's change of a field's readers moves the earlier answers by signed copies.

Each test runs whole exchanges over a fake cloud store and real SQLite files. Greta and Nadia are
coordinators and Iker is a volunteer, all invented. The rules come from UC-43 V5.2, V7.4 and E8.3,
from UC-10 V7 and from D-955.
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.
# pylint: disable=too-many-lines  # Every test moves the answers of one group through the helpers here.

import datetime as dt
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn

import pytest
from pydantic import JsonValue

from pacha.shared_kernel.enumerations import (
    FieldReaders,
    FolderKind,
    LateActsChoice,
    RefusedActReason,
    Role,
    SynchronisationTrigger,
)
from pacha.shared_kernel.identifiers import ComputerKeyId, ObservationFieldId, PersonId, RecordId
from pacha.shared_kernel.records import Record, decode_record, encode_record
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.act_check import ActRefusal, ArrivedAct
from pacha.synchronisation.answer_copies import (
    ANSWER_COPY,
    AnswerCopyBody,
    note_fields_of_decisions,
)
from pacha.synchronisation.answer_moves import FieldVersionHandler
from pacha.synchronisation.exchange_store import ExchangeOutcome, ReceivedFile
from pacha.synchronisation.file_parts import record_lines_of
from pacha.synchronisation.incoming import Received
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
    StoredFile,
)
from pacha.synchronisation.records import (
    FILE_STAMPS,
    LATE_ACTS_DECISION,
    LateActsDecisionBody,
    read_body,
)
from pacha.synchronisation.restricted_fields import ANSWER, OBSERVATION_FIELD
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from tests.support.bus import PowerCutError
from tests.support.clock import FakeClock
from tests.support.exchange_world import (
    PERSON,
    Computer,
    EveryActCounts,
    World,
    back_up,
    world_in,
)
from tests.support.misplaced_copy import copies_of
from tests.support.moved_answers import FOLDERS, FieldMoves, FieldRows, KindPlan
from tests.support.store_room import answers_of, grant_role
from tests.support.synchronisation import FakeNotary

_REQUEST: Final = SynchronisationTrigger.REQUEST
_SHARED: Final = FolderKind.SHARED_FOLDER
_COORDINATORS: Final = FolderKind.COORDINATORS_FOLDER
_THIRD: Final = FolderKind.THIRD_FOLDER
_FIELD: Final = ObservationFieldId(uuid.UUID("0190f2a4-0000-7000-8000-00000000000f"))
_EVERYONE: Final = FieldReaders.EVERY_MEMBER
_COORDINATORS_ONLY: Final = FieldReaders.COORDINATORS_ONLY
_EXPERTS_TOO: Final = FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS


class _RefusesSome(EveryActCounts):
    """The arrival check of acts, which refuses the records that the test names."""

    def __init__(self) -> None:
        super().__init__()
        self.refused: set[RecordId] = set()

    def judge(
        self,
        earlier: Iterable[ArrivedAct],
        arriving: Iterable[ArrivedAct],
        holders: Mapping[ComputerKeyId, PersonId],
    ) -> Iterator[tuple[ArrivedAct, ActRefusal | None]]:
        """Refuse the named records for their author's role, and count every other one."""
        del earlier, holders  # The test names the refused records, so no membership decides.
        refusal = ActRefusal(RefusedActReason.ACT_NOT_ALLOWED, "refused by the test")
        for act in arriving:
            yield act, refusal if act.arrival.record.identifier in self.refused else None


class _ClockOfEachReading(FakeClock):
    """The world's clock with one second more at each reading.

    A file that waits to be sent carries its second in its name, so the folder that packs first,
    the shared one, always holds the older file. Only the rule of the order can then send another
    folder's file before it.
    """

    def __init__(self, world: FakeClock) -> None:
        super().__init__(world.current)
        self._world = world
        self._readings = 0

    def now(self) -> dt.datetime:
        """Give the world's instant, later by the readings so far."""
        self._readings += 1
        return self._world.now() + dt.timedelta(seconds=self._readings)


@dataclass
class _Organisation:
    """Two coordinators and a volunteer who answer one field, which every member may read."""

    world: World
    acts: _RefusesSome = field(default_factory=_RefusesSome)
    fields: FieldRows = field(default_factory=lambda: FieldRows({_FIELD: _EVERYONE}))

    def computer(self, name: str, *kinds: FolderKind, backup: Path | None = None) -> Computer:
        """Add a computer that reads and writes the folders of these kinds."""
        return self.world.computer(
            name,
            backup=backup,
            reacts=True,
            plan=KindPlan(kinds),
            kinds={FOLDERS[kind].folder: kind for kind in kinds},
            moves=FieldMoves(self.fields),
            clock=_ClockOfEachReading(self.world.clock),
        )

    def exchange(self, *computers: Computer) -> None:
        """Run one exchange on each computer, some minutes apart."""
        for computer in computers:
            self.world.advance()
            computer.synchronise(_REQUEST)

    def change(
        self,
        computer: Computer,
        number: int,
        readers: FieldReaders,
        *,
        field: ObservationFieldId = _FIELD,
    ) -> Record:
        """Save a version of a field that gives it these readers, as Annotation's act does."""
        self.fields.readers[field] = readers
        return _save(
            computer, OBSERVATION_FIELD, field=str(field), version=number, readers=readers.value
        )

    def sent(self) -> list[tuple[str, Record, bytes]]:
        """List each record in the store as its folder, itself and its line, in upload order."""
        return [
            (path, decode_record(line), line)
            for path, content in self.world.store.files.items()
            for line in record_lines_of(content)
        ]

    def copies_in(self, kind: FolderKind) -> list[AnswerCopyBody]:
        """List the answer copies that lie in a folder, in upload order."""
        return [
            read_body(AnswerCopyBody, record)
            for path, record, _ in self.sent()
            if record.type == ANSWER_COPY and path.startswith(f"{FOLDERS[kind].folder}/")
        ]


def _save(computer: Computer, record_type: str, **body: JsonValue) -> Record:
    record = computer.record(record_type, **body)
    computer.outbox.append(record)
    computer.bus.hand_on_waiting([record])
    return record


def _answer(computer: Computer, value: str = "Bebe") -> Record:
    return _save(computer, ANSWER, field=str(_FIELD), value=value)


def _answers_heard(computer: Computer) -> list[tuple[str, RecordId]]:
    """List the answers that the bus hands to the modules, each with its arrival."""
    return [
        (item.key.stamp.isoformat(), item.record.identifier)
        for item in computer.arrived()
        if item.record.type == ANSWER
    ]


def _last_copy_leaves_before(
    group: _Organisation, act: Record, *, kind: FolderKind = _COORDINATORS
) -> bool:
    """Tell whether every copy in a folder reached the store before the act did (UC-10 V7)."""
    sent = [(path, record) for path, record, _ in group.sent()]
    copies = [
        place
        for place, (path, record) in enumerate(sent)
        if record.type == ANSWER_COPY and path.startswith(f"{FOLDERS[kind].folder}/")
    ]
    return max(copies) < [record.identifier for _, record in sent].index(act.identifier)


@contextmanager
def _refused_folders(group: _Organisation, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Let the store refuse every new folder while the block runs."""

    def refuse(parent: str, names: object) -> None:
        message = f"the store refused a folder in {parent}: {names}"
        raise CloudStoreRefusedError(message)

    with monkeypatch.context() as patch:
        patch.setattr(group.world.store, "make_folders", refuse)
        yield


def _restrict_and_blank(
    group: _Organisation,
    greta: Computer,
    blanked: Record,
    *,
    readers: FieldReaders = _EXPERTS_TOO,
) -> list[Record]:
    """Save a restriction with its setting and the blanking of an answer, as one act."""
    named = {"field": str(_FIELD)}
    act = [
        greta.record(OBSERVATION_FIELD, **named, version=2, readers=readers.value),
        greta.record("FieldConsensusSetting", **named, agreeing_answers=1),
        greta.record(ANSWER, **named, answer=str(blanked.identifier), blanked=True),
    ]
    # The outbox files the records of the act before Annotation hears of any, so the blanking
    # meets the field still open and goes to the shared folder (D-953).
    greta.outbox.append(*act)
    group.fields.readers[_FIELD] = readers
    greta.bus.hand_on_waiting(act)
    return act


def _cut_the_power_in(
    patch: pytest.MonkeyPatch, world: World, computer: Computer
) -> type[Exception]:
    """Cut the power before a download reads the shared folder; no judgement follows a cut."""
    read_file = world.store.read_file

    def cut_the_power(*_judged: object) -> NoReturn:
        message = "the power went out"
        raise PowerCutError(message)

    def read_until_the_cut(path: str) -> bytes:
        if path.startswith(f"{FOLDERS[_SHARED].folder}/"):
            cut_the_power()
        return read_file(path)

    patch.setattr(world.store, "read_file", read_until_the_cut)
    patch.setattr(computer.store, "judge_acts", cut_the_power)
    return PowerCutError


def _fail_the_database_in(
    patch: pytest.MonkeyPatch, world: World, computer: Computer
) -> type[Exception]:
    """Fail the database at the first file of the shared folder; PACHA judges what came before."""
    del world  # The store answers, and only the computer's own file fails.
    successors_of = computer.store.successors_of

    def answer_until_the_error(file: ReceivedFile) -> list[ReceivedFile]:
        if file.path.startswith(f"{FOLDERS[_SHARED].folder}/"):
            message = "disk I/O error"
            raise sqlite3.OperationalError(message)
        return successors_of(file)

    patch.setattr(computer.store, "successors_of", answer_until_the_error)
    return sqlite3.OperationalError


@pytest.fixture(name="group")
def _group(tmp_path: Path) -> Iterator[_Organisation]:
    with _organisation(tmp_path) as made:
        yield made


@contextmanager
def _organisation(folder: Path) -> Iterator[_Organisation]:
    with world_in(folder) as world:
        # One exchange may send a file into each of two folders, and a notary stamps one file at
        # a time, so two more notaries let both files count in the exchange that sends them.
        world.notaries += [
            FakeNotary(f"{each} notary", world.clock) for each in ("third", "fourth")
        ]
        made = _Organisation(world)
        world.acts = made.acts
        yield made


@pytest.mark.parametrize(
    ("readers", "kind"), [(_COORDINATORS_ONLY, _COORDINATORS), (_EXPERTS_TOO, _THIRD)]
)
def test_a_restriction_sends_each_earlier_answer_to_the_folder_of_its_readers_before_the_act(
    group: _Organisation, readers: FieldReaders, kind: FolderKind
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    iker = group.computer("iker", _SHARED)
    answers = [_answer(greta), _answer(iker, "Se baña")]
    _save(iker, ANSWER, field=str(uuid.uuid4()), value="of another field")
    group.exchange(greta, iker, greta)
    lines = {record.identifier: line for _, record, line in group.sent()}

    act = group.change(greta, 2, readers)
    group.exchange(greta)

    copies = group.copies_in(kind)
    assert {copy.answer: copy.line.encode() for copy in copies} == {
        answer.identifier: lines[answer.identifier] for answer in answers
    }
    assert len(copies) == len(answers)
    # The values reach the new folder before any computer can learn of the act (UC-10 V7).
    assert _last_copy_leaves_before(group, act, kind=kind)
    copied = [record for _, record, _ in group.sent() if record.type == ANSWER_COPY]
    assert {(record.author, record.key) for record in copied} == {(act.author, greta.key)}


def test_a_reader_of_both_folders_and_a_volunteer_count_each_answer_once(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    iker = group.computer("iker", _SHARED)
    nadia = group.computer("nadia", _SHARED, _COORDINATORS)
    _answer(greta)
    _answer(iker)
    group.exchange(greta, iker, greta)
    before = _answers_heard(greta)
    group.change(greta, 2, _COORDINATORS_ONLY)

    group.exchange(greta, nadia, iker, greta)

    assert len(before) == 2
    assert [_answers_heard(each) for each in (greta, nadia, iker)] == [before] * 3
    # Only the computer whose key signed the act writes, so Nadia adds no copy (UC-43 V7.4).
    assert len(group.copies_in(_COORDINATORS)) == 2


def test_an_act_handed_twice_and_a_restarted_subscriber_write_no_second_copy(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    _answer(greta)
    group.exchange(greta)
    act = group.change(greta, 2, _COORDINATORS_ONLY)
    # No notary answers, so the copy that Greta sends does not come back as an arrival yet.
    group.world.silence_notaries()
    group.exchange(greta)
    sent = len(group.copies_in(_COORDINATORS))

    greta.bus.hand_on_waiting([act])
    group.exchange(greta)
    group.world.silence_notaries(silent=False)
    group.exchange(greta, greta, greta)
    checkpoint = greta.own.connection.execute("SELECT * FROM subscriber_checkpoint").fetchall()
    SynchronisationSubscriber(greta.own).subscriber.catch_up(greta.history, greta.waiting_records)
    group.exchange(greta)

    assert (sent, len(group.copies_in(_COORDINATORS))) == (1, 1)
    assert checkpoint
    # A restart that resumes from the checkpoint hands no version again, so it notes no field.
    assert not greta.own.connection.execute("SELECT field FROM field_to_move").fetchall()
    # The coordinators' folder waits for its stamps too, and their record goes up once (D-597).
    named = [record.body["file"] for _, record, _ in group.sent() if record.type == FILE_STAMPS]
    assert len(named) == len(set(named)) > 0


def test_a_field_restricted_again_by_another_coordinator_takes_no_copy_twice(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    nadia = group.computer("nadia", _SHARED, _COORDINATORS)
    _answer(greta)
    group.exchange(greta)
    group.change(greta, 2, _COORDINATORS_ONLY)
    group.exchange(greta, nadia)
    group.change(nadia, 3, _EVERYONE)
    group.exchange(nadia, nadia, greta)

    group.change(nadia, 4, _COORDINATORS_ONLY)
    group.exchange(nadia, nadia)

    # The original lies in the shared folder and Greta's copy in the coordinators' folder.
    assert group.copies_in(_SHARED) == []
    assert len(group.copies_in(_COORDINATORS)) == 1


def test_an_answer_that_a_volunteer_saved_offline_is_copied_once_it_arrives(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    nadia = group.computer("nadia", _SHARED, _COORDINATORS)
    iker = group.computer("iker", _SHARED)
    late = _answer(iker)
    group.change(greta, 2, _COORDINATORS_ONLY)
    # Nadia's computer holds the answer and the act before Greta's holds the answer, and it
    # writes nothing, since Greta's key signed the act (UC-43 V7.4).
    group.exchange(greta, iker, nadia, nadia)
    before = group.copies_in(_COORDINATORS)

    group.exchange(greta, greta)

    assert before == []
    assert [copy.answer for copy in group.copies_in(_COORDINATORS)] == [late.identifier]


def test_a_blanking_and_an_answer_that_does_not_count_take_no_copy(group: _Organisation) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    _save(greta, ANSWER, field=str(_FIELD), blanked=True)
    group.acts.refused.add(_answer(greta).identifier)
    counted = _answer(greta)
    group.exchange(greta)

    group.change(greta, 2, _COORDINATORS_ONLY)
    group.exchange(greta)

    assert [copy.answer for copy in group.copies_in(_COORDINATORS)] == [counted.identifier]


def test_the_copy_of_a_late_answer_waits_for_the_decision_and_states_its_instant(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    late = _answer(greta)
    body = LateActsDecisionBody(
        records=(late.identifier,), choice=LateActsChoice.COUNT, folder=_SHARED
    )
    decision = _save(greta, LATE_ACTS_DECISION, **body.model_dump(mode="json"))
    group.exchange(greta)
    act = group.change(greta, 2, _COORDINATORS_ONLY)

    group.fields.unjudged = decision.identifier
    group.exchange(greta)
    # The act waits with its copies, since no computer may learn of it before them (UC-10 V7).
    act_left = act.identifier in {record.identifier for _, record, _ in group.sent()}
    before = group.copies_in(_COORDINATORS)
    group.fields.unjudged = None
    since = group.world.clock.now()
    group.fields.decided[late.identifier] = since
    group.exchange(greta)

    copies = group.copies_in(_COORDINATORS)
    assert (act_left, before, [(copy.answer, copy.counted_from) for copy in copies]) == (
        False,
        [],
        [(late.identifier, since)],
    )


def test_a_lift_copies_no_answer_until_annotation_judged_every_decision(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    group.change(greta, 2, _COORDINATORS_ONLY)
    late = _answer(greta)
    body = LateActsDecisionBody(
        records=(late.identifier,), choice=LateActsChoice.COUNT, folder=_COORDINATORS
    )
    # Annotation judged the first decision and has still to judge the second.
    _save(greta, LATE_ACTS_DECISION, **body.model_dump(mode="json"))
    group.exchange(greta, greta)
    last = _save(greta, LATE_ACTS_DECISION, **body.model_dump(mode="json"))
    group.exchange(greta, greta)
    group.change(greta, 3, _EVERYONE)
    group.exchange(greta)

    group.fields.unjudged = last.identifier
    group.exchange(greta)
    before = group.copies_in(_SHARED)
    group.fields.unjudged = None
    group.exchange(greta)

    assert before == []
    assert [copy.answer for copy in group.copies_in(_SHARED)] == [late.identifier]


@pytest.mark.parametrize("decides", ["greta", "nadia"])
def test_a_decision_after_the_copy_left_gives_a_member_a_copy_with_its_instant(
    group: _Organisation, decides: str
) -> None:
    # Greta lifts the mark and her computer copies the answer at its next exchange. She counts the
    # answer before that exchange, or Nadia counts it on a computer that still lacks the copy.
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    nadia = group.computer("nadia", _SHARED, _COORDINATORS)
    iker = group.computer("iker", _SHARED)
    group.change(greta, 2, _COORDINATORS_ONLY)
    late = _answer(greta)
    group.exchange(greta, greta, nadia)
    group.change(greta, 3, _EVERYONE)
    group.exchange(greta)
    body = LateActsDecisionBody(
        records=(late.identifier,), choice=LateActsChoice.COUNT, folder=_COORDINATORS
    )
    author = greta if decides == "greta" else nadia
    _save(author, LATE_ACTS_DECISION, **body.model_dump(mode="json"))
    group.exchange(greta, nadia, iker)
    since = group.world.clock.now()
    group.fields.decided[late.identifier] = since

    group.exchange(greta, greta, greta, iker, greta)

    copies = [(copy.answer, copy.counted_from) for copy in group.copies_in(_SHARED)]
    assert copies == [(late.identifier, None), (late.identifier, since)]
    assert [
        (item.key.stamp, item.record.counted_by_decision)
        for item in iker.arrived()
        if item.record.identifier == late.identifier and not item.vacated
    ] == [(since, True)]


def test_a_copy_that_states_a_later_decision_goes_up_once(group: _Organisation) -> None:
    # Greta's computer held an answer of the shared folder when she restricted its field. She then
    # admits the experts, so the third folder takes a copy, and the decision comes after that copy.
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    late = _answer(greta)
    group.exchange(greta)
    group.change(greta, 2, _EXPERTS_TOO)
    group.exchange(greta, greta)
    body = LateActsDecisionBody(
        records=(late.identifier,), choice=LateActsChoice.COUNT, folder=_SHARED
    )
    _save(greta, LATE_ACTS_DECISION, **body.model_dump(mode="json"))
    group.exchange(greta)
    since = group.world.clock.now()
    group.fields.decided[late.identifier] = since
    # No notary answers, so the further copy does not come back as an arrival yet.
    group.world.silence_notaries()
    group.exchange(greta)

    with greta.own.transaction() as connection:
        note_fields_of_decisions(connection, "")
    group.exchange(greta)

    assert [copy.counted_from for copy in group.copies_in(_THIRD)] == [None, since]


def test_a_decision_on_an_answer_held_only_by_its_copy_reaches_the_folder_of_every_member(
    group: _Organisation,
) -> None:
    # Greta answers a field kept to the coordinators and then admits the experts, so the third
    # folder takes a copy. Nadia's computer reads no coordinators' folder and holds that copy alone.
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    group.change(greta, 2, _COORDINATORS_ONLY)
    late = _answer(greta)
    group.exchange(greta)
    group.change(greta, 3, _EXPERTS_TOO)
    group.exchange(greta, greta)
    nadia = group.computer("nadia", _SHARED, _THIRD)
    group.exchange(nadia)
    group.change(nadia, 4, _EVERYONE)
    group.exchange(nadia, nadia)
    body = LateActsDecisionBody(
        records=(late.identifier,), choice=LateActsChoice.COUNT, folder=_THIRD
    )

    _save(nadia, LATE_ACTS_DECISION, **body.model_dump(mode="json"))
    group.exchange(nadia)
    since = group.world.clock.now()
    group.fields.decided[late.identifier] = since
    group.exchange(nadia, nadia)

    copies = [(copy.answer, copy.counted_from) for copy in group.copies_in(_SHARED)]
    assert copies == [(late.identifier, None), (late.identifier, since)]


def test_a_lift_copies_the_restricted_answers_only_once_it_arrived_and_counts(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    iker = group.computer("iker", _SHARED)
    group.change(greta, 2, _COORDINATORS_ONLY)
    restricted = _answer(greta)
    group.exchange(greta, iker)
    hidden = _answers_heard(iker)

    group.change(greta, 3, _EVERYONE)
    group.exchange(greta)
    # A rival may still win over a lift that has not arrived, and the shared folder never takes
    # a value back (UC-43 E10, QA-0).
    before = group.copies_in(_SHARED)
    group.exchange(greta, iker)

    assert (hidden, before) == ([], [])
    assert [copy.answer for copy in group.copies_in(_SHARED)] == [restricted.identifier]
    # Iker never held the original, and his computer places the answer where Greta's does.
    assert _answers_heard(iker) == _answers_heard(greta)
    assert len(_answers_heard(iker)) == 1


@pytest.mark.parametrize(("readers", "kind"), [(_EXPERTS_TOO, _THIRD), (_EVERYONE, _SHARED)])
def test_an_act_that_adds_readers_copies_only_once_it_arrived_and_counts(
    group: _Organisation, readers: FieldReaders, kind: FolderKind
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    group.change(greta, 2, _COORDINATORS_ONLY)
    restricted = _answer(greta)
    group.exchange(greta)

    act = group.change(greta, 3, readers)
    group.exchange(greta)
    before = group.copies_in(kind)
    group.exchange(greta)

    assert before == []
    assert act.identifier in {record.identifier for _, record, _ in group.sent()}
    assert [copy.answer for copy in group.copies_in(kind)] == [restricted.identifier]


@pytest.mark.parametrize(("readers", "kind"), [(_EXPERTS_TOO, _THIRD), (_EVERYONE, _SHARED)])
def test_an_act_that_adds_readers_and_loses_to_a_rival_copies_nothing(
    group: _Organisation, readers: FieldReaders, kind: FolderKind
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    group.change(greta, 2, _COORDINATORS_ONLY)
    _answer(greta)
    group.exchange(greta)

    act = group.change(greta, 3, readers)
    group.exchange(greta)
    # Annotation judges the act at its arrival, where a rival's version came first (UC-43 E10).
    group.fields.refused.add(act.identifier)
    group.fields.readers[_FIELD] = _COORDINATORS_ONLY
    group.exchange(greta, greta)

    # The coordinators stay the only readers, so nobody else may find a value (QA-0).
    assert group.copies_in(kind) == []


def test_a_change_of_readers_made_again_after_a_rival_won_leaves_the_outbox(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    answer = _answer(greta)
    group.exchange(greta)
    lost = group.change(greta, 2, _EXPERTS_TOO)
    group.exchange(greta)
    group.fields.refused.add(lost.identifier)
    group.fields.readers[_FIELD] = _EVERYONE

    again = group.change(greta, 3, _EXPERTS_TOO)
    group.exchange(greta)

    # Her computer made the third folder for the first act, and it serves the second (UC-43 E10.2).
    assert again.identifier in {record.identifier for _, record, _ in group.sent()}
    assert [copy.answer for copy in group.copies_in(_THIRD)] == [answer.identifier]


def test_an_answer_given_under_a_change_that_lost_reaches_the_folder_of_her_act_in_force(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    nadia = group.computer("nadia", _SHARED, _COORDINATORS)
    group.change(greta, 2, _COORDINATORS_ONLY)
    group.exchange(greta)
    lost = group.change(greta, 3, _EXPERTS_TOO)
    # Her computer takes the field as open to experts, so this answer goes to the third folder.
    answer = _answer(greta)
    group.exchange(greta)

    # A version of Nadia's that replaced the same version arrived first (UC-43 E10).
    group.fields.refused.add(lost.identifier)
    group.fields.readers[_FIELD] = _COORDINATORS_ONLY
    group.exchange(greta, greta, nadia)

    # Her restriction is in force again. Nadia's computer reads no third folder, since no act that
    # counts admits experts, so only a copy brings it the answer.
    assert [copy.answer for copy in group.copies_in(_COORDINATORS)] == [answer.identifier]
    assert [heard for _, heard in _answers_heard(nadia)] == [answer.identifier]


def test_answers_that_experts_read_move_to_the_coordinators_folder_before_she_shuts_experts_out(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    group.change(greta, 2, _EXPERTS_TOO)
    group.exchange(greta)
    answers = [_answer(greta), _answer(greta, "Se baña")]
    group.exchange(greta)

    act = group.change(greta, 3, _COORDINATORS_ONLY)
    group.exchange(greta)

    # UC-43 V7: the field's answers sit in the third folder, and she keeps it to the coordinators.
    copies = group.copies_in(_COORDINATORS)
    assert {copy.answer for copy in copies} == {answer.identifier for answer in answers}
    assert _last_copy_leaves_before(group, act)


def test_answers_copied_for_the_coordinators_are_copied_again_once_she_admits_experts(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    answer = _answer(greta)
    group.exchange(greta)
    group.change(greta, 2, _COORDINATORS_ONLY)
    group.exchange(greta)

    group.change(greta, 3, _EXPERTS_TOO)
    group.exchange(greta, greta)

    # The original lies in the shared folder and its copy in the coordinators' (UC-43 V7.2).
    assert [copy.answer for copy in group.copies_in(_COORDINATORS)] == [answer.identifier]
    assert [copy.answer for copy in group.copies_in(_THIRD)] == [answer.identifier]


def test_the_copies_of_a_restriction_go_up_before_it_beside_the_copies_of_another_fields_lift(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    lifted = ObservationFieldId(uuid.uuid4())
    group.fields.readers[lifted] = _COORDINATORS_ONLY
    group.change(greta, 2, _COORDINATORS_ONLY, field=lifted)
    _save(greta, ANSWER, field=str(lifted), value="Bebe")
    _answer(greta)
    group.exchange(greta)
    group.change(greta, 3, _EVERYONE, field=lifted)
    group.exchange(greta)

    # One exchange sends the lift's copies and her new act in one file of the shared folder.
    act = group.change(greta, 2, _COORDINATORS_ONLY)
    group.exchange(greta)

    assert len(group.copies_in(_SHARED)) == 1
    assert len(group.copies_in(_COORDINATORS)) == 1
    assert _last_copy_leaves_before(group, act, kind=_COORDINATORS)


def test_the_stamps_of_a_file_in_the_coordinators_folder_are_queued_once(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    group.fields.readers[_FIELD] = _COORDINATORS_ONLY
    _answer(greta)
    group.world.silence_notaries()
    group.exchange(greta)
    group.world.silence_notaries(silent=False)

    # The clock's exchanges ask for the stamps and send nothing within 15 minutes, so the stamps'
    # record waits for the shared folder while the file lies in the coordinators' (D-583, D-597).
    for _ in range(2):
        group.world.advance()
        greta.synchronise(SynchronisationTrigger.CLOCK)

    waiting = greta.outbox.records_for(FOLDERS[_SHARED])
    assert [record.type for record in waiting] == [FILE_STAMPS]


def test_a_copy_of_a_copied_answer_carries_the_answers_own_line(group: _Organisation) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    group.change(greta, 2, _COORDINATORS_ONLY)
    answer = _answer(greta)
    group.exchange(greta)
    group.change(greta, 3, _EXPERTS_TOO)
    group.exchange(greta, greta)
    # Nadia's computer reads no coordinators' folder, so it holds the answer by Greta's copy only.
    nadia = group.computer("nadia", _SHARED, _THIRD)
    group.exchange(nadia)

    group.change(nadia, 4, _EVERYONE)
    group.exchange(nadia, nadia)

    (first,), (second,) = group.copies_in(_THIRD), group.copies_in(_SHARED)
    assert second == first
    assert second.line.encode() == encode_record(answer)


def test_an_act_waits_with_all_its_records_while_the_store_refuses_the_folder_of_its_copies(
    group: _Organisation, monkeypatch: pytest.MonkeyPatch
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    answer = _answer(greta)
    group.exchange(greta)
    earlier = _answer(greta, "Se baña")
    act = _restrict_and_blank(group, greta, answer)
    renamed = group.change(greta, 3, _EXPERTS_TOO)
    other = _save(greta, "Comment", text="a record that no field moves")

    with _refused_folders(group, monkeypatch):
        group.exchange(greta)

    sent = {record.identifier for _, record, _ in group.sent()}
    assert {earlier.identifier, other.identifier} <= sent
    # A blanking that left alone would take the value from the vote before a copy holds it (UC-10
    # V7), and the later version replaces the one that waits.
    assert sent.isdisjoint(record.identifier for record in (*act, renamed))


def test_a_held_act_follows_its_copies_once_the_store_takes_the_folder(
    group: _Organisation, monkeypatch: pytest.MonkeyPatch
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    answer = _answer(greta)
    group.exchange(greta)
    act = _restrict_and_blank(group, greta, answer)
    with _refused_folders(group, monkeypatch):
        group.exchange(greta)

    group.exchange(greta)

    assert [copy.answer for copy in group.copies_in(_THIRD)] == [answer.identifier]
    assert all(_last_copy_leaves_before(group, record, kind=_THIRD) for record in act)


def test_a_restriction_that_she_lifts_before_it_leaves_still_sends_its_copies_first(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    answer = _answer(greta)
    group.exchange(greta)
    act = _restrict_and_blank(group, greta, answer, readers=_COORDINATORS_ONLY)
    group.change(greta, 3, _EVERYONE)

    group.exchange(greta, greta)

    # The blankings leave with the restriction, whatever she decided after it, so the values have
    # to lie in the coordinators' folder before them (UC-10 V7, UC-43 E8).
    assert [copy.answer for copy in group.copies_in(_COORDINATORS)] == [answer.identifier]
    assert all(_last_copy_leaves_before(group, record) for record in act)


def test_a_restriction_leaves_after_its_copies_while_the_store_refuses_the_folder_of_her_next_act(
    group: _Organisation, monkeypatch: pytest.MonkeyPatch
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    answer = _answer(greta)
    group.exchange(greta)
    act = _restrict_and_blank(group, greta, answer, readers=_COORDINATORS_ONLY)
    admitting = group.change(greta, 3, _EXPERTS_TOO)

    with _refused_folders(group, monkeypatch):
        group.exchange(greta)

    assert all(_last_copy_leaves_before(group, record) for record in act)
    assert admitting.identifier not in {record.identifier for _, record, _ in group.sent()}


def test_an_exchange_that_fails_at_its_first_listing_sends_no_act_before_its_copies(
    group: _Organisation, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, (path,) = copies_of(group.world, (FOLDERS[_SHARED].folder,), named=FOLDERS[_COORDINATORS])
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    answer = _answer(greta)
    # Her computer finds the misplaced copy before her role arrives, so the copy stays for now.
    group.exchange(greta)
    grant_role(greta.own, PERSON, Role.COORDINATOR)
    act = _restrict_and_blank(group, greta, answer, readers=_COORDINATORS_ONLY)

    with monkeypatch.context() as patch:
        _fail_the_next(patch, group.world, "list_files", CloudStoreUnreachableError)
        group.exchange(greta)

    # The removal is an urgent act, so its send takes the whole outbox along (UC-10 E22.1).
    assert path not in group.world.store.files
    assert all(_last_copy_leaves_before(group, record) for record in act)


def _fail_the_next(
    patch: pytest.MonkeyPatch, world: World, listing: str, error: type[CloudStoreError]
) -> None:
    """Let the store's next listing of a kind raise an error, and every later one answer."""
    answering = getattr(world.store, listing)
    failures = [error("the store listed no folder")]

    def look(folder: str) -> object:
        if failures:
            raise failures.pop()
        return answering(folder)

    patch.setattr(world.store, listing, look)


@pytest.mark.parametrize(
    ("readers", "kind"), [(_COORDINATORS_ONLY, _COORDINATORS), (_EXPERTS_TOO, _THIRD)]
)
def test_only_the_answers_to_the_restricted_field_wait_for_the_stamps_of_the_restriction(
    group: _Organisation, readers: FieldReaders, kind: FolderKind
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    other = ObservationFieldId(uuid.uuid4())
    group.fields.readers[other] = readers
    act = group.change(greta, 2, readers)
    held = _answer(greta)
    free = _save(greta, ANSWER, field=str(other), value="Bebe")
    comment = _save(greta, "Comment", field=str(_FIELD), text="a record that is no answer")
    group.world.silence_notaries()

    group.exchange(greta)

    sent = {record.identifier for _, record, _ in group.sent()}
    assert sent == {act.identifier, free.identifier, comment.identifier}
    assert greta.outbox.records_for(FOLDERS[kind]) == [held]


def test_an_answer_leaves_with_its_restriction_while_the_act_on_another_field_still_waits(
    group: _Organisation, monkeypatch: pytest.MonkeyPatch
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    other = ObservationFieldId(uuid.uuid4())
    restriction = group.change(greta, 2, _COORDINATORS_ONLY)
    answer = _answer(greta)
    # The act on the other field waits for the third folder, which the store refuses.
    group.change(greta, 2, _EXPERTS_TOO, field=other)
    _save(greta, ANSWER, field=str(other), value="Bebe")

    with _refused_folders(group, monkeypatch):
        group.exchange(greta)

    # QA-2 gives her 10 minutes, so the answer to one field never waits for another field's act.
    sent = {record.identifier for _, record, _ in group.sent()}
    assert sent == {restriction.identifier, answer.identifier}


def test_a_restored_computer_with_a_new_key_holds_the_answer_behind_her_earlier_restriction(
    group: _Organisation, tmp_path: Path
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    restriction = group.change(greta, 2, _COORDINATORS_ONLY)
    answer = _answer(greta)
    restored = group.computer(
        "restored", _SHARED, _COORDINATORS, backup=back_up(greta, tmp_path / "backup")
    )
    group.world.silence_notaries()

    group.exchange(restored)

    # The restriction names the earlier key and still lacks its stamps (UC-10 E12.3).
    assert [record.identifier for _, record, _ in group.sent()] == [restriction.identifier]
    assert restored.outbox.records_for(FOLDERS[_COORDINATORS]) == [answer]


def test_an_answer_leaves_beside_a_waiting_change_that_adds_readers(group: _Organisation) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS, _THIRD)
    group.change(greta, 2, _COORDINATORS_ONLY)
    group.exchange(greta)
    group.change(greta, 3, _EXPERTS_TOO)
    answer = _answer(greta)
    group.world.silence_notaries()

    group.exchange(greta)

    # The act shuts nobody out, so no earlier act could show the answer to more people.
    assert answer.identifier in {record.identifier for _, record, _ in group.sent()}


def test_a_clock_exchange_that_frees_no_answer_sends_nothing_before_its_time(
    group: _Organisation,
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    group.change(greta, 2, _COORDINATORS_ONLY)
    _answer(greta)
    group.world.silence_notaries()
    group.exchange(greta)
    comment = _save(greta, "Comment", text="a record that waits for the next send")

    group.world.advance()
    greta.synchronise(SynchronisationTrigger.CLOCK)

    # The restriction still lacks its stamps, and the clock sends every 15 minutes (D-583).
    assert comment.identifier not in {record.identifier for _, record, _ in group.sent()}


def test_a_store_that_fails_during_the_second_send_leaves_the_answer_to_the_next_exchange(
    group: _Organisation, monkeypatch: pytest.MonkeyPatch
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    act = group.change(greta, 2, _COORDINATORS_ONLY)
    answer = _answer(greta)

    with monkeypatch.context() as patch:
        _fail_in(patch, group.world, "write_file", _COORDINATORS)
        group.exchange(greta)
    ended = greta.store.last_outcome(greta.key)
    answered = answers_of(greta.folder, greta.key)
    sent_before = [record.identifier for _, record, _ in group.sent()]
    group.exchange(greta)

    assert (ended, sent_before) == (ExchangeOutcome.STOPPED, [act.identifier])
    # The store fell silent during the second send, so an act that needs it is refused (CE-4).
    assert not answered
    assert answer.identifier in {record.identifier for _, record, _ in group.sent()}
    assert greta.store.last_outcome(greta.key) is ExchangeOutcome.COMPLETED


def test_an_answer_leaves_in_the_exchange_that_brings_the_restriction_back_whatever_started_it(
    group: _Organisation, monkeypatch: pytest.MonkeyPatch
) -> None:
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    group.change(greta, 2, _COORDINATORS_ONLY)
    answer = _answer(greta)
    with monkeypatch.context() as patch:
        _fail_in(patch, group.world, "read_file", _SHARED)
        group.exchange(greta)

    # Within a minute of a send, a request only receives (D-589).
    group.world.advance(0.5)
    greta.synchronise(_REQUEST)

    assert answer.identifier in {record.identifier for _, record, _ in group.sent()}


@pytest.mark.parametrize(
    ("listing", "error", "ended"),
    [
        ("list_files", CloudStoreError, ExchangeOutcome.STOPPED),
        # The exchange first asks for the shared folder, and only that question finds no store.
        ("list_folders", CloudStoreUnreachableError, ExchangeOutcome.UNREACHABLE),
        ("list_files", CloudStoreRefusedError, ExchangeOutcome.REFUSED),
        ("list_files", CloudStoreFullError, ExchangeOutcome.FULL),
    ],
)
def test_a_download_that_drops_before_the_restriction_lets_no_earlier_act_copy_the_answer(
    group: _Organisation,
    monkeypatch: pytest.MonkeyPatch,
    listing: str,
    error: type[CloudStoreError],
    ended: ExchangeOutcome,
) -> None:
    greta, nadia = _nadia_restricts_a_field_that_greta_lifted(group)
    group.exchange(nadia)

    with monkeypatch.context() as patch:
        _fail_in(patch, group.world, "read_file", _SHARED)
        group.exchange(greta)
    received = [heard for _, heard in _answers_heard(greta)]
    # PACHA starts again, and its bus hands on what arrived before the drop.
    greta.bus.catch_up()
    # However the next exchange fails, it brings no restriction, so its outcome earns no trust.
    with monkeypatch.context() as patch:
        _fail_the_next(patch, group.world, listing, error)
        group.exchange(greta)
    outcome = greta.store.last_outcome(greta.key)
    group.exchange(greta, greta, greta)

    assert (len(received), outcome) == (1, ended)
    assert group.copies_in(_SHARED) == []


@pytest.mark.parametrize("end_the_download", [_cut_the_power_in, _fail_the_database_in])
def test_a_download_that_never_logs_its_end_lets_no_earlier_act_copy_the_answer(
    group: _Organisation,
    monkeypatch: pytest.MonkeyPatch,
    end_the_download: Callable[[pytest.MonkeyPatch, World, Computer], type[Exception]],
) -> None:
    greta, nadia = _nadia_restricts_a_field_that_greta_lifted(group)
    group.exchange(nadia)

    with monkeypatch.context() as patch:
        error = end_the_download(patch, group.world, greta)
        with pytest.raises(error):
            group.exchange(greta)
    ended = greta.store.last_outcome(greta.key)
    # PACHA starts again: it judges what arrived and hands the answer on without its restriction.
    greta.judgement.judge()
    greta.bus.catch_up()
    heard = _answers_heard(greta)
    group.exchange(greta, greta, greta)

    assert (ended, len(heard)) == (ExchangeOutcome.STOPPED, 1)
    assert group.copies_in(_SHARED) == []


def test_a_copy_removed_after_a_dropped_download_lets_no_earlier_act_copy_the_answer(
    group: _Organisation, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, (path,) = copies_of(group.world, (FOLDERS[_SHARED].folder,), named=FOLDERS[_COORDINATORS])
    greta, nadia = _nadia_restricts_a_field_that_greta_lifted(group)
    group.exchange(nadia)
    grant_role(greta.own, PERSON, Role.COORDINATOR)

    with monkeypatch.context() as patch:
        _fail_in(patch, group.world, "read_file", _SHARED)
        group.exchange(greta)
    group.exchange(greta, greta)

    # The removal sends the whole outbox in the exchange whose download dropped (UC-10 E22.1).
    assert path not in group.world.store.files
    assert group.copies_in(_SHARED) == []


def test_a_restored_computer_with_a_new_key_copies_nothing_before_it_received_every_file(
    group: _Organisation, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    greta, nadia = _nadia_restricts_a_field_that_greta_lifted(group)
    group.exchange(nadia)
    with monkeypatch.context() as patch:
        _fail_in(patch, group.world, "read_file", _SHARED)
        group.exchange(greta)

    # The exchange log names no exchange of the new key yet (UC-10 E12.3).
    restored = group.computer(
        "restored", _SHARED, _COORDINATORS, backup=back_up(greta, tmp_path / "backup")
    )
    group.exchange(restored, restored)

    assert group.copies_in(_SHARED) == []


def test_a_computer_that_receives_before_it_sends_copies_nothing_before_it_applied_the_records(
    group: _Organisation, tmp_path: Path
) -> None:
    greta, nadia = _nadia_restricts_a_field_that_greta_lifted(group)
    other = ObservationFieldId(uuid.uuid4())
    group.change(greta, 2, _COORDINATORS_ONLY, field=other)
    _save(greta, ANSWER, field=str(other), value="Bebe")
    restored = group.computer(
        "restored", _SHARED, _COORDINATORS, backup=back_up(greta, tmp_path / "backup")
    )
    # Her answer to the other field still waits under the earlier key after this exchange, so the
    # next one receives before it sends (UC-10 E12.3).
    group.world.silence_notaries()
    group.exchange(restored)
    group.world.silence_notaries(silent=False)
    group.exchange(nadia)

    group.exchange(restored, restored, restored)

    assert group.copies_in(_SHARED) == []


def test_a_restriction_that_the_module_failed_to_apply_lets_no_earlier_act_copy_the_answer(
    group: _Organisation, monkeypatch: pytest.MonkeyPatch
) -> None:
    greta, nadia = _nadia_restricts_a_field_that_greta_lifted(group)
    group.exchange(nadia)
    failures = [sqlite3.OperationalError("database or disk is full")]
    handle = FieldVersionHandler.handle

    def handle_after_failing(
        handler: FieldVersionHandler, record: Record, arrival: ArrivalKey | None
    ) -> None:
        if failures:
            raise failures.pop()
        handle(handler, record, arrival)

    with monkeypatch.context() as patch:
        patch.setattr(FieldVersionHandler, "handle", handle_after_failing)
        group.exchange(greta)
    # The next exchange receives nothing new.
    group.exchange(greta, greta, greta)

    assert not failures
    assert group.copies_in(_SHARED) == []


def test_files_that_go_up_while_a_computer_lists_the_folders_show_it_no_answer_alone(
    group: _Organisation, monkeypatch: pytest.MonkeyPatch
) -> None:
    greta, nadia = _nadia_restricts_a_field_that_greta_lifted(group)

    with monkeypatch.context() as patch:
        _let_nadia_send_after_the_first_folder_listed(patch, group, greta, nadia)
        group.exchange(greta)
    sent = {record.type for _, record, _ in group.sent()}
    group.exchange(greta, greta)

    assert ANSWER in sent
    assert group.copies_in(_SHARED) == []


def _nadia_restricts_a_field_that_greta_lifted(group: _Organisation) -> tuple[Computer, Computer]:
    """Let Greta's lift count, then save Nadia's restriction and her answer, still unsent."""
    greta = group.computer("greta", _SHARED, _COORDINATORS)
    nadia = group.computer("nadia", _SHARED, _COORDINATORS)
    group.change(greta, 2, _COORDINATORS_ONLY)
    group.exchange(greta)
    group.change(greta, 3, _EVERYONE)
    group.exchange(greta, greta, nadia)
    group.change(nadia, 4, _COORDINATORS_ONLY)
    _answer(nadia)
    return greta, nadia


def _fail_in(patch: pytest.MonkeyPatch, world: World, call: str, kind: FolderKind) -> None:
    """Let a call of the store lose the connection at each file of a folder's records."""
    answer = getattr(world.store, call)

    def lose_the_connection(path: str, *content: bytes) -> bytes | None:
        if path.startswith(f"{FOLDERS[kind].folder}/records/"):
            message = f"the connection dropped at {path}"
            raise CloudStoreUnreachableError(message)
        kept: bytes | None = answer(path, *content)
        return kept

    patch.setattr(world.store, call, lose_the_connection)


def _let_nadia_send_after_the_first_folder_listed(
    patch: pytest.MonkeyPatch, group: _Organisation, greta: Computer, nadia: Computer
) -> None:
    """Run Nadia's exchange between the first two folder listings of Greta's receiving turn."""
    receive, listing = greta.incoming.receive, group.world.store.list_files
    listed: list[str] = []

    def list_and_let_nadia_send(folder: str) -> list[StoredFile]:
        files = listing(folder)
        listed.append(folder)
        if len(listed) == 1:
            nadia.synchronise(_REQUEST)
        return files

    def receive_beside_nadia() -> Received:
        patch.setattr(group.world.store, "list_files", list_and_let_nadia_send)
        return receive()

    patch.setattr(greta.incoming, "receive", receive_beside_nadia)
