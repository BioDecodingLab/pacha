"""A coordinator's computer witnesses the files that go up while no notary answers (UC-10 E11).

Each test runs computers of one founded organisation over the fake store and notaries. The
founder, Greta, is the coordinator; Iker is an annotator. The witness record, the earliest valid
proof and the notices are those of D-908 and D-602.
"""

# pylint: disable=too-many-lines  # Every test founds the same organisation through the helpers here.

import contextlib
import datetime as dt
import hashlib
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import (
    NoticeKind,
    Role,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.bundles import bundle_path, pack, week_of_path
from pacha.synchronisation.domain import BundleHash
from pacha.synchronisation.exchange_store import UNJUDGED, Dating, FileState
from pacha.synchronisation.file_parts import with_stamps
from pacha.synchronisation.media_upload import FileDigests
from pacha.synchronisation.ports import HashKind
from pacha.synchronisation.records import (
    BUNDLE,
    FILE_STAMPS,
    WITNESS_RECORD,
    BundleBody,
    BundledFile,
    RecordMaker,
)
from pacha.synchronisation.records import COMPUTER_KEY_REVOCATION as REVOCATION
from pacha.synchronisation.room_ports import StoreNotices
from pacha.synchronisation.stamps import encode_stamp
from tests.support.clock_episodes import SetClockError
from tests.support.exchange_world import (
    SHARED,
    Computer,
    FixedCoordinators,
    HalfWritingStore,
    World,
    world_in,
)
from tests.support.membership import found, grant, person_of, put, revoke, sign_up


@dataclass
class _Told(StoreNotices):
    """Remembers each notice once per occasion, as the shell lists it."""

    notices: dict[tuple[NoticeKind, str], str | None] = field(default_factory=dict)

    def tell(self, person: PersonId, kind: NoticeKind, text: str | None, occasion: str) -> None:
        del person  # Each test's notices go to one coordinator.
        self.notices.setdefault((kind, occasion), text)

    def lists(self, person: PersonId, kind: NoticeKind, occasion: str) -> bool:
        del person  # Each test's notices go to one coordinator.
        return (kind, occasion) in self.notices

    def of(self, kind: NoticeKind) -> list[str | None]:
        return [text for (told, _), text in self.notices.items() if told is kind]

    def end(self, person: PersonId, kind: NoticeKind, *, spared: str) -> None:
        del person, kind, spared  # The witnessing ends no notice.


@dataclass
class _Organisation:  # pylint: disable=too-many-instance-attributes  # One field per part that a test reaches.
    world: World
    greta: Computer
    iker: Computer
    olga: Computer
    clock_error: SetClockError
    told: _Told
    coordinators: FixedCoordinators
    named: dict[ComputerKeyId, PersonId]


@contextlib.contextmanager
def _organisation(root: Path, *, judged: bool = False) -> Iterator[_Organisation]:
    """Found Greta's organisation; ``judged`` runs the real arrival check of acts (D-370)."""
    with world_in(root) as world:
        if judged:
            world.acts = MembershipCheck()
        start = world.clock.now()
        # Nadia holds the role too, and her witness counts once Greta countersigns her key.
        coordinators = FixedCoordinators({person_of("greta"): start, person_of("nadia"): start})
        clock_error = SetClockError(clock=world.clock)
        told = _Told()
        named: dict[ComputerKeyId, PersonId] = {}
        greta = world.computer(
            "greta",
            author=person_of("greta"),
            coordinators=coordinators,
            clock_error=clock_error,
            notices=told,
            named_holders=named,
        )
        iker, olga = (
            world.computer(
                name, author=person_of(name), coordinators=coordinators, named_holders=named
            )
            for name in ("iker", "olga")
        )
        found(greta)
        sign_up(iker)
        grant(greta, iker.author, Role.ANNOTATOR, start)
        for computer in (greta, iker, olga):
            _synchronise(computer)
        yield _Organisation(world, greta, iker, olga, clock_error, told, coordinators, named)


@pytest.fixture
def org(tmp_path: Path) -> Iterator[_Organisation]:
    with _organisation(tmp_path) as made:
        yield made


@pytest.fixture
def judged(tmp_path: Path) -> Iterator[_Organisation]:
    with _organisation(tmp_path, judged=True) as made:
        yield made


def _nadia(org: _Organisation) -> Computer:
    """Add Nadia, a second coordinator whose key the chain of trust names, so her witness counts."""
    nadia = org.world.computer(
        "nadia",
        author=person_of("nadia"),
        coordinators=org.coordinators,
        clock_error=SetClockError(clock=org.world.clock),
        named_holders=org.named,
    )
    org.named[nadia.key] = nadia.author
    org.world.advance(1)
    _synchronise(nadia)
    return nadia


def _synchronise(computer: Computer) -> None:
    """Run an exchange as the computer's own person, who signs its witnesses."""
    computer.service.synchronise(
        computer.author, SynchronisationTrigger.REQUEST, SynchronisationScope.RECORDS_ONLY
    )


def _send_pending(org: _Organisation) -> str:
    """Iker sends one answer while no notary answers; give the fingerprint of his file."""
    org.world.silence_notaries()
    org.iker.append()
    org.world.advance(5)
    _synchronise(org.iker)
    (pending,) = [
        file
        for file in org.iker.store.files_in(FileState.WAITING_FOR_STAMPS)
        if file.key == org.iker.key
    ]
    assert pending.fingerprint is not None
    return pending.fingerprint


def _arrival(computer: Computer, fingerprint: str) -> dt.datetime | None:
    accepted = computer.store.accepted_with(Fingerprint(fingerprint))
    return None if accepted is None else accepted.arrived_at


def _answers_at(computer: Computer) -> list[dt.datetime]:
    return [item.key.stamp for item in computer.arrived() if item.record.type == "Answer"]


def test_a_file_witnessed_while_no_notary_answers_counts_from_the_witness_on_every_computer(
    org: _Organisation,
) -> None:
    fingerprint = _send_pending(org)
    org.world.advance(2)
    received_at = org.world.clock.now()

    _synchronise(org.greta)
    org.world.advance(2)
    _synchronise(org.greta)
    _synchronise(org.olga)

    witnesses = [a.record for a in org.olga.arrived() if a.record.type == WITNESS_RECORD]
    assert witnesses == []  # Greta's own file still waits for its stamps.
    assert _arrival(org.olga, fingerprint) == received_at
    assert _answers_at(org.olga) == [received_at]


def test_stamps_that_come_after_the_witness_only_confirm_its_time(org: _Organisation) -> None:
    fingerprint = _send_pending(org)
    org.world.advance(2)
    received_at = org.world.clock.now()
    _synchronise(org.greta)
    org.world.advance(2)
    _synchronise(org.greta)
    _synchronise(org.olga)
    handed = len(org.olga.collector.handled)
    org.world.silence_notaries(silent=False)

    for _ in range(3):
        for computer in (org.iker, org.greta, org.olga):
            org.world.advance(5)
            _synchronise(computer)

    everyone = (org.iker, org.greta, org.olga)
    counted = [c.store.accepted_with(Fingerprint(fingerprint)) for c in everyone]
    assert [file.arrived_at for file in counted if file] == [received_at] * 3
    # The stamps end the stamp pending mark, so no coordinator hears of the file (D-599). They
    # move no record, so Olga's modules receive the answer only once (C52 of D-1079).
    assert [file.provisional for file in counted if file] == [None] * 3
    assert org.olga.collector.handled[handed:] == []


def test_a_witness_that_arrives_after_the_stamps_moves_the_file_to_its_earlier_time(
    org: _Organisation,
) -> None:
    fingerprint = _send_pending(org)
    org.world.advance(2)
    received_at = org.world.clock.now()
    _synchronise(org.greta)  # Greta witnesses, and her witness waits in her outbox.
    org.world.silence_notaries(silent=False)
    org.world.advance(5)
    _synchronise(org.iker)  # Iker obtains the stamps and queues them.
    org.world.advance(5)
    _synchronise(org.iker)  # His next file carries them.
    org.world.advance(5)
    _synchronise(org.olga)
    stamped = _arrival(org.olga, fingerprint)

    org.world.advance(5)
    _synchronise(org.greta)  # Greta's witness goes up, now stamped.
    org.world.advance(5)
    _synchronise(org.olga)

    assert stamped is not None
    assert received_at < stamped
    assert _arrival(org.olga, fingerprint) == received_at
    assert _answers_at(org.olga) == [received_at]


def test_a_coordinator_whose_clock_is_more_than_two_minutes_off_witnesses_nothing(
    org: _Organisation,
) -> None:
    fingerprint = _send_pending(org)
    org.clock_error.error = dt.timedelta(minutes=2, seconds=1)
    org.world.advance(2)

    _synchronise(org.greta)

    assert [r for r in org.greta.outbox.records_for(SHARED) if r.type == WITNESS_RECORD] == []
    assert org.told.of(NoticeKind.CLOCK_OFF) == ["121"]
    assert _arrival(org.greta, fingerprint) is None


def test_a_coordinator_whose_clock_is_two_minutes_off_still_witnesses(org: _Organisation) -> None:
    _send_pending(org)
    org.clock_error.error = -dt.timedelta(minutes=2)
    org.world.advance(2)

    _synchronise(org.greta)

    assert [r for r in org.greta.outbox.records_for(SHARED) if r.type == WITNESS_RECORD] != []
    assert org.told.of(NoticeKind.CLOCK_OFF) == []


def test_a_computer_without_a_time_from_the_cloud_witnesses_nothing(org: _Organisation) -> None:
    _send_pending(org)
    org.clock_error.error = None
    org.world.advance(2)

    _synchronise(org.greta)

    assert [r for r in org.greta.outbox.records_for(SHARED) if r.type == WITNESS_RECORD] == []


def test_a_coordinator_witnesses_each_file_once_and_not_when_the_notaries_answer(
    org: _Organisation,
) -> None:
    _send_pending(org)
    org.world.advance(2)
    _synchronise(org.greta)
    org.world.advance(2)
    _synchronise(org.greta)
    org.world.advance(2)
    _synchronise(org.greta)
    witnessed = [r for r in org.greta.waiting() if r.type == WITNESS_RECORD]

    org.world.silence_notaries(silent=False)
    org.iker.append()
    org.world.silence_notaries()
    org.world.advance(2)
    _synchronise(org.iker)  # This file goes up stamp pending too.
    org.world.silence_notaries(silent=False)
    org.world.advance(2)
    _synchronise(org.greta)  # The notaries answer Greta, so the author will carry the stamps.

    assert len(witnessed) == 1
    assert len([r for r in org.greta.waiting() if r.type == WITNESS_RECORD]) == 1


def test_a_coordinator_hears_of_each_file_that_waits_a_day_without_a_proof(
    org: _Organisation,
) -> None:
    org.clock_error.error = dt.timedelta(minutes=3)  # Greta's clock is off, so no witness.
    _send_pending(org)
    org.world.advance(2)
    _synchronise(org.greta)
    early = org.told.of(NoticeKind.STAMP_PENDING)

    org.world.advance(24 * 60)
    _synchronise(org.greta)
    _synchronise(org.greta)

    assert early == []
    assert len(org.told.of(NoticeKind.STAMP_PENDING)) == 1


def test_a_file_with_one_stamp_asks_the_next_notary_and_counts_from_the_later_stamp(
    org: _Organisation,
) -> None:
    first, second = org.world.notaries
    second.silent = True
    org.iker.append()
    org.world.advance(5)
    _synchronise(org.iker)
    (pending,) = [
        file
        for file in org.iker.store.files_in(FileState.ACCEPTED)
        if file.key == org.iker.key and file.provisional is Dating.ONE_STAMP
    ]
    assert pending.fingerprint is not None
    _synchronise(org.olga)
    provisional = _arrival(org.olga, pending.fingerprint)
    second.silent = False
    second_stamp = org.world.advance(5)

    _synchronise(org.iker)  # The second notary stamps, and the stamps wait in the outbox.
    org.world.advance(5)
    _synchronise(org.iker)  # Iker's next file carries both stamps.
    org.world.advance(5)
    _synchronise(org.olga)

    assert first.asked.count(pending.fingerprint) == 1
    assert provisional == pending.arrived_at
    assert _arrival(org.olga, pending.fingerprint) == second_stamp


def test_a_computer_whose_person_is_no_coordinator_witnesses_nothing(org: _Organisation) -> None:
    _send_pending(org)
    org.world.advance(2)
    olga = org.world.computer(
        "olga-laptop",
        author=person_of("olga"),
        coordinators=FixedCoordinators({}),
        clock_error=SetClockError(),
    )

    _synchronise(olga)

    assert [r for r in olga.outbox.records_for(SHARED) if r.type == WITNESS_RECORD] == []


def test_a_coordinator_whose_own_witness_does_not_count_yet_witnesses_each_file_once(
    org: _Organisation,
) -> None:
    _send_pending(org)
    # Nadia holds the role, but no countersignature names her key yet (D-954).
    nadia = org.world.computer(
        "nadia",
        author=person_of("nadia"),
        coordinators=FixedCoordinators({person_of("nadia"): org.world.clock.now()}),
        clock_error=SetClockError(),
    )
    org.world.advance(2)
    _synchronise(nadia)
    first = _witnesses_in(nadia)
    org.world.advance(2)
    _synchronise(nadia)  # Her witness goes up, and Iker's file still waits on her computer.

    assert len(first) == 1
    assert _witnesses_in(nadia) == []


def _witnesses_in(computer: Computer) -> list[object]:
    return [r.body for r in computer.outbox.records_for(SHARED) if r.type == WITNESS_RECORD]


def _counted_answers(computer: Computer) -> list[Verdict | None]:
    return [a.record.verdict for a in computer.arrived() if a.record.type == "Answer"]


def test_stamps_dated_before_a_witness_that_arrived_first_move_the_file_to_them(
    org: _Organisation,
) -> None:
    fingerprint = _send_pending(org)
    org.world.silence_notaries(silent=False)
    stamped_at = org.world.advance(1)
    _synchronise(org.iker)  # Iker obtains the stamps, which wait in his outbox.
    org.world.silence_notaries()
    org.world.advance(3)
    _synchronise(org.greta)  # Greta first sees the file now and witnesses it.
    org.world.advance(1)
    _synchronise(org.greta)
    org.world.advance(1)
    _synchronise(org.olga)
    witnessed = _arrival(org.olga, fingerprint)

    org.world.silence_notaries(silent=False)
    for computer in (org.iker, org.olga, org.greta, org.iker, org.olga, org.greta):
        org.world.advance(1)
        _synchronise(computer)

    assert witnessed is not None
    assert stamped_at < witnessed
    assert [_arrival(c, fingerprint) for c in (org.iker, org.greta, org.olga)] == [stamped_at] * 3


@pytest.mark.parametrize("witness_stamped", [False, True])
def test_a_witness_signed_by_a_revoked_key_dates_no_file(
    judged: _Organisation, *, witness_stamped: bool
) -> None:
    org = judged
    revoke(org.greta, org.greta.key)  # Greta's laptop is stolen, and her key is revoked.
    org.world.advance(1)
    _synchronise(org.greta)
    fingerprint = _send_pending(org)
    org.world.advance(2)
    _synchronise(org.greta)  # The thief's computer witnesses Iker's file.
    witnessed = _witnesses_in(org.greta)
    org.world.silence_notaries(silent=not witness_stamped)
    org.world.advance(2)
    _synchronise(org.greta)
    org.world.advance(2)
    _synchronise(org.olga)

    assert len(witnessed) == 1
    assert _arrival(org.olga, fingerprint) is None


@pytest.mark.parametrize("revoked_first", [False, True])
def test_a_witness_before_the_revocation_counts_the_records_and_one_after_refuses_them(
    judged: _Organisation, *, revoked_first: bool
) -> None:
    org = judged
    # Iker revokes his laptop's key himself, which a revocation of his own key allows.
    if revoked_first:
        revoke(org.iker, org.iker.key)
        org.world.advance(1)
        _synchronise(org.iker)
    fingerprint = _send_pending(org)
    witnessed_at = org.world.advance(2)
    _synchronise(org.greta)  # Greta witnesses Iker's file.
    org.world.silence_notaries(silent=False)
    if not revoked_first:
        revoke(org.iker, org.iker.key)
        org.world.advance(1)
        _synchronise(org.iker)
    org.world.advance(2)
    _synchronise(org.greta)  # Her witness goes up, stamped after the revocation.
    org.world.advance(2)
    _synchronise(org.olga)

    expected = Verdict.NOT_COUNTED if revoked_first else Verdict.COUNTS
    assert _arrival(org.olga, fingerprint) == witnessed_at
    assert _counted_answers(org.olga) == [expected]


def test_a_coordinator_hears_of_a_witnessed_file_still_without_its_stamps_after_a_day(
    org: _Organisation,
) -> None:
    fingerprint = _send_pending(org)
    org.world.advance(2)
    _synchronise(org.greta)
    org.world.advance(2)
    _synchronise(org.greta)  # Her own computer counts Iker's file from her witness.
    counted = org.greta.store.accepted_with(Fingerprint(fingerprint))

    org.world.advance(24 * 60)
    _synchronise(org.greta)

    assert counted is not None
    assert counted.provisional is Dating.WITNESSED
    named = [str(text) for text in org.told.of(NoticeKind.STAMP_PENDING)]
    assert any(counted.path in text for text in named)


def test_a_file_first_seen_while_the_clock_is_off_is_witnessed_later_with_that_time(
    org: _Organisation,
) -> None:
    _send_pending(org)
    org.clock_error.error = dt.timedelta(minutes=3)
    first_seen = org.world.advance(2)
    _synchronise(org.greta)
    org.world.advance(2)
    _synchronise(org.greta)  # The clock stays off: the same episode tells nothing new.
    org.clock_error.error = dt.timedelta(0)
    org.world.advance(2)

    _synchronise(org.greta)

    (body,) = _witnesses_in(org.greta)
    assert isinstance(body, dict)
    assert dt.datetime.fromisoformat(str(body["received_at"])) == first_seen
    assert org.told.of(NoticeKind.CLOCK_OFF) == ["180"]


def test_witnesses_more_than_five_minutes_apart_are_shown_to_the_coordinator(
    org: _Organisation,
) -> None:
    nadia = _nadia(org)
    fingerprint = _send_pending(org)
    first = org.world.advance(2)
    _synchronise(org.greta)
    org.world.advance(6)
    _synchronise(nadia)
    for computer in (org.greta, nadia, org.greta, org.olga):
        org.world.advance(1)
        _synchronise(computer)

    (text,) = org.told.of(NoticeKind.WITNESSES_APART)
    assert text is not None
    assert fingerprint in text
    assert _arrival(org.olga, fingerprint) == first


def test_a_computer_whose_person_is_no_coordinator_lists_no_notice_of_a_pending_file(
    org: _Organisation,
) -> None:
    _send_pending(org)
    told = _Told()
    olga = org.world.computer(
        "olga-laptop",
        author=person_of("olga"),
        coordinators=FixedCoordinators({}),
        clock_error=SetClockError(),
        notices=told,
    )
    _synchronise(olga)
    org.world.advance(24 * 60)

    _synchronise(olga)

    assert not told.notices


def test_a_coordinators_own_pending_file_gets_its_stamps_while_another_file_waits(
    org: _Organisation,
) -> None:
    _send_pending(org)
    org.clock_error.error = dt.timedelta(minutes=3)  # Iker's file stays without a witness.
    org.greta.append()
    org.world.advance(2)
    _synchronise(org.greta)  # Greta's own file goes up stamp pending.
    org.world.silence_notaries(silent=False)

    org.world.advance(2)
    _synchronise(org.greta)

    stamps = [r for r in org.greta.outbox.records_for(SHARED) if r.type == FILE_STAMPS]
    assert len(stamps) == 1


def test_a_coordinator_witnesses_nothing_in_an_exchange_whose_sent_file_got_its_stamps(
    org: _Organisation,
) -> None:
    _send_pending(org)
    org.world.silence_notaries(silent=False)
    org.greta.append()
    org.world.advance(2)

    _synchronise(org.greta)

    assert _witnesses_in(org.greta) == []


def test_an_exchange_that_only_receives_witnesses_no_file_twice(org: _Organisation) -> None:
    _send_pending(org)
    org.world.advance(2)
    _synchronise(org.greta)
    org.world.advance(0.5)

    org.greta.service.synchronise(
        org.greta.author, SynchronisationTrigger.CLOCK, SynchronisationScope.RECORDS_ONLY
    )

    assert len(_witnesses_in(org.greta)) == 1


# The pull-request run tries 6 of the 36 orders, since each order runs five computers; the nightly
# profile sets its own count, so the nightly run explores every order (D-1119).
_ORDERS: Final = (
    settings(max_examples=6) if settings.get_current_profile_name() == "pr" else settings()
)


@_ORDERS
@given(
    seen=st.permutations(["greta", "nadia", "iker"]),
    sent=st.permutations(["greta", "nadia", "iker"]),
)
def test_every_order_of_witnesses_and_stamps_gives_every_computer_the_same_arrival(
    seen: list[str], sent: list[str]
) -> None:
    """Two coordinators witness and Iker obtains the stamps in one order; they upload in another."""
    with tempfile.TemporaryDirectory() as folder, _organisation(Path(folder)) as org:
        nadia = _nadia(org)
        computers = {"greta": org.greta, "nadia": nadia, "iker": org.iker}
        fingerprint = _send_pending(org)
        proofs: list[dt.datetime] = []
        for name in seen:
            # Iker obtains the stamps while the notaries answer; a coordinator witnesses while
            # they are silent, and each proof takes the time of its exchange.
            org.world.silence_notaries(silent=name != "iker")
            proofs.append(org.world.advance(2))
            _synchronise(computers[name])
        org.world.silence_notaries(silent=False)
        for name in sent:
            org.world.advance(2)
            _synchronise(computers[name])
            _synchronise(org.olga)
        everyone = [*computers.values(), org.olga]
        for computer in everyone * 2:
            org.world.advance(1)
            _synchronise(computer)

        assert [_arrival(c, fingerprint) for c in everyone] == [min(proofs)] * 4


def test_a_file_dated_by_a_witness_waits_again_once_the_witness_key_is_revoked(
    judged: _Organisation,
) -> None:
    org = judged
    fingerprint = _send_pending(org)
    org.world.advance(2)
    _synchronise(org.greta)
    org.world.advance(2)
    _synchronise(org.greta)  # Her witness goes up in a file that waits for its stamps.
    org.world.advance(2)
    _synchronise(org.olga)
    witnessed = _arrival(org.olga, fingerprint)
    revoke(org.greta, org.greta.key)
    org.world.silence_notaries(silent=False)
    org.world.advance(2)
    _synchronise(org.greta)  # The revocation goes up stamped.

    org.world.advance(2)
    _synchronise(org.olga)

    assert witnessed is not None
    assert _arrival(org.olga, fingerprint) is None
    assert _counted_answers(org.olga) == []


def test_a_stamped_file_dated_by_a_witness_falls_back_to_its_stamps_once_the_witness_fails(
    judged: _Organisation,
) -> None:
    org = judged
    fingerprint = _send_pending(org)
    witnessed_at = org.world.advance(2)
    _synchronise(org.greta)
    org.world.advance(2)
    _synchronise(org.greta)  # Her witness goes up in a file that waits for its stamps.
    org.world.silence_notaries(silent=False)
    stamped_at = org.world.advance(2)
    _synchronise(org.iker)
    org.world.advance(2)
    _synchronise(org.iker)  # His next file carries the stamps.
    org.world.advance(2)
    _synchronise(org.olga)
    before = _arrival(org.olga, fingerprint)
    revoke(org.greta, org.greta.key)
    org.world.advance(2)
    _synchronise(org.greta)

    org.world.advance(2)
    _synchronise(org.olga)

    assert before == witnessed_at
    assert _arrival(org.olga, fingerprint) == stamped_at


def _sent_by(computer: Computer) -> str:
    """Run the computer's exchange and give the path of the one file that it sent."""
    before = set(computer.store.known_paths())
    _synchronise(computer)
    (sent,) = [
        file.path
        for file in computer.store.files_in(FileState.WAITING_FOR_STAMPS)
        + computer.store.files_in(FileState.ACCEPTED)
        if file.key == computer.key and file.path not in before
    ]
    return sent


@pytest.mark.parametrize(
    ("carrier_stamped", "file_stamped"), [(False, False), (True, False), (False, True)]
)
def test_a_file_dated_by_a_witness_falls_back_once_the_witness_file_fails_its_series(
    org: _Organisation, *, carrier_stamped: bool, file_stamped: bool
) -> None:
    nadia = _nadia(org)
    org.world.silence_notaries()
    nadia.append()
    org.world.advance(1)
    lost = _sent_by(nadia)
    del org.world.store.files[lost]  # The store loses Nadia's file 1 before anyone reads it.
    fingerprint = _send_pending(org)
    witnessed_at = org.world.advance(2)
    _synchronise(nadia)  # Nadia witnesses Iker's file.
    org.world.silence_notaries(silent=not carrier_stamped)
    org.world.advance(2)
    carrier = _sent_by(nadia)  # Her file 2 carries the witness.
    # The store holds file 2 at a second path too, so each copy that waits must fail its series.
    second = carrier.replace("/records/", "/records/copy/", 1)
    org.world.store.files[second] = org.world.store.files[carrier]
    org.world.silence_notaries()
    org.world.advance(2)
    _synchronise(org.olga)
    witnessed = _arrival(org.olga, fingerprint)
    stamped_at = None
    if file_stamped:
        # Iker's stamps come after the witness, so the file counts from the witness.
        org.world.silence_notaries(silent=False)
        stamped_at = org.world.advance(2)
        _synchronise(org.iker)
        org.world.advance(2)
        _synchronise(org.iker)
        org.world.silence_notaries()
        org.world.advance(2)
        _synchronise(org.olga)
    # A copy of Nadia's computer sends another file 1 of her key, while the store hides file 2
    # from it, since a computer refuses to send beside files of its key that it never sent.
    kept = {path: org.world.store.files.pop(path) for path in (carrier, second)}
    copy = org.world.computer("nadia-copy", signer=nadia.signer, register=False)
    copy.append()
    org.world.advance(2)
    _synchronise(copy)
    org.world.store.files.update(kept)
    late = org.world.computer("late", coordinators=org.coordinators, named_holders=org.named)

    org.world.advance(2)
    _synchronise(org.olga)
    _synchronise(late)

    # File 2 names the lost file 1, so both its copies fail their series once the other file 1
    # arrives, and its witness dates nothing, as on a computer that never counted it (D-581,
    # D-694).
    assert witnessed == witnessed_at
    assert [_arrival(c, fingerprint) for c in (org.olga, late)] == [stamped_at] * 2


def _plant_bundle(planter: Computer, store: HalfWritingStore, path: str) -> None:
    """Pack the store's file at ``path`` into a bundle of its week, and record it as the planter.

    The planter holds no coordinator role, so the real arrival check refuses the Bundle record
    (D-190). The record goes up with the planter's next file.
    """
    placed = week_of_path(path)
    assert placed is not None
    folder, week = placed
    name = path.removeprefix(f"{folder}/")
    content = pack({name: store.files[path]})
    where = bundle_path(folder, week, planter.key)
    store.files[where] = content
    digests = FileDigests.of(content)
    body = BundleBody(
        week=week.monday,
        folder=folder,
        path=where,
        hash=BundleHash.of(content).digest,
        quick_xor=digests.hex_of(HashKind.QUICK_XOR),
        sha1=digests.hex_of(HashKind.SHA1),
        md5=digests.hex_of(HashKind.MD5),
        size=len(content),
        files=(BundledFile(path=name, fingerprint=hashlib.sha256(store.files[path]).hexdigest()),),
    )
    maker = RecordMaker(planter.clock, planter.key)
    planter.outbox.append(maker.make(BUNDLE, body, author=planter.author))


def _altered(content: bytes, fingerprint: str) -> bytes:
    """Make the witness in a carrier's bytes name another file, at the same length.

    The altered copy fails its check (UC-10 E13), and a bundle still delivers it in place of the
    store's copy, whose length it keeps.
    """
    other = ("1" if fingerprint[0] == "0" else "0") + fingerprint[1:]
    return content.replace(fingerprint.encode(), other.encode())


@pytest.mark.parametrize(
    ("bundle_altered", "store_altered"), [(False, False), (False, True), (True, False)]
)
def test_a_witness_that_a_refused_bundle_delivered_dates_the_file_as_the_store_holds_it(
    judged: _Organisation, *, bundle_altered: bool, store_altered: bool
) -> None:
    org = judged
    fingerprint = _send_pending(org)
    witnessed_at = org.world.advance(2)
    _synchronise(org.greta)  # Greta witnesses Iker's file.
    org.world.silence_notaries(silent=False)
    org.world.advance(2)
    carrier = _sent_by(org.greta)  # Her file carries the witness and its stamps.
    original = org.world.store.files[carrier]
    altered = _altered(original, fingerprint)
    if bundle_altered:
        # The bundle packs the store's copy, so the store holds the altered copy only to pack it.
        org.world.store.files[carrier] = altered
    _plant_bundle(org.olga, org.world.store, carrier)
    org.world.store.files[carrier] = original
    org.world.advance(7 * 24 * 60)
    _synchronise(org.olga)  # Olga's Bundle record goes up in the next week.
    if store_altered:
        org.world.store.files[carrier] = altered
    bundled, one_by_one = (
        org.world.computer(
            name, coordinators=org.coordinators, named_holders=org.named, bundles=bundles
        )
        for name, bundles in (("teo", True), ("hugo", False))
    )

    _synchronise(bundled)
    _synchronise(one_by_one)

    # The bundle delivers Greta's file before the turn refuses Olga's Bundle record. The turn then
    # takes the store's copy in its place, and the witness dates Iker's file only where the store
    # holds the witness (D-908, D-694). The acts after a file that moved are judged in the same
    # turn (D-370).
    expected = None if store_altered else witnessed_at
    assert [_arrival(c, fingerprint) for c in (bundled, one_by_one)] == [expected] * 2
    # A file without an arrival waits for its stamps, so Iker's stamps later date it on every
    # computer (D-908).
    waits = [bool(c.store.waiting_with(Fingerprint(fingerprint))) for c in (bundled, one_by_one)]
    assert waits == [expected is None] * 2
    if not store_altered:
        # Both computers end with the store's original file, so each logs every record that
        # arrived on it once, whether the first proof or the second dated Iker's file. With the
        # store's copy altered, the computer with bundles also counts the records that left with
        # the withdrawn delivery.
        received = [
            c.own.connection.execute("SELECT received_records FROM exchange_log").fetchall()
            for c in (bundled, one_by_one)
        ]
        assert received == [[(len(c.arrived()),)] for c in (bundled, one_by_one)]
    unjudged = bundled.own.connection.execute(
        "SELECT count(*) FROM record WHERE reason = ?", (UNJUDGED,)
    ).fetchone()
    assert unjudged == (0,)


def test_a_coordinator_hears_of_a_file_with_one_stamp_still_without_the_second_after_a_day(
    org: _Organisation,
) -> None:
    _, second = org.world.notaries
    second.silent = True
    org.iker.append()
    org.world.advance(5)
    _synchronise(org.iker)
    org.world.advance(2)
    _synchronise(org.greta)  # Greta's computer counts Iker's file from its one stamp.
    early = org.told.of(NoticeKind.STAMP_PENDING)

    org.world.advance(24 * 60)
    _synchronise(org.greta)

    (lone,) = [f for f in org.greta.store.files_in(FileState.ACCEPTED) if f.provisional]
    (text,) = org.told.of(NoticeKind.STAMP_PENDING)
    assert early == []
    assert lone.provisional is Dating.ONE_STAMP
    assert lone.path in str(text)


def test_an_exchange_that_asks_no_notary_asks_once_and_witnesses_nothing_when_one_answers(
    org: _Organisation,
) -> None:
    fingerprint = Fingerprint(_send_pending(org))
    first, _ = org.world.notaries
    asked = first.asked.count(fingerprint)
    org.world.silence_notaries(silent=False)
    org.world.advance(2)

    _synchronise(org.greta)  # Greta sends nothing and has no pending file of her own.

    assert first.asked.count(fingerprint) == asked + 1
    assert _witnesses_in(org.greta) == []
    assert _arrival(org.greta, fingerprint) is None


def test_an_earlier_witness_that_arrives_second_dates_the_file_before_its_stamps(
    org: _Organisation,
) -> None:
    nadia = _nadia(org)
    fingerprint = _send_pending(org)
    first = org.world.advance(2)
    _synchronise(org.greta)  # Greta witnesses first, and her witness waits in her outbox.
    org.world.advance(2)
    _synchronise(nadia)
    org.world.advance(2)
    _synchronise(nadia)  # Nadia's later witness goes up first.
    org.world.advance(1)
    _synchronise(org.olga)
    later = _arrival(org.olga, fingerprint)

    org.world.advance(1)
    _synchronise(org.greta)
    org.world.advance(1)
    _synchronise(org.olga)

    # The notaries stay silent, so the earliest witness dates the file whatever order the
    # witnesses arrive in (D-908, D-694).
    assert later is not None
    assert first < later
    assert _arrival(org.olga, fingerprint) == first


@pytest.mark.parametrize("carrier_stamped", [False, True])
def test_a_witness_of_a_file_signed_by_its_own_key_dates_nothing(
    org: _Organisation, *, carrier_stamped: bool
) -> None:
    org.world.silence_notaries()
    org.greta.append()
    sent_at = org.world.advance(2)
    _synchronise(org.greta)  # Greta's laptop is stolen, and the thief's file goes up pending.
    (own,) = org.greta.store.files_in(FileState.WAITING_FOR_STAMPS)
    assert own.fingerprint is not None
    put(org.greta, WITNESS_RECORD, {"file": own.fingerprint, "received_at": sent_at.isoformat()})
    org.world.silence_notaries(silent=not carrier_stamped)
    org.world.advance(2)
    _synchronise(org.greta)  # The next file of her key carries a witness of the first.
    org.world.advance(2)

    _synchronise(org.olga)

    # Only the rule that a key never dates its own file refuses this witness (D-603, RF-1).
    assert _arrival(org.olga, own.fingerprint) is None


@pytest.mark.parametrize("dating", [Dating.ONE_STAMP, Dating.WITNESSED])
def test_stamps_that_another_key_carries_leave_a_provisional_file_where_it_counts(
    org: _Organisation, *, dating: Dating
) -> None:
    if dating is Dating.ONE_STAMP:
        _, second = org.world.notaries
        second.silent = True
        org.iker.append()
        org.world.advance(5)
        _synchronise(org.iker)
        (sent,) = [f for f in org.iker.store.files_in(FileState.ACCEPTED) if f.provisional]
        fingerprint = Fingerprint(str(sent.fingerprint))
    else:
        fingerprint = Fingerprint(_send_pending(org))
        org.world.advance(2)
        _synchronise(org.greta)
        org.world.advance(2)
        _synchronise(org.greta)  # Greta's witness goes up.
    org.world.advance(2)
    _synchronise(org.olga)
    counted = org.olga.store.accepted_with(fingerprint)
    # Olga asks two notaries to stamp Iker's file and carries the stamps in her own file.
    org.world.silence_notaries(silent=False)
    notaries = NotaryList(org.world.notaries, org.world.stopwatch)
    stamps = [encode_stamp(answer) for answer in notaries.stamp_fingerprint(fingerprint)]
    put(org.olga, FILE_STAMPS, {"file": fingerprint, "stamps": list(stamps)})
    org.world.advance(30)

    _synchronise(org.olga)

    # Only a file of Iker's own key releases his file (D-597).
    after = org.olga.store.accepted_with(fingerprint)
    assert counted is not None
    assert after is not None
    assert (after.arrived_at, after.provisional) == (counted.arrived_at, dating)


def test_a_refused_revocation_of_a_coordinators_key_leaves_her_witness_in_a_waiting_file_valid(
    judged: _Organisation,
) -> None:
    org = judged
    fingerprint = _send_pending(org)
    witnessed_at = org.world.advance(2)
    _synchronise(org.greta)
    org.world.advance(2)
    _synchronise(org.greta)  # Her witness goes up in a file that waits for its stamps.
    revoke(org.iker, org.greta.key)  # Iker, an annotator, may not revoke another person's key.
    org.world.silence_notaries(silent=False)
    org.world.advance(2)
    _synchronise(org.iker)  # His revocation goes up stamped.
    org.world.silence_notaries()
    org.world.advance(2)

    _synchronise(org.olga)

    verdicts = [a.record.verdict for a in org.olga.arrived() if a.record.type == REVOCATION]
    assert verdicts == [Verdict.NOT_COUNTED]
    assert _arrival(org.olga, fingerprint) == witnessed_at


def test_a_file_with_one_stamp_counts_from_a_witness_of_a_copy_that_lost_the_stamp(
    org: _Organisation,
) -> None:
    _, second = org.world.notaries
    second.silent = True
    org.iker.append()
    org.world.advance(5)
    _synchronise(org.iker)
    (sent,) = [f for f in org.iker.store.files_in(FileState.ACCEPTED) if f.provisional]
    assert sent.fingerprint is not None
    org.world.advance(1)
    _synchronise(org.olga)  # Olga counts the file from its one stamp.
    whole = org.world.store.files[sent.path]
    org.world.store.files[sent.path] = with_stamps(whole, [])
    org.world.silence_notaries()
    witnessed_at = org.world.advance(2)
    _synchronise(org.greta)  # Greta reads a copy without the stamp, which waits, and witnesses it.
    org.world.store.files[sent.path] = whole
    org.world.advance(2)
    _synchronise(org.greta)
    org.world.advance(2)

    _synchronise(org.olga)

    # One stamp proves no arrival, so the witness dates the file on both computers (D-908).
    assert [_arrival(c, sent.fingerprint) for c in (org.greta, org.olga)] == [witnessed_at] * 2


def test_stamps_that_a_later_file_carries_for_a_file_with_two_stamps_change_nothing(
    org: _Organisation,
) -> None:
    org.iker.append()
    org.world.advance(5)
    path = _sent_by(org.iker)  # Iker's file goes up with two stamps.
    sent = org.iker.store.file_at(path)
    assert sent is not None
    fingerprint = Fingerprint(str(sent.fingerprint))
    org.world.advance(1)
    _synchronise(org.olga)
    counted = _arrival(org.olga, fingerprint)
    notaries = NotaryList(org.world.notaries, org.world.stopwatch)
    stamps = [encode_stamp(answer) for answer in notaries.stamp_fingerprint(fingerprint)]
    put(org.iker, FILE_STAMPS, {"file": fingerprint, "stamps": list(stamps)})
    org.world.advance(30)
    _synchronise(org.iker)  # His next file carries later stamps of the same file.
    org.world.advance(1)

    _synchronise(org.olga)

    # A file's next file carries stamps only for a file that went up without two (D-597).
    assert counted is not None
    assert _arrival(org.olga, fingerprint) == counted
