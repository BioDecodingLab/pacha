"""The contract tests of decline_calibration, an operation of Annotation.

A coordinator keeps the values in use; PACHA saves no calibration but saves the signed audit and the
record of the flagged annotators. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="decline_calibration",
    query=False,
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
            "A person with this identifier exists and holds the coordinator role (UC-47 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "The calibration it replaces exists, and every person, species group, field and "
                "model of the preview exists (UC-47 main.1, UC-47 main.3)."
            ),
            ocl=(
                "(preview.replaces->isEmpty() or calibrations[preview.replaces]->notEmpty()) and "
                "preview.group_reliabilities->forAll(r | PeopleView[r.person]->notEmpty() and "
                "speciesGroups[r.group]->notEmpty()) and preview.field_reliabilities->forAll(r | "
                "PeopleView[r.person]->notEmpty() and observationFields[r.field]->notEmpty()) and "
                "preview.model_precisions->forAll(m | ModelView[m.model]->notEmpty())"
            ),
            param="preview",
        ),
        Clause.postcondition(
            "Q1",
            "A new audit exists.",
            ocl="new_audit.new_instance_of(Audit)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The audit records when it was made.",
            ocl="new_audit^set_madeAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The audit names the rule version it ran under.",
            ocl="new_audit^add_ranUnder(rule_in_force)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "One disagreement exists for each field the audit sends to the experts.",
            ocl="preview.audit->forAll(a | new_disagreement.new_instance_of(AuditDisagreement))",
            guard="the audit found fields",
        ),
        Clause.postcondition(
            "Q5",
            "The disagreement names the audit model that found it.",
            ocl="preview.audit->forAll(a | new_disagreement^set_foundBy(a.found_by))",
            guard="the audit found fields",
        ),
        Clause.postcondition(
            "Q6",
            "The disagreement keeps how sure that model is.",
            ocl="preview.audit->forAll(a | new_disagreement^set_confidence(a.confidence))",
            guard="the audit found fields",
        ),
        Clause.postcondition(
            "Q7",
            "The disagreement belongs to the audit.",
            ocl="preview.audit->forAll(a | new_disagreement^add_audit(new_audit))",
            guard="the audit found fields",
        ),
        Clause.postcondition(
            "Q8",
            "The disagreement names the field of the sequence it doubts.",
            ocl=(
                "preview.audit->forAll(a | "
                "new_disagreement^add_fieldOfASequence(fieldsOfASequence[a.field]))"
            ),
            guard="the audit found fields",
        ),
        Clause.postcondition(
            "Q9",
            "The disagreement names the value the audit model prefers.",
            ocl=(
                "preview.audit->forAll(a | "
                "new_disagreement^add_preferredValue(preferredValueOf(a)))"
            ),
            guard="the audit found fields",
        ),
        Clause.postcondition(
            "Q10",
            "The audit names the annotators flagged for agreeing with the experts too often.",
            ocl="preview.flagged_annotators->forAll(x | new_audit^add_flaggedAnnotators(x))",
            guard="annotators are flagged",
        ),
    ),
)

TestContract = CONTRACT.tests()
