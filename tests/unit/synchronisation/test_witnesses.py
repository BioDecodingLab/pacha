"""The rules of a coordinator's witness: the clock's two minutes, the earliest proof, five minutes.

The witness and its proof follow D-908, D-602 and D-603. The order of arrival of witnesses and
stamps is tested through the exchange, in ``tests/integration/synchronisation``.
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field, replace

import pytest

from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.services import MarkedTime, TimeMark
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.clock_rule import (
    ClockEpisodes,
    ClockOffNotice,
    MeasuredError,
    clock_is_off,
)
from pacha.synchronisation.domain import RecordFile, StampAnswer
from pacha.synchronisation.exchange_store import CarriedWitness
from pacha.synchronisation.ports import TimeSourceError
from pacha.synchronisation.witnesses import (
    CheckedClockError,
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


def test_a_clock_two_minutes_off_is_right_and_one_second_more_is_off() -> None:
    two = dt.timedelta(minutes=2)
    assert [clock_is_off(error) for error in (two, -two, two + _SECOND, -two - _SECOND)] == [
        False,
        False,
        True,
        True,
    ]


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
class _Kept:
    errors: list[dt.timedelta] = field(default_factory=list)

    def keep(self, error: dt.timedelta, measured_at: dt.datetime) -> None:
        del measured_at  # Only the error matters here.
        self.errors.append(error)

    def last(self) -> dt.timedelta | None:
        return self.errors[-1] if self.errors else None


@dataclass
class _Sources:
    """Stands for the trusted clock's check: it keeps each error in the episodes, or fails."""

    episodes: ClockEpisodes
    errors: list[dt.timedelta | None]
    at: dt.datetime = _TEN_FORTY

    def check(self) -> MarkedTime:
        error = self.errors.pop(0)
        if error is None:
            message = "no source of the time answered"
            raise TimeSourceError(message)
        self.at += dt.timedelta(hours=1)
        self.episodes.keep(error, self.at)
        return MarkedTime(self.at, TimeMark.CHECKED)


def _measured(errors: list[dt.timedelta | None]) -> list[MeasuredError | None]:
    episodes = ClockEpisodes(_Kept())
    check = CheckedClockError(_Sources(episodes, list(errors)), episodes)
    return [check.measure() for _ in errors]


def test_the_clock_check_gives_the_kept_error_and_nothing_when_no_source_answers() -> None:
    three = dt.timedelta(minutes=3)

    found = _measured([three, None, dt.timedelta(0)])

    assert found == [
        MeasuredError(three, _TEN_FORTY + dt.timedelta(hours=1)),
        None,
        MeasuredError(dt.timedelta(0), None),
    ]


def test_a_check_with_no_source_and_no_earlier_error_measures_nothing() -> None:
    assert _measured([None]) == [None]


def test_a_check_that_kept_no_error_measures_nothing() -> None:
    @dataclass
    class _Silent:
        def check(self) -> MarkedTime:
            return MarkedTime(_TEN_FORTY, TimeMark.UNCHECKED)

    assert CheckedClockError(_Silent(), ClockEpisodes(_Kept())).measure() is None


@dataclass
class _Told:
    occasions: list[str] = field(default_factory=list)

    def tell(self, person: PersonId, kind: NoticeKind, text: str | None, occasion: str) -> None:
        del person, text  # The occasion decides whether the shell lists a new notice.
        assert kind is NoticeKind.CLOCK_OFF
        if occasion not in self.occasions:
            self.occasions.append(occasion)


def test_one_clock_off_notice_covers_one_episode_and_a_right_check_ends_it() -> None:
    off, right = dt.timedelta(minutes=3), dt.timedelta(seconds=30)
    told = _Told()
    notice = ClockOffNotice(told)

    for measured in _measured([off, off, off, right, off]):
        assert measured is not None
        notice.tell(_GRETA, measured)

    assert told.occasions == [
        f"clock off from {(_TEN_FORTY + dt.timedelta(hours=1)).isoformat()}",
        f"clock off from {(_TEN_FORTY + dt.timedelta(hours=5)).isoformat()}",
    ]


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
