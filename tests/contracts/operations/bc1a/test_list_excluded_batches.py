"""The contract tests of list_excluded_batches, an operation of Annotation.

The operation lists the batches that cannot be assigned, each with the reason. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_excluded_batches",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 main.3).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every batch named exists in Annotation's store (UC-07 main.3, UC-07 V3.1).",
            ocl="batches->forAll(b | self.batches[b]->notEmpty())",
            param="batches",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batch, reason, changed_by, "
                "since."
            ),
            ocl=(
                "batches->collect(b | self.batches[b])->select(x | "
                "x.exclusionReason()->notEmpty())->collect(x | Tuple{batch = x.id, reason = "
                "x.exclusionReason(), changed_by = x.changedBy(), since = x.changedAt()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
