"""Which answers a coordinator's computer copies when she changes who may read their field.

Each test lands originals and copies in files of its own, lets her act arrive and count, and reads
the copies that wait in her outbox. The rules come from UC-43 V7.4, UC-10 V7 and E17, D-370,
D-955 and D-1092.
"""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import FieldReaders, FolderKind
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.records import Record, encode_record
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.answer_copies import ANSWER_COPY, AnswerCopyBody
from pacha.synchronisation.answer_moves import AnswerMover, FieldVersionHandler
from pacha.synchronisation.held_files import HeldFiles
from pacha.synchronisation.records import RecordMaker, read_body
from pacha.synchronisation.restricted_fields import OBSERVATION_FIELD
from tests.support.answer_history import (
    FIELD,
    OneComputer,
    answer,
    copy_of,
    identifier,
    one_computer,
)
from tests.support.bus import stamp_at
from tests.support.clock import FakeClock
from tests.support.moved_answers import FOLDERS, FieldMoves, FieldRows
from tests.support.records import sample_record

_SHARED: Final = FolderKind.SHARED_FOLDER
_COORDINATORS: Final = FolderKind.COORDINATORS_FOLDER
_THIRD: Final = FolderKind.THIRD_FOLDER
_EXPERTS_TOO: Final = FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS


_GRETA: Final = PersonId(uuid.UUID("0190f2a4-0000-7000-8000-0000000000aa"))
_NADIA: Final = PersonId(uuid.UUID("0190f2a4-0000-7000-8000-0000000000bb"))
_NADIAS_KEY: Final = ComputerKeyId("b" * 64)


@dataclass
class _Greta:
    """The computer of a coordinator, whose key signs each change of the readers that she saves."""

    computer: OneComputer
    fields: FieldRows
    outbox: RecordOutbox
    mover: AnswerMover
    changes: int = 1

    def land(self, record: Record, minute: int, kind: FolderKind) -> None:
        """Accept a file of a folder that brings one record."""
        self.computer.land(record, minute, FOLDERS[kind].folder)

    def change(self, readers: FieldReaders) -> list[AnswerCopyBody]:
        """Let her next change of the readers arrive and count, and give the copies it writes."""
        self.arrive(self.save(readers))
        return self.write()

    def save(self, readers: FieldReaders) -> Record:
        """Save her next change of the readers, which waits in the outbox."""
        version = self._next_version(readers)
        self.outbox.append(version)
        self._hand(version, None)
        return version

    def arrive_from_nadia(self, readers: FieldReaders) -> None:
        """Let the next change of the readers arrive from another coordinator's computer."""
        version = self._next_version(readers)
        self.arrive(version.model_copy(update={"author": _NADIA, "key": _NADIAS_KEY}))

    def _next_version(self, readers: FieldReaders) -> Record:
        self.changes += 1
        self.fields.readers[FIELD] = readers
        return sample_record(record_type=OBSERVATION_FIELD).model_copy(
            update={
                "author": _GRETA,
                "body": {"field": str(FIELD), "version": self.changes, "readers": readers.value},
            }
        )

    def arrive(self, version: Record) -> None:
        """Let a change arrive, which leaves the outbox if she saved it here."""
        self.outbox.remove([version])
        number = int(str(version.body["version"]))
        self._hand(version, ArrivalKey(stamp_at(40 + number), version.identifier))

    def _hand(self, version: Record, arrival: ArrivalKey | None) -> None:
        with self.computer.own.transaction():
            FieldVersionHandler(self.computer.own).handle(version, arrival)

    def copied_into(self, kind: FolderKind) -> list[RecordId]:
        """Write the copies that the noted field lacks, and list the answers copied for a folder."""
        self.mover.write(holds_every_file=True)
        return self.waiting_in(kind)

    def waiting_in(self, kind: FolderKind) -> list[RecordId]:
        """List the answers whose copies wait in the outbox for a folder."""
        return [
            read_body(AnswerCopyBody, record).answer
            for record in self.outbox.records_for(FOLDERS[kind])
            if record.type == ANSWER_COPY
        ]

    def write(self) -> list[AnswerCopyBody]:
        """Write the copies that the noted field lacks, and give the new ones of every folder."""
        before = self._waiting()
        self.mover.write(holds_every_file=True)
        return [
            read_body(AnswerCopyBody, record)
            for record in self._waiting()
            if record.type == ANSWER_COPY and record not in before
        ]

    def _waiting(self) -> list[Record]:
        return [record for each in FOLDERS.values() for record in self.outbox.records_for(each)]

    def note_field(self) -> None:
        """Note the field again, as an act that is handed again does (C52 of D-1079)."""
        with self.computer.own.transaction() as connection:
            connection.execute("INSERT INTO field_to_move (field) VALUES (?)", (str(FIELD),))


@pytest.fixture(name="greta")
def _greta(tmp_path: Path) -> Iterator[_Greta]:
    fields = FieldRows()
    moves = FieldMoves(fields)
    rule = moves.rule(OneFolder(FOLDERS[_SHARED]))
    with (
        one_computer(tmp_path) as computer,
        RecordOutbox(tmp_path / OUTBOX_FILE, rule) as outbox,
    ):
        maker = RecordMaker(FakeClock(), sample_record().key)
        mover = AnswerMover(computer.own, fields, FOLDERS, lambda: FOLDERS, outbox, maker)
        yield _Greta(computer, fields, outbox, mover)


def _lines(copies: list[AnswerCopyBody]) -> list[bytes]:
    return [copy.line.encode() for copy in copies]


def test_a_copy_names_the_coordinator_who_changed_the_readers_as_its_author(
    greta: _Greta,
) -> None:
    greta.land(answer(1), 5, _SHARED)
    greta.computer.judge()

    greta.change(FieldReaders.COORDINATORS_ONLY)

    # A copy counts only from a coordinator, so one in the annotator's name would be refused.
    (copy,) = greta.outbox.records_for(FOLDERS[_COORDINATORS])
    assert copy.author == _GRETA


def test_a_refused_copy_in_the_folder_stops_no_copy_of_the_original(greta: _Greta) -> None:
    refused = copy_of(answer(1), 5)
    greta.land(answer(1), 5, _SHARED)
    greta.land(refused, 30, _COORDINATORS)
    greta.computer.judge(refused)

    copies = greta.change(FieldReaders.COORDINATORS_ONLY)

    # A copy that does not count gives its readers no answer, so they still lack it (D-370).
    assert _lines(copies) == [encode_record(answer(1))]


def test_a_copy_that_carries_another_line_stops_no_copy_of_the_original(greta: _Greta) -> None:
    greta.land(answer(1, "Bebe"), 5, _SHARED)
    greta.land(copy_of(answer(1, "Se baña"), 8), 30, _COORDINATORS)
    greta.computer.judge()

    copies = greta.change(FieldReaders.COORDINATORS_ONLY)

    assert _lines(copies) == [encode_record(answer(1, "Bebe"))]


def test_a_copy_in_the_folder_stops_another_copy_of_the_original(greta: _Greta) -> None:
    greta.land(answer(1), 5, _SHARED)
    greta.land(copy_of(answer(1), 5), 30, _COORDINATORS)
    greta.computer.judge()

    copies = greta.change(FieldReaders.COORDINATORS_ONLY)

    assert copies == []


def test_an_answer_whose_file_lies_twice_in_the_store_takes_one_copy(greta: _Greta) -> None:
    file = greta.computer.land(answer(1), 5, FOLDERS[_SHARED].folder)
    greta.computer.repeat(file, "another path/a file sent twice.jsonl")
    greta.computer.judge()

    copies = greta.change(FieldReaders.COORDINATORS_ONLY)

    assert _lines(copies) == [encode_record(answer(1))]


def test_a_file_without_kept_bytes_gives_no_copy_and_the_log_names_its_field(
    greta: _Greta, caplog: pytest.LogCaptureFixture
) -> None:
    greta.land(answer(1), 5, _SHARED)
    greta.land(answer(2), 6, _SHARED)
    greta.computer.judge()
    (first,) = greta.computer.rows("SELECT file FROM record ORDER BY arrived_at LIMIT 1")
    # A file that PACHA accepted before it kept the bytes of accepted files.
    held = HeldFiles(greta.computer.own).connection()
    with greta.computer.own.transaction():
        held.execute("DELETE FROM held.held_file WHERE fingerprint = ?", first)

    copies = greta.change(FieldReaders.COORDINATORS_ONLY)

    assert _lines(copies) == [encode_record(answer(2))]
    assert f"file {first[0]} has no kept bytes; field {FIELD} lacks its answers" in caplog.text


def test_an_answer_that_only_a_refused_copy_brought_is_copied_nowhere(greta: _Greta) -> None:
    refused = copy_of(answer(1), 5)
    greta.land(refused, 30, _THIRD)
    greta.computer.judge(refused)

    # A copy under her signature would count the answer that the check refused (D-370).
    assert greta.change(FieldReaders.COORDINATORS_ONLY) == []


def test_a_refused_copy_in_the_folder_stops_no_copy_of_a_copied_answer(greta: _Greta) -> None:
    refused = copy_of(answer(1), 5, number=1001)
    greta.land(copy_of(answer(1), 5, number=1000), 30, _THIRD)
    greta.land(refused, 31, _COORDINATORS)
    greta.computer.judge(refused)

    copies = greta.change(FieldReaders.COORDINATORS_ONLY)

    assert _lines(copies) == [encode_record(answer(1))]


def test_a_copy_in_the_folder_stops_another_copy_of_a_copied_answer(greta: _Greta) -> None:
    greta.land(copy_of(answer(1), 5, number=1000), 30, _THIRD)
    greta.land(copy_of(answer(1), 5, number=1001), 31, _SHARED)
    greta.computer.judge()
    greta.change(_EXPERTS_TOO)

    assert greta.change(FieldReaders.EVERY_MEMBER) == []


def test_a_copy_that_carries_another_line_stops_no_copy_of_a_copied_answer(greta: _Greta) -> None:
    greta.land(copy_of(answer(1, "Bebe"), 5, number=1000), 30, _THIRD)
    greta.land(copy_of(answer(1, "Se baña"), 8, number=1001), 31, _COORDINATORS)
    greta.computer.judge()

    copies = greta.change(FieldReaders.COORDINATORS_ONLY)

    assert _lines(copies) == [encode_record(answer(1, "Bebe"))]


def test_a_refused_copy_with_an_earlier_arrival_stops_no_copy_of_a_copied_answer(
    greta: _Greta,
) -> None:
    refused = copy_of(answer(1), 2, number=1001)
    greta.land(copy_of(answer(1), 5, number=1000), 30, _THIRD)
    greta.land(refused, 31, _THIRD)
    greta.computer.judge(refused)

    copies = greta.change(FieldReaders.COORDINATORS_ONLY)

    assert [copy.arrived_at for copy in copies] == [stamp_at(5)]


def test_of_two_copies_the_one_with_the_earlier_arrival_travels_on(greta: _Greta) -> None:
    greta.land(copy_of(answer(1), 8, number=1000), 30, _THIRD)
    greta.land(copy_of(answer(1), 5, number=1001), 31, _THIRD)
    greta.computer.judge()

    copies = greta.change(FieldReaders.COORDINATORS_ONLY)

    # The answer counts from the first copy, so the next reader must place it there too (D-694).
    assert [copy.arrived_at for copy in copies] == [stamp_at(5)]


def test_a_copied_answer_that_arrives_after_another_was_copied_takes_its_own_copy(
    greta: _Greta,
) -> None:
    greta.land(copy_of(answer(1), 5, number=1000), 30, _THIRD)
    greta.computer.judge()
    greta.change(FieldReaders.COORDINATORS_ONLY)

    greta.land(copy_of(answer(2), 6, number=1001), 31, _THIRD)
    greta.computer.judge()

    assert _lines(greta.write()) == [encode_record(answer(2))]


@pytest.mark.parametrize("held", ["the originals", "the copies"])
def test_an_answer_to_another_field_stays_where_it_is(greta: _Greta, held: str) -> None:
    other = answer(2).model_copy(update={"body": {"field": str(uuid.uuid4()), "value": "Bebe"}})
    records = [answer(1), other]
    if held == "the copies":
        records = [copy_of(each, 5, number=1000 + place) for place, each in enumerate(records)]
    greta.land(records[0], 30, _THIRD)
    greta.land(records[1], 31, _THIRD)
    greta.computer.judge()

    copies = greta.change(FieldReaders.COORDINATORS_ONLY)

    assert [copy.answer for copy in copies] == [identifier(1)]


@pytest.mark.parametrize("held", ["the original", "a copy"])
def test_an_answer_is_copied_into_each_folder_once(greta: _Greta, held: str) -> None:
    greta.land(answer(1) if held == "the original" else copy_of(answer(1), 5), 30, _SHARED)
    greta.computer.judge()

    first = greta.change(FieldReaders.COORDINATORS_ONLY)
    greta.note_field()
    again = greta.write()
    second = greta.change(_EXPERTS_TOO)

    # Her first copy waits for its stamps, so only her own note stops another one in its folder,
    # and that note says nothing of the folder that the next change opens.
    assert (len(first), again, len(second)) == (1, [], 1)


def test_the_answer_that_counts_is_copied_and_the_record_that_reuses_its_identifier_is_not(
    greta: _Greta,
) -> None:
    original = answer(1, "Bebe")
    greta.land(copy_of(original, 5), 30, _THIRD)
    greta.land(answer(1, "Se baña"), 12, _SHARED)
    greta.computer.judge()

    copies = greta.change(FieldReaders.COORDINATORS_ONLY)

    assert _lines(copies) == [encode_record(original)]


def test_an_original_that_arrives_after_a_copy_of_its_reused_identifier_takes_its_own_copy(
    greta: _Greta,
) -> None:
    greta.land(answer(1, "Se baña"), 12, _SHARED)
    greta.computer.judge()
    first = greta.change(FieldReaders.COORDINATORS_ONLY)

    greta.land(answer(1, "Bebe"), 5, _SHARED)
    greta.computer.judge()
    second = greta.write()

    # The original's file reached her late, and its earlier stamp gives it the count (UC-10 E17).
    assert (_lines(first), _lines(second)) == (
        [encode_record(answer(1, "Se baña"))],
        [encode_record(answer(1, "Bebe"))],
    )


def test_an_act_waits_for_its_folder_after_an_earlier_act_that_admitted_experts_lost(
    greta: _Greta,
) -> None:
    lost, waiting = (
        sample_record(record_type=OBSERVATION_FIELD).model_copy(
            update={"body": {"field": str(FIELD), "version": number, "readers": _EXPERTS_TOO.value}}
        )
        for number in (2, 3)
    )
    greta.fields.refused.add(lost.identifier)
    handler = FieldVersionHandler(greta.computer.own)
    greta.outbox.append(waiting)
    with greta.computer.own.transaction():
        handler.handle(lost, ArrivalKey(stamp_at(5), lost.identifier))
        handler.handle(waiting, None)

    # The store refuses the third folder, so it holds the shared one alone.
    mover = replace(greta.mover, held=lambda: {_SHARED: FOLDERS[_SHARED]})
    held_back = mover.write(holds_every_file=True)

    # Another coordinator's act arrived, lost and left no folder, so this one still needs it.
    assert held_back == {waiting.identifier}


def test_a_waiting_change_copies_no_answer_that_only_fewer_people_may_read(greta: _Greta) -> None:
    greta.land(answer(1), 5, _SHARED)
    greta.save(_EXPERTS_TOO)
    greta.save(FieldReaders.COORDINATORS_ONLY)
    # She answered after her second change, and the file with that answer arrived before the file
    # with the two changes.
    greta.land(answer(2), 6, _COORDINATORS)
    greta.computer.judge()

    third, coordinators = greta.copied_into(_THIRD), greta.copied_into(_COORDINATORS)

    # A rival may win over her second change alone, and experts would then read an answer that
    # she gave for the coordinators (UC-43 E10, QA-0).
    assert (third, coordinators) == ([identifier(1)], [identifier(1)])


def test_a_waiting_change_that_admits_experts_copies_nothing_beside_her_waiting_restriction(
    greta: _Greta,
) -> None:
    greta.land(answer(1), 5, _SHARED)
    greta.computer.judge()
    greta.save(FieldReaders.COORDINATORS_ONLY)

    greta.save(_EXPERTS_TOO)

    # Only the restriction leaves with blankings, so its copies alone have to go up first.
    assert (greta.copied_into(_COORDINATORS), greta.copied_into(_THIRD)) == ([identifier(1)], [])


def test_a_change_that_loses_after_her_waiting_restriction_showed_experts_no_answer(
    greta: _Greta,
) -> None:
    restriction = greta.save(FieldReaders.COORDINATORS_ONLY)
    # The file with her answer counts, while the file with her restriction waits for its stamps.
    greta.land(answer(1), 5, _COORDINATORS)
    greta.computer.judge()
    admitting = greta.save(_EXPERTS_TOO)
    while_waiting = greta.copied_into(_THIRD)

    greta.arrive(restriction)
    greta.fields.refused.add(admitting.identifier)
    greta.arrive(admitting)

    # Another coordinator's change won, so the coordinators stay the only readers (UC-43 E10).
    assert (while_waiting, greta.copied_into(_THIRD)) == ([], [])


@pytest.mark.parametrize("held", ["the original", "a copy"])
def test_a_waiting_change_copies_an_answer_that_a_copy_already_shows_to_more_people(
    greta: _Greta, held: str
) -> None:
    original = answer(1) if held == "the original" else copy_of(answer(1), 5, number=1000)
    greta.land(original, 5, _COORDINATORS)
    greta.land(copy_of(answer(1), 5, number=1001), 30, _SHARED)
    greta.computer.judge()

    greta.save(_EXPERTS_TOO)

    # A lift copied the answer into the shared folder, where every member reads it already.
    assert greta.copied_into(_THIRD) == [identifier(1)]


@pytest.mark.parametrize("held", ["the original and its copy", "a copy"])
def test_a_waiting_change_copies_no_answer_that_only_a_copy_for_fewer_people_brought(
    greta: _Greta, held: str
) -> None:
    if held == "the original and its copy":
        greta.land(answer(1), 5, _COORDINATORS)
    greta.land(copy_of(answer(1), 5), 30, _COORDINATORS)
    greta.computer.judge()

    greta.save(_EXPERTS_TOO)

    assert greta.copied_into(_THIRD) == []


def test_a_refused_copy_in_the_shared_folder_opens_no_answer_to_a_waiting_change(
    greta: _Greta,
) -> None:
    refused = copy_of(answer(1), 5)
    greta.land(answer(1), 5, _COORDINATORS)
    greta.land(refused, 30, _SHARED)
    greta.computer.judge(refused)

    greta.save(_EXPERTS_TOO)

    # Only the coordinators read the answer, since no member's computer counts that copy (D-370).
    assert greta.copied_into(_THIRD) == []


def test_the_copies_of_an_earlier_waiting_act_follow_once_the_store_takes_its_folder(
    greta: _Greta,
) -> None:
    greta.land(answer(1), 5, _SHARED)
    greta.computer.judge()
    greta.save(_EXPERTS_TOO)
    greta.save(FieldReaders.COORDINATORS_ONLY)
    refusing = {kind: FOLDERS[kind] for kind in (_SHARED, _COORDINATORS)}
    replace(greta.mover, held=lambda: refusing).write(holds_every_file=True)
    while_refused = greta.waiting_in(_THIRD)

    # The store takes the third folder now, and both acts still wait in the outbox.
    assert (while_refused, greta.copied_into(_THIRD)) == ([], [identifier(1)])


def test_the_copies_of_an_act_that_counts_wait_while_the_store_lacks_its_folder(
    greta: _Greta,
) -> None:
    greta.change(FieldReaders.COORDINATORS_ONLY)
    greta.land(answer(1), 5, _COORDINATORS)
    greta.computer.judge()
    greta.arrive(greta.save(_EXPERTS_TOO))
    lacking = {kind: FOLDERS[kind] for kind in (_SHARED, _COORDINATORS)}
    replace(greta.mover, held=lambda: lacking).write(holds_every_file=True)
    while_lacking = greta.waiting_in(_THIRD)

    # Someone deleted the third folder in the store, and it is there again.
    assert (while_lacking, greta.copied_into(_THIRD)) == ([], [identifier(1)])


@pytest.mark.parametrize("arrives", [False, True], ids=["while it waits", "once it counts"])
def test_a_restriction_copies_the_answers_of_a_third_folder_that_no_act_names_any_more(
    greta: _Greta, *, arrives: bool
) -> None:
    greta.land(answer(1), 5, _THIRD)
    greta.computer.judge()
    restriction = greta.save(FieldReaders.COORDINATORS_ONLY)
    if arrives:
        greta.arrive(restriction)

    # The act that admitted experts lost, so her computer no longer counts the folder as held.
    lacking = {kind: FOLDERS[kind] for kind in (_SHARED, _COORDINATORS)}
    greta.mover = replace(greta.mover, held=lambda: lacking)

    assert greta.copied_into(_COORDINATORS) == [identifier(1)]


def test_a_later_act_of_another_coordinator_leaves_the_copies_to_her_computer(
    greta: _Greta,
) -> None:
    greta.change(FieldReaders.COORDINATORS_ONLY)
    greta.arrive_from_nadia(_EXPERTS_TOO)

    greta.land(answer(1), 5, _SHARED)
    greta.computer.judge()

    # The answer lies in neither folder, and only the computer that signed the act in force
    # copies it (UC-43 V7.4).
    assert greta.write() == []


def test_a_field_of_which_no_version_arrived_yet_stops_no_exchange(greta: _Greta) -> None:
    # Greta just made the field for every member to read, so its one version still waits.
    greta.save(FieldReaders.EVERY_MEMBER)

    assert greta.write() == []


def test_a_field_waits_until_annotation_judged_the_version_that_arrived_last(
    greta: _Greta,
) -> None:
    greta.change(FieldReaders.COORDINATORS_ONLY)
    greta.land(answer(1), 5, _COORDINATORS)
    greta.computer.judge()
    greta.fields.behind = True
    while_behind = greta.change(FieldReaders.EVERY_MEMBER)

    greta.fields.behind = False

    # Annotation failed on the lift and caught up later, and nothing notes the field again then.
    assert (while_behind, _lines(greta.write())) == ([], [encode_record(answer(1))])


def test_a_waiting_restriction_copies_while_annotation_has_still_to_judge_an_earlier_version(
    greta: _Greta,
) -> None:
    greta.land(answer(1), 5, _SHARED)
    greta.computer.judge()
    greta.change(_EXPERTS_TOO)
    greta.fields.behind = True

    greta.save(FieldReaders.COORDINATORS_ONLY)

    # Her restriction leaves at this exchange with its blankings, so its copies cannot wait.
    assert greta.copied_into(_COORDINATORS) == [identifier(1)]
