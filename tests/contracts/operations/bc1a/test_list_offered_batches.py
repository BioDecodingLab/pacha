"""The contract tests of list_offered_batches, an operation of Annotation.

The operation lists the batches that hold sequences the annotator can still answer, narrowed by the
filter when she gives one. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_offered_batches",
    query=True,
    definitions=(
        Definition(
            "offered",
            ocl=(
                "batches->select(b | b.oclIsKindOf(AnnotationBatch) and b.onOffer and "
                "b.hasWorkFor(annotator))"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-01 pre).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.exception(
            "X1",
            errors.AssignmentStillOpen,
            (
                "The person holds an unfinished assignment of this kind, Issued or Being worked "
                "(UC-01 E1, UC-01 E1.1)."
            ),
            ocl=(
                "assignments[annotator]->exists(a | a.kind = #annotation and (a.state = #Issued or "
                "a.state = #BeingWorked)) IMPLIES raise AssignmentStillOpen"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: batch, code, survey, "
                "deployments, cameras, period, sequences_left, people_count, carries_proposals, "
                "night_share, difficulty, expected_duration, recommended_by."
            ),
            ocl=(
                "offered->select(b | filter.matches(b))->collect(b | Tuple{batch = b.id, code = "
                "b.code, survey = b.survey.id, deployments = b.deployments, cameras = b.cameras, "
                "period = b.period, sequences_left = b.countSequencesLeft(annotator), people_count "
                "= b.countPeople(), carries_proposals = b.carriesProposals(), night_share = "
                "b.nightShare(), difficulty = b.difficulty(), expected_duration = "
                "b.expectedDuration(annotator), recommended_by = b.recommendedBy(annotator)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
