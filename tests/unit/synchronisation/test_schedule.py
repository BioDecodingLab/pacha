"""The schedule decides when an exchange runs and when it sends, apart from the exchange (D-583).

Each rule has its classes and its boundary: the clock sends from 15 minutes on, a request from one
minute on, and an urgent act, a closing and a returning connection always. The table of urgent acts
names each record type whose act sends at once (UC-10 V1 and E3, D-565).
"""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.annotation.domain import AnnotationBatch, Assignment, Batch, ReviewBatch
from pacha.annotation.subscriber import HANDLERS
from pacha.shared_kernel.enumerations import FileState, PersonStatus, SynchronisationTrigger
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.schedule import (
    URGENT_ACTS,
    ExchangePolicy,
    ExchangeTimer,
    UrgentActs,
    clock_trigger,
)
from tests.support.clock import FakeClock
from tests.support.records import sample_record

POLICY = ExchangePolicy()
MINUTE = dt.timedelta(minutes=1)
AT_ONCE = [
    SynchronisationTrigger.URGENT_ACT,
    SynchronisationTrigger.CLOSING,
    SynchronisationTrigger.CONNECTION_RETURNED,
]


@pytest.mark.parametrize(("minutes", "sends"), [(0, False), (14, False), (15, True), (16, True)])
def test_the_clock_sends_from_fifteen_minutes_after_the_last_send(
    minutes: int, *, sends: bool
) -> None:
    assert POLICY.sends(SynchronisationTrigger.CLOCK, minutes * MINUTE) is sends


@pytest.mark.parametrize(("seconds", "sends"), [(0, False), (59, False), (60, True), (61, True)])
def test_a_request_sends_from_one_minute_after_the_last_send(seconds: int, *, sends: bool) -> None:
    since = dt.timedelta(seconds=seconds)

    assert POLICY.sends(SynchronisationTrigger.REQUEST, since) is sends


@pytest.mark.parametrize("trigger", AT_ONCE)
def test_an_urgent_act_a_closing_and_a_returning_connection_send_at_once(
    trigger: SynchronisationTrigger,
) -> None:
    assert POLICY.sends(trigger, dt.timedelta(0)) is True


@pytest.mark.parametrize("trigger", list(SynchronisationTrigger))
def test_a_computer_that_never_sent_sends(trigger: SynchronisationTrigger) -> None:
    assert POLICY.sends(trigger, None) is True


@given(
    trigger=st.sampled_from(list(SynchronisationTrigger)),
    seconds=st.integers(min_value=0, max_value=10_000),
)
def test_waiting_longer_never_turns_a_send_into_a_wait(
    trigger: SynchronisationTrigger, seconds: int
) -> None:
    sooner = dt.timedelta(seconds=seconds)

    assert POLICY.sends(trigger, sooner) <= POLICY.sends(trigger, sooner + MINUTE)


def test_the_timer_starts_a_clock_exchange_every_five_minutes() -> None:
    clock = FakeClock()
    started: list[SynchronisationTrigger] = []
    timer = ExchangeTimer(clock, started.append)

    ticks = []
    for _ in range(11):
        ticks.append(timer.tick())
        clock.advance(MINUTE)

    assert ticks == [True, False, False, False, False, True, False, False, False, False, True]
    assert started == [SynchronisationTrigger.CLOCK] * 3


@pytest.mark.parametrize(
    ("last", "trigger"),
    [
        (None, SynchronisationTrigger.CLOCK),
        (ExchangeOutcome.COMPLETED, SynchronisationTrigger.CLOCK),
        (ExchangeOutcome.REFUSED, SynchronisationTrigger.CLOCK),
        (ExchangeOutcome.FULL, SynchronisationTrigger.CLOCK),
        (ExchangeOutcome.STOPPED, SynchronisationTrigger.CONNECTION_RETURNED),
        (ExchangeOutcome.UNREACHABLE, SynchronisationTrigger.CONNECTION_RETURNED),
    ],
)
def test_only_the_clock_exchange_after_an_outage_finds_the_connection_back(
    last: ExchangeOutcome | None, trigger: SynchronisationTrigger
) -> None:
    assert clock_trigger(last) is trigger


def test_the_clock_exchange_after_an_outage_sends_ten_minutes_after_the_last_send() -> None:
    trigger = clock_trigger(ExchangeOutcome.UNREACHABLE)

    assert POLICY.sends(trigger, 10 * MINUTE) is True
    assert POLICY.sends(clock_trigger(ExchangeOutcome.COMPLETED), 10 * MINUTE) is False


# The record types that the design's contracts give each urgent act (UC-10 V1 and E3).
URGENT_TYPES = [
    "RoleGrant",
    "BatchAssignment",
    "Escalation",
    "Reassignment",
    "Cancellation",
    "ConsensusRule",
    "ComputerKeyRevocation",
    "BlankingAct",
    "RecordBlanking",
    "MessageErasure",
    "MisplacedCopyRemoval",
]

# The record types by which the contracts change the configuration: the organisation's settings,
# the consensus rule, the observation fields, the threat categories and the sensitive species
# (CE-6, D-946). Every configuration change sends at once (UC-10 V1, D-372). A calibration sends
# at once too (UC-47 main step 4).
CONFIGURATION_TYPES = [
    "OrganisationSettings",
    "ObservationField",
    "FieldValue",
    "Species",
    "TaxonomicGroup",
    "NumberFieldSetting",
    "FieldConsensusSetting",
    "SpeciesConsensusSetting",
    "Calibration",
]


def _record(record_type: str, **body: JsonValue) -> Record:
    return sample_record(record_type=record_type).model_copy(update={"body": body})


# A batch's record is urgent only when it carries the batch's cancel reason (UC-10 V1, D-372).
BATCH_TYPES = ["AnnotationBatch", "ReviewBatch"]

# The record of a take that one of Annotation's changes supersedes (D-580).
TAKE = RecordId(uuid.UUID("01900000-0000-7000-8000-000000000001"))

# The record of an escalation that its first answer or set-aside supersedes (D-580).
ESCALATION = RecordId(uuid.UUID("01900000-0000-7000-8000-000000000002"))


def test_the_table_holds_the_urgent_acts_that_the_design_names() -> None:
    assert sorted(URGENT_ACTS) == sorted(
        [*URGENT_TYPES, *CONFIGURATION_TYPES, *BATCH_TYPES, "CardMedium", "Person"]
    )
    assert all(row.act and row.source for row in URGENT_ACTS.values())


@pytest.mark.parametrize("urgent_first", [True, False], ids=["before an answer", "after an answer"])
@pytest.mark.parametrize("record_type", [*URGENT_TYPES, *CONFIGURATION_TYPES])
def test_every_record_of_an_urgent_type_owes_an_exchange(
    record_type: str, *, urgent_first: bool
) -> None:
    # An act owes its exchange whatever the place of its urgent record among its records.
    urgent = UrgentActs()
    records = [_record(record_type), _record("Answer")]

    urgent.saved(records if urgent_first else records[::-1])

    assert urgent.owed is True
    assert urgent.take() is True


def test_a_role_grant_owes_an_exchange_although_the_person_record_after_it_waits() -> None:
    # Granting a role with its taxonomic groups writes the grant first and then a Person record
    # that changes no status (Person.apply), and a role change sends at once (UC-10 V1, D-372).
    urgent = UrgentActs()
    groups: list[JsonValue] = ["01900000-0000-7000-8000-0000000000a1"]

    urgent.saved([_record("RoleGrant"), _record("Person", specialties=groups, status=None)])

    assert urgent.take() is True


def test_an_act_that_waits_for_the_clock_keeps_an_earlier_urgent_act_owed() -> None:
    # The core's thread queues the urgent act's exchange behind the calls that already wait, so
    # an answer saved before that exchange runs must leave it owed (D-583).
    urgent = UrgentActs()
    urgent.saved([_record("RoleGrant")])
    urgent.saved([_record("Answer")])

    owed = urgent.take()

    assert owed is True


@pytest.mark.parametrize(
    ("status", "owed"), [(PersonStatus.INACTIVE.value, True), (PersonStatus.ACTIVE.value, False)]
)
def test_a_person_record_is_urgent_only_when_it_sets_her_inactive(
    status: str, *, owed: bool
) -> None:
    urgent = UrgentActs()

    urgent.saved([_record("Person", status=status, display_name="Invented")])

    assert urgent.take() is owed


@pytest.mark.parametrize(
    ("body", "owed"),
    [
        ({"file_state": FileState.ERASED.value}, True),
        ({"file_state": FileState.IN_THE_RECYCLE_BIN.value}, False),
        ({"file_state": FileState.ERASED.value, "act": "send_sequence_to_repair"}, False),
    ],
    ids=["an erasure", "a change to «Papelera»", "a repair that names an erased file"],
)
def test_a_medium_s_record_is_urgent_only_when_it_erases_the_file(
    body: dict[str, JsonValue], *, owed: bool
) -> None:
    urgent = UrgentActs()

    urgent.saved([_record("CardMedium", **body)])

    assert urgent.take() is owed


@pytest.mark.parametrize(
    "change",
    [
        {"assignment": str(TAKE), "opened_at": "2030-01-07T09:31:00Z", "completed_at": None},
        {
            "assignment": str(TAKE),
            "opened_at": "2030-01-07T09:31:00Z",
            "completed_at": "2030-01-07T11:00:00Z",
        },
    ],
    ids=["first answer or set-aside sequence", "end of the batch"],
)
def test_a_change_that_supersedes_a_take_waits_for_the_clock(change: dict[str, JsonValue]) -> None:
    # The first answer, the first sequence set aside and the end of a batch rewrite the take's
    # record; only the take, the assignment and the reassignment issue one (D-372, D-583).
    urgent = UrgentActs()
    change_record = _record("BatchAssignment", **change).model_copy(
        update={"superseded_record": TAKE}
    )

    urgent.saved([_record("Answer"), change_record])

    assert urgent.take() is False


def test_a_take_that_supersedes_nothing_owes_an_exchange() -> None:
    urgent = UrgentActs()
    take = _record("BatchAssignment", assignment=str(TAKE), opened_at=None, completed_at=None)

    urgent.saved([take])

    assert urgent.take() is True


@pytest.mark.parametrize(
    ("superseded", "owed"),
    [(None, True), (ESCALATION, False)],
    ids=["escalation issued", "first answer or set-aside of the escalated field"],
)
def test_an_escalation_is_urgent_only_when_its_record_issues_it(
    superseded: RecordId | None, *, owed: bool
) -> None:
    # Escalating to a named person issues an assignment, which sends at once (escalate_fields Q1,
    # UC-10 V1). The expert's first answer or set-aside rewrites that record and waits (D-372).
    urgent = UrgentActs()
    escalation = _record("Escalation").model_copy(update={"superseded_record": superseded})

    urgent.saved([_record("Message"), escalation])

    assert urgent.take() is owed


def test_the_table_has_a_row_for_every_kind_of_assignment() -> None:
    # Every assignment is a batch assignment or an escalation (the model's generalisation G3), and
    # UC-10 V1 sends each assignment at once. The contracts name each kind's record type after its
    # class (take_batch, escalate_fields), so a new kind of assignment must reach the table too.
    kinds = {kind.__name__ for kind in Assignment.__subclasses__()}

    assert kinds == {"BatchAssignment", "Escalation"}
    assert kinds <= set(URGENT_ACTS)
    assert "Assignment" not in URGENT_ACTS


@pytest.mark.parametrize("record_type", BATCH_TYPES)
@pytest.mark.parametrize(("cancel_reason", "owed"), [("the survey was wrong", True), (None, False)])
def test_a_batch_record_is_urgent_only_when_it_carries_a_cancel_reason(
    record_type: str, cancel_reason: str | None, *, owed: bool
) -> None:
    # A batch cancelled while no assignment is open writes only its own record, so the record's
    # cancel reason alone sends it at once (cancel_batch Q1, free_unanswered_sequences Q5).
    urgent = UrgentActs()

    urgent.saved([_record(record_type, code="B-007", cancel_reason=cancel_reason)])

    assert urgent.take() is owed


def test_the_batch_rows_name_the_types_under_which_annotation_writes_a_batch() -> None:
    # The contracts give a cancelled batch's record the abstract type Batch (cancel_batch Q1,
    # free_unanswered_sequences Q5). Annotation's subscriber reacts only to the two kinds' own
    # types, so a new kind of batch, a renamed one or a handler of Batch must reach the table too.
    kinds = set(Batch.__subclasses__())
    kind_types = sorted([AnnotationBatch.record_type, ReviewBatch.record_type])

    assert kinds == {AnnotationBatch, ReviewBatch}
    assert sorted(BATCH_TYPES) == kind_types
    assert sorted(set(kind_types) & set(HANDLERS)) == kind_types
    assert "Batch" not in HANDLERS
    assert "Batch" not in URGENT_ACTS


def test_a_new_batch_waits_for_the_clock() -> None:
    urgent = UrgentActs()

    urgent.saved([_record("AnnotationBatch", code="B-007", blind=False)])

    assert urgent.take() is False


def test_answers_flags_and_messages_wait_for_the_clock() -> None:
    urgent = UrgentActs()

    urgent.saved([_record("Answer"), _record("Flag"), _record("Message")])

    assert urgent.owed is False
    assert urgent.take() is False


def test_an_experts_proposal_of_a_threat_category_waits_for_the_clock() -> None:
    # The proposal changes no configuration until a coordinator accepts it into a new version of
    # the consensus rule, and that version sends at once (D-946, UC-37 V3).
    urgent = UrgentActs()

    urgent.saved([_record("ThreatCategoryProposal")])

    assert urgent.take() is False


def test_one_exchange_serves_every_urgent_act_saved_before_it() -> None:
    urgent = UrgentActs()
    urgent.saved([_record("Cancellation")])
    urgent.saved([_record("BatchAssignment")])

    first, second = urgent.take(), urgent.take()

    assert (first, second) == (True, False)
