"""The contract tests of list_guide_parts, an operation of Annotation.

The operation returns the parts of the annotation guide that apply to the assignment. Once she
closed the guide, only a request from the help gives them. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_guide_parts",
    query=True,
    definitions=(
        Definition(
            "a_assignment",
            ocl="assignments[assignment]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the annotator role (UC-02 V18.1).",
            ocl=(
                "PeopleView[annotator]->notEmpty() and "
                "PeopleView[annotator].rolesInForce->exists(r | r = #Annotator)"
            ),
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            (
                "An assignment with this identifier exists and the annotator holds it (UC-02 "
                "V18.1, UC-02 pre)."
            ),
            ocl=(
                "assignments[assignment]->notEmpty() and assignments[assignment].holder.id = "
                "annotator"
            ),
            param="assignment",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: part, line, key.",
            ocl=(
                "if guideClosed->includes(annotator) and not from_help then Sequence{} else "
                "guideParts->reject(p | a_assignment.batch.blind and p.part = #ModelProposals) "
                "endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
