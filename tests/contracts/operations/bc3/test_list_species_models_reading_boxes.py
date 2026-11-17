"""The contract tests of list_species_models_reading_boxes, an operation of Models.

The operation lists the species models that read the boxes of the detector. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_species_models_reading_boxes",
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
            "A detector with this identifier exists (UC-27 E6.1).",
            ocl="models[detector]->notEmpty() and models[detector].oclIsKindOf(Detector)",
            param="detector",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: value.",
            ocl="models[detector].classifiers->collect(c | c.id)",
        ),
    ),
)

TestContract = CONTRACT.tests()
