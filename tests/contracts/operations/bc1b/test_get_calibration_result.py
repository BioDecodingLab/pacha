"""The contract tests of get_calibration_result, an operation of Annotation.

The operation returns the calibration that the consensus rule counts now: who signed it, which
fields it changed and the audit's disagreements. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_calibration_result",
    query=True,
    definitions=(
        Definition(
            "counted",
            ocl="calibrations->any(c | c.replacement->isEmpty())",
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
            "A calibration is counted (UC-47 main.4).",
            ocl="calibrations->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: calibration, replaces, "
                "rule_version, signed_by, became_final, stopped_being_final, disagreements."
            ),
            ocl=(
                "Tuple{calibration = counted.id, replaces = counted.replaced.id, rule_version = "
                "counted.computedUnder.number, signed_by = counted.acceptedBy.displayName, "
                "became_final = counted.fieldsBecameFinal(), stopped_being_final = "
                "counted.fieldsStoppedBeingFinal(), disagreements = "
                "counted.audit.disagreements->collect(d | auditFinding(d))}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
