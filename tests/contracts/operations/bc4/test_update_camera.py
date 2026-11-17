"""The contract tests of update_camera, an operation of FieldRegister.

The coordinator corrects the identifier, make, model, serial number, owner or comment of a camera.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="update_camera",
    query=False,
    definitions=(
        Definition(
            "a_camera",
            ocl="cameras[camera]",
            reads="own store",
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
        Definition(
            "seen_record",
            ocl=(
                "the record of a_camera that coordinator read last (D-580, the record a change "
                "supersedes)"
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
            (
                "A camera with this identifier exists and is not deleted (UC-12 Update, step 1, "
                "UC-12 V6.2)."
            ),
            ocl="cameras[camera]->notEmpty() and cameras[camera].deletedAt->isEmpty()",
            param="camera",
        ),
        Clause.precondition(
            "P3",
            "A camera that names a model also names its make (UC-12 Update, step 1, D-623).",
            ocl="details.camera_model->notEmpty() implies details.camera_make->notEmpty()",
            param="details",
        ),
        Clause.precondition(
            "P4",
            (
                "A make, model or owner that is new is not close to one already recorded, or she "
                "kept her spelling as new after PACHA named the recorded one (UC-12 E6, UC-12 "
                "Update, step 1, UC-12 E7.2, D-623)."
            ),
            ocl="closeNames(details)->isEmpty() or keptAsNew(details)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.CameraIdentifierInUse,
            "Another camera that is not deleted holds the identifier (UC-12 E1, I-03).",
            ocl=(
                "Camera.allInstances()->exists(c | c.deletedAt->isEmpty() and c.identifier = "
                "details.identifier) IMPLIES raise CameraIdentifierInUse"
            ),
        ),
        Clause.exception(
            "X2",
            errors.CameraEditedMeanwhile,
            "Someone else changed the camera after the version she read (UC-12 E5, CE-5).",
            ocl="a_camera.currentRecord() <> seen_record IMPLIES raise CameraEditedMeanwhile",
        ),
        Clause.postcondition(
            "Q1",
            "The camera carries the corrected identifier.",
            ocl="a_camera^set_identifier(details.identifier)",
            guard="details.identifier differs from the camera's identifier",
        ),
        Clause.postcondition(
            "Q2",
            (
                "A spelling exists, so the register's later visits that name the earlier "
                "identifier still match the camera."
            ),
            ocl="new_spelling.new_instance_of(CameraSpelling)",
            guard="details.identifier differs from the camera's identifier",
        ),
        Clause.postcondition(
            "Q3",
            "The earlier identifier stays as a spelling of the camera.",
            ocl="new_spelling^set_text(a_camera.identifier@pre)",
            guard="details.identifier differs from the camera's identifier",
        ),
        Clause.postcondition(
            "Q4",
            "The spelling belongs to the camera.",
            ocl="new_spelling^add_camera(a_camera)",
            guard="details.identifier differs from the camera's identifier",
        ),
        Clause.postcondition(
            "Q5",
            "The camera keeps the serial number she gave.",
            ocl="a_camera^set_serialNumber(details.serial_number)",
            guard="details.serial_number is given",
        ),
        Clause.postcondition(
            "Q6",
            "The camera keeps the comment she gave.",
            ocl="a_camera^set_comment(details.comment)",
            guard="details.comment is given",
        ),
        Clause.postcondition(
            "Q7",
            "A new make exists on the list the coordinator extends.",
            ocl="new_make.new_instance_of(CameraMake)",
            guard="details.camera_make is given and no make of that name is recorded",
        ),
        Clause.postcondition(
            "Q8",
            "The new make carries the name she typed.",
            ocl="new_make^set_name(details.camera_make)",
            guard="details.camera_make is given and no make of that name is recorded",
        ),
        Clause.postcondition(
            "Q9",
            "The new make belongs to the organisation.",
            ocl="new_make^add_organisation(OrganisationView.current)",
            guard="details.camera_make is given and no make of that name is recorded",
        ),
        Clause.postcondition(
            "Q10",
            "A new model exists on the list, under its make.",
            ocl="new_model.new_instance_of(CameraModel)",
            guard=(
                "details.camera_model is given and no model of that name is recorded for its make"
            ),
        ),
        Clause.postcondition(
            "Q11",
            "The new model carries the name she typed.",
            ocl="new_model^set_name(details.camera_model)",
            guard=(
                "details.camera_model is given and no model of that name is recorded for its make"
            ),
        ),
        Clause.postcondition(
            "Q12",
            "The new model belongs to its make.",
            ocl="new_model^add_cameraMake(the_make)",
            guard=(
                "details.camera_model is given and no model of that name is recorded for its make"
            ),
        ),
        Clause.postcondition(
            "Q13",
            "A new owner exists on the list.",
            ocl="new_owner.new_instance_of(Owner)",
            guard="details.owner is given and no owner of that name is recorded",
        ),
        Clause.postcondition(
            "Q14",
            "The new owner carries the name she typed.",
            ocl="new_owner^set_name(details.owner)",
            guard="details.owner is given and no owner of that name is recorded",
        ),
        Clause.postcondition(
            "Q15",
            "The new owner gets the short code that starts its cameras' names.",
            ocl="new_owner^set_code(ownerCode(details.owner))",
            guard="details.owner is given and no owner of that name is recorded",
        ),
        Clause.postcondition(
            "Q16",
            "The new owner belongs to the organisation.",
            ocl="new_owner^add_organisation(OrganisationView.current)",
            guard="details.owner is given and no owner of that name is recorded",
        ),
        Clause.postcondition(
            "Q17",
            "The camera takes the make she gave.",
            ocl="a_camera^replace_cameraMake(the_make)",
            guard="details.camera_make is given",
        ),
        Clause.postcondition(
            "Q18",
            "The camera takes the model she gave.",
            ocl="a_camera^replace_cameraModel(the_model)",
            guard="details.camera_model is given",
        ),
        Clause.postcondition(
            "Q19",
            "The camera takes the owner she gave.",
            ocl="a_camera^replace_owner(the_owner)",
            guard="details.owner is given",
        ),
    ),
)

TestContract = CONTRACT.tests()
