"""The contract tests of list_fields_leaving_final, an operation of Annotation.

The operation lists the fields that would stop being Final if the person's answers in the role were
discarded. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_fields_leaving_final",
    query=True,
    definitions=(
        Definition(
            "hers",
            ocl="answers[person]->select(a | a.authorRole = role and a.counted)",
            reads="own store, Person.observations, Answer.authorRole",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-36 V12.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A person with this identifier exists in the organisation (UC-36 V12.1).",
            ocl="PeopleView[person]->notEmpty()",
            param="person",
        ),
        Clause.precondition(
            "P3",
            "The role is expert or specialist (UC-36 V12.1, D-914).",
            ocl="role = #expert or role = #specialist",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: sequence, field.",
            ocl=(
                "hers->collect(a | a.fieldOfASequence)->asSet()->select(f | f.state = #Final and "
                "f.stateWithout(hers) <> #Final)->collect(f | Tuple{sequence = f.sequence.id, "
                "field = f.field.id})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
