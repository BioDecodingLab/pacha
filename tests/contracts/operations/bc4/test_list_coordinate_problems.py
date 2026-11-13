"""The contract tests of list_coordinate_problems, an operation of FieldRegister.

The operation lists the problems of a station position against the surveys' areas: missing, invalid,
or far from the other deployments. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_coordinate_problems",
    query=True,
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
            "Every survey exists (UC-13 E4.1).",
            ocl="surveys->forAll(s | surveys[s]->notEmpty())",
            param="surveys",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: kind, distance.",
            ocl=(
                "if coordinates->isEmpty() then Sequence{Tuple{kind = #Missing, distance = None}} "
                "else if not validPosition(coordinates) then Sequence{Tuple{kind = #Invalid, "
                "distance = None}} else if distanceToOthers(coordinates, surveys) > "
                "organisationSetting(#FarDistance) then Sequence{Tuple{kind = "
                "#FarFromOtherDeployments, distance = distanceToOthers(coordinates, surveys)}} "
                "else Sequence{} endif endif endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
