"""The contract tests of start_experiment_series, an operation of Models.

The ML practitioner starts the runs of an experiment series on growing shares of a version's
training tracks or growing numbers of its stations; the first runs and the others queue behind it.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="start_experiment_series",
    query=False,
    definitions=(
        Definition(
            "plan",
            ocl="experimentSeriesPlan(series)",
            reads="own store and views",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-29 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "The dataset version of the series exists (UC-29 V7.3).",
            ocl="datasetVersions[series.dataset_version]->notEmpty()",
            param="series",
        ),
        Clause.precondition(
            "P3",
            "Every run of the plan passes the configuration check (UC-29 V7.2, UC-29 E1).",
            ocl="plan.runs->forAll(p | listConfigurationProblems(p.configuration)->isEmpty())",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "One new training run exists for each run of the plan.",
            ocl="plan.runs->forAll(p | p.new_run.new_instance_of(TrainingRun))",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The run keeps the most epochs it may train.",
            ocl="plan.runs->forAll(p | new_run^set_maxEpochs(p.configuration.epochs))",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The run keeps its learning rate.",
            ocl="plan.runs->forAll(p | new_run^set_learningRate(p.configuration.learning_rate))",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The run keeps the size of its base model, or the size chosen for a run from scratch.",
            ocl=(
                "plan.runs->forAll(p | new_run^set_modelSize(if "
                "p.configuration.base_model->notEmpty() then "
                "models[p.configuration.base_model].modelSize else p.configuration.model_size "
                "endif))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The run keeps its input size.",
            ocl="plan.runs->forAll(p | new_run^set_inputSize(p.configuration.input_size))",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The run keeps its training batch size.",
            ocl="plan.runs->forAll(p | new_run^set_batchSize(p.configuration.batch_size))",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The run keeps the seed of its random draws.",
            ocl="plan.runs->forAll(p | new_run^set_seed(drawSeed(p.configuration)))",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The run keeps the rule that draws its training tracks.",
            ocl=(
                "plan.runs->forAll(p | new_run^set_trackDrawRule(trackDrawRuleOf(p.configuration)))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The run keeps its patience.",
            ocl="plan.runs->forAll(p | new_run^set_patience(p.configuration.patience))",
            guard="p.configuration.patience <> 10",
        ),
        Clause.postcondition(
            "Q10",
            "A run from scratch keeps its architecture.",
            ocl="plan.runs->forAll(p | new_run^set_architecture(p.configuration.architecture))",
            guard="p.configuration.base_model->isEmpty() (I-77)",
        ),
        Clause.postcondition(
            "Q11",
            "The run names the dataset version it trains on.",
            ocl=(
                "plan.runs->forAll(p | "
                "new_run^add_datasetVersion(datasetVersions[p.configuration.dataset_version]))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q12",
            "The run names the person who started it.",
            ocl="plan.runs->forAll(p | new_run^add_startedBy(ml_practitioner))",
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            "The run names the fields the model will learn.",
            ocl="plan.runs->forAll(p | new_run^add_learnedFields(p.configuration.learned_fields))",
            guard=None,
        ),
        Clause.postcondition(
            "Q14",
            "The run names the tracks of the version's training stations that it trains on.",
            ocl=(
                "plan.runs->forAll(p | "
                "new_run^add_trainingTracks(datasetVersions[p.configuration.dataset_version].traini"
                "ngTracks(p.configuration.learned_fields)))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q15",
            "The run names its base model.",
            ocl="plan.runs->forAll(p | new_run^add_baseModel(models[p.configuration.base_model]))",
            guard="p.configuration.base_model->notEmpty() (I-77)",
        ),
        Clause.postcondition(
            "Q16",
            (
                "The first run is Running when the hardware is free and this computer holds the "
                "training pack, and the others are Queued behind it; without the pack every run is "
                "Queued (D-1096)."
            ),
            ocl=(
                "plan.runs->forAll(p | p.new_run^set_state(if p = plan.runs->first() and "
                "holdsTrainingPack() then #Running else #Queued endif))"
            ),
            guard="the hardware is free",
        ),
        Clause.postcondition(
            "Q17",
            "The first run's period opens now.",
            ocl="plan.runs->first().new_run^set_period(Interval{TrustedClock.now(), null})",
            guard="the hardware is free and this computer holds the training pack (D-1096)",
        ),
    ),
)

TestContract = CONTRACT.tests()
