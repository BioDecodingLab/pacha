"""The contract tests of write_message, an operation of Annotation.

The operation creates a message on a field of a sequence, as a doubt, a reply or a comment, signed
and dated. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="write_message",
    query=False,
    definitions=(
        Definition(
            "a_field",
            ocl=(
                "fields->select(g | g.sequence.id = draft.sequence and g.field.id = "
                "draft.field)->any(true)"
            ),
            reads="own store, Sequence.fields, ObservationField.fieldsOfSequences",
        ),
        Definition(
            "a_person",
            ocl="PeopleView[author]",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-45 pre, UC-45 main.3).",
            ocl="PeopleView[author]->notEmpty()",
            param="author",
        ),
        Clause.precondition(
            "P2",
            (
                "The sequence, the observation field, the person named, the message answered and "
                "the medium cited all exist, and the sequence has a field of that observation "
                "field (UC-45 main.3, UC-45 V1.1, UC-45 V9.1)."
            ),
            ocl=(
                "MediaView[draft.sequence]->notEmpty() and a_field->notEmpty() and "
                "(draft.addressed_to->isEmpty() or PeopleView[draft.addressed_to]->notEmpty()) and "
                "(draft.reply_to->isEmpty() or messages[draft.reply_to]->notEmpty())"
            ),
            param="draft",
        ),
        Clause.precondition(
            "P3",
            "A reply takes the field of the message it answers (UC-45 main.3).",
            ocl="draft.reply_to->isEmpty() or messages[draft.reply_to].fieldOfASequence = a_field",
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "A cited medium belongs to the sequence, and a cited moment lies within the clip "
                "(UC-45 V5.1, UC-45 E4)."
            ),
            ocl=(
                "draft.reference->isEmpty() or MediaView.holdsMoment(draft.sequence, "
                "draft.reference)"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.AddresseeCannotRead,
            "The person named cannot read the messages about the field (UC-45 E3, UC-45 V9.2).",
            ocl=(
                "draft.addressed_to->notEmpty() and "
                "a_field.readingBarrierFor(draft.addressed_to)->notEmpty() IMPLIES raise "
                "AddresseeCannotRead"
            ),
        ),
        Clause.exception(
            "X2",
            errors.MessageCarriesPrivateData,
            (
                "The text holds a pair of coordinates, a phone number or an e-mail address (UC-45 "
                "E6, D-1011)."
            ),
            ocl="draft.text.holdsPrivateData() IMPLIES raise MessageCarriesPrivateData",
        ),
        Clause.postcondition(
            "Q1",
            "A new message exists.",
            ocl="new_message.new_instance_of(Message)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The message concerns that field.",
            ocl="new_message^add_fieldOfASequence(a_field)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "She signed it.",
            ocl="new_message^add_author(author)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The message records when it was written.",
            ocl="new_message^set_writtenAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The message records the role she writes in.",
            ocl="new_message^set_authorRole(a_person.roleWritingAs(a_field))",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The message keeps her words.",
            ocl="new_message^set_text(draft.text)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The message is for that person.",
            ocl="new_message^add_addressedTo(draft.addressed_to)",
            guard="draft.addressed_to is given",
        ),
        Clause.postcondition(
            "Q8",
            "The message answers that message.",
            ocl="new_message^add_repliesTo(draft.reply_to)",
            guard="draft.reply_to is given",
        ),
        Clause.postcondition(
            "Q9",
            "The message points to that medium, kept as an identifier of the Media module.",
            ocl="new_message^add_pointsTo(draft.reference.medium)",
            guard="draft.reference is given",
        ),
        Clause.postcondition(
            "Q10",
            "The message points to that moment of a clip.",
            ocl="new_message^set_instant(draft.reference.moment)",
            guard="draft.reference names a moment of a clip",
        ),
    ),
)

TestContract = CONTRACT.tests()
