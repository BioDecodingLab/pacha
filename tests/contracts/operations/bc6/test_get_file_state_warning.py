"""The contract tests of get_file_state_warning, an operation of Publication.

The operation returns what stops counting, and the dataset versions that could no longer be trained
again, before a coordinator changes the state of files. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Publication,
    operation="get_file_state_warning",
    query=True,
    definitions=(
        Definition(
            "selected",
            ocl="MediaView.selected(media)",
            reads="view of BC5",
        ),
        Definition(
            "whole_cards",
            ocl="the cards of which every medium is in selected",
            reads="view of BC5",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role in force "
                "(UC-10 V7.1, D-190, D-1009)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "The selection names at least one medium, and each medium that it names exists "
                "(UC-10 V7.1)."
            ),
            ocl=(
                "selected->notEmpty() and (media.media->notEmpty() implies media.media->forAll(i | "
                "MediaView[i]->notEmpty()))"
            ),
            param="media",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: nights, detections, versions.",
            ocl=(
                "if state = #available then Tuple{nights = List{}, detections = List{}, versions = "
                "Set{}} else Tuple{nights = whole_cards->collect(c | Tuple{deployment = "
                "c.deployment.id, nights = c.nightsCounted()}), detections = "
                "independentDetectionsLostWith(selected), versions = "
                "ModelsView.versionsHolding(selected)->select(v | v.trainable)} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
