"""The contract tests of record_hpc_inference_run, an operation of Models.

The person records an inference run that will run on a high-performance computer (HPC), before the
job kit leaves: one run per batch, or one run over the cards, deployments or survey she chose. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="record_hpc_inference_run",
    query=False,
    definitions=(
        Definition(
            "plan",
            ocl="planRuns(member, request)",
            reads="own store and views",
        ),
        Definition(
            "jobModels",
            ocl=(
                "for each planned run: the current model of each job (A210), the comparison model "
                "when one is set (A211), and request.named_model in its job's place"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the ML practitioner or the "
                "coordinator role (UC-33 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #MLPractitioner or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "Every card, deployment, survey and batch that request.scope names exists (UC-33 "
                "pre, UC-33 main.1)."
            ),
            ocl=(
                "request.scope.cards->forAll(c | CardView[c]->notEmpty()) and "
                "request.scope.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "(request.scope.survey->notEmpty() implies "
                "SurveyView[request.scope.survey]->notEmpty()) and request.scope.batches->forAll(b "
                "| BatchView[b]->notEmpty())"
            ),
            param="request",
        ),
        Clause.precondition(
            "P3",
            (
                "A named model, when given, is Accepted, or Superseded with its weights not "
                "retired (UC-33 pre, UC-33 V1.1)."
            ),
            ocl=(
                "request.named_model->notEmpty() implies (models[request.named_model].state = "
                "#Accepted or (models[request.named_model].state = #Superseded and not "
                "models[request.named_model].weightsRetired))"
            ),
            param="request",
        ),
        Clause.precondition(
            "P4",
            "Without a named model, each job of the plan has a current model (UC-33 pre).",
            ocl=(
                "request.named_model->isEmpty() implies plan.jobs->forAll(j | "
                "j.currentModel->notEmpty())"
            ),
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "The plan holds a sequence that lacks the usual result of a model of the run, and "
                "a medium PACHA can read (UC-33 E7, UC-33 E9)."
            ),
            ocl="plan.runs->exists(p | p.sequences_to_classify > 0 and p.media_to_classify > 0)",
            param=None,
        ),
        Clause.precondition(
            "P6",
            (
                "PACHA does not refuse the kit: her account opens neither the coordinators' folder "
                "nor the third folder, and no model of the plan is for local use only (UC-33 V6.1, "
                "UC-33 V6.2, UC-33 E11)."
            ),
            ocl="jobKitRefusal(member, plan.models)->isEmpty()",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.ModelWeightsDeleted,
            "A model of the plan has its weights retired (UC-33 E12, UC-27).",
            ocl="plan.models->exists(m | m.weightsRetired) IMPLIES raise ModelWeightsDeleted",
        ),
        Clause.postcondition(
            "Q1",
            "One new inference run exists for each planned run.",
            ocl="plan.runs->forAll(p | p.new_run.new_instance_of(InferenceRun))",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "Each run names the person who started it.",
            ocl="new_run^add_startedBy(member)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            (
                "Each run uses each model of its plan, through a ModelUse that keeps the model's "
                "role, whether it was untested, and a detector's threshold at the start."
            ),
            ocl=(
                "p.models->forAll(m | new_run^add_models(m) and "
                "new_run.modelUse[m]^set_role(p.roleOf(m)) and "
                "new_run.modelUse[m]^set_untestedWhenRun(m.untested) and (m.oclIsTypeOf(Detector) "
                "implies new_run.modelUse[m]^set_detectionThreshold(m.detectionThreshold)))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "A run planned for a batch names that batch.",
            ocl="p.batch->notEmpty() implies new_run^add_batch(p.batch)",
            guard="the scope names batches (UC-33 V2)",
        ),
        Clause.postcondition(
            "Q5",
            "A run without a batch names the cards, deployments or survey she chose.",
            ocl=(
                "p.batch->isEmpty() implies (new_run^add_cards(request.scope.cards) and "
                "new_run^add_deployments(request.scope.deployments) and "
                "(request.scope.survey->notEmpty() implies "
                "new_run^add_survey(request.scope.survey)))"
            ),
            guard="the scope names no batch",
        ),
        Clause.postcondition(
            "Q6",
            "Each run is out on an HPC.",
            ocl="plan.runs->forAll(p | p.new_run^set_state(#OutOnAnHpc))",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
