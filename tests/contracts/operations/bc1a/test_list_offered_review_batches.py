"""The contract tests of list_offered_review_batches, an operation of Annotation.

The operation lists the review batches that hold doubtful fields the expert has not answered and her
roles may answer, only those whose media this computer holds when she asks. The generator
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
    operation="list_offered_review_batches",
    query=True,
    definitions=(
        Definition(
            "offered",
            ocl=(
                "batches->select(b | b.oclIsKindOf(ReviewBatch) and b.onOffer and "
                "b.hasWorkFor(expert) and (not local_media_only or MediaView.heldHere(b)))"
            ),
            reads="own store and BC5 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-01 V1.1).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.exception(
            "X1",
            errors.AssignmentStillOpen,
            (
                "The person holds an unfinished assignment of this kind, Issued or Being worked "
                "(UC-01 E1, UC-01 E1.1)."
            ),
            ocl=(
                "assignments[expert]->exists(a | a.kind = #review and (a.state = #Issued or "
                "a.state = #BeingWorked)) IMPLIES raise AssignmentStillOpen"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batch, code, survey, "
                "period, doubtful_fields, holders, assignment, fields_left."
            ),
            ocl=(
                "offered->collect(b | Tuple{batch = b.id, code = b.code, survey = b.survey.id, "
                "period = b.period, doubtful_fields = b.doubtfulFieldsFor(expert), holders = "
                "b.assignments->select(a | a.state = #Issued or a.state = #BeingWorked).holder.id, "
                "assignment = b.assignments->select(a | a.state = #Issued or a.state = "
                "#BeingWorked)->any(true).id, fields_left = b.countFieldsLeft(expert)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
