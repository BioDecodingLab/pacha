"""The contract tests of list_rule_parameters, an operation of Annotation.

The operation lists each parameter of the rule with its value, its default, its definition, what it
does and its range. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_rule_parameters",
    query=True,
    definitions=(
        Definition(
            "rule_in_force",
            ocl="consensusRules->any(r | r.replacedBy->isEmpty())",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-37 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: parameter, value, default, "
                "definition, effect, range."
            ),
            ocl=(
                "parameterNames()->collect(n | Tuple{parameter = n, value = valueOf(rule_in_force, "
                "n), default = defaultOf(n), definition = definitionOf(n), effect = effectOf(n), "
                "range = rangeOf(n, rule_in_force)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
