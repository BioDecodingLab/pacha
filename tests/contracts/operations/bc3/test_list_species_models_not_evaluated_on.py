"""The contract tests of list_species_models_not_evaluated_on, an operation of Models.

The operation lists the species models that no evaluation has used with the detector. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_species_models_not_evaluated_on",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-26 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A detector with this identifier exists (UC-26 E5.1).",
            ocl="models[detector]->notEmpty() and models[detector].oclIsKindOf(Detector)",
            param="detector",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: value.",
            ocl=(
                "currentSpeciesModels()->select(c | evaluations->forAll(e | e.model <> c or "
                "e.detectorInUse <> models[detector]))->collect(c | c.id)"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
