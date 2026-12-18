"""The scenario world of UC-44, Sign up: the coordinator's computer and the computers that join it.

Celia Ibarra founds «Fundación Monte Sol» on the office computer, writes the organisation's
commitment before she invites anyone (D-992) and records each person she invites. Every other
computer opens over the same fake cloud store, through a scripted storage that shares the
organisation's shared folder with the person's account (C12 of D-1066). Records travel between
computers through each computer's bus, as the exchange hands them on (D-1056). For V5 and V6,
Iván Rueda founds «Red Bosque Seco» over the same store, and a person's computer runs one core
for each organisation that she joins. For E3, Rut Campos founds «Asociación Llano Alto» on a
network drive without accounts, whose computers share a fake store of their own.

Each part of the binding, a module ``uc_44_<part>.py``, fills a ``Steps`` table with the handlers
of its flows, and ``uc_44.py`` hands every table to the world. A When step acts through the
operations that its row names, and a Then step reads a query or the state that an act left, and
changes nothing (D-1047). Every person, account and organisation is invented (D-1082).
"""

import datetime as dt
import hashlib
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.shared_kernel.bus import Arrival
from pacha.shared_kernel.dtos import (
    FoundingDetails,
    NetworkDriveLogin,
    OrganisationFound,
    PersonData,
    RecordFileRef,
    SharedFolder,
    SignUpRequest,
    SignUpResult,
    StorageAccess,
)
from pacha.shared_kernel.enumerations import (
    DiskLockAdvice,
    DiskLockState,
    FolderKind,
    InterfaceLanguage,
    KeyState,
    Role,
    StorageKind,
    SynchronisationScope,
    SynchronisationTrigger,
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
from pacha.shared_kernel.records import Record, Verdict, encode_record, fingerprint_of
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.domain import SHARED_FOLDER, folder_name_of
from pacha.synchronisation.records import (
    COMPUTER_KEY_REGISTRATION,
    COUNTERSIGNATURE,
    FOUNDING_RECORD,
    PERSON,
    CountersignatureBody,
    PersonBody,
    read_body,
)
from pacha.synchronisation.store import MembershipRows
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.support.computers import arrive
from tests.support.founding import CLIENT, PLACE, SHARED, FoundingWorld, founding_world
from tests.support.key_registrations import keep_arrived_in_file, keep_waiting_records
from tests.support.network_drive import PASSWORD, record_path
from tests.support.people import deliver, key_of, organisation_of, person_row
from tests.support.storage_console import NETWORK_FOLDER, ConsoleScript
from tests.support.store_room import KeptNotices
from tests.support.synchronisation import FakeCloudStore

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
DRIVE_ORGANISATION: Final = "Asociación Llano Alto"
"""The organisation that Rut founds on the network drive of its office, an invented name."""
DRIVE_ROOT: Final = f"{NETWORK_FOLDER.place}/{folder_name_of(DRIVE_ORGANISATION)}"
"""The organisation's folder «PACHA · Asociación Llano Alto» on the drive."""
RUT: Final = "Rut Campos"
"""The coordinator who founds the organisation on the network drive."""
RUT_CONTACT: Final = "rut.campos@example.org"
RUT_LOGIN: Final = NetworkDriveLogin(user_name="rcampos", password=PASSWORD)
"""The user name and password that PACHA keeps for Rut, since the drive has no accounts (D-812)."""


@dataclass(frozen=True, slots=True)
class Invitee:
    """A person who signs up on her own computer, or whom Celia records, with her Google account.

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
    "Nuria": Invitee("Nuria Bosch", StorageAccountId("nuria.bosch@example.org"), "Nuria B."),
    "Óscar": Invitee("Óscar Font", StorageAccountId("oscar.font@example.org"), "Óscar F."),
    "Alba": Invitee("Alba Ferrer", StorageAccountId("alba.ferrer@example.org"), "Alba F."),
    "Teo": Invitee("Teo Salgado", StorageAccountId("teo.salgado@example.org"), "Teo"),
    "Hugo": Invitee("Hugo Lara", StorageAccountId("hugo.lara@example.org"), "Hugo L."),
    "Irene": Invitee("Irene Moll", StorageAccountId("irene.moll@example.org"), "Irene M."),
    # Two annotators of E13 share a first name, so the steps name each by her full name.
    "Laia Soler": Invitee("Laia Soler", StorageAccountId("laia.soler@example.org"), "Laia"),
    "Laia Mir": Invitee("Laia Mir", StorageAccountId("laia.mir@example.org"), "Laia"),
}
"""Each person with a Google account by the first name that the steps give her."""

OTHER_ORGANISATION: Final = "Red Bosque Seco"
"""The second organisation, which shares its folder with a member of the first; an invented name."""
OTHER_ROOT: Final = f"{PLACE}/{folder_name_of(OTHER_ORGANISATION)}"
"""The folder «PACHA · Red Bosque Seco» in Iván's Drive."""
IVAN: Final = "Iván Rueda"
"""The coordinator who founds «Red Bosque Seco»."""
IVAN_ACCOUNT: Final = StorageAccountId("ivan.rueda@example.org")
OTHER_COMMITMENT: Final = (
    "No comparto fuera de Red Bosque Seco las fotos y los videos en los que aparecen personas."
)
"""The commitment that Iván writes for «Red Bosque Seco», a text of its own (D-959)."""
_NEW_LAPTOP: Final = "new laptop"
"""The name that the world gives a person's second computer (UC-44 V4)."""

# What a pending step waits for, when steps of several parts wait for one task (D-1114).
FIRST_EXCHANGE: Final = (
    "task S-JOIN (#712), whose first exchange of the shared folder ends a computer's sign-up"
)
WRITER: Final = (
    "P3 of countersign_key_registration, the check that the registration's writer is the contact"
    " in the coordinators' folder, which no merged code makes and no task on the board builds"
)
THIRD_FOLDER: Final = (
    "task SW2 (#253), which keeps the folders of V8 under PACHA's own lock (D-880), as V4 and V7"
    " need for the third folder"
)
RESTRICTED_FIELD: Final = (
    "restrict_observation_field of task A16 (#196), still a skeleton, which opens a field to some"
    " roles alone"
)

_MEMBER: Final = "member"
"""The computer of another member, which reads the records of the others."""
_CELIAS_FOLDER: Final = SharedFolder(folder=f"{ROOT}/{SHARED_FOLDER}", shared_by=CELIA)
"""The shared folder of «Fundación Monte Sol», which Celia shares with each person she invites."""

Handler = Callable[["SignUpWorld", re.Match[str]], None]
"""A step's handler: it receives the world and the match of the step's text."""


@dataclass
class OtherOrganisation:
    """«Red Bosque Seco» in one scenario: Iván's computer, its join code and the people who join it.

    The people and the cores grow as the steps record and join them, so the class is no frozen
    value (Robust Python, Ch. 9).

    Attributes:
        office: Iván's computer, where he founds the organisation over the world's cloud store.
        join_code: The organisation's join code, which Iván sends every person he invites.
        people: Each person of the organisation by her first name, Iván's included. A person of
            both organisations has an identifier in each.
        cores: The core that each person's computer runs for this organisation, by her first
            name, beside the core of «Fundación Monte Sol» (task SH-ORGS, #545).
    """

    office: FoundingWorld
    join_code: str
    people: dict[str, PersonId] = field(default_factory=dict)
    cores: dict[str, FoundingWorld] = field(default_factory=dict)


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


@dataclass
class StampedFiles:
    """The record files that reached the shared folder, each with its file's later notary stamp.

    The list grows as the computers send, so the class is no frozen value (Robust Python, Ch. 9).

    Attributes:
        files: Each file's later stamp and its records, in the order the files reached the store.
    """

    files: list[tuple[dt.datetime, tuple[Record, ...]]] = field(default_factory=list)


class WorldExchange:
    """The exchange of one computer of the world, behind the protocol that ``synchronise`` runs.

    A run sends the records that wait in the computer's outbox as one file, which the notaries
    stamp at the instant of the computer's trusted clock. The run then lands, as counted, every
    file that the computer has not received yet, its own included, and catches the bus up, as
    the exchange does once a file passes the arrival check (D-370, D-1091). The fake stands in for
    the exchange through its protocol (C12 of D-1066); the scenarios of UC-10 run the real one,
    with its signatures and its checks.
    """

    def __init__(self, files: StampedFiles, computer: Callable[[], FoundingWorld]) -> None:
        """Make the exchange of one computer over the world's shared folder.

        Args:
            files: The files of the shared folder, which every computer of the world reads.
            computer: Gives the computer, which the world opens after its exchange.
        """
        self._files = files
        self._computer = computer
        self._received = 0

    def run(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Send the computer's waiting records as one stamped file, then receive every new file.

        Args:
            member: The person who synchronises.
            trigger: What starts the exchange.
            scope: Whether it carries media too.
        """
        del member, trigger, scope  # The world's computers exchange records of one folder only.
        computer = self._computer()
        sent = computer.outbox.records_for(SHARED)
        if sent:
            self._files.files.append((computer.clock.now(), tuple(sent)))
            computer.outbox.remove(sent)
        for stamp, carried in self._files.files[self._received :]:
            computer.arrivals.land(*(_counted_at(record, stamp) for record in carried))
        self._received = len(self._files.files)
        computer.bus.catch_up()

    def remove_misplaced_copy(
        self, coordinator: PersonId, misplaced_copy: RecordFileRef, found_in: FolderKind
    ) -> None:
        """Fail, since the world's shared folder holds no misplaced copy (UC-10 E16).

        Raises:
            AssertionError: Always.
        """
        del coordinator, misplaced_copy, found_in  # No copy is removed.
        message = "the UC-44 world keeps one folder, so no copy can be misplaced"
        raise AssertionError(message)

    def pack_bundles(self, coordinator: PersonId) -> None:
        """Fail, since the world packs no weekly bundle (UC-10 V4).

        Raises:
            AssertionError: Always.
        """
        del coordinator  # No bundle is packed.
        message = "the UC-44 world packs no weekly bundle; the scenarios of UC-10 V4 pack them"
        raise AssertionError(message)

    def packs_for(self, member: PersonId) -> bool:
        """Pack nothing, since the scenarios of UC-10 V4 pack the weeks with the real exchange.

        Returns:
            False.
        """
        del member  # No computer of the world packs.
        return False


def _counted_at(record: Record, stamp: dt.datetime) -> Arrival:
    """Give the arrival of a record that counts, in a file with that later stamp (D-371)."""
    counted = record.model_copy(update={"verdict": Verdict.COUNTS})
    return Arrival(
        ArrivalKey(stamp, record.identifier), counted, fingerprint_of(encode_record(record))
    )


class SignUpWorld:  # pylint: disable=too-many-instance-attributes,too-many-public-methods  # The steps of every part share it.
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
        notices: The notices that the exchanges of Celia's computer hand to the shell.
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
        self._shared: dict[str, list[SharedFolder]] = {}
        self._locales: dict[str, str] = {}
        self._other: OtherOrganisation | None = None
        self._files = StampedFiles()
        self.people: dict[str, PersonId] = {}
        self.join_code = ""
        self.found: dict[str, list[OrganisationFound]] = {}
        self.results: dict[str, SignUpResult] = {}
        self.rows: dict[str, dict[str, object] | None] = {}
        self.state_before_stamp: dict[str, KeyState] = {}
        self.signing = ""
        self.notices = KeptNotices()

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
        self.office.service.create_person(self.people[CELIA], _person_data(invitee, role))
        self.people[name] = _person_with_contact(self.office, invitee.account)

    def share_with(self, name: str, shared: SharedFolder = _CELIAS_FOLDER) -> None:
        """Share a folder with a person's account, as a coordinator does.

        Args:
            name: The person's first name.
            shared: The folder, with the person who shared it; by default Celia's.
        """
        self._shared.setdefault(name, []).append(shared)
        if name in self._computers:
            self._computers[name].console.shared = self._shares_of(name)

    def _found(self) -> None:
        """Found the organisation on Celia's computer and write its commitment (D-992)."""
        office = self._open(
            CELIA, ConsoleScript(accounts={CLIENT.client_id: CELIA_ACCOUNT}), root=None
        )
        details = FoundingDetails(
            organisation_name=ORGANISATION,
            full_name=CELIA,
            display_name="Celia I.",
            contact=str(CELIA_ACCOUNT),
        )
        self.people[CELIA], self.join_code = _found_on(office, details, CELIA_ACCOUNT, COMMITMENT)

    # The second organisation, which Iván founds over the same cloud store ------------------

    def other(self) -> OtherOrganisation:
        """Give «Red Bosque Seco», which Iván founds at the first call, after Celia founded hers."""
        if self._other is None:
            office = self._open(
                IVAN, ConsoleScript(accounts={CLIENT.client_id: IVAN_ACCOUNT}), root=None
            )
            details = FoundingDetails(
                organisation_name=OTHER_ORGANISATION,
                full_name=IVAN,
                display_name="Iván R.",
                contact=str(IVAN_ACCOUNT),
            )
            ivan, code = _found_on(office, details, IVAN_ACCOUNT, OTHER_COMMITMENT)
            self._other = OtherOrganisation(office, code, people={IVAN: ivan})
        return self._other

    def invite_to_other(self, name: str, role: Role) -> None:
        """Record a person in «Red Bosque Seco» and share its shared folder with her account.

        Iván records her, which shares the folder with her (UC-36 main-create.2), and the
        scripted storage plays that share.

        Args:
            name: The person's first name, a key of ``INVITEES``.
            role: The role that Iván gives her.
        """
        other, invitee = self.other(), INVITEES[name]
        other.office.service.create_person(other.people[IVAN], _person_data(invitee, role))
        other.people[name] = _person_with_contact(other.office, invitee.account)
        self.share_with(name, SharedFolder(folder=f"{OTHER_ROOT}/{SHARED_FOLDER}", shared_by=IVAN))

    def join_other(self, name: str, display_name: str) -> None:
        """Sign a person up with «Red Bosque Seco» on her own computer, through a core of its own.

        Her computer runs one core for each organisation, over its one secure store, login and
        clock (task SH-ORGS, #545). Until task S-JOIN (#712) lands, the world hands Iván's records
        to the new core, as ``copy_records`` does for «Fundación Monte Sol».

        Args:
            name: The person's first name; her computer has joined «Fundación Monte Sol».
            display_name: The display name that she writes in «Red Bosque Seco».
        """
        other, laptop = self.other(), self.computer(name)
        core = self._open(
            f"{name} · {OTHER_ORGANISATION}",
            laptop.console,
            locale=self._locales.get(name, "en_US"),
            root=OTHER_ROOT,
            beside=laptop,
        )
        other.cores[name] = core
        arrive(core, *other.office.outbox.records_for(SHARED))
        organisation = organisation_of(other.office)
        _sign_up_on(core, INVITEES[name].account, organisation, OTHER_COMMITMENT, display_name)

    # The network drive without accounts, where Rut founds an organisation of her own ---------

    @property
    def drive_office(self) -> FoundingWorld:
        """Rut's computer, which founds the organisation on the network drive at its first use."""
        if RUT not in self._computers:
            self._found_on_drive()
        return self._computers[RUT]

    def drive_computer(self, name: str) -> FoundingWorld:
        """Give a computer that opens the drive's folder, which opens at its first use.

        The drive has no accounts, so the computer signs in with no storage account (D-812).

        Args:
            name: The full name of the person who uses the computer, or of its place.

        Returns:
            The computer.
        """
        if name not in self._computers:
            self._open(name, ConsoleScript(), root=DRIVE_ROOT, cloud=self.drive_office.cloud)
        return self._computers[name]

    def _found_on_drive(self) -> None:
        """Found the organisation on the drive from Rut's computer and write its commitment."""
        office = self._open(RUT, ConsoleScript(), root=None, cloud=FakeCloudStore())
        details = FoundingDetails(
            organisation_name=DRIVE_ORGANISATION,
            full_name=RUT,
            display_name="Rut C.",
            contact=RUT_CONTACT,
        )
        access = StorageAccess(
            storage=StorageKind.NETWORK_DRIVE, client=None, account=None, login=RUT_LOGIN
        )
        office.service.found_organisation(access, NETWORK_FOLDER.place, details)
        self.people[RUT] = _person_with_contact(office, StorageAccountId(RUT_CONTACT))
        _send_first_file(office, self.people[RUT], DRIVE_ROOT)
        office.service.write_confidentiality_commitment(self.people[RUT], COMMITMENT)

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
        with her account and shares with it the folders that the coordinators shared.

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

    def new_laptop(self, name: str) -> FoundingWorld:
        """Give a person's second computer, which opens at its first use.

        The new laptop has a secure store of its own, without the key of her first computer, and
        its scripted storage signs her in with her account (UC-44 V4).

        Args:
            name: The first name of a person who signed up on her first computer.

        Returns:
            The computer.
        """
        label = f"{name} · {_NEW_LAPTOP}"
        if label not in self._computers:
            console = ConsoleScript(
                accounts={CLIENT.client_id: INVITEES[name].account}, shared=self._shares_of(name)
            )
            self._open(label, console, locale=self._locales.get(name, "en_US"))
        return self._computers[label]

    def member_computer(self) -> FoundingWorld:
        """Give the computer of another member, which holds Celia's records.

        Trust starts from the founding record, which reaches the member's computer once, in a file
        of Celia's key (D-954).
        """
        if _MEMBER not in self._computers:
            member = self._open(_MEMBER, ConsoleScript())
            deliver(self.office, member)
            for record in self.waiting(CELIA):
                if record.type == FOUNDING_RECORD:
                    keep_arrived_in_file(member.own, record, self.celia_key)
        return self._computers[_MEMBER]

    def copy_records(self, name: str, *, laptop: FoundingWorld | None = None) -> None:
        """Land Celia's records on a person's computer, arrived and counted.

        Task S-JOIN (#712) gives a joining computer its first exchange of the shared folder. Until
        it lands, the world hands Celia's records over, so the computer holds the organisation
        that the sign-up's form and result read. Her second computer also receives the records of
        her sign-up on the first, which that exchange would bring (UC-44 V4.1).

        Args:
            name: The person's first name.
            laptop: Her second computer; None for the computer where she signs up.
        """
        if laptop is None:
            arrive(self.computer(name), *self.waiting(CELIA))
            return
        arrive(laptop, *self.waiting(CELIA))
        arrive(laptop, *self.waiting(name))

    def sign_up(self, name: str, display_name: str, *, full_name: str | None = None) -> None:
        """Sign a person up, accepting the commitment, with the full name a coordinator recorded.

        The step reads the form first, as the screen does, and the person accepts the text that
        the form shows. The world then keeps her result and her row, which later steps compare.

        Args:
            name: The person's first name.
            display_name: The display name that she writes.
            full_name: The full name that she types when no coordinator recorded her; None keeps
                the name that the form fills in.
        """
        laptop = self.computer(name)
        account = INVITEES[name].account
        _sign_up_on(
            laptop, account, self.organisation, COMMITMENT, display_name, full_name=full_name
        )
        self.signing = name
        # A person whom nobody recorded receives her identifier from her own Person record.
        if name not in self.people:
            self.people[name] = self.signed_up_person(name)
        self.results[name] = laptop.service.get_sign_up_result(account, self.organisation)
        self.rows[name] = person_row(laptop, self.people[name])

    def countersign(
        self, name: str, *, by: str = CELIA, laptop: FoundingWorld | None = None
    ) -> None:
        """Hand a person's new key to a coordinator's computer, which countersigns it.

        The member's computer receives the registration too and notes the key's state before the
        countersignature reaches it. The countersignature then reaches the member's computer in a
        file of the coordinator's key, as the exchange keeps it, since trust reads the key that
        signed the file (D-954).

        Args:
            name: The first name of the person whose key it is.
            by: The first name of the coordinator whose computer receives the registration first:
                Celia, or a coordinator whom Celia recorded before the member's computer opened.
            laptop: The computer that made the key; None for the computer where she signed up.
        """
        laptop = self.computer(name) if laptop is None else laptop
        coordinator, member = self._computers[by], self.member_computer()
        deliver(laptop, coordinator)
        deliver(laptop, member)
        # The registration reaches the coordinator's computer in the first file of the new key,
        # which waits there until a coordinator's computer countersigns the key (UC-10 V6).
        held = key_of(laptop, self.people[name])
        made = laptop.outbox.records_for(SHARED)
        registration = [record for record in made if record.type == COMPUTER_KEY_REGISTRATION]
        keep_waiting_records(coordinator.own, held, registration, coordinator.clock)
        key, signer = held.computer_key, self._key_here(by)
        coordinator.service.countersign_key_registration(signer, key)
        self.state_before_stamp[name] = member.service.get_computer_key_state(key)
        for record in self.stamps_of(name, by=by, laptop=laptop):
            keep_arrived_in_file(member.own, record, signer)

    def land_stamp_on_own_computer(self, name: str) -> None:
        """Land Celia's countersignature of a person's key on that person's own computer.

        Her computer trusts its own key once the founding record and that countersignature reach
        it in files of Celia's key, as its next exchange of the shared folder brings them (D-954).

        Args:
            name: The first name of a person whose key Celia countersigned.
        """
        laptop = self.computer(name)
        for record in self.waiting(CELIA):
            if record.type == FOUNDING_RECORD:
                keep_arrived_in_file(laptop.own, record, self.celia_key)
        for record in self.stamps_of(name):
            keep_arrived_in_file(laptop.own, record, self.celia_key)

    def stamps_of(
        self, name: str, *, by: str = CELIA, laptop: FoundingWorld | None = None
    ) -> list[Record]:
        """List the countersignatures of a person's key that wait on a coordinator's computer.

        Args:
            name: The person's first name.
            by: The first name of the coordinator whose computer is read.
            laptop: The computer that holds the key; None for the computer where she signed up.

        Returns:
            The Countersignature records that name her key.
        """
        key = self.key_of(name, laptop=laptop)
        return [
            record
            for record in self.waiting(by)
            if record.type == COUNTERSIGNATURE
            and read_body(CountersignatureBody, record).computer_key == key
        ]

    def key_of(self, name: str, *, laptop: FoundingWorld | None = None) -> ComputerKeyId:
        """Give the key that a computer of a person made for her.

        Args:
            name: The person's first name.
            laptop: The computer; None for the computer where she signed up.

        Returns:
            The key's fingerprint.
        """
        computer = self.computer(name) if laptop is None else laptop
        return key_of(computer, self.people[name]).computer_key

    def waiting(self, name: str) -> list[Record]:
        """List the records that wait in a computer's outbox, in the order they were made.

        Args:
            name: The first name of the person whose computer it is, or Celia's.

        Returns:
            The records.
        """
        return list(self._computers[name].outbox.records_for(SHARED))

    def signed_up_person(self, name: str) -> PersonId:
        """Give the person whom a computer's own sign-up created, from her waiting Person record.

        Args:
            name: The name under which the world keeps the computer.

        Returns:
            The person's identifier.
        """
        (person,) = {
            read_body(PersonBody, record).person
            for record in self.waiting(name)
            if record.type == PERSON
        }
        return person

    def _key_here(self, name: str) -> ComputerKeyId:
        """Give the key of a coordinator's own computer, which signs her countersignatures."""
        return key_of(self._computers[name], self.people[name]).computer_key

    def _shares_of(self, name: str) -> dict[StorageAccountId, list[SharedFolder]]:
        if name not in self._shared:
            return {}
        return {INVITEES[name].account: list(self._shared[name])}

    def _open(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per part that differs.
        self,
        name: str,
        console: ConsoleScript,
        *,
        locale: str = "es_ES",
        root: str | None = ROOT,
        cloud: FakeCloudStore | None = None,
        beside: FoundingWorld | None = None,
    ) -> FoundingWorld:
        """Open one core of PACHA over an organisation's cloud store, in a folder of its own.

        Args:
            name: The name under which the world keeps the core.
            console: What the storage answers the core.
            locale: The locale that the computer reports.
            root: The folder of the organisation that the core joins; None for a core that
                founds one.
            cloud: The store that the core reads, such as the network drive's; None for the
                store that Celia's founding makes.
            beside: Another core of the same computer, whose secure store and clock the new core
                shares; None for a computer of its own.

        Returns:
            The core.
        """
        folder = self._folder / hashlib.sha256(name.encode()).hexdigest()[:12]
        folder.mkdir()
        if cloud is None and name != CELIA:
            # Celia's founding makes the store, and every core that names no other store reads it.
            cloud = self.office.cloud
        opened = self._stack.enter_context(
            founding_world(
                folder,
                locale=locale,
                cloud=cloud,
                secrets=None if beside is None else beside.secrets,
                organisation_root=root,
                console=console,
                clock=None if beside is None else beside.clock,
                exchange=WorldExchange(self._files, lambda: self._computers[name]),
            )
        )
        self._computers[name] = opened
        return opened


def _person_with_contact(computer: FoundingWorld, account: StorageAccountId) -> PersonId:
    """Find the person whose contact is the account, in the rows of the computer that typed it."""
    with computer.own.transaction() as connection:
        found = MembershipRows(connection).person_by_contact(str(account))
    assert found is not None, f"no person of this computer has the contact {account}"
    return found.id


def _person_data(invitee: Invitee, role: Role) -> PersonData:
    """Give what a coordinator types when she records an invited person with one role."""
    return PersonData(
        full_name=invitee.full_name,
        contact=str(invitee.account),
        roles=frozenset({role}),
        specialty=frozenset(),
    )


def _found_on(
    office: FoundingWorld, details: FoundingDetails, account: StorageAccountId, commitment: str
) -> tuple[PersonId, str]:
    """Found an organisation on its founder's computer and write its commitment (D-992).

    Args:
        office: The founder's computer.
        details: The organisation's name and the founder's names and contact.
        account: The Google account that the founder signs in with.
        commitment: The commitment that the founder writes before she invites anyone.

    Returns:
        The founder and the organisation's join code.
    """
    access = StorageAccess(
        storage=StorageKind.GOOGLE_DRIVE, client=CLIENT, account=account, login=None
    )
    office.service.found_organisation(access, PLACE, details)
    founder = _person_with_contact(office, account)
    _send_first_file(office, founder, f"{PLACE}/{folder_name_of(details.organisation_name)}")
    office.service.write_confidentiality_commitment(founder, commitment)
    summary = office.service.get_founding_summary(access, PLACE, details.organisation_name)
    assert summary.join_code is not None, "a Google Drive founding gives a join code"
    return founder, summary.join_code


def _send_first_file(office: FoundingWorld, founder: PersonId, root: str) -> None:
    """Write the founding's records into the store as the first file of the founder's key.

    The exchange would send them; the world writes the file, so a joining computer reads the
    founding record that the join code's fingerprint names through the real reading of a shared
    folder (D-772, D-1092).

    Args:
        office: The founder's computer, which has just founded the organisation.
        founder: The founder.
        root: The organisation's folder «PACHA · name».
    """
    key = key_of(office, founder)
    signer = Ed25519Signer(key.private)
    first = FirstLine(
        format=FORMAT_VERSION,
        organisation=organisation_of(office),
        folder=f"{root}/{SHARED_FOLDER}",
        key=signer.key,
        number=1,
        previous=None,
    )
    lines = [encode_record(record) for record in office.outbox.records_for(SHARED)]
    office.cloud.write_file(record_path(root), write_record_file(first, lines, signer).content)


def _sign_up_on(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per answer of the form.
    core: FoundingWorld,
    account: StorageAccountId,
    organisation: OrganisationId,
    commitment: str,
    display_name: str,
    *,
    full_name: str | None = None,
) -> None:
    """Sign a person up, accepting the commitment, with the full name a coordinator recorded.

    The step reads the form first, as the screen does, and the person accepts the text that the
    form shows, which her organisation wrote (D-959).

    Args:
        core: The core of her computer that serves the organisation.
        account: The Google account that she signs in with.
        organisation: The organisation that she joins.
        commitment: The commitment that the organisation's founder wrote.
        display_name: The display name that she writes.
        full_name: The full name that she types when no coordinator recorded her; None keeps the
            name that the form fills in.
    """
    prefill = core.service.get_sign_up_prefill(account, organisation)
    assert prefill.commitment_text == commitment, "she accepts the text that her organisation wrote"
    if full_name is None:
        assert prefill.suggested_full_name is not None, "a coordinator recorded her full name"
        full_name = prefill.suggested_full_name
    request = SignUpRequest(
        organisation=organisation,
        full_name=full_name,
        display_name=display_name,
        language=InterfaceLanguage.SPANISH,
        commitment_accepted=True,
        credentials=None,
    )
    core.service.sign_up(account, request)
