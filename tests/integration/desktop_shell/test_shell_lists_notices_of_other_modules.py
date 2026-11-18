"""The shell's subscriber over its real file, fed with the acts of other modules through the bus.

Records read back from a signed record file reach the shell through the bus of the shared kernel.
Each act that its design row gives a notice lists it once, a restart resumes from the checkpoint
without asking the audience again, and a replay after a late record lists the same notices as the
first handling, though the coordinators changed in between, and keeps a notice that a person marked
read (C52 of D-1079, D-1091; D-1059).
"""

from pathlib import Path
from uuid import UUID

from pacha.desktop_shell.audience import ReopenedField
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.identifiers import NoticeId
from pacha.shared_kernel.record_files import write_record_file
from pacha.shared_kernel.records import Record, decode_record, encode_record
from tests.support.bus import History, Waiting, arrival, stamp_at
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.notice_audience import (
    ANNOTATOR,
    COORDINATOR_ONE,
    COORDINATOR_THREE,
    COORDINATOR_TWO,
    ESCALATION,
    ESCALATOR,
    FIELD_ONE,
    FakeAudience,
    act,
    discard,
    give_back,
    repair_record,
)
from tests.support.record_check import first_line_for
from tests.support.records import signer_for_test


def _through_a_record_file(records: list[Record]) -> list[Record]:
    """Write the records into a signed record file and read each line back."""
    signer = signer_for_test()
    written = write_record_file(
        first_line_for(signer, 1, None), [encode_record(record) for record in records], signer
    )
    return [decode_record(line) for line in written.content.splitlines()[1:-1]]


def _kinds(shell: ShellSetup) -> list[tuple[str, str]]:
    query = "SELECT person, kind FROM notice ORDER BY person, kind, field"
    return [(str(person), str(kind)) for person, kind in shell.own.connection.execute(query)]


def _bus_over(shell: ShellSetup, audience: FakeAudience, history: History) -> RecordBus:
    bus = RecordBus(history, Waiting(history))
    bus.subscribe(DesktopShellSubscriber(shell.own, audience).subscriber)
    return bus


def test_acts_of_other_modules_list_their_notices_through_the_bus(tmp_path: Path) -> None:
    audience = FakeAudience(escalations={ESCALATION: ESCALATOR})
    given_back, prepared, repair = _through_a_record_file(
        [
            give_back(1),
            act("CalibrationPrepared", COORDINATOR_ONE, 2),
            repair_record(number=3),
        ]
    )
    with shell_in(tmp_path) as shell:
        history = History()
        bus = _bus_over(shell, audience, history)

        history.land(arrival(given_back, 1), arrival(prepared, 2), arrival(repair, 3))
        bus.catch_up()

        assert _kinds(shell) == sorted(
            [
                (str(ESCALATOR), NoticeKind.HANDED_BACK_ELSEWHERE.value),
                (str(COORDINATOR_ONE), NoticeKind.CALIBRATION_AWAITS.value),
                (str(COORDINATOR_TWO), NoticeKind.CALIBRATION_AWAITS.value),
                (str(COORDINATOR_ONE), NoticeKind.MEDIUM_MISSING_OR_ALTERED.value),
                (str(COORDINATOR_TWO), NoticeKind.MEDIUM_MISSING_OR_ALTERED.value),
            ]
        )


def test_a_record_that_waits_tells_the_others_only_once_it_arrives(tmp_path: Path) -> None:
    audience = FakeAudience(escalations={ESCALATION: ESCALATOR})
    (waiting,) = _through_a_record_file([give_back(1)])
    with shell_in(tmp_path) as shell:
        history = History()
        bus = _bus_over(shell, audience, history)

        bus.hand_on_waiting([waiting])
        before = _kinds(shell)
        history.land(arrival(waiting, 1))
        bus.catch_up()

        assert before == []
        assert _kinds(shell) == [(str(ESCALATOR), NoticeKind.HANDED_BACK_ELSEWHERE.value)]


def test_a_restart_resumes_from_the_checkpoint_and_asks_the_audience_nothing_twice(
    tmp_path: Path,
) -> None:
    audience = FakeAudience(escalations={ESCALATION: ESCALATOR})
    first, second = _through_a_record_file([give_back(1), give_back(2)])
    history = History()
    history.land(arrival(first, 1))
    with shell_in(tmp_path) as shell:
        _bus_over(shell, audience, history).catch_up()
    asked_before = len(audience.asked["escalating_expert"])

    with shell_in(tmp_path) as shell:
        history.land(arrival(second, 2))
        resumed = DesktopShellSubscriber(shell.own, audience)
        bus = RecordBus(history, Waiting(history))
        bus.subscribe(resumed.subscriber)
        bus.catch_up()

        assert asked_before == 1
        assert len(audience.asked["escalating_expert"]) == 2
        assert resumed.checkpoint == arrival(second, 2).key
        assert len(_kinds(shell)) == 2


def test_a_replay_after_a_late_record_keeps_the_notice_a_person_read(tmp_path: Path) -> None:
    audience = FakeAudience(escalations={ESCALATION: ESCALATOR})
    exclusion = discard("exclude_person_answers", COORDINATOR_ONE, 3)
    audience.reopened[exclusion.identifier] = (ReopenedField(FIELD_ONE, frozenset({ANNOTATOR})),)
    given_back, late = _through_a_record_file([give_back(1), exclusion])
    with shell_in(tmp_path) as shell:
        history = History()
        bus = _bus_over(shell, audience, history)
        history.land(arrival(given_back, 5))
        bus.catch_up()
        (read,) = [row[0] for row in shell.own.connection.execute("SELECT notice FROM notice")]
        shell.service.mark_notices_read(ESCALATOR, {NoticeId(UUID(read))})

        history.land(arrival(late, 2))
        bus.catch_up()

        notices = shell.own.connection.execute("SELECT notice, person FROM notice").fetchall()
        marks = shell.own.connection.execute("SELECT notice FROM notice_read").fetchall()
        assert {str(person) for _, person in notices} == {
            str(ESCALATOR),
            str(ANNOTATOR),
            str(COORDINATOR_ONE),
            str(COORDINATOR_TWO),
        }
        assert marks == [(read,)]


def test_a_replay_lists_the_notices_of_the_first_handling_though_the_coordinators_changed(
    tmp_path: Path,
) -> None:
    # A third person becomes a coordinator at minute 6, after the calibration arrived at minute 5.
    audience = FakeAudience(joined={COORDINATOR_THREE: stamp_at(6)})
    prepared, late = _through_a_record_file(
        [act("CalibrationPrepared", COORDINATOR_ONE, 1), act("Camera", ANNOTATOR, 2)]
    )
    with shell_in(tmp_path) as shell:
        history = History()
        bus = _bus_over(shell, audience, history)
        history.land(arrival(prepared, 5))
        bus.catch_up()
        before = _kinds(shell)

        history.land(arrival(late, 2))
        bus.catch_up()

        assert _kinds(shell) == before
        assert {person for person, _ in before} == {str(COORDINATOR_ONE), str(COORDINATOR_TWO)}
        assert len(audience.asked["coordinators"]) == 2
