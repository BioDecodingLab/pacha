"""The contract tests of delete_camera, an operation of FieldRegister.

The coordinator deletes a camera and keeps its record for restoring; deployments that name it keep
the reference. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="delete_camera",
    query=False,
    definitions=(
        Definition(
            "a_camera",
            ocl="cameras[camera]",
            reads="own store",
        ),
        Definition(
            "naming",
            ocl="a_camera.deployments->select(x | x.deletedAt->isEmpty())",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-12 pre, "
                "QA-5)."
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
                "A camera with this identifier exists and is not deleted (UC-12 Delete, step 1, "
                "UC-12 E3.2)."
            ),
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.exception(
            "X1",
            errors.WarningNotConfirmed,
            (
                "Deployments that are not deleted name the camera and the warning is not confirmed "
                "(UC-12 E3, D-617, D-228)."
            ),
            ocl="(naming->notEmpty() and not warning_confirmed) IMPLIES raise WarningNotConfirmed",
        ),
        Clause.postcondition(
            "Q1",
            (
                "The camera keeps the time of its deletion and leaves the lists; the record stays "
                "for restoring (D-228)."
            ),
            ocl="a_camera^set_deletedAt(TrustedClock.now())",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
