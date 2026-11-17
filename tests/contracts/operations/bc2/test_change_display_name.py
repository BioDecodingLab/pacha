"""The contract tests of change_display_name, an operation of Synchronisation.

The person gives another display name when two members took the same one within minutes. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation import errors
from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="change_display_name",
    query=False,
    definitions=(
        Definition(
            "a_person",
            ocl="people[person]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-44 pre).",
            ocl="people[person]->notEmpty()",
            param="person",
        ),
        Clause.precondition(
            "P2",
            "The display name is not empty (UC-44 E13.3, UC-44 E6).",
            ocl="display_name <> ''",
            param="display_name",
        ),
        Clause.exception(
            "X1",
            errors.DisplayNameInUse,
            "Another member of the organisation already uses the display name (UC-44 E6, I-01).",
            ocl=(
                "people->exists(p | p.id <> person and p.displayName = display_name) IMPLIES raise "
                "DisplayNameInUse"
            ),
        ),
        Clause.postcondition(
            "Q1",
            (
                "The person has the new display name; her record, her role and her key stay as "
                "they are (UC-44 E13.4)."
            ),
            ocl="a_person^set_displayName(display_name)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
