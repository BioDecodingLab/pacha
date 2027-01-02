"""An expert's laptop whose answers wait when she loses her access, and a reader of their file.

``experts_laptop`` opens the real SQLite files of an invented expert, Iris, on whose laptop the
records of two coordinators arrived. ``signature_holds`` and ``opened`` read the saved file as a
stranger to PACHA's code would, from the form that the docs page describes: they use none of the
functions that write it, so a mistake in the writer cannot hide in the reader.
"""

import base64
import datetime as dt
import hashlib
import json
import uuid
from collections.abc import Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, NamedTuple

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.hpke import AEAD, KDF, KEM, Suite
from pydantic import JsonValue

from pacha.annotation.answer_records import ANSWER_RECORD_TYPES
from pacha.annotation.domain import BehaviourSpan, BehaviourSpanId
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import FieldReaders, PersonStatus, Role
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    ComputerId,
    ComputerKeyId,
    FieldValueId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PersonId,
)
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.record_files import computer_key_of
from pacha.shared_kernel.records import decode_record, encode_record, make_record
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import ComputerView, FieldView, OwnerFile
from pacha.synchronisation import records
from pacha.synchronisation.adapters.documents_folder import OsDocumentsFolder
from pacha.synchronisation.exchange_sources import FolderList, NoExtraKeys
from pacha.synchronisation.exchange_store import ArrivalHistory
from pacha.synchronisation.key_trust import TrustedKeys
from pacha.synchronisation.records import RecordMaker
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.unsent_answers import UnsentAnswerParts, UnsentAnswers
from pacha.synchronisation.waiting_records import ThisComputersWaiting
from tests.support.clock import FakeClock
from tests.support.founding import SHARED
from tests.support.key_registrations import keep_arrived_in_file
from tests.support.module_files import ModuleFiles
from tests.support.secret_stores import FakeComputerKeyStore

ORGANISATION: Final = OrganisationId(uuid.UUID("5b0c7e1d-2f3a-4c6b-8d9e-0a1b2c3d4e5f"))
SPECIES: Final = ObservationFieldId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-000000000001"))
"""The open field «Especie», which every member reads."""
HUNTING_MARK: Final = ObservationFieldId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-000000000002"))
"""The field «Marca de caza», which coordinators, experts and specialists read."""


@dataclass(frozen=True)
class Laptop:
    """A computer of an invented member, with its private signing key.

    Attributes:
        person: The member who holds the computer.
        private: The computer's private key.
        computer: The computer.
    """

    person: PersonId
    private: Ed25519PrivateKey = field(default_factory=Ed25519PrivateKey.generate)
    computer: ComputerId = field(default_factory=lambda: ComputerId(uuid.uuid4()))

    @property
    def public_key(self) -> bytes:
        """The 32 bytes of the public key."""
        return self.private.public_key().public_bytes_raw()

    @property
    def key(self) -> ComputerKeyId:
        """The key's full fingerprint."""
        return computer_key_of(self.public_key)


class Coordinators(NamedTuple):
    """The computers of the two coordinators beside Elin's first one.

    Attributes:
        ferran: The computer of Ferran, the second coordinator, whose key counts.
        elins_old: Elin's old computer, whose key she revoked.
        elins_new: Elin's new computer, whose key is countersigned and not registered here yet.
    """

    ferran: Laptop
    elins_old: Laptop
    elins_new: Laptop


def someone() -> PersonId:
    """Give a new invented person."""
    return PersonId(uuid.uuid4())


@dataclass(frozen=True)
class ExpertsLaptop:  # pylint: disable=too-many-instance-attributes  # One handle for each part of the computer.
    """Iris's laptop, over its real files.

    Attributes:
        folder: PACHA's data folder on the laptop.
        documents: Iris's Documents folder, which does not exist before the first file.
        own: Synchronisation's own file.
        outbox: The records that wait.
        secrets: The secure store, which holds the laptop's key.
        clock: The trusted clock.
        founder: The first computer of Elin, the coordinator who founded the organisation.
        iris: This laptop.
    """

    folder: Path
    documents: Path
    own: OwnFile
    outbox: RecordOutbox
    secrets: FakeComputerKeyStore
    clock: FakeClock
    founder: Laptop
    iris: Laptop

    def arrive(self, record_type: str, body: FrozenModel, *, by: Laptop) -> None:
        """Receive a record in a file that a computer signed, and write its rows.

        Args:
            record_type: The record's type.
            body: Its body.
            by: The computer that made the record and signed its file.
        """
        now = self.clock.advance(dt.timedelta(minutes=1))
        record = RecordMaker(self.clock, by.key).make(record_type, body, author=by.person)
        keep_arrived_in_file(self.own, record, by.key, arrived_at=now)
        waiting = ThisComputersWaiting(self.own, self.outbox, FolderList((SHARED,)))
        bus = RecordBus(ArrivalHistory(self.own), waiting)
        bus.subscribe(SynchronisationSubscriber(self.own).subscriber)
        bus.catch_up()

    def found(self) -> None:
        """Receive the records of the founding, which make Elin the first coordinator."""
        spare = Laptop(self.founder.person)
        body = records.FoundingBody(
            organisation=ORGANISATION,
            coordinator=self.founder.person,
            computer=self.founder.computer,
            computer_key=self.founder.key,
            computer_public_key=self.founder.public_key.hex(),
            spare_key=spare.key,
            spare_public_key=spare.public_key.hex(),
            join_code=False,
            client=None,
        )
        self.arrive(records.FOUNDING_RECORD, body, by=self.founder)
        named = records.OrganisationBody(organisation=ORGANISATION, name="An invented group")
        self.arrive(records.ORGANISATION, named, by=self.founder)
        self._name_with_role(self.founder, Role.COORDINATOR)

    def register(self, laptop: Laptop, *, by: Laptop | None = None) -> None:
        """Receive the registration of a computer's key.

        Args:
            laptop: The computer that the registration names, with its holder.
            by: The computer that wrote the registration; the computer itself by default.
        """
        body = records.ComputerKeyRegistrationBody(
            person=laptop.person,
            computer=laptop.computer,
            computer_key=laptop.key,
            public_key=laptop.public_key.hex(),
        )
        self.arrive(records.COMPUTER_KEY_REGISTRATION, body, by=laptop if by is None else by)

    def countersign(self, laptop: Laptop) -> None:
        """Receive Elin's countersignature of a computer's key, which makes the key trusted."""
        body = records.CountersignatureBody(
            person=laptop.person,
            computer_key=laptop.key,
            public_key=laptop.public_key.hex(),
            signed_by=self.founder.key,
            spare_signature=None,
        )
        self.arrive(records.COUNTERSIGNATURE, body, by=self.founder)

    def admit(self, laptop: Laptop, role: Role, *, until: dt.datetime | None = None) -> None:
        """Receive a new member's records, the countersignature of her key and her role.

        Args:
            laptop: Her first computer.
            role: The role that Elin gives her.
            until: The last instant of the role; None for a role without an end.
        """
        self.register(laptop)
        self.countersign(laptop)
        self._name_with_role(laptop, role, until=until)

    def _name_with_role(
        self, laptop: Laptop, role: Role, *, until: dt.datetime | None = None
    ) -> None:
        body = records.PersonBody(
            person=laptop.person, organisation=ORGANISATION, display_name="An invented member"
        )
        self.arrive(records.PERSON, body, by=laptop)
        grant = records.RoleGrantBody(
            person=laptop.person, role=role, valid_from=self.clock.now(), valid_to=until
        )
        self.arrive(records.ROLE_GRANT, grant, by=self.founder)

    def admit_coordinators(self) -> Coordinators:
        """Receive the records of Ferran and of Elin's two other computers."""
        found = Coordinators(
            Laptop(someone()), Laptop(self.founder.person), Laptop(self.founder.person)
        )
        self.admit(found.ferran, Role.COORDINATOR)
        self.register(found.elins_old)
        self.countersign(found.elins_old)
        self.revoke(found.elins_old)
        self.countersign(found.elins_new)
        return found

    def set_inactive(self, person: PersonId) -> None:
        """Receive the record by which Elin sets a person inactive."""
        body = records.PersonBody(
            person=person, organisation=ORGANISATION, status=PersonStatus.INACTIVE
        )
        self.arrive(records.PERSON, body, by=self.founder)

    def revoke(self, laptop: Laptop) -> None:
        """Receive the record by which Elin revokes a computer's key."""
        body = records.ComputerKeyRevocationBody(computer_key=laptop.key)
        self.arrive(records.COMPUTER_KEY_REVOCATION, body, by=self.founder)

    def write(
        self, record_type: str, observation_field: ObservationFieldId, **body: JsonValue
    ) -> bytes:
        """Put a record of Iris's that names a field in the outbox.

        Args:
            record_type: The record's type, such as «Answer».
            observation_field: The field that the record's body names.
            **body: The rest of the body.

        Returns:
            The line that the outbox stored.
        """
        return self._put(record_type, {"field": str(observation_field), **body})

    def mark_span(self, answer: bytes) -> bytes:
        """Put a behaviour span of an answer in the outbox, 5 s to 12 s into its clip.

        Args:
            answer: The answer's line, as ``write`` gave it.

        Returns:
            The line that the outbox stored.
        """
        started = self.clock.now()
        span = BehaviourSpan(
            id=BehaviourSpanId(uuid.uuid4()),
            span=Interval(started + dt.timedelta(seconds=5), started + dt.timedelta(seconds=12)),
            observation=ObservationId(decode_record(answer).identifier),
            value=FieldValueId(uuid.uuid4()),
        )
        return self._put(BehaviourSpan.record_type, span.body())

    def keep_in_annotation(self, answer: bytes, observation_field: ObservationFieldId) -> None:
        """Write the rows that Annotation's handler gives an answer, which name its field.

        Args:
            answer: The answer's line, as ``write`` gave it.
            observation_field: The field that the answer names.
        """
        files = ModuleFiles(self.folder)
        rows = files.arrange(Module.ANNOTATION, "field_of_a_sequence", {"field": observation_field})
        files.arrange(
            Module.ANNOTATION,
            "observation",
            {"id": decode_record(answer).identifier, "field_of_a_sequence": rows[0]},
        )

    def delete_field(self, observation_field: ObservationFieldId) -> None:
        """Erase a field's row, as Annotation does once a coordinator's deletion arrives.

        Args:
            observation_field: The deleted field.
        """
        path = ModuleFiles(self.folder).path(Module.ANNOTATION)
        with closing(open_file(path)) as connection:
            connection.execute(
                "DELETE FROM observation_field WHERE id = ?", (str(observation_field),)
            )
            connection.commit()

    def _put(self, record_type: str, body: dict[str, JsonValue]) -> bytes:
        self.clock.advance(dt.timedelta(seconds=5))
        record = make_record(
            self.clock,
            record_type=record_type,
            version=1,
            author=self.iris.person,
            key=self.iris.key,
            body=body,
        )
        self.outbox.append(record)
        return encode_record(record)

    def unsent(self) -> UnsentAnswers:
        """Compose what saves her unsent answers, over the laptop's real files."""
        files = ModuleFiles(self.folder)
        return UnsentAnswers(
            UnsentAnswerParts(
                own=self.own,
                outbox=self.outbox,
                secrets=self.secrets,
                access=ComputerView(files.owner_file(Module.SYNCHRONISATION)),
                answer_types=ANSWER_RECORD_TYPES,
                fields=FieldView(OwnerFile.of(self.folder, Module.ANNOTATION)),
                keys=TrustedKeys(self.own, NoExtraKeys()),
                clock=self.clock,
                documents=OsDocumentsFolder(lambda: self.documents),
            )
        )


@contextmanager
def experts_laptop(folder: Path) -> Iterator[ExpertsLaptop]:
    """Open the laptop of Iris, an active expert whom Elin admitted to her organisation.

    Args:
        folder: The test's own folder.

    Yields:
        The laptop, which holds the open field «Especie» and the restricted «Marca de caza».
    """
    data = folder / "pacha-data"
    data.mkdir()
    ModuleFiles(data).arrange(
        Module.ANNOTATION,
        "observation_field",
        {"id": SPECIES, "readers": FieldReaders.EVERY_MEMBER},
        {"id": HUNTING_MARK, "readers": FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS},
    )
    iris = Laptop(someone())
    secrets = FakeComputerKeyStore()
    secrets.keep_private_key(iris.private)
    with (
        open_own_file(data) as own,
        RecordOutbox(data / OUTBOX_FILE, OneFolder(SHARED)) as outbox,
    ):
        laptop = ExpertsLaptop(
            folder=data,
            documents=folder / "Documentos",
            own=own,
            outbox=outbox,
            secrets=secrets,
            clock=FakeClock(),
            founder=Laptop(someone()),
            iris=iris,
        )
        laptop.found()
        laptop.admit(iris, Role.EXPERT)
        yield laptop


def signature_holds(content: bytes, public_key: bytes) -> bool:
    """Check the signature of a saved file.

    Args:
        content: The whole file.
        public_key: The 32 bytes of the key that the file names.

    Returns:
        Whether the last line signs every byte before it.
    """
    if not content.endswith(b"\n"):
        return False
    before, feed, last = content[:-1].rpartition(b"\n")
    try:
        signature = bytes.fromhex(json.loads(last)["signature"])
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, before + feed)
    except (InvalidSignature, ValueError, KeyError, TypeError):
        return False
    return True


def opened(line: bytes, private: Ed25519PrivateKey) -> bytes | None:
    """Open a locked line of a saved file with a computer's private signing key.

    Args:
        line: The locked line.
        private: The computer's private Ed25519 key.

    Returns:
        The answer's line, or None when the key opens none of its locked copies.
    """
    # RFC 8032 derives the signing scalar from the first half of this hash, and X25519 clamps the
    # same 32 bytes to the same scalar.
    scalar = hashlib.sha512(private.private_bytes_raw()).digest()[:32]
    own = X25519PrivateKey.from_private_bytes(scalar)
    suite = Suite(KEM.X25519, KDF.HKDF_SHA256, AEAD.CHACHA20_POLY1305)
    locked: Mapping[str, Any] = json.loads(line)
    for copy in locked["locked_for"]:
        try:
            return suite.decrypt(
                base64.b64decode(copy["encrypted"]), own, info=b"PACHA unsent answer 1"
            )
        except InvalidTag:
            continue
    return None
