"""The contract tests of get_calibration_preview, an operation of Annotation.

The operation computes the calibration PACHA proposes from the fields that experts confirmed:
reliabilities, drawing weights, model precisions, the audit and the fields that would change state.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_calibration_preview",
    query=True,
    definitions=(
        Definition(
            "rule_in_force",
            ocl="consensusRules->any(r | r.replacedBy->isEmpty())",
            reads="own store",
        ),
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
        Clause.exception(
            "X1",
            errors.NothingToLearn,
            "No expert has confirmed an answer yet (UC-47 E1).",
            ocl="expertConfirmedFields()->isEmpty() IMPLIES raise NothingToLearn",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: calibration, replaces, "
                "rule_version, group_reliabilities, field_reliabilities, drawing_weights, "
                "model_precisions, flagged_annotators, become_final, stop_being_final, audit, "
                "since_first_computed."
            ),
            ocl=(
                "let c = learnedCalibration(coordinator, rule_in_force, first_computed_at) in "
                "Tuple{calibration = c.id, replaces = counted.id, rule_version = "
                "rule_in_force.number, group_reliabilities = c.groupReliabilities(), "
                "field_reliabilities = c.fieldReliabilities(), drawing_weights = "
                "c.drawingWeights(), model_precisions = c.modelPrecisions(), flagged_annotators = "
                "c.flaggedAnnotators(), become_final = c.fieldsBecomingFinal(), stop_being_final = "
                "c.fieldsStoppingBeingFinal(), audit = c.auditFindings(), since_first_computed = "
                "c.arrivedSince(first_computed_at)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
