"""Unit tests of what the owners' views tell Media about a card that changed after its import.

Media names the people who answered a sequence that a repeated import changed (UC-14 V1.4). After a
move, it warns when the target station is protected (UC-14 V3.2) and lists the dataset versions
that hold the moved media (UC-14 V12.3). Each test arranges the rows of the owner's file as the
owner's subscriber writes them, and reads them back through the kernel's views (D-1038, D-1057).
"""

import datetime as dt
import uuid
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

import pytest

from pacha.shared_kernel.dtos import DatasetVersionMark
from pacha.shared_kernel.enumerations import AnswerState
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    DeploymentId,
    EvaluationId,
    MediaId,
    PersonId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.views import DatasetVersionView, ObservationView, StationView
from tests.support.clock import START
from tests.support.module_files import ModuleFiles

SEQUENCE: Final = SequenceId(uuid.UUID(int=1))
ANOTHER: Final = SequenceId(uuid.UUID(int=2))
FIRST: Final = PersonId(uuid.UUID(int=11))
SECOND: Final = PersonId(uuid.UUID(int=12))
RIDGE: Final = StationId(uuid.UUID(int=31))
VALLEY: Final = StationId(uuid.UUID(int=32))
WAITS: Final[Mapping[str, object]] = MappingProxyType(
    {"refused_on_arrival": None, "state": AnswerState.CURRENT}
)
"""The columns of an answer that the arrival check has not judged yet."""


def _observe(files: ModuleFiles, sequence: SequenceId) -> str:
    """Write the row that an answer and a model's guess on a sequence share."""
    [identifier] = files.arrange(Module.ANNOTATION, "observation", {"sequence": sequence})
    return identifier


def _answer(
    files: ModuleFiles,
    person: PersonId,
    row: Mapping[str, object] = WAITS,
    *,
    sequence: SequenceId = SEQUENCE,
) -> None:
    """Write one person's answer on a sequence, with the columns that the arrival check sets."""
    answer = {"id": _observe(files, sequence), "classified_by": person, **row}
    files.arrange(Module.ANNOTATION, "answer", answer)


def _authors(files: ModuleFiles, sequence: SequenceId = SEQUENCE) -> frozenset[PersonId]:
    return ObservationView(files.owner_file(Module.ANNOTATION)).authors_of(sequence)


def test_each_person_who_answered_the_sequence_is_named_once(module_files: ModuleFiles) -> None:
    for person in (FIRST, FIRST, SECOND):
        _answer(module_files, person)

    assert _authors(module_files) == {FIRST, SECOND}


def test_a_sequence_that_only_a_model_guessed_has_no_author(module_files: ModuleFiles) -> None:
    _answer(module_files, FIRST, sequence=ANOTHER)
    files = module_files
    files.arrange(Module.ANNOTATION, "proposal", {"id": _observe(files, SEQUENCE)})

    assert _authors(module_files) == frozenset()


@pytest.mark.parametrize(
    "row",
    [
        WAITS,
        {"refused_on_arrival": 0, "counted": True, "state": AnswerState.SUPERSEDED},
        {"refused_on_arrival": 0, "counted": False, "state": AnswerState.CURRENT},
    ],
    ids=["waits for its arrival", "replaced", "came after her assignment closed, or discarded"],
)
def test_an_answer_that_holds_the_sequence_names_its_author_whether_or_not_it_counts(
    module_files: ModuleFiles, row: Mapping[str, object]
) -> None:
    _answer(module_files, FIRST, row)

    assert _authors(module_files) == {FIRST}


def test_an_answer_that_the_arrival_check_refused_names_nobody(module_files: ModuleFiles) -> None:
    _answer(module_files, FIRST, {"refused_on_arrival": 1})
    _answer(module_files, SECOND, {"refused_on_arrival": 0})

    assert _authors(module_files) == {SECOND}


def _deployment_at_a_station(files: ModuleFiles, **station: object) -> DeploymentId:
    """Write a station and a deployment that stands at it."""
    [place] = files.arrange(Module.FIELD_REGISTER, "station", station)
    [deployment] = files.arrange(Module.FIELD_REGISTER, "deployment", {"station": place})
    return DeploymentId(uuid.UUID(deployment))


def test_a_deployment_is_at_a_protected_station_once_its_own_station_has_a_protection_date(
    module_files: ModuleFiles,
) -> None:
    protected = _deployment_at_a_station(module_files, code="ST22", protected_since=START)
    open_to_all = _deployment_at_a_station(module_files, code="ST23", protected_since=None)
    stations = StationView(module_files.owner_file(Module.FIELD_REGISTER))

    answers = [stations.is_protected_at(each) for each in (protected, open_to_all)]

    assert answers == [True, False]


def test_the_protection_at_a_deployment_that_the_register_lacks_is_an_unknown_identifier(
    module_files: ModuleFiles,
) -> None:
    _deployment_at_a_station(module_files, code="ST22", protected_since=START)
    stations = StationView(module_files.owner_file(Module.FIELD_REGISTER))

    with pytest.raises(UnknownIdentifierError, match="no deployment"):
        stations.is_protected_at(DeploymentId(uuid.UUID(int=99)))


def _move(
    files: ModuleFiles, *media: MediaId, station: StationId, recorded_at: dt.datetime = START
) -> None:
    """Write the rows that the records of a move to a new deployment of the station leave."""
    target = uuid.uuid4()
    for medium in media:
        moved = {"record": uuid.uuid4(), "medium": medium, "deployment": target}
        files.arrange(Module.MODELS, "moved_medium", {**moved, "recorded_at": recorded_at})
    place = {"record": uuid.uuid4(), "deployment": target, "station": station}
    files.arrange(Module.MODELS, "deployment_station", {**place, "recorded_at": recorded_at})


def _save_version(
    files: ModuleFiles, number: int, held: Mapping[MediaId, StationId], *, evaluations: int = 0
) -> tuple[DatasetVersionId, frozenset[EvaluationId]]:
    """Write a dataset version that found each medium at its station, and its evaluations."""
    version = DatasetVersionId(uuid.UUID(int=number))
    files.arrange(Module.MODELS, "dataset_version", {"id": version})
    rows = [
        {"dataset_version": version, "medium": medium, "station_when_saved": station}
        for medium, station in held.items()
    ]
    files.arrange(Module.MODELS, "held_medium", *rows)
    made = files.arrange(
        Module.MODELS, "evaluation", *[{"dataset_version": version} for _ in range(evaluations)]
    )
    return version, frozenset(EvaluationId(uuid.UUID(each)) for each in made)


def test_each_version_still_in_use_is_marked_with_its_own_moved_media_and_all_its_evaluations(
    module_files: ModuleFiles,
) -> None:
    first, second, third, stays = (MediaId(uuid.UUID(int=number)) for number in range(21, 25))
    # The version written first has the greater identifier, so the marks follow no order of writing.
    later, its_evaluations = _save_version(
        module_files, 52, dict.fromkeys((first, second, stays), VALLEY), evaluations=2
    )
    earlier, _ = _save_version(module_files, 51, dict.fromkeys((second, third), VALLEY))
    _save_version(module_files, 53, {stays: VALLEY}, evaluations=1)
    removed, _ = _save_version(module_files, 54, {first: VALLEY})
    removal = {"record": uuid.uuid4(), "version": removed, "counted": True}
    module_files.arrange(Module.MODELS, "version_removal", removal)
    _move(module_files, first, second, third, station=RIDGE)
    versions = DatasetVersionView(module_files.owner_file(Module.MODELS))

    marks = versions.marks_for({first, second, third})

    # Version 53 holds only the photo that stays, and the removal of version 54 counts.
    assert marks == [
        DatasetVersionMark(
            dataset_version=earlier,
            evaluations=frozenset(),
            media_now_elsewhere=frozenset({second, third}),
        ),
        DatasetVersionMark(
            dataset_version=later,
            evaluations=its_evaluations,
            media_now_elsewhere=frozenset({first, second}),
        ),
    ]


def test_a_second_move_inside_the_new_station_keeps_the_mark_of_the_older_version_alone(
    module_files: ModuleFiles,
) -> None:
    photo, neighbour = MediaId(uuid.UUID(int=21)), MediaId(uuid.UUID(int=22))
    # The neighbour stands at the new station all along, so the mark depends on the station that the
    # version saved for the photo itself.
    before, _ = _save_version(module_files, 51, {photo: VALLEY, neighbour: RIDGE})
    _move(module_files, photo, station=RIDGE)
    _save_version(module_files, 52, {photo: RIDGE, neighbour: RIDGE})
    _move(module_files, photo, station=RIDGE, recorded_at=START + dt.timedelta(days=1))
    versions = DatasetVersionView(module_files.owner_file(Module.MODELS))

    marks = versions.marks_for({photo})

    # The version saved between the moves found the photo at the station where it stands today.
    assert marks == [
        DatasetVersionMark(
            dataset_version=before,
            evaluations=frozenset(),
            media_now_elsewhere=frozenset({photo}),
        )
    ]


def test_moved_media_that_no_version_holds_mark_nothing(module_files: ModuleFiles) -> None:
    held, unheld = MediaId(uuid.UUID(int=21)), MediaId(uuid.UUID(int=22))
    _save_version(module_files, 51, {held: VALLEY}, evaluations=1)
    _move(module_files, held, unheld, station=RIDGE)
    versions = DatasetVersionView(module_files.owner_file(Module.MODELS))

    assert not versions.marks_for({unheld})
