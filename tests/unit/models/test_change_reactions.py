"""What Models and datasets does with the acts of other modules that change its work (MD13).

Annotation accepts proposals and blanks answers, Media moves media and regroups sequences, and
the Field register names the station of each deployment. Each test arranges its records in its
own folder, over the real SQLite file of Models and datasets.
"""

import datetime as dt
import uuid
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from pydantic import JsonValue

from pacha.local_api import core
from pacha.models.change_records import (
    AnswerRecorded,
    DeploymentStationKept,
    MediumMoved,
    SequenceRemoved,
)
from pacha.models.subscriber import ModelsSubscriber
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import DatasetVersionMark
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    DeploymentId,
    EvaluationId,
    MediaId,
    ModelId,
    ObservationId,
    PersonId,
    RecordId,
    StationId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import (
    AnswerView,
    DatasetVersionView,
    ExchangeLogView,
    ModelsView,
    OwnerFile,
)
from tests.support.bus import arrival, by_decision
from tests.support.classification import (
    KEY,
    OTHER_KEY,
)
from tests.support.coordinators import FakeCoordinators
from tests.support.datasets import generate, medium_id, scope, station
from tests.support.fake_people import FakePeople
from tests.support.models import COORDINATOR, PRACTITIONER
from tests.support.models import ModelsWorld as VersionsWorld

if TYPE_CHECKING:
    from pacha.shared_kernel.views import PeopleView

_FIRST_MODEL = ModelId(uuid.UUID(int=901))
_SECOND_MODEL = ModelId(uuid.UUID(int=902))
_PROPOSAL = ObservationId(uuid.UUID(int=903))
# The first answer that the fixture's first station holds (tests.support.datasets).
_HELD_ANSWER = ObservationId(uuid.UUID(int=30_010_000))


def _key_of(record: Record) -> ArrivalKey:
    return arrival(record, 1).key


def _handle(
    world: VersionsWorld,
    handler: AnswerRecorded | DeploymentStationKept | MediumMoved | SequenceRemoved,
    record: Record,
    key: ArrivalKey | None = None,
) -> None:
    """Hand a record to a handler inside a transaction, as the subscriber does."""
    with world.own.transaction():
        handler.handle(record, key)


def _refused(record: Record) -> Record:
    return record.model_copy(update={"verdict": Verdict.NOT_COUNTED})


def _answer(world: VersionsWorld, *, author: PersonId = PRACTITIONER, **body: JsonValue) -> Record:
    plain: dict[str, JsonValue] = {
        "sequence": str(uuid.uuid4()),
        "field_of_a_sequence": str(uuid.uuid4()),
        # Earlier than the record's own time, so the two cannot be mistaken.
        "classification_timestamp": "2026-10-01T08:30:00Z",
        "accepted_proposals": [str(_PROPOSAL)],
        "accepted_from": [str(_FIRST_MODEL), str(_SECOND_MODEL)],
    }
    return world.record("Answer", plain | body, author=author)


def _blanking(world: VersionsWorld, answer: ObservationId, author: PersonId) -> Record:
    record = world.record("Answer", {"blanked": True}, author=author)
    return record.model_copy(update={"superseded_record": RecordId(answer)})


def _accepted(world: VersionsWorld) -> set[tuple[object, ...]]:
    return set(
        world.rows(
            "SELECT answer, model, sequence, field_of_a_sequence, accepted_by, accepted_at"
            " FROM accepted_proposal"
        )
    )


def _acceptance(answer: Record, model: ModelId) -> tuple[str, ...]:
    """Give the row that an answer of ``_answer`` leaves for one model."""
    return (
        str(answer.identifier),
        str(model),
        str(answer.body["sequence"]),
        str(answer.body["field_of_a_sequence"]),
        str(answer.author),
        str(to_column(dt.datetime(2026, 10, 1, 8, 30, tzinfo=dt.UTC))),
    )


def test_an_acceptance_is_kept_for_each_model_until_the_check_refuses_it(tmp_path: Path) -> None:
    with VersionsWorld.open(tmp_path) as world:
        handler = AnswerRecorded(world.own)
        answer, other = _answer(world), _answer(world, accepted_from=[str(_FIRST_MODEL)])

        _handle(world, handler, answer)
        _handle(world, handler, answer, _key_of(answer))
        _handle(world, handler, other)
        kept = _accepted(world)
        _handle(world, handler, _refused(answer), _key_of(answer))

        assert kept == {
            _acceptance(answer, _FIRST_MODEL),
            _acceptance(answer, _SECOND_MODEL),
            _acceptance(other, _FIRST_MODEL),
        }
        assert _accepted(world) == {_acceptance(other, _FIRST_MODEL)}


def test_only_the_first_version_of_an_answer_that_names_a_model_is_an_acceptance(
    tmp_path: Path,
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        handler = AnswerRecorded(world.own)
        later = _answer(world).model_copy(update={"superseded_record": RecordId(uuid.uuid4())})
        without_a_model = _answer(world, accepted_from=[])

        replaces_nothing = world.record("Answer", {"blanked": True})

        _handle(world, handler, later)
        _handle(world, handler, without_a_model)
        _handle(world, handler, replaces_nothing)

        assert not _accepted(world)
        assert not world.rows("SELECT record FROM blanked_answer")


def test_an_answer_that_kept_a_proposal_is_an_acceptance_without_naming_it(
    tmp_path: Path,
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        kept = _answer(world, accepted_from=[str(_FIRST_MODEL)])
        body = {key: value for key, value in kept.body.items() if key != "accepted_proposals"}

        _handle(world, AnswerRecorded(world.own), kept.model_copy(update={"body": body}))

        assert _accepted(world) == {_acceptance(kept, _FIRST_MODEL)}


def _blanked_values(world: VersionsWorld) -> int:
    (report,) = world.service.get_dataset_version_listing(PRACTITIONER, None, None, None).versions
    return report.blanked_values


@pytest.mark.parametrize(
    ("author", "arrived", "counts"),
    [(PRACTITIONER, False, 1), (COORDINATOR, True, 1), (PRACTITIONER, True, 0)],
    ids=["waiting", "by a coordinator", "by another role"],
)
def test_a_version_counts_the_answers_it_holds_that_a_coordinator_blanked(
    tmp_path: Path,
    author: PersonId,
    arrived: bool,  # noqa: FBT001  # A case of the parametrization.
    counts: int,
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        generate(world, content=scope())
        handler = AnswerRecorded(world.own, FakeCoordinators({COORDINATOR}))
        held = _blanking(world, _HELD_ANSWER, author)
        elsewhere = _blanking(world, ObservationId(uuid.uuid4()), author)
        again = _blanking(world, _HELD_ANSWER, author)

        for blanking in (held, elsewhere, again):
            _handle(world, handler, blanking, _key_of(blanking) if arrived else None)

        assert _blanked_values(world) == counts


def test_a_blanking_that_a_decision_counts_needs_an_author_who_was_a_coordinator(
    tmp_path: Path,
) -> None:
    former = PersonId(uuid.uuid4())
    with VersionsWorld.open(tmp_path) as world:
        generate(world, content=scope())
        handler = AnswerRecorded(world.own, FakeCoordinators(former={former}))
        counted = []
        for author in (PRACTITIONER, former):
            blanking = _blanking(world, _HELD_ANSWER, author)
            _handle(world, handler, by_decision(blanking), _key_of(blanking))
            counted.append(_blanked_values(world))

    assert counted == [0, 1]


def test_without_a_reader_of_coordinators_only_a_waiting_blanking_counts(
    tmp_path: Path,
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        generate(world, content=scope())
        handler = AnswerRecorded(world.own)
        arrived = _blanking(world, _HELD_ANSWER, COORDINATOR)
        waiting = _blanking(world, ObservationId(uuid.UUID(int=30_020_000)), COORDINATOR)

        _handle(world, handler, arrived, _key_of(arrived))
        _handle(world, handler, waiting)

        assert _blanked_values(world) == 1


def test_a_refused_blanking_stays_uncounted_when_its_waiting_copy_comes_again(
    tmp_path: Path,
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        generate(world, content=scope())
        handler = AnswerRecorded(world.own, FakeCoordinators({COORDINATOR}))
        blanking = _blanking(world, _HELD_ANSWER, COORDINATOR)

        _handle(world, handler, _refused(blanking), _key_of(blanking))
        _handle(world, handler, blanking)

        assert _blanked_values(world) == 0


def _deployment_of(world: VersionsWorld, station_number: int) -> DeploymentId:
    (found,) = [
        content
        for content in world.sources.content.stations
        if content.station == station(station_number).station
    ]
    (deployment,) = found.deployments
    return deployment


def _station_record(
    world: VersionsWorld, deployment: DeploymentId, station_id: StationId
) -> Record:
    return world.record("Deployment", {"id": str(deployment), "station": str(station_id)})


def _move_record(
    world: VersionsWorld, medium: MediaId, to: DeploymentId, left: DeploymentId | None
) -> Record:
    body: dict[str, JsonValue] = {"id": str(medium), "deployment": str(to)}
    if left is not None:
        body["moved_from"] = str(left)
    return world.record("CardMedium", body)


def _version_with_an_evaluation(world: VersionsWorld) -> tuple[DatasetVersionId, EvaluationId]:
    version = generate(world, content=scope())
    evaluation = EvaluationId(uuid.uuid4())
    world.write("evaluation", id=str(evaluation), dataset_version=str(version), state="Finished")
    return version, evaluation


class _Flaw(StrEnum):
    """What keeps the move of ``_move_to_station_two`` from marking a version."""

    REFUSED_MOVE = "refused move"
    REFUSED_STATION = "refused station"
    FIRST_IMPORT = "first import"


def _move_to_station_two(
    world: VersionsWorld, *, flaw: _Flaw | None = None, copy: int = 0
) -> MediaId:
    """Move one medium of station 1 to the deployment of station 2."""
    medium = medium_id(1, copy)
    source, target = _deployment_of(world, 1), _deployment_of(world, 2)
    named = _station_record(world, target, station(2).station)
    moved = _move_record(world, medium, target, None if flaw is _Flaw.FIRST_IMPORT else source)
    handler, keeper = MediumMoved(world.own), DeploymentStationKept(world.own)
    _handle(world, keeper, named)
    _handle(world, handler, moved)
    if flaw is _Flaw.REFUSED_MOVE:
        _handle(world, handler, _refused(moved), _key_of(moved))
    if flaw is _Flaw.REFUSED_STATION:
        _handle(world, keeper, _refused(named), _key_of(named))
    return medium


def _marks(world: VersionsWorld, *media: MediaId) -> list[DatasetVersionMark]:
    """Read the marks as Media does, through the view over the file of Models and datasets."""
    versions = DatasetVersionView(OwnerFile.of(world.folder, Module.MODELS))
    return versions.marks_for(set(media))


def test_a_medium_moved_to_another_station_marks_its_versions_and_their_evaluations(
    tmp_path: Path,
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        version, evaluation = _version_with_an_evaluation(world)
        other_version = str(uuid.uuid4())
        world.write(
            "evaluation", id=str(uuid.uuid4()), dataset_version=other_version, state="Finished"
        )

        medium = _move_to_station_two(world)
        _move_to_station_two(world, copy=1)  # Moved too, but not asked for.

        assert _marks(world, medium, medium_id(3, 0)) == [
            DatasetVersionMark(
                dataset_version=version,
                evaluations=frozenset({evaluation}),
                media_now_elsewhere=frozenset({medium}),
            )
        ]


@pytest.mark.parametrize("flaw", list(_Flaw))
def test_a_move_that_does_not_count_marks_nothing(tmp_path: Path, flaw: _Flaw) -> None:
    with VersionsWorld.open(tmp_path) as world:
        _version_with_an_evaluation(world)

        medium = _move_to_station_two(world, flaw=flaw)

        assert not _marks(world, medium)


def test_a_version_whose_removal_still_waits_keeps_its_mark(tmp_path: Path) -> None:
    with VersionsWorld.open(tmp_path) as world:
        version, _ = _version_with_an_evaluation(world)
        medium = _move_to_station_two(world)

        world.write("version_removal", version=str(version), counted=0)

        (mark,) = _marks(world, medium)
        assert mark.dataset_version == version


class _Decider(StrEnum):
    """What makes one of two records of a row rank above the other (D-1091)."""

    LATER_TIME = "a later time"
    GREATER_IDENTIFIER = "a greater identifier at one time"


def _ranked(winner: Record, loser: Record, decider: _Decider) -> tuple[Record, Record]:
    """Give the two records the times and identifiers that make the first one rank above."""
    low, high = RecordId(uuid.UUID(int=1)), RecordId(uuid.UUID(int=2))
    if decider is _Decider.GREATER_IDENTIFIER:
        return (
            winner.model_copy(update={"identifier": high, "time": loser.time}),
            loser.model_copy(update={"identifier": low}),
        )
    later = loser.time + dt.timedelta(seconds=1)
    return (
        winner.model_copy(update={"identifier": low, "time": later}),
        loser.model_copy(update={"identifier": high}),
    )


def _two_records_of_one_row(
    world: VersionsWorld, medium: MediaId, ranked: str
) -> tuple[MediumMoved | DeploymentStationKept, Record, Record]:
    """Give a handler and two records of one of its rows: the first marks, the second does not.

    The row that ``_move_to_station_two`` left is deleted, so only the two records rank.
    """
    home, away = _deployment_of(world, 1), _deployment_of(world, 2)
    if ranked == "two moves":
        keeper = DeploymentStationKept(world.own)
        _handle(world, keeper, _station_record(world, home, station(1).station))
        handler: MediumMoved | DeploymentStationKept = MediumMoved(world.own)
        winner = _move_record(world, medium, away, home)
        loser = _move_record(world, medium, home, away)
        delete = "DELETE FROM moved_medium WHERE deployment = ?"
    else:
        handler = DeploymentStationKept(world.own)
        winner = _station_record(world, away, station(2).station)
        loser = _station_record(world, away, station(1).station)
        delete = "DELETE FROM deployment_station WHERE deployment = ?"
    with world.own.transaction() as connection:
        connection.execute(delete, (str(away),))
    return handler, winner, loser


@pytest.mark.parametrize("winner_first", [True, False], ids=["winner first", "winner last"])
@pytest.mark.parametrize("decider", list(_Decider))
@pytest.mark.parametrize("ranked", ["two moves", "two stations"])
def test_the_ranking_record_of_a_move_or_a_station_decides_in_either_order(
    tmp_path: Path,
    ranked: str,
    decider: _Decider,
    winner_first: bool,  # noqa: FBT001  # A case of the parametrization.
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        _version_with_an_evaluation(world)
        medium = _move_to_station_two(world)
        handler, winner, loser = _two_records_of_one_row(world, medium, ranked)
        records = _ranked(winner, loser, decider)

        for record in records if winner_first else reversed(records):
            _handle(world, handler, record)

        assert _marks(world, medium)


def test_a_medium_moved_back_and_a_removed_version_carry_no_mark(tmp_path: Path) -> None:
    with VersionsWorld.open(tmp_path) as world:
        version, _ = _version_with_an_evaluation(world)
        medium = _move_to_station_two(world)
        home, away = _deployment_of(world, 1), _deployment_of(world, 2)
        handler = MediumMoved(world.own)

        _handle(
            world,
            DeploymentStationKept(world.own),
            _station_record(world, home, station(1).station),
        )
        _handle(world, handler, _move_record(world, medium, home, away))
        back = _marks(world, medium)
        _handle(world, handler, _move_record(world, medium, away, home))
        world.write("version_removal", version=str(version), counted=1)

        assert not back
        assert not _marks(world, medium)


def test_a_later_station_of_a_deployment_replaces_the_earlier_one(tmp_path: Path) -> None:
    with VersionsWorld.open(tmp_path) as world:
        _version_with_an_evaluation(world)
        medium = _move_to_station_two(world)

        renamed = _station_record(world, _deployment_of(world, 2), station(1).station)
        _handle(world, DeploymentStationKept(world.own), renamed)

        assert not _marks(world, medium)


def test_a_removal_of_a_sequence_is_kept_wherever_it_was_made(tmp_path: Path) -> None:
    with VersionsWorld.open(tmp_path) as world:
        handler = SequenceRemoved(world.own)
        here = world.record("SequenceRemoval", {"id": str(uuid.uuid4())})
        elsewhere = world.record("SequenceRemoval", {"id": str(uuid.uuid4())}, key=OTHER_KEY)

        _handle(world, handler, here)
        _handle(world, handler, here)  # The bus hands a waiting record again at a replay.
        _handle(world, handler, elsewhere, _key_of(elsewhere))

        kept = world.rows("SELECT record FROM removed_sequence")
        assert sorted(kept) == sorted([(str(here.identifier),), (str(elsewhere.identifier),)])


@pytest.mark.parametrize(
    ("handler_class", "record_type", "keys", "table"),
    [
        (MediumMoved, "CardMedium", ("id", "deployment", "moved_from"), "moved_medium"),
        (DeploymentStationKept, "Deployment", ("id", "station"), "deployment_station"),
        (SequenceRemoved, "SequenceRemoval", ("id",), "removed_sequence"),
    ],
)
def test_a_refused_record_drops_only_its_own_row(
    tmp_path: Path,
    handler_class: type[DeploymentStationKept | MediumMoved | SequenceRemoved],
    record_type: str,
    keys: tuple[str, ...],
    table: str,
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        handler = handler_class(world.own)
        refused, kept = (
            world.record(record_type, {key: str(uuid.uuid4()) for key in keys}) for _ in "ab"
        )
        _handle(world, handler, refused)
        _handle(world, handler, kept)

        _handle(world, handler, _refused(refused), _key_of(refused))

        rows = world.rows(f"SELECT record FROM {table}")  # noqa: S608  # The table names are fixed here.
        assert rows == [(str(kept.identifier),)]


@pytest.mark.parametrize(
    "handler_class", [AnswerRecorded, MediumMoved, DeploymentStationKept, SequenceRemoved]
)
def test_a_body_without_the_keys_that_a_handler_needs_changes_nothing(
    tmp_path: Path,
    handler_class: type[AnswerRecorded | DeploymentStationKept | MediumMoved | SequenceRemoved],
) -> None:
    with VersionsWorld.open(tmp_path) as world:
        record = world.record("CardMedium", {"accepted_from": "no list"})

        _handle(world, handler_class(world.own), record)

        assert not any(_kept_changes(world))


def test_after_a_restart_the_subscriber_resumes_from_its_checkpoint(tmp_path: Path) -> None:
    with VersionsWorld.open(tmp_path) as world:
        first, second = (
            _station_record(world, DeploymentId(uuid.uuid4()), station(1).station) for _ in "ab"
        )
        bus = RecordBus(world.history, world.outbox.waiting)
        bus.subscribe(ModelsSubscriber(world.own).subscriber)
        world.history.land(arrival(first, 1))
        bus.catch_up()
        with world.own.transaction() as connection:
            connection.execute("DELETE FROM deployment_station")

        restarted = RecordBus(world.history, world.outbox.waiting)
        restarted.subscribe(ModelsSubscriber(world.own).subscriber)
        world.history.land(arrival(second, 2))
        restarted.catch_up()

        # The row of the first record stays gone, so the restart did not hand it again.
        kept = world.rows("SELECT record FROM deployment_station")
        assert kept == [(str(second.identifier),)]


def test_a_replay_clears_the_rows_that_no_arrived_record_gives(tmp_path: Path) -> None:
    with VersionsWorld.open(tmp_path) as world:
        bus = RecordBus(world.history, world.outbox.waiting)
        bus.subscribe(ModelsSubscriber(world.own).subscriber)
        later, earlier = world.record("Answer", {}), world.record("Answer", {})
        world.history.land(arrival(later, 5))
        bus.catch_up()
        texts = {
            "accepted_proposal": "answer model sequence field_of_a_sequence accepted_by"
            " accepted_at",
            "blanked_answer": "record answer",
            "moved_medium": "record medium deployment recorded_at",
            "deployment_station": "record deployment station recorded_at",
            "removed_sequence": "record sequence",
        }
        for table, columns in texts.items():
            counts = {"counts": 1} if table == "blanked_answer" else {}
            world.write(table, **dict.fromkeys(columns.split(), "stale"), **counts)

        # A record that lands before the checkpoint makes the subscriber clear its derived rows
        # and replay the records that remain (D-694).
        world.history.land(arrival(earlier, 1))
        bus.catch_up()

        assert not any(_kept_changes(world))


def test_a_replay_keeps_the_removals_that_arrived_from_either_computer(tmp_path: Path) -> None:
    with VersionsWorld.open(tmp_path) as world:
        bus = RecordBus(world.history, world.outbox.waiting)
        bus.subscribe(ModelsSubscriber(world.own).subscriber)
        removals = [
            world.record("SequenceRemoval", {"id": str(uuid.uuid4())}, key=key)
            for key in (KEY, OTHER_KEY)
        ]
        world.history.land(*(arrival(record, 5) for record in removals))
        bus.catch_up()

        world.history.land(arrival(world.record("Answer", {}), 1))
        bus.catch_up()

        assert len(world.rows("SELECT record FROM removed_sequence")) == len(removals)


def _kept_changes(world: VersionsWorld) -> list[list[tuple[object, ...]]]:
    """Give what the module keeps of the acts, without the subscriber's checkpoint."""
    return [
        world.rows(f"SELECT * FROM {table} ORDER BY 1, 2")  # noqa: S608  # The table names are fixed here.
        for table in (
            "accepted_proposal",
            "blanked_answer",
            "moved_medium",
            "deployment_station",
            "removed_sequence",
        )
    ]


def test_the_subscriber_gives_the_same_tables_when_records_come_again(tmp_path: Path) -> None:
    with VersionsWorld.open(tmp_path) as world:
        bus = RecordBus(world.history, world.outbox.waiting)
        bus.subscribe(ModelsSubscriber(world.own, FakeCoordinators({COORDINATOR})).subscriber)
        records = [
            _answer(world),
            _blanking(world, _HELD_ANSWER, COORDINATOR),
            _station_record(world, DeploymentId(uuid.uuid4()), station(1).station),
            _move_record(
                world,
                medium_id(1, 0),
                DeploymentId(uuid.uuid4()),
                DeploymentId(uuid.uuid4()),
            ),
            world.record("SequenceRemoval", {"id": str(uuid.uuid4())}),
        ]
        world.history.land(*(arrival(record, 1) for record in records))
        bus.catch_up()
        once = _kept_changes(world)

        world.history.land(*(arrival(record, 2) for record in records))
        bus.catch_up()

        assert [len(rows) for rows in once] == [2, 1, 1, 1, 1]
        assert _kept_changes(world) == once


def test_only_a_coordinator_that_the_people_view_names_counts_for_an_arrived_blanking(
    tmp_path: Path,
) -> None:
    people = FakePeople()
    coordinator = people.give(COORDINATOR, Role.COORDINATOR)
    annotator = people.give(PRACTITIONER, Role.ANNOTATOR)
    with VersionsWorld.open(tmp_path) as world:
        generate(world, content=scope())
        bus = RecordBus(world.history, world.outbox.waiting)
        view = cast("PeopleView", people)
        models = ModelsView(OwnerFile.of(tmp_path, Module.MODELS))
        exchanges = ExchangeLogView(OwnerFile.of(tmp_path, Module.SYNCHRONISATION))
        answers = AnswerView(OwnerFile.of(tmp_path, Module.ANNOTATION))
        # pylint: disable-next=protected-access  # The test reads the core's wiring of Models.
        makers = core._subscribers(view, models, exchanges, answers)  # noqa: SLF001  # No public way.
        maker = makers[Module.MODELS]
        bus.subscribe(maker(world.own).subscriber)
        authors = (annotator, coordinator, coordinator, PersonId(uuid.uuid4()))
        blankings = [
            _blanking(world, ObservationId(uuid.UUID(int=30_000_000 + number * 10_000)), author)
            for number, author in enumerate(authors, start=1)
        ]

        world.history.land(*(arrival(record, 1) for record in blankings))
        bus.catch_up()

        assert _blanked_values(world) == 2  # The two that the coordinator blanked.
