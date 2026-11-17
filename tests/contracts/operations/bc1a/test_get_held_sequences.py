"""The contract tests of get_held_sequences, an operation of Annotation.

The operation returns the sequences that other open batches already hold. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_held_sequences",
    query=True,
    definitions=(
        Definition(
            "held",
            ocl="memberships->select(m | m.held and m.sequence.id in request.sequencesOfScope())",
            reads="own store, AnnotationBatch.memberships",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 E2.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, station, deployment, camera, field and set that the request names "
                "exists (UC-06 E2.1)."
            ),
            ocl="request.fields->forAll(f | fields[f]->notEmpty())",
            param="request",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: count, batches.",
            ocl="Tuple{count = held->size(), batches = held.batch->asSet()}",
        ),
    ),
)

TestContract = CONTRACT.tests()
