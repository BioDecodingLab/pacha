"""The contract tests of get_sequence_listing, an operation of Annotation.

The operation returns the sequences of the scope that match the filters, with their counts, in the
chosen order. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_sequence_listing",
    query=True,
    definitions=(
        Definition(
            "scope_sequences",
            ocl="MediaView.sequencesInScope(scope)",
            reads="BC5 view",
        ),
        Definition(
            "matching",
            ocl="scope_sequences->select(s | filters.matches(s))",
            reads="own store and views",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-52 pre, "
                "UC-52 main.1)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every survey, station, deployment and prioritised set of the scope exists (UC-52 "
                "main.1)."
            ),
            ocl=(
                "scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and scope.stations->forAll(s "
                "| StationView[s]->notEmpty()) and scope.deployments->forAll(x | "
                "DeploymentView[x]->notEmpty()) and (scope.prioritised_set->isEmpty() or "
                "prioritisedSets[scope.prioritised_set]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.precondition(
            "P3",
            "Every card, batch and person that a filter names exists (UC-52 main.1, UC-52 E1).",
            ocl=(
                "(filters.card->isEmpty() or CardView[filters.card]->notEmpty()) and "
                "(filters.batch->isEmpty() or batches[filters.batch]->notEmpty()) and "
                "(filters.answered_by->isEmpty() or PeopleView[filters.answered_by]->notEmpty())"
            ),
            param="filters",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: match_count, "
                "with_proposals, in_open_batch, with_doubtful_fields, current_model_untested, "
                "lines, nothing_matches."
            ),
            ocl=(
                "Tuple{match_count = matching->size(), with_proposals = matching->select(s | "
                "s.hasProposals())->size(), in_open_batch = matching->select(s | "
                "s.inOpenBatch())->size(), with_doubtful_fields = matching->select(s | "
                "s.hasDoubtfulFields())->size(), current_model_untested = "
                "ModelView.currentIsUntested(), lines = matching->collect(s | "
                "s.line())->sortedBy(order), nothing_matches = if matching->isEmpty() then "
                "mostRestrictiveFilter(scope_sequences, filters) else None endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
