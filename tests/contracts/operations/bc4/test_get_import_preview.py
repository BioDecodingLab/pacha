"""The contract tests of get_import_preview, an operation of FieldRegister.

The operation returns the visits and deployments that an Epicollect or register import would create.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_import_preview",
    query=True,
    definitions=(
        Definition(
            "built",
            ocl="buildDeployments(readEntries(request), request)",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-13 pre, "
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
                "Every survey of the request exists, and a time zone is given (UC-13 V6.1, UC-13 "
                "V9.1)."
            ),
            ocl=(
                "request.surveys->forAll(s | surveys[s]->notEmpty()) and "
                "request.utc_offset->notEmpty()"
            ),
            param="request",
        ),
        Clause.precondition(
            "P3",
            (
                "A register file, when given, is an export of the Epicollect project in CSV or "
                "JSON, and it is not damaged (UC-13 E10, UC-13 V6.1, D-676)."
            ),
            ocl=(
                "request.register_file->notEmpty() implies "
                "registerFileReadable(request.register_file)"
            ),
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "The form's questions match the saved mapping, or she matched the changed ones "
                "again (UC-13 E8, UC-13 V6.1, UC-13 V9.1)."
            ),
            ocl="list_changed_questions(coordinator, request.register_file)->isEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployments, cameras, "
                "stations, cards."
            ),
            ocl=(
                "Tuple{deployments = built->collect(b | builtView(b)), cameras = "
                "cameraGroupings(built), stations = stationGroupings(built), cards = "
                "cardGroupings(built)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
