"""The contract tests of lock_partition, an operation of Annotation.

The operation locks the scope against a second partition while the coordinator works on it. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="lock_partition",
    query=False,
    definitions=(
        Definition(
            "new_lock",
            ocl="partitionLocks[lock]",
            reads="own store, partition locks (strike S12)",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "The lock identifier is fresh, or it is the coordinator's own lock being made "
                "again (UC-06 main.2, UC-06 E6.2)."
            ),
            ocl="partitionLocks[lock]->isEmpty() or partitionLocks[lock].holder = coordinator",
            param="lock",
        ),
        Clause.precondition(
            "P3",
            (
                "Every survey, station, deployment, prioritised set and batch that the scope names "
                "exists (UC-06 main.1)."
            ),
            ocl="scope.survey->isEmpty() or SurveyView[scope.survey]->notEmpty()",
            param="scope",
        ),
        Clause.precondition(
            "P4",
            (
                "No annotation request touches the scope's sequences before the lock: the request "
                "is annotation or review, and the two never block each other (UC-06 main.2, UC-06 "
                "E2, UC-06 E5)."
            ),
            ocl=(
                "partitionLocks->select(l | l.scope.kind = scope.kind)->forAll(l | l.holder = "
                "coordinator or not l.sharesLevel(scope))"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.LevelLockedByAnotherCoordinator,
            (
                "Another coordinator holds a lock on a level that the scope shares (UC-06 E3, "
                "UC-06 E6.2)."
            ),
            ocl=(
                "partitionLocks->exists(l | l.holder <> coordinator and l.scope.kind = scope.kind "
                "and l.sharesLevel(scope)) IMPLIES raise LevelLockedByAnotherCoordinator"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The new lock of the scope names her as its holder.",
            ocl="new_lock^add_holder(coordinator)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
