"""The contract tests of list_cameras, an operation of FieldRegister.

The operation lists the cameras of the organisation that are not deleted, narrowed by state and
owner when given. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_cameras",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-12 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "When an owner is given, it exists (UC-12 Delete, step 2, UC-12 Listing, step 1).",
            ocl="owner->notEmpty() implies owners[owner]->notEmpty()",
            param="owner",
        ),
        Clause.precondition(
            "P3",
            "Only a coordinator filters by owner (UC-12 Listing, step 1, D-616, D-635).",
            ocl="owner->notEmpty() implies PeopleView[member].rolesInForce->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: camera, identifier, "
                "camera_make, camera_model, owner, state, station, deleted."
            ),
            ocl=(
                "Camera.allInstances()->select(c | c.deletedAt->isEmpty() and (state->isEmpty() or "
                "c.state = state) and (owner->isEmpty() or c.owner.id = owner))->collect(c | "
                "Tuple{camera = c.id, identifier = c.identifier, camera_make = c.cameraMake.name, "
                "camera_model = c.cameraModel.name, owner = c.owner.name, state = c.state, station "
                "= c.deployments->select(x | x.state = #Active)->collect(x | "
                "x.station.code)->any(true), deleted = c.deletedAt->notEmpty()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
