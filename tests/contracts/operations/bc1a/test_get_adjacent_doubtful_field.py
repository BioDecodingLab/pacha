"""The contract tests of get_adjacent_doubtful_field, an operation of Annotation.

The operation returns the doubtful field before or after the given one in the review order of her
assignment. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_adjacent_doubtful_field",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="fields[field_of_a_sequence]",
            reads="own store",
        ),
        Definition(
            "held",
            ocl=(
                "assignments[member]->select(a | (a.state = #Issued or a.state = #BeingWorked) and "
                "a.holds(a_field))->any(true)"
            ),
            reads="own store, Assignment.holder, ReviewBatch.fields",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-16 V11.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A field of a sequence with this identifier exists in Annotation's store (UC-16 "
                "V11.1)."
            ),
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            "A doubtful field exists in the asked direction of her assignment (UC-16 V11.1).",
            ocl="held.doubtfulFieldsInOrder()->neighbour(a_field, direction)->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequence, assignment, "
                "batch, media, place, fields, tracks, position, sequences_left, kept_work, "
                "recovered."
            ),
            ocl=(
                "let n = held.doubtfulFieldsInOrder()->neighbour(a_field, direction) in "
                "Tuple{sequence = n.sequence.id, assignment = held.id, batch = held.batchId(), "
                "media = MediaView.summaries(n.sequence), place = MediaView.place(n.sequence), "
                "fields = held.doubtfulFieldsInOrder()->select(g | g.sequence = "
                "n.sequence)->collect(g | g.doubtfulField()), tracks = "
                "n.sequence.tracks->collect(t | t.summary()), position = n.positionIn(held), "
                "sequences_left = held.doubtfulFieldsInOrder()->collect(g | "
                "g.sequence.id)->asSet()->excluding(n.sequence.id), kept_work = "
                "LocalWorkStore.workOn(member, n), recovered = "
                "LocalWorkStore.leftOpen(member)->includes(n)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
