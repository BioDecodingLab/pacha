"""The contract bindings of the fourteen partition queries of UC-06.

A binding arranges the state of each clause in a world and reads each clause back
(tests/contracts/operations/contract.py). One world serves the fourteen queries: a station with
one deployment and six sequences on one card, two observation fields (an open one and one kept to
the coordinators) and two coordinators. Each query arranges what its result shows on top of it,
and a query that reads only must leave the module's file and the fakes as it found them.
"""

import dataclasses
import hashlib
import json
import uuid
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import (
    BatchChangeResult,
    BatchSizeRange,
    BatchSummary,
    HeldSequences,
    LockConflict,
    PartitionProposal,
    PartitionRequest,
    PartitionScope,
    ProposalAdjustment,
    ReviewReminder,
)
from pacha.shared_kernel.enumerations import (
    AdjustmentKind,
    BatchKind,
    FieldReaders,
    FieldRefusalReason,
    FieldState,
    LeftOutReason,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import BatchId, PartitionLockId, PersonId, SequenceId
from pacha.shared_kernel.records import new_record_id
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.partition_data import (
    add_card,
    field_id,
    give_restricted_and_open_fields,
    give_state,
    hold,
    person,
    request_of,
    station,
)

_STATION: Final = "KUY03"
_DEPLOYMENT: Final = "KUY03A"
_SIX: Final = 6


@dataclass
class QueryState:  # pylint: disable=too-many-instance-attributes  # One call's state.
    """The arranged state of one query's contract world.

    Attributes:
        world: The wired module.
        coordinator: The coordinator who asks.
        rival: The other coordinator.
        people: The people who exist in the organisation.
        sequences: The six sequences of the station, in order.
        lock: The coordinator's lock identifier.
        request: The request of the partition queries.
        extra: What an operation's arrangement keeps for reading its result, by name.
    """

    world: PartitionWorld
    coordinator: PersonId = field(default_factory=lambda: person("Alma"))
    rival: PersonId = field(default_factory=lambda: person("Bruna"))
    people: set[PersonId] = field(default_factory=set)
    sequences: list[SequenceId] = field(default_factory=list)
    lock: PartitionLockId = field(init=False)
    request: PartitionRequest = field(init=False)
    extra: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Describe the station, give the fields and invent the request."""
        self.people = {self.coordinator, self.rival}
        self.sequences = add_card(
            self.world,
            card="KUY03_R1",
            station_code=_STATION,
            deployment_code=_DEPLOYMENT,
            count=_SIX,
            per_day=2,
            confidence=0.9,
        )
        species, _nest = give_restricted_and_open_fields(self.world)
        self.lock = PartitionLockId(new_record_id(self.world.clock.now()))
        self.request = request_of(self.scope, frozenset({species}))

    @property
    def scope(self) -> PartitionScope:
        """The level of the station."""
        return station_scope(station(_STATION))

    def snapshot(self) -> bytes:
        """Digest the module's file and what the fakes kept."""
        kept = json.dumps(
            [
                sorted(f"{lock}@{at}" for lock, at in self.world.heartbeats.marks.items()),
                [f"{who}:{lock}" for who, lock in self.world.work.dropped],
                sorted(
                    f"{who}:{kind}:{size}" for (who, kind), size in self.world.work.sizes.items()
                ),
                len(self.world.outbox.appended),
            ]
        )
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(kept.encode())
        return digest.digest()

    def lock_and_propose(self) -> PartitionProposal:
        """Lock the station for the coordinator and read the proposal."""
        service = self.world.service
        service.lock_partition(self.coordinator, self.lock, self.scope)
        return service.get_partition_proposal(self.coordinator, self.lock, self.request)

    def accept(self) -> None:
        """Lock, propose and accept the proposal, which ends the lock."""
        proposal = self.lock_and_propose()
        self.world.service.accept_partition(
            self.coordinator, self.lock, list(proposal.batches), self.request.batch_size
        )


Arrange = Callable[[QueryState, Clause], dict[str, object]]
Read = Callable[[QueryState, object], bool]


def _who(state: QueryState) -> dict[str, object]:
    return {"coordinator": state.coordinator}


def _arrange_adjusted(state: QueryState, clause: Clause) -> dict[str, object]:
    del clause
    state.request = state.request.model_copy(update={"batch_size": 3})
    proposal = state.lock_and_propose()
    keys = tuple(p.key for p in proposal.batches)
    adjustment = ProposalAdjustment(
        kind=AdjustmentKind.MERGE,
        batches=keys,
        sequences=(),
        difficulty=None,
        warning_confirmed=False,
    )
    state.extra["merged"] = len(proposal.batches)
    return {**_who(state), "proposal": proposal, "adjustment": adjustment}


def _read_adjusted(state: QueryState, result: object) -> bool:
    return (
        isinstance(result, PartitionProposal)
        and state.extra["merged"] == 2
        and [len(p.sequences) for p in result.batches] == [_SIX]
        and set(result.batches[0].sequences) == set(state.sequences)
    )


def _arrange_range(state: QueryState, clause: Clause) -> dict[str, object]:
    del clause
    return {**_who(state), "scope": state.scope}


def _read_range(state: QueryState, result: object) -> bool:
    return result == BatchSizeRange(min=1, max=len(state.sequences))


def _arrange_held(state: QueryState, clause: Clause) -> dict[str, object]:
    del clause
    species = field_id("Especie")
    state.extra["batch"] = hold(
        state.world, state.rival, tuple(state.sequences[:2]), frozenset({species}), name="held"
    )
    return {**_who(state), "request": state.request}


def _read_held(state: QueryState, result: object) -> bool:
    return (
        isinstance(result, HeldSequences)
        and result.count == 2
        and [b.batch for b in result.batches] == [state.extra["batch"]]
        and result.batches[0].sequences == 2
    )


def _arrange_last_size(state: QueryState, clause: Clause) -> dict[str, object]:
    del clause
    state.world.work.keep_batch_size(state.coordinator, BatchKind.ANNOTATION, 60)
    return {**_who(state), "kind": BatchKind.ANNOTATION}


def _read_last_size(_state: QueryState, result: object) -> bool:
    return result == 60


def _arrange_conflict(state: QueryState, clause: Clause) -> dict[str, object]:
    del clause
    state.world.service.lock_partition(
        state.rival, PartitionLockId(new_record_id(state.world.clock.now())), state.scope
    )
    return {**_who(state), "scope": state.scope}


def _read_conflict(state: QueryState, result: object) -> bool:
    return result == LockConflict(
        holder=state.rival,
        since=state.world.clock.current,
        asked_for=state.scope,
        asked_fields=frozenset(),
        shared_levels=(state.scope,),
    )


def _arrange_proposal(state: QueryState, clause: Clause) -> dict[str, object]:
    del clause
    state.world.service.lock_partition(state.coordinator, state.lock, state.scope)
    return {**_who(state), "lock": state.lock, "request": state.request}


def _read_proposal(_state: QueryState, result: object) -> bool:
    return (
        isinstance(result, PartitionProposal)
        and result.sequences_entering == _SIX
        and [len(p.sequences) for p in result.batches] == [4, 2]
        and not result.left_out
        and result.model_unproven is False
    )


def _arrange_accepted(state: QueryState, clause: Clause) -> dict[str, object]:
    del clause
    state.accept()
    return {**_who(state), "lock": state.lock}


def _read_result(_state: QueryState, result: object) -> bool:
    return (
        isinstance(result, BatchChangeResult)
        and result.counted
        and sorted(b.sequences for b in result.batches) == [2, 4]
        and result.sequences_freed == 0
    )


def _read_created(_state: QueryState, result: object) -> bool:
    return (
        isinstance(result, list)
        and all(isinstance(b, BatchSummary) for b in result)
        and sorted(b.sequences for b in result) == [2, 4]
    )


def _arrange_reopened(state: QueryState, clause: Clause) -> dict[str, object]:
    del clause
    return _who(state)


def _read_reopened(_state: QueryState, result: object) -> bool:
    return result is None


def _arrange_review(state: QueryState, clause: Clause) -> dict[str, object]:
    del clause
    count_field = field_id("Cuenta")
    state.world.give_field(count_field, FieldReaders.EVERY_MEMBER)
    for number in range(51):
        give_state(
            state.world,
            SequenceId(uuid.uuid5(uuid.NAMESPACE_URL, f"waiting-{number}")),
            count_field,
            FieldState.OPEN,
            waiting=True,
            entered=state.world.clock.now(),
        )
    return _who(state)


def _read_review(_state: QueryState, result: object) -> bool:
    return isinstance(result, ReviewReminder) and result.fields_waiting == 51


def _arrange_askable(state: QueryState, clause: Clause) -> dict[str, object]:
    if clause.identifier == "X1":
        # No sequence of the level exists, so nothing can enter a batch (UC-06 E1).
        empty = station_scope(station("KUY99"))
        state.world.cover(empty)
        return {**_who(state), "scope": empty}
    return {**_who(state), "scope": state.scope}


def _read_askable(_state: QueryState, result: object) -> bool:
    assert isinstance(result, list)
    by_field = {a.field: a for a in result}
    species, nest = field_id("Especie"), field_id("Nido")
    return (
        by_field[species].refusal is None
        and by_field[species].final_in == 0
        and by_field[nest].refusal is FieldRefusalReason.RESTRICTED
    )


def _arrange_left_out(state: QueryState, clause: Clause) -> dict[str, object]:
    del clause
    species = field_id("Especie")
    hold(state.world, state.rival, tuple(state.sequences[:2]), frozenset({species}), name="held")
    gone = state.world.reads.facts[state.sequences[2]]
    state.world.reads.facts[gone.sequence] = dataclasses.replace(gone, withdrawn=True)
    return {**_who(state), "request": state.request}


def _read_left_out(_state: QueryState, result: object) -> bool:
    assert isinstance(result, list)
    counts = {g.reason: g.count for g in result}
    return counts == {LeftOutReason.HELD_BY_OPEN_BATCH: 2, LeftOutReason.WITHDRAWN: 1}


def _arrange_scope_locks(state: QueryState, clause: Clause) -> dict[str, object]:
    return _arrange_conflict(state, clause)


def _read_scope_locks(state: QueryState, result: object) -> bool:
    return isinstance(result, list) and len(result) == 1 and _read_conflict(state, result[0])


def _arrange_waiting(state: QueryState, clause: Clause) -> dict[str, object]:
    del clause
    state.accept()
    return {**_who(state), "batch": _first_batch(state)}


def _first_batch(state: QueryState) -> BatchId:
    """Find the batch that holds most sequences, the one of four."""
    big = state.world.rows(
        "SELECT a.id FROM annotation_batch a JOIN batch_membership m ON m.batch = a.id"
        " GROUP BY a.id ORDER BY count(*) DESC"
    )
    return BatchId(uuid.UUID(str(big[0][0])))


def _read_waiting(_state: QueryState, result: object) -> bool:
    assert isinstance(result, list)
    return len(result) == 4 and all(w.waiting_fields == {field_id("Especie")} for w in result)


_QUERIES: Final[dict[str, tuple[Arrange, Read]]] = {
    "get_adjusted_proposal": (_arrange_adjusted, _read_adjusted),
    "get_batch_size_range": (_arrange_range, _read_range),
    "get_held_sequences": (_arrange_held, _read_held),
    "get_last_batch_size": (_arrange_last_size, _read_last_size),
    "get_lock_conflict": (_arrange_conflict, _read_conflict),
    "get_partition_proposal": (_arrange_proposal, _read_proposal),
    "get_partition_result": (_arrange_accepted, _read_result),
    "get_reopened_fields_reminder": (_arrange_reopened, _read_reopened),
    "get_review_reminder": (_arrange_review, _read_review),
    "list_askable_fields": (_arrange_askable, _read_askable),
    "list_created_batches": (_arrange_accepted, _read_created),
    "list_left_out_groups": (_arrange_left_out, _read_left_out),
    "list_scope_locks": (_arrange_scope_locks, _read_scope_locks),
    "list_waiting_sequences": (_arrange_waiting, _read_waiting),
}


@dataclass
class QueryBinding:
    """The contract binding of one partition query."""

    operation: str
    state: QueryState
    arguments: dict[str, object] = field(default_factory=dict)

    @classmethod
    def opening(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the function that opens a world for one query of the contract tests."""

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as opened:
                yield cls(operation, QueryState(opened))

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the clause on the shared station, with what the query shows on top."""
        self.arguments = _QUERIES[self.operation][0](self.state, clause)
        return Call(self.state.world.service, self.arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition of the arranged call before it is made."""
        arguments = call.arguments
        found = precondition.param
        if found == "coordinator":
            return arguments["coordinator"] in self.state.people
        if found == "lock":
            lock = str(arguments["lock"])
            return bool(
                self.state.world.rows(
                    "SELECT 1 FROM partition_lock WHERE id = ? AND holder = ? UNION ALL"
                    " SELECT 1 FROM removal_record WHERE removed = ?",
                    lock,
                    str(self.state.coordinator),
                    lock,
                )
            )
        if found == "batch":
            return bool(
                self.state.world.rows("SELECT 1 FROM batch WHERE id = ?", str(arguments["batch"]))
            )
        if found in {"scope", "request"}:
            wanted = arguments[found]
            fields: Collection[object] = getattr(wanted, "fields", frozenset())
            return all(
                self.state.world.rows("SELECT 1 FROM observation_field WHERE id = ?", str(f))
                for f in fields
            ) and (getattr(wanted, "survey", None) is None)
        return self._complementary(precondition, arguments)

    def _complementary(self, precondition: Clause, arguments: Mapping[str, object]) -> bool:
        """Read a precondition on the proposal, the adjustment or the state of the locks."""
        found = precondition.identifier
        if self.operation == "get_adjusted_proposal":
            proposal, adjustment = arguments["proposal"], arguments["adjustment"]
            assert isinstance(proposal, PartitionProposal)
            assert isinstance(adjustment, ProposalAdjustment)
            keys = {p.key for p in proposal.batches}
            if found == "P2":
                return all(
                    self.state.world.rows("SELECT 1 FROM observation_field WHERE id = ?", str(f))
                    for p in proposal.batches
                    for f in p.fields
                )
            if found == "P3":
                return set(adjustment.batches) <= keys
            chosen = [p for p in proposal.batches if p.key in adjustment.batches]
            return len({(p.fields, p.blind) for p in chosen}) == 1
        if self.operation == "list_scope_locks":
            return not self.state.world.rows(
                "SELECT 1 FROM partition_lock WHERE holder = ?", str(self.state.coordinator)
            )
        return True  # The clause is true by the contract, such as P2 and P3 of get_last_batch_size.

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result of the query against what the arrangement made."""
        del clause  # Every query has the one result clause R.
        del call  # The arrangement kept what the result is read against.
        return _QUERIES[self.operation][1](self.state, result)

    def snapshot(self) -> bytes:
        """Digest the module's file and the fakes."""
        return self.state.snapshot()
