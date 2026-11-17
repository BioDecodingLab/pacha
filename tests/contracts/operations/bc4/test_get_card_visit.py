"""The contract tests of get_card_visit, an operation of FieldRegister.

The operation returns the visit that the card folder belongs to. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_card_visit",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
                "QA-5, UC-13 pre)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A registered visit holds the card; otherwise the card's visits are not in PACHA "
                "yet (UC-14 V7.1, UC-14 V11.1)."
            ),
            ocl="registeredVisitOfCard(card_folder)->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: visit, action, moment, "
                "camera, deployment, deployment_state, station."
            ),
            ocl=(
                "let v = registeredVisitOfCard(card_folder) in Tuple{visit = v.id, action = "
                "v.action, moment = v.moment, camera = v.deployment.camera.id, deployment = "
                "v.deployment.id, deployment_state = v.deployment.state, station = "
                "v.deployment.station.code}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
