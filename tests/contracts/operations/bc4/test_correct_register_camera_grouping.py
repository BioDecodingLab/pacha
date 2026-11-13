"""The contract tests of correct_register_camera_grouping, an operation of FieldRegister.

The coordinator moves a spelling that the Epicollect register used to the camera it belongs to,
which changes all its visits at once. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="correct_register_camera_grouping",
    query=False,
    definitions=(
        Definition(
            "a_camera",
            ocl="cameras[camera]",
            reads="own store",
        ),
        Definition(
            "the_spelling",
            ocl="Camera.allInstances().spellings->select(s | s.text = spelling)->any(true)",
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
            "A camera with this identifier exists and is not deleted (UC-12 V9.2, D-647).",
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.postcondition(
            "Q1",
            "The spelling that the register used now belongs to the camera.",
            ocl="the_spelling^replace_camera(a_camera)",
            guard="the spelling is already recorded for another camera",
        ),
        Clause.postcondition(
            "Q2",
            "A spelling exists for the camera, so the next register finds it (D-620).",
            ocl="new_spelling.new_instance_of(CameraSpelling)",
            guard="no camera records the spelling yet",
        ),
        Clause.postcondition(
            "Q3",
            "The new spelling carries the text the register used.",
            ocl="new_spelling^set_text(spelling)",
            guard="no camera records the spelling yet",
        ),
        Clause.postcondition(
            "Q4",
            "The new spelling belongs to the camera.",
            ocl="new_spelling^add_camera(a_camera)",
            guard="no camera records the spelling yet",
        ),
    ),
)

TestContract = CONTRACT.tests()
