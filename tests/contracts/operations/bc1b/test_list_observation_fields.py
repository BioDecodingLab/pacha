"""The contract tests of list_observation_fields, an operation of Annotation.

The operation lists the organisation's observation fields, each with its number of values, current
and retired; a restricted field shows as hidden to a person its mark does not admit. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_observation_fields",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or coordinator role "
                "(UC-43 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: field, name, hidden, "
                "current_values, retired_values."
            ),
            ocl=(
                "observationFields->collect(f | Tuple{field = f.id, name = f.name, hidden = "
                "(f.readers <> #EveryMember and not PeopleView[member].mayRead(f)), current_values "
                "= f.values->select(v | not v.retired)->size(), retired_values = "
                "f.values->select(v | v.retired)->size()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
