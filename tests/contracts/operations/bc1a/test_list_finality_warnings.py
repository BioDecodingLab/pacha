"""The contract tests of list_finality_warnings, an operation of Annotation.

The operation lists the fields that a named person would answer after they became Final. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_finality_warnings",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 V3.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The batch and every person that the naming names exist (UC-07 V3.1).",
            ocl=(
                "self.batches[naming.batch]->notEmpty() and naming.people->forAll(p | "
                "PeopleView[p.person]->notEmpty())"
            ),
            param="naming",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequence_field, "
                "waits_on_coordinators_list."
            ),
            ocl=(
                "self.batches[naming.batch].fields->select(g | g.state = #Final)->collect(g | "
                "Tuple{sequence_field = g.id, waits_on_coordinators_list = g.needsAnotherExpert})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
