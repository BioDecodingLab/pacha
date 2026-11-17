"""The contract tests of list_held_sequences, an operation of Annotation.

The operation lists the sequences that an open annotation batch or another released set already
holds. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_held_sequences",
    query=True,
    definitions=(
        Definition(
            "held_by_batch",
            ocl="batches->select(b | b.oclIsKindOf(AnnotationBatch) and b.state = #Open)",
            reads="own store, AnnotationBatch.sequences",
        ),
        Definition(
            "held_by_set",
            ocl="prioritisedSets->select(p | not p.isCut())",
            reads="own store, PrioritisedSet.sequences",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-20 E4.1).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "Every sequence named exists, read through the Media view (UC-20 E4.1).",
            ocl="sequences->forAll(s | MediaView[s]->notEmpty())",
            param="sequences",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: sequence, held_by, in_set.",
            ocl=(
                "sequences->collect(s | Tuple{sequence = s, held_by = held_by_batch->select(b | "
                "b.holds(s))->any(true).id, in_set = held_by_set->select(p | "
                "p.sequences->includes(s))->any(true).id})->reject(h | h.held_by->isEmpty() and "
                "h.in_set->isEmpty())"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
