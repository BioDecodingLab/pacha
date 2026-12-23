"""Each new answer waits for the folder that its field's readers admit (UC-43 V5.2, V7.4; D-955).

The rule reads the readers from a fake of Annotation's ``FieldView``, so each test sets the one
thing that decides: who may read the answer's field on this computer. A record that is no answer
goes to the rule of record types, as the running core composes it (D-354).
``every_member_reads`` reads the same readers for the file of a person's unsent answers (D-993).
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import pytest

from pacha.local_api.core import folder_rule_of
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind
from pacha.shared_kernel.identifiers import ObservationFieldId, ObservationId
from pacha.shared_kernel.records import Record
from pacha.synchronisation.exchange_sources import folders_in
from pacha.synchronisation.restricted_fields import (
    ANSWER,
    BEHAVIOUR_SPAN,
    AnswerFolderRule,
    every_member_reads,
)
from tests.support.records import sample_record
from tests.support.synchronisation import FakeFieldReaders

if TYPE_CHECKING:
    from pacha.shared_kernel.dtos import SharedFolder

_FOLDERS: Final = folders_in("Shared drive/PACHA · Invented Páramo Group")
_FIELD: Final = ObservationFieldId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182"))
_ANSWER: Final = ObservationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607183"))


@dataclass
class _FakeAnsweredFields(FakeFieldReaders):
    """The fake of ``FieldView`` that also knows the field of each answer.

    Attributes:
        answers: The field of each answer that this computer holds; any other answer is unknown.
    """

    answers: dict[ObservationId, ObservationFieldId] = field(default_factory=dict)

    def field_of(self, answer: ObservationId) -> ObservationFieldId | None:
        """Give an answer's field, or None for an answer that this computer does not hold.

        Args:
            answer: The answer that a behaviour span names.

        Returns:
            The field that the test set.
        """
        return self.answers.get(answer)


def _rule(readers: FakeFieldReaders) -> AnswerFolderRule:
    return AnswerFolderRule(_FOLDERS, readers, folder_rule_of(_FOLDERS))


def _answer(body: "dict[str, object]") -> Record:
    return sample_record(record_type=ANSWER).model_copy(update={"body": body})


def _span(body: "dict[str, object]") -> Record:
    return sample_record(record_type=BEHAVIOUR_SPAN).model_copy(update={"body": body})


@pytest.mark.parametrize(
    ("readers", "kind"),
    [
        (FieldReaders.COORDINATORS_ONLY, FolderKind.COORDINATORS_FOLDER),
        (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS, FolderKind.THIRD_FOLDER),
        (FieldReaders.EVERY_MEMBER, FolderKind.SHARED_FOLDER),
    ],
)
def test_an_answer_waits_for_the_folder_that_its_field_s_readers_admit(
    readers: FieldReaders, kind: FolderKind
) -> None:
    rule = _rule(FakeFieldReaders({_FIELD: readers}))

    folder = rule.folder_of(_answer({"field": str(_FIELD), "values": []}))

    assert folder == _FOLDERS[kind]


def test_an_answer_to_a_field_that_this_computer_does_not_hold_goes_to_the_shared_folder() -> None:
    # No mark of the field reached this computer, so nothing keeps the answer from every member.
    rule = _rule(FakeFieldReaders())

    folder = rule.folder_of(_answer({"field": str(_FIELD)}))

    assert folder == _FOLDERS[FolderKind.SHARED_FOLDER]


@pytest.mark.parametrize("record_type", ["BackupPassword", "Person"])
def test_a_record_that_is_no_answer_goes_where_its_type_sends_it(record_type: str) -> None:
    # Even a body that names a restricted field leaves the decision to the type rule.
    rule = _rule(FakeFieldReaders({_FIELD: FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS}))
    record = sample_record(record_type=record_type).model_copy(
        update={"body": {"field": str(_FIELD)}}
    )

    folder = rule.folder_of(record)

    assert folder == folder_rule_of(_FOLDERS).folder_of(record)


@pytest.mark.parametrize("named", [None, 7, "not a field"])
def test_an_answer_that_names_no_field_goes_where_its_type_sends_it(named: object) -> None:
    rule = _rule(FakeFieldReaders({_FIELD: FieldReaders.COORDINATORS_ONLY}))

    folder = rule.folder_of(_answer({"field": named}))

    assert folder == _FOLDERS[FolderKind.SHARED_FOLDER]


def test_the_rule_refuses_folders_without_the_third_folder() -> None:
    two: dict[FolderKind, SharedFolder] = {
        kind: each for kind, each in _FOLDERS.items() if kind is not FolderKind.THIRD_FOLDER
    }

    with pytest.raises(ValueError, match="ThirdFolder"):
        AnswerFolderRule(two, FakeFieldReaders(), folder_rule_of(two))


def test_the_rule_keeps_its_folders_when_the_caller_changes_its_own_mapping() -> None:
    folders: dict[FolderKind, SharedFolder] = dict(_FOLDERS)
    rule = AnswerFolderRule(
        folders,
        FakeFieldReaders({_FIELD: FieldReaders.COORDINATORS_ONLY}),
        folder_rule_of(_FOLDERS),
    )
    folders[FolderKind.COORDINATORS_FOLDER] = _FOLDERS[FolderKind.SHARED_FOLDER]

    folder = rule.folder_of(_answer({"field": str(_FIELD)}))

    assert folder == _FOLDERS[FolderKind.COORDINATORS_FOLDER]


@pytest.mark.parametrize(
    ("readers", "expected"),
    [
        ({_FIELD: FieldReaders.EVERY_MEMBER}, True),
        ({_FIELD: FieldReaders.COORDINATORS_ONLY}, False),
        # Experts and specialists read the field, and other members still do not (D-955).
        ({_FIELD: FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS}, False),
        # A deletion that arrived erased the field's row, and the field may have been restricted.
        ({}, False),
    ],
)
def test_every_member_reads_an_answer_and_its_span_only_while_the_field_is_known_to_be_open(
    readers: dict[ObservationFieldId, FieldReaders], *, expected: bool
) -> None:
    fields = _FakeAnsweredFields(readers, {_ANSWER: _FIELD})
    answer = _answer({"field": str(_FIELD), "values": []})
    span = _span({"observation": str(_ANSWER)})

    assert every_member_reads(answer, fields) is expected
    assert every_member_reads(span, fields) is expected


@pytest.mark.parametrize(
    "given",
    [
        pytest.param(lambda: _answer({"field": "not a field"}), id="an answer without its field"),
        pytest.param(lambda: _span({}), id="a span without its answer"),
        pytest.param(lambda: _span({"observation": str(uuid.uuid4())}), id="an unknown answer"),
    ],
)
def test_a_record_whose_field_cannot_be_known_is_not_for_every_member(
    given: Callable[[], Record],
) -> None:
    fields = _FakeAnsweredFields({_FIELD: FieldReaders.EVERY_MEMBER}, {_ANSWER: _FIELD})

    assert not every_member_reads(given(), fields)
