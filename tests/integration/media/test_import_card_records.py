"""The records of an import, through the kernel's real outbox, rebuild the rows that it made.

A card's import appends its records to the real outbox, whose file keeps each as the line that a
record file will carry. Reading those lines back and applying them to a fresh file of Media must
give the same rows as the live file (QA-4, D-1056, S2 of D-1061), and a record that arrives twice
leaves the rows as they are (C52 of D-1079).
"""

import datetime as dt
from pathlib import Path

import pytest

from pacha.media.records import RowHandler
from pacha.media.subscriber import MediaSubscriber
from pacha.media.tables import open_own_file
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.records import Record, Verdict, decode_record, encode_record
from tests.support.media_world import FIRST_PHOTO, SHARED_FOLDER, MediaWorld, burst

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
            live = str(database_digest(connection))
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
