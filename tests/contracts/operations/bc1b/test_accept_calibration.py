"""The contract tests of accept_calibration, an operation of Annotation.

A coordinator accepts the calibration that PACHA computed, signs it and saves its audit. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="accept_calibration",
    query=False,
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
        Clause.precondition(
            "P3",
            "At least one expert-confirmed field is in the local store (UC-47 pre, UC-47 E1).",
            ocl="expertConfirmedFields()->notEmpty()",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.RuleChangedDuringReview,
            (
                "The rule version in force is not the version the preview was computed under "
                "(UC-47 E3, D-370)."
            ),
            ocl=(
                "rule_in_force.number <> preview.rule_version IMPLIES raise RuleChangedDuringReview"
            ),
        ),
        Clause.exception(
            "X2",
            errors.AnswersChangedSincePreview,
            "Answers arrived or changed after the preview was computed (UC-47 E5).",
            ocl=(
                "answersChangedSince(preview.since_first_computed) IMPLIES raise "
                "AnswersChangedSincePreview"
            ),
        ),
        Clause.exception(
            "X3",
            errors.AnotherCalibrationArrived,
            (
                "Another coordinator's calibration that replaces the same one reached this "
                "computer (UC-47 E6, D-370)."
            ),
            ocl=(
                "calibrations->exists(c | c.replaced = counted and c.id <> preview.calibration) "
                "IMPLIES raise AnotherCalibrationArrived"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new calibration exists.",
            ocl="new_calibration.new_instance_of(Calibration)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The calibration records when the coordinator signed it.",
            ocl="new_calibration^set_signedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            (
                "The calibration takes its arrival time, the later of the two notary stamps of its "
                "record file or a coordinator's witness while no notary answers, from which it "
                "applies (D-371, D-908)."
            ),
            ocl="new_calibration^set_arrivedAt(CloudStamp.of(new_calibration))",
            guard="the cloud store stamps the record on arrival (D-370)",
        ),
        Clause.postcondition(
            "Q4",
            "The calibration names the rule version it was computed under.",
            ocl="new_calibration^add_computedUnder(rule_in_force)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The calibration names the coordinator who signed it.",
            ocl="new_calibration^add_acceptedBy(coordinator)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The calibration names the calibration it replaces.",
            ocl="new_calibration^add_replaced(counted)",
            guard="a calibration is counted now",
        ),
        Clause.postcondition(
            "Q7",
            "One reliability per person and species group exists for each row of the preview.",
            ocl=(
                "preview.group_reliabilities->forAll(r | "
                "new_reliability.new_instance_of(GroupReliability))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The reliability takes the value PACHA learned.",
            ocl="preview.group_reliabilities->forAll(r | new_reliability^set_value(r.reliability))",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The reliability keeps the score on easy fields.",
            ocl=(
                "preview.group_reliabilities->forAll(r | "
                "new_reliability^set_easyScore(r.easy_score))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q10",
            "The reliability keeps the score on hard fields.",
            ocl=(
                "preview.group_reliabilities->forAll(r | "
                "new_reliability^set_hardScore(r.hard_score))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "A value held at a bound of its role's range is marked.",
            ocl=(
                "preview.group_reliabilities->forAll(r | r.at_bound implies "
                "new_reliability^set_atBound(true))"
            ),
            guard="the value was held at a bound (D-708)",
        ),
        Clause.postcondition(
            "Q12",
            "The reliability belongs to the new calibration.",
            ocl=(
                "preview.group_reliabilities->forAll(r | "
                "new_reliability^add_calibration(new_calibration))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            "The reliability names the person it describes.",
            ocl="preview.group_reliabilities->forAll(r | new_reliability^add_person(r.person))",
            guard=None,
        ),
        Clause.postcondition(
            "Q14",
            "The reliability names the species group it concerns.",
            ocl=(
                "preview.group_reliabilities->forAll(r | "
                "new_reliability^add_speciesGroup(speciesGroups[r.group]))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q15",
            "One reliability per person and field exists for each row of the preview.",
            ocl=(
                "preview.field_reliabilities->forAll(r | "
                "new_reliability.new_instance_of(FieldReliability))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q16",
            "The reliability takes the value PACHA learned.",
            ocl="preview.field_reliabilities->forAll(r | new_reliability^set_value(r.reliability))",
            guard=None,
        ),
        Clause.postcondition(
            "Q17",
            "The reliability keeps the score on easy fields.",
            ocl=(
                "preview.field_reliabilities->forAll(r | "
                "new_reliability^set_easyScore(r.easy_score))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q18",
            "The reliability keeps the score on hard fields.",
            ocl=(
                "preview.field_reliabilities->forAll(r | "
                "new_reliability^set_hardScore(r.hard_score))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q19",
            "A value held at a bound of its role's range is marked.",
            ocl=(
                "preview.field_reliabilities->forAll(r | r.at_bound implies "
                "new_reliability^set_atBound(true))"
            ),
            guard="the value was held at a bound (D-708)",
        ),
        Clause.postcondition(
            "Q20",
            "The reliability belongs to the new calibration.",
            ocl=(
                "preview.field_reliabilities->forAll(r | "
                "new_reliability^add_calibration(new_calibration))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q21",
            "The reliability names the person it describes.",
            ocl="preview.field_reliabilities->forAll(r | new_reliability^add_person(r.person))",
            guard=None,
        ),
        Clause.postcondition(
            "Q22",
            "The reliability names the field it concerns.",
            ocl=(
                "preview.field_reliabilities->forAll(r | "
                "new_reliability^add_field(observationFields[r.field]))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q23",
            "The calibration keeps each person's box weight and behaviour-span weight.",
            ocl=(
                "preview.drawing_weights->forAll(w | new_calibration^add_weighedPeople(w.person) "
                "and new_calibration.drawingWeight[w.person]^set_boxMiss(1 / w.box_weight) and "
                "new_calibration.drawingWeight[w.person]^set_spanWeight(w.span_weight))"
            ),
            guard="the preview holds weights",
        ),
        Clause.postcondition(
            "Q24",
            "One precision exists for each model and category of the preview.",
            ocl=(
                "preview.model_precisions->forAll(m | "
                "new_precision.new_instance_of(ModelPrecision))"
            ),
            guard="the preview holds precisions",
        ),
        Clause.postcondition(
            "Q25",
            "The precision takes the share that experts confirmed.",
            ocl="preview.model_precisions->forAll(m | new_precision^set_precision(m.precision))",
            guard="the preview holds precisions",
        ),
        Clause.postcondition(
            "Q26",
            "The precision belongs to the new calibration.",
            ocl=(
                "preview.model_precisions->forAll(m | "
                "new_precision^add_calibration(new_calibration))"
            ),
            guard="the preview holds precisions",
        ),
        Clause.postcondition(
            "Q27",
            "The precision names the model it measures.",
            ocl="preview.model_precisions->forAll(m | new_precision^add_model(m.model))",
            guard="the preview holds precisions",
        ),
        Clause.postcondition(
            "Q28",
            "The precision names the category, a value of the field.",
            ocl=(
                "preview.model_precisions->forAll(m | "
                "new_precision^add_value(valueNamed(m.category)))"
            ),
            guard="the preview holds precisions",
        ),
        Clause.postcondition(
            "Q29",
            "A new audit exists.",
            ocl="new_audit.new_instance_of(Audit)",
            guard=None,
        ),
        Clause.postcondition(
            "Q30",
            "The audit records when it was made.",
            ocl="new_audit^set_madeAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q31",
            "The audit names the rule version it ran under.",
            ocl="new_audit^add_ranUnder(rule_in_force)",
            guard=None,
        ),
        Clause.postcondition(
            "Q32",
            "One disagreement exists for each field the audit sends to the experts.",
            ocl="preview.audit->forAll(a | new_disagreement.new_instance_of(AuditDisagreement))",
            guard="the audit found fields",
        ),
        Clause.postcondition(
            "Q33",
            "The disagreement names the audit model that found it.",
            ocl="preview.audit->forAll(a | new_disagreement^set_foundBy(a.found_by))",
            guard="the audit found fields",
        ),
        Clause.postcondition(
            "Q34",
            "The disagreement keeps how sure that model is.",
            ocl="preview.audit->forAll(a | new_disagreement^set_confidence(a.confidence))",
            guard="the audit found fields",
        ),
        Clause.postcondition(
            "Q35",
            "The disagreement belongs to the audit.",
            ocl="preview.audit->forAll(a | new_disagreement^add_audit(new_audit))",
            guard="the audit found fields",
        ),
        Clause.postcondition(
            "Q36",
            "The disagreement names the field of the sequence it doubts.",
            ocl=(
                "preview.audit->forAll(a | "
                "new_disagreement^add_fieldOfASequence(fieldsOfASequence[a.field]))"
            ),
            guard="the audit found fields",
        ),
        Clause.postcondition(
            "Q37",
            "The disagreement names the value the audit model prefers.",
            ocl=(
                "preview.audit->forAll(a | "
                "new_disagreement^add_preferredValue(preferredValueOf(a)))"
            ),
            guard="the audit found fields",
        ),
        Clause.postcondition(
            "Q38",
            "The audit names the annotators flagged for agreeing with the experts too often.",
            ocl="preview.flagged_annotators->forAll(x | new_audit^add_flaggedAnnotators(x))",
            guard="annotators are flagged",
        ),
        Clause.postcondition(
            "Q39",
            "The calibration names the audit that was saved with it.",
            ocl="new_calibration^add_audit(new_audit)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
