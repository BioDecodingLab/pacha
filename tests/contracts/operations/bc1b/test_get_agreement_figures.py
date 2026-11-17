"""The contract tests of get_agreement_figures, an operation of Annotation.

The operation returns the agreement between observers on the chosen fields in the scope: one alpha
for each field, the box score and the track agreement. The generator tools/contract_tests wrote this
file from the operation's design contract, so a change of the contract reaches the file only through
the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_agreement_figures",
    query=True,
    definitions=(
        Definition(
            "scope_sequences",
            ocl="MediaView.sequencesInScope(scope)",
            reads="BC5 view; the batches and people of the scope narrow it in the own store",
        ),
        Definition(
            "withheld_items",
            ocl=(
                "if PeopleView[coordinator].rolesInForce->exists(r | r = #Expert) then "
                "Set{#DisagreeingSequences, #ConfusedPairs, #ValueLines} else Set{} endif"
            ),
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-09 pre, "
                "UC-09 main.1)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every survey, deployment, batch and person of the scope exists (UC-09 main.1).",
            ocl=(
                "scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "scope.deployments->forAll(x | DeploymentView[x]->notEmpty()) and "
                "scope.batches->forAll(b | batches[b]->notEmpty()) and scope.people->forAll(p | "
                "PeopleView[p]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.precondition(
            "P3",
            "Every field she chose exists (UC-09 main.1).",
            ocl="fields->forAll(f | observationFields[f]->notEmpty())",
            param="fields",
        ),
        Clause.precondition(
            "P4",
            "The rank she compares at is a rank the species list holds (UC-09 E2, UC-09 main.1).",
            ocl="taxon_rank->isEmpty() or species->exists(s | s.rank = taxon_rank)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.NothingToMeasure,
            (
                "No sequence of the scope has answers from more than one person in annotation "
                "batches on the fields chosen, once each discarded answer is left out (UC-09 E1)."
            ),
            ocl=(
                "fields->forAll(f | scope_sequences->forAll(s | s.peopleAnsweringOn(f)->size() < "
                "2)) IMPLIES raise NothingToMeasure"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: fields, box_agreement, "
                "track_agreement, disagreements, confused_pairs, withheld."
            ),
            ocl=(
                "Tuple{fields = fields->collect(f | alphaFigure(f, scope_sequences, taxon_rank)), "
                "box_agreement = boxAgreement(scope_sequences), track_agreement = if "
                "scope_sequences->exists(s | s.tracks->exists(t | t.origin = #detected)) then "
                "trackAgreement(scope_sequences) else None endif, disagreements = if "
                "withheld_items->isEmpty() then disagreeingSequences(scope_sequences, fields) else "
                "None endif, confused_pairs = if withheld_items->isEmpty() then "
                "confusedPairs(scope_sequences, fields) else None endif, withheld = "
                "withheld_items}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
