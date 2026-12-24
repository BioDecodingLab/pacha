"""A restriction moves the answers between two whole computers, through the bus and real files.

Each computer keeps Annotation's and Synchronisation's own SQLite files, and both subscribers
listen on its bus (D-1056, D-1057). Annotation's rows then tell who reads the field and which
answers count, as on a running computer. The people, the field and the organisation are invented.
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

import dataclasses
import datetime as dt
import sqlite3
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest
from pydantic import JsonValue

from pacha.annotation.domain import Answer, wording_to_json
from pacha.annotation.field_records import ObservationFieldHandler
from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file as open_annotation_file
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    FieldReaders,
    FolderKind,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    ComputerKeyId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, decode_record, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import FieldView, OwnerFile
from pacha.synchronisation.answer_copies import ANSWER_COPY
from pacha.synchronisation.exchange_store import Dating, FileState
from pacha.synchronisation.file_parts import record_lines_of
from pacha.synchronisation.restricted_fields import ANSWER
from tests.support.annotation import wording_of
from tests.support.annotation_founding import founding_record
from tests.support.clock import START, FakeClock
from tests.support.clock_episodes import SetClockError
from tests.support.coordinators import FakeCoordinators
from tests.support.exchange_world import (
    PERSON,
    Computer,
    FixedCoordinators,
    World,
    world_in,
)
from tests.support.fields import COORDINATOR, EXPERT, FieldScene, draft, value_row
from tests.support.moved_answers import FOLDERS, FieldMoves, KindPlan
from tests.support.synchronisation import FakeNotary

_REQUEST: Final = SynchronisationTrigger.REQUEST
_SHARED: Final = FolderKind.SHARED_FOLDER
_COORDINATORS: Final = FolderKind.COORDINATORS_FOLDER
_THIRD: Final = FolderKind.THIRD_FOLDER
_EVERYONE: Final = FieldReaders.EVERY_MEMBER.value


@contextmanager
def _computer(
    world: World, name: str, *, witnesses: bool = False
) -> Iterator[tuple[Computer, OwnFile]]:
    """Add a coordinator's computer, whose records go to the shared folder as in the running core.

    A computer that ``witnesses`` witnesses the files that wait for their stamps (UC-10 E11.4).
    """
    fields = FieldView(OwnerFile.of(world.root / name, Module.ANNOTATION))
    holders: dict[ComputerKeyId, PersonId] = {}
    made = world.computer(
        name,
        reacts=True,
        author=COORDINATOR,
        plan=KindPlan((_SHARED, _COORDINATORS, _THIRD)),
        moves=FieldMoves(fields),
        coordinators=FixedCoordinators({PERSON: START}) if witnesses else None,
        clock_error=SetClockError(clock=world.clock) if witnesses else None,
        named_holders=holders,
    )
    # Every exchange of the world runs in this person's name, and a witness counts only from the
    # person who holds the key that signed it (D-954).
    holders[made.key] = PERSON
    with open_annotation_file(made.folder) as own:
        made.bus.subscribe(
            AnnotationSubscriber(own, coordinators=FakeCoordinators({COORDINATOR})).subscriber
        )
        yield made, own


def _answer(computer: Computer, field: ObservationFieldId, value: FieldValueId) -> Record:
    """Make the record of an answer that chooses a value, as Annotation writes it."""
    now = computer.clock.now()
    answer = Answer(
        id=ObservationId(new_record_id(now)),
        classified_by=COORDINATOR,
        classification_timestamp=now,
        answer_kind=AnswerKind.VALUE,
        field=field,
        values=frozenset({value}),
        number_value=None,
        sequence=SequenceId(uuid.uuid4()),
        field_of_a_sequence=FieldOfASequenceId(uuid.uuid4()),
        assignment=AssignmentId(uuid.uuid4()),
        track=None,
        comment=None,
        accepted_from=frozenset(),
        time_taken=dt.timedelta(seconds=3),
        holds_people=False,
    )
    return computer.record(ANSWER, **answer.body()).model_copy(
        update={"identifier": RecordId(answer.id)}
    )


def _value_of(scene: FieldScene, field: ObservationFieldId) -> FieldValueId:
    """Read the field's one value from the rows of the computer that made the field."""
    ((value,),) = scene.world.rows("SELECT id FROM field_value WHERE field = ?", str(field))
    return FieldValueId(uuid.UUID(str(value)))


def _places(world: World, record_type: str) -> list[tuple[int, str]]:
    """List the records of a type in the store, by their place in upload order and their folder."""
    sent = [
        (record.type, path.split("/records/")[0])
        for path, content in world.store.files.items()
        for record in map(decode_record, record_lines_of(content))
    ]
    return [(place, folder) for place, (kind, folder) in enumerate(sent) if kind == record_type]


def _answers_kept(rows: OwnFile) -> list[str]:
    """List the answers in Annotation's own rows, one identifier for each row."""
    return sorted(str(row[0]) for row in rows.connection.execute("SELECT id FROM answer"))


@dataclasses.dataclass(frozen=True)
class _Coordinators:
    """Two coordinators' computers, and the records of a field that both hold.

    Attributes:
        world: The cloud store and the clock.
        scene: The world in which the field's records were made.
        greta: The computer that made the field and signs its restriction.
        nadia: The computer of the second coordinator.
        rows: Annotation's file on Greta's computer, then the one on Nadia's.
        field: The field.
        restriction: The version that keeps the field to the coordinators, not saved yet.
    """

    world: World
    scene: FieldScene
    greta: Computer
    nadia: Computer
    rows: tuple[OwnFile, OwnFile]
    field: ObservationFieldId
    restriction: Record

    def answer(self, computer: Computer) -> Record:
        """Save an answer to the field on a computer."""
        answer = _answer(computer, self.field, _value_of(self.scene, self.field))
        computer.outbox.append(answer)
        return answer

    def view_of(self, computer: Computer) -> FieldView:
        """Read the fields as Annotation's rows on a computer hold them."""
        return FieldView(OwnerFile.of(computer.folder, Module.ANNOTATION))

    def exchange(self, *computers: Computer) -> None:
        """Run one exchange on each computer, some minutes apart."""
        for computer in computers:
            self.world.advance()
            computer.synchronise(_REQUEST)


@contextmanager
def _more_notaries(world: World, names: Sequence[str]) -> Iterator[None]:
    """Add notaries to the world's two; each computer copies the list when it is made."""
    world.notaries += [FakeNotary(f"{name} notary", world.clock) for name in names]
    yield


@contextmanager
def _coordinators(
    folder: Path, *, more_notaries: Sequence[str] = ("third", "fourth"), witnesses: bool = False
) -> Iterator[_Coordinators]:
    """Open two coordinators' computers, neither of which has exchanged anything yet.

    Args:
        folder: A folder of the test's own.
        more_notaries: The notaries beside the world's two. A notary stamps one file in an
            exchange, and one exchange may send a file to each of two folders, so four notaries
            let both files count at once.
        witnesses: Whether Greta's computer witnesses the files that wait for their stamps.
    """
    founding = founding_record(FakeClock())
    with (
        world_in(folder / "world") as world,
        FieldScene.open(folder / "scene", founding=founding) as scene,
        _more_notaries(world, more_notaries),
        _computer(world, "greta", witnesses=witnesses) as (greta, gretas_rows),
        _computer(world, "nadia") as (nadia, nadias_rows),
    ):
        field = scene.create(draft("Uso del bebedero", values=(value_row("Bebe"),)))
        restriction = scene.later_version(
            field,
            at=START,
            becoming=lambda each: dataclasses.replace(each, readers=FieldReaders.COORDINATORS_ONLY),
            author=COORDINATOR,
        )
        for record in (founding, *scene.acts_from()):
            greta.outbox.append(record.model_copy(update={"key": greta.key}))
        yield _Coordinators(
            world=world,
            scene=scene,
            greta=greta,
            nadia=nadia,
            rows=(gretas_rows, nadias_rows),
            field=field,
            restriction=restriction.model_copy(update={"key": greta.key}),
        )


def _save(computer: Computer, record: Record) -> None:
    computer.outbox.append(record)
    computer.bus.hand_on_waiting([record])


def _restrict_and_answer(both: _Coordinators) -> None:
    """Let Greta's restriction and then an answer of hers count on both computers."""
    _save(both.greta, both.restriction)
    both.exchange(both.greta)
    both.answer(both.greta)
    both.exchange(both.greta, both.nadia)


def _nadias_version(
    both: _Coordinators, before: Record, number: int, **changed: JsonValue
) -> Record:
    """Make Nadia's version of the field that replaces another version, not saved yet."""
    # Two versions of one file share their stamp, so the later one needs the higher identifier.
    made = both.world.clock.now() + dt.timedelta(seconds=number)
    return before.model_copy(
        update={
            "identifier": new_record_id(made),
            "key": both.nadia.key,
            "superseded_record": before.identifier,
            "body": {**before.body, "version": number, **changed},
        }
    )


def _experts_version(
    both: _Coordinators,
    computer: Computer,
    like: Record,
    *,
    replaces: RecordId | None,
    **changed: JsonValue,
) -> Record:
    """Make an expert's version of the field from another one, not saved yet."""
    return like.model_copy(
        update={
            "identifier": new_record_id(both.world.clock.now()),
            "author": EXPERT,
            "key": computer.key,
            "superseded_record": replaces,
            "body": {**like.body, **changed},
        }
    )


def _fail_once_on(patch: pytest.MonkeyPatch, version: Record) -> None:
    """Let Annotation's handler meet a full disk the first time that a version arrives."""
    handle = ObservationFieldHandler.handle
    failures = [sqlite3.OperationalError("database or disk is full")]

    def handle_after_failing(
        handler: ObservationFieldHandler, record: Record, arrival: ArrivalKey | None
    ) -> None:
        if failures and arrival is not None and record.identifier == version.identifier:
            raise failures.pop()
        handle(handler, record, arrival)

    patch.setattr(ObservationFieldHandler, "handle", handle_after_failing)


def test_a_restriction_copies_the_answers_and_a_second_computer_counts_each_one_once(
    tmp_path: Path,
) -> None:
    with _coordinators(tmp_path) as both:
        answers = [both.answer(both.greta) for _ in range(2)]
        both.exchange(both.greta)

        _save(both.greta, both.restriction)
        both.exchange(both.greta, both.nadia, both.greta, both.nadia)

        copies = _places(both.world, ANSWER_COPY)
        act = _places(both.world, both.restriction.type)[-1]
        assert len(copies) == len(answers)
        assert {folder for _, folder in copies} == {FOLDERS[_COORDINATORS].folder}
        # Her restriction follows the copies in the store, so no computer learns of it first.
        assert max(copies) < act
        # Nadia's computer received the originals and the copies, and both keep one row each.
        kept = [_answers_kept(rows) for rows in both.rows]
        assert kept == [sorted(str(each.identifier) for each in answers)] * 2
        assert both.nadia.outbox.records_for(FOLDERS[_COORDINATORS]) == []


def test_a_lift_copies_the_answers_once_annotation_caught_up_after_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _coordinators(tmp_path) as both:
        _restrict_and_answer(both)
        lift = _nadias_version(both, both.restriction, 3, readers=_EVERYONE)
        _save(both.nadia, lift)
        with monkeypatch.context() as patch:
            _fail_once_on(patch, lift)
            # The first exchange brings the lift, on which Annotation fails, and the second one
            # meets a restriction of Greta's that still seems to be in force.
            both.exchange(both.nadia, both.nadia)
        while_behind = _places(both.world, ANSWER_COPY)

        both.nadia.bus.catch_up()
        both.exchange(both.nadia)

        assert while_behind == []
        assert [folder for _, folder in _places(both.world, ANSWER_COPY)] == [
            FOLDERS[_SHARED].folder
        ]


def test_a_lift_that_leaves_in_one_file_with_a_rename_still_copies_the_answers_after_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _coordinators(tmp_path) as both:
        _restrict_and_answer(both)
        rename = _rename(both, both.restriction)
        lift = _nadias_version(both, rename, 4, readers=_EVERYONE)
        _save(both.nadia, lift)
        with monkeypatch.context() as patch:
            _fail_once_on(patch, lift)
            both.exchange(both.nadia, both.nadia)

        both.nadia.bus.catch_up()
        both.exchange(both.nadia)

        # Both versions share one stamp, and Annotation judged the rename before it failed. Only
        # the record's identifier tells that the lift arrived last (D-1091).
        assert [folder for _, folder in _places(both.world, ANSWER_COPY)] == [
            FOLDERS[_SHARED].folder
        ]


def _lift_a_restriction(both: _Coordinators) -> Record:
    """Let a restriction of Greta's and then her lift of it count on both computers."""
    lift = _gretas_lift(both, both.restriction)
    for version in (both.restriction, lift):
        _save(both.greta, version)
        both.exchange(both.greta)
    both.exchange(both.greta, both.nadia)
    return lift


def _gretas_lift(both: _Coordinators, before: Record) -> Record:
    """Make the version of Greta's that opens the field to every member, not saved yet."""
    number = int(str(before.body["version"])) + 1
    lift = _nadias_version(both, before, number, readers=_EVERYONE)
    return lift.model_copy(update={"key": both.greta.key})


def _restrict_a_lifted_field(both: _Coordinators) -> Record:
    """Let a lift of Greta's count on both computers, then save a restriction on Nadia's."""
    lift = _lift_a_restriction(both)
    restriction = _nadias_version(both, lift, 4, readers=FieldReaders.COORDINATORS_ONLY.value)
    _save(both.nadia, restriction)
    return restriction


def _rename(both: _Coordinators, before: Record) -> Record:
    """Save a rename of Nadia's, which repeats the readers of the version that it replaces."""
    name = wording_to_json(wording_of("Uso del comedero"))
    rename = _nadias_version(both, before, int(str(before.body["version"])) + 1, name=name)
    _save(both.nadia, rename)
    return rename


def _let_greta_synchronise_after_each_file_of_nadias(
    both: _Coordinators, patch: pytest.MonkeyPatch
) -> None:
    """Run two of Greta's exchanges after each upload, one to receive and one to copy."""
    write = both.world.store.write_file
    running: list[str] = []

    def write_and_let_greta_synchronise(path: str, content: bytes) -> None:
        write(path, content)
        # Greta's own uploads pass here too.
        if not running:
            running.append(path)
            both.exchange(both.greta, both.greta)
            running.clear()

    patch.setattr(both.world.store, "write_file", write_and_let_greta_synchronise)


def _folders_of(world: World, record_type: str) -> list[str]:
    return [folder for _, folder in _places(world, record_type)]


def test_an_answer_follows_the_restriction_that_she_gave_it_under_in_the_same_exchange(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _coordinators(tmp_path) as both:
        # Nadia's restriction copies this earlier answer, and the folder of the copies goes up
        # before the act. An answer beside the copy would therefore always leave first.
        both.answer(both.greta)
        restriction = _restrict_a_lifted_field(both)
        both.answer(both.nadia)
        with monkeypatch.context() as patch:
            _let_greta_synchronise_after_each_file_of_nadias(both, patch)
            both.exchange(both.nadia)
        # QA-2 gives her answer 10 minutes after the connection returns, so it cannot wait for
        # the next exchange that the clock lets send.
        in_store = _places(both.world, ANSWER)
        both.exchange(both.greta, both.greta)

        shared, coordinators = FOLDERS[_SHARED].folder, FOLDERS[_COORDINATORS].folder
        assert [folder for _, folder in in_store] == [shared, coordinators]
        assert _places(both.world, restriction.type)[-1] < in_store[-1]
        # Greta's lift was in force on her computer until the restriction arrived there, and a
        # copy of hers would have shown the answer to every member (UC-43 V5.2, QA-0).
        assert _folders_of(both.world, ANSWER_COPY) == [coordinators]


def test_an_answer_waits_in_the_outbox_while_the_restriction_lacks_its_stamps(
    tmp_path: Path,
) -> None:
    with _coordinators(tmp_path) as both:
        restriction = _restrict_a_lifted_field(both)
        answer = both.answer(both.nadia)
        both.world.silence_notaries()
        both.exchange(both.nadia, both.greta, both.nadia, both.greta)
        restrictions_sent = len(_places(both.world, restriction.type))
        while_unstamped = both.nadia.outbox.records_for(FOLDERS[_COORDINATORS])
        both.world.silence_notaries(silent=False)

        both.exchange(both.nadia, both.nadia, both.greta, both.greta)

        # The restriction lies in the store, and no computer counts it before its stamps come.
        assert (restrictions_sent, while_unstamped) == (4, [answer])
        assert _folders_of(both.world, ANSWER) == [FOLDERS[_COORDINATORS].folder]
        assert _folders_of(both.world, ANSWER_COPY) == []


def test_an_exchange_in_which_annotation_fails_leaves_the_freed_answer_to_the_next_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _coordinators(tmp_path) as both:
        restriction = _restrict_a_lifted_field(both)
        both.answer(both.nadia)
        with monkeypatch.context() as patch:
            _fail_once_on(patch, restriction)
            both.exchange(both.nadia)
        after_the_failure = _places(both.world, ANSWER)

        both.exchange(both.nadia)

        # The restriction arrived, yet Annotation has not judged it, so only a completed exchange
        # sends again at once.
        assert after_the_failure == []
        assert _folders_of(both.world, ANSWER) == [FOLDERS[_COORDINATORS].folder]


def test_a_version_that_arrived_before_the_one_it_replaces_loses_with_it(tmp_path: Path) -> None:
    with _coordinators(tmp_path) as both:
        both.exchange(both.greta, both.nadia)
        experts_too = FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS.value
        first = both.restriction.model_copy(update={"key": both.nadia.key})
        admitting = first.model_copy(
            update={
                "identifier": new_record_id(both.world.clock.now()),
                "body": {**first.body, "readers": experts_too},
            }
        )
        both.world.silence_notaries()
        _save(both.nadia, admitting)
        both.exchange(both.nadia)
        # Two notaries stamp one file in each exchange, so Greta's file takes its stamps first,
        # then the file with the rename, and the file with Nadia's first change last (D-597).
        for notary in both.world.notaries[:2]:
            notary.silent = False
        rename = _rename(both, admitting)
        _save(both.greta, both.restriction)
        both.answer(both.greta)

        both.exchange(both.greta, *([both.nadia] * 4), both.greta, both.greta, both.nadia)

        placed = [each.record.identifier for each in both.greta.arrived()]
        assert placed.index(rename.identifier) < placed.index(admitting.identifier)
        views = [both.view_of(each) for each in (both.greta, both.nadia)]
        assert [view.readers_of(both.field) for view in views] == [
            FieldReaders.COORDINATORS_ONLY
        ] * 2
        assert [view.version_counts(rename.identifier) for view in views] == [False] * 2
        # The rename repeats the readers of the change that lost, and a copy for experts would
        # show them an answer that Greta keeps to the coordinators (UC-43 E10, QA-0).
        assert _folders_of(both.world, ANSWER) == [FOLDERS[_COORDINATORS].folder]
        assert _folders_of(both.world, ANSWER_COPY) == []
        assert both.nadia.outbox.records_for(FOLDERS[_THIRD]) == []


def test_an_expert_who_creates_a_restricted_field_again_stops_no_copy_of_a_late_answer(
    tmp_path: Path,
) -> None:
    with _coordinators(tmp_path) as both, _computer(both.world, "iker") as (iker, _):
        both.exchange(both.greta, both.nadia)
        # Nadia answers before the restriction, and no notary stamps her file until after it.
        both.world.silence_notaries()
        late = both.answer(both.nadia)
        both.exchange(both.nadia)
        both.world.silence_notaries(silent=False)
        _save(both.greta, both.restriction)
        both.exchange(both.greta)
        # The arrival check of acts counts both forged records. An expert may create a field, and
        # the later version keeps the readers of the one that it replaces.
        name = wording_to_json(wording_of("Uso del comedero"))
        first = both.scene.acts_from()[0]
        again = _experts_version(both, iker, first, replaces=None, version=1, name=name)
        opening = _experts_version(both, iker, again, replaces=again.identifier, version=2)
        for forged in (again, opening):
            iker.outbox.append(forged)
        both.exchange(iker)

        both.exchange(both.nadia, both.nadia, both.greta, both.greta)

        placed = [each.record.identifier for each in both.greta.arrived()]
        assert placed.index(opening.identifier) < placed.index(late.identifier)
        view = both.view_of(both.greta)
        assert [view.version_counts(each.identifier) for each in (again, opening)] == [False] * 2
        # Only a coordinator lifts a restriction (UC-43 V7), so Greta's still moves the answer.
        assert _folders_of(both.world, ANSWER) == [FOLDERS[_SHARED].folder]
        assert _folders_of(both.world, ANSWER_COPY) == [FOLDERS[_COORDINATORS].folder]


def test_a_restriction_that_arrives_before_the_rename_it_replaces_lets_no_act_copy_the_answer(
    tmp_path: Path,
) -> None:
    with _coordinators(tmp_path, more_notaries=()) as both:
        lift = _lift_a_restriction(both)
        both.world.silence_notaries()
        rename = _rename(both, lift)
        both.exchange(both.nadia)
        both.world.silence_notaries(silent=False)
        only_coordinators = FieldReaders.COORDINATORS_ONLY.value
        restriction = _nadias_version(both, rename, 5, readers=only_coordinators)
        _save(both.nadia, restriction)
        answer = both.answer(both.nadia)

        both.exchange(both.nadia)
        sent_at_once = _folders_of(both.world, ANSWER)
        # The two notaries stamp one file in each exchange, so the restriction and the answer
        # count on Greta's computer before the rename has its stamps (D-597).
        both.exchange(*([both.greta, both.nadia] * 6), both.greta, both.greta)

        placed = [each.record.identifier for each in both.greta.arrived()]
        assert placed.index(restriction.identifier) < placed.index(answer.identifier)
        assert placed.index(answer.identifier) < placed.index(rename.identifier)
        assert sent_at_once == [FOLDERS[_COORDINATORS].folder]
        # Greta's lift was in force on her computer until the rename arrived, and a copy of hers
        # would have shown the answer to every member (UC-43 V5.2, QA-0).
        assert _folders_of(both.world, ANSWER_COPY) == []


def test_a_lift_that_counts_from_one_stamp_copies_the_answers_once_the_second_arrives(
    tmp_path: Path,
) -> None:
    with _coordinators(tmp_path, more_notaries=()) as both:
        _restrict_and_answer(both)
        # The second notary's clock runs behind, so its stamp leaves the lift at its place and no
        # module hears of the lift again. Only the noted field can then bring the copies.
        second = both.world.notaries[1]
        second.clock, second.silent = FakeClock(), True
        lift = _gretas_lift(both, both.restriction)
        _save(both.greta, lift)
        both.exchange(both.greta, both.greta, both.greta)
        counted = both.view_of(both.greta).version_counts(lift.identifier)
        from_one_stamp = _folders_of(both.world, ANSWER_COPY)
        second.silent = False

        both.exchange(both.greta, both.greta, both.greta)

        # A rival with an earlier stamp could still win until then (UC-10 E11.2, UC-43 E10).
        assert (counted, from_one_stamp) == (True, [])
        assert _folders_of(both.world, ANSWER_COPY) == [FOLDERS[_SHARED].folder]


def test_a_witnessed_rename_holds_no_copy_back(tmp_path: Path) -> None:
    with _coordinators(tmp_path, witnesses=True) as both:
        _restrict_and_answer(both)
        both.world.silence_notaries()
        rename = _rename(both, both.restriction)
        # Greta's computer witnesses the file with the rename, and her next file carries the
        # witness (UC-10 E11.4).
        both.exchange(both.nadia, both.greta, both.greta)
        both.world.silence_notaries(silent=False)
        _save(both.greta, _gretas_lift(both, rename))

        both.exchange(both.greta, both.greta)

        accepted = both.greta.store.files_in(FileState.ACCEPTED)
        assert [file.key for file in accepted if file.dating is Dating.WITNESSED] == [
            both.nadia.key
        ]
        assert _folders_of(both.world, ANSWER_COPY) == [FOLDERS[_SHARED].folder]


@pytest.mark.parametrize(
    ("stamps", "record", "copied"),
    [
        (0, "a version of another field", 1),
        (0, "an answer to the field", 1),
        # An answer in a file with one stamp counts, so the lift copies that answer as well.
        (1, "an answer to the field", 2),
    ],
)
def test_a_file_without_proof_that_holds_no_version_of_the_field_holds_no_copy_back(
    tmp_path: Path, stamps: int, record: str, copied: int
) -> None:
    with _coordinators(tmp_path) as both:
        _restrict_and_answer(both)
        for notary in both.world.notaries[stamps:]:
            notary.silent = True
        if record == "an answer to the field":
            both.answer(both.nadia)
        else:
            for made in both.scene.written_elsewhere(draft("Uso del comedero")):
                _save(both.nadia, made.model_copy(update={"key": both.nadia.key}))
        both.exchange(both.nadia)
        both.world.silence_notaries(silent=False)
        _save(both.greta, _gretas_lift(both, both.restriction))

        both.exchange(both.greta, both.greta)

        store = both.greta.store
        provisional = [each for each in store.files_in(FileState.ACCEPTED) if each.provisional]
        unproven = [*store.files_in(FileState.WAITING_FOR_STAMPS), *provisional]
        assert [file.key for file in unproven] == [both.nadia.key]
        assert _folders_of(both.world, ANSWER_COPY) == [FOLDERS[_SHARED].folder] * copied
