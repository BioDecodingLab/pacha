"""The contract tests of get_individual_detail, an operation of Annotation.

The operation returns an individual with its sightings, the sequences whose answers name it before
its field is Final, and the flanks that lack a photo she can open. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_individual_detail",
    query=True,
    definitions=(
        Definition(
            "an_individual",
            ocl="individuals[individual]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-49 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "An individual with this identifier exists in the catalogue (UC-49 main-retrieve.1).",
            ocl="individuals[individual]->notEmpty()",
            param="individual",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: view, sightings, "
                "sequences_with_pending_answers, flanks_without_photo."
            ),
            ocl=(
                "Tuple{view = Tuple{individual = an_individual.id, species = "
                "an_individual.species.id, code = an_individual.code, characteristics = "
                "an_individual.characteristics->collect(c | c.id), description = "
                "an_individual.description, photos = an_individual.referencePhotos->collect(p | "
                "photoView(p)), version = an_individual.currentVersion()}, sightings = "
                "an_individual.sightings->collect(t | sightingView(t)), "
                "sequences_with_pending_answers = an_individual.observations->select(o | "
                "o.fieldOfASequence.finalFor->isEmpty())->collect(o | "
                "o.fieldOfASequence.sequence)->asSet()->size(), flanks_without_photo = Set{#Left, "
                "#Right}->select(f | an_individual.referencePhotos->forAll(p | p.flank <> f or not "
                "openable(p)))}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
