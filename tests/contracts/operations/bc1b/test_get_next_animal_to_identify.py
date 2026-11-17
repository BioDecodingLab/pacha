"""The contract tests of get_next_animal_to_identify, an operation of Annotation.

The operation returns the next animal whose individual field waits for an expert, with its views and
its candidate individuals; none when no animal waits. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="get_next_animal_to_identify",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or specialist role "
                "(UC-48 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #Specialist)"
            ),
            param="member",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: animal, field, views, "
                "candidates."
            ),
            ocl=(
                "let t = animalsWaiting(member)->any(true) in if t->isEmpty() then None else "
                "Tuple{animal = t.id, field = t.individualField().id, views = "
                "MediaView.viewsOf(t)->collect(m | Tuple{medium = m.id, flank = m.flank, "
                "file_state = m.fileState}), candidates = t.candidates(Set{})} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
