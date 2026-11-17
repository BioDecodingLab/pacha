"""The contract tests of list_model_uses, an operation of Models.

The operation lists what keeps the model from deletion: an evaluation, a run, an acceptance, its
place as the current model of a job, a classifier that reads its boxes, or a configured training
run. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="list_model_uses",
    query=True,
    definitions=(
        Definition(
            "m",
            ocl="models[model]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-28 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists (UC-28 E9.1, UC-28 E10.1, UC-29 V2.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: use_kind, since, "
                "other_model, training_run, job."
            ),
            ocl=(
                "m.evaluations->collect(e | use(#Evaluation, e)) "
                "->union(m.inferenceRuns->collect(r | use(#Run, r)))->union(m.decision->select(d | "
                "d.oclIsKindOf(Acceptance))->collect(d | use(#Acceptance, "
                "d)))->union(m.currentJobs->collect(j | use(#CurrentModelOfJob, "
                "j)))->union(m.classifiers->collect(c | use(#DetectorOfClassifier, "
                "c)))->union(m.runsBasedOn->select(t | t.state = #Configured)->collect(t | "
                "use(#BaseOfConfiguredRun, t)))"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
