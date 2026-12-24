"""The contract tests of get_late_acts_effect, an operation of Annotation.

The operation shows a coordinator, before she decides on a group of late acts, what the work would
gain or lose if the group joined it. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_late_acts_effect",
    query=True,
    definitions=(
        Definition(
            "rule_in_force",
            ocl="consensusRules->any(r | r.replacedBy->isEmpty())",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (CE-7).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Each record stands in the list of late acts, so none was refused for a revoked "
                "key, a false signature or a missing permission (CE-7, UC-10 E18, UC-10 E23)."
            ),
            ocl=(
                "records->notEmpty() and records->forAll(r | "
                "list_late_acts(coordinator).acts->flatten()->exists(a | a.record = r))"
            ),
            param="records",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: becoming_final, "
                "leaving_final, batches_needing_more, batches_holding_more, "
                "assignments_becoming_complete, sequences_done_changing, boxes_changing, "
                "number_fields_leaving_final, stations_changing."
            ),
            ocl=(
                "effectOf(rule_in_force, records->select(r | answers[r]->notEmpty())); a message "
                "casts no vote, so a group of messages gives an empty effect"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
