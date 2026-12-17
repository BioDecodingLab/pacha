"""Media's reaction to a CardUpload record: which media the cloud store must hold (UC-10 E20.1).

Synchronisation's record says that every medium its computer imported of a card lies in the
store. Each computer derives the covered media from the records in arrival order, so a computer
that arrives late, or that rebuilds its file, covers the same media (D-1091, C52 of D-1079).
Every card and photo here is invented.
"""

import uuid
from pathlib import Path
from typing import Final

from pacha.media.covered_media import CardUploadHandler, CoveredMedia
from pacha.media.tables import CoveredMediumRow, RowRecordRow
from pacha.shared_kernel.identifiers import ComputerKeyId, MediaId
from pacha.shared_kernel.records import Record, Verdict, make_record
from tests.support.bus import arrival
from tests.support.media_exchange import TwoComputers
from tests.support.media_world import MediaWorld, burst, jpeg, local
from tests.support.store_check import card_upload, record_card_uploads

CARD: Final = "/cards/CAM07_R2"
OTHER_CARD: Final = "/cards/CAM08_R1"
CARD_ID: Final = uuid.UUID(int=9300)
FIRST: Final = local(2025, 11, 2, 6, 0)
ANOTHER_COMPUTER: Final = ComputerKeyId("a" * 64)


def _covered(world: MediaWorld) -> dict[str, str]:
    """Read each covered medium with the CardUpload record that covers it."""
    with world.own.bound():
        return {row.id: row.upload for row in CoveredMediumRow.select()}


def _media(world: MediaWorld) -> set[str]:
    return {row.id for row in world.card_media()}


def _land(world: MediaWorld, record: Record, verdict: Verdict = Verdict.COUNTS) -> None:
    """Make a record arrive, one minute after the last arrival, and let the subscriber catch up."""
    history = world.outbox.waiting.history
    history.land(arrival(record, len(history.arrivals) + 1, verdict))
    world.outbox.bus.catch_up()


def test_a_card_upload_covers_every_medium_that_its_computer_imported_of_the_card(
    tmp_path: Path,
) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        world.source.add_card(CARD, burst(FIRST, [4, 4]))
        world.import_card(CARD)

        # pylint: disable-next=unbalanced-tuple-unpacking  # Pylint cannot see how many records.
        [upload] = record_card_uploads(world)

        assert _covered(world) == dict.fromkeys(_media(world), str(upload.identifier))
        stranger = MediaId(uuid.UUID(int=9400))
        asked = {MediaId(uuid.UUID(medium)) for medium in _media(world)} | {stranger}
        assert CoveredMedia(world.own).recorded(asked) == asked - {stranger}


def test_a_medium_that_its_computer_imports_later_waits_for_its_own_card_upload(
    tmp_path: Path,
) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        photos = burst(FIRST, [4, 4])
        world.source.add_card(CARD, photos)
        world.import_card(CARD)
        first_media = _media(world)
        card = world.cards()[0].id
        sent = card_upload(world, card)
        world.outbox.append(sent)
        # The coordinator imports the card again with one more photo before the record arrives,
        # so the computer holds the new medium already, and the record must not cover it. The
        # clock moves first, since record identifiers order two records by their millisecond.
        world.shell.later()
        photos["DCIM/100MEDIA/IMG_0099.JPG"] = jpeg(local(2025, 11, 2, 7, 0))
        world.source.add_card(CARD, photos)
        world.import_card(CARD)
        later = _media(world) - first_media
        assert len(later) == 1

        _land(world, sent)

        assert _covered(world) == dict.fromkeys(first_media, str(sent.identifier))
        again = card_upload(world, card)
        world.outbox.append(again)
        _land(world, again)
        assert _covered(world) == {
            **dict.fromkeys(first_media, str(sent.identifier)),
            **dict.fromkeys(later, str(again.identifier)),
        }


def test_a_card_upload_covers_no_medium_of_another_card_that_its_computer_imported(
    tmp_path: Path,
) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        world.source.add_card(CARD, burst(FIRST, [4, 4]))
        world.import_card(CARD)
        mine = _media(world)
        world.source.add_card(OTHER_CARD, burst(local(2025, 11, 3, 6, 0), [4, 4]))
        world.import_card(OTHER_CARD)
        theirs = _media(world) - mine
        assert len(theirs) == 3
        first = next(card for card in world.cards() if card.label == "CAM07_R2")

        sent = card_upload(world, first.id)
        world.outbox.append(sent)
        _land(world, sent)

        assert _covered(world) == dict.fromkeys(mine, str(sent.identifier))


def test_a_recording_that_a_discarded_card_withdrew_covers_nothing(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        world.source.add_card(CARD, burst(FIRST, [4, 4]))
        world.import_card(CARD)
        [withdrawn, *kept] = sorted(_media(world))
        with world.own.transaction():
            RowRecordRow.update(discarded=True).where(RowRecordRow.row == withdrawn).execute()
        sent = card_upload(world, world.cards()[0].id)
        world.outbox.append(sent)

        _land(world, sent)

        assert _covered(world) == dict.fromkeys(kept, str(sent.identifier))


def test_the_media_that_a_card_upload_covers_are_found_whatever_their_number(
    tmp_path: Path,
) -> None:
    # SQLite caps the variables of one statement, so the adapter asks in chunks of 500.
    covered = [MediaId(uuid.UUID(int=10_000 + number)) for number in range(1_200)]
    strangers = [MediaId(uuid.UUID(int=20_000 + number)) for number in range(300)]
    with MediaWorld.open(tmp_path / "pacha") as world:
        with world.own.transaction():
            rows = [{"id": str(m), "card": str(CARD_ID), "upload": str(CARD_ID)} for m in covered]
            # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
            CoveredMediumRow.insert_many(rows).execute()

        found = CoveredMedia(world.own).recorded({*covered, *strangers})

        assert found == frozenset(covered)


def test_two_computers_that_each_imported_part_of_a_card_cover_their_own_media(
    tmp_path: Path,
) -> None:
    with TwoComputers.open(tmp_path) as computers:
        office, laptop = computers.office, computers.laptop
        office.source.add_card(CARD, burst(FIRST, [4, 4]))
        laptop.source.add_card(CARD, burst(local(2025, 11, 3, 6, 0), [4, 4]))
        office.import_card(CARD)
        laptop.import_card(CARD)
        mine, hers = _media(office), _media(laptop)
        assert mine.isdisjoint(hers)
        card = office.cards()[0].id
        office_upload, laptop_upload = (card_upload(world, card) for world in (office, laptop))
        office.outbox.append(office_upload)
        laptop.outbox.append(laptop_upload)

        computers.synchronise(office)
        computers.synchronise(laptop)

        expected = {
            **dict.fromkeys(mine, str(office_upload.identifier)),
            **dict.fromkeys(hers, str(laptop_upload.identifier)),
        }
        assert _covered(office) == expected
        assert _covered(laptop) == expected


def test_a_card_upload_handled_twice_covers_the_same_media(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        world.source.add_card(CARD, burst(FIRST, [4, 4]))
        world.import_card(CARD)
        # pylint: disable-next=unbalanced-tuple-unpacking  # Pylint cannot see how many records.
        [upload] = record_card_uploads(world)
        counted = world.outbox.waiting.history.arrivals
        [arrived] = [
            item for item in counted.values() if item.record.identifier == upload.identifier
        ]
        first = _covered(world)

        with world.own.transaction():
            CardUploadHandler(world.own).handle(arrived.record, arrived.key)

        assert _covered(world) == first


def test_a_card_upload_that_waits_for_its_stamp_covers_nothing(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        world.source.add_card(CARD, burst(FIRST, [4, 4]))
        world.import_card(CARD)
        waiting = card_upload(world, world.cards()[0].id)

        world.outbox.append(waiting)

        assert _covered(world) == {}
        _land(world, waiting)
        assert set(_covered(world)) == _media(world)


def test_a_card_upload_that_the_arrival_check_refuses_covers_nothing(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        world.source.add_card(CARD, burst(FIRST, [4, 4]))
        world.import_card(CARD)
        refused = card_upload(world, world.cards()[0].id)
        world.outbox.append(refused)

        _land(world, refused, Verdict.NOT_COUNTED)

        assert _covered(world) == {}


def test_a_card_upload_of_a_computer_that_imported_none_of_the_media_covers_none(
    tmp_path: Path,
) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        world.source.add_card(CARD, burst(FIRST, [4, 4]))
        world.import_card(CARD)
        strange = card_upload(world, world.cards()[0].id, ANOTHER_COMPUTER)
        world.outbox.append(strange)

        _land(world, strange)

        assert _covered(world) == {}


def test_a_card_upload_covers_no_medium_that_its_computer_only_moved(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        world.source.add_card(CARD, burst(FIRST, [4, 4]))
        world.import_card(CARD)
        [recording, *_] = [item for item in world.outbox.appended if item.type == "CardMedium"]
        # Another computer's coordinator moves a medium that this computer imported, which is a
        # record of the same type that supersedes the recording and keeps no row (MC9).
        world.shell.later()
        moved = make_record(
            world.shell.clock,
            record_type="CardMedium",
            version=1,
            author=world.coordinator,
            key=ANOTHER_COMPUTER,
            body=dict(recording.body),
            superseded_record=recording.identifier,
        )
        world.outbox.append(moved)
        sent = card_upload(world, world.cards()[0].id, ANOTHER_COMPUTER)
        world.outbox.append(sent)

        _land(world, sent)

        assert _covered(world) == {}


def test_a_card_upload_whose_body_names_no_card_covers_nothing_and_stops_nothing(
    tmp_path: Path,
) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        world.source.add_card(CARD, burst(FIRST, [4, 4]))
        world.import_card(CARD)
        world.shell.later()
        malformed = make_record(
            world.shell.clock,
            record_type="CardUpload",
            version=1,
            author=world.coordinator,
            key=world.ports.key,
            body={"card": "not a card"},
        )
        world.outbox.append(malformed)

        _land(world, malformed)

        assert _covered(world) == {}


def test_a_replay_of_the_records_gives_each_medium_the_first_card_upload_in_arrival_order(
    tmp_path: Path,
) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        world.source.add_card(CARD, burst(FIRST, [4, 4]))
        world.import_card(CARD)
        history = world.outbox.waiting.history
        recordings = len(world.outbox.appended)
        history.land(
            *(arrival(record, number) for number, record in enumerate(world.outbox.appended, 1))
        )
        world.outbox.bus.catch_up()
        card = world.cards()[0].id
        # The computer signed `earlier` before `sent`, but the file that carries `sent` reaches
        # this computer first, so `sent` covers every medium.
        earlier, sent = card_upload(world, card), card_upload(world, card)
        world.outbox.append(earlier)
        world.outbox.append(sent)
        _land(world, sent)
        assert _covered(world) == dict.fromkeys(_media(world), str(sent.identifier))

        # The file of `earlier` arrives next, stamped at the minute of the last recording, before
        # the stamp of `sent`. Its key falls before the checkpoint, so the subscriber clears what
        # its handlers derived and replays every arrived record in arrival order, and `earlier`
        # covers each medium first (D-694, C52 of D-1079).
        history.land(arrival(earlier, recordings))
        world.outbox.bus.catch_up()

        assert _covered(world) == dict.fromkeys(_media(world), str(earlier.identifier))
