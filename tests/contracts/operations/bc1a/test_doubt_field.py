"""The contract tests of doubt_field, an operation of Annotation.

The operation records the expert's doubt on a field from an analysis, which sends the field to the
review queue (D-1014), and keeps her doubt as a message. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="doubt_field",
    query=False,
    definitions=(
        Definition(
            "a_field",
            ocl="fields[field_of_a_sequence]",
            reads="own store",
        ),
        Definition(
            "a_person",
            ocl="PeopleView[expert]",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-21 V16.1).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            (
                "A field of a sequence with this identifier exists in Annotation's store (UC-21 "
                "V16.1)."
            ),
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "She holds the expert role, the field is not yet Final, and the doubt names the "
                "reason «doubted in an analysis» (UC-21 V16.1, UC-21 V16.2)."
            ),
            ocl=(
                "a_person.rolesInForce->includes(#expert) and a_field.state <> #Final and "
                "doubt.reason = #'doubted in an analysis'"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new queue entry exists.",
            ocl="new_entry.new_instance_of(ReviewQueueEntry)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The entry concerns that field.",
            ocl="new_entry^add_fieldOfASequence(a_field)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "She raised the doubt.",
            ocl="new_entry^add_raisedBy(expert)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "A new message keeps her doubt.",
            ocl="new_doubt.new_instance_of(Message)",
            guard="doubt.text is given",
        ),
        Clause.postcondition(
            "Q7",
            "The message belongs to that field.",
            ocl="new_doubt^add_fieldOfASequence(a_field)",
            guard="doubt.text is given",
        ),
        Clause.postcondition(
            "Q8",
            "She wrote it.",
            ocl="new_doubt^add_author(expert)",
            guard="doubt.text is given",
        ),
        Clause.postcondition(
            "Q9",
            "The message records when it was written.",
            ocl="new_doubt^set_writtenAt(TrustedClock.now())",
            guard="doubt.text is given",
        ),
        Clause.postcondition(
            "Q10",
            "The message records the role she holds.",
            ocl="new_doubt^set_authorRole(#expert)",
            guard="doubt.text is given",
        ),
        Clause.postcondition(
            "Q11",
            "The message keeps her words.",
            ocl="new_doubt^set_text(doubt.text)",
            guard="doubt.text is given",
        ),
    ),
)

TestContract = CONTRACT.tests()
