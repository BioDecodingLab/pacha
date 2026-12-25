"""The core answers whom each notice goes to from the files of the modules that know.

Each test arranges the rows of one owner in its own file, as the owner's handlers write them, and
reads one answer of ``NoticeAudience`` through the views (C12 of D-1066, D-1038). The people and
the identifiers are invented (D-1082).
"""

import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.desktop_shell.audience import NoticeAudience
from pacha.local_api.notice_audience import open_audience
from pacha.shared_kernel.enumerations import AssignmentState, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import AssignmentId, BackupPlaceId, RecordId
from pacha.shared_kernel.values import ArrivalKey, ClosedAssignment, ReopenedField
from pacha.shared_kernel.views import OwnerFile, PeopleView
from tests.support.arrived_roles import arrange_role_on_arrival
from tests.support.bus import stamp_at
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.notice_audience import (
    ANNOTATOR,
    ANNOTATOR_TWO,
    COORDINATOR_ONE,
    COORDINATOR_TWO,
    ESCALATION,
    ESCALATOR,
    EXPERT,
    FIELD_ONE,
    FIELD_TWO,
    MEDIUM,
    MEDIUM_TWO,
    PLACE,
    SEQUENCE_NAME,
    SPECIALIST,
)

_RECORD: Final = RecordId(uuid.UUID(int=0xA))
_ANOTHER: Final = RecordId(uuid.UUID(int=0xB))
_BATCH_ASSIGNMENT: Final = AssignmentId(uuid.UUID(int=0xC))
_SUCCESSOR: Final = AssignmentId(uuid.UUID(int=0xD))
_ANOTHER_PLACE: Final = BackupPlaceId(uuid.UUID(int=0xE))
_AS_OF: Final = ArrivalKey(stamp_at(30), _RECORD)
_AS_OF_ANOTHER: Final = ArrivalKey(stamp_at(30), _ANOTHER)


@pytest.fixture(name="files")
def _files(tmp_path: Path) -> ModuleFiles:
    files = ModuleFiles(tmp_path)
    for owner in (Module.SYNCHRONISATION, Module.ANNOTATION, Module.MEDIA):
        files.create(owner)
    return files


@pytest.fixture(name="audience")
def _audience(files: ModuleFiles) -> Iterator[NoticeAudience]:
    people = PeopleView(OwnerFile.of(files.folder, Module.SYNCHRONISATION), FakeClock())
    with open_audience(files.folder, people) as opened:
        yield opened


def test_the_coordinators_are_those_who_held_the_role_when_the_record_arrived(
    files: ModuleFiles, audience: NoticeAudience
) -> None:
    (organisation,) = files.arrange(Module.SYNCHRONISATION, "organisation", {})
    arrange_role_on_arrival(files, organisation, COORDINATOR_ONE, Role.COORDINATOR)
    # The second one loses the role at minute 20, before the record of minute 30 arrives.
    arrange_role_on_arrival(
        files, organisation, COORDINATOR_TWO, Role.COORDINATOR, removed_at_minute=20
    )

    before = audience.coordinators(ArrivalKey(stamp_at(10), _RECORD))
    after = audience.coordinators(_AS_OF)

    assert before == {COORDINATOR_ONE, COORDINATOR_TWO}
    assert after == {COORDINATOR_ONE}


def test_an_escalation_names_the_expert_who_issued_it_and_a_batch_names_nobody(
    files: ModuleFiles, audience: NoticeAudience
) -> None:
    files.arrange(
        Module.ANNOTATION,
        "assignment",
        {"id": ESCALATION, "holder": SPECIALIST, "assigned_by": ESCALATOR},
        {"id": _BATCH_ASSIGNMENT, "holder": ANNOTATOR, "assigned_by": COORDINATOR_ONE},
    )
    files.arrange(Module.ANNOTATION, "escalation", {"id": ESCALATION})

    assert audience.escalating_expert(ESCALATION) == ESCALATOR
    assert audience.escalating_expert(_BATCH_ASSIGNMENT) is None


def test_a_rule_change_that_reopens_two_fields_names_the_authors_of_each(
    files: ModuleFiles, audience: NoticeAudience
) -> None:
    files.arrange(
        Module.ANNOTATION,
        "reopened_field",
        {
            "record": _RECORD,
            "field_of_a_sequence": FIELD_TWO,
            "authors": json.dumps([str(ANNOTATOR_TWO)]),
        },
        {
            "record": _RECORD,
            "field_of_a_sequence": FIELD_ONE,
            "authors": json.dumps([str(EXPERT), str(ANNOTATOR)]),
        },
    )

    assert audience.reopened_fields(_AS_OF) == (
        ReopenedField(FIELD_ONE, frozenset({ANNOTATOR, EXPERT})),
        ReopenedField(FIELD_TWO, frozenset({ANNOTATOR_TWO})),
    )
    assert audience.reopened_fields(_AS_OF_ANOTHER) == ()


def test_a_reassigned_batch_assignment_names_both_holders_and_neither_an_expert_nor_a_field(
    files: ModuleFiles, audience: NoticeAudience
) -> None:
    files.arrange(
        Module.ANNOTATION,
        "assignment",
        {"id": _BATCH_ASSIGNMENT, "holder": ANNOTATOR, "assigned_by": ANNOTATOR},
        {"id": _SUCCESSOR, "holder": EXPERT, "assigned_by": COORDINATOR_ONE},
    )
    files.arrange(
        Module.ANNOTATION,
        "assignment_closing",
        {"id": _RECORD, "assignment": _BATCH_ASSIGNMENT, "fields_left": "[]"},
    )
    files.arrange(Module.ANNOTATION, "reassignment", {"id": _RECORD, "replacement": _SUCCESSOR})

    assert audience.closed_by(_RECORD) == ClosedAssignment(
        assignment=_BATCH_ASSIGNMENT,
        holder=ANNOTATOR,
        escalating_expert=None,
        fields=(),
        successor=_SUCCESSOR,
        successor_holder=EXPERT,
        successor_fields=(),
    )
    assert audience.closed_by(_ANOTHER) is None


def test_a_cancelled_batch_assignment_names_its_holder_and_no_expert(
    files: ModuleFiles, audience: NoticeAudience
) -> None:
    files.arrange(
        Module.ANNOTATION,
        "assignment",
        {"id": ESCALATION, "holder": ANNOTATOR, "assigned_by": COORDINATOR_ONE},
    )
    files.arrange(
        Module.ANNOTATION,
        "assignment_closing",
        {"id": _RECORD, "assignment": ESCALATION, "fields_left": None},
    )

    assert audience.closed_by(_RECORD) == ClosedAssignment(
        assignment=ESCALATION,
        holder=ANNOTATOR,
        escalating_expert=None,
        fields=(),
        successor=None,
        successor_holder=None,
    )


def test_a_record_that_settles_two_escalations_names_the_holder_and_the_expert_of_each(
    files: ModuleFiles, audience: NoticeAudience
) -> None:
    files.arrange(
        Module.ANNOTATION,
        "assignment",
        {
            "id": ESCALATION,
            "holder": SPECIALIST,
            "assigned_by": ESCALATOR,
            "state": AssignmentState.COMPLETE,
        },
        {
            "id": _SUCCESSOR,
            "holder": EXPERT,
            "assigned_by": SPECIALIST,
            "state": AssignmentState.COMPLETE,
        },
    )
    files.arrange(
        Module.ANNOTATION,
        "escalation",
        {"id": ESCALATION, "settled_by": _RECORD},
        {"id": _SUCCESSOR, "settled_by": _RECORD},
    )

    # Every computer lists them in the order of their identifiers.
    assert audience.settled_escalations(_AS_OF) == (
        ClosedAssignment(_SUCCESSOR, EXPERT, SPECIALIST),
        ClosedAssignment(ESCALATION, SPECIALIST, ESCALATOR),
    )
    assert audience.settled_escalations(_AS_OF_ANOTHER) == ()


def test_a_medium_in_repair_carries_the_code_noted_for_the_record(
    files: ModuleFiles, audience: NoticeAudience
) -> None:
    files.arrange(
        Module.MEDIA,
        "medium_in_repair",
        {"record": _ANOTHER, "medium": MEDIUM, "sequence_code": "ST07_R2-0134"},
        {"record": _RECORD, "medium": MEDIUM, "sequence_code": SEQUENCE_NAME},
    )

    # The medium went to repair twice, and each record keeps the code of its own arrival (D-1091).
    assert audience.medium_name(MEDIUM, _AS_OF) == SEQUENCE_NAME
    assert audience.medium_name(MEDIUM, _AS_OF_ANOTHER) == "ST07_R2-0134"
    assert audience.medium_name(MEDIUM_TWO, _AS_OF) is None


def test_a_lost_place_counts_the_deployments_noted_for_the_record(
    files: ModuleFiles, audience: NoticeAudience
) -> None:
    files.arrange(
        Module.MEDIA,
        "lost_backup_place",
        {"record": _ANOTHER, "backup_place": PLACE, "deployments_left": 5},
        {"record": _RECORD, "backup_place": PLACE, "deployments_left": 2},
    )

    assert audience.deployments_without_verified_copy(PLACE, _AS_OF) == 2
    assert audience.deployments_without_verified_copy(PLACE, _AS_OF_ANOTHER) == 5
    assert audience.deployments_without_verified_copy(_ANOTHER_PLACE, _AS_OF) == 0


def test_files_without_a_row_name_nobody_and_raise_nothing(audience: NoticeAudience) -> None:
    # A reaction that raised would hold back every record behind it (D-370).
    assert audience.coordinators(_AS_OF) == frozenset()
    assert audience.escalating_expert(ESCALATION) is None
    assert audience.closed_by(_RECORD) is None
    assert audience.settled_escalations(_AS_OF) == ()
    assert audience.reopened_fields(_AS_OF) == ()
    assert audience.medium_name(MEDIUM, _AS_OF) is None
    assert audience.deployments_without_verified_copy(PLACE, _AS_OF) == 0
