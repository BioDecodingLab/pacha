"""The contract tests of list_batch_field_needs, an operation of Annotation.

The operation lists the fields of the batch with the agreeing answers each still needs. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_batch_field_needs",
    query=True,
    definitions=(
        Definition(
            "a_batch",
            ocl="batches[batch]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 V3.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-07 V3.1).",
            ocl="batches[batch]->notEmpty()",
            param="batch",
        ),
        Clause.exception(
            "X1",
            errors.ReviewBatchNothingLeft,
            "The review batch holds no doubtful field that is not Final (UC-07 E4).",
            ocl="a_batch.fields->forAll(g | g.state = #Final) IMPLIES raise ReviewBatchNothingLeft",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequence_field, "
                "agreeing_answers_needed."
            ),
            ocl=(
                "a_batch.fields->collect(g | Tuple{sequence_field = g.id, agreeing_answers_needed "
                "= g.answersStillNeeded})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
