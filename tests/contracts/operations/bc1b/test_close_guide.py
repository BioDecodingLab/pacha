"""The contract tests of close_guide, an operation of Annotation.

The annotator skips or finishes the guide, and PACHA never shows it again; she can open it from the
help. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="close_guide",
    query=False,
    definitions=(
        Definition(
            "a_person",
            ocl="PeopleView[annotator]",
            reads="BC2 view",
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
        Clause.postcondition(
            "Q1",
            (
                "The guide counts as closed for her, skipped or finished, so it does not show "
                "again (UC-02 V18.1)."
            ),
            ocl="a_person^mark_guide_closed()",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
