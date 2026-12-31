"""When an exchange runs, sends and goes on to the media: the schedule, apart from the exchange.

A computer receives every five minutes and sends at most every fifteen, and only when its outbox
holds something. An urgent act, a request, quitting PACHA and a returning connection send at
once (D-583). Keeping the timing here and the six steps in ``exchange`` leaves each rule one
place to change (C15 of D-1066). ``URGENT_ACTS`` names each record type whose act sends at once,
so a new urgent act is one more row (C13 of D-1066).
"""

import datetime as dt
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import ActListener
from pacha.shared_kernel.enumerations import (
    PersonStatus,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.card_changes import CARD_MEDIUM, erases_medium
from pacha.synchronisation.exchange_store import ExchangeOutcome

_AT_ONCE: Final = frozenset(
    {
        SynchronisationTrigger.URGENT_ACT,
        SynchronisationTrigger.CLOSING,
        SynchronisationTrigger.CONNECTION_RETURNED,
    }
)


@dataclass(frozen=True, slots=True)
class ExchangePolicy:
    """The intervals of the exchange (D-583, D-589).

    Attributes:
        receive_every: How often the clock starts an exchange.
        send_every: How long a computer waits between two sends that the clock starts.
        request_floor: The shortest time after this computer's last send, whatever started it,
            before a person's request sends again, so that a request within the minute only
            receives.
    """

    receive_every: dt.timedelta = dt.timedelta(minutes=5)
    send_every: dt.timedelta = dt.timedelta(minutes=15)
    request_floor: dt.timedelta = dt.timedelta(minutes=1)

    def sends(self, trigger: SynchronisationTrigger, since_last_send: dt.timedelta | None) -> bool:
        """Say whether an exchange that a trigger starts sends what waits in the outbox.

        For example, at 10:10 with the last send at 9:55, a clock exchange sends, because 15
        minutes have passed; at 10:05 it only receives, with 10 minutes passed.

        Args:
            trigger: What started the exchange.
            since_last_send: The time since this computer's last send, or None before its first.

        Returns:
            True when the exchange sends.
        """
        if trigger in _AT_ONCE or since_last_send is None:
            return True
        if trigger is SynchronisationTrigger.REQUEST:
            return since_last_send >= self.request_floor
        return since_last_send >= self.send_every


class ExchangeTimer:
    """Starts a clock exchange each time the receive interval has passed.

    The core's start calls ``tick`` often, for example once a minute, and the timer starts an
    exchange only when five minutes have passed since the last one. The trusted clock gives the
    time, never the computer's own (D-371).
    """

    def __init__(
        self,
        clock: TrustedClock,
        start: Callable[[SynchronisationTrigger], None],
        policy: ExchangePolicy = ExchangePolicy(),
    ) -> None:
        """Set the timer, which has started no exchange yet.

        Args:
            clock: The trusted clock.
            start: What runs an exchange for a trigger.
            policy: The intervals.
        """
        self._clock = clock
        self._start = start
        self._policy = policy
        self._last: dt.datetime | None = None

    def tick(self) -> bool:
        """Start a clock exchange when the receive interval has passed.

        Returns:
            True when an exchange started.
        """
        now = self._clock.now()
        if self._last is not None and now - self._last < self._policy.receive_every:
            return False
        self._last = now
        self._start(SynchronisationTrigger.CLOCK)
        return True


# A module that fails to apply its records stops an exchange too. While a module keeps failing,
# each clock exchange therefore sends at once, every five minutes and not every fifteen (UC-10 V1,
# E2.1, D-583).
_CONNECTION_LOST: Final = frozenset({ExchangeOutcome.UNREACHABLE, ExchangeOutcome.STOPPED})


def clock_trigger(last: ExchangeOutcome | None) -> SynchronisationTrigger:
    """Name the trigger of an exchange that the clock starts.

    While the cloud store cannot be reached, PACHA makes no other attempt, and the next clock
    exchange is the first to find the connection back. That exchange therefore sends what waits
    at once (UC-10 V1 step 2, CE-4). For example, after a send at 10:00 and an outage at 10:05,
    the exchange of 10:10 sends, although only ten minutes have passed. An exchange that lost its
    connection after the store listed this computer's files ends stopped (UC-10 E2.1), so the
    clock exchange after it sends at once too.

    Args:
        last: How this computer's last exchange ended, or None before its first.

    Returns:
        ConnectionReturned after an exchange that could not reach the store or stopped halfway,
        and Clock otherwise.
    """
    if last in _CONNECTION_LOST:
        return SynchronisationTrigger.CONNECTION_RETURNED
    return SynchronisationTrigger.CLOCK


def carries_media(scope: SynchronisationScope, outcome: ExchangeOutcome | None) -> bool:
    """Tell whether an exchange goes on to upload the card files that wait.

    A person who asks for the records alone leaves the media for later (UC-10 V3). An exchange
    that did not reach the store uploads nothing, so an offline clock exchange lists no failed
    upload every five minutes (D-583). An exchange that ends while only the reserve is left logs
    ``full``, so no card file goes into the reserve (D-891).

    Args:
        scope: Whether the exchange carries media too, or the records only.
        outcome: How the exchange's records went, or None when it logged nothing.

    Returns:
        True for an exchange of records and media whose records went up and came down.
    """
    return scope is SynchronisationScope.RECORDS_AND_MEDIA and outcome is ExchangeOutcome.COMPLETED


def _every_record(record: Record) -> bool:
    # Every record of the row's type records the act, so the row needs no condition.
    del record
    return True


def _ends_access(record: Record) -> bool:
    # A person's record also records her other changes; only setting her inactive ends her
    # access and must reach every computer at once (UC-10 E3, D-891).
    return record.body.get("status") == PersonStatus.INACTIVE.value


def _issues_assignment(record: Record) -> bool:
    # A take, an assignment, a reassignment or an escalation issues an assignment whose record
    # supersedes nothing. Annotation's later records of the type supersede it: the first answer
    # or set-aside and the end of the batch. Those wait for the clock like the answers (D-372,
    # D-583).
    return record.superseded_record is None


def _cancels_batch(record: Record) -> bool:
    # A batch's record carries a cancel reason only when a coordinator cancels the batch or frees
    # its last sequences (Batch.cancelReason, Q1 of cancel_batch, Q5 of
    # free_unanswered_sequences). The creation of a batch carries none and waits for the clock.
    return record.body.get("cancel_reason") is not None


@dataclass(frozen=True, slots=True)
class UrgentAct:
    """An act whose records send at once, and where the design names it.

    Attributes:
        act: The act, in plain words.
        source: The use-case step, decision or contract that makes the act urgent.
        records_act: Says whether a record of the row's type records the act; every record does
            when the row names no condition.
    """

    act: str
    source: str
    records_act: Callable[[Record], bool] = _every_record

    def covers(self, record: Record) -> bool:
        """Say whether a record of this row's type records the urgent act.

        For example, the row of ``BatchAssignment`` covers a take and leaves out the record of
        the take's first answer, which supersedes the take.

        Args:
            record: A record of the row's type.

        Returns:
            True when the record meets the row's condition.
        """
        return self.records_act(record)


URGENT_ACTS: Final[Mapping[str, UrgentAct]] = MappingProxyType(
    {
        "RoleGrant": UrgentAct(
            "a change of roles, a removed role included", "UC-10 V1, UC-10 E3, D-891"
        ),
        "Person": UrgentAct(
            "setting a person inactive, which ends her access",
            "UC-10 E3, UC-36 E12, D-891",
            _ends_access,
        ),
        "BatchAssignment": UrgentAct(
            "issuing an assignment: a take, an assignment or a reassignment",
            "UC-10 V1, D-372, take_batch, assign_batch, reassign_assignment",
            _issues_assignment,
        ),
        "Escalation": UrgentAct(
            "escalating fields to a named expert or specialist, which issues an assignment",
            "UC-10 V1, D-372, UC-19 main.1, escalate_fields Q1",
            _issues_assignment,
        ),
        # The replacement of an escalation issues the new assignment in this record alone, so no
        # record of another type would send it (UC-19 E10.1).
        "Reassignment": UrgentAct(
            "replacing the person on an assignment, which issues a new one",
            "UC-10 V1, D-372, UC-07 V1, UC-19 E10.1, reassign_assignment",
        ),
        "Cancellation": UrgentAct(
            "cancelling an open assignment, alone or with its batch",
            "UC-10 V1, D-372, cancel_batch Q2, cancel_assignment",
        ),
        "AnnotationBatch": UrgentAct(
            "cancelling an annotation batch",
            "UC-10 V1, D-372, cancel_batch Q1, free_unanswered_sequences Q5",
            _cancels_batch,
        ),
        "ReviewBatch": UrgentAct(
            "cancelling a review batch",
            "UC-10 V1, D-372, cancel_batch Q1",
            _cancels_batch,
        ),
        "ConsensusRule": UrgentAct(
            "a new version of the consensus rule",
            "UC-10 V1, UC-37 main.4, update_consensus_rule B1",
        ),
        "ComputerKeyRevocation": UrgentAct("revoking a computer's key", "UC-10 E3, D-891"),
        "BlankingAct": UrgentAct("blanking a removed person's display name", "UC-10 E3, D-891"),
        "RecordBlanking": UrgentAct(
            "blanking a protected position or a restricted answer's copy", "UC-10 V8.1, D-998"
        ),
        "MessageErasure": UrgentAct("erasing a message's text", "UC-10 E3, D-957"),
        "MisplacedCopyRemoval": UrgentAct(
            "removing a misplaced copy of a record file", "UC-10 E22.1, D-970"
        ),
        "OrganisationSettings": UrgentAct(
            "a change to the organisation's settings",
            "UC-10 V1, CE-6, D-372, UC-07 V7, UC-47 V4 and V6",
        ),
        "ObservationField": UrgentAct(
            "creating, changing, restricting or deleting an observation field",
            "UC-10 V1, CE-6, D-372, UC-43",
        ),
        "FieldValue": UrgentAct(
            "adding, changing, splitting, merging or deleting a value of a list field",
            "UC-10 V1, CE-6, D-372, UC-43",
        ),
        "Species": UrgentAct(
            "adding, changing, splitting or merging a value of the species field",
            "UC-10 V1, CE-6, D-372, UC-43 V2 and V3",
        ),
        "TaxonomicGroup": UrgentAct(
            "a new class, order or family of the species list",
            "UC-10 V1, CE-6, D-372, UC-43 V2, add_field_values Q11",
        ),
        "NumberFieldSetting": UrgentAct(
            "the range and tolerance that the rule in force gives a new number field",
            "UC-10 V1, CE-6, D-372, create_observation_field Q12",
        ),
        "FieldConsensusSetting": UrgentAct(
            "the agreeing answers that the rule in force asks of a restricted field",
            "UC-10 V1, CE-6, D-372, restrict_observation_field Q2",
        ),
        "SpeciesConsensusSetting": UrgentAct(
            "the threat categories and sensitive mark of a species from a split or a merge",
            "UC-10 V1, CE-6, D-946, split_value Q13, merge_values Q13",
        ),
        "Calibration": UrgentAct(
            "accepting a calibration, or returning to an earlier one", "UC-47 main.4"
        ),
        CARD_MEDIUM: UrgentAct(
            "erasing a medium's file with «Borrar el archivo»",
            "UC-10 V7.2, D-956, change_file_state Q1",
            erases_medium,
        ),
    }
)
"""The record types whose acts send at once, each with the act and where the design names it.

Every assignment is a batch assignment or an escalation (Assignment's generalisation G3 in the
conceptual model), so both kinds have a row. An escalation to nobody issues no assignment and
writes no ``Escalation`` record (escalate_fields Q1, UC-19 V1), so its messages wait for the clock.

A cancelled batch sends at once even when no assignment is open, since its batch record is then
its only record (UC-10 V1, D-372). The two batch rows read the body field ``cancel_reason``, the
attribute Batch.cancelReason. Task A10 (#158), which builds ``cancel_batch`` and
``free_unanswered_sequences``, writes that field only on the record that cancels. Both contracts
give that record the abstract type ``Batch``, and Annotation's ``Batch`` says that every batch is
an annotation batch or a review batch. The table ``HANDLERS`` of Annotation's subscriber reacts
to ``AnnotationBatch`` and ``ReviewBatch`` and to no ``Batch``, so a record of type ``Batch``
would reach no handler. Annotation therefore writes the record under the batch's own type.

Every configuration change is urgent (UC-10 V1, D-372): a change to the organisation's settings,
the consensus rule, the observation fields, the threat categories or the sensitive species (CE-6,
D-946). An expert's proposal of a threat category changes none of them, so
``ThreatCategoryProposal`` has no row."""


class UrgentActs(ActListener):
    """Notes that an urgent act was saved, so that the core starts an exchange right after it.

    The bus tells this listener of each act's records; the core asks ``take`` once the call that
    made the act has returned (D-565, D-583).
    """

    def __init__(self, table: Mapping[str, UrgentAct] = URGENT_ACTS) -> None:
        """Start with no urgent act owed.

        Args:
            table: The urgent acts by record type.
        """
        self._table = table
        self._owed = False

    @property
    def owed(self) -> bool:
        """Whether an urgent act was saved since the last ``take``."""
        return self._owed

    def saved(self, records: Sequence[Record]) -> None:
        """Note the act when any of its records is urgent.

        An act that is not urgent leaves an urgent act owed, since only ``take`` forgets it. For
        example, an answer saved before the exchange of a role grant runs keeps that exchange.

        Args:
            records: The records of one act.
        """
        for record in records:
            row = self._table.get(record.type)
            if row is not None and row.covers(record):
                self._owed = True

    def take(self) -> bool:
        """Say whether an urgent act waits for its exchange, and forget it.

        Returns:
            True once for any number of urgent acts saved since the last call.
        """
        owed, self._owed = self._owed, False
        return owed
