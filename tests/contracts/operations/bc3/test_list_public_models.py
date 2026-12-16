"""The contract tests of list_public_models, an operation of Models.

The operation lists the public models of the module's table, which ships with the version, so the
query reaches no network. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_public_models",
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
                "The result holds the fields that its definition gives: public_source, "
                "weights_file, model_name, model_version, model_size."
            ),
            ocl=(
                "publicModels->sortedBy(p | Tuple{source = p.publicSource, name = p.name, version "
                "= p.version, size = p.modelSize})->collect(p | Tuple{public_source = "
                "p.publicSource, weights_file = None, model_name = p.name, model_version = "
                "p.version, model_size = p.modelSize})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
