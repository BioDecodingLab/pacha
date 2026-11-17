"""The contract tests of list_refused_people, an operation of Annotation.

The operation lists the named people that the rules refuse, each with the reason. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_refused_people",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every batch and every person that the namings name exists (UC-07 main.3, UC-07 "
                "V1.1, UC-07 V3.3)."
            ),
            ocl=(
                "namings->forAll(n | self.batches[n.batch]->notEmpty() and n.people->forAll(p | "
                "PeopleView[p.person]->notEmpty()))"
            ),
            param="namings",
        ),
        Clause.precondition(
            "P3",
            "The replaced assignment, when one is given, exists (UC-07 V1.1).",
            ocl="replaced_assignment->isEmpty() or assignments[replaced_assignment]->notEmpty()",
            param="replaced_assignment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: person, batch, reason, "
                "restricted_field."
            ),
            ocl=(
                "namings->collect(n | n.people->collect(p | refusalOf(n.batch, "
                "p.person)))->flatten()->select(r | r->notEmpty())"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
