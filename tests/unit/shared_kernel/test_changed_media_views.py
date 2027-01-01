"""Unit tests of what the owners' views tell Media about a card that changed after its import.

Media names the people who answered a sequence that a repeated import changed (UC-14 V1.4), and it
warns when a move ends at a protected station (UC-14 V3.2). Each test arranges the rows of the
owner's file as the owner's subscriber writes them, and reads them back through the kernel's views
(D-1038, D-1057).
"""

import uuid
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import AnswerState
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import DeploymentId, PersonId, SequenceId
from pacha.shared_kernel.views import ObservationView, StationView
from tests.support.clock import START
from tests.support.module_files import ModuleFiles

SEQUENCE: Final = SequenceId(uuid.UUID(int=1))
ANOTHER: Final = SequenceId(uuid.UUID(int=2))
FIRST: Final = PersonId(uuid.UUID(int=11))
SECOND: Final = PersonId(uuid.UUID(int=12))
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
