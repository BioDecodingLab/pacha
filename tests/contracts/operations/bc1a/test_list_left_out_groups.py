"""The contract tests of list_left_out_groups, an operation of Annotation.

The operation lists the groups of sequences that the partition leaves out, each with its cause. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_left_out_groups",
    query=True,
    definitions=(
        Definition(
            "leftOut",
            ocl="groupLeftOut(request)",
            reads="own store and views",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 E1.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, station, deployment, camera, field and set that the request names "
                "exists (UC-06 E1.1)."
            ),
            ocl="request.fields->forAll(f | fields[f]->notEmpty())",
            param="request",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: reason, count.",
            ocl="leftOut->collect(g | Tuple{reason = g.reason, count = g.size})",
        ),
    ),
)

TestContract = CONTRACT.tests()
