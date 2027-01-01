"""Integration tests of a move, a regrouping and a clock correction over Media's real file.

Each test imports invented cards through the real service, subscriber and SQLite file, with the
kernel's real outbox in its own file. The rows follow from the records alone, so handing the same
records to a fresh file gives the same rows (D-1056, S2 of D-1061), and the holds that Annotation's
records put on sequences stop a regrouping (D-681).
"""

import datetime as dt
import logging
import typing
import uuid
from pathlib import Path

import pytest

from pacha.annotation.subscriber import HANDLERS as ANNOTATION_HANDLERS
from pacha.media import records
from pacha.media.domain import Card
from pacha.media.errors import SequencesBlockRegroup
from pacha.media.reactions import SequenceHoldHandler
from pacha.media.records import RemovalHandler
from pacha.media.subscriber import HANDLERS
from pacha.media.tables import CardMediumRow, HeldSequenceRow, RowRecordRow
from pacha.shared_kernel.dtos import ControlPhotoTime
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import DeploymentId, MediaId, RecordId, SequenceId, VisitId
from pacha.shared_kernel.records import Verdict, make_record
from tests.contract_bindings.media.correct_clock import CONTROL, retrieval
from tests.support.bound_values import most_bound_values
from tests.support.media_world import (
    FIRST_PHOTO,
    KEY,
    RETRIEVAL,
    UTC_MINUS_5,
    MediaWorld,
    burst,
    deployment_view,
)

if typing.TYPE_CHECKING:
    from collections.abc import Callable

    from pacha.shared_kernel.records import Record

CARD = "/cards/CAM03_R4"
TARGET = DeploymentId(uuid.UUID(int=32))
HOUR = dt.timedelta(hours=1)
UTC_MINUS_3 = dt.timedelta(hours=-3)


def _import(world: MediaWorld, gaps: tuple[int, ...] = (10, 50, 10, 10)) -> None:
    """Import the card, then move the trusted time one minute on.

    The coordinator acts after the import, so each act's record of a medium places it later than
    the import's grouping did, and the medium's row follows the latest placement (MI19).
    """
    world.source.add_card(CARD, burst(FIRST_PHOTO, list(gaps)))
    world.import_card(CARD)
    world.shell.later()


def _correct(world: MediaWorld, error: dt.timedelta, control: ControlPhotoTime) -> None:
    """Give the retrieval the clock's error on arrival, then correct the clock with one photo.

    Args:
        world: The world.
        error: The camera's time minus the real time when the team arrived.
        control: The control photo with the real time that she typed, without a zone.
    """
    world.reads.visits = {RETRIEVAL: retrieval(error)}
    world.shell.later()
    world.service.correct_clock(world.coordinator, Card.id_of("CAM03_R4"), [control])


def _shown(error: dt.timedelta, photo: str = CONTROL) -> ControlPhotoTime:
    """Name a control photo of the first burst by its path, with the real time it shows."""
    number = int(photo[-8:-4]) - 1
    taken = FIRST_PHOTO + dt.timedelta(seconds=10 * number)
    return ControlPhotoTime(control_photo=photo, real_time=taken - error)


def _gap(row: CardMediumRow) -> dt.timedelta:
    """Give the camera's time minus the corrected time of a medium's row."""
    camera = dt.datetime.fromisoformat(row.camera_timestamp)
    return camera - dt.datetime.fromisoformat(row.timestamp)


def _row(world: MediaWorld, name: str) -> CardMediumRow:
    return {m.file_name: m for m in world.card_media()}[name]


def _three_acts(world: MediaWorld) -> None:
    """Regroup the card by the minute, correct a clock an hour fast, then move two media."""
    card = Card.id_of("CAM03_R4")
    world.service.regroup_sequences(world.coordinator, card, dt.timedelta(seconds=60))
    world.reads.visits = {RETRIEVAL: retrieval(dt.timedelta(hours=1))}
    shown = FIRST_PHOTO - dt.timedelta(hours=1)
    control = ControlPhotoTime(control_photo="DCIM/100MEDIA/IMG_0001.JPG", real_time=shown)
    world.shell.later()
    world.service.correct_clock(world.coordinator, card, [control])
    moved = {MediaId(uuid.UUID(m.id)) for m in world.card_media()[:2]}
    world.shell.later()
    world.service.move_media(world.coordinator, moved, TARGET)


def _rows_of(world: MediaWorld) -> list[list[dict[str, object]]]:
    """Read every row of the cards, the media and the sequences, without the records behind them."""
    tables = (world.cards(), world.card_media(), world.media(), world.sequences())
    return [sorted((dict(row.__data__) for row in rows), key=str) for rows in tables]


def test_the_rows_of_three_acts_rebuild_from_their_records(tmp_path: Path) -> None:
    """A fresh file that receives the same records holds the same rows as the live one."""
    with MediaWorld.open(tmp_path / "live", real_outbox=True) as world:
        _import(world)
        _three_acts(world)
        made = list(world.outbox.waiting.made)
        with world.own.transaction() as connection:
            live = database_digest(connection)

        with MediaWorld.open(tmp_path / "rebuilt") as rebuilt:
            rebuilt.outbox.bus.hand_on_waiting(made)
            with rebuilt.own.transaction() as connection:
                assert database_digest(connection) == live

    assert {r.type for r in made} >= {"Card", "CardMedium", "Sequence", "SequenceRemoval"}


def test_the_acts_records_that_arrive_before_the_imports_give_the_same_rows(
    tmp_path: Path,
) -> None:
    """The acts' records reach a fresh file before the import's, as another computer may get them.

    Each act's record of a medium waits with its body until the import's recording gives the
    medium's row. The import's records of the card and of the removed sequences then change
    nothing, so the fresh file ends with the live rows (MC10, D-694).
    """
    with MediaWorld.open(tmp_path / "live", real_outbox=True) as world:
        _import(world)
        imported = len(world.outbox.waiting.made)
        _three_acts(world)
        made = list(world.outbox.waiting.made)
        live = _rows_of(world)

        with MediaWorld.open(tmp_path / "rebuilt") as rebuilt:
            rebuilt.outbox.bus.hand_on_waiting(made[imported:] + made[:imported])

            assert _rows_of(rebuilt) == live


def test_a_record_of_a_sequence_made_after_its_removal_keeps_the_row(tmp_path: Path) -> None:
    """A removal that arrives after a later record of its sequence leaves the row (MC10, D-694)."""
    with MediaWorld.open(tmp_path) as world:
        _import(world)
        [sequence, *_] = world.sequences()
        removal = _made(world, "SequenceRemoval", {"id": sequence.id})
        world.shell.later()
        again = _made(world, "Sequence", records.sequence_body(sequence, {}))

        with world.own.transaction(), world.own.bound():
            records.RowHandler(world.own).handle(again, None)
            RemovalHandler(world.own).handle(removal, None)

        assert sequence.id in {row.id for row in world.sequences()}


def test_a_discarded_record_of_a_sequence_leaves_its_removal_in_force(tmp_path: Path) -> None:
    """A later record that a discarded card withdrew no longer counts against a removal."""
    with MediaWorld.open(tmp_path) as world:
        _import(world)
        [sequence, *_] = world.sequences()
        removal = _made(world, "SequenceRemoval", {"id": sequence.id})
        world.shell.later()
        late = _made(world, "Sequence", records.sequence_body(sequence, {}))
        withdrawn: records.Body = {
            "card": str(Card.id_of("CAM03_R4")),
            "records": [str(late.identifier)],
        }
        discarded = _made(world, records.DISCARDED_CARD, withdrawn)

        with world.own.transaction(), world.own.bound():
            records.RowHandler(world.own).handle(late, None)
            records.CardDiscarded(world.own).handle(discarded, None)
            RemovalHandler(world.own).handle(removal, None)

        assert sequence.id not in {row.id for row in world.sequences()}


def _made(world: MediaWorld, record_type: str, body: "records.Body") -> "Record":
    """Make a record on the world's trusted clock, as another computer's outbox would."""
    return make_record(
        world.shell.clock,
        key=KEY,
        author=world.coordinator,
        record_type=record_type,
        version=1,
        body=body,
    )


def _latest(made: "list[Record]", medium: object) -> RecordId:
    """Give the greatest identifier among the records of one medium."""
    return max(r.identifier for r in made if r.type == "CardMedium" and r.body["id"] == medium)


def test_each_act_supersedes_the_latest_record_of_every_medium_it_writes(tmp_path: Path) -> None:
    """A regrouping, a correction and a move each name the medium's latest record (MC9, D-580)."""
    with MediaWorld.open(tmp_path) as world:
        _import(world)
        card = Card.id_of("CAM03_R4")

        def moved() -> set[MediaId]:
            return {MediaId(uuid.UUID(m.id)) for m in world.card_media()[:2]}

        acts: list[Callable[[], None]] = [
            lambda: world.service.regroup_sequences(world.coordinator, card, HOUR),
            lambda: _correct(world, HOUR, _shown(HOUR)),
            lambda: world.service.move_media(world.coordinator, moved(), TARGET),
        ]
        for act in acts:
            before = list(world.outbox.appended)
            world.shell.later()

            act()

            written = [r for r in world.outbox.appended[len(before) :] if r.type == "CardMedium"]
            assert written
            assert all(r.superseded_record == _latest(before, r.body["id"]) for r in written)


def test_the_latest_record_of_a_medium_leaves_out_the_discarded_ones(tmp_path: Path) -> None:
    """A record that a discarded card names no longer counts, so no act supersedes it."""
    with MediaWorld.open(tmp_path) as world:
        _import(world, (10,))
        first, second = (MediaId(uuid.UUID(m.id)) for m in world.card_media())
        recorded = _latest(world.outbox.appended, str(first))
        with world.own.transaction():
            # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
            RowRecordRow.insert(
                record=str(uuid.UUID(int=(1 << 128) - 1)),
                record_type="CardMedium",
                row=str(first),
                discarded=True,
                keeps_row=False,
            ).execute()
            # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
            RowRecordRow.update(discarded=True).where(RowRecordRow.row == str(second)).execute()

        with world.own.bound():
            latest = records.latest_medium_records([first, second])

        assert latest == {first: recorded}


def test_a_loaded_medium_writes_the_body_it_was_read_from(tmp_path: Path) -> None:
    """The loader reads each column back in the form that body_of writes (D-1050)."""
    with MediaWorld.open(tmp_path) as world:
        _import(world)
        bodies = {
            str(r.body["id"]): r.body for r in world.outbox.waiting.made if r.type == "CardMedium"
        }
        with world.own.bound():
            media = records.card_media(Card.id_of("CAM03_R4"))

        assert len(media) == len(bodies) == 5
        assert all(records.body_of(m) == bodies[str(m.id)] for m in media)


def test_an_answer_from_another_computer_stops_the_regrouping(tmp_path: Path) -> None:
    """A held sequence refuses the regrouping and the file stays as it was (UC-14 E12)."""
    with MediaWorld.open(tmp_path) as world:
        _import(world)
        world.hold("Answer", SequenceId(uuid.UUID(world.sequences()[0].id)))
        before = world.snapshot()

        with pytest.raises(SequencesBlockRegroup):
            world.service.regroup_sequences(
                world.coordinator, Card.id_of("CAM03_R4"), dt.timedelta(seconds=60)
            )

        assert world.snapshot() == before


def test_a_batch_holds_its_sequence_through_a_move(tmp_path: Path) -> None:
    """A move takes a batch's sequence whole, with the same identifier (UC-14 V12.1, D-681)."""
    with MediaWorld.open(tmp_path) as world:
        _import(world)
        media = world.card_media()
        held = media[0].sequence
        world.hold("BatchMembership", SequenceId(uuid.UUID(held)), batch=str(uuid.uuid4()))

        world.service.move_media(world.coordinator, {MediaId(uuid.UUID(media[0].id))}, TARGET)

        after = {m.file_name: m for m in world.card_media()}
        same = [m for m in after.values() if m.sequence == held]
        assert {m.file_name for m in same} == {"IMG_0001.JPG", "IMG_0002.JPG"}
        assert all(m.deployment == str(TARGET) for m in same)


def test_a_hold_is_noted_once_and_forgotten_when_its_record_does_not_count(
    tmp_path: Path,
) -> None:
    """A second handing writes nothing; a refused record leaves no hold (C52 of D-1079)."""
    with MediaWorld.open(tmp_path) as world:
        sequence = SequenceId(uuid.uuid4())
        record = world.hold("HeldField", sequence, review_batch=str(uuid.uuid4()))
        world.outbox.bus.hand_on_waiting([record])
        handler = SequenceHoldHandler(world.own)

        with world.own.bound():
            assert records.sequences_annotation_holds([sequence]) == {sequence}
        refused = record.model_copy(update={"verdict": Verdict.NOT_COUNTED})
        with world.own.transaction(), world.own.bound():
            handler.handle(refused, None)
            assert records.sequences_annotation_holds([sequence]) == set()


def test_a_body_without_a_sequence_holds_nothing(tmp_path: Path) -> None:
    """An answer whose body names no sequence gives no row and stops no later record."""
    with MediaWorld.open(tmp_path) as world:
        broken = make_record(
            world.shell.clock,
            record_type="Answer",
            version=1,
            author=world.coordinator,
            key=KEY,
            body={"sequence": "none"},
        )
        world.outbox.bus.hand_on_waiting([broken])
        later = world.hold("Answer", SequenceId(uuid.uuid4()))

        with world.own.bound():
            assert [row.id for row in HeldSequenceRow.select()] == [str(later.identifier)]


def test_annotation_keeps_its_batches_when_media_move() -> None:
    """Annotation reacts to Media's records only for damaged files and withdrawals.

    Media never regroups a held sequence, so the batch's sequences keep their identifiers, and
    Annotation reads the regrouped sequences through the views (the BC1 row of move_media). The
    records of a move reach Annotation's reactions of repair and withdrawal. These keep one row
    per counted CardMedium record, and a row of sequence_repair or sequence_withdrawal only for a
    sequence that entered repair or was withdrawn (D-301, D-537).
    """
    media_types = {"Card", "CardMedium", "Sequence", "SequenceRemoval"}

    assert media_types <= set(HANDLERS)
    assert media_types & set(ANNOTATION_HANDLERS) == {"CardMedium", "Sequence"}


def test_a_card_loads_in_one_query_whatever_its_size(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A card's media load with one bound value, so a season's card loads too (QA-6)."""
    with MediaWorld.open(tmp_path) as world:
        _import(world)

        with world.own.bound(), caplog.at_level(logging.DEBUG, logger="peewee"):
            media = records.card_media(Card.id_of("CAM03_R4"))

        assert len(media) == 5
        # SQLCipher binds up to 250,000 values in one statement, and a card can hold 390,000 files
        # (QA-6). At most 2 values for a card of five photos show that none stands for a photo.
        assert 1 <= most_bound_values(caplog) <= 2


def test_a_card_moved_without_its_visit_reads_typed_times_in_its_deployment(
    tmp_path: Path,
) -> None:
    """A typed time takes the UTC offset of the card's deployment after a whole move (MC4).

    The new deployment lies in UTC-3, two hours ahead of the import's UTC-5, and the coordinator
    types the control photo's real time as a clock there shows it. Read in UTC-3, the error is the
    one hour that the arrival shows, so every photo moves back one hour; read in UTC-5, it would
    be minus one hour. The move finds no visit that took the card out in the new deployment.
    """
    with MediaWorld.open(tmp_path) as world:
        world.reads.deployments = {
            TARGET: deployment_view().model_copy(update={"utc_offset": UTC_MINUS_3})
        }
        _import(world)
        every = {MediaId(uuid.UUID(m.id)) for m in world.card_media()}
        world.service.move_media(world.coordinator, every, TARGET)
        # A clock in UTC-3 shows two hours more than one in UTC-5 at the same instant.
        typed = _shown(HOUR - (UTC_MINUS_3 - UTC_MINUS_5))

        _correct(world, HOUR, typed)

        assert [card.taken_out_at for card in world.cards()] == [None]
        assert all(_gap(m) == HOUR and m.time_confirmed for m in world.card_media())


def test_a_control_photo_named_by_its_medium_corrects_and_marks_it(tmp_path: Path) -> None:
    """A control photo named by its medium's identifier reads as one named by its path (P3)."""
    with MediaWorld.open(tmp_path) as world:
        _import(world)
        first = MediaId(uuid.UUID(_row(world, "IMG_0001.JPG").id))
        control = _shown(HOUR).model_copy(update={"control_photo": first})

        _correct(world, HOUR, control)

        assert all(_gap(m) == HOUR and m.time_confirmed for m in world.card_media())
        assert _row(world, "IMG_0001.JPG").marked_camera_setup


def test_a_held_sequence_keeps_its_lost_times_through_a_correction(tmp_path: Path) -> None:
    """An answered sequence keeps its media together though their times are lost (UC-14 V14.3).

    The control photo shows no error and the arrival shows the clock two hours behind, so every
    photo after the control photo loses its time. The answered sequence of the last two photos
    keeps both; the two unheld photos of the first sequence leave it, one sequence each.
    """
    with MediaWorld.open(tmp_path) as world:
        _import(world, (10, 10, 40, 10))
        held = _row(world, "IMG_0004.JPG").sequence
        first = _row(world, "IMG_0001.JPG").sequence
        world.hold("Answer", SequenceId(uuid.UUID(held)))

        _correct(world, -2 * HOUR, _shown(dt.timedelta(0)))

        after = {m.file_name: m for m in world.card_media()}
        lost = [after[f"IMG_000{n}.JPG"] for n in (2, 3, 4, 5)]
        assert all(m.time_unrecoverable for m in lost)
        assert after["IMG_0004.JPG"].sequence == after["IMG_0005.JPG"].sequence == held
        assert after["IMG_0001.JPG"].sequence == first
        assert (
            len({first, held, after["IMG_0002.JPG"].sequence, after["IMG_0003.JPG"].sequence}) == 4
        )


def test_a_correction_leaves_a_time_already_lost_as_it_is(tmp_path: Path) -> None:
    """A time already marked unrecoverable keeps the camera's time and its mark (MC6)."""
    with MediaWorld.open(tmp_path) as world:
        _import(world, (10, 10, 40, 10))
        _correct(world, -2 * HOUR, _shown(dt.timedelta(0)))
        before = {m.file_name: m for m in world.card_media() if m.time_unrecoverable}

        _correct(world, HOUR, _shown(HOUR))

        after = {m.file_name: m for m in world.card_media()}
        assert len(before) == 4
        assert all(_gap(after[name]) == dt.timedelta(0) for name in before)
        assert all(after[name].time_unrecoverable for name in before)
        assert _gap(after["IMG_0001.JPG"]) == HOUR


def _import_a_clock_that_ran_ahead(world: MediaWorld) -> None:
    """Import six photos whose clock ran an hour ahead before the fourth, the second one cut short.

    The camera wrote the minutes 0, 10, 20, 90, 100 and 110. The cut photo lost its own date, so
    its medium takes the file system's date, marked unrecoverable (UC-14 E5.2).
    """
    files = burst(FIRST_PHOTO, [600, 600, 4200, 600, 600])
    cut = "DCIM/100MEDIA/IMG_0002.JPG"
    files[cut] = files[cut][:100]
    world.source.add_card(CARD, files)
    world.import_card(CARD)
    world.shell.later()


def _correct_by_the_first_and_the_last_photo(world: MediaWorld, error: dt.timedelta) -> None:
    """Give the first photo no error and the last one this error, each by its real time."""
    last = FIRST_PHOTO + dt.timedelta(minutes=110)
    readings = [
        _shown(dt.timedelta(0)),
        ControlPhotoTime(control_photo="DCIM/100MEDIA/IMG_0006.JPG", real_time=last - error),
    ]
    world.service.correct_clock(world.coordinator, Card.id_of("CAM03_R4"), readings)
    world.shell.later()


def _confirmed_gaps(world: MediaWorld) -> list[dt.timedelta | None]:
    """Give the gap of each photo, in the order of the names; None for a time not confirmed."""
    return [_gap(row) if row.time_confirmed else None for row in world.card_media()]


def test_the_date_of_a_cut_photo_hides_no_failure_of_the_clock(tmp_path: Path) -> None:
    """The plan leaves a marked time out, so the one step of an hour still shows (MC6, MI40).

    With the file system's date among the times, no single step would explain the failure, and
    three photos would stay «hora no recuperable» for good.
    """
    with MediaWorld.open(tmp_path) as world:
        _import_a_clock_that_ran_ahead(world)

        _correct_by_the_first_and_the_last_photo(world, HOUR)

        right = dt.timedelta(0)
        assert _confirmed_gaps(world) == [right, None, right, HOUR, HOUR, HOUR]


def test_a_second_correction_plans_with_the_times_that_the_camera_wrote(tmp_path: Path) -> None:
    """She mistypes a real time by half an hour and then gives the right one (UC-14 E4.3).

    The times of the first correction would show no step of an hour any more.
    """
    with MediaWorld.open(tmp_path) as world:
        _import_a_clock_that_ran_ahead(world)
        _correct_by_the_first_and_the_last_photo(world, HOUR / 2)
        mistyped = _confirmed_gaps(world)

        _correct_by_the_first_and_the_last_photo(world, HOUR)

        right = dt.timedelta(0)
        assert mistyped == [right, None, right, HOUR / 2, HOUR / 2, HOUR / 2]
        assert _confirmed_gaps(world) == [right, None, right, HOUR, HOUR, HOUR]


def test_a_file_before_the_first_reading_keeps_its_time(tmp_path: Path) -> None:
    """A file that no pair of readings encloses keeps the time it had (Q1 of correct_clock).

    A first correction moves every photo back one hour. A second one reads the clock at the
    second photo, so nothing reaches the first photo, which keeps the earlier correction.
    """
    with MediaWorld.open(tmp_path) as world:
        _import(world)
        _correct(world, HOUR, _shown(HOUR))

        _correct(world, 2 * HOUR, _shown(2 * HOUR, "DCIM/100MEDIA/IMG_0002.JPG"))

        assert _gap(_row(world, "IMG_0001.JPG")) == HOUR
        assert _gap(_row(world, "IMG_0002.JPG")) == 2 * HOUR


def test_a_slow_clock_moves_each_kept_sequence_later(tmp_path: Path) -> None:
    """A sequence's capture time follows its media when a correction moves them later (D-235)."""
    with MediaWorld.open(tmp_path) as world:
        _import(world)
        before = {row.id: row.captured_at for row in world.sequences()}

        _correct(world, -HOUR, _shown(-HOUR))

        rows = world.card_media()
        for sequence in world.sequences():
            earliest = min(
                dt.datetime.fromisoformat(m.timestamp) for m in rows if m.sequence == sequence.id
            )
            captured = dt.datetime.fromisoformat(sequence.captured_at)
            assert captured == earliest
            assert captured == dt.datetime.fromisoformat(before[sequence.id]) + HOUR


def test_selecting_part_of_a_held_sequence_that_fills_the_card_moves_the_card(
    tmp_path: Path,
) -> None:
    """The card moves whole when a held sequence's other media complete it (MC2, UC-14 V3.2)."""
    with MediaWorld.open(tmp_path) as world:
        _import(world, (10, 10))
        held = SequenceId(uuid.UUID(_row(world, "IMG_0001.JPG").sequence))
        world.hold("BatchMembership", held, batch=str(uuid.uuid4()))
        visit = VisitId(uuid.UUID(int=77))
        world.reads.taking[TARGET, Card.id_of("CAM03_R4")] = visit
        first = MediaId(uuid.UUID(_row(world, "IMG_0001.JPG").id))

        world.service.move_media(world.coordinator, {first}, TARGET)

        assert [(c.deployment, c.taken_out_at) for c in world.cards()] == [
            (str(TARGET), str(visit))
        ]
        assert all(m.deployment == str(TARGET) for m in world.card_media())


def test_a_refused_removal_keeps_its_sequence(tmp_path: Path) -> None:
    """A removal that the arrival check refuses deletes nothing (D-228, C52 of D-1079)."""
    with MediaWorld.open(tmp_path) as world:
        _import(world)
        sequence = world.sequences()[0].id
        removal = _made(world, "SequenceRemoval", {"id": sequence})
        refused = removal.model_copy(update={"verdict": Verdict.NOT_COUNTED})

        with world.own.transaction(), world.own.bound():
            RemovalHandler(world.own).handle(refused, None)

        assert sequence in {row.id for row in world.sequences()}
