"""The contract tests of move_media, an operation of MediaService.

The coordinator moves media imported into the wrong deployment to the deployment they belong to.
Sequences nobody answered are regrouped in both deployments, and sequences that carry answers move
whole. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="move_media",
    query=False,
    definitions=(
        Definition(
            "moved",
            ocl="allMedia->select(m | media->includes(m.id))",
            reads="own store",
        ),
        Definition(
            "target",
            ocl="DeploymentView[deployment]",
            reads="BC4 view",
        ),
        Definition(
            "moved_cards",
            ocl=(
                "moved->collect(m | m.card)->asSet()->select(c | c.media->forAll(m | "
                "media->includes(m.id)))"
            ),
            reads="own store",
        ),
        Definition(
            "target_visit",
            ocl="VisitView.takingOut(target, c)",
            reads="BC4 view",
        ),
        Definition(
            "a_new_group",
            ocl="regroupedSequences(moved)",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
                "QA-5, D-392)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every medium named exists (UC-14 V3.1, UC-14 V12.2).",
            ocl="media->forAll(m | allMedia[m]->notEmpty())",
            param="media",
        ),
        Clause.precondition(
            "P3",
            "A deployment with this identifier exists (UC-14 V3.1, UC-14 V12.2).",
            ocl="target->notEmpty()",
            param="deployment",
        ),
        Clause.precondition(
            "P4",
            "The media do not already belong to the target deployment (UC-14 V3.1).",
            ocl="moved->forAll(m | m.deployment <> target)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "Each moved medium belongs to the target deployment (UC-14 V3.2).",
            ocl="m^replace_deployment(target)",
            guard="for each m of moved",
        ),
        Clause.postcondition(
            "Q2",
            (
                "A new sequence exists for each group of media that no answer and no open batch "
                "holds, in each deployment (UC-14 V3.2; D-681)."
            ),
            ocl="new_sequence.new_instance_of(Sequence)",
            guard="for each group g of a_new_group",
        ),
        Clause.postcondition(
            "Q3",
            "Each medium of an unanswered sequence joins the sequence of its new group.",
            ocl="m^replace_sequence(new_sequence)",
            guard="for each m of g",
        ),
        Clause.postcondition(
            "Q4",
            (
                "A sequence left without media ends as a record of removal (D-228). Sequences that "
                "carry answers or sit in an open batch keep their media and are never regrouped "
                "(UC-14 V12.1; D-681)."
            ),
            ocl="old_sequence^destroy()",
            guard="old_sequence.media->isEmpty()",
        ),
        Clause.postcondition(
            "Q5",
            "When all the media of a card move, the card moves with them (UC-14 V3.2, V12.3).",
            ocl="c^replace_deployment(deployment)",
            guard="for each c of moved_cards",
        ),
        Clause.postcondition(
            "Q6",
            "The card moves to the visit that took it out in the target deployment (UC-14 V3.2).",
            ocl="c^replace_takenOutAt(target_visit)",
            guard="for each c of moved_cards",
        ),
    ),
)

TestContract = CONTRACT.tests()
