"""The consensus rule reads the experts on hand at an arrival from Synchronisation's real file.

A coordinator adds a person who holds the expert role, grants her a specialist role that ends on
30 June 2030, and later removes her expert role, each through ``update_person``, so the module's
handler writes the grants' rows (UC-36). The exchange then keeps the records as arrived and
counted, at a stamp that each test chooses. The people view counts a grant and its removal only
once their records arrived, and reads the grants' instants at the arrival's stamp (D-273, D-947,
D-1091).
"""

import datetime as dt
import hashlib
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Final

from pacha.annotation.adapters import ExpertsInForceView
from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Verdict, encode_record
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import OwnerFile, PeopleView
from pacha.synchronisation.domain import last_instant_of
from pacha.synchronisation.exchange_store import ExchangeStore, ReadRecord
from tests.support.clock import START, FakeClock
from tests.support.exchange_world import EveryActCounts, waiting_file
from tests.support.founding import SHARED, FoundingWorld
from tests.support.people import (
    NUNO,
    RODENTS,
    add_person,
    founded_world,
    no_changes,
    specialist_grant_of,
)

LAST: Final = last_instant_of(dt.date(2030, 6, 30))
"""The last instant of the specialist grant of ``specialist_grant_of``."""

LANDED: Final = START + dt.timedelta(hours=2)
"""When the grants' records arrive, two hours after the coordinator gave them."""

NOBODY: Final = ExpertsOnHand(frozenset(), frozenset())


def _changes(**fields: object) -> PersonChanges:
    return PersonChanges.model_validate({**no_changes(), **fields})


def _land(world: FoundingWorld, stamp: dt.datetime) -> None:
    # The exchange keeps every waiting record as arrived at its file's stamp; a record that
    # arrived earlier keeps its first arrival (D-601, D-1091).
    records = world.outbox.records_for(SHARED)
    name = stamp.strftime("%H%M%S")
    store = ExchangeStore(world.own)
    # The arrival check reads the key that signed each record's file (UC-10 E15). The founder's
    # computer wrote every record here, so its key signs the file.
    store.settle(
        replace(waiting_file(name, hashlib.sha256(name.encode()).hexdigest()), key=records[0].key),
        [ReadRecord.read(encode_record(record)) for record in records],
        stamp,
    )
    # A kept record counts only once the arrival check judges it at the end of its turn (D-370).
    # Every act of these tests comes from the founder, so the stand-in check refuses none.
    store.judge_acts(EveryActCounts(), {})


def _after_every_record_of(stamp: dt.datetime) -> ArrivalKey:
    # The greatest identifier comes after every record that arrived with the same stamp.
    return ArrivalKey(stamp, RecordId(uuid.UUID(int=(1 << 128) - 1)))


def test_a_grant_counts_from_its_records_arrival_until_its_last_instant(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        specialist = specialist_grant_of(frozenset({RODENTS}))
        world.service.update_person(founder, nuno, _changes(roles_to_grant=(specialist,)))
        _land(world, LANDED)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        organisation = people.organisation_of(founder)
        experts = ExpertsInForceView(people)

        readings = [
            experts.experts_at(organisation, _after_every_record_of(at))
            for at in (
                LANDED - dt.timedelta(seconds=1),
                LANDED,
                LAST,
                LAST + dt.timedelta(microseconds=1),
            )
        ]

    # Both grants start before their records arrive, yet count only from that arrival.
    assert readings == [
        NOBODY,
        ExpertsOnHand(frozenset({nuno}), frozenset({nuno})),
        ExpertsOnHand(frozenset({nuno}), frozenset({nuno})),
        ExpertsOnHand(frozenset({nuno}), frozenset()),
    ]


def test_a_removal_counts_from_its_records_arrival(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        _land(world, LANDED)
        world.clock.advance(dt.timedelta(hours=3))
        world.service.update_person(
            founder, nuno, _changes(roles_to_remove=frozenset({Role.EXPERT}))
        )
        removed = LANDED + dt.timedelta(hours=2)
        _land(world, removed)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        organisation = people.organisation_of(founder)

        readings = [
            people.with_role_on_arrival(organisation, Role.EXPERT, _after_every_record_of(at))
            for at in (removed - dt.timedelta(seconds=1), removed)
        ]

    # The removal happened at 12:30 and its record arrived at 13:30, so a record that arrived
    # at 13:29:59 still finds her an expert.
    assert readings == [frozenset({nuno}), frozenset()]


def test_a_grant_whose_record_does_not_count_never_counts(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        nuno = add_person(world, founder, NUNO)
        _land(world, LANDED)
        people = PeopleView(OwnerFile.of(world.folder, Module.SYNCHRONISATION), FakeClock())
        organisation = people.organisation_of(founder)
        key = _after_every_record_of(LANDED)
        counted = people.with_role_on_arrival(organisation, Role.EXPERT, key)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE record SET verdict = ? WHERE type = 'RoleGrant'", (Verdict.NOT_COUNTED,)
            )

        refused = people.with_role_on_arrival(organisation, Role.EXPERT, key)

    assert (counted, refused) == (frozenset({nuno}), frozenset())
