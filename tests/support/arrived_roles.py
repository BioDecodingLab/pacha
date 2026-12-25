"""Arrange who held a role when a record arrived, in Synchronisation's own file.

``PeopleView.with_role_on_arrival`` counts a grant from the arrival of its record, so a row of the
grant alone names nobody (D-694, D-1091). The helper writes the rows that Synchronisation keeps
once the records arrived: the person's record, the grant's record and the grant.
"""

import json

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Verdict
from tests.support.bus import stamp_at
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row


def _arrive(
    files: ModuleFiles, kind: str, minute: int, supersedes: str | None = None, **body: object
) -> str:
    (record,) = files.arrange(
        Module.SYNCHRONISATION,
        "record",
        {
            "type": kind,
            "verdict": Verdict.COUNTS,
            "arrived_at": stamp_at(minute),
            "superseded_record": supersedes,
            "body": json.dumps({key: str(value) for key, value in body.items()}),
        },
    )
    return record


def arrange_role_on_arrival(
    files: ModuleFiles,
    organisation: str,
    person: PersonId,
    role: Role,
    *,
    removed_at_minute: int | None = None,
) -> None:
    """Write a person of an organisation whose grant arrived at minute 2, as its handler does.

    Args:
        files: The files of the test.
        organisation: The identifier of the organisation's row.
        person: The person.
        role: The role that the grant gives.
        removed_at_minute: When the removal of the role arrived, or None while the person holds it.
    """
    _arrive(files, "Person", 1, person=person, organisation=organisation)
    grant = _arrive(files, "RoleGrant", 2)
    removed_at = None if removed_at_minute is None else stamp_at(removed_at_minute)
    if removed_at_minute is not None:
        _arrive(files, "RoleGrant", removed_at_minute, grant, removed_at=removed_at)
    files.arrange(
        Module.SYNCHRONISATION,
        "role_grant",
        {**grant_row(person, role), "id": grant, "removed_at": removed_at},
    )
