"""Each new answer waits for the folder that its field's readers admit (UC-43 V5.2, V7.4; D-955).

The rule reads the readers from a fake of Annotation's ``FieldView``, so each test sets the one
thing that decides: who may read the answer's field on this computer. A record that is no answer
goes to the rule of record types, as the running core composes it (D-354).
"""

import uuid
from typing import TYPE_CHECKING, Final

import pytest

from pacha.local_api.core import folder_rule_of
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.records import Record
from pacha.synchronisation.exchange_sources import folders_in
from pacha.synchronisation.restricted_fields import ANSWER, AnswerFolderRule
from tests.support.records import sample_record
from tests.support.synchronisation import FakeFieldReaders

if TYPE_CHECKING:
    from pacha.shared_kernel.dtos import SharedFolder

_FOLDERS: Final = folders_in("Shared drive/PACHA · Invented Páramo Group")
_FIELD: Final = ObservationFieldId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182"))


def _rule(readers: FakeFieldReaders) -> AnswerFolderRule:
    return AnswerFolderRule(_FOLDERS, readers, folder_rule_of(_FOLDERS))


def _answer(body: "dict[str, object]") -> Record:
    return sample_record(record_type=ANSWER).model_copy(update={"body": body})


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
