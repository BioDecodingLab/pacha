"""A computer restored from a backup sends under its new key only what the store lacks (UC-10 E12).

Two computers share one fake store over real SQLite files and real signed record files. The
original laptop sends puma in file 0002 of its key; the restored copy still holds puma in its
outbox and has a new key, as ``make_computer_key`` leaves it. Its next exchange receives first
and drops puma, since the store already holds it (UC-10 E12.3, D-601).
"""

import uuid
from pathlib import Path

from pacha.shared_kernel.identifiers import ComputerId, ComputerKeyId, RecordId
from pacha.shared_kernel.records import decode_record
from pacha.synchronisation.domain import ComputerKey
from pacha.synchronisation.file_parts import record_lines_of, sent_file_of
from pacha.synchronisation.records import RecordMaker
from tests.support.exchange_world import PERSON, SHARED, World, world_in


def _carriers(world: World, record: RecordId) -> list[tuple[ComputerKeyId, int]]:
    """List the key and number of each stored file that carries a record."""
    found: list[tuple[ComputerKeyId, int]] = []
    for content in world.store.files.values():
        lines = record_lines_of(content)
        if any(decode_record(line).identifier == record for line in lines):
            sent = sent_file_of(content)
            found.append((sent.key, sent.number))
    return found


def test_a_restored_computer_drops_what_the_store_holds_and_sends_the_rest_under_its_new_key(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        laptop = world.computer("laptop")
        laptop.append()
        laptop.synchronise()
        world.advance()
        puma = laptop.record(label="puma")
        laptop.outbox.append(puma)
        laptop.synchronise()
        world.advance()
        # The backup was made before puma went up, so the restored outbox still holds it beside
        # an answer that the old key never sent, and the new key's registration (UC-10 E12.3).
        never_sent = laptop.record(label="tapir")
        restored = world.computer("restored")
        registration = ComputerKey.registered(
            PERSON, ComputerId(uuid.uuid4()), restored.signer.public_key()
        ).record_of(RecordMaker(world.clock, restored.key), act="make_computer_key")
        restored.outbox.append(puma, never_sent, registration)

        restored.synchronise()

        assert _carriers(world, puma.identifier) == [(laptop.key, 2)]
        assert _carriers(world, never_sent.identifier) == [(restored.key, 1)]
        assert _carriers(world, registration.identifier) == [(restored.key, 1)]
        assert restored.outbox.records_for(SHARED) == []
        assert puma.identifier in {arrival.record.identifier for arrival in restored.arrived()}


def test_a_computer_with_records_of_its_own_key_alone_sends_before_it_receives(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        laptop = world.computer("laptop")
        sent = laptop.append(2)

        laptop.synchronise()

        # Its own file comes back in the same exchange, so the records arrive at once (main.2).
        arrived = [arrival.record.identifier for arrival in laptop.arrived()]
        assert sorted(arrived) == sorted(record.identifier for record in sent)
        assert laptop.outbox.records_for(SHARED) == []
