"""The notice of a new computer key that waits: whom it tells, of which keys, and how often.

Each test keeps a new key's first record file as the exchange keeps a file that waits for its key,
then lets the part tell this computer's person (UC-10 E12.3, UC-44 V4.1; D-361, D-954). The
integration test runs real files through the exchange.
"""

import datetime as dt
import json
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest
from pydantic import JsonValue

from pacha.shared_kernel.enumerations import NoticeKind, Role, RoleGrantState
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation import waiting_keys
from pacha.synchronisation.domain import ComputerKey
from pacha.synchronisation.key_trust import WaitingRegistration
from pacha.synchronisation.records import FOUNDING_RECORD, AddedComputerAct, RecordMaker
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.waiting_keys import WaitingKeyNotices
from tests.support.clock import FakeClock
from tests.support.exchange_world import PERSON
from tests.support.founding import waiting_records
from tests.support.key_registrations import keep_arrived_in_file, keep_waiting_records
from tests.support.people import founded_world, key_of
from tests.support.store_room import KeptNotices, grant_role

IKER: Final = PersonId(uuid.UUID("5c2e1d3f-8a4b-4c7d-9e0f-2a3b4c5d6e7f"))


@dataclass(frozen=True)
class _Registration:
    """What a new key's registration says.

    Attributes:
        person: The person whose key it names.
        act: The command that wrote it, or None for the first key of a sign-up.
        author: The member who wrote it, or None when the person wrote it herself.
    """

    person: PersonId
    act: AddedComputerAct | None = "make_computer_key"
    author: PersonId | None = None


@dataclass
class _Computer:
    """This computer's file, with the keys that wait in it and what its person hears."""

    own: OwnFile
    clock: FakeClock = field(default_factory=FakeClock)
    notices: KeptNotices = field(default_factory=KeptNotices)

    def receive(self, *registrations: _Registration) -> list[ComputerKey]:
        """Keep a new key's file for each registration, listed in the order given.

        The computer lists its waiting files by path, and a file's name begins with its key's
        random fingerprint. The keys are therefore sorted first, so that a test decides which key
        the part reads first.
        """
        drawn = [ComputerKey.create(named.person, clock=self.clock) for named in registrations]
        drawn.sort(key=lambda key: key.computer_key)
        keys = [
            ComputerKey(named.person, key.computer, key.private)
            for named, key in zip(registrations, drawn, strict=True)
        ]
        for named, key in zip(registrations, keys, strict=True):
            record = key.record_of(RecordMaker(self.clock, key.computer_key), act=named.act)
            if named.author is not None:
                record = record.model_copy(update={"author": named.author})
            keep_waiting_records(self.own, key, [record], self.clock)
        return keys

    def tell(self, member: PersonId = PERSON) -> None:
        WaitingKeyNotices(self.own, clock=self.clock, notices=self.notices).tell(member)

    def told(self, member: PersonId = PERSON) -> dict[str, JsonValue]:
        """Give the text of each notice that the member hears of a new key, by its fingerprint."""
        return {
            occasion: json.loads(text or "{}")
            for (person, kind, occasion), text in self.notices.told.items()
            if (person, kind) == (member, NoticeKind.COMPUTER_ADDED)
        }


@contextmanager
def _computer_of(
    folder: Path, role: Role = Role.COORDINATOR, state: RoleGrantState = RoleGrantState.GRANTED
) -> Iterator[_Computer]:
    with open_own_file(folder) as own:
        grant_role(own, PERSON, role, state)
        yield _Computer(own)


@pytest.mark.parametrize("act", ["make_computer_key", "register_computer_key"])
def test_a_waiting_key_tells_the_coordinator_whose_it_is_and_which_command_made_it(
    tmp_path: Path, act: AddedComputerAct
) -> None:
    with _computer_of(tmp_path) as computer:
        (key,) = computer.receive(_Registration(IKER, act))

        computer.tell()

        assert computer.told() == {key.computer_key: {"person": str(IKER), "act": act}}


def test_a_key_that_another_member_registers_under_her_record_tells_her_with_her_own_name(
    tmp_path: Path,
) -> None:
    with _computer_of(tmp_path) as computer:
        (key,) = computer.receive(_Registration(PERSON, author=IKER))

        computer.tell()

        # She did not add this computer, so she must hear of it before anyone countersigns its key
        # (UC-10 E15).
        named = {"person": str(PERSON), "act": "make_computer_key"}
        assert computer.told() == {key.computer_key: named}


def test_each_waiting_key_tells_once_and_a_later_key_tells_once_more(tmp_path: Path) -> None:
    with _computer_of(tmp_path) as computer:
        keys = computer.receive(_Registration(IKER), _Registration(IKER))
        computer.tell()
        first = computer.told()
        computer.clock.advance(dt.timedelta(minutes=20))

        computer.tell()
        second = computer.told()
        keys += computer.receive(_Registration(IKER))
        computer.tell()

        assert first.keys() == {key.computer_key for key in keys[:2]}
        assert second == first
        assert computer.told().keys() == {key.computer_key for key in keys}


@pytest.mark.parametrize(
    ("role", "state"),
    [
        pytest.param(Role.EXPERT, RoleGrantState.GRANTED, id="an expert"),
        pytest.param(Role.COORDINATOR, RoleGrantState.WITHDRAWN, id="a coordinator until then"),
    ],
)
def test_a_person_without_the_coordinator_role_hears_nothing_and_her_computer_checks_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, role: Role, state: RoleGrantState
) -> None:
    def check(_own: OwnFile) -> Mapping[str, WaitingRegistration]:
        pytest.fail("the Rust check ran on a computer that tells nobody (D-1046)")

    monkeypatch.setattr(waiting_keys, "waiting_registrations", check)
    with _computer_of(tmp_path, role, state) as computer:
        computer.receive(_Registration(IKER))

        computer.tell()

        assert not computer.notices.told


def test_a_computer_that_she_added_herself_tells_nothing_and_hides_no_key_behind_it(
    tmp_path: Path,
) -> None:
    with _computer_of(tmp_path) as computer:
        _hers, behind = computer.receive(_Registration(PERSON), _Registration(IKER))

        computer.tell()

        assert computer.told().keys() == {behind.computer_key}


def test_the_first_key_of_a_sign_up_tells_nothing_and_hides_no_key_behind_it(
    tmp_path: Path,
) -> None:
    with _computer_of(tmp_path) as computer:
        _first, behind = computer.receive(_Registration(IKER, act=None), _Registration(IKER))

        computer.tell()

        assert computer.told().keys() == {behind.computer_key}


def test_a_key_that_a_coordinators_computer_refused_tells_nothing_and_hides_no_key_behind_it(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, greta):
        # Trust starts from the founding record, so her refusal counts only once that record
        # arrived in a file of her key (D-954).
        founding = waiting_records(world)[FOUNDING_RECORD]
        greta_key = key_of(world, greta).computer_key
        keep_arrived_in_file(world.own, founding, greta_key)
        computer = _Computer(world.own, world.clock)
        refused, behind = computer.receive(_Registration(IKER), _Registration(IKER))
        refusal = refused.reject(greta_key, "another account wrote the registration")
        maker = RecordMaker(world.clock, greta_key)
        keep_arrived_in_file(world.own, refusal.record_of(maker, refused, greta), greta_key)

        computer.tell(greta)

        assert computer.told(greta).keys() == {behind.computer_key}
