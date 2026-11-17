"""The contract tests of list_answered_sequences, an operation of Annotation.

The operation lists the sequences of the request that people already answered. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_answered_sequences",
    query=True,
    definitions=(
        Definition(
            "covered",
            ocl="MediaView.sequencesOf(request.scope)",
            reads="Media and Field register views",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-33 E6.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "Every card, deployment, survey and batch of the request scope exists, and a named "
                "model exists (UC-33 E6.1)."
            ),
            ocl=(
                "MediaView.scopeExists(request.scope) and (request.named_model->isEmpty() or "
                "ModelsView[request.named_model]->notEmpty())"
            ),
            param="request",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: result.",
            ocl=(
                "covered->select(s | fields->exists(f | f.sequence.id = s and "
                "f.observations->exists(o | o.oclIsKindOf(Answer))))"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
