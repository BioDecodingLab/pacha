"""The contract tests of get_inference_options, an operation of Models.

The operation lists what an inference run may cover, which models it may use and which jobs they
serve. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_inference_options",
    query=True,
    definitions=(
        Definition(
            "coordinates",
            ocl="PeopleView[member].rolesInForce->includes(#Coordinator)",
            reads="BC2 view of the roles in force",
        ),
        Definition(
            "rows",
            ocl="list_registered_models(member)",
            reads=(
                "own store; the listing that list_registered_models gives, read here without its "
                "precondition on the role"
            ),
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the ML practitioner or the "
                "coordinator role (UC-33 pre, UC-40 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #MLPractitioner or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: cards, deployments, "
                "batches, models, jobs."
            ),
            ocl=(
                "Tuple{cards = CardView->select(c | c.media->notEmpty())->sortedBy(c | "
                "Tuple{c.label, c.id})->collect(c | Tuple{card = c.id, label = c.label, deployment "
                "= c.deployment.id, period = Tuple{start = c.period.start.date, end = "
                "c.period.end.date}}), deployments = DeploymentView->select(d | "
                "d.deletedAt->isEmpty())->sortedBy(d | Tuple{d.code, d.id})->collect(d | "
                "Tuple{deployment = d.id, code = d.code, station = d.station.code, surveys = "
                "d.surveys->select(s | s.deletedAt->isEmpty()).id}), batches = BatchView->select(b "
                "| b.oclIsKindOf(AnnotationBatch) and b.deletedAt->isEmpty() and "
                "(b.coordinatorsOnly implies coordinates))->sortedBy(b | Tuple{b.code, "
                "b.id})->collect(b | Tuple{batch = b.id, code = b.code, cards = "
                "SequenceView[b.memberships.sequence.id].card.id->asSet()}), models = rows, jobs = "
                "FieldView->select(f | (rows->exists(m | m.jobs->includes(f.id)) or "
                "f.currentModel->notEmpty() or f.comparisonModel->notEmpty()) and (f.readers = "
                "#EveryMember or coordinates))->sortedBy(f | Tuple{f.name, f.id})->collect(f | "
                "Tuple{job = f.id, name = f.name, current_model = f.currentModel.id, "
                "comparison_model = f.comparisonModel.id})}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
