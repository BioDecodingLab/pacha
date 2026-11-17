"""The contract tests of list_blocking_runs, an operation of Models.

The operation lists the runs that still need the model's weights: inference runs, evaluations,
training runs and configured training runs that take the model as base. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_blocking_runs",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or the ML practitioner "
                "role (UC-27 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #MLPractitioner)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A model with this identifier exists (UC-27 E2.1).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: run, kind, state.",
            ocl=(
                "(inferenceRuns->select(r | r.models->includes(models[model]) and r.state <> "
                "#Finished and r.state <> #Failed)->collect(r | Tuple{run = r.id, kind = "
                "#InferenceRun, state = r.state}))->union(evaluations->select(e | (e.model = "
                "models[model] or e.modelInUse = models[model]) and e.state <> #Finished and "
                "e.state <> #Failed)->collect(e | Tuple{run = e.id, kind = #Evaluation, state = "
                "e.state}))->union(models[model].runsBasedOn->select(t | t.state <> #Finished and "
                "t.state <> #Failed)->collect(t | Tuple{run = t.id, kind = if t.state = "
                "#Configured then #ConfiguredTrainingRun else #TrainingRun endif, state = "
                "t.state}))"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
