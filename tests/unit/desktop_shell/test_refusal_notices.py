"""The shell tells the author of every refused record, and the coordinators of a reused identifier.

The bus hands the shell each refused record that no reaction of its type takes, whatever module
wrote it, and each copy that reused an identifier (D-370, D-583; UC-10 E17, E18, E23). The people
and records are invented (D-1082).
"""

import json
from pathlib import Path

import pytest

from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.bus import Arrival, ReusedCopy, Subscriber
from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.records import Record, Verdict
from pacha.synchronisation.written_types import WRITERS
from tests.support.bus import History, Waiting, arrival, stamp_at
from tests.support.desktop_shell import shell_in
from tests.support.notice_audience import (
    ANNOTATOR,
    ANNOTATOR_TWO,
    COORDINATOR_ONE,
    COORDINATOR_THREE,
    COORDINATOR_TWO,
    FakeAudience,
    act,
)

_FILES = ReusedCopy(counted_in="shared/records/a.jsonl", kept_in="shared/records/b.jsonl")
_RECORD_NOT_COUNTED = NoticeKind.RECORD_NOT_COUNTED.value
_REUSED_IDENTIFIER = NoticeKind.REUSED_IDENTIFIER.value


def _shell(own: OwnFile, audience: FakeAudience | None = None) -> Subscriber:
    heard = FakeAudience() if audience is None else audience
    return DesktopShellSubscriber(own, heard).subscriber


def _hand(subscriber: Subscriber, history: History, *arrivals: Arrival) -> None:
    history.land(*arrivals)
    subscriber.catch_up(history, Waiting(history))


def _refused(kind: str, number: int = 0) -> Arrival:
    return arrival(act(kind, ANNOTATOR, number), number + 1, Verdict.NOT_COUNTED)


def _reused(record: Record, minute: int, line: str = "") -> Arrival:
    refused = arrival(record, minute, Verdict.NOT_COUNTED)
    fingerprint = refused.fingerprint if not line else type(refused.fingerprint)(line * 64)
    return Arrival(refused.key, refused.record, fingerprint, _FILES)


def _notices(own: OwnFile) -> set[tuple[str, str, str | None, str]]:
    rows = own.connection.execute("SELECT person, kind, text, record FROM notice").fetchall()
    return {(str(person), str(kind), text, str(record)) for person, kind, text, record in rows}


# One type of each module, a type with a reaction of the shell, and a type that no version
# writes, which the arrival check keeps as unreadable (UC-10 E23).
@pytest.mark.parametrize(
    "kind",
    [
        "Answer",
        "Deployment",
        "CardMedium",
        "ReviewNotice",
        "PublishedPackage",
        "RoleGrant",
        "GiveBack",
        "InventedType",
    ],
)
def test_a_refused_record_of_any_module_tells_its_author(tmp_path: Path, kind: str) -> None:
    refused = _refused(kind)
    with shell_in(tmp_path) as setup:
        _hand(_shell(setup.own), History(), refused)

        notices = _notices(setup.own)

    assert notices == {
        (str(ANNOTATOR), _RECORD_NOT_COUNTED, refused.record.reason, str(refused.record.identifier))
    }


def test_every_type_that_a_module_writes_tells_its_author_when_refused(tmp_path: Path) -> None:
    refused = [_refused(kind, number) for number, kind in enumerate(sorted(WRITERS))]
    with shell_in(tmp_path) as setup:
        _hand(_shell(setup.own), History(), *refused)

        told = {record for _, kind, _, record in _notices(setup.own) if kind == _RECORD_NOT_COUNTED}

    missing = {item.record.type for item in refused if str(item.record.identifier) not in told}
    assert missing == set()


def test_a_counted_record_of_a_type_without_a_reaction_lists_nothing(tmp_path: Path) -> None:
    with shell_in(tmp_path) as setup:
        _hand(_shell(setup.own), History(), arrival(act("RoleGrant", ANNOTATOR), 1))

        notices = _notices(setup.own)

    assert notices == set()


@pytest.mark.parametrize("kind", ["RoleGrant", "GiveBack"])
def test_a_reused_identifier_tells_each_coordinator_and_names_both_files(
    tmp_path: Path, kind: str
) -> None:
    reused = _reused(act(kind, ANNOTATOR), 2)
    with shell_in(tmp_path) as setup:
        _hand(_shell(setup.own), History(), reused)

        notices = _notices(setup.own)
        (shown,) = setup.service.list_notices(COORDINATOR_ONE, None)

    # The author hears nothing, even of a type whose reactions tell her of a refusal.
    identifier = str(reused.record.identifier)
    text = json.dumps(
        {"identifier": identifier, "counted_in": _FILES.counted_in, "kept_in": _FILES.kept_in}
    )
    assert notices == {
        (str(COORDINATOR_ONE), _REUSED_IDENTIFIER, text, identifier),
        (str(COORDINATOR_TWO), _REUSED_IDENTIFIER, text, identifier),
    }
    # The coordinator reads the identifier and both paths in what list_notices returns.
    assert (shown.kind, shown.text) == (NoticeKind.REUSED_IDENTIFIER, text)


def test_a_reused_identifier_tells_the_coordinators_in_force_when_the_copy_arrived(
    tmp_path: Path,
) -> None:
    # The copy arrives at minute 2. One person holds the coordinator role from minute 1 and
    # another from minute 3, so only the first is a coordinator in force at the arrival (UC-10 E17).
    audience = FakeAudience(joined={COORDINATOR_THREE: stamp_at(1), ANNOTATOR_TWO: stamp_at(3)})
    reused = _reused(act("Answer", ANNOTATOR), 2)
    with shell_in(tmp_path) as setup:
        _hand(_shell(setup.own, audience), History(), reused)

        told = {person for person, _, _, _ in _notices(setup.own)}

    assert told == {str(COORDINATOR_ONE), str(COORDINATOR_TWO), str(COORDINATOR_THREE)}
    assert audience.asked["coordinators"] == [reused.key]


def test_two_reused_copies_of_one_identifier_each_list_their_notice(tmp_path: Path) -> None:
    record = act("Answer", ANNOTATOR)
    with shell_in(tmp_path) as setup:
        _hand(_shell(setup.own), History(), _reused(record, 2, "b"), _reused(record, 3, "c"))

        (count,) = setup.own.connection.execute("SELECT COUNT(*) FROM notice").fetchone()

    assert count == 4


def test_a_second_handing_and_a_replay_list_the_same_notices(tmp_path: Path) -> None:
    history = History()
    with shell_in(tmp_path) as setup:
        subscriber = _shell(setup.own)
        _hand(subscriber, history, _refused("RoleGrant", 3), _reused(act("Answer", ANNOTATOR), 5))
        first = setup.own.connection.execute("SELECT * FROM notice ORDER BY id").fetchall()

        _hand(subscriber, history)
        again = setup.own.connection.execute("SELECT * FROM notice ORDER BY id").fetchall()
        # A counted record that lands before the checkpoint makes the shell clear its notices
        # and replay every record (D-694).
        _hand(subscriber, history, arrival(act("Deployment", ANNOTATOR, 9), 0))
        replayed = setup.own.connection.execute("SELECT * FROM notice ORDER BY id").fetchall()

    assert len(first) == 3
    assert again == first
    assert replayed == first
