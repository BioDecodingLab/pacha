"""Computers of one test that record people, and the helpers that arrange a state beside them.

A world of tests/support/founding.py founds an organisation; the helpers here add people to it
the way the operations do, from the same domain classes and the same bus, without calling the
operation under test (D-1047). A second world joins the founder's organisation over the same
fake cloud store, as the computer of a person who signs up (C12 of D-1066, D-1119).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.shared_kernel.dtos import (
    AssignmentSummary,
    PersonChanges,
    PersonData,
    RoleGrantData,
    SignUpRequest,
)
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    InterfaceLanguage,
    PersonStatus,
    Role,
)
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    OrganisationId,
    PersonId,
    RecordId,
    StorageAccountId,
    TaxonomicGroupId,
)
from pacha.synchronisation.domain import ComputerKey, folder_name_of
from pacha.synchronisation.ports import PersonFiles
from pacha.synchronisation.records import PERSON, PersonBody, RecordMaker
from pacha.synchronisation.store import MembershipRows
from tests.support.founding import (
    DETAILS,
    PLACE,
    SHARED,
    FakeOpenAssignments,
    FoundingWorld,
    access,
    founding_world,
)

ORGANISATION_ROOT: Final = f"{PLACE}/{folder_name_of(DETAILS.organisation_name)}"
"""The folder «PACHA · name» that the founding of ``founded_world`` makes in the fake store."""

# Two taxonomic groups of the organisation's species list, invented for the tests.
BIRDS: Final = TaxonomicGroupId(uuid.UUID("5d1c1f0e-7a52-4c1b-9a35-2b7f3e8d6a10"))
RODENTS: Final = TaxonomicGroupId(uuid.UUID("a3c8e2b4-6f19-4d07-8e51-9c4d7b2a1f33"))
SPECIES_LIST: Final = frozenset({BIRDS, RODENTS})

IRIS_ACCOUNT: Final = StorageAccountId("iris.calderon@example.org")
LENA_ACCOUNT: Final = StorageAccountId("lena.arce@example.org")
IRIS: Final = PersonData(
    full_name="Iris Calderon",
    contact=str(IRIS_ACCOUNT),
    roles=frozenset({Role.ANNOTATOR, Role.EXPERT}),
    specialty=frozenset({BIRDS}),
)
NUNO: Final = PersonData(
    full_name="Nuno Paredes",
    contact="nuno.paredes@example.org",
    roles=frozenset({Role.ANNOTATOR, Role.EXPERT}),
    specialty=frozenset({BIRDS}),
)
SELMA: Final = PersonData(
    full_name="Selma Ortiz",
    contact="selma.ortiz@example.org",
    roles=frozenset({Role.COORDINATOR}),
    specialty=frozenset(),
)


def sign_up_request(
    organisation: OrganisationId,
    *,
    full_name: str = IRIS.full_name,
    display_name: str = "Iris C.",
    language: InterfaceLanguage = InterfaceLanguage.SPANISH,
) -> SignUpRequest:
    """Make the request of an invited person who accepted her organisation's commitment.

    Args:
        organisation: The organisation she joins.
        full_name: The full name she keeps or writes.
        display_name: The display name she writes.
        language: The language she chooses.

    Returns:
        The request.
    """
    return SignUpRequest(
        organisation=organisation,
        full_name=full_name,
        display_name=display_name,
        language=language,
        commitment_accepted=True,
        credentials=None,
    )


def no_changes() -> "dict[str, object]":
    """Give the fields of a ``PersonChanges`` that change nothing, for a test to override.

    Returns:
        The fields, with no grant, no removal, no specialty and no status.
    """
    return {
        "roles_to_grant": (),
        "roles_to_remove": frozenset[Role](),
        "specialty": None,
        "status": None,
    }


def grant_of(role: Role, **fields: object) -> RoleGrantData:
    """Make a grant of a role with no end and no time limit, for a test to override.

    Args:
        role: The role to grant.
        **fields: The fields of ``RoleGrantData`` to set, such as ``ends_on``.

    Returns:
        The grant data.
    """
    base: dict[str, object] = {
        "role": role,
        "ends_on": None,
        "specialty": frozenset[TaxonomicGroupId](),
        "escalation_days": None,
        "review_batch_days": None,
    }
    return RoleGrantData.model_validate({**base, **fields})


def specialist_grant_of(specialty: frozenset[TaxonomicGroupId]) -> RoleGrantData:
    """Make the grant of a specialist who has an end date and both time limits.

    Args:
        specialty: The taxonomic groups that the grant carries.

    Returns:
        The grant data, which ends on 30 June 2030.
    """
    return grant_of(
        Role.SPECIALIST,
        ends_on=dt.date(2030, 6, 30),
        specialty=specialty,
        escalation_days=3,
        review_batch_days=14,
    )


def an_open_assignment(holder: PersonId) -> AssignmentSummary:
    """Make an assignment that its holder still works on.

    Args:
        holder: The person who holds it.

    Returns:
        The summary that Annotation's view gives.
    """
    return AssignmentSummary(
        assignment=AssignmentId(uuid.uuid4()),
        batch=BatchId(uuid.uuid4()),
        code=None,
        kind=AssignmentKind.ANNOTATION,
        state=AssignmentState.BEING_WORKED,
        sequences_left=None,
        media_size=None,
        holder=holder,
        sequence_count=None,
    )


def person_ids(world: FoundingWorld) -> list[PersonId]:
    """List the people of a computer's file in the order of their identifiers.

    Args:
        world: The computer.

    Returns:
        Their identifiers.
    """
    rows = world.own.connection.execute('SELECT "id" FROM "person" ORDER BY "id"').fetchall()
    return [PersonId(uuid.UUID(row[0])) for row in rows]


def organisation_of(world: FoundingWorld) -> OrganisationId:
    """Give the organisation that a computer's file holds.

    Args:
        world: A computer that founded or joined the organisation.

    Returns:
        The organisation's identifier.
    """
    row = world.own.connection.execute('SELECT "id" FROM "organisation"').fetchone()
    return OrganisationId(uuid.UUID(row[0]))


def founder_of(world: FoundingWorld) -> PersonId:
    """Give the one person that a founding leaves in a computer's file.

    Args:
        world: The computer that founded the organisation.

    Returns:
        The founder.
    """
    (founder,) = person_ids(world)
    return founder


@contextmanager
def founded_world(
    folder: Path,
    *,
    locale: str | None = "en_US",
    assignments: FakeOpenAssignments | None = None,
) -> Iterator[tuple[FoundingWorld, PersonId]]:
    """Open a computer, found the organisation on it and give its founder.

    Args:
        folder: The test's folder for PACHA's data.
        locale: The locale that the computer reports, such as «es_EC».
        assignments: The open assignments that the test gives some people.

    Yields:
        The computer and the founder, who is its one coordinator.
    """
    with founding_world(folder, locale=locale, assignments=assignments) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)
        yield world, founder_of(world)


@contextmanager
def joining_world(
    folder: Path, founder: FoundingWorld, *, locale: str | None = "en_US"
) -> Iterator[FoundingWorld]:
    """Open another computer that holds the founder's records and reads the founder's cloud store.

    Args:
        folder: The folder of the other computer's data, which must exist.
        founder: The computer that founded the organisation.
        locale: The locale that the other computer reports, such as «es_EC».

    Yields:
        The other computer, whose file holds the rows that the founder's records give.
    """
    with founding_world(
        folder, locale=locale, cloud=founder.cloud, organisation_root=ORGANISATION_ROOT
    ) as world:
        deliver(founder, world)
        yield world


def deliver(source: FoundingWorld, target: FoundingWorld) -> None:
    """Hand every record that waits on one computer to another computer's bus.

    The handlers write the same rows when they handle a record twice, so a test may deliver
    again after a new act.

    Args:
        source: The computer that made the records.
        target: The computer that receives them.
    """
    target.bus.hand_on_waiting(source.outbox.records_for(SHARED))


def add_second_coordinator(
    world: FoundingWorld, second: FoundingWorld, founder: PersonId
) -> PersonId:
    """Make a second coordinator who acts on another computer.

    She signs up on the second computer and the founder gives her the coordinator role. Both
    computers hold her records afterwards, so she may act on the second one, and her acts reach
    the founder's computer through ``deliver``.

    Args:
        world: The founder's computer.
        second: The computer that joined the founder's organisation and where she signs up.
        founder: The coordinator who gives her the role.

    Returns:
        The second coordinator, whose display name is «Lena A.».
    """
    request = sign_up_request(
        organisation_of(second), full_name="Lena Arce", display_name="Lena A."
    )
    second.service.sign_up(LENA_ACCOUNT, request)
    deliver(second, world)
    row = world.own.connection.execute(
        'SELECT "id" FROM "person" WHERE "display_name" = ?', ("Lena A.",)
    ).fetchone()
    lena = PersonId(uuid.UUID(row[0]))
    promotion = PersonChanges.model_validate(
        {**no_changes(), "roles_to_grant": (grant_of(Role.COORDINATOR),)}
    )
    world.service.update_person(founder, lena, promotion)
    deliver(world, second)
    return lena


def key_of(world: FoundingWorld, person: PersonId) -> ComputerKey:
    """Give the key that a computer's secure store holds for a person.

    Args:
        world: The computer.
        person: The person whose key it is.

    Returns:
        The key, with its private part.
    """
    with world.own.transaction() as connection:
        keys = MembershipRows(connection).keys_of(person)
    (held,) = [world.secrets.keys[key] for key in keys if key in world.secrets.keys]
    return held


def maker_of(world: FoundingWorld, coordinator: PersonId) -> RecordMaker:
    """Make the record maker of a person's key that this computer holds."""
    key = key_of(world, coordinator).computer_key
    return RecordMaker(world.clock, key)


def add_person(world: FoundingWorld, coordinator: PersonId, data: PersonData) -> PersonId:
    """Record a person as a coordinator does, without calling ``create_person``.

    The helper uses the same domain classes, the outbox, the bus and the person files as the
    operation, so a test can arrange a state that already holds her.

    Args:
        world: The coordinator's computer.
        coordinator: The coordinator, whose key signs the records.
        data: What the coordinator gives.

    Returns:
        The new person.
    """
    with world.own.transaction() as connection:
        organisation = MembershipRows(connection).organisation()
    assert organisation is not None
    admitted = organisation.admit(data, InterfaceLanguage.ENGLISH, clock=world.clock)
    maker = maker_of(world, coordinator)
    made = [
        admitted.person.record_of(maker, author=coordinator),
        *(grant.record_of(maker, coordinator) for grant in admitted.grants),
    ]
    storage = world.service._collaborators.storage  # noqa: SLF001  # pylint: disable=protected-access  # The same port as the operation.
    storage.write_contact_file(admitted.person.id, data.contact)
    storage.write_person_file(
        PersonFiles(
            person=admitted.person.id,
            full_name=data.full_name,
            display_name=None,
            contact=data.contact,
        )
    )
    world.outbox.append(*made)
    world.bus.hand_on_waiting(made)
    with world.own.transaction() as connection:
        MembershipRows(connection).put_person_names(
            admitted.person.id, data.full_name, data.contact
        )
    world.clock.advance(dt.timedelta(milliseconds=2))
    return admitted.person.id


def hand_in(
    world: FoundingWorld,
    coordinator: PersonId,
    record_type: str,
    body: FrozenModel,
    *,
    superseded_record: RecordId | None = None,
) -> RecordId:
    """Hand a coordinator's record to the bus, as another computer's act that arrived.

    Args:
        world: The computer that receives it.
        coordinator: The coordinator who made the act and whose key signs it.
        record_type: The record's type, such as ``PERSON``.
        body: What the record carries.
        superseded_record: The record that this one replaces, such as the grant that a removal
            ends.

    Returns:
        The record's identifier.
    """
    record = maker_of(world, coordinator).make(
        record_type, body, author=coordinator, superseded_record=superseded_record
    )
    world.outbox.append(record)
    world.bus.hand_on_waiting([record])
    world.clock.advance(dt.timedelta(milliseconds=2))
    return record.identifier


def set_inactive(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> None:
    """Make a person inactive through a record, as a coordinator's earlier act.

    Args:
        world: The computer.
        coordinator: The coordinator who made the act.
        person: The person to set inactive.
    """
    with world.own.transaction() as connection:
        organisation = MembershipRows(connection).organisation()
    assert organisation is not None
    body = PersonBody(person=person, organisation=organisation.id, status=PersonStatus.INACTIVE)
    hand_in(world, coordinator, PERSON, body)
