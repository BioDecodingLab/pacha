"""A revocation travels in a real record file and marks the key on every computer that reacts.

Each computer keeps a real SQLite file and exchanges real signed record files through a fake
store, and the Rust check judges every file (D-1046). Greta's computer revokes the key of Iker's
laptop; once her file arrives, both computers' rows mark that key revoked, and a second exchange
changes nothing (D-603, C52 of D-1079). The contract test of revoke_computer_key checks that the
operation writes this record.
"""

import uuid
from pathlib import Path
from typing import Final

from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import ComputerId, PersonId
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.domain import ComputerKey
from pacha.synchronisation.records import COMPUTER_KEY_REVOCATION, RecordMaker
from tests.support.exchange_world import Computer, World, world_in

_GRETA: Final = PersonId(uuid.UUID("3a1f0c2e-7b4d-4e8a-9c6f-1d2e3f4a5b6c"))
_IKER: Final = PersonId(uuid.UUID("8e4a3f5b-0c6d-4e9f-a1b2-4c5d6e7f8091"))
_LAPTOP: Final = ComputerId(uuid.UUID("7d3f2e4a-9b5c-4d8e-8f1a-3b4c5d6e7f80"))


def _revoked(own: OwnFile) -> set[str]:
    rows = own.connection.execute(
        'SELECT "computer_key" FROM "computer_key" WHERE "revoked" = 1'
    ).fetchall()
    return {str(row[0]) for row in rows}


def _key_tables(own: OwnFile) -> tuple[list[tuple[object, ...]], list[tuple[object, ...]]]:
    keys = own.connection.execute('SELECT * FROM "computer_key" ORDER BY "id"').fetchall()
    revocations = own.connection.execute(
        'SELECT "id" FROM "computer_key_revocation" ORDER BY "id"'
    ).fetchall()
    return keys, revocations


def _revoke_ikers_laptop(world: World) -> tuple[Computer, Computer]:
    """Register Iker's laptop on both computers, then put Greta's revocation of it in her outbox."""
    greta = world.computer("greta", reacts=True)
    iker = world.computer("iker", reacts=True)
    laptop = ComputerKey.registered(_IKER, _LAPTOP, iker.signer.public_key())
    iker.outbox.append(laptop.record_of(RecordMaker(world.clock, iker.key)))
    _exchange(world, iker, greta)
    revocation = ComputerKey.stored(_IKER, _LAPTOP, iker.key, revoked=False).revoke()
    greta.outbox.append(revocation.record_of(RecordMaker(world.clock, greta.key), _GRETA))
    return greta, iker


def _exchange(world: World, *computers: Computer) -> None:
    for computer in computers:
        computer.synchronise()
        world.advance()


def test_a_revocation_in_a_record_file_marks_the_key_on_both_computers(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        greta, iker = _revoke_ikers_laptop(world)

        _exchange(world, greta, iker, greta)

        arrived = [
            arrival.record
            for arrival in iker.arrived()
            if arrival.record.type == COMPUTER_KEY_REVOCATION
        ]
        assert [(record.author, record.verdict) for record in arrived] == [(_GRETA, Verdict.COUNTS)]
        assert _revoked(iker.own) == _revoked(greta.own) == {iker.key}


def test_a_second_exchange_leaves_the_revoked_rows_as_they_are(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        greta, iker = _revoke_ikers_laptop(world)
        _exchange(world, greta, iker)
        before = _key_tables(iker.own)

        _exchange(world, greta, iker)

        assert _key_tables(iker.own) == before
        assert len(before[1]) == 1
