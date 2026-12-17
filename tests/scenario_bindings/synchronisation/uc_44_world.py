"""The scenario world of UC-44, Sign up: the coordinator's computer and the computers that join it.

Celia Ibarra founds «Fundación Monte Sol» on the office computer, writes the organisation's
commitment before she invites anyone (D-992) and records each person she invites. Every other
computer opens over the same fake cloud store, through a scripted storage that shares the
organisation's shared folder with the person's account (C12 of D-1066). Records travel between
computers through each computer's bus, as the exchange hands them on (D-1056).

Each part of the binding, a module ``uc_44_<part>.py``, fills a ``Steps`` table with the handlers
of its flows, and ``uc_44.py`` hands every table to the world. A When step acts through the
operations that its row names, and a Then step reads a query or the state that an act left, and
changes nothing (D-1047). Every person, account and organisation is invented (D-1082).
"""

import hashlib
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.shared_kernel.dtos import (
    FoundingDetails,
    OrganisationFound,
    PersonData,
    SharedFolder,
    SignUpRequest,
    SignUpResult,
    StorageAccess,
)
from pacha.shared_kernel.enumerations import (
    DiskLockAdvice,
    DiskLockState,
    InterfaceLanguage,
    KeyState,
    Role,
    StorageKind,
)
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    OrganisationId,
    PersonId,
    StorageAccountId,
)
from pacha.shared_kernel.record_files import (
    FORMAT_VERSION,
    Ed25519Signer,
    FirstLine,
    write_record_file,
)
from pacha.shared_kernel.records import Record, encode_record
from pacha.synchronisation.domain import SHARED_FOLDER, folder_name_of
from pacha.synchronisation.records import (
    COMPUTER_KEY_REGISTRATION,
    COUNTERSIGNATURE,
    FOUNDING_RECORD,
    CountersignatureBody,
    read_body,
)
from pacha.synchronisation.store import MembershipRows
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.support.computers import arrive
from tests.support.founding import CLIENT, PLACE, SHARED, FoundingWorld, founding_world
from tests.support.key_registrations import keep_arrived_in_file, keep_waiting_records
from tests.support.network_drive import record_path
from tests.support.people import deliver, key_of, organisation_of, person_row
from tests.support.storage_console import ConsoleScript

ORGANISATION: Final = "Fundación Monte Sol"
"""The organisation that Celia founds, an invented name."""
ROOT: Final = f"{PLACE}/{folder_name_of(ORGANISATION)}"
"""The organisation's folder «PACHA · Fundación Monte Sol» in Celia's Drive."""
CELIA: Final = "Celia Ibarra"
"""The coordinator who founds the organisation and invites every other person."""
CELIA_ACCOUNT: Final = StorageAccountId("celia.ibarra@example.org")
COMMITMENT: Final = (
    "Guardo en reserva a las personas que vea en las fotos y los videos de la organización."
)
"""The commitment that Celia writes and every invited person accepts (D-959, D-992)."""


@dataclass(frozen=True, slots=True)
class Invitee:
    """A person whom Celia records and who signs up on her own computer.

    Attributes:
        full_name: The full name that Celia records.
        account: The Google account that she signs in with, which Celia records as her contact.
        display_name: The display name that she writes at sign-up, unless the step quotes one.
    """

    full_name: str
    account: StorageAccountId
    display_name: str


INVITEES: Final[Mapping[str, Invitee]] = {
    "Adrián": Invitee("Adrián Cuevas", StorageAccountId("adrian.cuevas@example.org"), "Adrián C."),
    "Noa": Invitee("Noa Prieto", StorageAccountId("noa.prieto@example.org"), "Noa P."),
    "Ainhoa": Invitee("Ainhoa Lerma", StorageAccountId("ainhoa.lerma@example.org"), "Ainhoa L."),
}
"""Each invited person by the first name that the steps give her."""

_MEMBER: Final = "member"
"""The computer of another member, which reads the records of the others."""

Handler = Callable[["SignUpWorld", re.Match[str]], None]
"""A step's handler: it receives the world and the match of the step's text."""


@dataclass
class Steps:
    """The handlers of the flows that one part of the binding binds.

    The list of handlers grows as the part's module loads and registers each one, so the class is
    no frozen value (Robust Python, Ch. 9).

    Attributes:
        flows: The flows of UC-44 that the part binds, such as main or V7.
        handlers: Each handler with the kind of its step and the pattern of its text.
    """

    flows: frozenset[str]
    handlers: list[tuple[Keyword, re.Pattern[str], Handler]] = field(default_factory=list)

    def step(self, keyword: Keyword, pattern: str) -> Callable[[Handler], Handler]:
        """Register a function as the handler of the steps whose text matches the pattern in full.

        Args:
            keyword: The kind of step.
            pattern: The regular expression that the whole text of the step matches.

        Returns:
            The decorator, which gives the function back unchanged.
        """

        def register(handler: Handler) -> Handler:
            self.handlers.append((keyword, re.compile(pattern, re.DOTALL), handler))
            return handler

        return register


def wait(found: re.Match[str], reason: str) -> NoReturn:
    """Report the scenario pending at a step whose claim no merged code makes.

    Args:
        found: The match of the step's text.
        reason: What the step waits for: the operation or the task that makes its claim.
    """
    pytest.skip(f"{PENDING} the UC-44 step «{found.string}» waits for {reason}")


class SignUpWorld:  # pylint: disable=too-many-instance-attributes  # The steps share it.
    """The computers of one scenario of UC-44, and what their steps remember.

    Attributes:
        people: Each person of the organisation by her first name, Celia's included.
        join_code: The organisation's join code, which Celia sends every invited person.
        found: The organisations that each person's computer listed, by her first name.
        results: The result of each person's sign-up just after it, by her first name.
        rows: Each person's row in her own computer's file just after her sign-up.
        state_before_stamp: The state that the member's computer gave each new key before
            Celia's countersignature arrived there.
        signing: The first name of the person who signed up last.
    """

    def __init__(self, folder: Path, parts: Sequence[Steps], waiting: Callable[[str], str]) -> None:
        """Start with no computer; the first Given step founds the organisation.

        Args:
            folder: The scenario's own folder.
            parts: The tables of the parts of the binding.
            waiting: Names the task that binds a flow that no part binds.
        """
        self._folder = folder
        self._parts = tuple(parts)
        self._waiting = waiting
        self._stack = ExitStack()
        self._computers: dict[str, FoundingWorld] = {}
        self._shared: set[str] = set()
        self._locales: dict[str, str] = {}
        self.people: dict[str, PersonId] = {}
        self.join_code = ""
        self.found: dict[str, list[OrganisationFound]] = {}
        self.results: dict[str, SignUpResult] = {}
        self.rows: dict[str, dict[str, object] | None] = {}
        self.state_before_stamp: dict[str, KeyState] = {}
        self.signing = ""

    @classmethod
    @contextmanager
    def open(
        cls, folder: Path, parts: Sequence[Steps], waiting: Callable[[str], str]
    ) -> Iterator[Self]:
        """Open a world for one scenario, and close every computer's files at its end.

        Args:
            folder: The scenario's own folder.
            parts: The tables of the parts of the binding.
            waiting: Names the task that binds a flow that no part binds.

        Yields:
            The world.
        """
        world = cls(folder, parts, waiting)
        with world._stack:
            yield world

    # The protocol of a scenario world -------------------------------------------------------

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step states."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states."""
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check what a Then step states; a failed check raises with its reason."""
        self._run(Keyword.THEN, step)
        return True

    def snapshot(self) -> bytes:
        """Digest every computer's file, waiting records, cloud store and secure store."""
        digest = hashlib.sha256()
        for name in sorted(self._computers):
            digest.update(name.encode())
            digest.update(self._computers[name].snapshot())
        return digest.digest()

    def _run(self, keyword: Keyword, step: Step) -> None:
        bound = [part for part in self._parts if step.flow in part.flows]
        if not bound:
            pytest.skip(
                f"{PENDING} UC-44 flow {step.flow} waits for task {self._waiting(step.flow)},"
                " which binds it on the world of uc_44_world.py"
            )
        for part in bound:
            for registered, pattern, handler in part.handlers:
                found = pattern.fullmatch(step.text)
                if registered is keyword and found is not None:
                    handler(self, found)
                    return
        message = f"UC-44 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    # The office computer, where Celia founds the organisation and records people ------------

    @property
    def office(self) -> FoundingWorld:
        """Celia's computer, which founds the organisation at its first use."""
        if CELIA not in self._computers:
            self._found()
        return self._computers[CELIA]

    @property
    def organisation(self) -> OrganisationId:
        """The organisation that Celia founded."""
        return organisation_of(self.office)

    @property
    def celia_key(self) -> ComputerKeyId:
        """The key of Celia's computer, which the founding record carries."""
        return key_of(self.office, self.people[CELIA]).computer_key

    def invite(self, name: str, role: Role) -> None:
        """Record an invited person with one role, as Celia does in «Personas» (UC-36).

        Args:
            name: The person's first name, a key of ``INVITEES``.
            role: The role that Celia gives her.
        """
        invitee = INVITEES[name]
        data = PersonData(
            full_name=invitee.full_name,
            contact=str(invitee.account),
            roles=frozenset({role}),
            specialty=frozenset(),
        )
        self.office.service.create_person(self.people[CELIA], data)
        self.people[name] = self._person_with_contact(self.office, invitee.account)

    def share_with(self, name: str) -> None:
        """Share the organisation's shared folder with a person's account, as Celia does.

        Args:
            name: The person's first name.
        """
        self._shared.add(name)
        if name in self._computers:
            self._computers[name].console.shared = self._shares_of(name)

    def _found(self) -> None:
        """Found the organisation on Celia's computer and write its commitment (D-992)."""
        office = self._open(CELIA, ConsoleScript(accounts={CLIENT.client_id: CELIA_ACCOUNT}))
        details = FoundingDetails(
            organisation_name=ORGANISATION,
            full_name=CELIA,
            display_name="Celia I.",
            contact=str(CELIA_ACCOUNT),
        )
        access = StorageAccess(
            storage=StorageKind.GOOGLE_DRIVE, client=CLIENT, account=CELIA_ACCOUNT, login=None
        )
        office.service.found_organisation(access, PLACE, details)
        self.people[CELIA] = self._person_with_contact(office, CELIA_ACCOUNT)
        self._send_first_file(office)
        office.service.write_confidentiality_commitment(self.people[CELIA], COMMITMENT)
        summary = office.service.get_founding_summary(access, PLACE, ORGANISATION)
        assert summary.join_code is not None, "a Google Drive founding gives a join code"
        self.join_code = summary.join_code

    def _send_first_file(self, office: FoundingWorld) -> None:
        """Write the founding's records into the store as the first file of Celia's key.

        The exchange would send them; the world writes the file, so a joining computer reads the
        founding record that the join code's fingerprint names through the real reading of a
        shared folder (D-772, D-1092).

        Args:
            office: Celia's computer, which has just founded the organisation.
        """
        key = key_of(office, self.people[CELIA])
        signer = Ed25519Signer(key.private)
        first = FirstLine(
            format=FORMAT_VERSION,
            organisation=organisation_of(office),
            folder=f"{ROOT}/{SHARED_FOLDER}",
            key=signer.key,
            number=1,
            previous=None,
        )
        lines = [encode_record(record) for record in self.waiting(CELIA)]
        office.cloud.write_file(record_path(ROOT), write_record_file(first, lines, signer).content)

    # The computers that join ----------------------------------------------------------------

    def open_laptop(
        self, name: str, *, locale: str, locked: bool, offered: DiskLockAdvice
    ) -> FoundingWorld:
        """Open a person's own computer, with its language and the lock of its disk.

        Args:
            name: The person's first name.
            locale: The locale that the computer reports, such as «es_ES».
            locked: Whether the disk is locked.
            offered: The lock that the computer's system offers.

        Returns:
            The computer.
        """
        self._locales[name] = locale
        laptop = self.computer(name)
        laptop.disk_lock.lock = DiskLockState.LOCKED if locked else DiskLockState.NOT_LOCKED
        laptop.disk_lock.offered = offered
        return laptop

    def computer(self, name: str) -> FoundingWorld:
        """Give a person's own computer, which opens at its first use.

        The computer reads Celia's cloud store, and its scripted storage signs the person in
        with her account and shares with it the folders that Celia shared.

        Args:
            name: The person's first name.

        Returns:
            The computer.
        """
        if name not in self._computers:
            account = INVITEES[name].account
            console = ConsoleScript(
                accounts={CLIENT.client_id: account}, shared=self._shares_of(name)
            )
            self._open(name, console, locale=self._locales.get(name, "en_US"))
        return self._computers[name]

    def member_computer(self) -> FoundingWorld:
        """Give the computer of another member, which holds Celia's records."""
        if _MEMBER not in self._computers:
            self._open(_MEMBER, ConsoleScript())
            deliver(self.office, self._computers[_MEMBER])
        return self._computers[_MEMBER]

    def copy_records(self, name: str) -> None:
        """Land Celia's records on a person's computer, arrived and counted.

        Task S-JOIN (#712) gives a joining computer its first exchange of the shared folder. Until
        it lands, the world hands Celia's records over, so the computer holds the organisation
        that the sign-up's form and result read.

        Args:
            name: The person's first name.
        """
        arrive(self.computer(name), *self.waiting(CELIA))

    def sign_up(self, name: str, display_name: str) -> None:
        """Sign a person up with the full name that Celia recorded, accepting the commitment.

        The step reads the form first, as the screen does, and the person accepts the text that
        the form shows. The world then keeps her result and her row, which later steps compare.

        Args:
            name: The person's first name.
            display_name: The display name that she writes.
        """
        laptop = self.computer(name)
        account = INVITEES[name].account
        prefill = laptop.service.get_sign_up_prefill(account, self.organisation)
        assert prefill.commitment_text == COMMITMENT, "she accepts the text that Celia wrote"
        assert prefill.suggested_full_name is not None, "Celia recorded her full name"
        request = SignUpRequest(
            organisation=self.organisation,
            full_name=prefill.suggested_full_name,
            display_name=display_name,
            language=InterfaceLanguage.SPANISH,
            commitment_accepted=True,
            credentials=None,
        )
        laptop.service.sign_up(account, request)
        self.signing = name
        self.results[name] = laptop.service.get_sign_up_result(account, self.organisation)
        self.rows[name] = person_row(laptop, self.people[name])

    def countersign(self, name: str) -> None:
        """Hand a person's sign-up to Celia's computer, which countersigns her new key.

        The member's computer receives the sign-up too and notes the key's state before Celia's
        countersignature reaches it. The countersignature and the founding record then reach the
        member's computer in files of Celia's key, as the exchange keeps them, since trust reads
        the key that signed the file (D-954).

        Args:
            name: The first name of the person who signed up.
        """
        laptop, member = self.computer(name), self.member_computer()
        deliver(laptop, self.office)
        deliver(laptop, member)
        # The registration reaches Celia's computer in the first file of the new key, which
        # waits there until a coordinator's computer countersigns the key (UC-10 V6).
        held = key_of(laptop, self.people[name])
        registration = [r for r in self.waiting(name) if r.type == COMPUTER_KEY_REGISTRATION]
        keep_waiting_records(self.office.own, held, registration, self.office.clock)
        key = held.computer_key
        self.office.service.countersign_key_registration(self.celia_key, key)
        self.state_before_stamp[name] = member.service.get_computer_key_state(key)
        for record in self.waiting(CELIA):
            if record.type == FOUNDING_RECORD or record in self.stamps_of(name):
                keep_arrived_in_file(member.own, record, self.celia_key)

    def stamps_of(self, name: str) -> list[Record]:
        """List the countersignatures of a person's key that wait on Celia's computer.

        Args:
            name: The person's first name.

        Returns:
            The Countersignature records that name her key.
        """
        key = self.key_of(name)
        return [
            record
            for record in self.waiting(CELIA)
            if record.type == COUNTERSIGNATURE
            and read_body(CountersignatureBody, record).computer_key == key
        ]

    def key_of(self, name: str) -> ComputerKeyId:
        """Give the key that a person's own computer made for her.

        Args:
            name: The person's first name.

        Returns:
            The key's fingerprint.
        """
        return key_of(self.computer(name), self.people[name]).computer_key

    def waiting(self, name: str) -> list[Record]:
        """List the records that wait in a computer's outbox, in the order they were made.

        Args:
            name: The first name of the person whose computer it is, or Celia's.

        Returns:
            The records.
        """
        return list(self._computers[name].outbox.records_for(SHARED))

    def _shares_of(self, name: str) -> dict[StorageAccountId, list[SharedFolder]]:
        if name not in self._shared:
            return {}
        shared = SharedFolder(folder=f"{ROOT}/{SHARED_FOLDER}", shared_by=CELIA)
        return {INVITEES[name].account: [shared]}

    def _open(self, name: str, console: ConsoleScript, *, locale: str = "es_ES") -> FoundingWorld:
        folder = self._folder / hashlib.sha256(name.encode()).hexdigest()[:12]
        folder.mkdir()
        joins = name != CELIA
        opened = self._stack.enter_context(
            founding_world(
                folder,
                locale=locale,
                cloud=self._computers[CELIA].cloud if joins else None,
                organisation_root=ROOT if joins else None,
                console=console,
            )
        )
        self._computers[name] = opened
        return opened

    @staticmethod
    def _person_with_contact(computer: FoundingWorld, account: StorageAccountId) -> PersonId:
        with computer.own.transaction() as connection:
            found = MembershipRows(connection).person_by_contact(str(account))
        assert found is not None, f"no person of this computer has the contact {account}"
        return found.id
