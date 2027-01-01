"""The scenario binding of UC-36, Manage people: the flows whose steps the module can realise.

V9 and V10 read Media's queries through ``people_media``, and V12 reads Annotation's through
``people_answers``. ``people_folders`` shares and withdraws the folders of main-create and
main-update. The other flows run against the service, which reads a person's assignments,
counts and backups from the owners' files that ``people_work`` arranges. A flow that needs a part
that no merged task has built reports pending with that part's name: ``_WAITING`` lists the flows
that wait. Each stops at its first step, except main-update and main-delete, which stop at their
last one (D-1047, D-1114).
"""

import datetime as dt
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import (
    BackupHeld,
    PeopleListing,
    PersonChanges,
    PersonData,
    PersonDetail,
    PersonListItem,
    RolePermissions,
)
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    DestructiveEffect,
    FolderKind,
    InterfaceLanguage,
    PersonStatus,
    Role,
)
from pacha.shared_kernel.errors import ContractError
from pacha.shared_kernel.identifiers import (
    ComputerId,
    ComputerKeyId,
    PersonId,
)
from pacha.synchronisation import errors
from pacha.synchronisation.domain import (
    COORDINATORS_FOLDER,
    SHARED_FOLDER,
    ComputerKey,
)
from pacha.synchronisation.erased_person_files import ErasedPersonFiles
from pacha.synchronisation.records import ROLE_GRANT, RecordMaker
from pacha.synchronisation.role_use_cases import SURVEY_DESIGN, SURVEYS_WITHOUT_DEPLOYMENTS
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.synchronisation.people_answers import FLOWS as PEOPLE_ANSWERS_FLOWS
from tests.scenario_bindings.synchronisation.people_answers import PeopleAnswers
from tests.scenario_bindings.synchronisation.people_folders import FLOWS as PEOPLE_FOLDERS_FLOWS
from tests.scenario_bindings.synchronisation.people_folders import LAST_STEP, PeopleFolders
from tests.scenario_bindings.synchronisation.people_media import FLOWS as PEOPLE_MEDIA_FLOWS
from tests.scenario_bindings.synchronisation.people_media import PeopleMedia
from tests.scenario_bindings.synchronisation.people_work import PeopleWork, WorkReaders
from tests.support.clock import START, FakeClock
from tests.support.founding import (
    DETAILS,
    PLACE,
    FoundingWorld,
    access,
    founding_world,
)
from tests.support.notice_audience import act
from tests.support.people import (
    LENA_ACCOUNT,
    add_person,
    blanked_by,
    deliver,
    files_erased_by,
    founder_of,
    grant_of,
    joining_world,
    keep_arrived,
    land_waiting,
    name_person,
    no_changes,
    organisation_of,
    person_row,
    set_inactive,
    sign_up_request,
    waiting_of,
)
from tests.support.waiting_work import Held

_ANONYMISED_NAME: Final = "Persona anonimizada 1"
_BOTH: Final = frozenset({Role.EXPERT, Role.ANNOTATOR})
"""Olga's roles once Celia's change reached Beatriz's computer (UC-36 E8)."""
_EVA: Final = "Eva Durán"

# The flows whose operations all have bodies but whose steps need a part that no merged task has
# built, each with that part.
_FELIX: Final = "Félix N."
_FELIX_ADDRESS: Final = "felix.n@correo.example"
_DELETION_UNREAD: Final = (
    f"{PENDING} UC-36 flow main-delete waits for the erasure on a former member's own laptop"
    " (S-LOST-ERASE), the backup run that drops his person files (M11) and the end of his key,"
    " which the design page keeps open"
)
_HUGOS_BATCH: Final = "LOM25-1010-4c1d"
_SARAS_BATCH: Final = "LOM25-1002-7f3a"
_SARAS_OLD_BATCH: Final = "LOM25-0918-3a6e"
_SARA: Final = "Sara Gil"
_NADIA: Final = "Nadia Ortiz"
_THE_DISK: Final = "COPIA-A4"
_LAPTOP_SEEN: Final = START.replace(hour=7, minute=50)
_SHARED_COMPUTER_SEEN: Final = START - dt.timedelta(minutes=2)
_BACKUP_ENDED: Final = START.replace(hour=23, minute=0)
"""The end of the disk's last run, the evening before Beatriz deletes Félix's record."""
_WAITING: Final = {
    "main-update": "the third folder's copy on a member's own computer (S-LOST-FOLDER),"
    " Annotation's weights and the locked file of unsent answers (D-355)",
    "V2": "bindings for its steps: its first Given, «Alba Reyes signed up ...», is unbound",
    "V3": "cancelling HPC sign-ins before a share (UC-33 V6, D-990)",
    "V4": "the steps of a stolen laptop's revocation, which no binding holds yet",
    "V6": "a second organisation on the same computer (D-776)",
    "V11": "a sign-up on a network drive that waits for a role (UC-44 E3)",
    "E1": "the arrival check of two invitations of one account (CE-7, D-896)",
    "E12": "the steps of a revocation while the store is full, which no binding holds yet",
}


def _pend(flow: str) -> None:
    """Report a flow as pending, with the part that it waits for."""
    pytest.skip(f"{PENDING} UC-36 flow {flow} waits for {_WAITING[flow]}")


@contextmanager
def open_world(folder: Path) -> Iterator["_Uc36"]:
    """Open the computer of the founding coordinator, Beatriz, in the folder of one scenario.

    The computer reports the locale «es_EC», so each person recorded on it starts in Spanish
    (D-775), and V8 changes a language that differs from the start. A second computer, a
    member's laptop, joins the organisation for the acts that a member signs herself.

    Args:
        folder: The folder of the scenario; it holds the module's file and the outbox's file.

    Yields:
        The world, which the scenario arranges, acts on and reads.
    """
    clock = FakeClock()
    # V12 and E3 read Annotation's file through its own service too, so one file serves both.
    others = folder / "annotation"
    readers = WorkReaders.over(others, folder, clock)
    with (
        ExitStack() as stack,
        founding_world(
            folder,
            locale="es_EC",
            clock=clock,
            assignments=readers.assignments,
            activity=readers.activity,
        ) as world,
    ):
        world.service.found_organisation(access(), PLACE, DETAILS)
        own = folder / "laptop"
        own.mkdir()
        founder = founder_of(world)
        # V9 and V10 read Media's backups and media beside the people, on a second world.
        media = PeopleMedia.open(world, founder, folder, stack)
        # V12 reads Annotation's answers and the shell's notices beside the people.
        answers = PeopleAnswers.open(world, founder, folder, stack)
        work = PeopleWork.in_folder(others, clock)
        with joining_world(own, world, locale="es_EC") as laptop:
            folders = PeopleFolders(folder, stack)
            yield _Uc36(world, founder, work, laptop, media, answers, folders)


# pylint: disable-next=too-many-instance-attributes  # One field for each answer that a Then step reads.
class _Uc36:
    """The world of one scenario of UC-36, as the harness drives it."""

    def __init__(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # One argument for each world that a scenario of UC-36 reads.
        self,
        world: FoundingWorld,
        coordinator: PersonId,
        work: PeopleWork,
        laptop: FoundingWorld,
        media: PeopleMedia,
        answers: PeopleAnswers,
        folders: PeopleFolders,
    ) -> None:
        self._world = world
        self._laptop = laptop
        self._coordinator = coordinator
        self._work = work
        self._media = media
        self._answers = answers
        self._folders = folders
        self._people: dict[str, PersonId] = {}
        self._listing: PeopleListing | None = None
        self._permissions: list[RolePermissions] = []
        self._warning: PersonListItem | None = None
        self._shown: PersonDetail | None = None
        self._refused: Exception | None = None
        self._edit: PersonChanges | None = None
        self._draft: PersonData | None = None
        self._before: tuple[bytes, int] | None = None
        self._notes_signed = False

    # -- The harness's three kinds of step ---------------------------------------------------

    def given(self, step: Step) -> None:
        """Arrange what a Given step states."""
        if step.flow in PEOPLE_MEDIA_FLOWS:
            self._media.given(step)
            return
        if step.flow in PEOPLE_ANSWERS_FLOWS:
            self._answers.given(step)
            return
        if step.flow in PEOPLE_FOLDERS_FLOWS:
            self._folders.given(step)
            return
        self._run(step, self._givens())

    def when(self, step: Step) -> None:
        """Carry out the act of a When step through the service."""
        if step.flow in PEOPLE_MEDIA_FLOWS:
            self._media.when(step)
            return
        if step.flow in PEOPLE_ANSWERS_FLOWS:
            self._answers.when(step)
            return
        if step.flow in PEOPLE_FOLDERS_FLOWS:
            self._folders.when(step)
            return
        self._run(step, self._whens())

    def then(self, step: Step) -> bool:
        """Read what a Then step states, through queries only."""
        if step.flow in PEOPLE_MEDIA_FLOWS:
            return self._media.then(step)
        if step.flow in PEOPLE_ANSWERS_FLOWS:
            return self._answers.then(step)
        if step.flow in PEOPLE_FOLDERS_FLOWS:
            holds = self._folders.then(step)
            if step.text == LAST_STEP:
                _pend(step.flow)
            return holds
        for pattern, reading in self._thens():
            if re.search(pattern, step.text):
                return reading()
        message = f"UC-36 has no reading of «{step.text}»"
        raise AssertionError(message)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return b"|".join([self._world.snapshot(), self._media.snapshot(), self._answers.snapshot()])

    def _run(self, step: Step, table: list[tuple[str, Callable[[], None]]]) -> None:
        """Pend a waiting flow, or perform the first entry of a table whose pattern matches."""
        if step.flow in _WAITING:
            _pend(step.flow)
        for pattern, perform in table:
            if re.search(pattern, step.text):
                perform()
                return
        message = f"UC-36 has no binding of «{step.text}»"
        raise AssertionError(message)

    # -- Arrangements ---------------------------------------------------------------------------

    def _givens(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            (r"^Beatriz Soria is an identified coordinator", lambda: None),
            (r"«Marca de caza» to experts", lambda: None),
            (r"^Beatriz Soria and Celia are the organisation's two", self._add_celia),
            (r"^Celia is the organisation's second active coordinator", self._add_celia),
            (r"^Celia is the organisation's second coordinator$", self._celia_signs_up),
            (r"^Beatriz opens the record of Olga, an expert", self._open_olga),
            (r"^Beatriz's change gives Olga the ML practitioner", self._give_olga_training),
            (r"^Sara Gil is an active annotator who holds", self._add_sara),
            (r"^Sara Gil is an active annotator with the address", self._invite_sara),
            (r"^Sara signed up with the display name", self._name_sara),
            (r"^Sara holds the assignments", self._give_sara_her_batches),
            (r"^Sara's laptop at home last synchronised", self._connect_saras_computers),
            (r"^neither computer of Sara has its key revoked", lambda: None),
            (r"^Sara has imported, started and accepted nothing", lambda: None),
            (r"^Celia, a coordinator, imported card", self._import_by_celia),
            (r"^Beatriz invited Félix N\. on", self._add_felix),
            (r"^nothing points at Félix N\.", lambda: None),
            (r"^Beatriz keeps the backup disk", self._keep_the_disk),
            (r"^Olga is an expert$", self._olga_signs_up),
            (r"^Eva Durán is an active annotator since 2025", self._add_first_eva),
            (r"^Nadia Ortiz was anonymised", self._add_anonymised_nadia),
            (r"^Mario Pons is inactive since", self._add_mario),
            (r"^Hugo holds the open assignment", self._add_hugo_with_an_assignment),
            (r"^Hugo is an active annotator$", lambda: None),
            (r"^Nadia Ortiz, an ML practitioner, is active and started two", self._add_nadia),
            (r"^Nadia asks that her name not stay", lambda: None),
            (r"^Beatriz is the organisation's only active coordinator", self._beatriz_is_expert),
            (r"^Hugo, an annotator, works on the organisation's computer", self._hugo_signs_up),
        ]

    def _add(self, name: str, contact: str, *roles: Role) -> PersonId:
        data = PersonData(
            full_name=name, contact=contact, roles=frozenset(roles), specialty=frozenset()
        )
        person = add_person(self._world, self._coordinator, data)
        self._people[name] = person
        return person

    def _olga_signs_up(self) -> None:
        # Olga changes her language from her own record, which her own computer signs (UC-36
        # V8), so she signs up on her laptop and Beatriz gives her the expert role.
        self._sign_up_on_laptop("Olga", Role.EXPERT)

    def _celia_signs_up(self) -> None:
        # Celia's change reaches Beatriz's computer by a synchronisation (UC-36 E8), so she
        # signs up on the second computer and acts there as a coordinator.
        self._sign_up_on_laptop("Celia", Role.COORDINATOR)

    def _sign_up_on_laptop(self, name: str, role: Role) -> None:
        laptop = self._laptop
        request = sign_up_request(organisation_of(laptop), full_name=name, display_name=name)
        laptop.service.sign_up(LENA_ACCOUNT, request)
        deliver(laptop, self._world)
        # A member's full name reaches the coordinator's computer through her person file, so
        # the arrangement finds her by the display name that her record carries (D-770).
        row = self._world.own.connection.execute(
            'SELECT "id" FROM "person" WHERE "display_name" = ?', (name,)
        ).fetchone()
        person = PersonId(uuid.UUID(row[0]))
        self._people[name] = person
        changes = PersonChanges.model_validate(
            {**no_changes(), "roles_to_grant": (grant_of(role),)}
        )
        self._world.service.update_person(self._coordinator, person, changes)
        deliver(self._world, laptop)

    def _open_olga(self) -> None:
        olga = self._add("Olga", "olga@correo.example", Role.EXPERT)
        # Celia's computer receives Olga's records before Celia changes her.
        deliver(self._world, self._laptop)
        self._shown = self._world.service.get_person(self._coordinator, olga)

    def _give_olga_training(self) -> None:
        self._edit = PersonChanges.model_validate(
            {**no_changes(), "roles_to_grant": (grant_of(Role.ML_PRACTITIONER),)}
        )

    def _add_celia(self) -> None:
        self._add("Celia", "celia@correo.example", Role.COORDINATOR)

    def _add_sara(self) -> None:
        self._invite_sara()
        self._give_sara_her_batches()

    def _invite_sara(self) -> None:
        self._add(_SARA, "sara.gil@correo.example", Role.ANNOTATOR)

    def _name_sara(self) -> None:
        name_person(self._world, self._coordinator, self._people[_SARA], "Sara G.")

    def _give_sara_her_batches(self) -> None:
        sara = self._people[_SARA]
        self._work.work_on(sara, _SARAS_BATCH, percent=12)
        self._work.hold(sara, _SARAS_OLD_BATCH, Held(issued=14, state=AssignmentState.COMPLETE))

    def _connect_saras_computers(self) -> None:
        for seen in (_LAPTOP_SEEN, _SHARED_COMPUTER_SEEN):
            self._connect_computer(self._people[_SARA], seen)

    def _connect_computer(self, person: PersonId, seen: dt.datetime) -> None:
        """Register a computer of a person, whose last record file arrived at an instant."""
        world = self._world
        key = ComputerKey.create(person, clock=world.clock)
        registration = key.record_of(RecordMaker(world.clock, key.computer_key))
        world.bus.hand_on_waiting([registration])
        keep_arrived(world.own, registration, arrived_at=seen)

    def _import_by_celia(self) -> None:
        self._add_celia()
        self._work.import_card(self._people["Celia"], "LOM03_R2")

    def _add_felix(self) -> None:
        felix = self._add(_FELIX, _FELIX_ADDRESS, Role.ANNOTATOR)
        name_person(self._world, self._coordinator, felix, _FELIX)
        self._connect_computer(felix, self._world.clock.now())

    def _keep_the_disk(self) -> None:
        self._work.run_backup(_THE_DISK, _BACKUP_ENDED)

    def _add_first_eva(self) -> None:
        self._add(_EVA, "eva.d@correo.example", Role.ANNOTATOR)

    def _add_anonymised_nadia(self) -> None:
        self._add_nadia()
        nadia, world = self._people[_NADIA], self._world
        world.own.connection.execute(
            'UPDATE "person" SET "anonymised" = 1, "display_name" = ?, "full_name" = NULL,'
            ' "contact" = NULL WHERE "id" = ?',
            (_ANONYMISED_NAME, str(nadia)),
        )
        world.own.connection.commit()
        set_inactive(world, self._coordinator, nadia)

    def _add_mario(self) -> None:
        mario = self._add("Mario Pons", "mario@correo.example", Role.ANNOTATOR)
        keep_arrived(self._world.own, act("Answer", mario))
        set_inactive(self._world, self._coordinator, mario)

    def _add_hugo_with_an_assignment(self) -> None:
        # Both the refusal and the list that the screen shows come from Annotation's file.
        hugo = self._add("Hugo", "hugo@correo.example", Role.ANNOTATOR)
        self._answers.world.people.give(hugo, Role.ANNOTATOR)
        self._work.hold(hugo, _HUGOS_BATCH, Held())

    def _add_nadia(self) -> None:
        nadia = self._add(_NADIA, "nadia@correo.example", Role.ML_PRACTITIONER)
        self._work.start_training_runs(nadia, 2)

    def _beatriz_is_expert(self) -> None:
        changes = PersonChanges.model_validate(
            {**no_changes(), "roles_to_grant": (grant_of(Role.EXPERT),)}
        )
        self._world.service.update_person(self._coordinator, self._coordinator, changes)

    def _hugo_signs_up(self) -> None:
        self._sign_up_on_laptop("Hugo", Role.ANNOTATOR)

    # -- Acts -----------------------------------------------------------------------------------

    def _whens(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            (r"^Beatriz asks for the people$", lambda: self._list(None)),
            (
                r"^Beatriz asks for the people with the annotator",
                lambda: self._list(Role.ANNOTATOR),
            ),
            (r"^Beatriz asks what each role allows", self._ask_permissions),
            (r"^Olga opens «Tu registro»", self._choose_english),
            (r"^Beatriz invites (a|the) new volunteer", self._check_name),
            (r"^Beatriz opens the other record", self._open_first_eva),
            (r"^Beatriz confirms that it is another person", self._record_second_eva),
            (r"^Beatriz selects her own record to set herself", self._set_herself_inactive),
            (r"^Nadia comes back in 2027", self._grant_anonymised),
            (r"^Celia gives Olga the annotator role too", self._celia_gives_annotator),
            (r"^Beatriz saves$", self._save_olga),
            (r"^Beatriz changes Olga's roles again", self._give_olga_training),
            (r"^Beatriz starts to invite Félix N\.", self._start_to_invite),
            (r"^Beatriz withdraws, since the start date", self._withdraw),
            (r"^Beatriz tries to delete Mario Pons", self._delete_mario),
            (r"^Beatriz selects Sara Gil", self._open_sara),
            (r"^Beatriz deletes the record of Félix N\.", self._delete_felix),
            (r"^the next backup run on COPIA-A4 ends", self._run_the_backup_again),
            (r"^Beatriz sets Hugo inactive", lambda: self._retire("Hugo")),
            (r"^Beatriz invites Félix N\. with .* leaves the address", lambda: self._invite("")),
            (r"^Beatriz gives felix\.n@correo", lambda: self._invite(_FELIX_ADDRESS)),
            (r"^Beatriz anonymises Nadia Ortiz's record", self._anonymise_nadia),
            (r"^Beatriz sets Nadia inactive and anonymises", self._retire_and_anonymise_nadia),
            (r"^Beatriz removes her own coordinator role", self._leave_the_coordination),
            (r"^Beatriz lists the people$", lambda: self._list(None)),
            (r"^Hugo tries to disconnect that same computer", self._disconnect_hugos_computer),
        ]

    def _attempt(self, act_of_hers: Callable[[], None]) -> None:
        """Carry out an act and keep its refusal; None when PACHA accepted it."""
        self._refused = None
        try:
            act_of_hers()
        except (ContractError, ValueError) as refusal:
            self._refused = refusal

    def _start_to_invite(self) -> None:
        # The window holds what she enters, and no operation runs until she saves (UC-36 V1).
        self._before = (self._world.snapshot(), self._people_count())
        self._draft = PersonData(
            full_name=_FELIX, contact="", roles=frozenset({Role.ANNOTATOR}), specialty=frozenset()
        )

    def _withdraw(self) -> None:
        self._draft = None

    def _invite(self, contact: str) -> None:
        data = PersonData(
            full_name=_FELIX,
            contact=contact,
            roles=frozenset({Role.ANNOTATOR}),
            specialty=frozenset(),
        )
        self._attempt(lambda: self._world.service.create_person(self._coordinator, data))

    def _delete_mario(self) -> None:
        mario = self._people["Mario Pons"]
        self._attempt(lambda: self._world.service.delete_person(self._coordinator, mario))

    def _open_sara(self) -> None:
        self._shown = self._world.service.get_person(self._coordinator, self._people[_SARA])

    def _delete_felix(self) -> None:
        felix = self._people[_FELIX]
        self._world.clock.advance(dt.timedelta(days=1))
        self._world.service.delete_person(self._coordinator, felix)
        self._exchange_the_erasure_of(felix)

    def _run_the_backup_again(self) -> None:
        self._work.run_backup(_THE_DISK, self._world.clock.now() + dt.timedelta(hours=1))

    def _retire(self, name: str) -> None:
        changes = PersonChanges.model_validate({**no_changes(), "status": PersonStatus.INACTIVE})
        person = self._people[name]
        self._attempt(lambda: self._world.service.update_person(self._coordinator, person, changes))

    def _anonymise_nadia(self) -> None:
        nadia = self._people[_NADIA]
        self._attempt(lambda: self._world.service.anonymise_person(self._coordinator, nadia))

    def _retire_and_anonymise_nadia(self) -> None:
        nadia, world = self._people[_NADIA], self._world
        self._retire(_NADIA)
        warning = world.service.get_anonymisation_warning(self._coordinator, nadia)
        assert DestructiveEffect.NAME_AND_CONTACT_ERASED in warning.effects
        self._anonymise_nadia()
        self._exchange_the_erasure_of(nadia)

    def _exchange_the_erasure_of(self, person: PersonId) -> None:
        """Bring the notes of erasure through the arrival check, which erases the files next."""
        world = self._world
        self._notes_signed = files_erased_by(world, self._coordinator, person)
        land_waiting(world, world.clock.now())
        root = next(iter(world.cloud.files)).rpartition(f"/{SHARED_FOLDER}/")[0]
        folders = {
            FolderKind.SHARED_FOLDER: f"{root}/{SHARED_FOLDER}",
            FolderKind.COORDINATORS_FOLDER: f"{root}/{COORDINATORS_FOLDER}",
        }
        ErasedPersonFiles(world.own, world.cloud, folders, world.clock).remove(self._coordinator)

    def _leave_the_coordination(self) -> None:
        changes = PersonChanges.model_validate(
            {**no_changes(), "roles_to_remove": frozenset({Role.COORDINATOR})}
        )
        self._attempt(
            lambda: self._world.service.update_person(self._coordinator, self._coordinator, changes)
        )

    def _disconnect_hugos_computer(self) -> None:
        hugo, own = self._people["Hugo"], self._laptop.own.connection
        computer, key = own.execute(
            'SELECT "computer", "computer_key" FROM "computer_key" WHERE "person" = ?', (str(hugo),)
        ).fetchone()
        self._before = (self._laptop.snapshot(), 0)
        self._attempt(
            lambda: self._laptop.service.disconnect_computer(
                hugo, ComputerId(uuid.UUID(computer)), ComputerKeyId(key)
            )
        )

    def _list(self, role: Role | None) -> None:
        self._listing = self._world.service.get_people_listing(self._coordinator, role, None)

    def _ask_permissions(self) -> None:
        self._permissions = self._world.service.list_role_permissions(self._coordinator)

    def _choose_english(self) -> None:
        self._laptop.service.change_language(self._people["Olga"], InterfaceLanguage.ENGLISH)

    def _check_name(self) -> None:
        self._warning = self._world.service.get_person_by_full_name(self._coordinator, _EVA)

    def _open_first_eva(self) -> None:
        self._shown = self._world.service.get_person(self._coordinator, self._people[_EVA])

    def _record_second_eva(self) -> None:
        data = PersonData(
            full_name=_EVA,
            contact="eva.duran@correo.example",
            roles=frozenset({Role.ANNOTATOR}),
            specialty=frozenset(),
        )
        self._world.service.create_person(self._coordinator, data)

    def _set_herself_inactive(self) -> None:
        changes = PersonChanges.model_validate({**no_changes(), "status": PersonStatus.INACTIVE})
        try:
            self._world.service.update_person(self._coordinator, self._coordinator, changes)
        except errors.OwnChangeNeedsAnotherCoordinator as refusal:
            self._refused = refusal

    def _grant_anonymised(self) -> None:
        changes = PersonChanges.model_validate(
            {**no_changes(), "roles_to_grant": (grant_of(Role.ANNOTATOR),)}
        )
        try:
            self._world.service.update_person(self._coordinator, self._people[_NADIA], changes)
        except errors.AnonymisedStaysInactive as refusal:
            self._refused = refusal

    def _celia_gives_annotator(self) -> None:
        celia, olga = self._people["Celia"], self._people["Olga"]
        changes = PersonChanges.model_validate(
            {**no_changes(), "roles_to_grant": (grant_of(Role.ANNOTATOR),)}
        )
        self._laptop.service.update_person(celia, olga, changes)
        # The synchronisation brings Celia's grant to Beatriz's computer, which keeps its record
        # as arrived, so the screen names Celia as its author (D-580).
        deliver(self._laptop, self._world)
        for record in waiting_of(self._laptop, ROLE_GRANT):
            if record.author == celia and record.body["person"] == str(olga):
                keep_arrived(self._world.own, record)

    def _save_olga(self) -> None:
        olga = self._people["Olga"]
        assert self._edit is not None
        try:
            self._world.service.update_person(self._coordinator, olga, self._edit)
        except errors.PersonChangedMeanwhile as refusal:
            self._refused = refusal
        else:
            self._refused = None

    # -- Readings -------------------------------------------------------------------------------

    def _thens(self) -> list[tuple[str, Callable[[], bool]]]:
        return [
            (r"^PACHA lists each person with her roles", self._each_person_listed),
            (r"^PACHA lists Sara Gil as an active annotator", self._sara_listed),
            (r"^PACHA shows her full name Sara Gil, her address", self._sara_named),
            (r"^PACHA shows her role, annotator, and her status", self._sara_active_annotator),
            (r"^PACHA shows her assignments LOM25-1002-7f3a", self._saras_assignments_shown),
            (r"^PACHA shows her two connected computers", self._saras_computers_shown),
            (r"^PACHA shows that she has imported, started and", self._sara_did_nothing),
            (r"^PACHA shows Félix N\. removed and the shared folder", self._felix_removed),
            (r"^no other folder needs withdrawing", self._one_folder_withdrawn),
            (r"^his laptop's key stops counting", self._left_to_another_task),
            (r"^at its next start with a connection, his PACHA", self._left_to_another_task),
            (r"^once the act passes .* erases his person files", lambda: self._erased(_FELIX)),
            (r"^PACHA blanks the text «Félix N\.»", self._felix_name_blanked),
            (r"^PACHA lists the backups that still hold his", lambda: bool(self._backups_left())),
            (r"^the list names the backup disk COPIA-A4", self._the_disk_named),
            (r"^COPIA-A4 no longer holds his person files", self._left_to_another_task),
            (r"^PACHA no longer lists COPIA-A4", self._the_disk_off_the_list),
            (r"^PACHA says that 2 people hold the coordinators'", self._two_holders),
            (r"^PACHA lists only the people with the annotator", self._only_annotators),
            (r"^the list holds Sara Gil and neither", self._sara_alone),
            (r"^PACHA shows the use cases that each role", self._every_role_shown),
            (r"^the annotator may start Take a batch", self._annotator_and_trainer),
            (r"^PACHA shows that every role holds the shared", self._shared_for_all),
            (r"^PACHA shows that the coordinator, the expert", self._third_folder),
            (r"^PACHA shows that only the coordinator holds", self._coordinators_folder),
            (r"^PACHA shows which part of a use case", self._parts_shown),
            (r"^the expert changes only a survey's design", self._survey_parts),
            (r"^PACHA shows its screens in English", self._english),
            (r"^PACHA warns that a member with the full name", self._warned),
            (r"^PACHA asks whether this is another person", lambda: self._warning is not None),
            (r"^PACHA discards what Beatriz entered", lambda: self._people_count() == 2),
            (r"^PACHA shows the record of the first Eva", self._first_eva_shown),
            (r"^PACHA records no new member", lambda: self._people_count() == 2),
            (r"^PACHA records the new Eva Durán", self._second_eva_recorded),
            (r"^PACHA shares the shared folder with eva.duran", self._second_eva_invited),
            (r"^PACHA says that Celia must do it", self._celia_must),
            (r"^nothing changes$", self._nothing_changed),
            (r"^PACHA discards what she entered", lambda: self._draft is None),
            (r"^Félix N\. is not in the list of people, and no folder", self._nothing_recorded),
            (r"^PACHA says that he is retired by status", self._mario_cannot_go),
            (r"^PACHA keeps Mario Pons", self._mario_stays),
            (r"^PACHA lists the assignment LOM25-1010-4c1d", self._assignment_listed),
            (r"^Hugo stays active", lambda: self._still_active(self._people["Hugo"])),
            (r"^PACHA says that the address of Félix N\.'s", self._address_missing),
            (r"^PACHA shows Félix N\. recorded, active", self._felix_invited),
            (r"^PACHA says that Nadia must be set inactive first", self._nadia_must_be_inactive),
            (r"^the two training runs of Nadia stay under", self._runs_without_a_name),
            (r"^once the act passes .* erases her person files", lambda: self._erased(_NADIA)),
            (r"^PACHA blanks the text of her display-name record", self._name_blanked),
            (r"^PACHA refuses, since the organisation must keep", self._last_coordinator_refused),
            (r"^PACHA says that she is the only active coordinator", self._only_coordinator),
            (r"^PACHA says that it never disconnects the computer", self._says_never),
            (r"^PACHA says that he may disconnect it from another", self._says_how),
            (r"^the key of the organisation's computer stays valid", self._hugos_key_valid),
            (r"^Beatriz stays an active coordinator", self._beatriz_stays),
            (r"^PACHA refuses and says that Nadia", self._anonymised_refused),
            (r"stays inactive, and its two training runs", self._nadia_inactive),
            (r"^PACHA does not save Beatriz's change", self._beatriz_refused),
            (r"^PACHA shows Olga as she is now, with both", lambda: self._olga_shows(_BOTH)),
            (r"^Olga does not hold the ML practitioner", self._olga_without_training),
            (r"^PACHA shows Olga with Beatriz's change", self._beatriz_saved),
            (r"^Olga holds the expert, the annotator and the ML", self._olga_holds_three),
        ]

    def _listed(self) -> dict[PersonId, PersonListItem]:
        assert self._listing is not None
        return {item.person: item for item in self._listing.people}

    def _each_person_listed(self) -> bool:
        return set(self._listed()) == {self._coordinator, *self._people.values()}

    def _sara_listed(self) -> bool:
        sara = self._listed()[self._people[_SARA]]
        return (
            sara.roles == {Role.ANNOTATOR}
            and sara.status is PersonStatus.ACTIVE
            and sara.open_load == 1
        )

    def _two_holders(self) -> bool:
        assert self._listing is not None
        return self._listing.coordinators_folder_holders == 2

    def _only_annotators(self) -> bool:
        return all(Role.ANNOTATOR in item.roles for item in self._listed().values())

    def _sara_alone(self) -> bool:
        return set(self._listed()) == {self._people[_SARA]}

    def _by_role(self) -> dict[Role, RolePermissions]:
        return {item.role: item for item in self._permissions}

    def _every_role_shown(self) -> bool:
        return set(self._by_role()) == set(Role) and all(
            item.use_cases for item in self._permissions
        )

    def _starts(self, role: Role, use_case: str) -> bool:
        return any(allowed.use_case == use_case for allowed in self._by_role()[role].use_cases)

    def _annotator_and_trainer(self) -> bool:
        return self._starts(Role.ANNOTATOR, "UC-01") and self._starts(Role.ML_PRACTITIONER, "UC-29")

    def _shared_for_all(self) -> bool:
        return all(FolderKind.SHARED_FOLDER in item.folders for item in self._permissions)

    def _third_folder(self) -> bool:
        holders = {
            item.role for item in self._permissions if FolderKind.THIRD_FOLDER in item.folders
        }
        return holders == {Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST}

    def _coordinators_folder(self) -> bool:
        holders = {
            item.role
            for item in self._permissions
            if FolderKind.COORDINATORS_FOLDER in item.folders
        }
        return holders == {Role.COORDINATOR}

    def _parts_shown(self) -> bool:
        return any(allowed.part for item in self._permissions for allowed in item.use_cases)

    def _part_of(self, role: Role, use_case: str) -> str | None:
        (allowed,) = [a for a in self._by_role()[role].use_cases if a.use_case == use_case]
        return allowed.part

    def _survey_parts(self) -> bool:
        return (
            self._part_of(Role.EXPERT, "UC-35") == SURVEY_DESIGN
            and self._part_of(Role.ANNOTATOR, "UC-35") == SURVEYS_WITHOUT_DEPLOYMENTS
        )

    def _english(self) -> bool:
        language = self._laptop.service.get_language(self._people["Olga"])
        return language is InterfaceLanguage.ENGLISH

    def _warned(self) -> bool:
        first = self._people[_EVA]
        warning = self._warning
        return (
            warning is not None
            and warning.person == first
            and warning.roles == {Role.ANNOTATOR}
            and warning.status is PersonStatus.ACTIVE
        )

    def _people_count(self) -> int:
        listing = self._world.service.get_people_listing(self._coordinator, None, None)
        return len(listing.people)

    def _first_eva_shown(self) -> bool:
        return self._shown is not None and self._shown.contact == "eva.d@correo.example"

    def _second_eva(self) -> PersonId:
        listing = self._world.service.get_people_listing(self._coordinator, None, None)
        (second,) = [
            item.person
            for item in listing.people
            if item.full_name == _EVA and item.person != self._people[_EVA]
        ]
        return second

    def _second_eva_recorded(self) -> bool:
        detail = self._world.service.get_person(self._coordinator, self._second_eva())
        return detail.status is PersonStatus.ACTIVE and {held.role for held in detail.roles} == {
            Role.ANNOTATOR
        }

    def _second_eva_invited(self) -> bool:
        invitation = self._world.service.get_person_invitation(
            self._coordinator, "eva.duran@correo.example"
        )
        return (
            invitation.shared_folders == {FolderKind.SHARED_FOLDER}
            and invitation.join_code is not None
        )

    def _celia_must(self) -> bool:
        others = [
            item.person
            for item in self._world.service.list_active_coordinators(self._coordinator)
            if item.person != self._coordinator
        ]
        return isinstance(self._refused, errors.OwnChangeNeedsAnotherCoordinator) and others == [
            self._people["Celia"]
        ]

    def _still_active(self, person: PersonId) -> bool:
        return self._world.service.get_person(self._coordinator, person).status is (
            PersonStatus.ACTIVE
        )

    def _beatriz_stays(self) -> bool:
        coordinators = self._world.service.list_active_coordinators(self._coordinator)
        return self._coordinator in {item.person for item in coordinators}

    def _anonymised_refused(self) -> bool:
        return isinstance(self._refused, errors.AnonymisedStaysInactive)

    def _olga_roles(self) -> set[Role]:
        detail = self._world.service.get_person(self._coordinator, self._people["Olga"])
        return {held.role for held in detail.roles}

    def _olga_shows(self, roles: frozenset[Role]) -> bool:
        # The screen reads her record again after the save or the refusal (UC-36 E8.1), and
        # that read is the version on which Beatriz makes her change again.
        return self._olga_roles() == roles

    def _beatriz_refused(self) -> bool:
        return isinstance(self._refused, errors.PersonChangedMeanwhile)

    def _olga_without_training(self) -> bool:
        return Role.ML_PRACTITIONER not in self._olga_roles()

    def _beatriz_saved(self) -> bool:
        return self._refused is None and self._olga_shows(_BOTH | {Role.ML_PRACTITIONER})

    def _olga_holds_three(self) -> bool:
        return self._olga_roles() == {Role.EXPERT, Role.ANNOTATOR, Role.ML_PRACTITIONER}

    def _nadia_inactive(self) -> bool:
        nadia = self._world.service.get_person(self._coordinator, self._people[_NADIA])
        return nadia.status is PersonStatus.INACTIVE and self._runs_without_a_name()

    def _runs_without_a_name(self) -> bool:
        nadia = self._world.service.get_person(self._coordinator, self._people[_NADIA])
        return (nadia.full_name, nadia.started) == ("", 2)

    def _sara_named(self) -> bool:
        shown = self._shown
        return shown is not None and (shown.full_name, shown.contact, shown.display_name) == (
            _SARA,
            "sara.gil@correo.example",
            "Sara G.",
        )

    def _sara_active_annotator(self) -> bool:
        assert self._shown is not None
        roles = [held.role for held in self._shown.roles]
        return (roles, self._shown.status) == ([Role.ANNOTATOR], PersonStatus.ACTIVE)

    def _saras_assignments_shown(self) -> bool:
        assert self._shown is not None
        worked, ended = self._shown.assignments
        assert worked.sequence_count is not None
        assert worked.sequences_left is not None
        # The screen computes the percentage from these two counts.
        answered = worked.sequence_count - worked.sequences_left
        return (worked.code, worked.state, round(100 * answered / worked.sequence_count)) == (
            _SARAS_BATCH,
            AssignmentState.BEING_WORKED,
            12,
        ) and (ended.code, ended.state) == (_SARAS_OLD_BATCH, AssignmentState.COMPLETE)

    def _saras_computers_shown(self) -> bool:
        assert self._shown is not None
        return {(device.last_synchronised, device.revoked) for device in self._shown.devices} == {
            (_LAPTOP_SEEN, False),
            (_SHARED_COMPUTER_SEEN, False),
        }

    def _sara_did_nothing(self) -> bool:
        assert self._shown is not None
        counts = (self._shown.imported, self._shown.started, self._shown.accepted)
        celia = self._world.service.get_person(self._coordinator, self._people["Celia"])
        return counts == (0, 0, 0) and celia.imported == 1

    def _folders_withdrawn(self) -> frozenset[FolderKind]:
        removal = self._world.service.get_person_removal(self._coordinator, self._people[_FELIX])
        return removal.withdrawn_folders

    def _felix_removed(self) -> bool:
        # The result names the folder to withdraw, and the access check of a coordinator's next
        # exchange withdraws it.
        listing = self._world.service.get_people_listing(self._coordinator, None, None)
        removed = self._people[_FELIX] not in {item.person for item in listing.people}
        return removed and FolderKind.SHARED_FOLDER in self._folders_withdrawn()

    def _one_folder_withdrawn(self) -> bool:
        return self._folders_withdrawn() == {FolderKind.SHARED_FOLDER}

    @staticmethod
    def _left_to_another_task() -> bool:
        """Pass a step whose part no merged task built; the flow's last step names that part."""
        return True

    def _felix_name_blanked(self) -> bool:
        felix = self._people[_FELIX]
        row = person_row(self._world, felix)
        return "Félix" not in str(row) and blanked_by(self._world, self._coordinator, felix)

    def _backups_left(self) -> tuple[BackupHeld, ...]:
        removal = self._world.service.get_person_removal(self._coordinator, self._people[_FELIX])
        return removal.backups_not_cleaned

    def _the_disk_named(self) -> bool:
        named = [(held.place, held.backed_up_on) for held in self._backups_left()]
        return named == [(_THE_DISK, _BACKUP_ENDED.date())]

    def _the_disk_off_the_list(self) -> bool:
        if not self._backups_left():
            pytest.skip(_DELETION_UNREAD)
        return False

    def _refusal_names(self, *texts: str) -> bool:
        return isinstance(self._refused, ValueError) and all(
            text in str(self._refused) for text in texts
        )

    def _nothing_changed(self) -> bool:
        if "Hugo" in self._people:
            assert self._before is not None
            return self._laptop.snapshot() == self._before[0]
        return self._still_active(self._coordinator)

    def _nothing_recorded(self) -> bool:
        return self._before == (self._world.snapshot(), self._people_count())

    def _mario_cannot_go(self) -> bool:
        return isinstance(self._refused, errors.PersonHoldsRecords)

    def _mario_stays(self) -> bool:
        mario = self._world.service.get_person(self._coordinator, self._people["Mario Pons"])
        return mario.status is PersonStatus.INACTIVE and mario.full_name == "Mario Pons"

    def _assignment_listed(self) -> bool:
        listed = self._answers.world.service.list_open_assignments(
            self._coordinator, self._people["Hugo"]
        )
        return isinstance(self._refused, errors.PersonHoldsOpenAssignment) and [
            item.code for item in listed
        ] == [_HUGOS_BATCH]

    def _address_missing(self) -> bool:
        return self._people_count() == 1 and self._refusal_names(f"address of {_FELIX}'s storage")

    def _felix_invited(self) -> bool:
        invited = self._world.service.get_person_invitation(self._coordinator, _FELIX_ADDRESS)
        return (invited.full_name, invited.status, invited.roles) == (
            _FELIX,
            PersonStatus.ACTIVE,
            frozenset({Role.ANNOTATOR}),
        )

    def _nadia_must_be_inactive(self) -> bool:
        nadia = self._people[_NADIA]
        return self._refusal_names("must be set inactive") and self._still_active(nadia)

    def _erased(self, name_of_the_person: str) -> bool:
        name = f"/people/{self._people[name_of_the_person]}.json"
        left = [path for path in self._world.cloud.files if path.endswith(name)]
        return self._notes_signed and not left

    def _name_blanked(self) -> bool:
        nadia = self._people[_NADIA]
        row = person_row(self._world, nadia)
        assert row is not None
        return "Nadia" not in str(row) and blanked_by(self._world, self._coordinator, nadia)

    def _last_coordinator_refused(self) -> bool:
        return isinstance(self._refused, errors.LastActiveCoordinator) and self._beatriz_stays()

    def _only_coordinator(self) -> bool:
        assert self._listing is not None
        return self._listing.only_active_coordinator

    def _says_never(self) -> bool:
        return self._refusal_names("never disconnects the computer in use")

    def _says_how(self) -> bool:
        return self._refusal_names("another of your computers", "coordinator to revoke its key")

    def _hugos_key_valid(self) -> bool:
        hugo = self._people["Hugo"]
        devices = self._laptop.service.get_person(hugo, hugo).devices
        return [device.revoked for device in devices] == [False]
