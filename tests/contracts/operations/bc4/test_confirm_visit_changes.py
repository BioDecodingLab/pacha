"""The contract tests of confirm_visit_changes, an operation of FieldRegister.

The coordinator confirms the visit changes of a later import or of the daily check: answers she
accepted, visits she deleted, and the deployments PACHA rebuilt from the visits that remain. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="confirm_visit_changes",
    query=False,
    definitions=(
        Definition(
            "rebuilds",
            ocl="list_deployment_rebuilds(coordinator, visit_changes)",
            reads="own store",
        ),
        Definition(
            "chosen",
            ocl=(
                "the answer that the choice c picks: the one from the form or the coordinator's own"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-13 pre, "
                "QA-5)."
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
                "Every visit that a choice, a deletion or a card move names exists, and every "
                "doubt has its resolution (UC-13 V14.4, UC-13 V16.4)."
            ),
            ocl=(
                "visit_changes.answer_choices->forAll(c | visits[c.visit]->notEmpty()) and "
                "visit_changes.visit_deletions->forAll(x | visits[x.visit]->notEmpty() and "
                "(x.move_card_to->notEmpty() implies visits[x.move_card_to]->notEmpty()))"
            ),
            param="visit_changes",
        ),
        Clause.precondition(
            "P3",
            (
                "She chooses one source for every answer that both Epicollect and she changed "
                "(UC-13 V14.2)."
            ),
            ocl="visit_changes.answer_choices->forAll(c | c.chosen_source->notEmpty())",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The visit takes the time she chose.",
            ocl="visit_changes.answer_choices->forAll(c | visits[c.visit]^set_moment(chosen(c)))",
            guard="the answer is the date and time",
        ),
        Clause.postcondition(
            "Q2",
            "The visit takes the action she chose.",
            ocl="visit_changes.answer_choices->forAll(c | visits[c.visit]^set_action(chosen(c)))",
            guard="the answer is the action",
        ),
        Clause.postcondition(
            "Q3",
            "The visit takes the answer she chose on whether the camera was on.",
            ocl="visit_changes.answer_choices->forAll(c | visits[c.visit]^set_cameraOn(chosen(c)))",
            guard="the answer is whether the camera was on",
        ),
        Clause.postcondition(
            "Q4",
            "The visit takes the answer she chose on the clock.",
            ocl=(
                "visit_changes.answer_choices->forAll(c | "
                "visits[c.visit]^set_clockFoundWrong(chosen(c)))"
            ),
            guard="the answer is whether the clock was found wrong",
        ),
        Clause.postcondition(
            "Q5",
            "The visit takes the time she chose that the camera showed before the correction.",
            ocl=(
                "visit_changes.answer_choices->forAll(c | "
                "visits[c.visit]^set_cameraTimeBeforeCorrection(chosen(c)))"
            ),
            guard="the answer is the time before the correction",
        ),
        Clause.postcondition(
            "Q6",
            "The kept answer takes the text she chose.",
            ocl="visit_changes.answer_choices->forAll(c | keptAnswerOf(c)^set_text(chosen(c)))",
            guard="the answer is kept as written",
        ),
        Clause.postcondition(
            "Q7",
            (
                "A visit she deleted stops counting in its deployment; its record of removal stays "
                "(D-228, D-678)."
            ),
            ocl=(
                "visit_changes.visit_deletions->select(x | x.delete)->forAll(x | "
                "visits[x.visit]^destroy())"
            ),
            guard="the suggestion to delete the visit is accepted or kept by her",
        ),
        Clause.postcondition(
            "Q8",
            "A card she agreed to move is recorded at the repeating visit.",
            ocl=(
                "visit_changes.visit_deletions->select(x | x.delete and "
                "x.move_card_to->notEmpty())->forAll(x | "
                "visits[x.move_card_to]^replace_cardTakenOut(cardOf(x.visit)))"
            ),
            guard="the deleted visit took the card out",
        ),
        Clause.postcondition(
            "Q9",
            "A card she agreed to move is recorded at the repeating visit.",
            ocl=(
                "visit_changes.visit_deletions->select(x | x.delete and "
                "x.move_card_to->notEmpty())->forAll(x | "
                "visits[x.move_card_to]^replace_cardPutIn(cardOf(x.visit)))"
            ),
            guard="the deleted visit put the card in",
        ),
        Clause.postcondition(
            "Q10",
            (
                "A visit she keeps is marked as no longer in Epicollect, and the daily check does "
                "not offer it again."
            ),
            ocl=(
                "visit_changes.visit_deletions->select(x | not x.delete)->forAll(x | "
                "entryOf(visits[x.visit])^set_noLongerInEpicollect(true))"
            ),
            guard="she keeps a visit whose entry no longer exists",
        ),
        Clause.postcondition(
            "Q11",
            "Each rebuilt deployment takes the dates she confirmed.",
            ocl=(
                "rebuilds->forAll(r | deployments[r.deployment]^set_period(Tuple{start = "
                "r.after.start, end = r.after.end}))"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
