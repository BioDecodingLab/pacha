"""The contract tests of open_sequence_answers, an operation of Annotation.

The operation records that the coordinator showed on purpose the answers on a sequence she still has
to answer in a batch she holds; her answers on it close. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="open_sequence_answers",
    query=False,
    definitions=(
        Definition(
            "seq_fields",
            ocl="fields->select(f | f.sequence.id = sequence)",
            reads="own store, Sequence.fields",
        ),
        Definition(
            "todo",
            ocl="seq_fields->select(f | f.shownBy->excludes(coordinator))",
            reads="own store, Person.fieldsShown",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-52 main.4a, UC-07 V1.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A sequence with this identifier exists, read through the Media view (UC-52 "
                "main.4a, UC-07 V1.1, UC-07 V2.1, UC-07 V5.1, UC-52 V8.2a)."
            ),
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "She has seen the warning that her answers on the sequence then close and others "
                "answer it, and confirmed (UC-52 post, D-1018)."
            ),
            ocl="seq_fields->forAll(f | f.shownWarningConfirmed(coordinator))",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new shown field exists for each field she opens.",
            ocl="new_shown.new_instance_of(ShownField)",
            guard="for each field f of todo",
        ),
        Clause.postcondition(
            "Q2",
            "The coordinator showed the answers of that field on purpose.",
            ocl="f^add_shownBy(coordinator)",
            guard="for each field f of todo",
        ),
        Clause.postcondition(
            "Q3",
            "The shown field records the moment.",
            ocl="new_shown^set_shownAt(TrustedClock.now())",
            guard="for each field f of todo",
        ),
    ),
)

TestContract = CONTRACT.tests()
