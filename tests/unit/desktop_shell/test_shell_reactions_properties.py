"""However the records of other modules' acts reach the shell, the notices come out the same.

A record may wait before it arrives, arrive in any order, and be handled again after a restart
that lost the checkpoint. Each of these leaves the same notices as one arrival of each record
(C52 of D-1079, D-1091), because a notice's identifier comes from its record, its person and the
field it names, and the audience's answers hold for each record whenever it is handled. The
audience here answers the same at every arrival; the integration tests change it between two
handlings.
"""

import tempfile
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from pacha.desktop_shell.audience import ReopenedField
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.records import Record
from tests.support.bus import History, Waiting, arrival
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.notice_audience import (
    ANNOTATOR,
    ANNOTATOR_TWO,
    COORDINATOR_ONE,
    ESCALATION,
    ESCALATOR,
    FIELD_ONE,
    FIELD_TWO,
    MEDIUM,
    MEDIUM_TWO,
    PLACE,
    SEQUENCE_NAME,
    FakeAudience,
    act,
    backup_place_record,
    discard,
    give_back,
    registration,
    repair_record,
)

_DISCARD = discard("exclude_person_answers", COORDINATOR_ONE, 1)
_CALIBRATION = act("Calibration", COORDINATOR_ONE, 2)
_ACTS: tuple[Record, ...] = (
    give_back(3),
    _DISCARD,
    _CALIBRATION,
    act("CalibrationPrepared", COORDINATOR_ONE, 5),
    registration("register_computer_key", ANNOTATOR, 6),
    repair_record(media=MEDIUM, since_minute=7, number=7),
    repair_record(media=MEDIUM_TWO, since_minute=7, number=8),
    backup_place_record(number=9),
)


def _audience() -> FakeAudience:
    return FakeAudience(
        escalations={ESCALATION: ESCALATOR},
        reopened={
            _DISCARD.identifier: (ReopenedField(FIELD_ONE, frozenset({ANNOTATOR, ANNOTATOR_TWO})),),
            _CALIBRATION.identifier: (ReopenedField(FIELD_TWO, frozenset({ANNOTATOR})),),
        },
        names={MEDIUM: SEQUENCE_NAME, MEDIUM_TWO: SEQUENCE_NAME},
        uncovered={PLACE: 2},
    )


def _rows(shell: ShellSetup) -> list[tuple[object, ...]]:
    query = "SELECT id, person, kind, text, field, assignment FROM notice ORDER BY id"
    return [tuple(row) for row in shell.own.connection.execute(query)]


def _catch_up(shell: ShellSetup, minutes: list[int]) -> None:
    history = History()
    history.land(*(arrival(record, minute) for record, minute in zip(_ACTS, minutes, strict=True)))
    DesktopShellSubscriber(shell.own, _audience()).subscriber.catch_up(history, Waiting(history))


def _fresh_folder() -> tempfile.TemporaryDirectory[str]:
    return tempfile.TemporaryDirectory(prefix="pacha-shell-reactions-")


@given(
    minutes=st.permutations(range(1, len(_ACTS) + 1)),
    repeats=st.integers(min_value=0, max_value=3),
    waited_first=st.booleans(),
)
def test_waiting_reordering_and_repeating_leave_the_notices_of_one_arrival(
    minutes: list[int], repeats: int, *, waited_first: bool
) -> None:
    with _fresh_folder() as once, _fresh_folder() as many:
        with shell_in(Path(once)) as baseline:
            _catch_up(baseline, list(range(1, len(_ACTS) + 1)))
            expected = _rows(baseline)
        with shell_in(Path(many)) as shell:
            if waited_first:
                DesktopShellSubscriber(shell.own, _audience()).subscriber.take_waiting(_ACTS)
            _catch_up(shell, minutes)
            for _ in range(repeats):
                # A restart that lost the checkpoint hands every record a second time.
                with shell.own.transaction() as connection:
                    connection.execute("DELETE FROM subscriber_checkpoint")
                _catch_up(shell, minutes)

            assert _rows(shell) == expected
    assert expected, "the acts of the test must list notices, or the property proves nothing"
