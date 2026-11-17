"""The contract tests of get_check_precision, an operation of Annotation.

The operation computes the margin of error that a number of sequences gives to the experts' check.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="get_check_precision",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-47 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The number of sequences is at least 1 (UC-47 V6.1).",
            ocl="sequences >= 1",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: sequences, margin.",
            ocl="Tuple{sequences = sequences, margin = marginOfError(sequences)}",
        ),
    ),
)

TestContract = CONTRACT.tests()
