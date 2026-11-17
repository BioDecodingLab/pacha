"""The contract tests of get_sequence_view, an operation of Annotation.

The operation returns one sequence with its media, proposals, fields, batches and history. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_sequence_view",
    query=True,
    definitions=(
        Definition(
            "drawn",
            ocl=(
                "ruleInForce(lastFinalArrival(sequence)).draw(sequence, lastFinalArrival(sequence))"
            ),
            reads=(
                "own store: the arrival stamp of the record that made the sequence's last field "
                "Final, and the version of the consensus rule in force when that record arrived "
                "(store role consensusRules; ConsensusRule, D-1095)"
            ),
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-52 pre, "
                "UC-52 main.3)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists (UC-52 main.3, UC-52 V5.1).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequence, code, media, "
                "deployment, proposals, fields, batches, doubtful_fields, history, "
                "no_proposals_reason, media_unavailable, current_model_untested."
            ),
            ocl=(
                "Tuple{sequence = sequence, code = MediaView.codeOf(sequence), media = "
                "MediaView.records(sequence), deployment = MediaView.deploymentOf(sequence), "
                "proposals = fields[sequence]->collect(g | g.observations)->flatten()->select(o | "
                "o.oclIsKindOf(Proposal))->collect(o | o.summary()), fields = "
                "fields[sequence]->collect(g | g.view(coordinator)), batches = "
                "memberships[sequence]->collect(m | Tuple{batch = m.batch.id, holds_now = "
                "m.held}), doubtful_fields = reviewQueueEntries[sequence]->collect(e | Tuple{field "
                "= e.fieldOfASequence.field.id, reason = e.reason}), history = "
                "historyOf(sequence), no_proposals_reason = noProposalsReason(sequence), "
                "media_unavailable = MediaView.unavailable(sequence), current_model_untested = "
                "ModelView.currentIsUntested()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
