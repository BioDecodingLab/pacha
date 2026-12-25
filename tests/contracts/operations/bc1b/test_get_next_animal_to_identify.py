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
                "Tuple{animal = t.id, field = t.individualField().id, views = t.boxes->collect(b | "
                "b.medium)->asOrderedSet()->collect(m | Tuple{medium = m, flank = "
                "t.individualField().answers->select(a | a.counted and a.viewFlanks->exists(v | "
                "v.medium = m))->sortedBy(a | a.classificationTimestamp)->last().flankOf(m), "
                "file_state = MediaView.fileState(m)}), candidates = t.candidates(Set{})} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
