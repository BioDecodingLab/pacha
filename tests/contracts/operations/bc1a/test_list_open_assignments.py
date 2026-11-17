"""The contract tests of list_open_assignments, an operation of Annotation.

The operation lists the unfinished assignments that the holder has, which are the ones she can still
work. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_open_assignments",
    query=True,
    definitions=(
        Definition(
            "openOnes",
            ocl="assignments[holder]->select(a | a.state = #Issued or a.state = #BeingWorked)",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 E3.2).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A person with this identifier exists in the organisation (UC-36 E3.1).",
            ocl="PeopleView[holder]->notEmpty()",
            param="holder",
        ),
        Clause.precondition(
            "P3",
            (
                "The member is the holder, or a coordinator who asks about the holder (UC-02 E3.2, "
                "UC-16 E4.2, UC-36 E3.1)."
            ),
            ocl="member = holder or PeopleView[member].rolesInForce->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: assignment, batch, code, "
                "kind, state, sequences_left, media_size, holder, sequence_count."
            ),
            ocl="openOnes->collect(a | a.summarise(holder))",
        ),
    ),
)

TestContract = CONTRACT.tests()
