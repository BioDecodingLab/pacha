"""The contract tests of answer_register_notes_line, an operation of FieldRegister.

The coordinator answers the yearly question on the field register's typed notes and recorded audio;
a no sends them to the recycle bin. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="answer_register_notes_line",
    query=False,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-51 pre, "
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
            "No coordinator has answered the yearly line yet (UC-51 V6.1, UC-51 V6.3).",
            ocl="not registerNotesLineClosed()",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "Each typed note and recording goes to the recycle bin, where it stays restorable.",
            ocl="KeptAnswer.allInstances()->forAll(k | k^set_fileState(#inTheRecycleBin))",
            guard="the answer is Erase",
        ),
        Clause.postcondition(
            "Q2",
            "Each note and recording keeps the time it entered the bin.",
            ocl="KeptAnswer.allInstances()->forAll(k | k^set_fileStateSince(TrustedClock.now()))",
            guard="the answer is Erase",
        ),
    ),
)

TestContract = CONTRACT.tests()
