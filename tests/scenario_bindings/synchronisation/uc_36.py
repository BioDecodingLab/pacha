"""The scenario binding of UC-36, Manage people: the flows whose steps the module can realise.

Flows main-list, V5, V7, V8, V9, V10, V12, E6, E8 and E13 run against the service. V9 and V10
read Media's queries through ``people_media``, and V12 reads Annotation's through
``people_answers``. Every other flow whose operations all have bodies
still needs a part that no merged task has built, and its scenario reports pending with that
part's name, listed in ``_WAITING`` (D-1047, D-1114).
"""

import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import (
    AssignmentSummary,
    PeopleListing,
    PersonChanges,
    PersonData,
    PersonDetail,
    PersonListItem,
    RolePermissions,
)
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    FolderKind,
    InterfaceLanguage,
    PersonStatus,
    Role,
)
from pacha.shared_kernel.identifiers import AssignmentId, BatchId, PersonId
from pacha.synchronisation import errors
from pacha.synchronisation.records import ROLE_GRANT
from pacha.synchronisation.role_use_cases import SURVEY_DESIGN, SURVEYS_WITHOUT_DEPLOYMENTS
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.synchronisation.people_answers import FLOWS as PEOPLE_ANSWERS_FLOWS
from tests.scenario_bindings.synchronisation.people_answers import PeopleAnswers
from tests.scenario_bindings.synchronisation.people_media import FLOWS as PEOPLE_MEDIA_FLOWS
from tests.scenario_bindings.synchronisation.people_media import PeopleMedia
from tests.support.founding import (
    DETAILS,
    PLACE,
    FakeOpenAssignments,
    FoundingWorld,
    access,
    founding_world,
)
from tests.support.people import (
    LENA_ACCOUNT,
    add_person,
    deliver,
    founder_of,
    grant_of,
    joining_world,
    keep_arrived,
    no_changes,
    organisation_of,
    set_inactive,
    sign_up_request,
    waiting_of,
)

_ANONYMISED_NAME: Final = "Persona anonimizada 1"
_BOTH: Final = frozenset({Role.EXPERT, Role.ANNOTATOR})
"""Olga's roles once Celia's change reached Beatriz's computer (UC-36 E8)."""
_EVA: Final = "Eva Durán"

# The flows whose operations all have bodies but whose steps need a part that no merged task has
# built, each with that part.
_WAITING: Final = {
    "main-create": "sharing through Drive and cancelling HPC sign-ins (UC-33 V6)",
    "main-update": "Annotation's weights and the locked file of unsent answers (D-355)",
    "main-delete": "Media's view of the backups that hold a person's files (D-958)",
    "main-retrieve": "Annotation's view of every assignment a person held, Complete ones too",
    "V1": "a withdrawal that the window makes before any call (task SW1)",
    "V2": "bindings for its steps: its first Given, «Alba Reyes signed up ...», is unbound",
    "V3": "cancelling HPC sign-ins before a share (UC-33 V6, D-990)",
    "V4": "the steps of a stolen laptop's revocation, which no binding holds yet",
    "V6": "a second organisation on the same computer (D-776)",
    "V11": "a sign-up on a network drive that waits for a role (UC-44 E3)",
    "E1": "the arrival check of two invitations of one account (CE-7, D-896)",
    "E2": "its flow's task, SW1",
    "E3": "its flow's task, SW1",
    "E5": "its flow's task, SW1",
    "E7": "its flow's task, SW1",
    "E9": "its flow's task, SW1",
    "E11": "its flow's task, SW1",
    "E12": "the steps of a revocation while the store is full, which no binding holds yet",
}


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
    assignments = FakeOpenAssignments()
    with (
        ExitStack() as stack,
        founding_world(folder, locale="es_EC", assignments=assignments) as world,
    ):
        world.service.found_organisation(access(), PLACE, DETAILS)
        own = folder / "laptop"
        own.mkdir()
        founder = founder_of(world)
        # V9 and V10 read Media's backups and media beside the people, on a second world.
        media = PeopleMedia.open(world, founder, folder, stack)
        # V12 reads Annotation's answers and the shell's notices beside the people.
        answers = PeopleAnswers.open(world, founder, folder, stack)
        with joining_world(own, world, locale="es_EC") as laptop:
            yield _Uc36(world, founder, assignments, laptop, media, answers)


# pylint: disable-next=too-many-instance-attributes  # One field for each answer that a Then step reads.
class _Uc36:
    """The world of one scenario of UC-36, as the harness drives it."""

    def __init__(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # One argument for each world that a scenario of UC-36 reads.
        self,
        world: FoundingWorld,
        coordinator: PersonId,
        assignments: FakeOpenAssignments,
        laptop: FoundingWorld,
        media: PeopleMedia,
        answers: PeopleAnswers,
    ) -> None:
        self._world = world
        self._laptop = laptop
        self._coordinator = coordinator
        self._assignments = assignments
        self._media = media
        self._answers = answers
        self._people: dict[str, PersonId] = {}
        self._listing: PeopleListing | None = None
        self._permissions: list[RolePermissions] = []
        self._warning: PersonListItem | None = None
        self._shown: PersonDetail | None = None
        self._refused: Exception | None = None
        self._edit: PersonChanges | None = None

    # -- The harness's three kinds of step ---------------------------------------------------

    def given(self, step: Step) -> None:
        """Arrange what a Given step states."""
        if step.flow in PEOPLE_MEDIA_FLOWS:
            self._media.given(step)
            return
        if step.flow in PEOPLE_ANSWERS_FLOWS:
            self._answers.given(step)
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
        self._run(step, self._whens())

    def then(self, step: Step) -> bool:
        """Read what a Then step states, through queries only."""
        if step.flow in PEOPLE_MEDIA_FLOWS:
            return self._media.then(step)
        if step.flow in PEOPLE_ANSWERS_FLOWS:
            return self._answers.then(step)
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
            pytest.skip(f"{PENDING} UC-36 flow {step.flow} waits for {_WAITING[step.flow]}")
        for pattern, act in table:
            if re.search(pattern, step.text):
                act()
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
            (r"^Olga is an expert$", self._olga_signs_up),
            (r"^Eva Durán is an active annotator since 2025", self._add_first_eva),
            (r"^Nadia Ortiz was anonymised", self._add_anonymised_nadia),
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
        sara = self._add("Sara Gil", "sara.gil@correo.example", Role.ANNOTATOR)
        # The fake view returns her open assignments only: LOM25-0918-3a6e is Complete.
        self._assignments.holders[sara] = AssignmentSummary(
            assignment=AssignmentId(sara),
            batch=BatchId(sara),
            code=None,
            kind=None,
            state=AssignmentState.BEING_WORKED,
            sequences_left=None,
            media_size=None,
            holder=sara,
            sequence_count=None,
        )

    def _add_first_eva(self) -> None:
        self._add(_EVA, "eva.d@correo.example", Role.ANNOTATOR)

    def _add_anonymised_nadia(self) -> None:
        nadia = self._add("Nadia Ortiz", "nadia@correo.example", Role.ML_PRACTITIONER)
        world = self._world
        world.own.connection.execute(
            'UPDATE "person" SET "anonymised" = 1, "display_name" = ?, "full_name" = NULL,'
            ' "contact" = NULL WHERE "id" = ?',
            (_ANONYMISED_NAME, str(nadia)),
        )
        world.own.connection.commit()
        set_inactive(world, self._coordinator, nadia)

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
        ]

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
            self._world.service.update_person(
                self._coordinator, self._people["Nadia Ortiz"], changes
            )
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
            (r"^nothing changes$", lambda: self._still_active(self._coordinator)),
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
        sara = self._listed()[self._people["Sara Gil"]]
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
        return set(self._listed()) == {self._people["Sara Gil"]}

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
        nadia = self._world.service.get_person(self._coordinator, self._people["Nadia Ortiz"])
        if nadia.status is PersonStatus.INACTIVE:
            # The training runs belong to Models and datasets, whose view no task builds yet, so
            # the second half of this step cannot be read here.
            pytest.skip(f"{PENDING} the two training runs live in Models and datasets, not built")
        return False
