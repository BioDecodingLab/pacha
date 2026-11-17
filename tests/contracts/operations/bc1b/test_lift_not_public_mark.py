"""The contract tests of lift_not_public_mark, an operation of Annotation.

A coordinator lifts the mark not public from a medium that shows no person or vehicle, so that
exports may publish it. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="lift_not_public_mark",
    query=False,
    definitions=(
        Definition(
            "a_medium",
            ocl="MediaView[medium]",
            reads="BC5 view",
        ),
        Definition(
            "unlifted_marks",
            ocl="notPublicMarks->select(m | m.medium = a_medium and not m.lifted)",
            reads="own store, Media.notPublicMarks",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-11 V5.1, "
                "UC-11 pre)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A medium with this identifier exists (UC-11 V5.1).",
            ocl="MediaView[medium]->notEmpty()",
            param="medium",
        ),
        Clause.precondition(
            "P3",
            "The medium holds at least one mark that is not lifted (UC-11 V5.1).",
            ocl="a_medium.notPublicMarks->exists(m | not m.lifted)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.AnswerHoldsPersonOrVehicle,
            (
                "A current answer for the medium's sequence holds a person or a vehicle; PACHA "
                "names that answer and lifts nothing (UC-11 V5.2)."
            ),
            ocl=(
                "a_medium.sequence.observations->exists(o | o.state = #Current and "
                "o.holdsPersonOrVehicle()) IMPLIES raise AnswerHoldsPersonOrVehicle"
            ),
        ),
        Clause.postcondition(
            "Q1",
            (
                "Each mark of the medium that is not lifted names the coordinator who lifted it, "
                "as a record signed by her (UC-11 V5.2; D-966)."
            ),
            ocl="unlifted_marks->forAll(a_mark | a_mark^add_liftedBy(coordinator))",
            guard="for each mark of the medium that is not lifted",
        ),
    ),
)

TestContract = CONTRACT.tests()
