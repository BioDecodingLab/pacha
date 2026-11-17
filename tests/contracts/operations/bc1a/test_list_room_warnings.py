"""The contract tests of list_room_warnings, an operation of Annotation.

The operation lists the people whose computers lack room for the media of the batches they would
take. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_room_warnings",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 main.3).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every batch and every person that the namings name exists (UC-07 main.3).",
            ocl=(
                "namings->forAll(n | self.batches[n.batch]->notEmpty() and n.people->forAll(p | "
                "PeopleView[p.person]->notEmpty()))"
            ),
            param="namings",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: person, batch, media_size, "
                "free_room, room_above_floor."
            ),
            ocl=(
                "namings->collect(n | n.people->collect(p | roomOf(p.person, "
                "n.batch)))->flatten()->select(w | w.room_above_floor < w.media_size)"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
