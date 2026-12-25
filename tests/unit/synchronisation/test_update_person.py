"""update_person over the real SQLite file, with a second computer that receives the records.

A coordinator changes a person's roles, specialty and status. The tests read the rows of the
module's file and the waiting records, and hand the records to a second computer to show that
every computer reaches the same rows (D-1047, D-1119, C52 of D-1079).
"""

import datetime as dt
import json
import uuid
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, RecordId
from pacha.shared_kernel.records import Record
from pacha.synchronisation import errors, records
from pacha.synchronisation.ports import SigningKeyMissingError
from pacha.synchronisation.store import MembershipRows
from tests.support.founding import SHARED, FakeOpenAssignments, FoundingWorld
from tests.support.people import (
    BIRDS,
    NUNO,
    RODENTS,
    SELMA,
    add_person,
    add_second_coordinator,
    an_open_assignment,
    deliver,
    founded_world,
    grant_of,
    hand_in,
    joining_world,
    no_changes,
    set_inactive,
    specialist_grant_of,
)


def _changes(**fields: object) -> PersonChanges:
    return PersonChanges.model_validate({**no_changes(), **fields})


def _roles(world: FoundingWorld, person: PersonId) -> frozenset[Role]:
    with world.own.transaction() as connection:
        return MembershipRows(connection).roles_in_force(person, world.clock.now())


def _column(world: FoundingWorld, person: PersonId, column: str) -> object:
    # The column names come from this file, never from outside.
    sql = f'SELECT "{column}" FROM "person" WHERE "id" = ?'  # noqa: S608  # nosec B608  # Fixed names only.
    return world.own.connection.execute(sql, (str(person),)).fetchone()[0]


def _grant_rows(world: FoundingWorld, person: PersonId) -> list[tuple[object, ...]]:
    rows = world.own.connection.execute(
        'SELECT "role", "validity", "removed_at", "escalation_days", "review_batch_days", "state"'
        ' FROM "role_grant" WHERE "person" = ? ORDER BY "role", "id"',
        (str(person),),
    ).fetchall()
    return [tuple(row) for row in rows]


def _grant_ids(world: FoundingWorld, person: PersonId, role: Role, *, state: str) -> list[str]:
    rows = world.own.connection.execute(
        'SELECT "id" FROM "role_grant" WHERE "person" = ? AND "role" = ? AND "state" = ?'
        ' ORDER BY "id"',
        (str(person), role.value, state),
    ).fetchall()
    return [row[0] for row in rows]


def _made_since(world: FoundingWorld, known: set[RecordId]) -> list[Record]:
    return [r for r in world.outbox.records_for(SHARED) if r.identifier not in known]


def _grant_start(world: FoundingWorld, grant: str) -> dt.datetime:
    row = world.own.connection.execute(
        'SELECT "validity" FROM "role_grant" WHERE "id" = ?', (grant,)
    ).fetchone()
    return dt.datetime.fromisoformat(json.loads(row[0])["start"])


def test_a_role_is_granted_from_now_with_no_end(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)

        world.service.update_person(
            founder, nuno, _changes(roles_to_grant=(grant_of(Role.ML_PRACTITIONER),))
        )

        assert _roles(world, nuno) == {Role.ANNOTATOR, Role.EXPERT, Role.ML_PRACTITIONER}
        (granted,) = [row for row in _grant_rows(world, nuno) if row[0] == "ML practitioner"]
        start = world.clock.current.isoformat(timespec="microseconds")
        assert json.loads(str(granted[1])) == {"end": None, "start": start}


def test_a_specialist_grant_holds_through_the_last_instant_of_its_end_date(tmp_path: Path) -> None:
    end = dt.date(2030, 1, 8)
    specialist = grant_of(
        Role.SPECIALIST,
        ends_on=end,
        specialty=frozenset({RODENTS}),
        escalation_days=3,
        review_batch_days=14,
    )
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        world.service.update_person(founder, nuno, _changes(roles_to_grant=(specialist,)))
        row = next(r for r in _grant_rows(world, nuno) if r[0] == "specialist")
        with world.own.transaction() as connection:
            rows = MembershipRows(connection)
            last = dt.datetime(2030, 1, 8, 23, 59, 59, 999999, tzinfo=dt.UTC)
            after = last + dt.timedelta(microseconds=1)
            held_last = Role.SPECIALIST in rows.roles_in_force(nuno, last)
            held_after = Role.SPECIALIST in rows.roles_in_force(nuno, after)
        assert (row[3], row[4]) == (3, 14)
        assert held_last
        assert not held_after


def test_a_removed_role_stops_holding_and_its_grant_stays_as_a_withdrawn_row(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)

        world.service.update_person(
            founder, nuno, _changes(roles_to_remove=frozenset({Role.EXPERT}))
        )

        expert = [r for r in _grant_rows(world, nuno) if r[0] == "expert"]
        assert _roles(world, nuno) == {Role.ANNOTATOR}
        assert [(r[2], r[5]) for r in expert] == [
            (world.clock.current.isoformat(timespec="microseconds"), "Withdrawn")
        ]


def test_a_role_removed_twice_gives_a_removal_record_only_to_the_grant_that_stands(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        expert = _changes(roles_to_remove=frozenset({Role.EXPERT}))
        world.service.update_person(founder, nuno, expert)
        first_removal = world.clock.current.isoformat(timespec="microseconds")
        world.clock.advance(dt.timedelta(hours=1))
        world.service.update_person(
            founder, nuno, _changes(roles_to_grant=(grant_of(Role.EXPERT),))
        )
        standing = _grant_ids(world, nuno, Role.EXPERT, state="Granted")
        before = {r.identifier for r in world.outbox.records_for(SHARED)}
        world.clock.advance(dt.timedelta(hours=1))

        world.service.update_person(founder, nuno, expert)

        made = [r for r in world.outbox.records_for(SHARED) if r.identifier not in before]
        second_removal = world.clock.current.isoformat(timespec="microseconds")
        removed = {
            row[0]: row[1]
            for row in world.own.connection.execute(
                'SELECT "id", "removed_at" FROM "role_grant" WHERE "person" = ? AND "role" = ?',
                (str(nuno), "expert"),
            )
        }
        assert [str(r.superseded_record) for r in made] == standing
        assert sorted(removed.values()) == [first_removal, second_removal]
        assert removed[standing[0]] == second_removal


def test_a_role_that_a_second_coordinator_removed_after_she_read_the_person_refuses_the_change(
    tmp_path: Path,
) -> None:
    (tmp_path / "founder").mkdir()
    (tmp_path / "second").mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, founder),
        joining_world(tmp_path / "second", world) as second,
    ):
        nuno = add_person(world, founder, NUNO)
        lena = add_second_coordinator(world, second, founder)
        world.service._note_read(founder, nuno)  # noqa: SLF001  # pylint: disable=protected-access  # Stands in for get_person.
        # Lena's computer removes the role after the founder read the person (UC-36 E8).
        second.service.update_person(lena, nuno, _changes(roles_to_remove=frozenset({Role.EXPERT})))
        deliver(second, world)
        assert _roles(world, nuno) == {Role.ANNOTATOR}

        with pytest.raises(errors.PersonChangedMeanwhile):
            world.service.update_person(founder, nuno, _changes(status=PersonStatus.INACTIVE))

        assert _column(world, nuno, "status") == "Active"


def test_a_change_of_status_alone_makes_a_person_record_that_names_no_specialties(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        before = {r.identifier for r in world.outbox.records_for(SHARED)}

        world.service.update_person(founder, nuno, _changes(status=PersonStatus.INACTIVE))

        (made,) = [r for r in world.outbox.records_for(SHARED) if r.identifier not in before]
        body = records.read_body(records.PersonBody, made)
        assert (body.status, body.specialties) == (PersonStatus.INACTIVE, None)


def test_a_status_record_that_arrives_last_leaves_the_specialty_that_another_coordinator_set(
    tmp_path: Path,
) -> None:
    (tmp_path / "founder").mkdir()
    (tmp_path / "second").mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, founder),
        joining_world(tmp_path / "second", world) as second,
    ):
        nuno = add_person(world, founder, NUNO)
        lena = add_second_coordinator(world, second, founder)
        known = {r.identifier for c in (world, second) for r in c.outbox.records_for(SHARED)}
        # Neither computer has received the other's act when it makes its own.
        second.service.update_person(lena, nuno, _changes(specialty=frozenset({RODENTS})))
        world.service.update_person(founder, nuno, _changes(status=PersonStatus.INACTIVE))

        # Only the new records travel: an older Person record that arrived again would write
        # its specialty over the newer one, which is the bus's matter and no part of this test.
        second.bus.hand_on_waiting(_made_since(world, known))
        world.bus.hand_on_waiting(_made_since(second, known))

        for computer in (world, second):
            assert json.loads(str(_column(computer, nuno, "specialties"))) == [str(RODENTS)]
            assert _column(computer, nuno, "status") == "Inactive"


def test_a_specialty_replaces_the_groups_she_held(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)

        world.service.update_person(founder, nuno, _changes(specialty=frozenset({RODENTS})))

        assert json.loads(str(_column(world, nuno, "specialties"))) == [str(RODENTS)]


def test_the_groups_of_a_specialist_grant_join_her_specialties_and_reach_every_computer(
    tmp_path: Path,
) -> None:
    (tmp_path / "founder").mkdir()
    (tmp_path / "other").mkdir()
    with founded_world(tmp_path / "founder") as (world, founder):
        nuno = add_person(world, founder, NUNO)
        specialist = specialist_grant_of(frozenset({RODENTS}))

        world.service.update_person(founder, nuno, _changes(roles_to_grant=(specialist,)))

        with joining_world(tmp_path / "other", world) as other:
            deliver(world, other)
            for computer in (world, other):
                groups = set(json.loads(str(_column(computer, nuno, "specialties"))))
                assert groups == {str(BIRDS), str(RODENTS)}


def test_a_grant_that_carries_no_group_leaves_her_specialties_as_they_were(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)

        world.service.update_person(
            founder, nuno, _changes(roles_to_grant=(grant_of(Role.COORDINATOR),))
        )

        assert json.loads(str(_column(world, nuno, "specialties"))) == [str(BIRDS)]


def test_an_empty_specialty_removes_every_group_and_none_leaves_them(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        world.service.update_person(
            founder, nuno, _changes(roles_to_grant=(grant_of(Role.COORDINATOR),))
        )
        assert json.loads(str(_column(world, nuno, "specialties"))) == [str(BIRDS)]

        world.service.update_person(founder, nuno, _changes(specialty=frozenset()))

        assert json.loads(str(_column(world, nuno, "specialties"))) == []


def test_a_person_set_inactive_becomes_active_when_a_role_is_granted_and_not_otherwise(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        world.service.update_person(founder, nuno, _changes(status=PersonStatus.INACTIVE))
        assert _column(world, nuno, "status") == "Inactive"

        world.service.update_person(founder, nuno, _changes(specialty=frozenset({RODENTS})))
        assert _column(world, nuno, "status") == "Inactive"
        world.service.update_person(
            founder, nuno, _changes(roles_to_grant=(grant_of(Role.ML_PRACTITIONER),))
        )

        assert _column(world, nuno, "status") == "Active"


def test_a_change_leaves_the_display_name_that_she_wrote_after_the_coordinator_read_her(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        world.own.connection.execute(
            'UPDATE "person" SET "display_name" = ? WHERE "id" = ?', ("Nuno P.", str(nuno))
        )
        world.own.connection.commit()

        world.service.update_person(founder, nuno, _changes(status=PersonStatus.INACTIVE))

        assert _column(world, nuno, "display_name") == "Nuno P."


def test_the_records_are_signed_by_the_coordinator_and_a_removal_supersedes_its_grant(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        before = {r.identifier for r in world.outbox.records_for(SHARED)}
        expert_grant = _grant_rows(world, nuno)  # Both grants stand.
        grant_ids = {
            row[0]
            for row in world.own.connection.execute(
                'SELECT "id" FROM "role_grant" WHERE "person" = ? AND "role" = ?',
                (str(nuno), "expert"),
            )
        }

        world.service.update_person(
            founder,
            nuno,
            _changes(roles_to_remove=frozenset({Role.EXPERT}), status=PersonStatus.INACTIVE),
        )

        made = [r for r in world.outbox.records_for(SHARED) if r.identifier not in before]
        assert len(expert_grant) == 2
        assert [r.type for r in made] == ["RoleGrant", "Person"]
        assert {r.author for r in made} == {founder}
        assert {str(made[0].superseded_record)} == grant_ids
        assert made[1].superseded_record is None


def test_a_second_computer_that_receives_the_records_reaches_the_same_rows(tmp_path: Path) -> None:
    (tmp_path / "founder").mkdir()
    (tmp_path / "other").mkdir()
    with founded_world(tmp_path / "founder") as (world, founder):
        nuno = add_person(world, founder, NUNO)
        world.service.update_person(
            founder,
            nuno,
            _changes(
                roles_to_remove=frozenset({Role.EXPERT}),
                roles_to_grant=(grant_of(Role.COORDINATOR),),
                specialty=frozenset({RODENTS}),
                status=PersonStatus.INACTIVE,
            ),
        )
        with joining_world(tmp_path / "other", world) as other:
            deliver(world, other)
            deliver(world, other)

            for table in ("role_grant",):
                mine = world.own.connection.execute(
                    f'SELECT * FROM "{table}" ORDER BY "id"'  # noqa: S608  # nosec B608  # Fixed names only.
                ).fetchall()
                theirs = other.own.connection.execute(
                    f'SELECT * FROM "{table}" ORDER BY "id"'  # noqa: S608  # nosec B608  # Fixed names only.
                ).fetchall()
                assert mine == theirs
            for column in ("status", "specialties", "display_name", "language"):
                assert _column(other, nuno, column) == _column(world, nuno, column)


def test_the_first_two_active_coordinators_may_not_each_set_herself_inactive(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        add_person(world, founder, SELMA)
        before = world.snapshot()

        with pytest.raises(errors.OwnChangeNeedsAnotherCoordinator):
            world.service.update_person(founder, founder, _changes(status=PersonStatus.INACTIVE))

        assert world.snapshot() == before


def test_a_coordinator_may_set_another_coordinator_inactive_while_one_stays_active(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        selma = add_person(world, founder, SELMA)

        world.service.update_person(founder, selma, _changes(status=PersonStatus.INACTIVE))

        assert _column(world, selma, "status") == "Inactive"


def test_the_last_active_coordinator_may_neither_leave_nor_lose_the_role(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        before = world.snapshot()

        for changes in (
            _changes(status=PersonStatus.INACTIVE),
            _changes(roles_to_remove=frozenset({Role.COORDINATOR})),
        ):
            with pytest.raises(errors.LastActiveCoordinator):
                world.service.update_person(founder, founder, changes)

        assert world.snapshot() == before


def test_a_coordinator_who_is_inactive_does_not_count_as_another_active_one(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        selma = add_person(world, founder, SELMA)
        set_inactive(world, founder, selma)

        with pytest.raises(errors.LastActiveCoordinator):
            world.service.update_person(founder, founder, _changes(status=PersonStatus.INACTIVE))


def test_a_person_with_an_open_assignment_cannot_be_set_inactive_but_may_be_given_a_role(
    tmp_path: Path,
) -> None:
    assignments = FakeOpenAssignments()
    with founded_world(tmp_path, assignments=assignments) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        assignments.holders[nuno] = an_open_assignment(nuno)

        with pytest.raises(errors.PersonHoldsOpenAssignment):
            world.service.update_person(founder, nuno, _changes(status=PersonStatus.INACTIVE))
        world.service.update_person(
            founder, nuno, _changes(roles_to_grant=(grant_of(Role.ML_PRACTITIONER),))
        )

        assert _column(world, nuno, "status") == "Active"


def _change_specialty_elsewhere(world: FoundingWorld, author: PersonId, person: PersonId) -> None:
    # The record stands in for one that another coordinator's computer sent.
    organisation = world.own.connection.execute('SELECT "id" FROM "organisation"').fetchone()
    elsewhere = records.PersonBody(
        person=person,
        organisation=OrganisationId(uuid.UUID(organisation[0])),
        specialties=frozenset({RODENTS}),
    )
    hand_in(world, author, records.PERSON, elsewhere)


def test_a_person_whom_the_coordinator_confirmed_unchanged_counts_as_read(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        world.service.update_person(founder, nuno, _changes())
        _change_specialty_elsewhere(world, founder, nuno)

        with pytest.raises(errors.PersonChangedMeanwhile):
            world.service.update_person(founder, nuno, _changes(status=PersonStatus.INACTIVE))


def test_a_change_after_another_act_changed_her_is_refused_until_the_coordinator_reads_again(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        service = world.service
        service._note_read(founder, nuno)  # noqa: SLF001  # pylint: disable=protected-access  # Stands in for get_person.
        _change_specialty_elsewhere(world, founder, nuno)

        with pytest.raises(errors.PersonChangedMeanwhile):
            service.update_person(founder, nuno, _changes(status=PersonStatus.INACTIVE))
        service._note_read(founder, nuno)  # noqa: SLF001  # pylint: disable=protected-access  # Stands in for her next read.
        service.update_person(founder, nuno, _changes(status=PersonStatus.INACTIVE))

        assert _column(world, nuno, "status") == "Inactive"


def test_a_coordinator_who_changes_a_person_twice_without_reading_again_is_not_refused(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        world.service._note_read(founder, nuno)  # noqa: SLF001  # pylint: disable=protected-access  # Stands in for get_person.

        world.service.update_person(founder, nuno, _changes(specialty=frozenset({RODENTS})))
        world.service.update_person(founder, nuno, _changes(status=PersonStatus.INACTIVE))

        assert _column(world, nuno, "status") == "Inactive"


@pytest.mark.parametrize(
    "changes",
    [
        _changes(status=PersonStatus.ACTIVE),
        _changes(roles_to_grant=(grant_of(Role.ANNOTATOR),)),
    ],
)
def test_an_anonymised_person_stays_inactive(tmp_path: Path, changes: PersonChanges) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        world.own.connection.execute('UPDATE "person" SET "anonymised" = 1')
        world.own.connection.commit()
        before = world.snapshot()

        with pytest.raises(errors.AnonymisedStaysInactive):
            world.service.update_person(founder, nuno, changes)

        assert world.snapshot() == before


def test_an_anonymised_person_may_still_lose_a_role_or_change_her_specialty(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        world.own.connection.execute(
            'UPDATE "person" SET "anonymised" = 1 WHERE "id" = ?', (str(nuno),)
        )
        world.own.connection.commit()

        world.service.update_person(
            founder, nuno, _changes(roles_to_remove=frozenset({Role.EXPERT}))
        )

        assert _roles(world, nuno) == {Role.ANNOTATOR}


def test_a_computer_without_the_coordinators_key_cannot_sign_the_change(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        world.secrets.private_keys.clear()
        before = world.snapshot()

        with pytest.raises(SigningKeyMissingError):
            world.service.update_person(founder, nuno, _changes(status=PersonStatus.INACTIVE))

        assert world.snapshot() == before


def test_a_person_that_the_organisation_does_not_hold_is_an_unknown_identifier(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        before = world.snapshot()

        # P2 makes the caller name a person of the organisation (UC-36 pre), so the local API
        # answers the kernel's error with 404 where a plain LookupError would answer 500.
        with pytest.raises(UnknownIdentifierError, match="no person"):
            world.service.update_person(founder, PersonId(uuid.uuid4()), _changes())

        assert world.snapshot() == before


def test_a_change_that_names_nothing_leaves_the_file_as_it_was(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        before = database_digest(world.own.connection)

        world.service.update_person(founder, nuno, _changes())

        assert database_digest(world.own.connection) == before


_ROLES = st.sampled_from([Role.ANNOTATOR, Role.EXPERT, Role.ML_PRACTITIONER, Role.COORDINATOR])


@settings(max_examples=12)
@given(
    grants=st.frozensets(_ROLES),
    removals=st.frozensets(st.sampled_from([Role.ANNOTATOR, Role.EXPERT])),
)
def test_the_roles_after_a_change_are_the_roles_before_less_the_removed_plus_the_granted(
    grants: frozenset[Role], removals: frozenset[Role]
) -> None:
    import tempfile  # noqa: PLC0415  # pylint: disable=import-outside-toplevel  # A fresh folder for each example, which the fixture of pytest cannot give.

    with tempfile.TemporaryDirectory() as folder, founded_world(Path(folder)) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        before = _roles(world, nuno)

        world.service.update_person(
            founder,
            nuno,
            _changes(
                roles_to_grant=tuple(grant_of(role) for role in sorted(grants)),
                roles_to_remove=removals,
            ),
        )

        assert _roles(world, nuno) == (before - removals) | grants
