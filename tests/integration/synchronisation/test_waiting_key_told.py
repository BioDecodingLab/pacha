"""Each coordinator hears once of a new key, from her exchange or from her shell's reaction.

Real computers exchange real signed record files through one fake store, and each coordinator's
shell keeps its notices in its own SQLite file. Iker's laptop makes a new key after a restore.
Greta's computer receives the registration before anyone countersigned it, so her exchange tells
her. Lena's computer receives the registration with its countersignature, so her shell's reaction
tells her (UC-10 E12.3, V6; D-954, C52 of D-1079). The people are invented.
"""

import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.dtos import Notice
from pacha.shared_kernel.enumerations import (
    NoticeKind,
    Role,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.identifiers import ComputerId, PersonId
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.domain import ComputerKey
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.records import RecordMaker
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.exchange_world import PERSON, Computer, World, world_in
from tests.support.membership import found, grant, person_of, sign_up
from tests.support.notice_audience import FakeAudience


@dataclass(frozen=True)
class _Coordinator:
    """A coordinator's computer, whose shell hears of the records and of the exchange's finds."""

    person: PersonId
    computer: Computer
    shell: ShellSetup

    def synchronise(self) -> None:
        self.computer.service.synchronise(
            self.person, SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
        )

    def countersign(self, laptop: Computer) -> None:
        self.computer.service.countersign_key_registration(self.computer.key, laptop.key)

    def keys_waiting(self) -> int:
        return len(self.computer.store.files_in(FileState.WAITING_FOR_KEY))

    def new_computers(self) -> list[Notice]:
        listed = self.shell.service.list_notices(self.person, None)
        return [notice for notice in listed if notice.kind is NoticeKind.COMPUTER_ADDED]


@contextmanager
def _coordinator(world: World, name: str, person: PersonId) -> Iterator[_Coordinator]:
    folder = world.root / f"{name}-shell"
    folder.mkdir(parents=True)
    with shell_in(folder) as shell:
        shell.readings.allowed.add(person)
        computer = world.computer(
            name,
            author=person,
            reacts=True,
            countersigned=True,
            notices=ShellStoreNotices(shell.own, world.clock),
        )
        # The exchange world signs files apart from the service, whose secure store starts empty,
        # and a coordinator's computer countersigns only with a key that it holds (D-885).
        computer.secrets.keep_private_key(computer.signer.private)
        audience = FakeAudience(coordinator_set=frozenset({person}))
        computer.bus.subscribe(DesktopShellSubscriber(shell.own, audience).subscriber)
        yield _Coordinator(person, computer, shell)


def _organisation(world: World, greta: _Coordinator, *others: PersonId) -> PersonId:
    """Found the organisation with its coordinators and Iker, and give Iker's identifier."""
    world.acts = MembershipCheck()
    found(greta.computer)
    for person in (greta.person, *others):
        grant(greta.computer, person, Role.COORDINATOR, world.clock.now())
    greta.synchronise()
    iker = world.computer("iker", author=person_of("iker"))
    sign_up(iker)
    world.advance()
    iker.synchronise()
    return iker.author


def _send_new_key(world: World, person: PersonId) -> Computer:
    """Send the registration of a person's new key, which no computer trusts yet (E12.3)."""
    laptop = world.computer("restored", register=False, author=person)
    key = ComputerKey.registered(person, ComputerId(uuid.uuid4()), laptop.signer.public_key())
    maker = RecordMaker(world.clock, laptop.key)
    laptop.outbox.append(key.record_of(maker, act="make_computer_key"))
    world.advance()
    laptop.synchronise()
    world.advance()
    return laptop


def test_a_coordinator_hears_of_a_waiting_key_and_keeps_one_read_notice_after_she_countersigns(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world, _coordinator(world, "greta", PERSON) as greta:
        iker = _organisation(world, greta)
        laptop = _send_new_key(world, iker)

        greta.synchronise()
        waiting = greta.keys_waiting()
        (told,) = greta.new_computers()
        assert told.notice is not None
        greta.shell.service.mark_notices_read(greta.person, {told.notice})
        greta.countersign(laptop)
        world.advance()
        greta.synchronise()

        assert waiting == 1
        assert json.loads(told.text or "{}") == {"person": str(iker), "act": "make_computer_key"}
        # Greta's computer applied the key's file, so the shell's reaction listed the notice too.
        assert greta.keys_waiting() == 0
        (kept,) = greta.new_computers()
        assert (kept.notice, kept.text, kept.read) == (told.notice, told.text, True)


def test_a_coordinator_hears_of_a_waiting_key_in_the_exchange_that_brings_her_role(
    tmp_path: Path,
) -> None:
    with (
        world_in(tmp_path) as world,
        _coordinator(world, "greta", PERSON) as greta,
        _coordinator(world, "lena", person_of("lena")) as lena,
    ):
        iker = _organisation(world, greta, lena.person)
        _send_new_key(world, iker)

        lena.synchronise()

        # Lena's role comes with the records of this exchange, so her computer tells her of the
        # key only after those records apply.
        assert len(lena.new_computers()) == 1


def test_a_coordinator_whose_computer_receives_the_key_already_countersigned_hears_of_it_too(
    tmp_path: Path,
) -> None:
    with (
        world_in(tmp_path) as world,
        _coordinator(world, "greta", PERSON) as greta,
        _coordinator(world, "lena", person_of("lena")) as lena,
    ):
        iker = _organisation(world, greta, lena.person)
        # Lena's computer learns who coordinates before the key comes. A first exchange that
        # brought both would keep the key waiting, and the exchange itself would tell her.
        lena.synchronise()
        laptop = _send_new_key(world, iker)
        greta.synchronise()
        greta.countersign(laptop)
        world.advance()
        greta.synchronise()
        world.advance()

        lena.synchronise()

        assert lena.keys_waiting() == 0
        (heard,) = lena.new_computers()
        assert json.loads(heard.text or "{}") == {"person": str(iker), "act": "make_computer_key"}
        assert not heard.read
