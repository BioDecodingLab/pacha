"""The rules of a coordinator's witness: the clock's two minutes, the earliest proof, five minutes.

The witness and its proof follow D-908, D-602 and D-603. The order of arrival of witnesses and
stamps is tested through the exchange, in ``tests/integration/synchronisation``.
"""

import datetime as dt
import uuid
from dataclasses import dataclass, replace

import pytest

from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.domain import RecordFile, StampAnswer
from pacha.synchronisation.exchange_store import CarriedWitness
from pacha.synchronisation.witnesses import (
    NotaryWatch,
    SignedWitness,
    earliest_proof,
    far_apart,
    valid_witnesses,
)
from tests.support.exchange_world import FixedCoordinators

_SECOND = dt.timedelta(seconds=1)
_TEN_FORTY: dt.datetime = dt.datetime(2030, 1, 7, 10, 40, tzinfo=dt.UTC)
_FILE = Fingerprint("a" * 64)
_GRETA = PersonId(uuid.UUID(int=1))
_IKER = PersonId(uuid.UUID(int=2))
_GRETA_KEY = ComputerKeyId("1" * 64)
_IKER_KEY = ComputerKeyId("2" * 64)
_HOLDERS = {_GRETA_KEY: _GRETA, _IKER_KEY: _IKER}


def _witness(
    at: dt.datetime,
    *,
    author: PersonId = _GRETA,
    key: ComputerKeyId = _GRETA_KEY,
    signed_by: ComputerKeyId = _GRETA_KEY,
) -> CarriedWitness:
    body = {"file": _FILE, "received_at": at.isoformat()}
    return CarriedWitness(author, key, body, signed_by, witnessed_by=_IKER_KEY, counts=True)


def test_witnesses_five_minutes_apart_are_not_shown_and_one_second_more_are() -> None:
    five = dt.timedelta(minutes=5)
    assert not far_apart([_TEN_FORTY, _TEN_FORTY + five])
    assert far_apart([_TEN_FORTY + five + _SECOND, _TEN_FORTY])


def test_a_witness_before_the_stamps_counts_and_one_after_them_changes_nothing() -> None:
    stamped = _TEN_FORTY + dt.timedelta(minutes=5, seconds=21)
    assert earliest_proof(stamped, [_TEN_FORTY + dt.timedelta(minutes=1)]) == _TEN_FORTY.replace(
        minute=41
    )
    assert earliest_proof(stamped, [stamped + _SECOND]) == stamped


def test_a_witness_counts_only_from_a_coordinator_who_holds_the_key_that_signed_its_file() -> None:
    coordinators = FixedCoordinators({_GRETA: _TEN_FORTY})
    carried = [
        _witness(_TEN_FORTY),
        _witness(_TEN_FORTY - _SECOND),  # Before Greta held the role.
        _witness(_TEN_FORTY, author=_IKER, key=_IKER_KEY, signed_by=_IKER_KEY),  # No coordinator.
        _witness(_TEN_FORTY, signed_by=_IKER_KEY),  # Another key signed its file.
        _witness(_TEN_FORTY, key=_IKER_KEY, signed_by=_IKER_KEY),  # Iker's key names Greta.
        replace(_witness(_TEN_FORTY), counts=False),  # Refused by the arrival check, or revoked.
        replace(_witness(_TEN_FORTY), witnessed_by=_GRETA_KEY),  # Her own key signed the file.
        replace(_witness(_TEN_FORTY), body={"file": _FILE}),  # No time.
    ]
    assert valid_witnesses(carried, _HOLDERS, coordinators) == {_FILE: [_TEN_FORTY]}


def test_a_witness_time_without_a_time_zone_is_no_proof() -> None:
    naive = _witness(_TEN_FORTY.replace(tzinfo=None))
    assert SignedWitness.read(naive) is None
    assert SignedWitness.read(_witness(_TEN_FORTY)) is not None


@dataclass
class _Notaries:
    answers: list[list[StampAnswer]]

    def stamp(self, file: RecordFile) -> list[StampAnswer]:
        del file  # The watch reads only the answers.
        return self.answers.pop(0)

    def stamp_fingerprint(
        self, fingerprint: Fingerprint, besides: frozenset[str] = frozenset()
    ) -> list[StampAnswer]:
        del fingerprint, besides  # The watch reads only the answers.
        return self.answers.pop(0)


@pytest.mark.parametrize(
    ("answered", "heard"),
    [([], None), ([0], False), ([0, 1], True), ([1, 0], True)],
)
def test_the_watch_tells_whether_a_notary_answered_since_its_last_reading(
    *, answered: list[int], heard: bool | None
) -> None:
    answer = StampAnswer("first notary", _TEN_FORTY, b"reply")
    watch = NotaryWatch(_Notaries([[answer] * count for count in answered]))
    for _ in answered:
        watch.stamp_fingerprint(_FILE)

    assert watch.heard() is heard
    assert watch.heard() is None
