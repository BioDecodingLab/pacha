"""The founding queries read the rows of the module's own SQLite file, as the file keeps them.

The test arranges the rows of an organisation that another computer founded, closes the file,
opens it again from disk and calls the queries, so only what the file holds can answer. The
join code then carries the fingerprint of the founding record and the client of the newest
client record, as UC-46 V3.2 asks (D-772, D-1057, D-1119).
"""

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import ClientAudience, InterfaceLanguage
from pacha.shared_kernel.identifiers import (
    ClientId,
    ComputerId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation import records
from pacha.synchronisation.domain import LocalSettings, read_join_code
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.service import Collaborators, Synchronisation
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.waiting_records import ThisComputersWaiting
from tests.support.bus import History, Waiting
from tests.support.clock import FakeClock
from tests.support.founding import (
    PLACE,
    SHARED,
    FakeActivity,
    FakeLateWork,
    FakeOpenAssignments,
    NoChangedFields,
    NoExchange,
    access,
)
from tests.support.secret_stores import FakeComputerKeyStore
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.synchronisation import FakeCloudStore, FakeDiskLock, FakeInterfaceLocale

ORGANISATION = OrganisationId(UUID(int=10))
FOUNDER = PersonId(UUID(int=11))
NAME = "Reserva Invented"
FOUNDING = RecordId(UUID(int=1))
REPLACEMENT = RecordId(UUID(int=2))
FINGERPRINT = Fingerprint("ef" * 32)
FIRST_KEY = ComputerKeyId("ab" * 32)
SPARE_KEY = ComputerKeyId("cd" * 32)
FIRST_CLIENT = ClientId("first.apps.example.org")
SECOND_CLIENT = ClientId("second.apps.example.org")
SECRET = "an invented secret"  # noqa: S105  # An invented value for a fake client.


def _arrange_rows(folder: Path) -> None:
    """Write the rows that the records of a founded organisation give, and close the file."""
    with open_own_file(folder) as own, own.transaction() as connection:
        rows = MembershipRows(connection)
        rows.put_organisation(records.OrganisationBody(organisation=ORGANISATION, name=NAME))
        rows.put_person(
            records.PersonBody(
                person=FOUNDER,
                organisation=ORGANISATION,
                display_name="Fundadora",
                language=InterfaceLanguage.SPANISH,
            )
        )
        rows.put_founding(
            FOUNDING,
            records.FoundingBody(
                organisation=ORGANISATION,
                coordinator=FOUNDER,
                computer=ComputerId(UUID(int=12)),
                computer_key=FIRST_KEY,
                computer_public_key="01" * 32,
                spare_key=SPARE_KEY,
                spare_public_key="02" * 32,
                join_code=True,
                client=records.ClientFacts(
                    client_id=FIRST_CLIENT, secret_expiry=None, audience=ClientAudience.EXTERNAL
                ),
            ),
            FINGERPRINT,
        )


def _replace_client(folder: Path) -> None:
    with open_own_file(folder) as own, own.transaction() as connection:
        MembershipRows(connection).put_client_record(
            REPLACEMENT,
            records.ClientRecordBody(
                organisation=ORGANISATION,
                client=records.ClientFacts(
                    client_id=SECOND_CLIENT,
                    secret_expiry=dt.date(2030, 10, 2),
                    audience=ClientAudience.EXTERNAL,
                ),
            ),
        )


@contextmanager
def _service(folder: Path, secrets: FakeComputerKeyStore) -> Iterator[Synchronisation]:
    """Open the file again from disk and compose the service over it and the fakes."""
    with open_own_file(folder) as own, RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED)) as out:
        bus = RecordBus(History(), Waiting(History()))
        collaborators = Collaborators(
            storage=ScriptedStorage(FakeCloudStore(), ConsoleScript()),
            secrets=secrets,
            clock=FakeClock(),
            settings=LocalSettings(FakeInterfaceLocale("en_US")),
            outbox=out,
            bus=bus,
            assignments=FakeOpenAssignments(),
            disk_lock=FakeDiskLock(),
            exchange=NoExchange(),
            activity=FakeActivity(),
            waiting=ThisComputersWaiting(own, out, FolderList((SHARED,))),
            annotation=FakeLateWork(),
            people_read=SeenVersions.following(bus),
            fields=NoChangedFields(),
        )
        yield Synchronisation(own, collaborators)


def test_the_summary_and_the_join_code_read_the_rows_that_the_file_keeps(tmp_path: Path) -> None:
    _arrange_rows(tmp_path)
    secrets = FakeComputerKeyStore()
    secrets.keep_client_secret(FIRST_CLIENT, SECRET)

    with _service(tmp_path, secrets) as service:
        summary = service.get_founding_summary(access(), PLACE, NAME)
        code = service.get_join_code(FOUNDER)

    assert summary.organisation_name == NAME
    assert summary.folder_name == f"PACHA · {NAME}"
    assert summary.first_trusted_key == FIRST_KEY
    assert summary.join_code == code
    assert read_join_code(code).client_id == FIRST_CLIENT
    assert read_join_code(code).secret == SECRET
    assert read_join_code(code).founding_fingerprint == FINGERPRINT


def test_the_code_follows_the_newest_client_record_in_the_file(tmp_path: Path) -> None:
    _arrange_rows(tmp_path)
    _replace_client(tmp_path)
    secrets = FakeComputerKeyStore()
    secrets.keep_client_secret(SECOND_CLIENT, "a renewed secret")

    with _service(tmp_path, secrets) as service:
        content = read_join_code(service.get_join_code(FOUNDER))

    assert content.client_id == SECOND_CLIENT
    assert content.secret == "a renewed secret"  # noqa: S105  # An invented value.
    assert content.founding_fingerprint == FINGERPRINT
