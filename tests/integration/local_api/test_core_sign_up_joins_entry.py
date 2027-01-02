"""Two coordinators and an annotator on a network drive, each at a running core of their own.

Rut founds the organisation and records Selma, a coordinator, and Lidia, an annotator. Both sign
up, and a drive has no accounts, so each of them exists twice until Rut says which entry she is
(UC-44 E2.4, D-812, D-1114). Every act goes through the local API, and every record and person file
travels through the drive. Every person, name and contact is invented.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.local_api.__main__ import LOG_FILE
from pacha.shared_kernel import dtos
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import OwnerFile
from pacha.synchronisation.domain import COORDINATORS_FOLDER, PEOPLE_FOLDER
from pacha.synchronisation.store import MembershipRows
from tests.support.core_lock import core_files_unlocked
from tests.support.organisation_members import (
    NOTARY_LISTINGS,
    Member,
    found_organisation,
    organisation_folder,
    sign_up,
)
from tests.support.people import grant_of, no_changes
from tests.support.running_cores import Refused, playing

_SELMA: Final = "Selma Invented"
_LIDIA: Final = "Lidia Invented"
_CONTACTS: Final[Mapping[str, str]] = {
    _SELMA: "selma.invented@example.org",
    _LIDIA: "lidia.invented@example.org",
}


@dataclass(frozen=True, slots=True)
class _Shown:
    """What one computer holds of a person who signed up or whom Rut recorded."""

    person: PersonId
    full_name: str | None
    contact: str | None
    roles: tuple[Role, ...]


def _shown_at(member: Member, full_name: str) -> list[_Shown]:
    """Read each person of a full name from the rows of a member's computer."""
    folder = member.computer.folder
    with (
        core_files_unlocked(folder),
        OwnerFile.of(folder, Module.SYNCHRONISATION).reading() as rows,
    ):
        people = MembershipRows(rows).people()
    return [
        _Shown(
            one.id,
            one.full_name,
            one.contact,
            tuple(sorted(grant.role for grant in one.role_grants)),
        )
        for one in people
        if one.full_name == full_name
    ]


def _record(rut: Member, full_name: str, role: Role) -> PersonId:
    """Record a person as Rut does in «Personas», and give the entry (UC-36 main-create)."""
    data = dtos.PersonData(
        full_name=full_name,
        contact=_CONTACTS[full_name],
        roles=frozenset({role}),
        specialty=frozenset(),
    )
    rut.call("create_person", coordinator=rut.person, person=data)
    (entry,) = _shown_at(rut, full_name)
    return entry.person


def _joining(entry: PersonId, role: Role) -> dtos.PersonChanges:
    made = {**no_changes(), "roles_to_grant": (grant_of(role),), "recorded_as": entry}
    return dtos.PersonChanges.model_validate(made)


def _join(rut: Member, newcomer: Member, entry: PersonId, role: Role) -> None:
    """Join a sign-up that Rut's computer received to her entry, and stamp the newcomer's key."""
    changes = _joining(entry, role)
    rut.call("update_person", coordinator=rut.person, person=newcomer.person, changes=changes)
    office, hers = rut.call("get_signed_in_person"), newcomer.call("get_signed_in_person")
    assert isinstance(office, dtos.SignedInPerson)
    assert isinstance(hers, dtos.SignedInPerson)
    rut.call(
        "countersign_key_registration",
        coordinator_computer=office.this_computer,
        computer_key=hers.this_computer,
    )


def test_every_computer_shows_a_recorded_person_once_after_the_coordinator_joins_her(
    tmp_path: Path,
) -> None:
    drive = organisation_folder(tmp_path)
    with playing(tmp_path, listings=NOTARY_LISTINGS, ticks=False) as computers:
        rut = found_organisation(computers)
        recorded_selma = _record(rut, _SELMA, Role.COORDINATOR)
        recorded_lidia = _record(rut, _LIDIA, Role.ANNOTATOR)
        rut.synchronise()
        selma = sign_up(computers.start("selma"), _SELMA, drive)
        rut.synchronise()
        _join(rut, selma, recorded_selma, Role.COORDINATOR)
        rut.synchronise()
        selma.synchronise()
        lidia = sign_up(computers.start("lidia"), _LIDIA, drive)
        rut.synchronise()
        selma.synchronise()

        # The same full name joins nobody: both coordinators see two people (UC-44 E3).
        twice = {recorded_lidia, lidia.person}
        assert {one.person for one in _shown_at(rut, _LIDIA)} == twice
        assert {one.person for one in _shown_at(selma, _LIDIA)} == twice

        _join(rut, lidia, recorded_lidia, Role.ANNOTATOR)
        for member in (rut, selma, lidia):
            member.synchronise()

        contact = _CONTACTS[_LIDIA]
        annotator = (Role.ANNOTATOR,)
        known = [_Shown(lidia.person, _LIDIA, contact, annotator)]
        assert _shown_at(rut, _LIDIA) == known
        assert _shown_at(selma, _LIDIA) == known
        # Her own computer reads no file of the coordinators' folder (D-770).
        assert _shown_at(lidia, _LIDIA) == [_Shown(lidia.person, _LIDIA, None, annotator)]

        # An annotator joins nobody, whatever entry she names (D-190).
        with pytest.raises(Refused, match="ActOutsideRole"):
            lidia.call(
                "update_person",
                coordinator=lidia.person,
                person=lidia.person,
                changes=_joining(recorded_selma, Role.COORDINATOR),
            )
        _assert_no_contact_leaves_the_coordinators_folder(tmp_path, (rut, selma, lidia))


def _assert_no_contact_leaves_the_coordinators_folder(
    folder: Path, members: tuple[Member, ...]
) -> None:
    """Scan the drive's files, the log of each core and each notice for a contact (D-770)."""
    drive = organisation_folder(folder)
    people = drive / COORDINATORS_FOLDER / PEOPLE_FOLDER
    files = [path for path in drive.rglob("*") if path.is_file()]
    assert any(path.is_relative_to(people) for path in files)
    texts = {
        str(path): path.read_text(encoding="utf-8")
        for path in files
        if not path.is_relative_to(people)
    }
    for member in members:
        data = member.computer.folder
        log = (data / LOG_FILE).read_text(encoding="utf-8")
        # An empty log would mean that the core writes elsewhere, and the scan would prove nothing.
        assert log
        texts[f"the log of {member.computer.name}"] = log
        with (
            core_files_unlocked(data),
            OwnerFile.of(data, Module.DESKTOP_SHELL).reading() as rows,
        ):
            notices = rows.execute('SELECT * FROM "notice"').fetchall()
        texts[member.computer.name] = json.dumps(notices, default=str)
    holding = [
        name for name, text in texts.items() if any(one in text for one in _CONTACTS.values())
    ]
    assert holding == []
