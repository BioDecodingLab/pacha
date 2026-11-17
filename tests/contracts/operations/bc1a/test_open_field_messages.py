"""The contract tests of open_field_messages, an operation of Annotation.

The operation records that the coordinator chose to read the messages about a field not yet Final,
which takes the field out of her review work. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="open_field_messages",
    query=False,
    definitions=(
        Definition(
            "a_field",
            ocl="fields->select(g | g.sequence.id = sequence and g.field.id = field)->any(true)",
            reads="own store, Sequence.fields, ObservationField.fieldsOfSequences",
        ),
        Definition(
            "a_person",
            ocl="PeopleView[coordinator]",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-45 V8.4).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists, read through the Media view (UC-45 V8.4).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "The observation field exists and the sequence has a field of it (UC-45 V8.2, "
                "UC-45 V8.4)."
            ),
            ocl="a_field->notEmpty()",
            param="field",
        ),
        Clause.precondition(
            "P4",
            (
                "The field is not yet Final and she has not shown it before, because the messages "
                "about a Final field are visible without this act (UC-45 V8.1, UC-45 V8.2)."
            ),
            ocl="a_field.state <> #Final and a_field.shownBy->excludes(coordinator)",
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "She has seen the warning that the field then leaves her review work and confirmed "
                "(UC-45 V8.3, UC-45 V8.4, D-744)."
            ),
            ocl="a_field.shownWarningConfirmed(coordinator)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new shown field exists.",
            ocl="new_shown.new_instance_of(ShownField)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The coordinator showed the answers of that field on purpose.",
            ocl="a_field^add_shownBy(coordinator)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The shown field records the moment.",
            ocl="new_shown^set_shownAt(TrustedClock.now())",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
