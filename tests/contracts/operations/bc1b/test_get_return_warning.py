"""The contract tests of get_return_warning, an operation of Annotation.

The operation names the people whose values would go back if a calibration is restored, and counts
the fields that would become or stop being Final. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_return_warning",
    query=True,
    definitions=(
        Definition(
            "counted",
            ocl="calibrations->any(c | c.replacement->isEmpty())",
            reads="own store",
        ),
        Definition(
            "target_values",
            ocl=(
                "if target->notEmpty() then calibrations[target].values() else "
                "startingValuesOfRoles(rule_in_force) endif"
            ),
            reads="own store",
        ),
        Definition(
            "rule_in_force",
            ocl="consensusRules->any(r | r.replacedBy->isEmpty())",
            reads="own store",
        ),
    ),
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
            "When a calibration is named, it exists (UC-47 V5.1).",
            ocl="target->notEmpty() implies calibrations[target]->notEmpty()",
            param="target",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: target, changes, "
                "fields_becoming_final, fields_stopping_being_final."
            ),
            ocl=(
                "Tuple{target = target, changes = target_values.differencesFrom(counted), "
                "fields_becoming_final = target_values.fieldsBecomingFinal()->size(), "
                "fields_stopping_being_final = target_values.fieldsStoppingBeingFinal()->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
