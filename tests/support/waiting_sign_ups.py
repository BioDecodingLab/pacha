"""Sign-ups that wait on a coordinator's computer, in an organisation on a network drive.

A newcomer's first record file carries the registration of her key and her ``Person`` record, and
it waits on every other computer until a coordinator confirms her (UC-44 E2.4, D-1003). These
helpers write such a file with the core's own writer, stamp it as two notaries do, and keep it as
the exchange keeps a file that waits for its key. Every person and notary is invented.
"""

import datetime as dt
import uuid
from dataclasses import dataclass, replace
from typing import Final

from pacha.shared_kernel.enumerations import InterfaceLanguage
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import OrganisationId, PersonId
from pacha.shared_kernel.record_files import WrittenRecordFile
from pacha.shared_kernel.records import Record
from pacha.synchronisation.domain import ComputerKey
from pacha.synchronisation.file_parts import with_stamps
from pacha.synchronisation.records import PERSON, PersonBody, RecordMaker
from pacha.synchronisation.stamps import encode_stamp
from tests.support.clock import START, FakeClock
from tests.support.key_registrations import keep_waiting, record_file_of
from tests.support.record_check import ORGANISATION
from tests.support.synchronisation import FakeNotary

MATEO: Final = PersonId(uuid.UUID("7b1f0c5e-2d3a-4f68-8a9b-1c2d3e4f5a6b"))
NADIA: Final = PersonId(uuid.UUID("9c2e1d6f-3e4b-4a79-9bac-2d3e4f5a6b7c"))

_NOTARIES: Final = ("North notary", "South notary")


@dataclass(frozen=True)
class SignUp:
    """One sign-up on a new computer.

    Attributes:
        key: The new computer's key.
        record: The ``Person`` record that the newcomer wrote about herself.
        file: The first record file of the key, which carries both her records.
    """

    key: ComputerKey
    record: Record
    file: WrittenRecordFile

    def stamped(self, *minutes: int) -> WrittenRecordFile:
        """Give the file with one stamp for each minute, of a different notary each.

        Args:
            minutes: The minute of each stamp, counted from the fake clock's start; two at most.

        Returns:
            The file, whose fingerprint stays the same (D-371).
        """
        stamps = [
            FakeNotary(name, FakeClock(START + dt.timedelta(minutes=minute)))
            for name, minute in zip(_NOTARIES, minutes, strict=False)
        ]
        answers = [notary.stamp_fingerprint(self.file.fingerprint) for notary in stamps]
        content = with_stamps(self.file.content, [encode_stamp(answer) for answer in answers])
        return replace(self.file, content=content)

    def wait_in(self, own: OwnFile, *minutes: int, name: str | None = None) -> None:
        """Keep the file, stamped at each minute, among those of a computer that wait for a key.

        Args:
            own: The computer's Synchronisation file.
            minutes: The minute of each stamp; none for a file without stamps.
            name: The file's name, as ``keep_waiting`` takes it.
        """
        keep_waiting(own, self.key, self.stamped(*minutes), FakeClock(), name=name)


def sign_up_of(
    person: PersonId,
    *,
    display_name: str = "Mateo R.",
    organisation: OrganisationId = ORGANISATION,
    folder: str = "shared-folder",
) -> SignUp:
    """Sign a person up on a new computer, as PACHA does for a member who joins with the code.

    Args:
        person: The person whom the registration and the ``Person`` record name.
        display_name: Her display name.
        organisation: The organisation that she joins.
        folder: The folder that the file's first line names.

    Returns:
        The sign-up, with its file.
    """
    clock = FakeClock()
    key = ComputerKey.create(person, clock=clock)
    maker = RecordMaker(clock, key.computer_key)
    body = PersonBody(
        person=person,
        organisation=organisation,
        display_name=display_name,
        language=InterfaceLanguage.SPANISH,
    )
    record = maker.make(PERSON, body, author=person)
    file = record_file_of(
        key, [key.record_of(maker), record], organisation=organisation, folder=folder
    )
    return SignUp(key, record, file)
