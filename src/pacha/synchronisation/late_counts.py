"""The refused acts that a coordinator's decision counts, as every computer derives them (CE-7).

The arrival check refuses an act whose author's access or role had ended when it arrived. A
coordinator may later count it with a ``LateActsDecision``, and the act then counts from the
arrival of that decision (D-370). A decision that arrives before an act that it names waits for
that act, which counts from its own arrival. Two decisions may name one act, and the act counts
from the first, so every computer derives one arrival from the same records, whatever order it
downloaded them in (D-694).

The table ``late_count`` holds each such act with the instant from which it counts, the decision
that counts it and the reason of its refusal. The ``record`` row of the act reads as counted while
the table holds it, and keeps its own arrival, so every reader of the verdicts sees one state. The
history leaves the act's own place vacant and lists the act again at the instant from which it
counts (``exchange_store.ArrivalHistory``). Each module therefore hears a counted act once, as if
the act had arrived with the decision, and no handler has to take a refusal back (C52 of D-1079).
The history marks it ``counted_by_decision``, since a module may refuse the same act for a reason
of its own. The decision also tells since which exchange the act counts on this computer, so the
report of that exchange lists what the act changed (``ExchangeLogView.that_counted``, D-1114).

The arrival check judges each act at its own arrival. A pass of the check therefore starts with
``refuse_again``, which gives the refusals back, and ends with ``count_decided``.
"""

import heapq
import sqlite3
from collections import defaultdict
from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.enumerations import LateActsChoice
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.records import LATE_ACTS_DECISION

_REFUSE_AGAIN: Final = (
    "UPDATE record SET verdict = ?,"
    " reason = (SELECT reason FROM late_count WHERE late_count.id = record.id)"
    " WHERE verdict = ? AND id IN (SELECT id FROM late_count)"
)
_COUNTED: Final = "SELECT id, counted_from FROM late_count"
_LATE: Final = (
    "SELECT record.id, record.arrived_at FROM refused_act JOIN record ON record.id = refused_act.id"
    " WHERE refused_act.coordinator_may_count = 1"
)
# A decision whose own author lost her role counts only once another decision counts it, so the
# refused ones come too, and _counted_from tells which of them count.
_NAMED_TO_COUNT: Final = (
    "SELECT decision.id, decision.arrived_at, decision.verdict = ?1, named.value"
    " FROM record AS decision, json_each(decision.body, '$.records') AS named"
    " WHERE decision.type = ?2 AND json_extract(decision.body, '$.choice') = ?3"
)
_KEEP: Final = (
    "INSERT INTO late_count (id, counted_from, decision, reason)"
    " SELECT id, ?2, ?3, reason FROM record WHERE id = ?1"
)
_COUNT: Final = (
    "UPDATE record SET verdict = ?, reason = NULL WHERE id IN (SELECT id FROM late_count)"
)
# A lost or moved count takes one arrival away from every later count of the history, so one vacated
# place would leave that count where it was, and no module would replay. Two raise it (C52 of
# D-1079). An act that left with its file has no record, and the withdrawal counts its arrivals. A
# count that only moves needs the two places in no case known today: the file that moved it, by
# landing or by leaving, raises the later counts already. The same rule serves both cases.
_VACATE_TWICE: Final = (
    "INSERT INTO vacated_place (arrived_at, identifier) SELECT record.arrived_at, record.id"
    " FROM record, (SELECT 1 UNION ALL SELECT 2) WHERE record.id = ?"
)


@dataclass(frozen=True, slots=True)
class LateCount:
    """From when a late act counts, and by which decision.

    Attributes:
        since: The instant, as the text that the file holds.
        decision: The identifier of the decision.
    """

    since: str
    decision: str


def refuse_again(connection: sqlite3.Connection) -> None:
    """Give each late act the refusal of its own arrival back, before the arrival check reads it.

    Args:
        connection: The module's own file, inside the transaction that ends with
            ``count_decided``.
    """
    connection.execute(_REFUSE_AGAIN, (Verdict.NOT_COUNTED.value, Verdict.COUNTS.value))


def count_decided(connection: sqlite3.Connection) -> None:
    """Count the late acts that the coordinators' decisions name, and make the modules replay.

    A module that went past an act has to hear it again, or to forget it when its decision no
    longer counts. Each change therefore vacates the act's own place, which raises the count that
    every subscriber compares (C52 of D-1079).

    Args:
        connection: The module's own file, inside a transaction, with the refusals given back.
    """
    before = _counted(connection)
    late = {str(act): str(arrived) for act, arrived in connection.execute(_LATE)}
    counting: dict[str, str] = {}
    named: defaultdict[str, set[str]] = defaultdict(set)
    for decision, arrived, counts, act in connection.execute(
        _NAMED_TO_COUNT, (Verdict.COUNTS.value, LATE_ACTS_DECISION, LateActsChoice.COUNT.value)
    ):
        named[str(decision)].add(str(act))
        if counts:
            counting[str(decision)] = str(arrived)
    connection.execute("DELETE FROM late_count")
    counted = counted_from(counting, named, late)
    connection.executemany(
        _KEEP, [(act, count.since, count.decision) for act, count in sorted(counted.items())]
    )
    connection.execute(_COUNT, (Verdict.COUNTS.value,))
    after = _counted(connection)
    changed = sorted(
        act for act in before.keys() | after.keys() if before.get(act) != after.get(act)
    )
    connection.executemany(_VACATE_TWICE, [(act,) for act in changed])


def counted_from(
    counting: Mapping[str, str], named: Mapping[str, AbstractSet[str]], late: Mapping[str, str]
) -> dict[str, LateCount]:
    """Give the instant from which each late act counts, and the decision that counts it.

    The decisions are read in the order from which they count. The first one that names an act
    therefore counts it. An act that is itself a decision then joins the decisions still to read.

    Args:
        counting: The decisions that the arrival check counted, each with its arrival.
        named: The acts that each decision to count names, for the refused decisions too.
        late: The refused acts that a coordinator may count, each with its arrival.

    Returns:
        Each act that a counted decision names, with the later of the two arrivals. The instants
        are the texts that the file holds, which sort as the instants do.
    """
    counted: dict[str, LateCount] = {}
    waiting = [(since, decision) for decision, since in counting.items()]
    heapq.heapify(waiting)
    while waiting:
        since, decision = heapq.heappop(waiting)
        for act in named[decision] & (late.keys() - counted.keys()):
            counted[act] = LateCount(max(since, late[act]), decision)
            if act in named:
                heapq.heappush(waiting, (counted[act].since, act))
    return counted


def _counted(connection: sqlite3.Connection) -> dict[str, str]:
    return {str(act): str(since) for act, since in connection.execute(_COUNTED)}
