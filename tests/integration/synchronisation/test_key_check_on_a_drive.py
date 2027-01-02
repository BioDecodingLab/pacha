"""The check of the new computer keys on a network drive, which names the writer of no file.

Greta coordinates, and Félix and Nora sign up; all are invented. Only a role that a coordinator gave
to a sign-up confirms its key there (UC-44 E3, D-1003).
"""

import datetime as dt
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import Role, StorageKind
from pacha.synchronisation import records
from tests.support.membership import grant, put
from tests.support.named_writers import KeyOffice, counted, key_office

_STAMPED = [records.COUNTERSIGNATURE]


@pytest.fixture
def drive_office(tmp_path: Path) -> Iterator[KeyOffice]:
    with key_office(tmp_path, StorageKind.NETWORK_DRIVE) as opened:
        yield opened


def test_a_first_key_on_a_drive_counts_once_a_coordinator_gives_the_sign_up_a_role(
    drive_office: KeyOffice,
) -> None:
    felix = drive_office.sign_up("felix")
    drive_office.synchronise(drive_office.greta)
    before = drive_office.answers_about(felix.key)

    grant(drive_office.greta, felix.author, Role.ANNOTATOR, drive_office.world.clock.now())
    drive_office.synchronise(drive_office.greta, drive_office.greta)

    assert before == []
    assert drive_office.answers_about(felix.key) == _STAMPED
    assert drive_office.storage.asked == []


def test_a_role_that_still_waits_for_its_stamps_confirms_no_sign_up_on_a_drive(
    drive_office: KeyOffice,
) -> None:
    felix = drive_office.sign_up("felix")
    drive_office.synchronise(drive_office.greta)
    drive_office.world.silence_notaries()

    grant(drive_office.greta, felix.author, Role.ANNOTATOR, drive_office.world.clock.now())
    drive_office.synchronise(drive_office.greta, drive_office.greta)

    assert drive_office.answers_about(felix.key) == []


def test_a_role_that_an_annotator_gave_confirms_no_sign_up_on_a_drive(
    drive_office: KeyOffice,
) -> None:
    # Mía annotates, so her grant arrives and does not count. Greta's own grant still waits.
    office = drive_office
    felix = office.sign_up("felix")
    grant(office.mia, felix.author, Role.ANNOTATOR, office.world.clock.now())
    office.synchronise(office.mia, office.greta)
    office.world.silence_notaries()

    grant(office.greta, felix.author, Role.ANNOTATOR, office.world.clock.now())
    office.synchronise(office.greta)

    arrived = [item.record for item in office.greta.arrived() if item.record.key == office.mia.key]
    assert records.ROLE_GRANT in {record.type for record in arrived}
    assert records.ROLE_GRANT not in counted(office.greta, office.mia)
    assert office.answers_about(felix.key) == []


def test_a_role_that_ended_confirms_no_sign_up_on_a_drive(drive_office: KeyOffice) -> None:
    office = drive_office
    felix = office.sign_up("felix")
    office.synchronise(office.greta)

    # The role holds for one minute, and Greta's computer reads it back after ten.
    now = office.world.clock.now()
    ended = {
        "person": str(felix.author),
        "role": Role.ANNOTATOR.value,
        "valid_from": now.isoformat(),
        "valid_to": (now + dt.timedelta(minutes=1)).isoformat(),
    }
    put(office.greta, records.ROLE_GRANT, {**ended})
    office.synchronise(office.greta, office.greta)

    assert records.ROLE_GRANT in counted(office.greta, office.greta)[-1:]
    assert office.answers_about(felix.key) == []


def test_a_later_key_on_a_drive_waits(drive_office: KeyOffice) -> None:
    felix = drive_office.sign_up("felix")
    grant(drive_office.greta, felix.author, Role.ANNOTATOR, drive_office.world.clock.now())
    drive_office.synchronise(drive_office.greta, drive_office.greta)

    second = drive_office.add_computer("felix-second")
    drive_office.synchronise(drive_office.greta, drive_office.greta)

    assert drive_office.answers_about(second.key) == []


def test_a_role_that_came_with_a_coordinator_s_own_record_confirms_no_key_on_a_drive(
    drive_office: KeyOffice,
) -> None:
    # Greta recorded Nora with her role, and somebody else signs up as Nora on the drive.
    drive_office.record_person("nora")
    forged = drive_office.sign_up("nora")
    forged.append(3)

    drive_office.synchronise(forged, drive_office.greta, drive_office.mia)

    assert drive_office.answers_about(forged.key) == []
    assert counted(drive_office.mia, forged) == []
