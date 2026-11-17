"""The contract tests of get_deployment_deletion_warning, an operation of FieldRegister.

The operation returns how many photos, videos and answers stop counting while the deployment is
deleted, and how many of its sequences each open batch holds. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_deployment_deletion_warning",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="deployments[deployment]",
            reads="own store",
        ),
    ),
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
        Clause.precondition(
            "P2",
            "A deployment with this identifier exists and is not deleted (UC-13 E3.1).",
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->isEmpty()"
            ),
            param="deployment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: photo_count, video_count, "
                "answer_count, open_batch_holds."
            ),
            ocl=(
                "Tuple{photo_count = MediaView.photoCount(a), video_count = "
                "MediaView.videoCount(a), answer_count = AnswerView.answerCount(a), "
                "open_batch_holds = BatchView.openBatchHolds(a)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
