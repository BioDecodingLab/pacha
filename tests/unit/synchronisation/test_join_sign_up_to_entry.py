"""A coordinator joins a sign-up of a network drive to the entry that she had recorded.

Rut coordinates an organisation on a network drive. She recorded Iris, an annotator, and typed how
to reach her. Iris then signed up. A drive has no accounts that name her, so her sign-up took an
identifier of its own, and «Personas» shows her twice (UC-44 E2.4, D-812). The join confirms the
sign-up, gives it the contact and removes the entry, or saves nothing (D-1114). Every person and
contact is invented.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record
from pacha.synchronisation import errors
from pacha.synchronisation.domain import COORDINATORS_FOLDER, SHARED_FOLDER, ComputerKey
from pacha.synchronisation.ports import CloudStoreError
from pacha.synchronisation.records import (
    BLANKING_ACT,
    PERSON,
    PERSON_FILE_ERASURE,
    PERSON_REMOVAL,
    ROLE_GRANT,
    RecordMaker,
)
from tests.support.computers import arrive, revocations_of, revoked_keys
from tests.support.exchange_world import SHARED, FakeStampChecker
from tests.support.founding import (
    DETAILS,
    PLACE,
    FakeOpenAssignments,
    FoundingWorld,
    access,
    founding_world,
)
from tests.support.people import (
    BIRDS,
    IRIS,
    NUNO,
    add_person,
    an_open_assignment,
    arrive_record,
    blanked_by,
    deliver,
    files_erased_by,
    founder_of,
    grant_of,
    no_changes,
    person_ids,
    person_row,
    record_by,
    set_inactive,
    waiting_of,
)
from tests.support.storage_console import NETWORK_FOLDER
from tests.support.waiting_sign_ups import NADIA, sign_up_of

_SIGN_UP: Final = PersonId(uuid.UUID("2f8d4c6a-1b3e-4a5d-9c7f-3e4f5a6b7c8d"))
"""The identifier that Iris took when she signed up."""

_ANNOTATOR: Final = grant_of(Role.ANNOTATOR)
_A_MINUTE: Final = dt.timedelta(minutes=1)
_JOINED: Final = {PERSON_REMOVAL, BLANKING_ACT, PERSON_FILE_ERASURE, ROLE_GRANT, PERSON}


@dataclass
class _Office:
    """Rut's computer, with Iris as an entry and as the sign-up that waits for Rut.

    Attributes:
        world: The computer.
        rut: The coordinator.
        iris: The entry that Rut recorded, an annotator with a contact.
        assignments: The open assignments, which a test gives to some people.
    """

    world: FoundingWorld
    rut: PersonId
    iris: PersonId
    assignments: FakeOpenAssignments = field(default_factory=FakeOpenAssignments)

    def confirm(self, person: PersonId = _SIGN_UP, **changes: object) -> None:
        """Save Rut's change of a person, who becomes an annotator and a judge of birds."""
        made = PersonChanges.model_validate(
            {
                **no_changes(),
                "roles_to_grant": (_ANNOTATOR,),
                "specialty": frozenset({BIRDS}),
                **changes,
            }
        )
        self.world.service.update_person(self.rut, person, made)

    def receive(self, person: PersonId, display_name: str) -> None:
        """Receive the first record file of a person who signed up on the drive."""
        sign_up_of(person, display_name=display_name).wait_in(self.world.own)
        self.world.bus.catch_up()

    def read_her_full_name(self, full_name: str) -> None:
        """Keep the full name of the sign-up, as an exchange reads it in her file (D-770)."""
        with self.world.own.transaction() as connection:
            connection.execute(
                'UPDATE "person" SET "full_name" = ? WHERE "id" = ?', (full_name, str(_SIGN_UP))
            )

    def take_back_her_role(self) -> None:
        """Save Rut's change that ends the role of the sign-up, a minute after she gave it."""
        self.world.clock.advance(_A_MINUTE)
        ended = frozenset({Role.ANNOTATOR})
        self.confirm(roles_to_grant=(), specialty=None, roles_to_remove=ended)
        self.world.clock.advance(_A_MINUTE)

    def register_a_key_of(self, person: PersonId) -> ComputerKey:
        """Hand on the registration of a person's computer, as once her key counts here."""
        key = ComputerKey.create(person, clock=self.world.clock)
        made = key.record_of(RecordMaker(self.world.clock, key.computer_key))
        self.world.bus.hand_on_waiting([made])
        return key

    def roles_of(self, person: PersonId) -> set[Role]:
        """Give the roles that «Personas» shows for a person."""
        listing = self.world.service.get_people_listing(self.rut, None, None)
        (roles,) = [item.roles for item in listing.people if item.person == person]
        return set(roles)

    def contact_files(self) -> dict[str, bytes]:
        """Give each file of the coordinators' folder that holds a person's contact."""
        folder = f"/{COORDINATORS_FOLDER}/people/"
        files = self.world.cloud.files.items()
        return {path.rsplit("/", 1)[1]: content for path, content in files if folder in path}


@contextmanager
def _office(folder: Path, *, on_drive: bool = True) -> Iterator[_Office]:
    assignments = FakeOpenAssignments()
    with founding_world(folder, stamps=FakeStampChecker(), assignments=assignments) as world:
        place = NETWORK_FOLDER.place if on_drive else PLACE
        world.service.found_organisation(access(with_client=not on_drive), place, DETAILS)
        rut = founder_of(world)
        office = _Office(world, rut, add_person(world, rut, IRIS), assignments)
        if on_drive:
            office.receive(_SIGN_UP, "Iris C.")
        else:
            # A web storage lists no sign-up that waits, so the record reaches the rows by hand.
            world.bus.hand_on_waiting([sign_up_of(_SIGN_UP, display_name="Iris C.").record])
        yield office


def _made_by(office: _Office, recorded_as: PersonId | None) -> list[Record]:
    """Confirm the sign-up as the entry, or as nobody's, and give the records of the one act."""
    before = len(office.world.outbox.records_for(SHARED))
    office.confirm(recorded_as=recorded_as)
    return office.world.outbox.records_for(SHARED)[before:]


def test_a_join_confirms_the_sign_up_gives_her_the_contact_and_removes_the_entry(
    tmp_path: Path,
) -> None:
    with _office(tmp_path) as office:
        world = office.world
        office.read_her_full_name("Iris Calderón Paz")

        made = _made_by(office, recorded_as=office.iris)

        joined = world.service.get_person(office.rut, _SIGN_UP)
        assert office.roles_of(_SIGN_UP) == {Role.ANNOTATOR}
        assert joined.specialty == {BIRDS}
        assert (joined.full_name, joined.display_name) == ("Iris Calderón Paz", "Iris C.")
        assert joined.contact == IRIS.contact
        assert IRIS.contact.encode() in office.contact_files()[f"{_SIGN_UP}.json"]
        assert person_row(world, office.iris) is None
        (removal,) = waiting_of(world, PERSON_REMOVAL)
        assert removal.body["person"] == str(office.iris)
        assert files_erased_by(world, office.rut, office.iris)
        assert blanked_by(world, office.rut, office.iris)
        assert {record.type for record in made} == _JOINED
        assert {record.author for record in made} == {office.rut}


def test_a_coordinator_who_says_that_she_is_another_person_confirms_the_sign_up_alone(
    tmp_path: Path,
) -> None:
    with _office(tmp_path) as office:
        # Two people may have one name, so an equal name joins nobody (UC-36 V7, UC-44 E3).
        office.read_her_full_name(IRIS.full_name)
        entry = person_row(office.world, office.iris)

        made = _made_by(office, recorded_as=None)

        assert office.roles_of(_SIGN_UP) == {Role.ANNOTATOR}
        assert office.world.service.get_person(office.rut, _SIGN_UP).contact is None
        assert f"{_SIGN_UP}.json" not in office.contact_files()
        assert person_row(office.world, office.iris) == entry
        assert {record.type for record in made} == {ROLE_GRANT, PERSON}


def test_the_records_of_a_join_leave_in_one_send(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _office(tmp_path) as office:
        sends: list[tuple[Record, ...]] = []
        append = office.world.outbox.append

        def note_and_append(*records: Record) -> None:
            sends.append(records)
            append(*records)

        monkeypatch.setattr(office.world.outbox, "append", note_and_append)

        made = _made_by(office, recorded_as=office.iris)

    # A power cut between two sends would confirm the sign-up and keep the entry (D-577).
    assert sends == [tuple(made)]


def test_a_sign_up_whose_role_was_taken_back_waits_again_and_joins_her_entry(
    tmp_path: Path,
) -> None:
    with _office(tmp_path) as office:
        # Rut answers «Es otra persona» by mistake, and takes the role back.
        office.confirm()
        office.take_back_her_role()

        office.confirm(recorded_as=office.iris)

        assert office.roles_of(_SIGN_UP) == {Role.ANNOTATOR}
        assert office.world.service.get_person(office.rut, _SIGN_UP).contact == IRIS.contact
        assert person_row(office.world, office.iris) is None


def test_the_coordinator_changes_her_again_after_the_join_without_reading_her_first(
    tmp_path: Path,
) -> None:
    with _office(tmp_path) as office:
        office.world.service.get_person(office.rut, _SIGN_UP)
        office.confirm(recorded_as=office.iris)
        office.world.clock.advance(_A_MINUTE)

        # Rut made the join herself, so nobody changed the person meanwhile (UC-36 E8).
        office.confirm(roles_to_grant=(grant_of(Role.EXPERT),))

        assert office.roles_of(_SIGN_UP) == {Role.ANNOTATOR, Role.EXPERT}


def _sign_her_up(office: _Office) -> PersonId:
    office.receive(NADIA, "Nadia S.")
    return NADIA


def _connect_her_computer(office: _Office) -> PersonId:
    office.register_a_key_of(office.iris)
    return office.iris


def _sign_her_answer(office: _Office) -> PersonId:
    answer = record_by(office.world, office.iris, "Answer", {"value": "Puma concolor"})
    arrive_record(office.world, answer)
    return office.iris


def _assign_her_a_batch(office: _Office) -> PersonId:
    office.assignments.holders[office.iris] = an_open_assignment(office.iris)
    return office.iris


def _anonymise_her(office: _Office) -> PersonId:
    set_inactive(office.world, office.rut, office.iris)
    office.world.service.anonymise_person(office.rut, office.iris)
    return office.iris


def _leave_her_contact_unread(office: _Office) -> PersonId:
    # Another coordinator typed it, and no exchange of this computer read her file yet (D-770).
    with office.world.own.transaction() as connection:
        connection.execute(
            'UPDATE "person" SET "contact" = NULL WHERE "id" = ?', (str(office.iris),)
        )
    return office.iris


def _silence_the_store(office: _Office) -> PersonId:
    office.world.cloud.unreachable = True
    return office.iris


@pytest.mark.parametrize(
    ("arrange", "refusal"),
    [
        pytest.param(_sign_her_up, errors.PersonHoldsRecords, id="she has a display name"),
        pytest.param(_connect_her_computer, errors.PersonHoldsRecords, id="she has a computer"),
        pytest.param(_sign_her_answer, errors.PersonHoldsRecords, id="she signed a record"),
        pytest.param(
            _assign_her_a_batch, errors.PersonHoldsOpenAssignment, id="she holds an assignment"
        ),
        pytest.param(_anonymise_her, errors.AnonymisedStaysInactive, id="she is anonymised"),
        pytest.param(_leave_her_contact_unread, CloudStoreError, id="her contact is unread"),
        pytest.param(_silence_the_store, CloudStoreError, id="the store does not answer"),
    ],
)
def test_an_entry_that_cannot_join_leaves_everything_as_it_was(
    tmp_path: Path, arrange: Callable[[_Office], PersonId], refusal: type[Exception]
) -> None:
    with _office(tmp_path) as office:
        entry = arrange(office)
        before = office.world.snapshot()

        with pytest.raises(refusal):
            office.confirm(recorded_as=entry)

        assert office.world.snapshot() == before


def _another_entry(office: _Office) -> PersonId:
    return add_person(office.world, office.rut, NUNO.model_copy(update={"roles": frozenset()}))


def _confirmed_before(office: _Office) -> PersonId:
    office.confirm()
    return _SIGN_UP


def _with_a_key_that_counts(office: _Office) -> PersonId:
    office.register_a_key_of(_SIGN_UP)
    return _SIGN_UP


def _with_a_revoked_key(office: _Office) -> PersonId:
    # A former member holds no role, and her only computer was revoked (UC-36 V4).
    key = office.register_a_key_of(_SIGN_UP)
    office.world.service.revoke_computer_key(office.rut, _SIGN_UP, key.computer)
    arrive(office.world, *revocations_of(office.world))
    assert revoked_keys(office.world) == {key.computer_key}
    return _SIGN_UP


@pytest.mark.parametrize(
    "arrange",
    [
        pytest.param(_another_entry, id="a recorded person"),
        pytest.param(_confirmed_before, id="a sign-up confirmed before"),
        pytest.param(_with_a_key_that_counts, id="a person whose key counts"),
        pytest.param(_with_a_revoked_key, id="a person whose only key is revoked"),
    ],
)
def test_only_a_sign_up_that_waits_joins_an_entry(
    tmp_path: Path, arrange: Callable[[_Office], PersonId]
) -> None:
    with _office(tmp_path) as office:
        person = arrange(office)
        before = office.world.snapshot()

        with pytest.raises(InvalidInputError, match="no sign-up that waits"):
            office.confirm(person, recorded_as=office.iris)

        assert office.world.snapshot() == before


def test_a_join_without_a_role_would_confirm_nobody_and_changes_nothing(tmp_path: Path) -> None:
    with _office(tmp_path) as office:
        before = office.world.snapshot()

        with pytest.raises(InvalidInputError, match="gives her a role"):
            office.confirm(recorded_as=office.iris, roles_to_grant=())

        assert office.world.snapshot() == before


def test_a_web_storage_joins_by_the_account_and_never_by_hand(tmp_path: Path) -> None:
    with _office(tmp_path, on_drive=False) as office:
        before = office.world.snapshot()

        with pytest.raises(InvalidInputError, match="network drive"):
            office.confirm(recorded_as=office.iris)

        assert office.world.snapshot() == before


def test_the_records_of_a_join_give_the_same_people_wherever_and_however_often_they_arrive(
    tmp_path: Path,
) -> None:
    (tmp_path / "rut").mkdir()
    (tmp_path / "selma").mkdir()
    with _office(tmp_path / "rut") as office, founding_world(tmp_path / "selma") as selma:
        office.confirm(recorded_as=office.iris)

        people = []
        for _ in range(2):
            selma.bus.hand_on_waiting([sign_up_of(_SIGN_UP, display_name="Iris C.").record])
            deliver(office.world, selma)
            people.append({person: person_row(selma, person) for person in person_ids(selma)})

        assert people[0] == people[1]
        assert people[0].keys() == {office.rut, _SIGN_UP}


def test_the_contact_stays_out_of_every_record_refusal_and_log(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    with _office(tmp_path) as office:
        _silence_the_store(office)
        with pytest.raises(CloudStoreError) as refused:
            office.confirm(recorded_as=office.iris)
        office.world.cloud.unreachable = False

        made = _made_by(office, recorded_as=office.iris)

        shared = [
            content.decode()
            for path, content in office.world.cloud.files.items()
            if f"/{SHARED_FOLDER}/" in path
        ]
    # Only the coordinators' folder holds it (D-770).
    texts = [*(record.model_dump_json() for record in made), *shared, caplog.text]
    assert not [text for text in [*texts, str(refused.value)] if IRIS.contact in text]
