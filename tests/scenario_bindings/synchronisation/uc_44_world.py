"""The scenario world of UC-44, Sign up: the coordinator's computer and the computers that join it.

Celia Ibarra founds «Fundación Monte Sol» on the office computer, writes the organisation's
commitment before she invites anyone (D-992) and records each person she invites. Every other
computer opens over the same fake cloud store, through a scripted storage that shares the
organisation's shared folder with the person's account (C12 of D-1066). Records travel between
computers through each computer's bus, as the exchange hands them on (D-1056). For V5 and V6,
Iván Rueda founds «Red Bosque Seco» over the same store, and a person's computer runs one core
for each organisation that she joins; in E7 he founds it on OneDrive. For E3, Rut Campos founds
«Asociación Llano Alto» on a network drive without accounts, whose computers share a fake store of
their own.

Each part of the binding, a module ``uc_44_<part>.py``, fills a ``Steps`` table with the handlers
of its flows, and ``uc_44.py`` hands every table to the world. A When step acts through the
operations that its row names, and a Then step reads a query or the state that an act left, and
changes nothing (D-1047). Every person, account and organisation is invented (D-1082).
"""

import hashlib
import re
from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.local_api.data_folder_lock import data_folder_unlocked
from pacha.shared_kernel.dtos import (
    FoundingDetails,
    NetworkDriveLogin,
    Notice,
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
    ClientId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    StorageAccountId,
)
from pacha.shared_kernel.record_files import Ed25519Signer
from pacha.shared_kernel.records import Record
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
from tests.scenario_bindings.synchronisation.uc_44_exchange import (
    StampedFiles,
    WorldExchange,
    notices_of_waiting_keys,
)
from tests.scenario_bindings.synchronisation.uc_44_new_keys import check_new_keys, land_on
from tests.support.computers import arrive
from tests.support.exchange_world import FakeStampChecker
from tests.support.founder_files import FounderFiles
from tests.support.founding import CLIENT, PLACE, SHARED, FoundingWorld, founding_world
from tests.support.key_registrations import keep_arrived_in_file, keep_waiting_records
from tests.support.network_drive import PASSWORD
from tests.support.people import deliver, key_of, organisation_of, person_row
from tests.support.secret_stores import FakeComputerKeyStore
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
    "Leo": Invitee("Leo Navas", StorageAccountId("leo.navas@example.org"), "Leo N."),
    "Sara": Invitee("Sara Quiles", StorageAccountId("sara.quiles@example.org"), "Sara Quiles"),
    "Eva": Invitee("Eva Montes", StorageAccountId("eva.montes@example.org"), "Eva M."),
    "Mía": Invitee("Mía Carrasco", StorageAccountId("mia.carrasco@example.org"), "Mía C."),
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
MICROSOFT_CLIENT: Final = CLIENT.model_copy(update={"client_id": ClientId("0f1e-invented-azure")})
"""The client that Iván registers with Microsoft when «Red Bosque Seco» lies on OneDrive (E7)."""
_NEW_LAPTOP: Final = "new laptop"
"""The name that the world gives a person's second computer (UC-44 V4)."""

# What a pending step waits for, when steps of several parts wait for one task (D-1114).
ADDED_COMPUTER: Final = (
    "the first exchange of a computer that a member adds, which register_computer_key does not run"
    " and no task on the board builds (an open point of the design page)"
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
            name, beside the core of «Fundación Monte Sol» (task SH-ORGS, #545). E7 names a core by
            the computer login that Alba tries.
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
        told_before_stamp: The notices of the coordinator whose computer stamped each new key,
            listed while the key still waited there.
        signing: The first name of the person who signed up last.
        refused: The refusal that each person met last, by her first name.
        notices: The notices that the exchanges of Celia's computer hand to the shell.
    """

    def __init__(self, folder: Path, parts: Sequence[Steps], unbound: str) -> None:
        """Start with no computer; the first Given step founds the organisation.

        Args:
            folder: The scenario's own folder.
            parts: The tables of the parts of the binding.
            unbound: What a flow that no part binds waits for.
        """
        self._folder = folder
        self._parts = tuple(parts)
        self._unbound = unbound
        self._stack = ExitStack()
        self._computers: dict[str, FoundingWorld] = {}
        self._shared: dict[str, list[SharedFolder]] = {}
        self._locales: dict[str, str] = {}
        self._other: OtherOrganisation | None = None
        # The shared folder of each organisation, by the folder that holds it (D-776).
        self._files: dict[str | None, StampedFiles] = defaultdict(StampedFiles)
        self._exchanges: dict[str, WorldExchange] = {}
        self.people: dict[str, PersonId] = {}
        self.join_code = ""
        self.found: dict[str, list[OrganisationFound]] = {}
        self.results: dict[str, SignUpResult] = {}
        self.rows: dict[str, dict[str, object] | None] = {}
        self.state_before_stamp: dict[str, KeyState] = {}
        self.told_before_stamp: dict[str, list[Notice]] = {}
        self.signing = ""
        self.refused: dict[str, Exception] = {}
        self.notices = KeptNotices()

    @classmethod
    @contextmanager
    def open(cls, folder: Path, parts: Sequence[Steps], unbound: str) -> Iterator[Self]:
        """Open a world for one scenario, and close every computer's files at its end.

        Args:
            folder: The scenario's own folder.
            parts: The tables of the parts of the binding.
            unbound: What a flow that no part binds waits for.

        Yields:
            The world.
        """
        world = cls(folder, parts, unbound)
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
            pytest.skip(f"{PENDING} UC-44 flow {step.flow} waits for {self._unbound}")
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

    def before_the_founding(self) -> FoundingWorld:
        """Give Celia's computer, which opens at its first use and holds no organisation (V3)."""
        if CELIA not in self._computers:
            console = ConsoleScript(accounts={CLIENT.client_id: CELIA_ACCOUNT})
            self._open(CELIA, console, root=None)
        return self._computers[CELIA]

    def _found(self) -> None:
        """Found the organisation on Celia's computer and write its commitment (D-992)."""
        office = self.before_the_founding()
        details = FoundingDetails(
            organisation_name=ORGANISATION,
            full_name=CELIA,
            display_name="Celia I.",
            contact=str(CELIA_ACCOUNT),
        )
        access = StorageAccess(
            storage=StorageKind.GOOGLE_DRIVE, client=CLIENT, account=CELIA_ACCOUNT, login=None
        )
        self.people[CELIA], self.join_code = _found_on(office, details, access, COMMITMENT)

    # The second organisation, which Iván founds over the same cloud store ------------------

    def other(self, storage: StorageKind = StorageKind.GOOGLE_DRIVE) -> OtherOrganisation:
        """Give «Red Bosque Seco», which Iván founds at the first call, after Celia founded hers.

        Args:
            storage: Where Iván founds it at the first call: on Google Drive, or on OneDrive for
                E7, through ``MICROSOFT_CLIENT``. A later call changes nothing.

        Returns:
            The organisation.
        """
        if self._other is None:
            client = CLIENT if storage is StorageKind.GOOGLE_DRIVE else MICROSOFT_CLIENT
            access = StorageAccess(storage=storage, client=client, account=IVAN_ACCOUNT, login=None)
            office = self._open(
                IVAN, ConsoleScript(accounts={client.client_id: IVAN_ACCOUNT}), root=None
            )
            details = FoundingDetails(
                organisation_name=OTHER_ORGANISATION,
                full_name=IVAN,
                display_name="Iván R.",
                contact=str(IVAN_ACCOUNT),
            )
            ivan, code = _found_on(office, details, access, OTHER_COMMITMENT)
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
        clock (task SH-ORGS, #545).

        Args:
            name: The person's first name; her computer has joined «Fundación Monte Sol».
            display_name: The display name that she writes in «Red Bosque Seco».
        """
        other, laptop = self.other(), self.computer(name)
        label = f"{name} · {OTHER_ORGANISATION}"
        core = self.other_core(name, laptop.console, label=label, beside=laptop)
        other.cores[name] = core
        organisation = organisation_of(other.office)
        _sign_up_on(core, INVITEES[name].account, organisation, OTHER_COMMITMENT, display_name)

    def other_core(
        self,
        name: str,
        console: ConsoleScript,
        *,
        label: str,
        beside: FoundingWorld | None = None,
    ) -> FoundingWorld:
        """Open a core that may join «Red Bosque Seco», which holds none of its records yet.

        Iván's exchange sends his records to the shared folder first, so the exchange that ends a
        sign-up on the core receives them.

        The core reports the locale of the person's computer, since every core of one computer
        runs under one system.

        Args:
            name: The first name of the person whose computer it is.
            console: What the storage answers the core.
            label: The name under which the world keeps the core.
            beside: The core of «Fundación Monte Sol» under the same computer login; None for a
                login that holds no other core, such as the second login of E7.

        Returns:
            The core, where nobody signed up yet.
        """
        self._send_records_of(IVAN, OTHER_ROOT)
        locale = self._locale_of(name)
        return self._open(label, console, locale=locale, root=OTHER_ROOT, beside=beside)

    # The network drive without accounts, where Rut founds an organisation of her own ---------

    @property
    def drive_office(self) -> FoundingWorld:
        """Rut's computer, which founds the organisation on the network drive at its first use."""
        if RUT not in self._computers:
            self._found_on_drive()
        return self._computers[RUT]

    def drive_computer(self, name: str) -> FoundingWorld:
        """Give a computer that opens the drive's folder, which opens at its first use.

        The drive has no accounts, so the computer signs in with no storage account (D-812). Rut's
        exchange sends her records to the drive first, so the exchange that ends a sign-up on the
        computer receives them.

        Args:
            name: The full name of the person who uses the computer, or of its place.

        Returns:
            The computer.
        """
        if name not in self._computers:
            drive = self.drive_office.cloud
            self._send_records_of(RUT, DRIVE_ROOT)
            self._open(name, ConsoleScript(), root=DRIVE_ROOT, cloud=drive)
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
        _send_founding_and_commitment(office, self.people[RUT], DRIVE_ROOT, COMMITMENT)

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

    def computer(self, name: str, *, cloud: FakeCloudStore | None = None) -> FoundingWorld:
        """Give a person's own computer, which opens at its first use.

        The computer reads Celia's cloud store, and its scripted storage signs the person in
        with her account and shares with it the folders that the coordinators shared.

        Args:
            name: The person's first name.
            cloud: The store that the computer reads from its first use on, such as a copy of an
                earlier state; None for Celia's store.

        Returns:
            The computer.
        """
        if name not in self._computers:
            account = INVITEES[name].account
            console = ConsoleScript(
                accounts={CLIENT.client_id: account}, shared=self._shares_of(name)
            )
            self._open(name, console, locale=self._locale_of(name), cloud=cloud)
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
            self._open(label, console, locale=self._locale_of(name))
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

    def copy_records(self, computer: FoundingWorld, *, of: str | None = None) -> None:
        """Land Celia's records on a computer where nobody signs up, arrived and counted.

        A sign-up needs no such help: its form reads the shared folder, and the exchange that ends
        it brings the records. A second computer registers its key without an exchange, so it also
        receives the records of its person's sign-up on the first (UC-44 V4.1).

        Args:
            computer: The computer that receives the records.
            of: The first name of the person whose second computer it is; None for a first one.
        """
        arrive(computer, *self.waiting(CELIA))
        if of is not None:
            arrive(computer, *self.made_on(self.computer(of)))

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
        self._send_records_of(CELIA, ROOT)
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
        """Hand a person's new key to a coordinator's computer, whose check countersigns it.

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
        made = self.made_on(laptop)
        coordinator.bus.hand_on_waiting(made)
        member.bus.hand_on_waiting(made)
        # The registration reaches the coordinator's computer in the first file of the new key,
        # which waits there until a coordinator's computer countersigns the key (UC-10 V6).
        held = key_of(laptop, self.people[name])
        registration = [record for record in made if record.type == COMPUTER_KEY_REGISTRATION]
        keep_waiting_records(coordinator.own, held, registration, coordinator.clock)
        self.told_before_stamp[name] = notices_of_waiting_keys(coordinator, self.people[by])
        key, signer = held.computer_key, self._key_here(by)
        land_on(coordinator, self.waiting(CELIA), self.celia_key)
        coordinator.console.writers[key] = INVITEES[name].account
        check_new_keys(coordinator, self.people[by], signer, ROOT, self.notices)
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

    def made_on(self, computer: FoundingWorld) -> list[Record]:
        """List every record that a computer made, those that it sent and those that wait.

        A sign-up ends with an exchange, so its records leave the outbox at once (UC-44 main.4).

        Args:
            computer: A computer of this world.

        Returns:
            The records, in the order they were made.
        """
        (name,) = [label for label, opened in self._computers.items() if opened is computer]
        return [*self._exchanges[name].sent, *computer.outbox.records_for(SHARED)]

    def holds_the_shared_folder(self, name: str) -> bool:
        """Tell whether a person's computer received every file of the shared folder.

        Only the exchange lands a record under the stamp of its file, since ``copy_records`` gives
        its records stamps of their own.

        Args:
            name: The person's first name.

        Returns:
            True when each record of each file lies in the computer's history under that stamp.
        """
        held = self.computer(name).arrivals.arrivals
        files = self._files[ROOT].files
        return bool(files) and all(
            ArrivalKey(stamp, record.identifier) in held
            for stamp, carried in files
            for record in carried
        )

    def _send_records_of(self, founder: str, root: str) -> None:
        """Put the file of a founder's new records into her shared folder, as her exchange does.

        Her records also stay in her outbox, where the steps of other flows read them.

        Args:
            founder: The coordinator who founded the organisation.
            root: The organisation's folder, whose files every computer that joins receives.
        """
        folder = self._files[root]
        sent = {record.identifier for _, carried in folder.files for record in carried}
        new = tuple(r for r in self.waiting(founder) if r.identifier not in sent)
        if new:
            folder.files.append((self._computers[founder].clock.now(), new))

    def signed_up_person(self, name: str) -> PersonId:
        """Give the person whom a computer's own sign-up created, from her waiting Person record.

        Args:
            name: The name under which the world keeps the computer.

        Returns:
            The person's identifier.
        """
        (person,) = {
            read_body(PersonBody, record).person
            for record in self.made_on(self._computers[name])
            if record.type == PERSON
        }
        return person

    def _key_here(self, name: str) -> ComputerKeyId:
        """Give the key of a coordinator's own computer, which signs her countersignatures."""
        return key_of(self._computers[name], self.people[name]).computer_key

    def _locale_of(self, name: str) -> str:
        """Give the locale of a person's computers, which ``open_laptop`` may have set."""
        return self._locales.get(name, "en_US")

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
        exchange = WorldExchange(self._files[root], lambda: self._computers[name])
        secrets = FakeComputerKeyStore() if beside is None else beside.secrets
        # Each core locks its files with a key of its own store, as its start does (D-880).
        self._stack.enter_context(data_folder_unlocked(folder, secrets))
        opened = self._stack.enter_context(
            founding_world(
                folder,
                locale=locale,
                cloud=cloud,
                secrets=secrets,
                organisation_root=root,
                console=console,
                clock=None if beside is None else beside.clock,
                exchange=exchange,
                stamps=FakeStampChecker(),
            )
        )
        self._computers[name], self._exchanges[name] = opened, exchange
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
    office: FoundingWorld, details: FoundingDetails, access: StorageAccess, commitment: str
) -> tuple[PersonId, str]:
    """Found an organisation on its founder's computer and write its commitment (D-992).

    Args:
        office: The founder's computer.
        details: The organisation's name and the founder's names and contact.
        access: The storage that holds the organisation, with the client and the founder's account.
        commitment: The commitment that the founder writes before she invites anyone.

    Returns:
        The founder and the organisation's join code.
    """
    office.service.found_organisation(access, PLACE, details)
    founder = _person_with_contact(office, StorageAccountId(details.contact))
    root = f"{PLACE}/{folder_name_of(details.organisation_name)}"
    _send_founding_and_commitment(office, founder, root, commitment)
    summary = office.service.get_founding_summary(access, PLACE, details.organisation_name)
    assert summary.join_code is not None, "a founding on a storage with accounts gives a join code"
    return founder, summary.join_code


def _send_founding_and_commitment(
    office: FoundingWorld, founder: PersonId, root: str, commitment: str
) -> None:
    """Write the founding, then the commitment, into the store as two files of the founder's key.

    The exchange would send them; the world writes the files. A joining computer therefore reads
    the founding record that the join code's fingerprint names, and the text of its form, through
    the real reading of a shared folder (D-772, D-959, D-1092). The founder writes the text after
    her founding went up, so it lies in her second file.

    Args:
        office: The founder's computer, which has just founded the organisation.
        founder: The founder, who writes the commitment.
        root: The organisation's folder «PACHA · name».
        commitment: The text that she writes (D-992).
    """
    signer = Ed25519Signer(key_of(office, founder).private)
    files = FounderFiles(office.cloud, root, organisation_of(office), signer)
    founding = office.outbox.records_for(SHARED)
    files.send(founding)
    office.service.write_confidentiality_commitment(founder, commitment)
    files.send(office.outbox.records_for(SHARED)[len(founding) :])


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
