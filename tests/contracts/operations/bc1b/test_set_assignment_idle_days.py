"""The contract tests of set_assignment_idle_days, an operation of Annotation.

A coordinator changes, for the whole organisation, how many days without an answer bring the notice
of a silent assignment. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="set_assignment_idle_days",
    query=False,
    definitions=(
        Definition(
            "the_organisation",
            ocl="PeopleView[coordinator].organisation",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-07 V7.1, "
                "UC-07 pre)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.exception(
            "X1",
            errors.IdleDaysBelowOne,
            "The days are not a whole number of at least 1 (UC-07 E9).",
            ocl="assignment_idle_days < 1 IMPLIES raise IdleDaysBelowOne",
        ),
        Clause.postcondition(
            "Q1",
            (
                "The organisation keeps the new days of the notice, for every coordinator (UC-07 "
                "V7.1)."
            ),
            ocl="the_organisation^set_assignmentIdleDays(assignment_idle_days)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
