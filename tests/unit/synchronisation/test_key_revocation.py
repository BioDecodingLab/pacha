"""A revoked key: the record that revokes it and the rows that every computer marks.

A key read from its row carries its fingerprint only, and its revocation names that fingerprint.
The rows keep a revocation from its first handling but mark its key only once it arrived, and
they mark exactly the arrived revocations' keys however often each is handled (D-361, D-603,
C52 of D-1079).
"""

import uuid
from pathlib import Path
from typing import Final

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.files import OwnFile, database_digest
from pacha.shared_kernel.identifiers import ComputerId, ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation import records
from pacha.synchronisation.domain import (
    ComputerKey,
    ComputerKeyRevocation,
    points_beyond_sign_up,
)
from pacha.synchronisation.records import RecordMaker
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.subscriber import HANDLERS, REBUILT, KeyRevocationHandler
from pacha.synchronisation.tables import open_own_file
from tests.support.clock import START, FakeClock

_IKER: Final = PersonId(uuid.UUID("2b7d4e1a-6c3f-4a8b-9d0e-5f1a2b3c4d5e"))
_GRETA: Final = PersonId(uuid.UUID("9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b"))
_LAPTOP: Final = ComputerId(uuid.UUID("4c3b2a19-0f8e-4d7c-b6a5-948372615f0e"))
_KEY: Final = ComputerKeyId("ab" * 32)


def _registration(
    person: PersonId, key: ComputerKeyId, computer: ComputerId | None = None
) -> records.ComputerKeyRegistrationBody:
    return records.ComputerKeyRegistrationBody(
        person=person,
        computer=ComputerId(uuid.uuid4()) if computer is None else computer,
        computer_key=key,
        public_key="cd" * 32,
    )


def _register(
    own: OwnFile, key: ComputerKeyId, person: PersonId = _IKER, computer: ComputerId | None = None
) -> None:
    with own.transaction() as connection:
        MembershipRows(connection).put_computer_key_registration(
            new_record_id(START), _registration(person, key, computer)
        )


def _revocation(key: ComputerKeyId) -> Record:
    return ComputerKeyRevocation(key).record_of(RecordMaker(FakeClock(), _KEY), _GRETA)


def _hand(own: OwnFile, record: Record, verdict: Verdict | None = Verdict.COUNTS) -> None:
    """Hand a revocation to its handler, as arrived with a verdict or, for None, as waiting."""
    arrival = None if verdict is None else ArrivalKey(START, record.identifier)
    with own.transaction():
        KeyRevocationHandler(own).handle(record.model_copy(update={"verdict": verdict}), arrival)


def _revoke(own: OwnFile, key: ComputerKeyId) -> None:
    _hand(own, _revocation(key))


def _revocation_rows(own: OwnFile) -> set[str]:
    rows = own.connection.execute('SELECT "id" FROM "computer_key_revocation"').fetchall()
    return {str(row[0]) for row in rows}


def _revoked(own: OwnFile) -> set[str]:
    rows = own.connection.execute(
        'SELECT "computer_key" FROM "computer_key" WHERE "revoked" = 1'
    ).fetchall()
    return {str(row[0]) for row in rows}


def test_a_key_read_from_its_row_keeps_its_fingerprint_and_lacks_both_parts() -> None:
    key = ComputerKey.stored(_IKER, _LAPTOP, _KEY, revoked=True)

    assert (key.person, key.computer, key.computer_key, key.revoked) == (
        _IKER,
        _LAPTOP,
        _KEY,
        True,
    )
    with pytest.raises(ValueError, match="no public part"):
        _ = key.public_key
    with pytest.raises(ValueError, match="no private part"):
        _ = key.private


def test_a_key_given_its_fingerprint_refuses_its_private_part_beside_it() -> None:
    private = Ed25519PrivateKey.generate()

    with pytest.raises(ValueError, match="neither of its two parts"):
        ComputerKey(_IKER, _LAPTOP, private, fingerprint=_KEY)


def test_a_key_given_its_fingerprint_refuses_its_public_part_beside_it() -> None:
    public = ComputerKey(_IKER, _LAPTOP, Ed25519PrivateKey.generate()).public_key

    with pytest.raises(ValueError, match="neither of its two parts"):
        ComputerKey(_IKER, _LAPTOP, None, public_key=public, fingerprint=_KEY)


def test_revoking_names_the_key_and_leaves_the_object_as_its_row_gave_it() -> None:
    key = ComputerKey.stored(_IKER, _LAPTOP, _KEY, revoked=False)

    revocation = key.revoke()

    assert revocation == ComputerKeyRevocation(_KEY)
    assert key.revoked is False


def test_the_revocation_record_names_its_author_the_key_and_the_trusted_time() -> None:
    clock = FakeClock()
    signer = ComputerKeyId("ef" * 32)

    record = ComputerKeyRevocation(_KEY).record_of(RecordMaker(clock, signer), _GRETA)

    assert record.type == records.COMPUTER_KEY_REVOCATION == "ComputerKeyRevocation"
    assert record.body == {"computer_key": _KEY}
    assert (record.author, record.key, record.time) == (_GRETA, signer, START)


def test_a_revocation_marks_only_its_own_key(tmp_path: Path) -> None:
    other = ComputerKeyId("12" * 32)
    with open_own_file(tmp_path) as own:
        _register(own, _KEY)
        _register(own, other)

        _revoke(own, _KEY)

        assert _revoked(own) == {_KEY}


def test_a_waiting_revocation_keeps_its_row_and_leaves_its_key_unrevoked(tmp_path: Path) -> None:
    record = _revocation(_KEY)
    with open_own_file(tmp_path) as own:
        _register(own, _KEY)

        _hand(own, record, None)

        assert _revocation_rows(own) == {str(record.identifier)}
        assert _revoked(own) == set()


def test_a_revocation_handled_twice_leaves_the_same_rows(tmp_path: Path) -> None:
    record = _revocation(_KEY)
    with open_own_file(tmp_path) as own:
        _register(own, _KEY)
        _hand(own, record)
        once = database_digest(own.connection)

        _hand(own, record)

        assert database_digest(own.connection) == once


def test_a_revocation_handled_waiting_then_arrived_leaves_the_rows_of_its_arrival(
    tmp_path: Path,
) -> None:
    record = _revocation(_KEY)
    for name in ("arrived", "both"):
        (tmp_path / name).mkdir()
    with open_own_file(tmp_path / "arrived") as arrived, open_own_file(tmp_path / "both") as both:
        for own in (arrived, both):
            _register(own, _KEY, computer=_LAPTOP)
        _hand(arrived, record)

        _hand(both, record, None)
        _hand(both, record)

        assert _key_tables(both) == _key_tables(arrived)
        assert _revoked(both) == {_KEY}


def _key_tables(own: OwnFile) -> tuple[list[tuple[object, ...]], set[str]]:
    keys = own.connection.execute(
        'SELECT "person", "computer", "computer_key", "revoked" FROM "computer_key"'
    ).fetchall()
    return [tuple(row) for row in keys], _revocation_rows(own)


def test_the_key_of_a_computer_reads_its_row_mark_for_its_own_person_only(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        _register(own, _KEY, computer=_LAPTOP)
        _revoke(own, _KEY)

        with own.transaction() as connection:
            ikers = MembershipRows(connection).key_of_computer(_IKER, _LAPTOP)
            gretas = MembershipRows(connection).key_of_computer(_GRETA, _LAPTOP)

        assert ikers is not None
        assert (ikers.computer_key, ikers.revoked) == (_KEY, True)
        assert gretas is None


def test_a_repeated_registration_keeps_the_revocation_that_came_between(tmp_path: Path) -> None:
    identifier = new_record_id(START)
    body = _registration(_IKER, _KEY)
    with open_own_file(tmp_path) as own:
        with own.transaction() as connection:
            MembershipRows(connection).put_computer_key_registration(identifier, body)
        _revoke(own, _KEY)

        with own.transaction() as connection:
            MembershipRows(connection).put_computer_key_registration(identifier, body)

        assert _revoked(own) == {_KEY}


def test_the_subscriber_takes_the_revocation_and_rebuilds_its_table() -> None:
    assert HANDLERS[records.COMPUTER_KEY_REVOCATION] is KeyRevocationHandler
    assert "computer_key_revocation" in REBUILT


def test_a_revocation_that_failed_the_arrival_check_keeps_and_marks_nothing(
    tmp_path: Path,
) -> None:
    with open_own_file(tmp_path) as own:
        _register(own, _KEY)

        _hand(own, _revocation(_KEY), Verdict.NOT_COUNTED)

        assert _revoked(own) == set()
        assert _revocation_rows(own) == set()


_KEYS: Final = st.lists(
    st.binary(min_size=32, max_size=32).map(lambda raw: ComputerKeyId(raw.hex())),
    min_size=1,
    max_size=6,
    unique=True,
)


@settings(max_examples=40, deadline=None)
@given(keys=_KEYS, data=st.data())
def test_the_rows_mark_exactly_the_revoked_keys_in_any_order_and_repeat(
    tmp_path_factory: pytest.TempPathFactory, keys: list[ComputerKeyId], data: st.DataObject
) -> None:
    revoked = data.draw(st.lists(st.sampled_from(keys), max_size=8), label="revocations")
    with open_own_file(tmp_path_factory.mktemp("rows")) as own:
        for key in keys:
            _register(own, key)
        for key in revoked:
            _revoke(own, key)

        assert _revoked(own) == set(revoked)


def test_her_revocation_of_her_own_key_leaves_her_deletable() -> None:
    record = ComputerKeyRevocation(_KEY).record_of(RecordMaker(FakeClock(), _KEY), _IKER)

    assert points_beyond_sign_up(record, _IKER, frozenset({_KEY})) is False


def test_her_revocation_of_another_persons_key_keeps_her() -> None:
    record = ComputerKeyRevocation(_KEY).record_of(RecordMaker(FakeClock(), _KEY), _GRETA)

    assert points_beyond_sign_up(record, _GRETA, frozenset({ComputerKeyId("12" * 32)})) is True
