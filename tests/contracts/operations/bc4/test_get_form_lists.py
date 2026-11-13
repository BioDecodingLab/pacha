"""The contract tests of get_form_lists, an operation of FieldRegister.

The operation returns PACHA's lists of cameras, stations and cards for the search questions of the
Epicollect form, and the two questions on the clock that PACHA proposes. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_form_lists",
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
        Clause.result(
            (
                "The result holds the fields that its definition gives: cameras, stations, cards, "
                "other_card_spellings, proposed_questions."
            ),
            ocl=(
                "Tuple{cameras = Camera.allInstances()->select(c | "
                "c.deletedAt->isEmpty())->collect(c | c.identifier), stations = "
                "Station.allInstances()->collect(s | s.code), cards = "
                "MemoryCard.allInstances()->collect(m | m.identifier), other_card_spellings = "
                "cardSpellings(), proposed_questions = Sequence{#ClockFoundWrong, "
                "#CameraTimeBeforeCorrection}}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
