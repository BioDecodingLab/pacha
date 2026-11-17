"""The contract tests of get_model_summary, an operation of Models.

The operation returns the model registered under the name, version and size, with its provenance,
licence, mapping and what it declared about the organisation's photos. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_model_summary",
    query=True,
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
        Clause.result(
            (
                "The result holds the fields that its definition gives: model, model_name, "
                "model_version, model_size, state, registered_on, provenance, licence, "
                "local_use_only, mapping, declared_training, training_can_start, "
                "detection_threshold."
            ),
            ocl=(
                "models->any(m | m.name = model_name and m.version = model_version and m.modelSize "
                "= model_size)->collect(m | Tuple{model = m.id, model_name = m.name, model_version "
                "= m.version, model_size = m.modelSize, state = m.state, registered_on = "
                "m.registrationRecord().madeAt, provenance = m.provenance, licence = m.licence, "
                "local_use_only = m.localUseOnly, mapping = m.mapping(), declared_training = "
                "m.declaredTraining(), training_can_start = m.architecture->notEmpty(), "
                "detection_threshold = m.detectionThreshold})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
