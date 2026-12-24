"""The records of an import, through the kernel's real outbox, rebuild the rows that it made.

A card's import appends its records to the real outbox, whose file keeps each as the line that a
record file will carry. Reading those lines back and applying them to a fresh file of Media must
give the same rows as the live file (QA-4, D-1056, S2 of D-1061), and a record that arrives twice
leaves the rows as they are (C52 of D-1079).
"""

import datetime as dt
from pathlib import Path

import pytest
from pydantic import JsonValue

from pacha.media.records import DISCARDED_CARD, CardDiscarded, RowHandler
from pacha.media.subscriber import MediaSubscriber
from pacha.media.tables import CardMediumRow, MediaRow, RowRecordRow, SequenceRow, open_own_file
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import (
    Record,
    Verdict,
    decode_record,
    encode_record,
    make_record,
)
from tests.support.derived_state import rows_digest
from tests.support.media_world import FIRST_PHOTO, KEY, SHARED_FOLDER, MediaWorld, burst

CARD = "/cards/CAM03_R4"


def _lines(world: MediaWorld) -> list[Record]:
    """Read the waiting records back from their lines in the real outbox."""
    outbox = world.outbox.outbox  # type: ignore[union-attr]  # The test opens the real outbox.
    return [decode_record(encode_record(record)) for record in outbox.records_for(SHARED_FOLDER)]


def _rebuilt(folder: Path, records: list[Record], times: int = 1) -> str:
    """Apply records to a fresh file of Media, the given number of times, and digest it."""
    folder.mkdir()
    with open_own_file(folder) as fresh:
        # The live file keeps the declaration of its subscriber's reactions, which the
        # subscriber writes when it starts, so the fresh file starts one too (C13 of D-1066).
        MediaSubscriber(fresh)
        handler = RowHandler(fresh)
        for _ in range(times):
            for record in records:
                with fresh.transaction():
                    handler.handle(record, None)
        with fresh.transaction() as connection:
            return str(database_digest(connection))


def test_the_records_of_an_import_rebuild_the_rows_it_made(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path / "live", real_outbox=True) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 60, 10]))
        world.import_card(CARD)
        with world.own.transaction() as connection:
            live = str(rows_digest(connection))
        records = _lines(world)

    # The card first and each medium as it is copied. After the last file come the two
    # sequences, then the second and the fourth medium again, as they join the sequence that
    # the medium before them opened (UC-14 E16.1).
    assert [record.type for record in records] == [
        "Card",
        "CardMedium",
        "CardMedium",
        "CardMedium",
        "CardMedium",
        "Sequence",
        "Sequence",
        "CardMedium",
        "CardMedium",
    ]
    assert _rebuilt(tmp_path / "rebuilt", records) == live


def test_a_record_handled_twice_leaves_the_rows_as_they_are(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path / "live", real_outbox=True) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 60]))
        world.import_card(CARD)
        records = _lines(world)

    assert _rebuilt(tmp_path / "once", records) == _rebuilt(tmp_path / "twice", records, times=2)


def test_a_record_that_the_arrival_check_refused_changes_no_row(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path / "live", real_outbox=True) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, []))
        world.import_card(CARD)
        refused = [
            record.model_copy(update={"verdict": Verdict.NOT_COUNTED, "reason": "revoked key"})
            for record in _lines(world)
        ]

    empty = _rebuilt(tmp_path / "empty", [])
    assert _rebuilt(tmp_path / "refused", refused) == empty


def test_a_record_with_another_version_or_body_is_refused(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path / "live", real_outbox=True) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, []))
        world.import_card(CARD)
        [card, *_] = _lines(world)

    (tmp_path / "fresh").mkdir()
    with open_own_file(tmp_path / "fresh") as fresh:
        handler = RowHandler(fresh)
        with pytest.raises(ValueError, match="reads version 1"), fresh.transaction():
            handler.handle(card.model_copy(update={"version": 2}), None)
        body = {**card.body, "unknown": 1}
        with pytest.raises(ValueError, match="other keys"), fresh.transaction():
            handler.handle(card.model_copy(update={"body": body}), None)
        wrong = {**card.body, "label": 5}
        with pytest.raises(ValueError, match="wrong value for label"), fresh.transaction():
            handler.handle(card.model_copy(update={"body": wrong}), None)


def test_an_act_on_the_first_medium_of_a_sequence_keeps_no_row_once_the_card_is_discarded(
    tmp_path: Path,
) -> None:
    # Arrange: one photo opens its own sequence. An act writes the medium again in that
    # sequence and names the import's record as the one it supersedes (D-580).
    with MediaWorld.open(tmp_path / "live", real_outbox=True) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, []))
        world.import_card(CARD)
        made = _lines(world)
        [recording] = [record for record in made if record.type == "CardMedium"]
        world.shell.later()
        act = _record(world, "CardMedium", recording.body, superseded=recording.identifier)
        discarded: dict[str, JsonValue] = {
            "card": recording.body["card"],
            "records": [str(recording.identifier)],
        }
        discard = _record(world, DISCARDED_CARD, discarded)
    (tmp_path / "fresh").mkdir()
    with open_own_file(tmp_path / "fresh") as fresh:
        MediaSubscriber(fresh)
        rows, discards = RowHandler(fresh), CardDiscarded(fresh)
        for record in made:
            with fresh.transaction():
                rows.handle(record, None)
        # Act: the act's record arrives, then the discarded card, then the act's record again.
        with fresh.transaction(), fresh.bound():
            rows.handle(act, None)
            kept = RowRecordRow.get(RowRecordRow.record == str(act.identifier))
        with fresh.transaction():
            discards.handle(discard, None)
        with fresh.transaction() as connection:
            withdrawn = database_digest(connection)
            rows.handle(act, None)
        # Assert: the act's record only placed the medium, so no record keeps its row (MC9).
        assert (kept.keeps_row, kept.sequence) == (False, recording.body["sequence"])
        with fresh.transaction() as connection:
            assert database_digest(connection) == withdrawn
        with fresh.bound():
            # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
            assert not CardMediumRow.select().exists()
            # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
            assert not MediaRow.select().exists()


def _record(
    world: MediaWorld,
    record_type: str,
    body: dict[str, JsonValue],
    superseded: RecordId | None = None,
) -> Record:
    """Make a record on the world's trusted clock, as another computer's outbox would."""
    return make_record(
        world.shell.clock,
        record_type=record_type,
        version=1,
        author=world.coordinator,
        key=KEY,
        body=body,
        superseded_record=superseded,
    )


def test_a_placement_that_arrives_after_a_later_recording_still_places_the_medium(
    tmp_path: Path,
) -> None:
    # Arrange: two photos a minute apart open two sequences. An act then places the first photo
    # in the second photo's sequence, and another computer records the first photo after the
    # act, so that recording is the medium's latest record (UC-14 E16).
    with MediaWorld.open(tmp_path / "live", real_outbox=True) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, [60]))
        world.import_card(CARD)
        made = _lines(world)
        first, second = [record for record in made if record.type == "CardMedium"]
        world.shell.later()
        body = {**first.body, "sequence": second.body["sequence"]}
        placed = _record(world, "CardMedium", body, superseded=first.identifier)
        world.shell.later()
        late = _record(world, "CardMedium", first.body)
    # Act: one fresh file receives the placement before the late recording, another after it.
    in_order = _rebuilt(tmp_path / "in_order", [*made, placed, late])
    late_first = _rebuilt(tmp_path / "late_first", [*made, late, placed])
    # Assert: the late recording keeps its columns, and the photo follows the latest placement
    # into the second sequence, whose capture time it lowers (MI19, MC10, D-235).
    assert late_first == in_order
    with open_own_file(tmp_path / "late_first") as fresh, fresh.bound():
        medium = CardMediumRow.get_by_id(first.body["id"])
        sequence = SequenceRow.get_by_id(second.body["sequence"])
    assert medium.sequence == second.body["sequence"]
    assert sequence.captured_at == first.body["timestamp"]


def test_a_cancelled_import_leaves_nothing_in_the_real_outbox(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path / "live", real_outbox=True) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10] * 9))
        world.cancel_import_at(4)
        world.import_card(CARD)

        assert _lines(world) == []
        assert not world.card_media()


def test_the_time_of_a_record_is_the_trusted_time(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path / "live", real_outbox=True) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, []))
        world.import_card(CARD)
        records = _lines(world)

    assert {record.time for record in records} == {world.shell.clock.current}
    assert all(record.time.tzinfo is not None for record in records)
    assert records[0].time > dt.datetime(2000, 1, 1, tzinfo=dt.UTC)
