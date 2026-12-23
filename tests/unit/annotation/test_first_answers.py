"""The first answer to a field of a track creates that field of the sequence (UC-02 main.3)."""

import datetime as dt
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

import pytest

from pacha.annotation.defaults import FieldRole
from pacha.annotation.sequence_fields import field_identifier
from pacha.shared_kernel.dtos import (
    Box,
    BoxPlacement,
    FieldAnswer,
    FrameRef,
)
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldValueId,
    MediaId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld, wording_of
from tests.support.annotation_founding import founding_record
from tests.support.annotation_records import field_record
from tests.support.answers import answer_on, given_value, unseen
from tests.support.bus import stamp_at
from tests.support.consensus import founded_field, land_waiting
from tests.support.take import Scene

_ASKED: Final = (
    FieldRole.OBSERVATION_TYPE,
    FieldRole.SPECIES,
    FieldRole.COUNT,
    FieldRole.BEHAVIOUR,
)
_TAPIR: Final = FieldValueId(uuid.UUID(int=7))
_BOX: Final = Box(bbox_x=0.2, bbox_y=0.3, bbox_width=0.25, bbox_height=0.2)


@dataclass(frozen=True)
class _Screen:
    """An annotator's taken batch of one sequence, which starts with no track and no field."""

    world: PartitionWorld
    annotator: PersonId
    assignment: AssignmentId
    sequence: SequenceId
    photos: tuple[MediaId, MediaId]
    fields: dict[FieldRole, ObservationFieldId]
    values: dict[FieldRole, dict[str, FieldValueId]]

    @classmethod
    def opened(cls, world: PartitionWorld) -> Self:
        """Found the organisation, and let her take a batch that asks the four fields of _ASKED."""
        founding = founding_record(world.clock)
        world.arrive(founding)
        founded = {role: founded_field(world, founding.identifier, role) for role in FieldRole}
        fields = {role: field for role, (field, _) in founded.items()}
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position) VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, 0)",
                (
                    str(_TAPIR),
                    to_column(wording_of("Tapir")),
                    to_column(world.clock.now()),
                    str(fields[FieldRole.SPECIES]),
                ),
            )
        scene = Scene(world)
        annotator = scene.person("annotator", Role.ANNOTATOR)
        offer = scene.annotation_batch(sequences=1, founded=tuple(fields[role] for role in _ASKED))
        world.media.sizes[offer.batch] = 1_000
        world.service.take_batch(annotator, offer.batch)
        photos = (MediaId(uuid.uuid4()), MediaId(uuid.uuid4()))
        world.media.orders[offer.sequences[0]] = photos
        return cls(
            world,
            annotator,
            AssignmentId(scene.written()[-1].identifier),
            offer.sequences[0],
            photos,
            fields,
            {role: values for role, (_, values) in founded.items()},
        )

    def drawn(self, *, photo: int = 0) -> TrackId:
        """Draw an animal with place_box, which gives it «Tipo de observación» alone."""
        self.world.service.place_box(
            self.annotator,
            self.sequence,
            BoxPlacement(
                track=None, frame=FrameRef(medium=self.photos[photo], instant=None), box=_BOX
            ),
        )
        tracks = self.world.rows("SELECT id FROM track ORDER BY number")
        return TrackId(uuid.UUID(str(tracks[-1][0])))

    def detected(self) -> TrackId:
        """Seed a track that the detector found on the first photo, which no task records yet."""
        track = TrackId(uuid.uuid4())
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 1, 'animal', 'detected', ?, NULL)",
                (str(track), str(self.sequence)),
            )
            connection.execute(
                "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
                " track) VALUES (?, '[0.1,0.1,0.2,0.2]', 'detected', 0.9, NULL, ?, ?, ?)",
                (str(uuid.uuid4()), str(self.photos[0]), str(uuid.uuid4()), str(track)),
            )
        return track

    def choose(self, role: FieldRole, name: str) -> FieldAnswer:
        """Give the value of a founded list by its Spanish name."""
        return given_value(self.fields[role], str(self.values[role][name]))

    def tapir(self, *behaviours: str) -> tuple[FieldAnswer, ...]:
        """Give one tapir that does what the behaviours name."""
        return (
            self.choose(FieldRole.OBSERVATION_TYPE, "Animal"),
            given_value(self.fields[FieldRole.SPECIES], str(_TAPIR)),
            given_value(self.fields[FieldRole.COUNT], "1"),
            *(self.choose(FieldRole.BEHAVIOUR, name) for name in behaviours),
        )

    def answer(self, track: TrackId, *given: FieldAnswer) -> tuple[Record, ...]:
        """Record her answers on the track, and give the records of that act."""
        self.world.service.record_sequence_answers(
            self.annotator,
            self.assignment,
            self.sequence,
            answer_on(self.sequence, track, *given),
        )
        return self.world.outbox.appended[-1]

    def states(self, track: TrackId) -> dict[str, str]:
        """Read the state of each field of the track, by the observation field."""
        rows = self.world.rows(
            "SELECT field, state FROM field_of_a_sequence WHERE track = ?", str(track)
        )
        assert len(rows) == len({field for field, _ in rows}), "a field of the track has two rows"
        return {str(field): str(state) for field, state in rows}


@pytest.fixture
def screen(tmp_path: Path) -> Iterator[_Screen]:
    with PartitionWorld.open(tmp_path) as world:
        yield _Screen.opened(world)


def _of_type(records: tuple[Record, ...], record_type: str) -> list[Record]:
    return [record for record in records if record.type == record_type]


@pytest.mark.parametrize(("origin", "existing"), [("drawn", 1), ("detected", 0)])
def test_her_first_answers_create_the_fields_that_a_track_lacks(
    screen: _Screen, origin: str, existing: int
) -> None:
    # The box of a drawn animal already created its «Tipo de observación» (D-802).
    track = screen.drawn() if origin == "drawn" else screen.detected()
    assert len(screen.states(track)) == existing

    act = screen.answer(track, *screen.tapir("Camina", "Olfatea"))

    asked = [str(screen.fields[role]) for role in _ASKED]
    lacked = asked[existing:]
    # The records of the new fields come before the answers that name those fields.
    assert [record.body["field"] for record in act[: len(lacked)]] == lacked
    assert [record.type for record in act[len(lacked) :][:4]] == ["Answer"] * 4
    assert [record.body["field_of_a_sequence"] for record in _of_type(act, "Answer")] == [
        str(field_identifier(screen.sequence, screen.fields[role], track)) for role in _ASKED
    ]
    # Each field starts Unannotated, and her answer makes it Open once it counts (D-370).
    assert screen.states(track) == dict.fromkeys(asked, "Unannotated")
    land_waiting(screen.world)
    assert screen.states(track) == dict.fromkeys(asked, "Open")


def test_her_second_answer_finds_the_fields_that_her_first_created(screen: _Screen) -> None:
    track = screen.detected()
    first = screen.answer(track, *screen.tapir("Camina"))

    second = screen.answer(track, *screen.tapir("Olfatea"))

    assert len(_of_type(first, "FieldOfASequence")) == len(_ASKED)
    assert not _of_type(second, "FieldOfASequence")
    assert len(screen.states(track)) == len(_ASKED)


def test_each_animal_of_a_sequence_gets_fields_of_its_own(screen: _Screen) -> None:
    first, second = screen.detected(), screen.drawn()
    screen.answer(first, *screen.tapir("Camina"))

    act = screen.answer(second, *screen.tapir("Olfatea"))

    # The box of the second animal created its «Tipo de observación» (D-802).
    assert {record.body["track"] for record in _of_type(act, "FieldOfASequence")} == {str(second)}
    assert len(screen.states(first)) == len(screen.states(second)) == len(_ASKED)


def test_a_person_on_a_new_field_keeps_the_photo_from_the_public(screen: _Screen) -> None:
    track = screen.detected()

    act = screen.answer(
        track,
        screen.choose(FieldRole.OBSERVATION_TYPE, "Persona"),
        *(unseen(screen.fields[role]) for role in _ASKED[1:]),
    )

    (mark,) = _of_type(act, "NotPublicMark")
    assert mark.body["medium"] == str(screen.photos[0])


def test_her_next_answer_creates_again_a_field_whose_record_was_refused(screen: _Screen) -> None:
    track = screen.detected()
    refused = _of_type(screen.answer(track, *screen.tapir("Camina")), "FieldOfASequence")
    screen.world.arrive(*refused, verdict=Verdict.NOT_COUNTED)

    again = _of_type(screen.answer(track, *screen.tapir("Camina")), "FieldOfASequence")
    screen.world.arrive(*again)
    last = _of_type(screen.answer(track, *screen.tapir("Camina")), "FieldOfASequence")

    assert [record.body for record in again] == [record.body for record in refused]
    assert not {record.identifier for record in again} & {record.identifier for record in refused}
    assert not last


def _two_answers_elsewhere(screen: _Screen, track: TrackId, row: str) -> Iterator[Record]:
    """Give two answers on one row of the track, which another computer recorded."""
    with screen.world.outbox.held() as held:
        for _ in range(2):
            screen.answer(track, *screen.tapir("Camina"))
    return (
        record
        for record in held  # pylint: disable=not-an-iterable  # held() yields a list.
        if record.type == "Answer" and record.body["field_of_a_sequence"] == row
    )


# The records of one file come in the order of their identifiers, so an answer may come before the
# field's record (D-1091).
@pytest.mark.parametrize("answers_first", [False, True], ids=["record first", "answers first"])
def test_a_refused_field_arrives_with_the_first_answer_that_counts_on_it(
    screen: _Screen,
    answers_first: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    track, species = screen.detected(), screen.fields[FieldRole.SPECIES]
    row = str(field_identifier(screen.sequence, species, track))
    first, second = _two_answers_elsewhere(screen, track, row)
    refused = field_record(screen.world, screen.sequence, species, track)

    if not answers_first:
        screen.world.arrive(refused, verdict=Verdict.NOT_COUNTED)
    screen.world.arrive(first)
    counted_at = to_column(stamp_at(screen.world.minutes))
    screen.world.arrive(second)
    if answers_first:
        screen.world.arrive(refused, verdict=Verdict.NOT_COUNTED)

    assert screen.world.rows(
        "SELECT arrived_at, refused FROM field_of_a_sequence WHERE id = ?", row
    ) == [(counted_at, 1)]


def test_a_field_whose_record_waits_takes_no_arrival_from_an_answer(screen: _Screen) -> None:
    track, species = screen.detected(), screen.fields[FieldRole.SPECIES]
    row = str(field_identifier(screen.sequence, species, track))
    first, _ = _two_answers_elsewhere(screen, track, row)
    screen.world.outbox.append(field_record(screen.world, screen.sequence, species, track))

    screen.world.arrive(first)

    assert screen.world.rows(
        "SELECT arrived_at, refused FROM field_of_a_sequence WHERE id = ?", row
    ) == [(None, 0)]


def test_a_refused_record_leaves_a_field_that_already_counted_as_it_was(screen: _Screen) -> None:
    track = screen.detected()
    screen.answer(track, *screen.tapir("Camina"))
    land_waiting(screen.world)
    species = screen.fields[FieldRole.SPECIES]
    arrived = "SELECT arrived_at FROM field_of_a_sequence WHERE field = ?"
    counted_at = screen.world.rows(arrived, str(species))

    # Another annotator's record of the same field arrives later and refused.
    screen.world.arrive(
        field_record(screen.world, screen.sequence, species, track), verdict=Verdict.NOT_COUNTED
    )
    act = screen.answer(track, *screen.tapir("Olfatea"))

    assert counted_at != [(None,)]
    assert screen.world.rows(arrived, str(species)) == counted_at
    assert not _of_type(act, "FieldOfASequence")


def test_a_join_creates_again_a_refused_field_that_takes_her_label(screen: _Screen) -> None:
    kept, joined = screen.drawn(photo=0), screen.drawn(photo=1)
    # Of the empty answer that the box opened and the answer below, the later one is hers.
    screen.world.clock.advance(dt.timedelta(minutes=1))
    screen.answer(joined, *screen.tapir("Camina"))
    refused = field_record(screen.world, screen.sequence, screen.fields[FieldRole.SPECIES], kept)
    screen.world.arrive(refused, verdict=Verdict.NOT_COUNTED)

    screen.world.service.join_tracks(screen.annotator, screen.sequence, kept, joined)

    # The box of the kept animal created its «Tipo de observación», which waits and stays (D-802).
    created = _of_type(screen.world.outbox.appended[-1], "FieldOfASequence")
    assert sorted(str(record.body["field"]) for record in created) == sorted(
        str(screen.fields[role]) for role in _ASKED[1:]
    )
    assert {record.body["track"] for record in created} == {str(kept)}


def test_no_field_covers_a_track_of_another_sequence(screen: _Screen) -> None:
    track = screen.detected()
    with screen.world.own.transaction() as connection:
        connection.execute("UPDATE track SET sequence = ?", (str(uuid.uuid4()),))
    acts = len(screen.world.outbox.appended)

    with pytest.raises(UnknownIdentifierError, match="is no track of sequence"):
        screen.answer(track, *screen.tapir("Camina"))

    assert len(screen.world.outbox.appended) == acts


def test_no_field_covers_an_animal_that_a_join_ended(screen: _Screen) -> None:
    kept, joined = screen.drawn(photo=0), screen.drawn(photo=1)
    screen.world.service.join_tracks(screen.annotator, screen.sequence, kept, joined)
    acts = len(screen.world.outbox.appended)

    with pytest.raises(UnknownIdentifierError, match="is no track of sequence"):
        screen.answer(joined, *screen.tapir("Camina"))

    assert len(screen.world.outbox.appended) == acts


def test_no_field_covers_an_observation_field_that_the_file_lacks(screen: _Screen) -> None:
    track = screen.detected()
    count = screen.fields[FieldRole.COUNT]
    with screen.world.own.transaction() as connection:
        connection.execute("DELETE FROM observation_field WHERE id = ?", (str(count),))
    acts = len(screen.world.outbox.appended)

    with pytest.raises(UnknownIdentifierError, match=f"no observation field {count}"):
        screen.answer(track, *screen.tapir("Camina"))

    assert len(screen.world.outbox.appended) == acts
