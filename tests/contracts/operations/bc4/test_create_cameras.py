"""The contract tests of create_cameras, an operation of FieldRegister.

The coordinator registers one camera for each row of a list whose identifier no camera holds; the
contract refuses the other rows. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="create_cameras",
    query=False,
    definitions=(
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="view of BC2",
        ),
        Definition(
            "freeRows",
            ocl=(
                "rows->select(r | not Camera.allInstances()->exists(c | c.deletedAt->isEmpty() and "
                "c.identifier = r.identifier))"
            ),
            reads="own store",
        ),
        Definition(
            "the_make",
            ocl="if makes[r.camera_make]->notEmpty() then makes[r.camera_make] else new_make endif",
            reads="own store",
        ),
        Definition(
            "the_model",
            ocl=(
                "if models[the_make, r.camera_model]->notEmpty() then models[the_make, "
                "r.camera_model] else new_model endif"
            ),
            reads="own store",
        ),
        Definition(
            "the_owner",
            ocl="if owners[r.owner]->notEmpty() then owners[r.owner] else new_owner endif",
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
            "A row that names a model also names its make (UC-12 V3.1, D-623).",
            ocl="rows->forAll(r | r.camera_model->notEmpty() implies r.camera_make->notEmpty())",
            param="rows",
        ),
        Clause.precondition(
            "P3",
            (
                "A make, model or owner that is new is not close to one already recorded, or she "
                "kept her spelling as new after PACHA named the recorded one (UC-12 E6, UC-12 "
                "V3.1, D-623)."
            ),
            ocl="closeNames(rows)->isEmpty() or keptAsNew(rows)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "One new camera exists for each row whose identifier no camera holds.",
            ocl="freeRows->forAll(r | new_camera.new_instance_of(Camera))",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "Each camera carries the identifier of its row.",
            ocl="freeRows->forAll(r | new_camera^set_identifier(r.identifier))",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "Each camera belongs to the organisation.",
            ocl="freeRows->forAll(r | new_camera^add_organisation(org))",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "A new make exists on the list the coordinator extends.",
            ocl="freeRows->forAll(r | new_make.new_instance_of(CameraMake))",
            guard="r.camera_make is given and no make of that name is recorded",
        ),
        Clause.postcondition(
            "Q5",
            "The new make carries the name she typed.",
            ocl="freeRows->forAll(r | new_make^set_name(r.camera_make))",
            guard="r.camera_make is given and no make of that name is recorded",
        ),
        Clause.postcondition(
            "Q6",
            "The new make belongs to the organisation.",
            ocl="freeRows->forAll(r | new_make^add_organisation(OrganisationView.current))",
            guard="r.camera_make is given and no make of that name is recorded",
        ),
        Clause.postcondition(
            "Q7",
            "A new model exists on the list, under its make.",
            ocl="freeRows->forAll(r | new_model.new_instance_of(CameraModel))",
            guard="r.camera_model is given and no model of that name is recorded for its make",
        ),
        Clause.postcondition(
            "Q8",
            "The new model carries the name she typed.",
            ocl="freeRows->forAll(r | new_model^set_name(r.camera_model))",
            guard="r.camera_model is given and no model of that name is recorded for its make",
        ),
        Clause.postcondition(
            "Q9",
            "The new model belongs to its make.",
            ocl="freeRows->forAll(r | new_model^add_cameraMake(the_make))",
            guard="r.camera_model is given and no model of that name is recorded for its make",
        ),
        Clause.postcondition(
            "Q10",
            "A new owner exists on the list.",
            ocl="freeRows->forAll(r | new_owner.new_instance_of(Owner))",
            guard="r.owner is given and no owner of that name is recorded",
        ),
        Clause.postcondition(
            "Q11",
            "The new owner carries the name she typed.",
            ocl="freeRows->forAll(r | new_owner^set_name(r.owner))",
            guard="r.owner is given and no owner of that name is recorded",
        ),
        Clause.postcondition(
            "Q12",
            "The new owner gets the short code that starts its cameras' names.",
            ocl="freeRows->forAll(r | new_owner^set_code(ownerCode(r.owner)))",
            guard="r.owner is given and no owner of that name is recorded",
        ),
        Clause.postcondition(
            "Q13",
            "The new owner belongs to the organisation.",
            ocl="freeRows->forAll(r | new_owner^add_organisation(OrganisationView.current))",
            guard="r.owner is given and no owner of that name is recorded",
        ),
        Clause.postcondition(
            "Q14",
            "The camera takes the make she gave.",
            ocl="freeRows->forAll(r | r.new_camera^add_cameraMake(the_make))",
            guard="r.camera_make is given",
        ),
        Clause.postcondition(
            "Q15",
            "The camera takes the model she gave.",
            ocl="freeRows->forAll(r | r.new_camera^add_cameraModel(the_model))",
            guard="r.camera_model is given",
        ),
        Clause.postcondition(
            "Q16",
            "The camera takes the owner she gave.",
            ocl="freeRows->forAll(r | r.new_camera^add_owner(the_owner))",
            guard="r.owner is given",
        ),
        Clause.postcondition(
            "Q17",
            "A registration event exists for each new camera.",
            ocl="freeRows->forAll(r | new_event.new_instance_of(CameraEvent))",
            guard=None,
        ),
        Clause.postcondition(
            "Q18",
            "Each new camera starts with its registration event.",
            ocl="freeRows->forAll(r | new_event^set_kind(#registered))",
            guard=None,
        ),
        Clause.postcondition(
            "Q19",
            "The event is dated today by PACHA's clock.",
            ocl="freeRows->forAll(r | new_event^set_date(TrustedClock.now().date))",
            guard=None,
        ),
        Clause.postcondition(
            "Q20",
            "The event belongs to its camera.",
            ocl="freeRows->forAll(r | new_event^add_camera(r.new_camera))",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
