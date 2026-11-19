"""Tests of the rules of a camera's change, deletion and restore, and of the read ledger."""

import dataclasses
import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.field_register.domain import Camera, CameraMake, CameraRestore, CameraSpelling
from pacha.field_register.reads import ReadRecords
from pacha.field_register.rules import name_after_fixes, written_since
from pacha.shared_kernel.enumerations import CameraState
from pacha.shared_kernel.identifiers import CameraId, OrganisationId, PersonId, RecordId
from pacha.shared_kernel.records import new_record_id
from tests.support.records import uuid7

ORGANISATION = OrganisationId(uuid.UUID(int=7))
DELETED = dt.datetime(2026, 10, 6, 9, 0, tzinfo=dt.UTC)
RECORD = RecordId(uuid.UUID(int=11))
READER = PersonId(uuid.UUID(int=1))
SEEN = CameraId(uuid.UUID(int=5))
RESTORED = dt.datetime(2026, 10, 19, 9, 0, tzinfo=dt.UTC)
# The 62 random bits after the variant, all set, which is the highest that new_record_id draws.
_ALL_ONES = (1 << 62) - 1
labels = st.text(min_size=1, max_size=12)


def _camera(**changes: object) -> Camera:
    camera = Camera.create("CAM 203", ORGANISATION, serial_number="SN-1", comment="Lent")
    return dataclasses.replace(camera, record=RECORD, **changes)  # type: ignore[arg-type]  # The tests set any field.


def test_a_revision_keeps_each_detail_that_she_leaves_out() -> None:
    camera = _camera()
    make = CameraMake.create("Reconyx", ORGANISATION)

    revised = camera.revise(None, None, "Strap worn", make, None, None)

    assert (revised.identifier, revised.serial_number) == ("CAM 203", "SN-1")
    assert (revised.comment, revised.camera_make) == ("Strap worn", make.id)
    assert revised.record == RECORD


def test_a_deletion_keeps_the_state_and_the_record_it_supersedes() -> None:
    camera = _camera(state=CameraState.DEPLOYED)

    deleted = camera.mark_deleted(DELETED)

    assert (deleted.deleted_at, deleted.state, deleted.record) == (
        DELETED,
        CameraState.DEPLOYED,
        RECORD,
    )


def test_a_restore_keeps_what_its_undo_puts_back() -> None:
    camera = _camera(deleted_at=DELETED)

    restored = camera.restore(None, identifier="CAM 203-b")

    assert (restored.deleted_at, restored.identifier) == (None, "CAM 203-b")
    assert restored.last_restore == CameraRestore(
        deleted_at=DELETED, identifier="CAM 203", record=RECORD
    )


def test_a_restore_without_a_fix_keeps_the_identifier() -> None:
    restored = _camera(deleted_at=DELETED).restore(None)

    assert restored.identifier == "CAM 203"


def test_a_camera_that_is_not_deleted_cannot_be_restored() -> None:
    with pytest.raises(ValueError, match="not deleted"):
        _camera().restore(None)


def test_the_record_before_a_restore_is_the_deleted_camera() -> None:
    restored = _camera(deleted_at=DELETED).restore(None, identifier="CAM 203-b")

    before = restored.record_before_restore()

    assert (before.deleted_at, before.identifier) == (DELETED, "CAM 203")


def test_an_undo_forgets_the_restore_so_a_second_undo_finds_none() -> None:
    restored = _camera(deleted_at=DELETED).restore(None, identifier="CAM 203-b")

    undone = restored.undo_restore(DELETED, "CAM 203")

    assert (undone.deleted_at, undone.identifier, undone.last_restore) == (DELETED, "CAM 203", None)
    with pytest.raises(LookupError, match="no restore"):
        undone.record_before_restore()


def test_an_undo_without_an_identifier_keeps_the_camera_s_own() -> None:
    restored = _camera(deleted_at=DELETED).restore(None)

    assert restored.undo_restore(DELETED, None).identifier == "CAM 203"


def test_a_spelling_belongs_to_its_camera() -> None:
    camera = _camera()

    spelling = CameraSpelling.create("CAM203", camera)

    assert (spelling.text, spelling.camera) == ("CAM203", camera.id)


def test_the_current_record_is_the_one_that_last_wrote_the_camera() -> None:
    assert _camera().current_record() == RECORD
    assert Camera.create("CAM 9", ORGANISATION).current_record() is None


@given(name=labels, fixes=st.lists(st.one_of(st.none(), labels), max_size=4))
def test_the_first_fix_that_gives_a_name_wins(name: str, fixes: list[str | None]) -> None:
    given_names = [fix for fix in fixes if fix is not None]

    after = name_after_fixes(name, fixes)

    assert after == (given_names[0] if given_names else name)


def test_fixes_without_a_name_keep_the_name() -> None:
    assert name_after_fixes("CAM 203", [None, None]) == "CAM 203"
    assert name_after_fixes("CAM 203", [None, "CAM 203-b", "CAM 203-c"]) == "CAM 203-b"


def test_a_person_who_never_read_an_object_meets_no_refusal() -> None:
    reads = ReadRecords()

    assert not reads.changed_since(READER, SEEN, RECORD)


@given(seen=st.uuids(), current=st.uuids())
def test_only_a_record_other_than_the_one_she_read_refuses(
    seen: uuid.UUID, current: uuid.UUID
) -> None:
    reads = ReadRecords()
    reads.note(READER, SEEN, RecordId(seen))

    changed = reads.changed_since(READER, SEEN, RecordId(current))

    assert changed == (seen != current)


def test_her_note_refuses_nobody_else() -> None:
    reads = ReadRecords()
    reads.note(READER, SEEN, RECORD)

    assert not reads.changed_since(PersonId(uuid.UUID(int=2)), SEEN, None)


@given(step=st.timedeltas(min_value=dt.timedelta(milliseconds=-90), max_value=dt.timedelta(days=9)))
def test_a_record_counts_as_since_the_restore_from_the_restore_s_millisecond_on(
    step: dt.timedelta,
) -> None:
    restore = new_record_id(RESTORED)
    record = new_record_id(RESTORED + step)

    since = written_since(record, restore)

    assert since == (step >= dt.timedelta(0))


def _fixed_record(moment: dt.datetime, random_bits: int) -> RecordId:
    """Give a record identifier of the moment whose random bits are all zeros or all ones."""
    milliseconds = (moment - dt.datetime(1970, 1, 1, tzinfo=dt.UTC)) // dt.timedelta(milliseconds=1)
    return uuid7(milliseconds, random_bits & 0xFFF, random_bits)


def test_a_record_of_the_restore_s_millisecond_counts_as_since_it() -> None:
    restore = _fixed_record(RESTORED, _ALL_ONES)
    record = _fixed_record(RESTORED + dt.timedelta(microseconds=999), 0)
    earlier = _fixed_record(RESTORED - dt.timedelta(milliseconds=1), _ALL_ONES)

    # The record's random bits lie below the restore's, so a rule that compared whole identifiers
    # would call it older; FR3-9 counts the restore's millisecond as since the restore.
    assert record < restore
    assert written_since(record, restore)
    assert not written_since(earlier, restore)


def test_a_row_whose_shared_record_has_not_arrived_counts_as_since_the_restore() -> None:
    assert written_since(None, new_record_id(RESTORED))
