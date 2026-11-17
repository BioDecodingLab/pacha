"""The contract tests of doubt_model_label, an operation of Models.

The expert doubts a label that only a model gave, at the models-only evidence level; PACHA records
the doubt and sends the label to the annotators' check. No answer changes. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="doubt_model_label",
    query=False,
    definitions=(
        Definition(
            "the_field",
            ocl="label.fieldOfLabel()",
            reads="own store and BC1 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-21 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A model label with this identifier exists (UC-21 V16.1).",
            ocl="predictions[label]->notEmpty()",
            param="label",
        ),
        Clause.postcondition(
            "Q1",
            "A queue entry exists for the doubted label.",
            ocl="new_entry.new_instance_of(ReviewQueueEntry)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The entry names the field of the sequence the label belongs to.",
            ocl="new_entry^add_fieldOfASequence(the_field)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The entry names the expert who doubted.",
            ocl="new_entry^add_raisedBy(expert)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
