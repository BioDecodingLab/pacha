"""The contract tests of change_batch, an operation of Annotation.

The operation applies a split, a merge, a move or a take-out to batches that nobody holds and that
have no answers. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="change_batch",
    query=False,
    definitions=(
        Definition(
            "a_lock",
            ocl="partitionLocks[lock]",
            reads="own store, partition lock (strike S12)",
        ),
        Definition(
            "old_batch",
            ocl="batches[b]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 V9.3).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A partition lock with this identifier exists and the coordinator holds it (UC-06 "
                "V9.3)."
            ),
            ocl="partitionLocks[lock]->notEmpty() and partitionLocks[lock].holder = coordinator",
            param="lock",
        ),
        Clause.precondition(
            "P3",
            "Every batch and sequence that the change names exists (UC-06 V9.1, UC-06 V9.3).",
            ocl="change.batches->forAll(b | batches[b]->notEmpty())",
            param="change",
        ),
        Clause.precondition(
            "P4",
            (
                "Nobody holds a batch of the change and it has no answers; two batches merge only "
                "when they ask the same fields and are both blind or both not (UC-06 V9.1, UC-06 "
                "V1.1)."
            ),
            ocl=(
                "change.batches->forAll(b | batches[b].assignments->select(a | a.state = #Issued "
                "or a.state = #BeingWorked)->isEmpty() and "
                "batches[b].assignments.answers->isEmpty())"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new annotation batch exists.",
            ocl="new_batch.new_instance_of(AnnotationBatch)",
            guard="for each part of a split or a merge that is an annotation batch",
        ),
        Clause.postcondition(
            "Q2",
            "The batch gets its readable code, such as ST25-1002-7f3a.",
            ocl="new_batch^set_code(BatchCode.generate(p))",
            guard="for each part of a split or a merge",
        ),
        Clause.postcondition(
            "Q3",
            "The batch asks each field of the proposal.",
            ocl="new_batch^add_askedFields(f)",
            guard="for each part of a split or a merge and for each field it asks",
        ),
        Clause.postcondition(
            "Q4",
            "The batch is blind when she marked it so (UC-06 V7).",
            ocl="new_batch^set_blind(p.blind)",
            guard="for each part of a split or a merge marked blind",
        ),
        Clause.postcondition(
            "Q5",
            "The batch keeps the difficulty she set over the estimate.",
            ocl="new_batch^set_difficultyOverride(p.difficulty)",
            guard="for each part of a split or a merge whose difficulty she overrode (UC-06 V1.1)",
        ),
        Clause.postcondition(
            "Q6",
            "A new membership exists.",
            ocl="new_member.new_instance_of(BatchMembership)",
            guard="for each part of a split or a merge and for each sequence it holds",
        ),
        Clause.postcondition(
            "Q7",
            "The membership belongs to the new batch.",
            ocl="new_member^add_batch(new_batch)",
            guard="for each part of a split or a merge and for each sequence it holds",
        ),
        Clause.postcondition(
            "Q8",
            "The membership names its sequence.",
            ocl="new_member^add_sequence(s)",
            guard="for each part of a split or a merge and for each sequence it holds",
        ),
        Clause.postcondition(
            "Q9",
            "The membership starts now.",
            ocl="new_member^set_period(Interval(TrustedClock.now(), None))",
            guard="for each part of a split or a merge and for each sequence it holds",
        ),
        Clause.postcondition(
            "Q10",
            "A batch cut from a prioritised set keeps the rank of each sequence (UC-06 V3.2).",
            ocl="new_member^set_rank(p.rankOf(s))",
            guard="for each part of a split or a merge cut from a prioritised set",
        ),
        Clause.postcondition(
            "Q11",
            "A new review batch exists.",
            ocl="new_review.new_instance_of(ReviewBatch)",
            guard="for each part of a split or a merge that is a review batch",
        ),
        Clause.postcondition(
            "Q12",
            "The batch gets its readable code.",
            ocl="new_review^set_code(BatchCode.generate(p))",
            guard="for each part of a split or a merge that is a review batch",
        ),
        Clause.postcondition(
            "Q13",
            "The review batch holds each doubtful field of the proposal.",
            ocl="new_review^add_fields(a_doubt)",
            guard=(
                "for each part of a split or a merge that is a review batch, for each doubtful "
                "field"
            ),
        ),
        Clause.postcondition(
            "Q14",
            "A held field exists for each doubtful field.",
            ocl="new_held.new_instance_of(HeldField)",
            guard=(
                "for each part of a split or a merge that is a review batch, for each doubtful "
                "field"
            ),
        ),
        Clause.postcondition(
            "Q15",
            "The holding starts now.",
            ocl="new_held^set_period(Interval(TrustedClock.now(), None))",
            guard=(
                "for each part of a split or a merge that is a review batch, for each doubtful "
                "field"
            ),
        ),
        Clause.postcondition(
            "Q16",
            "A split or a merge ends each batch it came from, as deleted.",
            ocl="old_batch^set_deletedAt(TrustedClock.now())",
            guard="the change is a split or a merge",
        ),
        Clause.postcondition(
            "Q17",
            "A new freeing exists.",
            ocl="new_freeing.new_instance_of(Freeing)",
            guard="the change is a move or a take-out",
        ),
        Clause.postcondition(
            "Q18",
            "The freeing records when it was made.",
            ocl="new_freeing^set_freedAt(TrustedClock.now())",
            guard="the change is a move or a take-out",
        ),
        Clause.postcondition(
            "Q19",
            "The freeing carries her reason.",
            ocl="new_freeing^set_reason(change.reason)",
            guard="the change is a move or a take-out",
        ),
        Clause.postcondition(
            "Q20",
            "The freeing ends the membership of each sequence moved or taken out.",
            ocl="new_freeing^add_freedMemberships(m)",
            guard="the change is a move or a take-out, for each such sequence",
        ),
    ),
)

TestContract = CONTRACT.tests()
