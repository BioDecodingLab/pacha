"""An expert's joining and leaving start the experts' check, read from Synchronisation's real file.

A coordinator grants and removes the expert role, sets an expert inactive and active again, and
deletes an expert registered by mistake, each through the service (UC-36). The records reach both
modules at the same stamp, as one exchange gives them, and Annotation reads who is an active expert
through its view of the people (D-726, D-742).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.annotation.adapters import ExpertsInForceView
from pacha.annotation.experts_check_records import PERSON, PERSON_REMOVAL, ROLE_GRANT
from pacha.shared_kernel.dtos import PersonChanges, PersonData
from pacha.shared_kernel.enumerations import ExpertsCheckTrigger, PersonStatus, Role
from pacha.shared_kernel.files import Module, database_digest
from pacha.shared_kernel.identifiers import PersonId, SequenceId
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.views import OwnerFile, PeopleView
from tests.support.bus import stamp_at
from tests.support.clock import FakeClock
from tests.support.experts_check_scene import CheckComputer, CheckRecords
from tests.support.founding import SHARED, FoundingWorld
from tests.support.people import (
    NUNO,
    RODENTS,
    add_person,
    founded_world,
    land_waiting,
    no_changes,
    specialist_grant_of,
)

JOINS: Final = frozenset({ExpertsCheckTrigger.EXPERT_JOINS_OR_LEAVES})
FIRST: Final = SequenceId(uuid.UUID(int=501))


@dataclass
class _Organisation:
    """An organisation in both modules' real files, whose check already started once."""

    people: FoundingWorld
    view: ExpertsInForceView
    computer: CheckComputer
    records: CheckRecords
    founder: PersonId
    experts: list[PersonId]

    def change(self, person: PersonId, **fields: object) -> None:
        """Change a person as the coordinator does, and land the records in both modules."""
        changes = PersonChanges.model_validate({**no_changes(), **fields})
        self.people.service.update_person(self.founder, person, changes)
        self.land()

    def land(self) -> None:
        """Land every waiting record of the people and their roles, in both modules at once."""
        self.people.clock.advance(dt.timedelta(seconds=1))
        # The scene's opening already founded the organisation in Annotation's file.
        waiting = [
            record
            for record in self.people.outbox.records_for(SHARED)
            if record.type in (PERSON, ROLE_GRANT, PERSON_REMOVAL)
        ]
        land_waiting(self.people, stamp_at(self.computer.world.minutes + 1))
        self.computer.world.arrive_in_one_file(*waiting)

    def parts(self) -> list[set[str]]:
        """Give who takes part in each check after the first, by the names of the scene."""
        names = dict(zip(self.experts, ("Nuno", "Ana", "Sol", "Eva"), strict=False))
        return [
            {names[PersonId(expert)] for expert in check.experts}
            for check in self.computer.checks()[1:]
        ]


@contextmanager
def _checked(folder: Path) -> Iterator[_Organisation]:
    with founded_world(folder) as (people, founder):
        view = PeopleView(OwnerFile.of(people.folder, Module.SYNCHRONISATION), FakeClock())
        records = CheckRecords(organisation=view.organisation_of(founder))
        experts = ExpertsInForceView(view)
        with CheckComputer.open(folder / "annotation", experts) as computer:
            pacha = _Organisation(people, experts, computer, records, founder, [])
            computer.land(*records.opening(), records.settings(needed=1, size=1, when=JOINS))
            for name in ("Nuno", "Ana", "Sol"):
                pacha.experts.append(add_person(people, founder, _data(name)))
            pacha.land()
            computer.make_final(records, FIRST)
            yield pacha


def _data(name: str) -> PersonData:
    return NUNO.model_copy(update={"full_name": name, "contact": f"{name.lower()}@example.org"})


def test_an_expert_set_inactive_leaves_and_one_set_active_again_joins(tmp_path: Path) -> None:
    with _checked(tmp_path) as pacha:
        *_, sol = pacha.experts

        pacha.change(sol, status=PersonStatus.INACTIVE)
        # A change of the specialties names no status, so Sol stays inactive.
        pacha.change(sol, specialty=frozenset({RODENTS}))
        while_inactive = pacha.parts()
        pacha.change(sol, status=PersonStatus.ACTIVE)

        parts = pacha.parts()

    assert while_inactive == [{"Nuno", "Ana"}]
    assert parts == [{"Nuno", "Ana"}, {"Nuno", "Ana", "Sol"}]


def test_a_granted_expert_joins_and_one_whose_role_is_removed_leaves(tmp_path: Path) -> None:
    with _checked(tmp_path) as pacha:
        pacha.experts.append(add_person(pacha.people, pacha.founder, _data("Eva")))
        pacha.land()
        pacha.change(pacha.experts[2], roles_to_remove=frozenset({Role.EXPERT}))

        parts = pacha.parts()

    assert parts == [{"Nuno", "Ana", "Sol", "Eva"}, {"Nuno", "Ana", "Eva"}]


def test_an_expert_registered_and_one_set_inactive_in_one_file_start_one_check(
    tmp_path: Path,
) -> None:
    with _checked(tmp_path) as pacha:
        pacha.experts.append(add_person(pacha.people, pacha.founder, _data("Eva")))
        # The coordinator had no connection, so Eva's records wait and arrive with this change.
        pacha.change(pacha.experts[2], status=PersonStatus.INACTIVE)

        parts = pacha.parts()

    assert parts == [{"Nuno", "Ana", "Eva"}]


def test_an_expert_inactive_when_the_coordinator_chose_takes_part_once_active_again(
    tmp_path: Path,
) -> None:
    with _checked(tmp_path) as pacha:
        nuno, ana, sol = pacha.experts
        eva = add_person(pacha.people, pacha.founder, _data("Eva"))
        pacha.experts.append(eva)
        pacha.change(sol, status=PersonStatus.INACTIVE)
        chosen = frozenset({nuno, ana, eva})
        pacha.computer.land(pacha.records.settings(needed=1, size=1, when=JOINS, experts=chosen))

        pacha.change(sol, status=PersonStatus.ACTIVE)

        *_, last = pacha.parts()

    # The coordinator could not choose Sol, who therefore counts as joined since (D-742).
    assert last == {"Nuno", "Ana", "Eva", "Sol"}


def test_a_computer_that_replays_after_a_deletion_derives_the_same_checks(tmp_path: Path) -> None:
    with (
        _checked(tmp_path) as pacha,
        CheckComputer.open(tmp_path / "late", pacha.view) as late,
    ):
        eva = add_person(pacha.people, pacha.founder, _data("Eva"))
        pacha.experts.append(eva)
        pacha.land()
        pacha.people.service.delete_person(pacha.founder, eva)
        pacha.land()

        late.replay(pacha.computer)

        parts = pacha.parts()
        digests = {database_digest(each.world.own.connection) for each in (pacha.computer, late)}

    # Eva counts from the arrival of her grant to that of her deletion, which is a leaving.
    assert parts == [{"Nuno", "Ana", "Sol", "Eva"}, {"Nuno", "Ana", "Sol"}]
    assert len(digests) == 1


def test_a_specialists_grant_and_an_inactive_annotator_start_no_check(tmp_path: Path) -> None:
    with _checked(tmp_path) as pacha:
        annotator = _data("Eva").model_copy(update={"roles": frozenset({Role.ANNOTATOR})})
        eva = add_person(pacha.people, pacha.founder, annotator)
        pacha.land()
        specialist = specialist_grant_of(frozenset({RODENTS}))
        pacha.change(pacha.experts[0], roles_to_grant=(specialist,))
        pacha.change(eva, status=PersonStatus.INACTIVE)

        parts = pacha.parts()

    assert parts == []


def test_a_person_has_the_organisation_that_her_counted_records_name(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        experts = ExpertsInForceView(people)
        land_waiting(world, stamp_at(1))

        known = experts.organisation_of(founder)
        unknown = experts.organisation_of(PersonId(uuid.UUID(int=9)))
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE record SET verdict = ? WHERE type = ?", (Verdict.NOT_COUNTED, PERSON)
            )
        refused = experts.organisation_of(founder)

    assert (known, unknown, refused) == (people.organisation_of(founder), None, None)
