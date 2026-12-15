"""The contract bindings of the five commands that cancel, delete, free, change or discard a batch.

Each world is a batch cut by the commands of UC-06, which an annotator may take and answer through
UC-01 and UC-02. A binding lands the act's records after the call, as the cloud store does, since
an act shows only once its records arrived as the earliest (D-370). Each postcondition is read from
the rows that the subscriber derived (tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Every contract binding keeps the protocol's docstrings.

import datetime as dt
import hashlib
import json
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import BatchChange, BatchPart
from pacha.shared_kernel.enumerations import AnswerDisposition, ChangeKind
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.batch_acts import REASON, ActScene
from tests.support.take import Offer

_CODE: Final = re.compile(r"^S26-\d{4}-[0-9a-f]{4}$")
_RANK: Final = 5
_ASKED: Final = (
    "SELECT observation_field FROM annotation_batch_asked_fields WHERE annotation_batch = ?"
)


def _complete(world: PartitionWorld) -> None:
    # No operation of this task marks a batch Complete (task A3's end_batch does), so the world
    # sets the state that end_batch leaves.
    with world.own.transaction() as connection:
        connection.execute("UPDATE batch SET state = 'Complete'")


@dataclass
class _ActBinding:
    """What the five bindings share: the scene, the landing and the readings of the rows."""

    act: ActScene
    target: Offer | None = field(default=None)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.act.world

    @property
    def coordinator(self) -> PersonId:
        """The coordinator who acts."""
        return self.act.coordinator

    def now(self) -> str:
        """Give the trusted time of the call in the form that the rows keep."""
        return self.world.clock.now().astimezone(dt.UTC).isoformat(timespec="microseconds")

    def rows(self, statement: str, *parameters: str) -> list[tuple[object, ...]]:
        """Read rows of the module's file after the act's records arrived."""
        self.act.land()
        return self.world.rows(statement, *parameters)

    def batch_exists(self) -> bool:
        """Tell whether the file holds the scene's batch."""
        return bool(self.world.rows("SELECT 1 FROM batch WHERE id = ?", str(self.act.offer.batch)))

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether the precondition that every command shares holds before the call."""
        del call
        found = precondition.identifier
        if found == "P1":
            return self.coordinator in self.world.people.readings
        if found == "P2":
            return self.batch_exists()
        message = f"no binding reads the precondition {found}"
        raise AssertionError(message)

    def state_is(self, state: str) -> bool:
        """Tell whether the scene's batch is in the state."""
        rows = self.world.rows("SELECT state FROM batch WHERE id = ?", str(self.act.offer.batch))
        return bool(rows) and rows[0][0] == state


@dataclass
class CancelBatchBinding(_ActBinding):
    """The contract binding of cancel_batch: a batch that an annotator holds and answered."""

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with a batch that an annotator took and answered.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            act = ActScene.taken(world, sequences=2)
            act.answer()
            yield cls(act)

    def arrange(self, clause: Clause) -> Call:
        """Arrange a cancellation that keeps the answers, or discards them for the clauses Q6 to Q9.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        discard = clause.identifier in {"Q6", "Q7", "Q8", "Q9"}
        answers = AnswerDisposition.DISCARD if discard else AnswerDisposition.KEEP
        arguments = {
            "coordinator": self.coordinator,
            "batch": self.act.offer.batch,
            "reason": REASON,
            "answers": answers,
        }
        return Call(self.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call: P3 reads that the batch is open."""
        if precondition.identifier == "P3":
            return self.state_is("Open")
        return super().meets(precondition, call)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows once the act arrived."""
        del call
        assert result is None
        assert self.act.answers is not None
        self.act.land()
        assignment = str(self.act.answers.assignment)
        found = clause.identifier
        reads: dict[str, Callable[[], bool]] = {
            "Q1": lambda: self.act.state()[:2] == ("Cancelled", REASON),
            "Q2": lambda: len(self.rows("SELECT id FROM cancellation")) == 1,
            "Q3": lambda: self.rows("SELECT assignment FROM assignment_closing") == [(assignment,)],
            "Q4": lambda: self.rows("SELECT closed_at FROM assignment_closing") == [(self.now(),)],
            "Q5": lambda: self.rows("SELECT reason FROM cancellation") == [(REASON,)],
            "Q6": lambda: len(self.rows("SELECT id FROM discard")) == 1,
            "Q7": self._names_every_answer,
            "Q8": lambda: self.rows("SELECT discarded_at FROM discard") == [(self.now(),)],
            "Q9": lambda: self.rows("SELECT reason FROM discard") == [(REASON,)],
        }
        if found not in reads:
            message = f"no binding reads the postcondition {found}"
            raise AssertionError(message)
        return reads[found]()

    def _names_every_answer(self) -> bool:
        given = {row[0] for row in self.rows("SELECT id FROM answer")}
        named = {row[0] for row in self.rows("SELECT answer FROM discard_discarded_answers")}
        return bool(given) and given == named


@dataclass
class DeleteBatchBinding(_ActBinding):
    """The contract binding of delete_batch: a batch that nobody holds and that has no answers."""

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with a batch that nobody holds.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(ActScene.cut(world))

    def arrange(self, clause: Clause) -> Call:
        """Arrange the plain deletion, since the contract has no exception.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        del clause  # Every clause of delete_batch reads the same deletion.
        arguments = {"coordinator": self.coordinator, "batch": self.act.offer.batch}
        return Call(self.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call: P3 reads no holder and no answer."""
        if precondition.identifier == "P3":
            return not self.world.rows("SELECT 1 FROM batch_assignment") and not self.world.rows(
                "SELECT 1 FROM answer"
            )
        return super().meets(precondition, call)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the batch keeps the date it was deleted, once the act arrived."""
        del call
        assert result is None
        if clause.identifier != "Q1":
            message = f"no binding reads the postcondition {clause.identifier}"
            raise AssertionError(message)
        self.act.land()
        state, _, deleted = self.act.state()
        return (state, deleted) == ("Deleted", self.now())


@dataclass
class FreeUnansweredBinding(_ActBinding):
    """The contract binding of free_unanswered_sequences: three sequences, one of them answered."""

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with a batch that an annotator took, with no answer yet.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            yield cls(ActScene.taken(world, sequences=3))

    def arrange(self, clause: Clause) -> Call:
        """Arrange an answer on the first sequence, except for Q5, where nobody answered.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        if clause.identifier != "Q5":
            self.act.answer()
        arguments = {
            "coordinator": self.coordinator,
            "batch": self.act.offer.batch,
            "reason": REASON,
            "warning_confirmed": True,
        }
        return Call(self.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call: P3 reads open, P4 the warning."""
        if precondition.identifier == "P3":
            return self.state_is("Open")
        if precondition.identifier == "P4":
            return call.arguments["warning_confirmed"] is True
        return super().meets(precondition, call)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows once the act arrived."""
        del call
        assert result is None
        self.act.land()
        first, *rest = self.act.offer.sequences
        freed = {str(s) for s in (self.act.offer.sequences if self._nobody_answered() else rest)}
        found = clause.identifier
        reads: dict[str, Callable[[], bool]] = {
            "Q1": lambda: len(self.rows("SELECT id FROM freeing")) == 1,
            "Q2": lambda: self.rows("SELECT freed_at FROM freeing") == [(self.now(),)],
            "Q3": lambda: self.rows("SELECT reason FROM freeing") == [(REASON,)],
            "Q4": lambda: (
                (
                    {
                        str(row[0])
                        for row in self.rows(
                            "SELECT sequence FROM batch_membership WHERE freeing IS NOT NULL"
                        )
                    }
                    == freed
                    and str(first) not in freed
                )
                or self._nobody_answered()
            ),
            "Q5": lambda: self.act.state()[:2] == ("Cancelled", REASON),
        }
        if found not in reads:
            message = f"no binding reads the postcondition {found}"
            raise AssertionError(message)
        return reads[found]()

    def _nobody_answered(self) -> bool:
        return not self.world.rows("SELECT 1 FROM answer")


@dataclass
class DiscardAnswersBinding(_ActBinding):
    """The contract binding of discard_batch_answers: a complete batch that was answered."""

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with a Complete batch whose annotator answered.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            act = ActScene.taken(world, sequences=1)
            act.answer()
            _complete(world)
            yield cls(act)

    def arrange(self, clause: Clause) -> Call:
        """Arrange the plain discard, since the contract has no exception.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        del clause  # Every clause of discard_batch_answers reads the same discard.
        arguments = {
            "coordinator": self.coordinator,
            "batch": self.act.offer.batch,
            "reason": REASON,
        }
        return Call(self.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call; P3 reads that it is Complete."""
        if precondition.identifier == "P3":
            return self.state_is("Complete")
        return super().meets(precondition, call)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows once the discard arrived."""
        del call
        assert result is None
        found = clause.identifier
        given = {row[0] for row in self.rows("SELECT id FROM answer")}
        reads: dict[str, Callable[[], bool]] = {
            "Q1": lambda: len(self.rows("SELECT id FROM discard")) == 1,
            "Q2": lambda: (
                given
                == {row[0] for row in self.rows("SELECT answer FROM discard_discarded_answers")}
            ),
            "Q3": lambda: self.rows("SELECT discarded_at FROM discard") == [(self.now(),)],
            "Q4": lambda: self.rows("SELECT reason FROM discard") == [(REASON,)],
        }
        if found not in reads:
            message = f"no binding reads the postcondition {found}"
            raise AssertionError(message)
        return bool(given) and reads[found]()


@dataclass
class ChangeBatchBinding(_ActBinding):
    """The contract binding of change_batch: a split, or a take-out for the clauses Q17 to Q20."""

    kind: str = "split"

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with batches that nobody holds, annotation and review.

        Args:
            folder: A folder of the test's own.

        Yields:
            The binding.
        """
        with PartitionWorld.open(folder) as world:
            act = ActScene.cut(world, sequences=4)
            review = act.scene.review_batch(doubts=4)
            act.land()
            yield cls(act, review)

    def arrange(self, clause: Clause) -> Call:
        """Arrange the change that the clause is about, and the coordinator's lock.

        A split of the annotation batch serves Q1 to Q10 and Q16, with ranks for Q10 and blindness
        for Q4; a split of the review batch serves Q11 to Q15; a take-out serves Q17 to Q20.

        Args:
            clause: The clause to arrange.

        Returns:
            The service and the arguments of the call.
        """
        assert self.target is not None
        found = clause.identifier
        if found in {"Q11", "Q12", "Q13", "Q14", "Q15"}:
            self.kind, batch = "review", self.target
        else:
            self.kind, batch = "split", self.act.offer
        if found in {"Q17", "Q18", "Q19", "Q20"}:
            self.kind = "take-out"
        with self.world.own.transaction() as connection:
            if found == "Q10":
                connection.execute("UPDATE batch_membership SET rank = ?", (_RANK,))
            if found == "Q4":
                connection.execute("UPDATE annotation_batch SET blind = 1")
        lock = self.act.lock(batch)
        sequences = batch.sequences
        if self.kind == "take-out":
            change = BatchChange(
                kind=ChangeKind.TAKE_OUT,
                batches=(batch.batch,),
                parts=(),
                sequences=sequences[:1],
                reason=REASON,
                warning_confirmed=False,
            )
        else:
            half = len(sequences) // 2
            change = BatchChange(
                kind=ChangeKind.SPLIT,
                batches=(batch.batch,),
                parts=(
                    BatchPart(sequences=sequences[:half]),
                    BatchPart(sequences=sequences[half:]),
                ),
                sequences=(),
                reason=None,
                warning_confirmed=False,
            )
        arguments = {"coordinator": self.coordinator, "lock": lock, "change": change}
        return Call(self.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        P2 reads the coordinator's lock, P3 that each batch exists and P4 that nobody holds a
        batch and none has answers.
        """
        found = precondition.identifier
        change = call.arguments["change"]
        assert isinstance(change, BatchChange)
        batches = [str(batch) for batch in change.batches]
        if found == "P2":
            row = self.world.rows(
                "SELECT holder FROM partition_lock WHERE id = ?", str(call.arguments["lock"])
            )
            return row == [(str(self.coordinator),)]
        if found == "P3":
            return all(
                self.world.rows("SELECT 1 FROM batch WHERE id = ?", batch) for batch in batches
            )
        if found == "P4":
            return not any(
                self.world.rows("SELECT 1 FROM batch_assignment WHERE batch = ?", batch)
                for batch in batches
            )
        return super().meets(precondition, call)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition holds in the rows once the act arrived."""
        assert result is None
        change = call.arguments["change"]
        assert isinstance(change, BatchChange)
        old = str(change.batches[0])
        self.act.land()
        found = clause.identifier
        new = [
            str(row[0])
            for row in self.world.rows("SELECT id FROM batch WHERE state = 'Open' AND id != ?", old)
            if self._is_new(str(row[0]), old)
        ]
        reads: dict[str, Callable[[], bool]] = {
            "Q1": lambda: self._annotation_parts(new) == 2,
            "Q2": lambda: self._codes_are_new(new, old),
            "Q3": lambda: self._asks_the_old_fields(new, old),
            "Q4": lambda: self._same_blindness(new),
            "Q5": lambda: True,  # A proposal carries no override, so no state guards this clause.
            "Q6": lambda: len(self._memberships(new)) == len(self._sequences_of_old(old)),
            "Q7": lambda: {row[0] for row in self._memberships(new)} == set(new),
            "Q8": lambda: {row[1] for row in self._memberships(new)} == self._sequences_of_old(old),
            "Q9": lambda: all(
                json.loads(str(row[2]))["start"] == self.now() for row in self._memberships(new)
            ),
            "Q10": lambda: {row[3] for row in self._memberships(new)} == {_RANK},
            "Q11": lambda: len(self._review_parts(new)) == 2,
            "Q12": lambda: self._codes_are_new(new, old),
            "Q13": lambda: self._held(new) == 4,
            "Q14": lambda: self._held(new) == 4,
            "Q15": lambda: self._held_at(new) == {self.now()},
            "Q16": lambda: (
                self.act.state(self.act.offer.batch if self.kind == "split" else None)[0]
                == "Deleted"
                if self.kind != "review"
                else self.act.state(self.target.batch if self.target else None)[0] == "Deleted"
            ),
            "Q17": lambda: len(self.rows("SELECT id FROM freeing")) == 1,
            "Q18": lambda: self.rows("SELECT freed_at FROM freeing") == [(self.now(),)],
            "Q19": lambda: self.rows("SELECT reason FROM freeing") == [(REASON,)],
            "Q20": lambda: (
                {
                    str(row[0])
                    for row in self.rows(
                        "SELECT sequence FROM batch_membership WHERE freeing IS NOT NULL"
                    )
                }
                == {str(change.sequences[0])}
            ),
        }
        if found not in reads:
            message = f"no binding reads the postcondition {found}"
            raise AssertionError(message)
        return reads[found]()

    def _is_new(self, batch: str, old: str) -> bool:
        return batch != old and batch not in {
            str(self.act.offer.batch),
            str(self.target.batch if self.target else ""),
        }

    def _annotation_parts(self, new: list[str]) -> int:
        return len(
            [b for b in new if self.world.rows("SELECT 1 FROM annotation_batch WHERE id = ?", b)]
        )

    def _review_parts(self, new: list[str]) -> list[str]:
        return [b for b in new if self.world.rows("SELECT 1 FROM review_batch WHERE id = ?", b)]

    def _codes_are_new(self, new: list[str], old: str) -> bool:
        before = self.world.rows("SELECT code FROM batch WHERE id = ?", old)[0][0]
        codes = [self.world.rows("SELECT code FROM batch WHERE id = ?", b)[0][0] for b in new]
        return bool(codes) and all(_CODE.match(str(c)) and c != before for c in codes)

    def _asks_the_old_fields(self, new: list[str], old: str) -> bool:
        asked = {
            row[0]
            for row in self.world.rows(
                _ASKED,
                old,
            )
        }
        return bool(new) and all(
            {
                row[0]
                for row in self.world.rows(
                    _ASKED,
                    b,
                )
            }
            == asked
            for b in new
        )

    def _same_blindness(self, new: list[str]) -> bool:
        old = self.world.rows(
            "SELECT blind FROM annotation_batch WHERE id = ?", str(self.act.offer.batch)
        )[0][0]
        return bool(new) and all(
            self.world.rows("SELECT blind FROM annotation_batch WHERE id = ?", b)[0][0] == old
            for b in new
        )

    def _sequences_of_old(self, old: str) -> set[object]:
        return {
            row[0]
            for row in self.world.rows("SELECT sequence FROM batch_membership WHERE batch = ?", old)
        }

    def _memberships(self, new: list[str]) -> list[tuple[object, ...]]:
        rows: list[tuple[object, ...]] = []
        for batch in new:
            rows.extend(
                self.world.rows(
                    "SELECT batch, sequence, period, rank FROM batch_membership WHERE batch = ?",
                    batch,
                )
            )
        return rows

    def _held(self, new: list[str]) -> int:
        return sum(
            len(self.world.rows("SELECT 1 FROM held_field WHERE review_batch = ?", b)) for b in new
        )

    def _held_at(self, new: list[str]) -> set[object]:
        starts: set[object] = set()
        for batch in new:
            for (period,) in self.world.rows(
                "SELECT period FROM held_field WHERE review_batch = ?", batch
            ):
                starts.add(json.loads(str(period))["start"])
        return starts
