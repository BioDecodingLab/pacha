"""The contract tests of take_batch, an operation of Annotation.

The person takes a batch on offer and issues its assignment to herself. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="take_batch",
    query=False,
    definitions=(
        Definition(
            "a_batch",
            ocl="batches[batch]",
            reads="own store",
        ),
        Definition(
            "a_person",
            ocl="PeopleView[holder]",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-01 pre).",
            ocl="a_person->notEmpty()",
            param="holder",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-01 main.1, UC-01 V1.1).",
            ocl="a_batch->notEmpty()",
            param="batch",
        ),
        Clause.precondition(
            "P3",
            (
                "The person holds no unfinished assignment of the batch's kind; an annotation "
                "batch and a review batch count apart (UC-01 E1)."
            ),
            ocl=(
                "assignments[holder]->select(kind = a_batch.kind and (state = #Issued or state = "
                "#BeingWorked))->isEmpty()"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.BatchNothingLeftForHolder,
            (
                "The batch is not on offer, or it holds no sequence or doubtful field that the "
                "person has not answered and that her roles may answer (UC-01 E2)."
            ),
            ocl=(
                "not a_batch.onOffer or not a_batch.hasWorkFor(holder) IMPLIES raise "
                "BatchNothingLeftForHolder"
            ),
        ),
        Clause.exception(
            "X2",
            errors.HolderMayNotTake,
            (
                "The person is inactive, or holds no role in force that the batch needs (UC-01 E4, "
                "UC-36)."
            ),
            ocl=(
                "a_person.status = #Inactive or not "
                "a_person.rolesInForce->includes(a_batch.neededRole()) IMPLIES raise "
                "HolderMayNotTake"
            ),
        ),
        Clause.exception(
            "X3",
            errors.NoRoomForBatchMedia,
            (
                "The batch's media do not fit in the room free above the 2 GB the store keeps free "
                "(UC-01 E5)."
            ),
            ocl=(
                "roomCheck(holder, batch).media_size > roomCheck(holder, batch).free_above_floor "
                "IMPLIES raise NoRoomForBatchMedia"
            ),
        ),
        Clause.exception(
            "X4",
            errors.BatchNoLongerOnOffer,
            (
                "The batch is Cancelled or Deleted, a split or a merge ended it, or a partition "
                "lock covers it (UC-01 E7, UC-06 V2, UC-06 V6, UC-06 V9)."
            ),
            ocl=(
                "(a_batch.state = #Cancelled or a_batch.state = #Deleted or "
                "partitionLocks->exists(covers(a_batch))) IMPLIES raise BatchNoLongerOnOffer"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new batch assignment exists.",
            ocl="new_assignment.new_instance_of(BatchAssignment)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The batch holds the new assignment.",
            ocl="a_batch^add_assignments(new_assignment)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The person works the assignment.",
            ocl="new_assignment^add_holder(holder)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The person also issued it, to herself.",
            ocl="new_assignment^add_assignedBy(holder)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The assignment records when it was issued.",
            ocl="new_assignment^set_issuedAt(TrustedClock.now())",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
