"""The contract tests of accept_model, an operation of Models.

The expert accepts the model on a reviewed evaluation, with the threshold she kept or moved for each
category; the acceptance records the targets in force. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="accept_model",
    query=False,
    definitions=(
        Definition(
            "targets_now",
            ocl="acceptanceTargets->select(t | t.replacedBy->isEmpty())",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-25 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists (UC-25 main.3, UC-25 V2.1, UC-25 V8.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.precondition(
            "P3",
            (
                "An evaluation of this model with this identifier exists, and an expert reviewed "
                "it as worth accepting (UC-25 main.1, I-76)."
            ),
            ocl=(
                "evaluations[evaluation]->notEmpty() and evaluations[evaluation].model = "
                "models[model] and evaluations[evaluation].verdict.value = #WorthAccepting"
            ),
            param="evaluation",
        ),
        Clause.precondition(
            "P4",
            "Each category named is a category the model can predict (UC-25 main.3).",
            ocl="thresholds->forAll(t | models[model].predictedValues()->includes(t.category))",
            param="thresholds",
        ),
        Clause.precondition(
            "P5",
            (
                "The model is Registered, or an imported public model in use and marked untested "
                "(UC-25 pre, UC-25 V8, D-851)."
            ),
            ocl=(
                "models[model].state = #Registered or (models[model].state = #Current and "
                "models[model].untested)"
            ),
            param=None,
        ),
        Clause.precondition(
            "P6",
            (
                "No threshold is given for a detector, which keeps one detection threshold set at "
                "UC-26 (UC-25 main.3, D-965)."
            ),
            ocl="models[model].oclIsKindOf(Detector) implies thresholds->isEmpty()",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.ModelAlreadyDecided,
            (
                "Another expert's decision on the model reached the cloud store first (UC-25 E3, "
                "D-841, D-370)."
            ),
            ocl="models[model].decision->notEmpty() IMPLIES raise ModelAlreadyDecided",
        ),
        Clause.exception(
            "X2",
            errors.VersionHasNoTestStations,
            "The dataset version of the evaluation holds back no station (UC-25 E4, D-659, I-45).",
            ocl=(
                "not evaluations[evaluation].datasetVersion.hasTestStations IMPLIES raise "
                "VersionHasNoTestStations"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new acceptance exists.",
            ocl="new_acceptance.new_instance_of(Acceptance)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The acceptance records when it was made.",
            ocl="new_acceptance^set_decidedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The acceptance names its model.",
            ocl="new_acceptance^add_model(models[model])",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The acceptance names the expert who made it.",
            ocl="new_acceptance^add_decidedBy(expert)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The acceptance rests on the evaluation.",
            ocl="new_acceptance^add_restsOn(evaluations[evaluation])",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The acceptance records the acceptance targets in force.",
            ocl="targets_now->forAll(t | new_acceptance^add_targetsInForce(t))",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            (
                "The acceptance keeps, for each category, its threshold, the recommended one, "
                "whether it was checked, its precision and its test tracks."
            ),
            ocl=(
                "thresholds->forAll(t | new_acceptance^add_acceptedCategories(t.category) and "
                "new_acceptance.acceptedCategory[t.category]^set_threshold(t.threshold) and "
                "new_acceptance.acceptedCategory[t.category]^set_recommendedThreshold(evaluationRec"
                "ommended(evaluation, "
                "t.category)) and "
                "new_acceptance.acceptedCategory[t.category]^set_thresholdUnchecked(evaluationUnche"
                "cked(evaluation, "
                "t.category)) and "
                "new_acceptance.acceptedCategory[t.category]^set_precision(evaluationPrecision(eval"
                "uation, "
                "t.category)) and "
                "new_acceptance.acceptedCategory[t.category]^set_testTracks(evaluationTestTracks(ev"
                "aluation, "
                "t.category)))"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
