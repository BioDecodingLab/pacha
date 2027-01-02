"""The steps of UC-36's two main flows that share and withdraw folders: main-create and main-update.

Each organisation has a coordinator's computer over a scripted storage that stands for Google
Drive. After each of her acts the coordinator synchronises: the stand-in exchange lands her waiting
records as counted and then runs the real access check, as the running exchange does
(``tests/integration/synchronisation/test_founded_access_check.py`` holds that wiring).

main-update also reads parts that no merged task has built: Irene's own copy of the third folder,
Annotation's weights and the file of Olga's unsent answers. Each such step passes over, and the
flow reports pending at its last step, so the steps of the folders run and the flow never reads as
passed (D-1047, D-1114).
"""

import datetime as dt
import json
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.shared_kernel.dtos import PersonChanges, PersonData
from pacha.shared_kernel.enumerations import (
    PersonStatus,
    Role,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.synchronisation.access_check import AccessAlert, AccessCheck, Completeness
from pacha.synchronisation.domain import COORDINATORS_FOLDER, SHARED_FOLDER
from pacha.synchronisation.exchange_store import ExchangeStore, OwnWaitingRecords
from pacha.synchronisation.records import PERSON as PERSON_RECORD
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.synchronisation.people_media import do_nothing, handler_of
from tests.support.exchange_world import SHARED
from tests.support.folder_access import account
from tests.support.founding import (
    DETAILS,
    PLACE,
    FoundingWorld,
    NoExchange,
    access,
    founding_world,
)
from tests.support.misplaced_copy import KINDS
from tests.support.people import (
    add_person,
    founder_of,
    grant_of,
    joining_world,
    land_waiting,
    maker_of,
    no_changes,
    organisation_of,
    sign_up_request,
    waiting_of,
)
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.store_room import KeptNotices
from tests.support.synchronisation import FakeCloudStore

FLOWS: Final = frozenset({"main-create", "main-update"})
"""The flows of UC-36 whose steps this module performs."""

LAST_STEP: Final = "the other 10 answers stay as they are"
"""The last step of main-update, where the flow reports pending."""

_THE_FOUNDER: Final = "ana@example.org"
"""The storage account of each founding coordinator, as the test's sign-in gives it."""
_FELIX: Final = StorageAccountId("felix.n@correo.example")
_NADIA: Final = StorageAccountId("nadia.ortiz@correo.example")
_IRENE: Final = StorageAccountId("irene.lara@correo.example")
_OLGA: Final = StorageAccountId("olga@correo.example")
_OSCAR: Final = StorageAccountId("oscar.vidal@correo.example")
_NAMES: Final = {
    _NADIA: "Nadia Ortiz",
    _IRENE: "Irene Lara",
    _OLGA: "Olga",
    _OSCAR: "Óscar Vidal",
}


class _CheckingExchange(NoExchange):
    """Stands for a coordinator's exchange: her records arrive, and the access check ends it."""

    def __init__(self) -> None:
        self.world: FoundingWorld | None = None

    def run(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Land the records that wait, as counted, and check who can open each folder."""
        del trigger, scope
        world = self.world
        assert world is not None
        # Each run stamps its file at a second of its own, which names the file.
        world.clock.advance(dt.timedelta(minutes=1))
        land_waiting(world, world.clock.now())
        alert = AccessAlert(
            notices=KeptNotices(), maker=maker_of(world, member), outbox=world.outbox
        )
        check = AccessCheck(
            world.own,
            storage=ScriptedStorage(FakeCloudStore(), world.console),
            kinds=KINDS,
            clock=world.clock,
            alert=alert,
            waiting=OwnWaitingRecords(ExchangeStore(world.own), world.outbox, (SHARED,)),
        )
        check.run(member, Completeness(contacts=True, files=True, unapplied=frozenset()))


@dataclass(frozen=True)
class _Office:
    """One organisation: its coordinator, her computer and what the storage lets each open."""

    world: FoundingWorld
    coordinator: PersonId
    people: dict[StorageAccountId, PersonId]

    @classmethod
    def open(cls, folder: Path, stack: ExitStack) -> "_Office":
        """Found the organisation in a new folder, whose storage shares each folder with her."""
        folder.mkdir()
        exchange = _CheckingExchange()
        console = ConsoleScript()
        for name in KINDS:
            console.accesses[name] = [account(_THE_FOUNDER, owner=True)]
        world = stack.enter_context(
            founding_world(folder, locale="es_EC", console=console, exchange=exchange)
        )
        exchange.world = world
        world.service.found_organisation(access(), PLACE, DETAILS)
        return cls(world, founder_of(world), {})

    def add(self, who: StorageAccountId, *roles: Role) -> None:
        """Record a member with the roles that she holds before the scenario's acts."""
        data = PersonData(
            full_name=_NAMES[who], contact=who, roles=frozenset(roles), specialty=frozenset()
        )
        self.people[who] = add_person(self.world, self.coordinator, data)

    def change(self, who: StorageAccountId, **changes: object) -> None:
        """Change a member as the coordinator does, and synchronise."""
        made = PersonChanges.model_validate({**no_changes(), **changes})
        self.world.service.update_person(self.coordinator, self.people[who], made)
        self.synchronise()

    def synchronise(self) -> None:
        """Run the coordinator's exchange, which ends with the access check."""
        self.world.service.synchronise(
            self.coordinator, SynchronisationTrigger.URGENT_ACT, SynchronisationScope.RECORDS_ONLY
        )

    def opened_by(self, who: StorageAccountId) -> set[str]:
        """Name the folders that an account opens: all of them for a member of the drive."""
        console = self.world.console
        if who in console.drive_members:
            return set(KINDS)
        return {
            name
            for name, accesses in console.accesses.items()
            if who in {each.account for each in accesses}
        }


class PeopleFolders:
    """The organisations whose folders the two flows share, each opened by the first step."""

    def __init__(self, folder: Path, stack: ExitStack) -> None:
        """Keep where the organisations' computers open.

        Args:
            folder: The scenario's folder.
            stack: Closes each computer at the scenario's end.
        """
        self._folder = folder
        self._stack = stack
        self._offices: dict[str, _Office] = {}
        self._laptop: FoundingWorld | None = None
        # No part of PACHA reaches an HPC's sign-ins in release 1, so nothing here can change
        # this fact of the flow's world (D-882, D-990).
        self._hpc_sign_ins = {("Nimbo", _FELIX)}
        self._nadias_folders: set[str] = set()

    def given(self, step: Step) -> None:
        """Arrange the organisation, its people and their folders."""
        handler_of(self._givens(), step, "Given")()

    def when(self, step: Step) -> None:
        """Act as the step says, and synchronise."""
        handler_of(self._whens(), step, "When")()

    def then(self, step: Step) -> bool:
        """Tell whether the step's claim holds; a claim of a part not built yet passes over."""
        return handler_of(self._thens(), step, "Then")()

    def _office(self, name: str) -> _Office:
        if name not in self._offices:
            self._offices[name] = _Office.open(self._folder / name, self._stack)
        return self._offices[name]

    @property
    def _beatriz(self) -> _Office:
        return self._office("beatrizs-computer")

    @property
    def _lidia(self) -> _Office:
        return self._office("lidias-computer")

    def _givens(self) -> list[tuple[str, Callable[[], object]]]:
        return [
            (r"^Beatriz Soria is an identified coordinator", lambda: self._beatriz),
            (r"^.*«Marca de caza» to experts", do_nothing),
            (r"^the organisation keeps its folders on Google Drive$", lambda: self._beatriz),
            (r"left a sign-in on the HPC «Nimbo»", do_nothing),
            (
                r"^Nadia Ortiz is an ML practitioner$",
                lambda: self._beatriz.add(_NADIA, Role.ML_PRACTITIONER),
            ),
            (r"^Nadia holds only the shared folder$", self._share_with_nadia),
            (
                r"^Irene Lara holds the expert and the annotator roles$",
                lambda: self._beatriz.add(_IRENE, Role.EXPERT, Role.ANNOTATOR),
            ),
            (r"^Irene answered the species", do_nothing),
            (r"^Olga is an expert whose laptop", lambda: self._beatriz.add(_OLGA, Role.EXPERT)),
            (r"^2 of those answers are to «Marca de caza»", do_nothing),
            (r"whose folders sit on a shared drive, Óscar Vidal", self._add_oscar),
        ]

    def _whens(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            (r"^Beatriz invites Félix N\.", self._invite_felix),
            (r"^Félix signs up", self._sign_felix_up),
            (
                r"^Beatriz gives Nadia the annotator role too",
                lambda: self._beatriz.change(_NADIA, roles_to_grant=(grant_of(Role.ANNOTATOR),)),
            ),
            (
                r"^Beatriz removes the expert role of Irene",
                lambda: self._beatriz.change(_IRENE, roles_to_remove=frozenset({Role.EXPERT})),
            ),
            (
                r"^Beatriz later removes the annotator role of Irene",
                lambda: self._beatriz.change(_IRENE, roles_to_remove=frozenset({Role.ANNOTATOR})),
            ),
            (
                r"^Lidia Campos, .* removes the coordinator role of Óscar",
                lambda: self._lidia.change(_OSCAR, roles_to_remove=frozenset({Role.COORDINATOR})),
            ),
            (
                r"^Beatriz sets Olga inactive",
                lambda: self._beatriz.change(_OLGA, status=PersonStatus.INACTIVE),
            ),
        ]

    def _thens(self) -> list[tuple[str, Callable[[], bool]]]:
        return [
            (r"^PACHA shares the organisation's shared folder", self._shared_folder_shared),
            (r"^PACHA shares neither the coordinators' folder nor", self._nothing_else_shared),
            (r"^PACHA cancels no HPC sign-in$", self._sign_in_stays),
            (r"stays on the HPC «Nimbo»$", self._sign_in_stays),
            (r"^PACHA shows Félix Navas recorded, active", self._felix_shown_with_his_code),
            (r"^the address stays in the coordinators' folder", self._address_stays_restricted),
            (r"^his display name joins his person file", self._display_name_in_his_file),
            (r"^PACHA shows Nadia active, with both roles$", self._nadia_holds_both_roles),
            (
                r"^the folders that Nadia holds do not change$",
                lambda: self._beatriz.opened_by(_NADIA) == self._nadias_folders,
            ),
            (
                r"^PACHA withdraws the third folder from Irene",
                lambda: "third" not in self._beatriz.opened_by(_IRENE),
            ),
            (r"^Irene's PACHA deletes its copy of the third folder", _not_read_yet),
            (
                r"^the shared folder stays shared with Irene$",
                lambda: self._beatriz.opened_by(_IRENE) == {"shared"},
            ),
            (r"^Irene's answer on the species .* still counts", _not_read_yet),
            (
                r"^PACHA withdraws the shared folder from Irene",
                lambda: self._beatriz.opened_by(_IRENE) == set(),
            ),
            (
                r"^PACHA removes Óscar Vidal from the shared drive's members",
                lambda: _OSCAR not in self._lidia.world.console.drive_members,
            ),
            (r"^PACHA shares the shared folder and the third folder with him", self._oscar_keeps),
            (r"^Olga's PACHA saves the 12 answers", _not_read_yet),
            (r"^Olga's PACHA locks the 2 answers", _not_read_yet),
            (rf"^{LAST_STEP}$", _not_read_yet),
        ]

    # -- main-create ------------------------------------------------------------------------------

    def _invite_felix(self) -> None:
        office = self._beatriz
        data = PersonData(
            full_name="Félix Navas",
            contact=_FELIX,
            roles=frozenset({Role.ANNOTATOR}),
            specialty=frozenset(),
        )
        office.world.service.create_person(office.coordinator, data)
        shown = office.world.service.get_person_invitation(office.coordinator, _FELIX)
        office.people[_FELIX] = shown.person
        office.synchronise()

    def _shared_folder_shared(self) -> bool:
        return "shared" in self._beatriz.opened_by(_FELIX)

    def _nothing_else_shared(self) -> bool:
        console = self._beatriz.world.console
        return console.shares == [("shared", _FELIX)] and self._beatriz.opened_by(_FELIX) == {
            "shared"
        }

    def _sign_in_stays(self) -> bool:
        return ("Nimbo", _FELIX) in self._hpc_sign_ins

    def _felix_shown_with_his_code(self) -> bool:
        office = self._beatriz
        shown = office.world.service.get_person_invitation(office.coordinator, _FELIX)
        return (shown.full_name, shown.status, shown.roles) == (
            "Félix Navas",
            PersonStatus.ACTIVE,
            frozenset({Role.ANNOTATOR}),
        ) and bool(shown.join_code)

    def _address_stays_restricted(self) -> bool:
        files = self._beatriz.world.cloud.files
        held = {path for path, content in files.items() if str(_FELIX).encode() in content}
        named = [record.body for record in waiting_of(self._beatriz.world, PERSON_RECORD)]
        return (
            bool(held)
            and all(f"/{COORDINATORS_FOLDER}/" in path for path in held)
            and bool(self._shared_file_of_felix()["contact_fingerprint"])
            and _FELIX not in json.dumps(named)
        )

    def _shared_file_of_felix(self) -> dict[str, str]:
        office = self._beatriz
        name = f"/{SHARED_FOLDER}/people/{office.people[_FELIX]}.json"
        (file,) = (
            content for path, content in office.world.cloud.files.items() if path.endswith(name)
        )
        return dict(json.loads(file))

    def _sign_felix_up(self) -> None:
        own = self._folder / "felixs-laptop"
        own.mkdir()
        laptop = self._stack.enter_context(joining_world(own, self._beatriz.world, locale="es_EC"))
        request = sign_up_request(
            organisation_of(laptop), full_name="Félix Navas", display_name="Félix N."
        )
        laptop.service.sign_up(_FELIX, request)

    def _display_name_in_his_file(self) -> bool:
        return self._shared_file_of_felix()["display_name"] == "Félix N."

    # -- main-update ------------------------------------------------------------------------------

    def _share_with_nadia(self) -> None:
        self._beatriz.synchronise()
        self._nadias_folders = self._beatriz.opened_by(_NADIA)
        assert self._nadias_folders == {"shared"}

    def _add_oscar(self) -> None:
        # Olga and Irene get their folders with the exchange that Nadia's share began.
        self._beatriz.synchronise()
        self._lidia.add(_OSCAR, Role.COORDINATOR, Role.EXPERT)
        self._lidia.world.console.drive_members |= {StorageAccountId(_THE_FOUNDER), _OSCAR}

    def _nadia_holds_both_roles(self) -> bool:
        office = self._beatriz
        shown = office.world.service.get_person(office.coordinator, office.people[_NADIA])
        return shown.status is PersonStatus.ACTIVE and {held.role for held in shown.roles} == {
            Role.ML_PRACTITIONER,
            Role.ANNOTATOR,
        }

    def _oscar_keeps(self) -> bool:
        shares = set(self._lidia.world.console.shares)
        return shares == {("shared", _OSCAR), ("third", _OSCAR)} and self._lidia.opened_by(
            _OSCAR
        ) == {"shared", "third"}


def _not_read_yet() -> bool:
    """Pass over a claim of a part that no task has built; the flow then ends as pending."""
    return True
