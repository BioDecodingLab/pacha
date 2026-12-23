"""The contract bindings of lock_partition, accept_partition and abandon_partition.

A binding arranges the state of each clause in a world, and reads each clause back from the rows
that the module's subscriber derived from the records (tests/contracts/operations/contract.py).
Two clauses cannot arise from what a proposed batch carries, so they hold for every state the
module can build, as a clause over an empty set does (see ``_NO_RANK_OR_OVERRIDE``).
"""

import datetime as dt
import hashlib
import json
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.annotation.domain import PartitionLock
from pacha.shared_kernel.dtos import PartitionScope, ProposedBatch
from pacha.shared_kernel.enumerations import BatchKind
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.records import new_record_id
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import (
    REQUEST_SIZE,
    SEEDED_ARRIVAL,
    PartitionWorld,
    proposed_annotation,
    proposed_review,
    station_scope,
)

# A proposed batch carries no marker for a difficulty that the coordinator overrode (Q5) and no
# rank for each sequence cut from a prioritised set (Q10), so no state of the module has a
# proposal that those two clauses guard, and each holds for every state.
_NO_RANK_OR_OVERRIDE: Final = frozenset({"Q5", "Q10"})
_CODE: Final = re.compile(r"^S26-\d{4}-[0-9a-f]{4}$")
_ELEVEN_MINUTES: Final = dt.timedelta(minutes=11)


@dataclass
class PartitionContractWorld:  # pylint: disable=too-many-instance-attributes  # One call's state.
    """A world for the contract of one partition command, with the call it arranged.

    Attributes:
        world: The wired module.
        coordinator: The coordinator who calls.
        people: The people who exist in the organisation.
        scope: The level she locks.
        lock: Her lock's identifier.
        sequences: The sequences of the level.
        seen: The locks that she saw when she asked, which P4 of lock_partition reads.
        proposals: The proposed batches of accept_partition.
    """

    world: PartitionWorld
    coordinator: PersonId = field(default_factory=lambda: PersonId(uuid.uuid4()))
    rival: PersonId = field(default_factory=lambda: PersonId(uuid.uuid4()))
    people: set[PersonId] = field(default_factory=set)
    scope: PartitionScope = field(init=False)
    lock: PartitionLockId = field(init=False)
    sequences: tuple[SequenceId, ...] = field(init=False)
    fields: frozenset[ObservationFieldId] = field(init=False)
    seen: list[PartitionLock] = field(default_factory=list)
    proposals: list[ProposedBatch] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Invent the level, its sequences and a fresh lock identifier."""
        self.people = {self.coordinator, self.rival}
        self.scope = station_scope(StationId(uuid.uuid4()))
        self.sequences = tuple(SequenceId(uuid.uuid4()) for _ in range(4))
        self.fields = frozenset({ObservationFieldId(uuid.uuid4())})
        self.lock = PartitionLockId(new_record_id(self.world.clock.now()))
        self.world.cover(self.scope, *self.sequences)

    # --- arranging

    def lock_it(self) -> None:
        """Lock the level for the coordinator through the service, as step 2 of UC-06 does."""
        self.world.service.lock_partition(self.coordinator, self.lock, self.scope)

    def propose(self) -> None:
        """Invent a blind annotation batch and a review batch, and seed the doubtful fields."""
        annotation = proposed_annotation(self.sequences[:2], self.fields, blind=True, key="a")
        doubts = tuple((sequence, next(iter(self.fields))) for sequence in self.sequences[2:])
        with self.world.own.transaction() as connection:
            for sequence, fld in doubts:
                connection.execute(
                    "INSERT INTO field_of_a_sequence (id, state, final_kind, final_number, lead,"
                    " answers_still_needed, needs_another_expert, final_under_waiver,"
                    " names_sensitive_species, disputed_blank, refused, arrived_at, sequence,"
                    " shown_by, field, track)"
                    " VALUES (?, 'Open', NULL, NULL, 0.0, 1, 0, 0, 0, 0, 0, ?, ?, '[]', ?, NULL)",
                    (str(uuid.uuid4()), SEEDED_ARRIVAL, str(sequence), str(fld)),
                )
        self.proposals = [annotation, proposed_review(doubts)]

    def rival_arrives(self) -> None:
        """Land another coordinator's lock on the same level, after she looked at the locks.

        The locks she saw stay as they were, so P4 holds in the state she assured, and the lock
        that arrived since is the case of X1 (UC-06 E3.1, D-535).
        """
        self.seen = []
        record = self.world.foreign_lock(self.rival, self.scope, *self.sequences)
        self.world.arrive(record)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the fakes kept."""
        kept = json.dumps(
            [
                sorted(f"{lock}@{at}" for lock, at in self.world.heartbeats.marks.items()),
                [f"{who}:{lock}" for who, lock in self.world.work.dropped],
                len(self.world.outbox.appended),
            ]
        )
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(kept.encode())
        return digest.digest()

    # --- reading the rows

    def lock_row(self) -> list[tuple[object, ...]]:
        """Read the holder column of the coordinator's lock, unless a removal ended it.

        A removal that only waits ends the lock at once, while the lock's row stays until the
        removal arrives, so the read leaves out a lock that a removal row names.
        """
        return self.world.rows(
            "SELECT holder FROM partition_lock WHERE id = ?"
            " AND id NOT IN (SELECT removed FROM removal_record)",
            str(self.lock),
        )

    def meets_pre(self, precondition: Clause) -> bool:
        """Tell whether a precondition holds in the arranged state, as the caller saw it."""
        found = precondition.identifier
        if found == "P1":
            return self.coordinator in self.people
        if found == "P2":
            rows = self.lock_row()
            return not rows or rows[0][0] == str(self.coordinator)
        if found == "P3":
            return self.scope.survey is None
        if found == "P4":
            # list_scope_locks marked the other coordinators' locks when she asked, so the
            # precondition reads the locks she saw; a lock that arrived later is X1's case.
            covered = frozenset(self.sequences)
            return not any(
                held.blocks(self.coordinator, self.scope.kind, covered) for held in self.seen
            )
        message = f"no binding reads the precondition {found}"
        raise AssertionError(message)

    # --- clauses of accept_partition

    def _annotation_row(self, p: ProposedBatch) -> tuple[str, str, int] | None:
        for batch, code, blind, sequences in self.world.rows(
            "SELECT b.id, b.code, a.blind, a.sequences FROM batch b JOIN annotation_batch a"
            " ON a.id = b.id"
        ):
            if set(json.loads(str(sequences))) == {str(s) for s in p.sequences}:
                return str(batch), str(code), int(str(blind))
        return None

    def _review_row(self, p: ProposedBatch) -> tuple[str, str] | None:
        wanted = {(str(d.sequence), str(d.field)) for d in p.doubtful_fields}
        for batch, code in self.world.rows(
            "SELECT b.id, b.code FROM batch b JOIN review_batch r ON r.id = b.id"
        ):
            held = {
                (str(row[0]), str(row[1]))
                for row in self.world.rows(
                    "SELECT f.sequence, f.field FROM held_field h JOIN field_of_a_sequence f"
                    " ON f.id = h.field_of_a_sequence WHERE h.review_batch = ?",
                    str(batch),
                )
            }
            if held == wanted:
                return str(batch), str(code)
        return None

    def holds_accept(  # pylint: disable=too-many-return-statements  # One return per group of postconditions.
        self, clause: Clause
    ) -> bool:
        """Tell whether a postcondition of accept_partition holds in the rows."""
        found = clause.identifier
        if found in _NO_RANK_OR_OVERRIDE:
            return True
        annotation = [p for p in self.proposals if p.kind is BatchKind.ANNOTATION]
        review = [p for p in self.proposals if p.kind is BatchKind.REVIEW]
        if found == "Q16":
            return not self.lock_row() and bool(
                self.world.rows("SELECT 1 FROM removal_record WHERE removed = ?", str(self.lock))
            )
        if found in {"Q11", "Q12", "Q13", "Q14", "Q15"}:
            return all(self._review_clause(found, p) for p in review)
        return all(self._annotation_clause(found, p) for p in annotation)

    def _annotation_clause(  # noqa: PLR0911  # pylint: disable=too-many-return-statements  # One return per postcondition.
        self, found: str, p: ProposedBatch
    ) -> bool:
        row = self._annotation_row(p)
        if row is None:
            return False
        batch, code, blind = row
        if found == "Q1":
            return True
        if found == "Q2":
            return _CODE.match(code) is not None and code.endswith(batch[-4:])
        if found == "Q3":
            asked = {
                str(r[0])
                for r in self.world.rows(
                    "SELECT observation_field FROM annotation_batch_asked_fields"
                    " WHERE annotation_batch = ?",
                    batch,
                )
            }
            return asked == {str(f) for f in p.fields}
        if found == "Q4":
            return bool(blind) == p.blind
        members = self.world.rows(
            "SELECT batch, sequence, period FROM batch_membership WHERE batch = ?", batch
        )
        if found == "Q6":
            return len(members) == len(p.sequences)
        if found == "Q7":
            return all(str(m[0]) == batch for m in members)
        if found == "Q8":
            return {str(m[1]) for m in members} == {str(s) for s in p.sequences}
        if found == "Q9":
            started = self.world.clock.now().isoformat(timespec="microseconds")
            return all(json.loads(str(m[2])) == {"start": started, "end": None} for m in members)
        message = f"no binding reads the postcondition {found}"
        raise AssertionError(message)

    def _review_clause(self, found: str, p: ProposedBatch) -> bool:
        row = self._review_row(p)
        if row is None:
            return False
        batch, code = row
        if found == "Q12":
            return _CODE.match(code) is not None and code.endswith(batch[-4:])
        if found == "Q15":
            started = self.world.clock.now().isoformat(timespec="microseconds")
            periods = self.world.rows("SELECT period FROM held_field WHERE review_batch = ?", batch)
            return all(json.loads(str(r[0])) == {"start": started, "end": None} for r in periods)
        return True  # Q11, Q13 and Q14: the batch and one held field per doubt exist.


class _Opening:
    """Opens a contract world in a folder, for the three bindings."""

    @staticmethod
    @contextmanager
    def world(folder: Path) -> Iterator[PartitionContractWorld]:
        """Open a world and close it at the end of the with block."""
        with PartitionWorld.open(folder) as opened:
            yield PartitionContractWorld(opened)


@dataclass
class LockPartitionBinding:
    """The contract binding of lock_partition."""

    state: PartitionContractWorld

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world of lock_partition."""
        with _Opening.world(folder) as state:
            yield cls(state)

    def arrange(self, clause: Clause) -> Call:
        """Arrange the clause: for X1, another coordinator's lock arrived after she looked."""
        self.state.seen = []
        if clause.identifier == "X1":
            self.state.rival_arrives()
        return Call(
            self.state.world.service,
            {
                "coordinator": self.state.coordinator,
                "lock": self.state.lock,
                "scope": self.state.scope,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition before the call."""
        del call  # The arranged state holds the call's arguments.
        return self.state.meets_pre(precondition)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: the lock's row names her as its holder."""
        del call, clause  # The operation has the one postcondition Q1.
        assert result is None
        return self.state.lock_row() == [(str(self.state.coordinator),)]

    def snapshot(self) -> bytes:
        """Digest the module's file and the fakes."""
        return self.state.snapshot()


@dataclass
class AbandonPartitionBinding(LockPartitionBinding):
    """The contract binding of abandon_partition."""

    def arrange(self, clause: Clause) -> Call:
        """Lock the level, then abandon it."""
        del clause  # The operation has no exception and one postcondition.
        self.state.lock_it()
        return Call(
            self.state.world.service,
            {"coordinator": self.state.coordinator, "lock": self.state.lock},
        )

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: her lock ended and no batch exists."""
        del call
        assert result is None
        batches = self.state.world.rows("SELECT id FROM batch")
        return (
            clause.identifier == "Q1"
            and not self.state.lock_row()
            and not batches
            and self.state.world.work.dropped == [(self.state.coordinator, self.state.lock)]
        )


@dataclass
class AcceptPartitionBinding(LockPartitionBinding):
    """The contract binding of accept_partition."""

    def arrange(self, clause: Clause) -> Call:
        """Lock the level and propose two batches; for X1 her computer stops answering."""
        self.state.lock_it()
        self.state.propose()
        if clause.identifier == "X1":
            # Her computer slept for eleven minutes, and the lock lapsed (UC-06 E6, D-904).
            self.state.world.clock.advance(_ELEVEN_MINUTES)
        return Call(
            self.state.world.service,
            {
                "coordinator": self.state.coordinator,
                "lock": self.state.lock,
                "batches": self.state.proposals,
                "batch_size": REQUEST_SIZE,
            },
        )

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition from the rows."""
        del call
        assert result is None
        return self.state.holds_accept(clause)
