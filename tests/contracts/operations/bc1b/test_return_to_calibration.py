"""The contract tests of return_to_calibration, an operation of Annotation.

A coordinator returns to an earlier calibration, or to the starting values of the roles, and PACHA
saves it as a new calibration. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="return_to_calibration",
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
        Definition(
            "target_values",
            ocl=(
                "if target->notEmpty() then calibrations[target].values() else "
                "startingValuesOfRoles(rule_in_force) endif"
            ),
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
        Clause.precondition(
            "P3",
            (
                "She saw the warning that names the people whose values go back, and confirmed "
                "(UC-47 V5.2, UC-47 V5.3)."
            ),
            ocl="returnWarningConfirmed(coordinator, target)",
            param=None,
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
                "target_values.group_reliabilities->forAll(r | "
                "new_reliability.new_instance_of(GroupReliability))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The reliability takes the value PACHA learned.",
            ocl=(
                "target_values.group_reliabilities->forAll(r | "
                "new_reliability^set_value(r.reliability))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The reliability keeps the score on easy fields.",
            ocl=(
                "target_values.group_reliabilities->forAll(r | "
                "new_reliability^set_easyScore(r.easy_score))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q10",
            "The reliability keeps the score on hard fields.",
            ocl=(
                "target_values.group_reliabilities->forAll(r | "
                "new_reliability^set_hardScore(r.hard_score))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "A value held at a bound of its role's range is marked.",
            ocl=(
                "target_values.group_reliabilities->forAll(r | r.at_bound implies "
                "new_reliability^set_atBound(true))"
            ),
            guard="the value was held at a bound (D-708)",
        ),
        Clause.postcondition(
            "Q12",
            "The reliability belongs to the new calibration.",
            ocl=(
                "target_values.group_reliabilities->forAll(r | "
                "new_reliability^add_calibration(new_calibration))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            "The reliability names the person it describes.",
            ocl=(
                "target_values.group_reliabilities->forAll(r | "
                "new_reliability^add_person(r.person))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q14",
            "The reliability names the species group it concerns.",
            ocl=(
                "target_values.group_reliabilities->forAll(r | "
                "new_reliability^add_speciesGroup(speciesGroups[r.group]))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q15",
            "One reliability per person and field exists for each row of the preview.",
            ocl=(
                "target_values.field_reliabilities->forAll(r | "
                "new_reliability.new_instance_of(FieldReliability))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q16",
            "The reliability takes the value PACHA learned.",
            ocl=(
                "target_values.field_reliabilities->forAll(r | "
                "new_reliability^set_value(r.reliability))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q17",
            "The reliability keeps the score on easy fields.",
            ocl=(
                "target_values.field_reliabilities->forAll(r | "
                "new_reliability^set_easyScore(r.easy_score))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q18",
            "The reliability keeps the score on hard fields.",
            ocl=(
                "target_values.field_reliabilities->forAll(r | "
                "new_reliability^set_hardScore(r.hard_score))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q19",
            "A value held at a bound of its role's range is marked.",
            ocl=(
                "target_values.field_reliabilities->forAll(r | r.at_bound implies "
                "new_reliability^set_atBound(true))"
            ),
            guard="the value was held at a bound (D-708)",
        ),
        Clause.postcondition(
            "Q20",
            "The reliability belongs to the new calibration.",
            ocl=(
                "target_values.field_reliabilities->forAll(r | "
                "new_reliability^add_calibration(new_calibration))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q21",
            "The reliability names the person it describes.",
            ocl=(
                "target_values.field_reliabilities->forAll(r | "
                "new_reliability^add_person(r.person))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q22",
            "The reliability names the field it concerns.",
            ocl=(
                "target_values.field_reliabilities->forAll(r | "
                "new_reliability^add_field(observationFields[r.field]))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q23",
            "The calibration keeps each person's box weight and behaviour-span weight.",
            ocl=(
                "target_values.drawing_weights->forAll(w | "
                "new_calibration^add_weighedPeople(w.person) and "
                "new_calibration.drawingWeight[w.person]^set_boxMiss(1 / w.box_weight) and "
                "new_calibration.drawingWeight[w.person]^set_spanWeight(w.span_weight))"
            ),
            guard="the preview holds weights",
        ),
        Clause.postcondition(
            "Q24",
            "One precision exists for each model and category of the preview.",
            ocl=(
                "target_values.model_precisions->forAll(m | "
                "new_precision.new_instance_of(ModelPrecision))"
            ),
            guard="the preview holds precisions",
        ),
        Clause.postcondition(
            "Q25",
            "The precision takes the share that experts confirmed.",
            ocl=(
                "target_values.model_precisions->forAll(m | "
                "new_precision^set_precision(m.precision))"
            ),
            guard="the preview holds precisions",
        ),
        Clause.postcondition(
            "Q26",
            "The precision belongs to the new calibration.",
            ocl=(
                "target_values.model_precisions->forAll(m | "
                "new_precision^add_calibration(new_calibration))"
            ),
            guard="the preview holds precisions",
        ),
        Clause.postcondition(
            "Q27",
            "The precision names the model it measures.",
            ocl="target_values.model_precisions->forAll(m | new_precision^add_model(m.model))",
            guard="the preview holds precisions",
        ),
        Clause.postcondition(
            "Q28",
            "The precision names the category, a value of the field.",
            ocl=(
                "target_values.model_precisions->forAll(m | "
                "new_precision^add_value(valueNamed(m.category)))"
            ),
            guard="the preview holds precisions",
        ),
    ),
)

TestContract = CONTRACT.tests()
