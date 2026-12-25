"""The record files that a founder's computer sends into her organisation's shared folder.

A person who signs up reads the organisation's founding and its commitment from these files before
any record reaches her computer (UC-44 main.2, main.3). The files carry the core's own names, lines
and signatures, so a test reads them as a real computer does (D-581, D-582).
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field

from pacha.shared_kernel.identifiers import OrganisationId
from pacha.shared_kernel.record_files import (
    FORMAT_VERSION,
    Ed25519Signer,
    FirstLine,
    WrittenRecordFile,
    write_record_file,
)
from pacha.shared_kernel.records import Record, encode_record
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.file_parts import store_path
from tests.support.clock import START
from tests.support.records import signer_for_test
from tests.support.synchronisation import FakeCloudStore


@dataclass
class FounderFiles:
    """Sends the files of a founder's first key, each after the one before it.

    The series grows with each file, so the class is no frozen value (Robust Python, Ch. 9).

    Attributes:
        cloud: The store that receives the files.
        root: The organisation's folder «PACHA · name», from the store's root.
        organisation: The organisation that each first line names.
        signer: The founder's first key; a new one by default.
        sent: The files that the founder sent, in the order of their numbers.
    """

    cloud: FakeCloudStore
    root: str
    organisation: OrganisationId
    signer: Ed25519Signer = field(default_factory=signer_for_test)
    sent: list[WrittenRecordFile] = field(default_factory=list)

    @property
    def shared_folder(self) -> str:
        """The organisation's shared folder, from the store's root."""
        return f"{self.root}/{SHARED_FOLDER}"

    def next_first_line(self) -> FirstLine:
        """Give the first line of the founder's next file.

        Returns:
            The line, which names the shared folder, the next number and the file before it.
        """
        return FirstLine(
            format=FORMAT_VERSION,
            organisation=self.organisation,
            folder=SHARED_FOLDER,
            key=self.signer.key,
            number=len(self.sent) + 1,
            previous=self.sent[-1].fingerprint if self.sent else None,
        )

    def path_of(self, number: int, *, first_in_order: bool = False) -> str:
        """Give the path of the founder's file of a number, one minute after the one before it.

        Args:
            number: The number that the name carries.
            first_in_order: True for the path of a second file of that number, which sorts before
                the founder's own.

        Returns:
            The path from the store's root, as the exchange names the file (D-582).
        """
        named = self.next_first_line().model_copy(update={"number": number})
        moment = START + dt.timedelta(minutes=number)
        uploaded = moment - dt.timedelta(seconds=1) if first_in_order else moment
        return f"{self.root}/{store_path(named, uploaded)}"

    def send(self, records: Sequence[Record]) -> str:
        """Send records as the founder's next file.

        Args:
            records: The file's records, at least one.

        Returns:
            The file's path from the store's root.
        """
        path = self.path_of(len(self.sent) + 1)
        lines = [encode_record(record) for record in records]
        written = write_record_file(self.next_first_line(), lines, self.signer)
        self.cloud.write_file(path, written.content)
        self.sent.append(written)
        return path
