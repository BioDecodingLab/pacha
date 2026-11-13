"""The contract tests of create_camera, an operation of FieldRegister.

The coordinator registers a camera with its identifier and, where she gave them, its make, model,
owner, serial number and comment. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="create_camera",
    query=False,
    definitions=(
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="view of BC2",
        ),
        Definition(
            "the_make",
            ocl=(
                "if makes[details.camera_make]->notEmpty() then makes[details.camera_make] else "
                "new_make endif"
            ),
            reads="own store",
        ),
        Definition(
            "the_model",
            ocl=(
                "if models[the_make, details.camera_model]->notEmpty() then models[the_make, "
                "details.camera_model] else new_model endif"
            ),
            reads="own store",
        ),
        Definition(
            "the_owner",
            ocl=(
                "if owners[details.owner]->notEmpty() then owners[details.owner] else new_owner "
                "endif"
            ),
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
            "A camera that names a model also names its make (UC-12 Create, step 1, D-623).",
            ocl="details.camera_model->notEmpty() implies details.camera_make->notEmpty()",
            param="details",
        ),
        Clause.precondition(
            "P3",
            (
                "A make, model or owner that is new is not close to one already recorded, or she "
                "kept her spelling as new after PACHA named the recorded one (UC-12 E6, UC-12 "
                "Create, step 1, D-623)."
            ),
            ocl="closeNames(details)->isEmpty() or keptAsNew(details)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.CameraIdentifierInUse,
            "Another camera that is not deleted holds the identifier (UC-12 E1, I-03, D-789).",
            ocl=(
                "Camera.allInstances()->exists(c | c.deletedAt->isEmpty() and c.identifier = "
                "details.identifier) IMPLIES raise CameraIdentifierInUse"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new camera exists.",
            ocl="new_camera.new_instance_of(Camera)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The camera carries the label written on it.",
            ocl="new_camera^set_identifier(details.identifier)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The camera belongs to the organisation.",
            ocl="new_camera^add_organisation(org)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The camera keeps the serial number she gave.",
            ocl="new_camera^set_serialNumber(details.serial_number)",
            guard="details.serial_number is given",
        ),
        Clause.postcondition(
            "Q5",
            "The camera keeps the comment she gave.",
            ocl="new_camera^set_comment(details.comment)",
            guard="details.comment is given",
        ),
        Clause.postcondition(
            "Q6",
            "A new make exists on the list the coordinator extends.",
            ocl="new_make.new_instance_of(CameraMake)",
            guard="details.camera_make is given and no make of that name is recorded",
        ),
        Clause.postcondition(
            "Q7",
            "The new make carries the name she typed.",
            ocl="new_make^set_name(details.camera_make)",
            guard="details.camera_make is given and no make of that name is recorded",
        ),
        Clause.postcondition(
            "Q8",
            "The new make belongs to the organisation.",
            ocl="new_make^add_organisation(OrganisationView.current)",
            guard="details.camera_make is given and no make of that name is recorded",
        ),
        Clause.postcondition(
            "Q9",
            "A new model exists on the list, under its make.",
            ocl="new_model.new_instance_of(CameraModel)",
            guard=(
                "details.camera_model is given and no model of that name is recorded for its make"
            ),
        ),
        Clause.postcondition(
            "Q10",
            "The new model carries the name she typed.",
            ocl="new_model^set_name(details.camera_model)",
            guard=(
                "details.camera_model is given and no model of that name is recorded for its make"
            ),
        ),
        Clause.postcondition(
            "Q11",
            "The new model belongs to its make.",
            ocl="new_model^add_cameraMake(the_make)",
            guard=(
                "details.camera_model is given and no model of that name is recorded for its make"
            ),
        ),
        Clause.postcondition(
            "Q12",
            "A new owner exists on the list.",
            ocl="new_owner.new_instance_of(Owner)",
            guard="details.owner is given and no owner of that name is recorded",
        ),
        Clause.postcondition(
            "Q13",
            "The new owner carries the name she typed.",
            ocl="new_owner^set_name(details.owner)",
            guard="details.owner is given and no owner of that name is recorded",
        ),
        Clause.postcondition(
            "Q14",
            "The new owner gets the short code that starts its cameras' names.",
            ocl="new_owner^set_code(ownerCode(details.owner))",
            guard="details.owner is given and no owner of that name is recorded",
        ),
        Clause.postcondition(
            "Q15",
            "The new owner belongs to the organisation.",
            ocl="new_owner^add_organisation(OrganisationView.current)",
            guard="details.owner is given and no owner of that name is recorded",
        ),
        Clause.postcondition(
            "Q16",
            "The camera takes the make she gave.",
            ocl="new_camera^add_cameraMake(the_make)",
            guard="details.camera_make is given",
        ),
        Clause.postcondition(
            "Q17",
            "The camera takes the model she gave.",
            ocl="new_camera^add_cameraModel(the_model)",
            guard="details.camera_model is given",
        ),
        Clause.postcondition(
            "Q18",
            "The camera takes the owner she gave.",
            ocl="new_camera^add_owner(the_owner)",
            guard="details.owner is given",
        ),
        Clause.postcondition(
            "Q19",
            "A registration event exists, from which the camera's first state follows.",
            ocl="new_event.new_instance_of(CameraEvent)",
            guard=None,
        ),
        Clause.postcondition(
            "Q20",
            "The first event of the camera is its registration.",
            ocl="new_event^set_kind(#registered)",
            guard=None,
        ),
        Clause.postcondition(
            "Q21",
            "The event is dated today by PACHA's clock.",
            ocl="new_event^set_date(TrustedClock.now().date)",
            guard=None,
        ),
        Clause.postcondition(
            "Q22",
            "The event belongs to the new camera.",
            ocl="new_event^add_camera(new_camera)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
