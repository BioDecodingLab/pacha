"""The contract tests of get_name_holder, an operation of Annotation.

The operation says which field or value holds a name that the actor tried to give. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="get_name_holder",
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
        Clause.precondition(
            "P2",
            "When a field is given, it exists (UC-43 E1, UC-43 main-update.1).",
            ocl="field->notEmpty() implies observationFields[field]->notEmpty()",
            param="field",
        ),
        Clause.precondition(
            "P3",
            "A field or a value of the organisation holds the name (UC-43 E1).",
            ocl=(
                "observationFields->exists(f | f.name.holds(name) or f.values->exists(v | "
                "v.name.holds(name)))"
            ),
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: field, value, retired.",
            ocl=(
                "if observationFields->exists(f | f.name.holds(name) and f.id <> field) then "
                "Tuple{field = holdingField(name).name, value = None, retired = "
                "holdingField(name).retired} else Tuple{field = holdingValue(name, "
                "field).field.name, value = holdingValue(name, field).name, retired = "
                "holdingValue(name, field).retired} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
