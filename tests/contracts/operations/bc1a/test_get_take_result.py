"""The contract tests of get_take_result, an operation of Annotation.

The operation returns whether the person's take of the batch counted, and if it did not, why. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_take_result",
    query=True,
    definitions=(
        Definition(
            "take",
            ocl="assignments[holder]->select(a | a.batch.id = batch)->any(true)",
            reads="own store",
        ),
        Definition(
            "verdictOfTake",
            ocl="VerdictView[take.id]",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-01 pre).",
            ocl="PeopleView[holder]->notEmpty()",
            param="holder",
        ),
        Clause.precondition(
            "P2",
            "A batch with this identifier exists in Annotation's store (UC-01 main.3, UC-01 V1.3).",
            ocl="batches[batch]->notEmpty()",
            param="batch",
        ),
        Clause.precondition(
            "P3",
            (
                "The person took the batch on this computer, so a take record of hers exists to "
                "look up (UC-01 main.4, UC-01 E8, UC-01 E9)."
            ),
            ocl="assignments[holder]->exists(a | a.batch.id = batch)",
            param=None,
        ),
        Clause.result(
            "The query returns its result.",
            ocl=(
                "if verdictOfTake->isEmpty() then #NeverReachedCloudStore else if "
                "verdictOfTake.counted then #Counted else #AnotherTakeCameFirst endif endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
