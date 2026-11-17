"""The contract tests of get_next_blank, an operation of Annotation.

The operation returns the next blank answer that the sweep asks the expert to check, least certain
first. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_next_blank",
    query=True,
    definitions=(
        Definition(
            "held",
            ocl="assignments[member]->select(a | a.state = #Issued or a.state = #BeingWorked)",
            reads="own store, Assignment.holder",
        ),
        Definition(
            "blanks",
            ocl=(
                "held->collect(a | a.heldFields())->select(f | f.queueEntries->exists(e | "
                "e.waiting and (e.reason = #'disputed blank' or e.reason = #'blank drawn for the "
                "audit')))->reject(f | f.answeredBy(member))"
            ),
            reads="own store, ReviewBatch.fields, FieldOfASequence.queueEntries",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-16 V7.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: field, sequence, media, "
                "place, overridden_proposals."
            ),
            ocl=(
                "if blanks->isEmpty() then None else blanks->sortedBy(f | "
                "f.lead)->first()->collect(f | Tuple{field = f.id, sequence = f.sequence.id, media "
                "= MediaView.summaries(f.sequence), place = MediaView.place(f.sequence), "
                "overridden_proposals = f.overriddenProposals()->sortedBy(p | "
                "p.classificationProbability)->reverse()}) endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
