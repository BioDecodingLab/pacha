"""The contract tests of list_registered_models, an operation of Models.

The operation lists every model of the organisation in any state, with its kind, jobs, origin and
weights; a model whose weights were retired keeps its row. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_registered_models",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or ML practitioner role "
                "(UC-27 pre, UC-28 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #MLPractitioner)"
            ),
            param="member",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: model, model_name, "
                "model_version, model_size, model_kind, jobs, state, public_source, trained_here, "
                "dataset_version_name, weights_retired, untested, local_use_only."
            ),
            ocl=(
                "models->sortedBy(m | Tuple{rank = Sequence{#Current, #Accepted, #Registered, "
                "#Superseded, #Rejected}->indexOf(m.state), name = m.name.folded(), version = "
                "m.version.folded(), size = if m.modelSize->isEmpty() then '' else "
                "m.modelSize.folded() endif})->collect(m | Tuple{model = m.id, model_name = "
                "m.name, model_version = m.version, model_size = m.modelSize, model_kind = if "
                "m.oclIsKindOf(Detector) then #Detector else #Classifier endif, jobs = m.jobs.id, "
                "state = m.state, public_source = m.publicSource, trained_here = "
                "m.trainingRun->notEmpty(), dataset_version_name = "
                "m.trainingRun.datasetVersion.name, weights_retired = m.weightsRetired, untested = "
                "m.untested, local_use_only = m.localUseOnly})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
