"""The camera setup mark of an answer, from Annotation's record to the offer of a control photo."""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import JsonValue

from pacha.media.domain import Card, SequenceHold
from pacha.media.reactions import CameraSetupHandler, SequenceHoldHandler
from pacha.media.records import medium_body
from pacha.media.subscriber import MediaSubscriber
from pacha.media.tables import MediaRow
from pacha.shared_kernel.bus import RecordBus, reaction_name
from pacha.shared_kernel.identifiers import MediaId, SequenceId
from tests.support.bus import History, Waiting, arrival
from tests.support.media_world import MediaWorld, burst, local

CARD = "/cards/CAM07_R2"


class _Desk:
    """Media's world with two sequences of three photos, and the view of Annotation's answers."""

    def __init__(self, world: MediaWorld) -> None:
        self.world = world
        self.history = History()
        self.marked: frozenset[SequenceId] = frozenset()
        self.whole_reads = 0
        for minute, record in enumerate(world.outbox.appended, start=1):
            self.history.land(arrival(record, minute))

    def sequences_of_camera_setup(self) -> frozenset[SequenceId]:
        """Name the sequences that the test marked, as Annotation's view does."""
        self.whole_reads += 1
        return self.marked

    def is_camera_setup(self, sequence: SequenceId) -> bool:
        """Tell whether the test marked the sequence, as Annotation's view does."""
        return sequence in self.marked

    def subscribe(self) -> None:
        """Start Media's subscriber with the view, as the core does at each start."""
        bus = RecordBus(self.history, Waiting(self.history))
        bus.subscribe(MediaSubscriber.reading_answers(self)(self.world.own).subscriber)
        bus.catch_up()

    def land(
        self, record_type: str, *marked: SequenceId, answered: SequenceId | None = None
    ) -> None:
        """Land one of Annotation's records, after which the view marks the given sequences.

        The record names the answered sequence, or else one that Media does not hold.
        """
        self.marked = frozenset(marked)
        self.land_body(record_type, {"sequence": str(answered or uuid.uuid4()), "answers": []})

    def land_body(self, record_type: str, body: dict[str, JsonValue]) -> None:
        """Land one of Annotation's records with the given body, and hand it on."""
        record = self.world.outbox.appended[0].model_copy(
            update={"identifier": uuid.uuid4(), "type": record_type, "body": body}
        )
        self.history.land(arrival(record, len(self.history.arrivals) + 1))
        self.subscribe()

    def sequence_of(self, position: int) -> SequenceId:
        """Give the sequence of one photo of the card."""
        return SequenceId(uuid.UUID(self.world.card_media()[position].sequence))

    def offered(self) -> set[MediaId]:
        """Give the photos that the clock check offers as control photos."""
        check = self.world.service.get_clock_check(self.world.coordinator, Card.id_of(CARD))
        return {MediaId(uuid.UUID(str(each.control_photo))) for each in check.control_photo_offers}

    def photos_of(self, sequence: SequenceId) -> set[MediaId]:
        """Give the photos of one sequence."""
        return {
            MediaId(uuid.UUID(row.id))
            for row in self.world.card_media()
            if row.sequence == str(sequence)
        }


@pytest.fixture
def desk(tmp_path: Path) -> Iterator[_Desk]:
    with MediaWorld.open(tmp_path / "pacha") as world:
        # An hour lies between the third photo and the fourth, which begins a second sequence.
        world.source.add_card(CARD, burst(local(2025, 11, 2, 6, 0), [4, 4, 3600, 4, 4]))
        world.import_card(CARD)
        made = _Desk(world)
        made.subscribe()
        yield made


def test_the_photos_of_a_marked_sequence_are_offered_until_the_mark_ends(desk: _Desk) -> None:
    first = desk.sequence_of(0)
    offers = [desk.offered()]

    desk.land("Answer", first, answered=first)
    offers.append(desk.offered())
    desk.land("Answer", answered=first)
    offers.append(desk.offered())

    assert offers == [set(), desk.photos_of(first), set()]


@pytest.mark.parametrize(
    "record_type", ["Discard", "LateActsDecision", "RemovalRecord", "BatchAssignment"]
)
def test_each_record_that_may_end_several_answers_moves_every_mark(
    desk: _Desk, record_type: str
) -> None:
    first, second = desk.sequence_of(0), desk.sequence_of(-1)
    desk.land("Answer", first, answered=first)

    # The record names neither sequence, as a discard that brings back an older answer does.
    desk.land(record_type, second)

    assert first != second
    assert desk.offered() == desk.photos_of(second)


def test_an_answer_reads_the_mark_of_its_own_sequence_alone(desk: _Desk) -> None:
    first, second = desk.sequence_of(0), desk.sequence_of(-1)
    desk.land("Answer", first, answered=first)

    desk.land("Answer", second, answered=second)

    # A replay hands on a season's answers, so none of them may read every mark (QA-4, D-1091). The
    # mark of the first sequence stays, since only its own answers and the other acts end it.
    assert desk.whole_reads == 0
    assert desk.offered() == desk.photos_of(first) | desk.photos_of(second)


def test_an_answer_that_names_no_sequence_holds_back_no_later_answer(desk: _Desk) -> None:
    first = desk.sequence_of(0)

    desk.land_body("Answer", {"answers": []})
    before = desk.offered()
    desk.land("Answer", first, answered=first)

    assert (before, desk.offered()) == (set(), desk.photos_of(first))


def test_a_reaction_that_follows_another_names_both(desk: _Desk) -> None:
    inner = SequenceHoldHandler(desk.world.own)
    alone = CameraSetupHandler(desk.world.own, desk)
    after = CameraSetupHandler(desk.world.own, desk, inner)

    # The name decides when a start replays the records, so a change of either handler must move it.
    assert alone.reaction == "pacha.media.reactions.CameraSetupHandler"
    assert after.reaction == f"{alone.reaction}, after {reaction_name(inner)}"


def test_an_answer_still_holds_its_sequence_beside_the_mark(desk: _Desk) -> None:
    desk.land("Answer", desk.sequence_of(0), answered=desk.sequence_of(0))

    with desk.world.own.transaction() as connection:
        held = connection.execute("SELECT hold FROM held_sequence").fetchall()
    assert [hold for (hold,) in held] == [SequenceHold.ANSWERED.value]


def test_a_replay_of_the_records_gives_the_same_marks(desk: _Desk) -> None:
    first = desk.sequence_of(0)
    desk.land("Answer", first, answered=first)
    with desk.world.own.transaction() as connection:
        connection.execute("DELETE FROM setup_sequence")
    early = desk.world.outbox.appended[0].model_copy(
        update={"identifier": uuid.uuid4(), "type": "Discard", "body": {"answers": []}}
    )

    # A record that lands before the checkpoint clears the derived rows and replays every record.
    desk.history.land(arrival(early, 0))
    desk.subscribe()

    assert desk.offered() == desk.photos_of(first)


def test_a_mark_ends_when_the_file_of_its_only_answer_leaves_the_history(desk: _Desk) -> None:
    desk.land("Answer", desk.sequence_of(0), answered=desk.sequence_of(0))
    marked = desk.offered()

    # No other record of Annotation remains, so only the clearing of a replay drops the mark.
    desk.history.withdraw(max(desk.history.arrivals))
    desk.subscribe()

    assert (bool(marked), desk.offered()) == (True, set())


def test_the_mark_of_an_answer_enters_no_record_of_a_medium(desk: _Desk) -> None:
    desk.land("Answer", desk.sequence_of(0), answered=desk.sequence_of(0))

    media = desk.world.card_media()
    with desk.world.own.bound():
        bodies = [medium_body(row, MediaRow.get_by_id(row.id), {}) for row in media]

    assert {body["marked_camera_setup"] for body in bodies} == {False}


def test_a_record_that_waits_marks_nothing(desk: _Desk) -> None:
    desk.marked = frozenset({desk.sequence_of(0)})
    waiting = desk.world.outbox.appended[0]

    with desk.world.own.transaction(), desk.world.own.bound():
        CameraSetupHandler(desk.world.own, desk).handle(waiting, None)

    assert desk.offered() == set()
