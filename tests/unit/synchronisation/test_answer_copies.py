"""The answer copy: what its body proves, and how the history counts the answer that it carries.

The tests of the history write its rows directly, as an exchange does, so that a property can try
any order of files. The rules come from UC-43 V7.4, UC-10 V7, E13 and E17, D-694 and D-1091.
"""

import dataclasses
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from pacha.shared_kernel.bus import ReusedCopy
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.records import Record, encode_record, fingerprint_of
from pacha.shared_kernel.values import ArrivalKey, Fingerprint
from pacha.synchronisation.answer_copies import AnswerCopyBody, note_answered_fields
from pacha.synchronisation.answer_moves import FieldVersionHandler
from pacha.synchronisation.exchange_store import ReadRecord
from pacha.synchronisation.records import MESSAGE
from pacha.synchronisation.restricted_fields import OBSERVATION_FIELD
from tests.support.answer_history import (
    FIELD,
    OneComputer,
    answer,
    copy_body,
    copy_of,
    identifier,
    one_computer,
)
from tests.support.bus import stamp_at
from tests.support.exchange_world import waiting_file

_COPIED_AT: Final = 30


def test_a_copy_names_the_answer_that_its_line_holds() -> None:
    original = answer(1)

    assert copy_body(original, 5).carried() == original


@pytest.mark.parametrize(
    "fault",
    [
        {"fingerprint": fingerprint_of(b"another line")},
        {"answer": str(identifier(2))},
        {"line": encode_record(answer(1, "Se baña")).decode()},
    ],
    ids=["another fingerprint", "another answer", "another line"],
)
def test_a_copy_whose_line_is_not_the_answer_that_it_names_does_not_read(
    fault: dict[str, str],
) -> None:
    fields = copy_body(answer(1), 5).model_dump(mode="json")

    with pytest.raises(ValidationError, match="the copy names"):
        AnswerCopyBody.model_validate_json(json.dumps({**fields, **fault}))


def test_a_copy_carries_no_record_of_another_type() -> None:
    grant = answer(1).model_copy(update={"type": "RoleGrant"})

    # The bus hands the carried record on without its type's own check, so a grant that travelled
    # as an answer would give a role that no coordinator's act gave (D-370).
    with pytest.raises(ValidationError, match="not the answer"):
        copy_body(grant, 5)


def test_an_answer_that_only_a_copy_brought_counts_where_the_answer_itself_arrived(
    tmp_path: Path,
) -> None:
    with one_computer(tmp_path) as computer:
        computer.land(answer(2), 9)
        computer.judge()
        computer.heard()

        computer.land(copy_of(answer(1), 5), _COPIED_AT)
        unjudged = computer.heard()
        listed = len(list(computer.history.after(None)))
        counted = computer.history.count_through(ArrivalKey(stamp_at(9), identifier(2)))
        computer.judge()

        # The unjudged copy lists no place that the count leaves out, or a module would replay at
        # every start (D-1091).
        assert (listed, counted) == (1, 1)
        # No module hears the answer before the check judged its copy (D-370). Its place lies
        # before the module's checkpoint, so the module replays (C52 of D-1079).
        assert unjudged == [(stamp_at(9), identifier(2))]
        assert computer.heard() == [(stamp_at(5), identifier(1)), (stamp_at(9), identifier(2))]


def test_the_history_after_a_copied_answers_place_does_not_list_the_answer_again(
    tmp_path: Path,
) -> None:
    with one_computer(tmp_path) as computer:
        computer.land(copy_of(answer(1), 5, number=1000), _COPIED_AT)
        computer.judge()

        later = computer.history.after(ArrivalKey(stamp_at(5), identifier(1)))

        assert [item.record.identifier for item in later] == [identifier(1000)]


def test_an_answer_whose_copy_names_a_later_place_waits_for_the_records_before_that_place(
    tmp_path: Path,
) -> None:
    with one_computer(tmp_path) as computer:
        # Only a false copy names an arrival later than its own, and no check compares the two.
        computer.land(copy_of(answer(1), _COPIED_AT + 5, number=1000), _COPIED_AT)
        computer.judge()

        computer.land(answer(2), _COPIED_AT + 1)

        # A module that heard the answer now would go past a record that nothing judged (D-370).
        listed = [item.record.identifier for item in computer.history.after(None)]
        assert listed == [identifier(1000)]


def test_a_refused_copy_gives_no_answer(tmp_path: Path) -> None:
    with one_computer(tmp_path) as computer:
        copy = copy_of(answer(1), 5)
        computer.land(copy, _COPIED_AT)

        computer.judge(copy)

        assert computer.heard() == []


def test_a_refused_copy_that_names_an_earlier_arrival_hides_no_copy_that_counts(
    tmp_path: Path,
) -> None:
    # Any member may sign a copy, so a refused one must not silence a coordinator's (D-370).
    refused = copy_of(answer(1), 2, number=1000)
    with one_computer(tmp_path) as computer:
        computer.land(refused, _COPIED_AT)
        computer.land(copy_of(answer(1), 5, number=1001), _COPIED_AT + 1)

        computer.judge(refused)

        assert computer.heard() == [(stamp_at(5), identifier(1))]


def test_the_original_counts_at_its_own_arrival_whatever_arrival_a_copy_names(
    tmp_path: Path,
) -> None:
    # A late stamp may move the original's arrival after the copy was written (D-597).
    with one_computer(tmp_path) as computer:
        computer.land(copy_of(answer(1), 5), _COPIED_AT)
        computer.land(answer(1), 8)

        computer.judge()

        assert computer.counted() == [(stamp_at(8), identifier(1), _line(answer(1)))]


def test_of_two_copies_the_one_with_the_earlier_arrival_gives_the_answer(tmp_path: Path) -> None:
    with one_computer(tmp_path) as computer:
        computer.land(copy_of(answer(1), 8, number=1000), _COPIED_AT)
        computer.land(copy_of(answer(1), 5, number=1001), _COPIED_AT + 1)

        computer.judge()

        assert computer.heard() == [(stamp_at(5), identifier(1))]


def test_a_later_record_with_a_copied_answers_identifier_loses_where_only_the_copy_is_held(
    tmp_path: Path,
) -> None:
    original, reuse = answer(1, "Bebe"), answer(1, "Se baña")
    with (
        one_computer(_made(tmp_path / "holder")) as holder,
        one_computer(_made(tmp_path / "reader")) as reader,
    ):
        holder.land(original, 5)
        for computer in (holder, reader):
            computer.land(reuse, 12)
            computer.judge()
            computer.heard()
            computer.land(copy_of(original, 5), _COPIED_AT)
            computer.judge()

        # The record with the earliest stamp counts, and the other is marked reused (UC-10 E17.2).
        assert reader.counted() == [(stamp_at(5), identifier(1), _line(original))]
        assert reader.reused() == [_line(reuse)]
        # Both computers reach one state, though one of them never held the original (D-694).
        assert (reader.counted(), reader.reused()) == (holder.counted(), holder.reused())
        # The module that heard the later record replays, and hears the answer in its place.
        assert reader.heard() == [(stamp_at(5), identifier(1))]


def test_the_mark_of_a_reused_identifier_names_the_accepted_files_of_the_copy_and_the_record(
    tmp_path: Path,
) -> None:
    with one_computer(tmp_path) as computer:
        kept = computer.land(answer(1, "Se baña"), 12)
        counted = computer.land(copy_of(answer(1, "Bebe"), 5), _COPIED_AT)
        for file in (kept, counted):
            # A repeated copy at a path that sorts first is no file that counts (D-601).
            computer.repeat(file, f"another folder/{file}.jsonl")

        computer.judge()

        # The coordinators' notice shows both paths, so she finds the two files (UC-10 E17.2).
        (files,) = computer.reused_files()
        assert files == ReusedCopy(counted_in=_path_of(counted), kept_in=_path_of(kept))


def test_a_refused_copy_takes_no_count_from_a_record_with_its_answers_identifier(
    tmp_path: Path,
) -> None:
    copy = copy_of(answer(1, "Bebe"), 5)
    with one_computer(tmp_path) as computer:
        computer.land(answer(1, "Se baña"), 12)
        computer.land(copy, _COPIED_AT)

        computer.judge(copy)

        assert computer.counted() == [(stamp_at(12), identifier(1), _line(answer(1, "Se baña")))]
        assert computer.reused() == []


def test_a_copy_that_waits_for_another_judgement_takes_no_count_meanwhile(tmp_path: Path) -> None:
    reuse = answer(1, "Se baña")
    with one_computer(tmp_path) as computer:
        computer.land(reuse, 12)
        computer.land(copy_of(answer(1, "Bebe"), 5), _COPIED_AT)
        computer.judge()

        # A file that lands before the copy makes the check judge the copy again.
        computer.land(answer(2), 20)

        # The history lists no answer of the copy yet, so the identifier must not vanish.
        assert computer.counted() == [(stamp_at(12), identifier(1), _line(reuse))]


def test_the_first_copy_that_counts_decides_whether_a_record_is_its_original(
    tmp_path: Path,
) -> None:
    held, other = answer(1, "Bebe"), answer(1, "Se baña")
    with one_computer(tmp_path) as computer:
        computer.land(held, 12)
        computer.land(copy_of(held, 5, number=1000), _COPIED_AT)
        computer.land(copy_of(other, 8, number=1001), _COPIED_AT + 1)

        computer.judge()

        # The later copy comes after a copy of the held record, so it overtakes nothing.
        assert computer.counted() == [(stamp_at(12), identifier(1), _line(held))]
        assert computer.reused() == []


def test_a_refused_copy_of_a_later_record_does_not_save_it_from_the_copy_that_counts(
    tmp_path: Path,
) -> None:
    original, reuse = answer(1, "Bebe"), answer(1, "Se baña")
    refused = copy_of(reuse, 2, number=1000)
    with one_computer(tmp_path) as computer:
        computer.land(reuse, 12)
        computer.land(refused, _COPIED_AT)
        computer.land(copy_of(original, 5, number=1001), _COPIED_AT + 1)

        computer.judge(refused)

        assert computer.counted() == [(stamp_at(5), identifier(1), _line(original))]


def test_a_withdrawn_file_takes_the_answer_that_its_copy_carried(tmp_path: Path) -> None:
    with one_computer(tmp_path) as computer:
        file = computer.land(copy_of(answer(1), 5), _COPIED_AT)
        computer.land(answer(2), _COPIED_AT + 1)
        computer.judge()
        last = [item.key for item in computer.history.after(None)][-1]
        before = computer.history.count_through(last)

        computer.withdraw(file)
        computer.judge()

        # The count grows, so every module that heard the answer replays without it (UC-10 E14.2).
        assert computer.counted() == [
            (stamp_at(_COPIED_AT + 1), identifier(2), _line(answer(2))),
        ]
        assert computer.history.count_through(last) > before
        assert computer.rows("SELECT copy FROM carried_answer") == []


def test_a_copy_that_counts_again_after_a_withdrawal_gives_its_own_answer(tmp_path: Path) -> None:
    with one_computer(tmp_path) as computer:
        # Two copies reuse one record identifier, so the later one counts only once the file of
        # the first one leaves (UC-10 E17.1).
        file = computer.land(copy_of(answer(1), 5), _COPIED_AT)
        computer.land(copy_of(answer(2), 6), _COPIED_AT + 1)
        computer.judge()

        computer.withdraw(file)
        computer.judge()

        assert computer.counted() == [(stamp_at(6), identifier(2), _line(answer(2)))]


def test_a_copy_that_another_file_brings_at_an_earlier_stamp_gives_its_answer_once(
    tmp_path: Path,
) -> None:
    copy = copy_of(answer(1), 5)
    with one_computer(tmp_path) as computer:
        computer.land(copy, _COPIED_AT + 1)
        computer.judge()

        computer.land(copy, _COPIED_AT)
        computer.judge()

        assert computer.heard() == [(stamp_at(5), identifier(1))]


def test_an_answer_leaves_with_the_copy_whose_identifier_an_earlier_record_takes(
    tmp_path: Path,
) -> None:
    copy = copy_of(answer(1), 5, number=1000)
    with one_computer(tmp_path) as computer:
        computer.land(copy, _COPIED_AT)
        computer.judge()
        computer.heard()
        between = ArrivalKey(stamp_at(_COPIED_AT - 1), identifier(1000))
        before = computer.history.count_through(between)

        # Of the two records with the copy's identifier, the one that arrived first counts, so
        # the copy gives no answer any more (UC-10 E17.2).
        computer.land(answer(1000), _COPIED_AT - 5)
        computer.judge()

        taker = (stamp_at(_COPIED_AT - 5), identifier(1000), _line(answer(1000)))
        assert computer.counted() == [taker]
        # One record joined and one answer left before this place. The count still grows, so a
        # module that a power cut stopped here replays (C52 of D-1079).
        assert computer.history.count_through(between) > before
        # A count over the number of listed arrivals would make every module replay at each start.
        arrivals = [item.key for item in computer.history.after(None)]
        assert computer.history.count_through(arrivals[-1]) == len(arrivals)


def test_a_copy_that_lands_notes_its_field_for_the_next_exchange(tmp_path: Path) -> None:
    with one_computer(tmp_path) as computer:
        _change_readers(computer, FIELD)

        computer.land(copy_of(answer(1), 5), _COPIED_AT)

        # The signer of a later change may hold the answer by this copy alone (UC-43 V7.4).
        assert _noted(computer) == [str(FIELD)]


def test_a_file_notes_each_changed_field_that_its_answers_name(tmp_path: Path) -> None:
    other, unchanged, asked = (ObservationFieldId(UUID(int=number)) for number in (1, 2, 3))
    with one_computer(tmp_path) as computer:
        _change_readers(computer, FIELD, other, asked)
        # A message names the field that it asks about, and it is no answer to copy.
        message = _about(3, asked).model_copy(update={"type": MESSAGE})
        records = [answer(1), _about(2, other), _about(4, unchanged), message]

        with computer.own.transaction() as connection:
            note_answered_fields(connection, records)

        assert _noted(computer) == sorted([str(FIELD), str(other)])


def test_an_answer_whose_file_moves_to_another_arrival_notes_its_field_again(
    tmp_path: Path,
) -> None:
    other = ObservationFieldId(UUID(int=1))
    first, second = answer(1), _about(2, other)
    with one_computer(tmp_path) as computer:
        file = computer.store.accepted_with(computer.land(first, _COPIED_AT, beside=[second]))
        assert file is not None
        _change_readers(computer, FIELD, other)

        # A witness dates the file earlier than its stamps did (D-908).
        earlier = dataclasses.replace(file, arrived_at=stamp_at(_COPIED_AT - 5))
        records = [ReadRecord.read(encode_record(each)) for each in (first, second)]
        computer.store.move(file, earlier, records)

        assert _noted(computer) == sorted([str(FIELD), str(other)])


@pytest.mark.parametrize(
    ("minute", "noted"),
    [(_COPIED_AT - 1, [str(FIELD)]), (_COPIED_AT + 1, [])],
    ids=["at an earlier stamp", "at a later stamp"],
)
def test_an_answer_that_a_second_file_brings_notes_its_field_only_when_it_moves(
    tmp_path: Path, minute: int, noted: list[str]
) -> None:
    with one_computer(tmp_path) as computer:
        computer.land(answer(1), _COPIED_AT)
        _change_readers(computer, FIELD)

        computer.land(answer(1), minute)

        # Of two copies of one record, the earliest counts (UC-10 E17.1), so the history takes
        # nothing from a later file.
        assert _noted(computer) == noted


@pytest.mark.parametrize("value", ["Bebe", "Se baña"], ids=["the same line", "another line"])
def test_an_answer_that_counts_again_after_a_withdrawal_notes_its_field(
    tmp_path: Path, value: str
) -> None:
    with one_computer(tmp_path) as computer:
        # The later file holds the same line (UC-10 E17.1) or reuses the identifier with other
        # content (E17.2). Its answer counts once the first file leaves.
        file = computer.land(answer(1, "Bebe"), _COPIED_AT)
        computer.land(answer(1, value), _COPIED_AT + 1)
        _change_readers(computer, FIELD)

        computer.withdraw(file)

        assert _noted(computer) == [str(FIELD)]


def _about(number: int, field: ObservationFieldId) -> Record:
    """Make an answer to a field of the test's own."""
    return answer(number).model_copy(update={"body": {"field": str(field), "value": "Bebe"}})


def _change_readers(computer: OneComputer, *fields: ObservationFieldId) -> None:
    """Keep a version of each field, after an exchange that already looked for its copies."""
    with computer.own.transaction() as connection:
        for number, field in enumerate(fields, start=500):
            body = {"field": str(field), "version": 2, "readers": "coordinators only"}
            version = answer(number).model_copy(update={"type": OBSERVATION_FIELD, "body": body})
            FieldVersionHandler(computer.own).handle(version, None)
        connection.execute("DELETE FROM field_to_move")


def _noted(computer: OneComputer) -> list[object]:
    """List the fields that the next exchange looks at, in the order of their identifiers."""
    return [field for (field,) in computer.rows("SELECT field FROM field_to_move ORDER BY field")]


_MINUTES: Final = st.integers(min_value=0, max_value=20)


@st.composite
def _deliveries(draw: st.DrawFn) -> tuple[dict[int, int], list[tuple[Record, int]]]:
    """Draw answers with their arrivals, and the files that bring each one, in any order.

    Each answer reaches the computer as its original, by one or two copies, or by both.
    """
    minutes = draw(st.lists(_MINUTES, min_size=1, max_size=5))
    answers = dict(enumerate(minutes, start=1))
    files: list[tuple[Record, int]] = []
    for number, minute in answers.items():
        copies = draw(st.integers(min_value=0, max_value=2))
        if copies == 0 or draw(st.booleans()):
            files.append((answer(number), minute))
        for each in range(copies):
            stamp = draw(st.integers(min_value=21, max_value=40))
            files.append((copy_of(answer(number), minute, number=1000 * number + each), stamp))
    return answers, draw(st.permutations(files))


@given(delivered=_deliveries(), judged_one_by_one=st.booleans())
def test_each_answer_counts_once_at_its_own_arrival_whatever_files_bring_it_in_any_order(
    delivered: tuple[dict[int, int], list[tuple[Record, int]]],
    *,
    judged_one_by_one: bool,
) -> None:
    answers, files = delivered
    with TemporaryDirectory() as folder, one_computer(Path(folder)) as computer:
        for record, minute in files:
            computer.land(record, minute)
            if judged_one_by_one:
                computer.judge()
                computer.heard()
        computer.judge()

        expected = sorted((stamp_at(minute), identifier(each)) for each, minute in answers.items())
        assert [(stamp, record) for stamp, record, _ in computer.counted()] == expected
        # A module that followed the files one by one holds what a whole reading gives.
        assert computer.heard() == expected


@given(
    values=st.permutations(("Bebe", "Se baña")),
    arrived=_MINUTES,
    reused=_MINUTES,
    order=st.permutations(("original", "reuse", "copy")),
)
def test_a_reused_identifier_leaves_one_answer_on_a_holder_of_the_original_and_of_its_copy(
    values: list[str], arrived: int, reused: int, order: list[str]
) -> None:
    original, reuse = (answer(1, value) for value in values)
    files = {
        "original": (original, arrived),
        "reuse": (reuse, reused),
        "copy": (copy_of(original, arrived), _COPIED_AT),
    }
    with (
        TemporaryDirectory() as folder,
        one_computer(_made(Path(folder) / "holder")) as holder,
        one_computer(_made(Path(folder) / "reader")) as reader,
    ):
        for name in order:
            holder.land(*files[name])
            if name != "original":
                reader.land(*files[name])
        holder.judge()
        reader.judge()

        # The earlier stamp decides, and the lower line decides between equal stamps (D-601).
        minute, line = min((arrived, _line(original)), (reused, _line(reuse)))
        assert reader.counted() == [(stamp_at(minute), identifier(1), line)]
        assert reader.counted() == holder.counted()


def _made(folder: Path) -> Path:
    folder.mkdir()
    return folder


def _line(record: Record) -> Fingerprint:
    return fingerprint_of(encode_record(record))


def _path_of(file: Fingerprint) -> str:
    # The path that OneComputer gives the file, by ``waiting_file``.
    return waiting_file(str(file), str(file)).path
