"""replace_storage_client: a coordinator's client record replaces the founding record's client.

The tests found an organisation first, let time pass, and then replace the client, so the clock
orders the records as it does on a real computer (D-371, D-772).
"""

import datetime as dt
from pathlib import Path
from uuid import UUID

import pytest

from pacha.shared_kernel.dtos import StorageClient
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import ClientId, PersonId
from pacha.synchronisation import records
from pacha.synchronisation.client_rows import ClientRows
from pacha.synchronisation.ports import SigningKeyMissingError
from tests.support.founding import (
    DETAILS,
    NEW_CLIENT,
    PLACE,
    SHARED,
    FoundingWorld,
    access,
    founding_world,
    waiting_records,
)

ONE_MONTH = dt.timedelta(days=30)


def _founded(world: FoundingWorld) -> PersonId:
    world.service.found_organisation(access(), PLACE, DETAILS)
    world.clock.advance(ONE_MONTH)
    person = records.read_body(records.PersonBody, waiting_records(world)[records.PERSON])
    return person.person


def _current(world: FoundingWorld) -> ClientId | None:
    with world.own.transaction() as connection:
        client = ClientRows(connection).in_force()
    return None if client is None else client.client_id


def test_the_new_client_becomes_the_current_one(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        coordinator = _founded(world)

        world.service.replace_storage_client(coordinator, NEW_CLIENT)

        assert _current(world) == NEW_CLIENT.client_id


def test_the_first_client_record_supersedes_nothing_and_the_founding_record_stays(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        coordinator = _founded(world)
        founding = waiting_records(world)[records.FOUNDING_RECORD]

        world.service.replace_storage_client(coordinator, NEW_CLIENT)

        waiting = {r.type: r for r in world.outbox.records_for(SHARED)}
        row = world.own.connection.execute('SELECT "client" FROM "founding_record"').fetchone()
    record = waiting[records.CLIENT_RECORD]
    assert record.superseded_record is None
    assert record.author == coordinator
    assert record.key == founding.key
    assert tuple(row) == (access().client.client_id,)  # type: ignore[union-attr]  # The founder of this test brought a client.


def test_a_second_replacement_supersedes_the_first_client_record(tmp_path: Path) -> None:
    third = StorageClient(
        client_id=ClientId("third-client"),
        secret="invented-third-secret",  # noqa: S106  # An invented value of a fake storage.
        secret_expiry=None,
        audience=None,
        published_confirmed=True,
    )
    with founding_world(tmp_path) as world:
        coordinator = _founded(world)
        world.service.replace_storage_client(coordinator, NEW_CLIENT)
        world.clock.advance(ONE_MONTH)

        world.service.replace_storage_client(coordinator, third)

        client_records = [
            r for r in world.outbox.records_for(SHARED) if r.type == records.CLIENT_RECORD
        ]
        client_records.sort(key=lambda r: r.time)
        assert client_records[1].superseded_record == client_records[0].identifier
        assert _current(world) == "third-client"


def test_the_clients_secret_stays_out_of_the_client_record(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        coordinator = _founded(world)

        world.service.replace_storage_client(coordinator, NEW_CLIENT)

        text = "".join(r.model_dump_json() for r in world.outbox.records_for(SHARED))
    assert NEW_CLIENT.secret is not None
    assert NEW_CLIENT.secret not in text
    assert str(NEW_CLIENT.secret_expiry) in text


def test_an_organisation_that_was_never_founded_has_no_client_to_replace(tmp_path: Path) -> None:
    with (
        founding_world(tmp_path) as world,
        pytest.raises(UnknownIdentifierError, match="no organisation"),
    ):
        world.service.replace_storage_client(PersonId(UUID(int=1)), NEW_CLIENT)


def test_a_computer_that_holds_no_key_of_the_coordinator_cannot_sign_her_act(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        coordinator = _founded(world)
        world.secrets.private_keys.clear()
        before = world.snapshot()

        with pytest.raises(SigningKeyMissingError):
            world.service.replace_storage_client(coordinator, NEW_CLIENT)

        assert world.snapshot() == before
