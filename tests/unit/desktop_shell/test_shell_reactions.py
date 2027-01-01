"""Each reaction of the shell lists the notices that its design row names, from test records.

A reaction handles a record that arrived and counts, tells the people that the row names, and
lists nothing for a record that waits, a record that fails the check, a body that lacks the keys
the reaction reads, or a record of a command for which the design gives the shell no row (D-370,
D-1059; the use cases cited by each test). A take that fails the check is the one exception.
"""

import uuid
from collections.abc import Callable, Mapping
from functools import partial
from pathlib import Path
from typing import Final

import pytest

from pacha.desktop_shell.audience import NobodyKnown
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.enumerations import HandBackReason, NoticeKind, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import AssignmentId, ModelId, PersonId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ClosedAssignment, ReopenedField
from tests.support.bus import History, Waiting, arrival, stamp_at
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.notice_audience import (
    ANNOTATOR,
    ANNOTATOR_TWO,
    COORDINATOR_ONE,
    COORDINATOR_TWO,
    ESCALATION,
    ESCALATOR,
    EXPERT,
    FIELD_ONE,
    FIELD_TWO,
    MEDIUM,
    MEDIUM_TWO,
    PLACE,
    SEQUENCE_NAME,
    SEQUENCE_TWO,
    SPECIALIST,
    FakeAudience,
    act,
    backup_place_record,
    discard,
    give_back,
    registration,
    repair_record,
)

type Told = tuple[str, str, str | None, str | None, str | None]
"""A notice as the file keeps it: the person, the kind, the text, the field and the assignment."""

_SELECT = "SELECT person, kind, text, field, assignment FROM notice ORDER BY person, kind, field"
_REASON = "the author's key was revoked"
_MODEL = ModelId(uuid.UUID("d4d4d4d4-d4d4-44d4-84d4-d4d4d4d4d4d4"))


def _told(shell: ShellSetup) -> set[Told]:
    rows = shell.own.connection.execute(_SELECT).fetchall()
    return {(str(p), str(k), t, f, a) for p, k, t, f, a in rows}


def _arrive(
    shell: ShellSetup,
    audience: FakeAudience | None,
    *records: Record,
    verdict: Verdict = Verdict.COUNTS,
) -> None:
    """Hand the records to the shell's subscriber as arrivals, one minute apart."""
    history = History()
    history.land(*(arrival(record, minute, verdict) for minute, record in enumerate(records, 1)))
    subscriber = DesktopShellSubscriber(shell.own, audience).subscriber
    subscriber.catch_up(history, Waiting(history))


def _to(person: PersonId, kind: NoticeKind, **named: str | None) -> Told:
    return (
        str(person),
        kind.value,
        named.get("text"),
        named.get("field"),
        named.get("assignment"),
    )


type Case = tuple[Record, FakeAudience]
"""A record of a type with a reaction and an audience under which it lists notices."""


def _give_back_case() -> Case:
    return give_back(), FakeAudience(escalations={ESCALATION: ESCALATOR})


def _exclusion_case() -> Case:
    exclusion = discard("exclude_person_answers")
    reopened = (ReopenedField(FIELD_ONE, frozenset({ANNOTATOR})),)
    return exclusion, FakeAudience(reopened={exclusion.identifier: reopened})


def _calibration_case() -> Case:
    calibration = act("Calibration", COORDINATOR_ONE)
    reopened = (ReopenedField(FIELD_ONE, frozenset({ANNOTATOR})),)
    return calibration, FakeAudience(reopened={calibration.identifier: reopened})


def _undone_merge_case() -> Case:
    undone = act("Merge", EXPERT, undone_at="2030-01-07T09:30:00Z")
    reopened = (ReopenedField(FIELD_ONE, frozenset({ANNOTATOR})),)
    return undone, FakeAudience(reopened={undone.identifier: reopened})


def _prepared_calibration_case() -> Case:
    return act("CalibrationPrepared", COORDINATOR_ONE), FakeAudience()


def _new_computer_case() -> Case:
    return registration("register_computer_key", COORDINATOR_ONE), FakeAudience()


def _repair_case() -> Case:
    return repair_record(), FakeAudience(names={MEDIUM: SEQUENCE_NAME})


def _lost_place_case() -> Case:
    return backup_place_record(), FakeAudience(uncovered={PLACE: 3})


def _freed_space_case() -> Case:
    return act(
        "FileDeletedForGood", EXPERT, model=str(_MODEL), space_freed=81_000_000
    ), FakeAudience()


def _removal(
    author: PersonId, minute: int = 1, change: Mapping[str, str | int] | None = None
) -> Record:
    made = act("MisplacedCopyRemoval", author, minute)
    copy = {"computer_key": "ab" * 32, "folder": "coordinators", "number": 12}
    body = {**copy, "found_in": "SharedFolder", **(change or {})}
    return made.model_copy(update={"body": body})


def _copy_removal_case() -> Case:
    return _removal(COORDINATOR_ONE), FakeAudience()


_IKER: Final = "55555555-5555-4555-8555-555555555555"
"""An annotator whose access to the coordinators' folder coordinator one's check removed."""

_REMOVED_ACCESS = {
    "folder": "CoordinatorsFolder",
    "audience": "Account",
    "holder": _IKER,
    "account": None,
    "granter": str(COORDINATOR_ONE),
    "granted_by": None,
    "granted_at": "2030-01-06T16:30:00Z",
}


def _access_removal(author: PersonId) -> Record:
    made = act("FolderAccessRemoval", author)
    body = {"accesses": [_REMOVED_ACCESS], "sharing_turned_off": ["SharedFolder"]}
    return made.model_copy(update={"body": body})


def _access_removal_case() -> Case:
    return _access_removal(COORDINATOR_ONE), FakeAudience()


_NEW_ASSIGNMENT = AssignmentId(uuid.UUID("a2a2a2a2-a2a2-42a2-82a2-a2a2a2a2a2a2"))
_WHY = "she reviews another station now"
_TIME_RAN_OUT = HandBackReason.HER_TIME_RAN_OUT.value


def _closing_case(record: Record, closed: ClosedAssignment) -> Case:
    return record, FakeAudience(closed={record.identifier: closed})


def _settled_case(record: Record) -> Case:
    closed = ClosedAssignment(ESCALATION, SPECIALIST, ESCALATOR)
    return record, FakeAudience(settled={record.identifier: (closed,)})


def _cancellation_case() -> Case:
    closed = ClosedAssignment(ESCALATION, SPECIALIST, ESCALATOR)
    return _closing_case(act("Cancellation", COORDINATOR_ONE, reason=_WHY), closed)


def _reassignment_case() -> Case:
    closed = ClosedAssignment(
        ESCALATION, SPECIALIST, ESCALATOR, successor=_NEW_ASSIGNMENT, successor_holder=EXPERT
    )
    return _closing_case(act("Reassignment", COORDINATOR_ONE, reason=_WHY), closed)


def _hand_back_case() -> Case:
    closed = ClosedAssignment(ESCALATION, SPECIALIST, ESCALATOR, fields=(FIELD_ONE, FIELD_TWO))
    return _closing_case(act("HandBack", COORDINATOR_ONE, reason=_TIME_RAN_OUT), closed)


def _role_record(
    *, removed: bool, person: PersonId = EXPERT, role: Role = Role.EXPERT, start: int = 0
) -> Record:
    return act(
        "RoleGrant",
        COORDINATOR_ONE,
        0 if removed else 1,
        person=str(person),
        role=role.value,
        valid_from=stamp_at(start).isoformat(),
        removed_at=stamp_at(1).isoformat() if removed else None,
    )


def _role_removed_case() -> Case:
    return _role_record(removed=True), FakeAudience()


def _reopening_case(record_type: str) -> Case:
    record = act(record_type, EXPERT)
    reopened = (ReopenedField(FIELD_ONE, frozenset({ANNOTATOR, EXPERT})),)
    return record, FakeAudience(reopened={record.identifier: reopened})


def _settling_case(record_type: str) -> Case:
    return _settled_case(act(record_type, COORDINATOR_ONE))


# The record types whose only notice is that of a completed escalation (UC-19 E7.1).
_SETTLE_ONLY = ("Escalation", "FieldValue", "Message", "Species", "TaxonomicGroup")

# The record types that tell the authors and the coordinators of each field that they took out of
# Final (D-943), and that may also complete an escalation.
_REOPENING = (
    "Answer",
    "BoundingBox",
    "ConsensusRule",
    "FieldOfASequence",
    "LateActsDecision",
    "RemovalRecord",
    "Track",
)

# A take has no case here, because it may tell others although it does not count (CE-7).
_CASES: dict[str, Callable[[], Case]] = {
    **{kind: partial(_reopening_case, kind) for kind in _REOPENING},
    "Cancellation": _cancellation_case,
    "Reassignment": _reassignment_case,
    "HandBack": _hand_back_case,
    "RoleGrant": _role_removed_case,
    **{kind: partial(_settling_case, kind) for kind in _SETTLE_ONLY},
    "GiveBack": _give_back_case,
    "Discard": _exclusion_case,
    "Merge": _undone_merge_case,
    "Calibration": _calibration_case,
    "CalibrationPrepared": _prepared_calibration_case,
    "ComputerKeyRegistration": _new_computer_case,
    "CardMedium": _repair_case,
    "BackupPlace": _lost_place_case,
    "FileDeletedForGood": _freed_space_case,
    "MisplacedCopyRemoval": _copy_removal_case,
    "FolderAccessRemoval": _access_removal_case,
}


def test_a_give_back_tells_the_expert_who_escalated_the_field_the_reason(tmp_path: Path) -> None:
    audience = FakeAudience(escalations={ESCALATION: ESCALATOR})
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, give_back(reason="nothing tells the two guans apart"))

        assert _told(shell) == {
            _to(
                ESCALATOR,
                NoticeKind.HANDED_BACK_ELSEWHERE,
                text="nothing tells the two guans apart",
                field=str(FIELD_ONE),
                assignment=str(ESCALATION),
            )
        }


def test_a_notice_names_its_record_and_is_dated_by_the_arrival_stamp_on_every_computer(
    tmp_path: Path,
) -> None:
    audience = FakeAudience(escalations={ESCALATION: ESCALATOR})
    record = give_back()
    history = History()
    history.land(arrival(record, 7))
    with shell_in(tmp_path) as shell:
        DesktopShellSubscriber(shell.own, audience).subscriber.catch_up(history, Waiting(history))

        raised, named = shell.own.connection.execute(
            "SELECT raised_at, record FROM notice"
        ).fetchone()
        assert raised == to_column(stamp_at(7))
        assert raised != to_column(record.time)
        assert named == str(record.identifier)


def test_a_give_back_of_an_escalation_nobody_knows_lists_nothing(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), give_back())

        assert not _told(shell)


def test_a_give_back_that_waits_lists_nothing_until_it_arrives(tmp_path: Path) -> None:
    audience = FakeAudience(escalations={ESCALATION: ESCALATOR})
    with shell_in(tmp_path) as shell:
        subscriber = DesktopShellSubscriber(shell.own, audience).subscriber
        waiting = give_back()

        subscriber.take_waiting([waiting])

        assert not _told(shell)
        assert not audience.asked


@pytest.mark.parametrize("record_type", sorted(_CASES))
def test_a_record_that_counts_lists_notices_beyond_its_authors_for_each_type(
    tmp_path: Path, record_type: str
) -> None:
    record, audience = _CASES[record_type]()
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, record)

        kinds = {kind for _, kind, *_ in _told(shell)}
        assert kinds
        assert NoticeKind.RECORD_NOT_COUNTED.value not in kinds


@pytest.mark.parametrize("record_type", sorted(_CASES))
def test_a_record_that_fails_the_check_tells_only_its_author_for_each_type(
    tmp_path: Path, record_type: str
) -> None:
    record, audience = _CASES[record_type]()
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, record, verdict=Verdict.NOT_COUNTED)

        assert _told(shell) == {_to(record.author, NoticeKind.RECORD_NOT_COUNTED, text=_REASON)}


def test_a_body_without_the_keys_lists_nothing_and_stops_no_other_record(tmp_path: Path) -> None:
    audience = FakeAudience(escalations={ESCALATION: ESCALATOR})
    broken = act("GiveBack", SPECIALIST, 1, escalation="not an identifier", reason=7)
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, broken, give_back(2))

        assert len(_told(shell)) == 1


# Six commands discard answers, and each may take a field out of Final (UC-06 V6.2, UC-07 V1.2,
# V2.2 and V5.2, UC-36 V12.4). Only the exclusion of a person's answers names itself in the record,
# so the notice must not depend on that name.
@pytest.mark.parametrize("command", ["exclude_person_answers", None])
def test_a_discard_tells_each_author_of_a_reopened_field_and_each_coordinator(
    tmp_path: Path, command: str | None
) -> None:
    discarded = discard(command)
    audience = FakeAudience(
        reopened={
            discarded.identifier: (
                ReopenedField(FIELD_ONE, frozenset({ANNOTATOR, ANNOTATOR_TWO})),
                ReopenedField(FIELD_TWO, frozenset({ANNOTATOR})),
            )
        }
    )
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, discarded)

        assert _told(shell) == {
            _to(ANNOTATOR, NoticeKind.FIELD_REOPENED, field=str(FIELD_ONE)),
            _to(ANNOTATOR, NoticeKind.FIELD_REOPENED, field=str(FIELD_TWO)),
            _to(ANNOTATOR_TWO, NoticeKind.FIELD_REOPENED, field=str(FIELD_ONE)),
            _to(COORDINATOR_ONE, NoticeKind.FIELD_REOPENED, text="2"),
            _to(COORDINATOR_TWO, NoticeKind.FIELD_REOPENED, text="2"),
        }


def test_a_discard_that_reopens_no_field_lists_nothing(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), discard("exclude_person_answers"))

        assert not _told(shell)


def test_a_merge_still_in_force_lists_nothing_though_the_view_reports_reopened_fields(
    tmp_path: Path,
) -> None:
    merge = act("Merge", EXPERT, undone_at=None)
    audience = FakeAudience(
        reopened={merge.identifier: (ReopenedField(FIELD_ONE, frozenset({ANNOTATOR})),)}
    )
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, merge)

        assert not _told(shell)
        assert set(audience.asked) == {"settled_escalations"}


def test_an_accepted_calibration_tells_the_authors_of_each_field_that_left_final(
    tmp_path: Path,
) -> None:
    calibration = act("Calibration", COORDINATOR_ONE)
    audience = FakeAudience(
        reopened={calibration.identifier: (ReopenedField(FIELD_ONE, frozenset({ANNOTATOR})),)}
    )
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, calibration)

        assert _told(shell) == {_to(ANNOTATOR, NoticeKind.FIELD_REOPENED, field=str(FIELD_ONE))}


def test_a_prepared_calibration_tells_every_coordinator_with_no_values(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), act("CalibrationPrepared", COORDINATOR_ONE))

        assert _told(shell) == {
            _to(COORDINATOR_ONE, NoticeKind.CALIBRATION_AWAITS),
            _to(COORDINATOR_TWO, NoticeKind.CALIBRATION_AWAITS),
        }


def test_a_sequence_sent_to_repair_tells_the_coordinators_its_name(tmp_path: Path) -> None:
    audience = FakeAudience(names={MEDIUM: SEQUENCE_NAME})
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, repair_record())

        assert _told(shell) == {
            _to(COORDINATOR_ONE, NoticeKind.MEDIUM_MISSING_OR_ALTERED, text=SEQUENCE_NAME),
            _to(COORDINATOR_TWO, NoticeKind.MEDIUM_MISSING_OR_ALTERED, text=SEQUENCE_NAME),
        }


def test_an_animal_sent_to_repair_tells_the_coordinators_too(tmp_path: Path) -> None:
    audience = FakeAudience(names={MEDIUM: SEQUENCE_NAME})
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, repair_record("send_track_to_repair"))

        assert {person for person, *_ in _told(shell)} == {
            str(COORDINATOR_ONE),
            str(COORDINATOR_TWO),
        }


def test_a_sequence_with_two_failing_media_tells_each_coordinator_once(tmp_path: Path) -> None:
    first = repair_record(media=MEDIUM, since_minute=5, number=1)
    second = repair_record(media=MEDIUM_TWO, since_minute=5, number=2)
    audience = FakeAudience(names={MEDIUM: SEQUENCE_NAME, MEDIUM_TWO: SEQUENCE_NAME})
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, first, second)

        assert _told(shell) == {
            _to(COORDINATOR_ONE, NoticeKind.MEDIUM_MISSING_OR_ALTERED, text=SEQUENCE_NAME),
            _to(COORDINATOR_TWO, NoticeKind.MEDIUM_MISSING_OR_ALTERED, text=SEQUENCE_NAME),
        }
        count = shell.own.connection.execute("SELECT count(*) FROM notice").fetchone()
        assert count == (2,)


def test_the_same_instant_in_two_zones_names_one_notice(tmp_path: Path) -> None:
    first = repair_record(media=MEDIUM, since_minute=5, number=1)
    second = repair_record(media=MEDIUM_TWO, since_minute=5, utc_offset_hours=-5, number=2)
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), first, second)

        count = shell.own.connection.execute("SELECT count(*) FROM notice").fetchone()
        assert count == (2,)


def test_two_sequences_sent_to_repair_at_one_instant_tell_the_coordinators_of_each(
    tmp_path: Path,
) -> None:
    first = repair_record(media=MEDIUM, since_minute=5, number=1)
    other = repair_record(media=MEDIUM_TWO, sequence=SEQUENCE_TWO, since_minute=5, number=2)
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), first, other)

        count = shell.own.connection.execute("SELECT count(*) FROM notice").fetchone()
        assert count == (4,)


def test_a_sequence_sent_to_repair_again_after_it_was_restored_tells_the_coordinators_again(
    tmp_path: Path,
) -> None:
    first = repair_record(since_minute=5, number=1)
    again = repair_record(since_minute=90, number=2)
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), first, again)

        count = shell.own.connection.execute("SELECT count(*) FROM notice").fetchone()
        assert count == (4,)


@pytest.mark.parametrize(
    "command",
    [
        "import_card",
        "import_archive",
        "move_media",
        "regroup_sequences",
        "correct_clock",
        "mark_medium_lost",
        "restore_from_backup",
    ],
)
def test_a_record_of_a_medium_by_another_command_tells_no_one(tmp_path: Path, command: str) -> None:
    audience = FakeAudience(names={MEDIUM: SEQUENCE_NAME})
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, repair_record(command))

        assert not _told(shell)
        assert not audience.asked


def test_a_record_of_a_medium_that_names_no_command_tells_no_one(tmp_path: Path) -> None:
    unnamed = act("CardMedium", ANNOTATOR, media=str(MEDIUM))
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), unnamed)

        assert not _told(shell)


def test_a_medium_the_audience_cannot_name_still_tells_the_coordinators(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), repair_record(author=COORDINATOR_ONE))

        assert _told(shell) == {_to(COORDINATOR_TWO, NoticeKind.MEDIUM_MISSING_OR_ALTERED)}


def test_a_lost_backup_place_tells_the_coordinators_how_many_deployments_need_a_copy(
    tmp_path: Path,
) -> None:
    audience = FakeAudience(uncovered={PLACE: 3})
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, backup_place_record())

        assert _told(shell) == {
            _to(COORDINATOR_TWO, NoticeKind.ITEMS_REMAINING, text='{"deployments":3}')
        }


def test_a_lost_backup_place_that_leaves_no_deployment_bare_tells_no_one(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), backup_place_record())

        assert not _told(shell)


@pytest.mark.parametrize(
    "command", ["create_backup_place", "record_backup_keeper", "back_up_media", None]
)
def test_a_record_of_a_backup_place_by_another_command_asks_nobody(
    tmp_path: Path, command: str | None
) -> None:
    audience = FakeAudience(uncovered={PLACE: 3})
    other = act("BackupPlace", COORDINATOR_ONE, backup_place=str(PLACE))
    if command is not None:
        other = backup_place_record(command)
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, other)

        assert not _told(shell)
        assert not audience.asked


def test_the_default_audience_lists_nothing_though_the_refused_act_still_tells_its_author(
    tmp_path: Path,
) -> None:
    acts = (
        registration("register_computer_key", EXPERT, 1),
        repair_record(number=2),
        backup_place_record(number=3),
        discard("exclude_person_answers", number=4),
        act("CalibrationPrepared", COORDINATOR_ONE, 5),
        give_back(6),
    )
    refused = give_back(7)
    with shell_in(tmp_path) as shell:
        _arrive(shell, None, *acts)
        assert not _told(shell)

        _arrive(shell, None, refused, verdict=Verdict.NOT_COUNTED)
        assert _told(shell) == {_to(SPECIALIST, NoticeKind.RECORD_NOT_COUNTED, text=_REASON)}


def test_nobody_known_answers_each_question_with_nothing() -> None:
    audience = NobodyKnown()
    record = discard("exclude_person_answers")
    as_of = arrival(record, 1).key

    assert audience.coordinators(as_of) == frozenset()
    assert audience.escalating_expert(ESCALATION) is None
    assert not audience.reopened_fields(as_of)
    assert audience.medium_name(MEDIUM, as_of) is None
    assert audience.deployments_without_verified_copy(PLACE, as_of) == 0


def test_each_reaction_asks_the_audience_as_of_the_arrival_of_its_record(tmp_path: Path) -> None:
    exclusion = discard("exclude_person_answers", number=1)
    repair = repair_record(number=2)
    lost = backup_place_record(number=3)
    prepared = act("CalibrationPrepared", COORDINATOR_ONE, 4)
    records = (exclusion, repair, lost, prepared)
    audience = FakeAudience(
        reopened={exclusion.identifier: (ReopenedField(FIELD_ONE, frozenset({ANNOTATOR})),)},
        uncovered={PLACE: 1},
    )
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, *records)

    keys = {
        record.identifier: arrival(record, minute).key for minute, record in enumerate(records, 1)
    }
    assert audience.asked["reopened_fields"] == [keys[exclusion.identifier]]
    assert audience.asked["medium_name"] == [keys[repair.identifier]]
    assert audience.asked["deployments_without_verified_copy"] == [keys[lost.identifier]]
    assert set(audience.asked["coordinators"]) == set(keys.values())


def test_weights_deleted_for_good_tell_the_member_whose_pacha_deleted_them_the_space_freed(
    tmp_path: Path,
) -> None:
    freed, _ = _freed_space_case()
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), freed, freed)

        assert _told(shell) == {_to(EXPERT, NoticeKind.COPY_REMOVED, text="81000000")}


@pytest.mark.parametrize(
    ("verdict", "rows_once_it_arrives"),
    [(Verdict.COUNTS, 1), (Verdict.NOT_COUNTED, 0)],
    ids=["counted", "refused"],
)
def test_a_timing_of_a_model_is_logged_while_it_waits_and_only_once(
    tmp_path: Path, verdict: Verdict, rows_once_it_arrives: int
) -> None:
    # The expert reads the minutes before any exchange sends the record (UC-26 E4.3).
    timing = act("ModelTiming", EXPERT, 1, model=str(_MODEL), minutes_per_1000_media=12.5)
    query = "SELECT kind, record, model, per_1000_media, measured_at FROM measurement_event"
    row = ("ModelTiming", str(timing.identifier), str(_MODEL), 750_000_000, to_column(timing.time))
    history = History()
    waiting = Waiting(history, [timing])
    with shell_in(tmp_path) as shell:
        subscriber = DesktopShellSubscriber(shell.own).subscriber
        subscriber.catch_up(history, waiting)
        while_it_waits = shell.own.connection.execute(query).fetchall()

        history.land(arrival(timing, 1, verdict))
        subscriber.catch_up(history, waiting)

        assert while_it_waits == [row]
        assert shell.own.connection.execute(query).fetchall() == [row] * rows_once_it_arrives


def test_two_removals_of_one_copy_tell_each_coordinator_once_what_left_and_from_where(
    tmp_path: Path,
) -> None:
    # Both coordinators' computers found the copy at once and each removed it (UC-10 E22.1).
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), _removal(COORDINATOR_ONE), _removal(COORDINATOR_TWO, 2))

        text = (
            '{"computer_key":"' + "ab" * 32 + '","folder":"coordinators",'
            '"found_in":"SharedFolder","number":12}'
        )
        rows = shell.own.connection.execute(_SELECT).fetchall()
        assert len(rows) == 2
        assert _told(shell) == {
            _to(COORDINATOR_ONE, NoticeKind.COPY_REMOVED, text=text),
            _to(COORDINATOR_TWO, NoticeKind.COPY_REMOVED, text=text),
        }


@pytest.mark.parametrize(
    "change",
    [
        {"found_in": "ThirdFolder"},
        {"number": 13},
        {"computer_key": "cd" * 32},
        {"folder": "third"},
    ],
    ids=["another-folder-it-lay-in", "another-number", "another-key", "another-named-folder"],
)
def test_the_removals_of_two_different_copies_tell_each_coordinator_of_each(
    tmp_path: Path, change: dict[str, str | int]
) -> None:
    # Each removal names what left and from where, so a coordinator hears of both (UC-10 E22.1).
    with shell_in(tmp_path) as shell:
        _arrive(
            shell, FakeAudience(), _removal(COORDINATOR_ONE), _removal(COORDINATOR_TWO, 2, change)
        )

        rows = shell.own.connection.execute(_SELECT).fetchall()
        assert len(rows) == 4
        assert {told[:2] for told in _told(shell)} == {
            (str(COORDINATOR_ONE), NoticeKind.COPY_REMOVED.value),
            (str(COORDINATOR_TWO), NoticeKind.COPY_REMOVED.value),
        }


@pytest.mark.parametrize(
    "change",
    [{"found_in": "Elsewhere"}, {"number": 0}, {"computer_key": "ab"}, {"folder": ""}],
    ids=["no-folder-kind", "number-zero", "no-key", "no-named-folder"],
)
def test_a_removal_whose_body_names_no_copy_lists_nothing(
    tmp_path: Path, change: dict[str, str | int]
) -> None:
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), _removal(COORDINATOR_ONE, change=change))

        assert not _told(shell)


def test_an_access_removal_tells_each_coordinator_but_its_author_what_left(
    tmp_path: Path,
) -> None:
    # Coordinator one's computer removed the access and told her at once; coordinator two's
    # computer finds the access gone and hears of it only through the record (UC-10 E10.1).
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), _access_removal(COORDINATOR_ONE))

        text = (
            '{"accesses":[{"account":null,"audience":"Account",'
            '"folder":"CoordinatorsFolder","granted_at":"2030-01-06T16:30:00Z",'
            f'"granted_by":null,"granter":"{COORDINATOR_ONE}","holder":"{_IKER}",'
            '"removed":true}],"sharing_turned_off":["SharedFolder"]}'
        )
        assert _told(shell) == {_to(COORDINATOR_TWO, NoticeKind.FOLDER_ACCESS, text=text)}


def test_a_stopped_upload_tells_its_author_and_every_coordinator_once_which_file_failed(
    tmp_path: Path,
) -> None:
    body = {"path": "CAM03_R1/DCIM/05150001.JPG", "medium": str(MEDIUM)}
    failure = act("UploadFailure", ANNOTATOR, 1, **body)
    refused = tmp_path / "refused"
    refused.mkdir()
    with shell_in(refused) as shell:
        _arrive(shell, FakeAudience(), failure, verdict=Verdict.NOT_COUNTED)
        told_when_refused = {kind for _, kind, *_ in _told(shell)}
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), failure, failure)

        text = f'{{"medium":"{MEDIUM}","path":"CAM03_R1/DCIM/05150001.JPG"}}'
        assert NoticeKind.UPLOAD_FAILED.value not in told_when_refused
        assert _told(shell) == {
            _to(person, NoticeKind.UPLOAD_FAILED, text=text)
            for person in (ANNOTATOR, COORDINATOR_ONE, COORDINATOR_TWO)
        }


def _listed(tmp_path: Path, case: Case) -> set[Told]:
    record, audience = case
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, record)
        return _told(shell)


def test_a_cancellation_tells_the_holder_and_the_escalating_expert_why(tmp_path: Path) -> None:
    told = _listed(tmp_path, _cancellation_case())

    named = {"text": _WHY, "assignment": str(ESCALATION)}
    assert told == {
        _to(SPECIALIST, NoticeKind.ASSIGNMENT_CANCELLED, **named),
        _to(ESCALATOR, NoticeKind.ASSIGNMENT_CANCELLED, **named),
    }


def test_a_cancelled_review_batch_tells_its_holder_alone(tmp_path: Path) -> None:
    cancellation = act("Cancellation", COORDINATOR_ONE, reason=_WHY)
    closed = ClosedAssignment(ESCALATION, SPECIALIST)

    told = _listed(tmp_path, _closing_case(cancellation, closed))

    assert told == {
        _to(SPECIALIST, NoticeKind.ASSIGNMENT_CANCELLED, text=_WHY, assignment=str(ESCALATION))
    }


def test_a_reassignment_tells_the_new_person_of_her_assignment_and_the_others_of_the_old_one(
    tmp_path: Path,
) -> None:
    told = _listed(tmp_path, _reassignment_case())

    old = {"text": _WHY, "assignment": str(ESCALATION)}
    assert told == {
        _to(SPECIALIST, NoticeKind.REPLACED, **old),
        _to(ESCALATOR, NoticeKind.REPLACED, **old),
        _to(EXPERT, NoticeKind.BATCH_ASSIGNED, text=_WHY, assignment=str(_NEW_ASSIGNMENT)),
    }


def test_a_time_limit_tells_the_holder_and_the_escalating_expert_of_each_field(
    tmp_path: Path,
) -> None:
    told = _listed(tmp_path, _hand_back_case())

    assert told == {
        _to(person, NoticeKind.TIME_LIMIT_PASSED, text=_TIME_RAN_OUT, field=str(field))
        for person in (SPECIALIST, ESCALATOR)
        for field in (FIELD_ONE, FIELD_TWO)
    }


def test_a_time_limit_of_a_review_batch_tells_its_holder_and_the_coordinators(
    tmp_path: Path,
) -> None:
    hand_back = act("HandBack", COORDINATOR_ONE, reason=_TIME_RAN_OUT)
    closed = ClosedAssignment(ESCALATION, SPECIALIST)

    told = _listed(tmp_path, _closing_case(hand_back, closed))

    assert told == {
        _to(
            person,
            NoticeKind.TIME_LIMIT_PASSED,
            text=_TIME_RAN_OUT,
            assignment=str(ESCALATION),
        )
        for person in (SPECIALIST, COORDINATOR_ONE, COORDINATOR_TWO)
    }


def test_a_hand_back_of_the_holders_own_tells_nobody(tmp_path: Path) -> None:
    hand_back = act("HandBack", SPECIALIST, reason=HandBackReason.NO_TIME.value)
    closed = ClosedAssignment(ESCALATION, SPECIALIST, ESCALATOR)

    assert _listed(tmp_path, _closing_case(hand_back, closed)) == set()


def test_a_removed_role_tells_the_person_which_one(tmp_path: Path) -> None:
    told = _listed(tmp_path, _role_removed_case())

    assert told == {_to(EXPERT, NoticeKind.FOLDER_ACCESS, text='{"role":"expert"}')}


@pytest.mark.parametrize("removal_first", [True, False], ids=["removal first", "grant first"])
@pytest.mark.parametrize(
    ("given", "told"),
    [
        (partial(_role_record, removed=False, start=1), False),
        (partial(_role_record, removed=False, start=1, role=Role.SPECIALIST), True),
        (partial(_role_record, removed=False, start=1, person=ANNOTATOR), True),
        (partial(_role_record, removed=False, start=2), True),
    ],
    ids=["the same role anew", "another role", "another person", "the role given later"],
)
def test_a_removal_tells_nobody_when_a_grant_replaces_the_removed_one_at_once(
    tmp_path: Path, given: Callable[[], Record], *, told: bool, removal_first: bool
) -> None:
    records = [_role_record(removed=True), given()]

    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), *(records if removal_first else records[::-1]))
        listed = _told(shell)

    removed = _to(EXPERT, NoticeKind.FOLDER_ACCESS, text='{"role":"expert"}')
    assert listed == ({removed} if told else set())


def test_a_removal_and_its_new_grant_may_spell_their_instant_differently(tmp_path: Path) -> None:
    grant = _role_record(removed=False, start=1)
    spelled = stamp_at(1).isoformat().replace("+00:00", "Z")
    respelled = grant.model_copy(update={"body": {**grant.body, "valid_from": spelled}})

    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), _role_record(removed=True), respelled)

        assert _told(shell) == set()


def test_a_grant_handed_twice_keeps_its_one_start(tmp_path: Path) -> None:
    grant = _role_record(removed=False, start=1)

    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(), grant, grant)

        starts = shell.own.connection.execute("SELECT person, role FROM role_start").fetchall()
        assert [tuple(row) for row in starts] == [(str(EXPERT), Role.EXPERT.value)]


def test_a_role_that_is_given_tells_nobody(tmp_path: Path) -> None:
    assert _listed(tmp_path, (_role_record(removed=False), FakeAudience())) == set()


@pytest.mark.parametrize("record_type", [*_REOPENING, "BatchAssignment"])
def test_a_record_that_reopens_a_field_tells_its_authors_and_counts_it_for_each_coordinator(
    tmp_path: Path, record_type: str
) -> None:
    told = _listed(tmp_path, _reopening_case(record_type))

    assert told == {
        _to(ANNOTATOR, NoticeKind.FIELD_REOPENED, field=str(FIELD_ONE)),
        _to(EXPERT, NoticeKind.FIELD_REOPENED, field=str(FIELD_ONE)),
        _to(COORDINATOR_ONE, NoticeKind.FIELD_REOPENED, text="1"),
        _to(COORDINATOR_TWO, NoticeKind.FIELD_REOPENED, text="1"),
    }


def test_a_refused_take_that_took_a_field_out_of_final_tells_its_people_and_its_author(
    tmp_path: Path,
) -> None:
    # A take gives the answers that came before it their votes, even when it does not count (CE-7).
    take, audience = _reopening_case("BatchAssignment")
    with shell_in(tmp_path) as shell:
        _arrive(shell, audience, take, verdict=Verdict.NOT_COUNTED)

        assert _told(shell) == {
            _to(EXPERT, NoticeKind.RECORD_NOT_COUNTED, text=_REASON),
            _to(ANNOTATOR, NoticeKind.FIELD_REOPENED, field=str(FIELD_ONE)),
            _to(EXPERT, NoticeKind.FIELD_REOPENED, field=str(FIELD_ONE)),
            _to(COORDINATOR_ONE, NoticeKind.FIELD_REOPENED, text="1"),
            _to(COORDINATOR_TWO, NoticeKind.FIELD_REOPENED, text="1"),
        }


def test_one_record_that_completes_two_escalations_of_a_person_lists_two_notices(
    tmp_path: Path,
) -> None:
    record = act("ConsensusRule", COORDINATOR_ONE)
    completed = tuple(
        ClosedAssignment(assignment, SPECIALIST, ESCALATOR)
        for assignment in (ESCALATION, _NEW_ASSIGNMENT)
    )

    told = _listed(tmp_path, (record, FakeAudience(settled={record.identifier: completed})))

    assert told == {
        _to(person, NoticeKind.COMPLETED, assignment=str(assignment))
        for person in (SPECIALIST, ESCALATOR)
        for assignment in (ESCALATION, _NEW_ASSIGNMENT)
    }


@pytest.mark.parametrize(
    "record_type",
    sorted(
        {
            *_SETTLE_ONLY,
            *_REOPENING,
            "BatchAssignment",
            "Calibration",
            "Discard",
            "GiveBack",
            "Merge",
            "Reassignment",
        }
    ),
)
def test_each_record_that_can_end_a_wait_tells_of_the_settled_escalation(
    tmp_path: Path, record_type: str
) -> None:
    told = _listed(tmp_path, _settling_case(record_type))

    assert told == {
        _to(person, NoticeKind.COMPLETED, assignment=str(ESCALATION))
        for person in (SPECIALIST, ESCALATOR)
    }


def test_the_new_person_of_an_escalation_is_told_of_each_field_that_she_receives(
    tmp_path: Path,
) -> None:
    record = act("Reassignment", COORDINATOR_ONE, reason=_WHY)
    closed = ClosedAssignment(
        ESCALATION,
        SPECIALIST,
        successor=_NEW_ASSIGNMENT,
        successor_holder=EXPERT,
        successor_fields=(FIELD_ONE, FIELD_TWO),
    )
    with shell_in(tmp_path) as shell:
        _arrive(shell, FakeAudience(closed={record.identifier: closed}), record)

        assert {told for told in _told(shell) if told[1] == NoticeKind.BATCH_ASSIGNED} == {
            _to(
                EXPERT,
                NoticeKind.BATCH_ASSIGNED,
                text=_WHY,
                field=str(each),
                assignment=str(_NEW_ASSIGNMENT),
            )
            for each in (FIELD_ONE, FIELD_TWO)
        }
