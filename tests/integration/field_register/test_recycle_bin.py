"""The register's «Papelera» erases the kept answers after its days, on the real SQLite file.

A coordinator's «no» bins the notes through the real service and subscriber; the bin then runs
over the module's file as the trusted clock advances (UC-51 V6, D-968). A second computer reads
the same records from a signed record file and reaches the same rows at another time.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.bodies import NotesAnswerBody, plain_body
from pacha.field_register.domain import KeptAnswer
from pacha.field_register.records import NOTES_ANSWER, RecordWriter, entity_of
from pacha.field_register.recycle_bin import RecycleBin
from pacha.field_register.tables import KeptAnswerRow, VisitRow
from pacha.shared_kernel.enumerations import FileState, RegisterNotesAnswer, VisitAction
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import PersonId, VisitId
from pacha.shared_kernel.services import MarkedTime
from pacha.shared_kernel.values import Fingerprint
from tests.support.bus import arrival
from tests.support.field_register import (
    COORDINATOR,
    KEY,
    PLACED,
    FakeOrganisations,
    RegisterWorld,
    new_visit,
    second_computer,
    through_a_record_file,
)

SONG = Fingerprint("5a" * 32)
DAY = dt.timedelta(days=1)
NO_TIME: Final = "no check has given the time since PACHA started, and none ever did here"
SECOND_COORDINATOR: Final = PersonId(uuid.UUID(int=3))


class RefusingClock:
    """The core's ``StoreClock`` with no time to give (D-371).

    ``StoreClock`` refuses while no check has given the time since the start and no earlier
    check kept the computer's error. The running core gives the bin that clock from the first
    start, with or without a key.
    """

    def now(self) -> dt.datetime:
        """Refuse with the message of ``StoreClock`` in that case."""
        raise LookupError(NO_TIME)

    def marked_now(self) -> MarkedTime:
        """Refuse with the message of ``StoreClock`` in that case."""
        raise LookupError(NO_TIME)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[RegisterWorld]:
    with RegisterWorld.open(tmp_path / "author") as opened:
        yield opened


def _bin(world: RegisterWorld) -> RecycleBin:
    return RecycleBin(world.own, world.clock, FakeOrganisations())


def _visit(world: RegisterWorld) -> VisitId:
    deployment = world.deployment(world.camera(), frozenset({world.survey()}))
    world.service.add_visit_by_hand(
        COORDINATOR, deployment, new_visit(VisitAction.REVISION, PLACED + 3 * DAY)
    )
    (row,) = world.rows(
        VisitRow,
        VisitRow.deployment == str(deployment),
        VisitRow.action == VisitAction.REVISION.value,
    )
    return VisitId(uuid.UUID(row.id))


def _states(world: RegisterWorld) -> set[tuple[str, str, str | None, str | None, str | None]]:
    return {
        (r.id, r.file_state, r.file_state_since, r.text, r.recording)
        for r in world.rows(KeptAnswerRow)
    }


def _ends(world: RegisterWorld) -> dt.datetime:
    (row,) = world.rows(KeptAnswerRow)
    binned = entity_of(KeptAnswer, row)
    assert binned.file_state_since is not None
    return binned.file_state_since + 30 * DAY


def test_a_note_and_a_recording_erase_after_thirty_days_and_the_visit_keeps_its_answers(
    world: RegisterWorld,
) -> None:
    visit = _visit(world)
    note = world.kept_answer(visit, "Rain since dawn")
    song = world.kept_answer(visit, "Birdsong at the camera", recording=SONG)
    before = [row.__data__ for row in world.rows(VisitRow)]
    binned_at = world.clock.now()
    world.service.answer_register_notes_line(COORDINATOR, RegisterNotesAnswer.ERASE)
    recycle_bin = _bin(world)

    world.clock.advance(29 * DAY)
    waited = recycle_bin.erase_due()
    in_the_bin = _states(world)
    world.clock.advance(DAY)
    erased = recycle_bin.erase_due()
    world.clock.advance(DAY)
    again = recycle_bin.erase_due()

    binned, ends = to_column(binned_at), to_column(binned_at + 30 * DAY)
    assert (waited, erased, again) == (0, 2, 0)
    assert in_the_bin == {
        (str(note), FileState.IN_THE_RECYCLE_BIN.value, binned, "Rain since dawn", None),
        (str(song), FileState.IN_THE_RECYCLE_BIN.value, binned, "Birdsong at the camera", SONG),
    }
    assert _states(world) == {
        (str(note), FileState.ERASED.value, ends, None, None),
        (str(song), FileState.ERASED.value, ends, None, SONG),
    }
    # The visit keeps its standard answers, such as its moment, its action and its cards.
    assert [row.__data__ for row in world.rows(VisitRow)] == before


def test_an_answer_restored_before_its_days_end_stays_in_use(world: RegisterWorld) -> None:
    visit = VisitId(uuid.UUID(int=0x80CF))
    kept = world.kept_answer(visit, "Rain since dawn")
    world.service.answer_register_notes_line(COORDINATOR, RegisterNotesAnswer.ERASE)
    world.clock.advance(10 * DAY)
    with world.own.bound():
        binned = entity_of(KeptAnswer, KeptAnswerRow.get_by_id(str(kept)))
    # The answer leaves the bin as a restore of D-968 leaves it: available again.
    restored = binned.send_to_bin(FileState.AVAILABLE, world.clock.now())
    RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, restored)

    world.clock.advance(25 * DAY)
    erased = _bin(world).erase_due()

    assert erased == 0
    assert _states(world) == {
        (
            str(kept),
            FileState.AVAILABLE.value,
            to_column(restored.file_state_since),
            "Rain since dawn",
            None,
        ),
    }


def test_two_computers_that_run_the_bin_at_different_times_hold_the_same_rows(
    world: RegisterWorld, tmp_path: Path
) -> None:
    world.kept_answer(VisitId(uuid.UUID(int=0x80CF)), "Rain since dawn", recording=SONG)
    world.service.answer_register_notes_line(COORDINATOR, RegisterNotesAnswer.ERASE)

    with second_computer(world, tmp_path / "office") as (office, _):
        world.clock.advance(30 * DAY)
        _bin(world).erase_due()
        office.clock.advance(45 * DAY)
        _bin(office).erase_due()
        on_office = _states(office)

    assert on_office == _states(world)
    assert {state for _, state, *_ in on_office} == {FileState.ERASED.value}


def test_a_text_that_arrives_after_the_erasure_goes_at_the_next_run(
    world: RegisterWorld, tmp_path: Path
) -> None:
    kept = world.kept_answer(VisitId(uuid.UUID(int=0x80CF)), "Rain since dawn")
    world.service.answer_register_notes_line(COORDINATOR, RegisterNotesAnswer.ERASE)
    made = through_a_record_file(list(world.outbox.waiting.made))
    late = [r for r in made if r.type == "KeptAnswerForCoordinators"]
    shared = [r for r in made if r not in late]

    # The coordinators' folder reaches this computer only after the erasure, so its record
    # writes the text back over the erased row (RowHandler).
    with RegisterWorld.open(tmp_path / "office") as office:
        office.outbox.waiting.history.land(*[arrival(r, m) for m, r in enumerate(shared)])
        office.outbox.bus.catch_up()
        office.clock.advance(31 * DAY)
        _bin(office).erase_due()
        office.outbox.waiting.history.land(*[arrival(r, 100 + m) for m, r in enumerate(late)])
        office.outbox.bus.catch_up()
        refilled = {row.text for row in office.rows(KeptAnswerRow)}
        dropped = _bin(office).erase_due()
        rows = _states(office)

    assert late
    assert refilled == {"Rain since dawn"}
    assert dropped == 1
    (row,) = rows
    assert row[:4] == (str(kept), FileState.ERASED.value, to_column(_ends(world)), None)


def test_a_bin_with_nothing_in_it_reads_no_time(world: RegisterWorld) -> None:
    world.kept_answer(VisitId(uuid.UUID(int=0x80CF)), "Rain since dawn")

    erased = RecycleBin(world.own, RefusingClock(), FakeOrganisations()).erase_due()

    assert erased == 0


def test_a_bin_without_the_trusted_time_changes_no_row(world: RegisterWorld) -> None:
    world.kept_answer(VisitId(uuid.UUID(int=0x80CF)), "Rain since dawn")
    world.service.answer_register_notes_line(COORDINATOR, RegisterNotesAnswer.ERASE)
    before = _states(world)

    with pytest.raises(LookupError, match=NO_TIME):
        RecycleBin(world.own, RefusingClock(), FakeOrganisations()).erase_due()

    assert _states(world) == before


def test_a_bin_that_ran_empty_erases_the_answers_that_a_later_no_sends(
    world: RegisterWorld,
) -> None:
    kept = world.kept_answer(VisitId(uuid.UUID(int=0x80CF)), "Rain since dawn")
    recycle_bin = _bin(world)
    empty = recycle_bin.erase_due()
    world.service.answer_register_notes_line(COORDINATOR, RegisterNotesAnswer.ERASE)
    binned_at = world.clock.now()

    world.clock.advance(30 * DAY)
    erased = recycle_bin.erase_due()

    assert (empty, erased) == (0, 1)
    assert _states(world) == {
        (str(kept), FileState.ERASED.value, to_column(binned_at + 30 * DAY), None, None),
    }


def test_an_unchanged_file_erases_the_earlier_of_two_binned_answers_at_its_days(
    world: RegisterWorld,
) -> None:
    early = world.kept_answer(VisitId(uuid.UUID(int=0x80CF)), "Rain since dawn")
    world.service.answer_register_notes_line(COORDINATOR, RegisterNotesAnswer.ERASE)
    binned_at = world.clock.now()
    world.clock.advance(5 * DAY)
    late = world.kept_answer(VisitId(uuid.UUID(int=0x80D0)), "Fog at noon")
    # A second coordinator answered «no» offline, on a computer that held only the later note;
    # P2 allows a second answer until the first record arrives (UC-51 V6.1).
    body = NotesAnswerBody(
        answer=RegisterNotesAnswer.ERASE, binned_at=world.clock.now(), kept_answers=(late,)
    )
    writer = RecordWriter(world.outbox, world.clock, KEY, world.own)
    writer.append_bodies(SECOND_COORDINATOR, (NOTES_ANSWER, plain_body(body)))
    recycle_bin = _bin(world)

    world.clock.advance(DAY)
    waited = recycle_bin.erase_due()
    world.clock.advance(24 * DAY)
    erased = recycle_bin.erase_due()

    # No row changed between the two runs, so only the earlier wait can start the second scan.
    assert (waited, erased) == (0, 1)
    assert _states(world) == {
        (str(early), FileState.ERASED.value, to_column(binned_at + 30 * DAY), None, None),
        (
            str(late),
            FileState.IN_THE_RECYCLE_BIN.value,
            to_column(binned_at + 5 * DAY),
            "Fog at noon",
            None,
        ),
    }


def test_the_bin_holds_an_answer_for_the_organisations_setting_of_days(
    world: RegisterWorld,
) -> None:
    kept = world.kept_answer(VisitId(uuid.UUID(int=0x80CF)), "Rain since dawn")
    world.service.answer_register_notes_line(COORDINATOR, RegisterNotesAnswer.ERASE)
    binned_at = world.clock.now()
    recycle_bin = RecycleBin(world.own, world.clock, FakeOrganisations(bin_days=10))

    world.clock.advance(5 * DAY)
    waited = recycle_bin.erase_due()
    world.clock.advance(5 * DAY)
    erased = recycle_bin.erase_due()

    # The first run remembers the wait of 10 days, and the second ends it with no row changed.
    assert (waited, erased) == (0, 1)
    assert _states(world) == {
        (str(kept), FileState.ERASED.value, to_column(binned_at + 10 * DAY), None, None),
    }
