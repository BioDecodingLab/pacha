"""The contract tests of mark_medium_lost, an operation of MediaService.

The coordinator marks a medium lost, with the reason, when no copy is left anywhere, and decides
whether its sequence is annotated from the remaining media or withdrawn. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="mark_medium_lost",
    query=False,
    definitions=(
        Definition(
            "a_medium",
            ocl="allMedia[medium]",
            reads="own store",
        ),
        Definition(
            "a_sequence",
            ocl="a_medium.sequence",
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
            "A medium with this identifier exists (UC-14 E13).",
            ocl="a_medium->notEmpty()",
            param="medium",
        ),
        Clause.precondition(
            "P3",
            (
                "The file cannot be restored: it is unverified or unreadable, and no backup place "
                "holds a verified copy that counts; or it sits in the recycle bin or is erased "
                "(UC-14 E13, UC-14 E13.1, D-302, UC-16 E10.2, UC-48 E8.3)."
            ),
            ocl=(
                "((a_medium.fileState = #unverified or a_medium.fileState = #unreadable) and not "
                "a_medium.verifiedCopy->exists(c | c.countsAsVerified)) or a_medium.fileState = "
                "#inTheRecycleBin or a_medium.fileState = #erased"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The medium is lost; its record and metadata stay (UC-14 E13.3; D-302).",
            ocl="a_medium^set_fileState(#lost)",
            guard="the file is unverified or unreadable",
        ),
        Clause.postcondition(
            "Q2",
            "The medium keeps the reason she gave.",
            ocl="a_medium^set_fileStateReason(reason)",
            guard="the file is unverified or unreadable",
        ),
        Clause.postcondition(
            "Q3",
            "The medium records when it was marked lost (D-371).",
            ocl="a_medium^set_fileStateSince(TrustedClock.now())",
            guard="the file is unverified or unreadable",
        ),
        Clause.postcondition(
            "Q4",
            (
                "The sequence leaves annotation when she chose to withdraw it, or when every one "
                "of its media is lost (UC-14 E13.2, E13.3; D-302, D-537)."
            ),
            ocl=(
                "(sequence_decision = #WithdrawFromAnnotation or a_sequence.media->forAll(m | "
                "m.fileState = #lost)) implies a_sequence^set_withdrawn(true)"
            ),
            guard="the file is unverified or unreadable",
        ),
        Clause.postcondition(
            "Q5",
            (
                "The medium keeps its file state, with its reason and its time, and only the "
                "decision about its sequence applies (UC-16 E10.2, UC-48 E8.3; D-302)."
            ),
            ocl=(
                "a_medium.fileState = a_medium.fileState@pre and a_medium.fileStateReason = "
                "a_medium.fileStateReason@pre and a_medium.fileStateSince = "
                "a_medium.fileStateSince@pre and (sequence_decision = #WithdrawFromAnnotation "
                "implies a_sequence^set_withdrawn(true))"
            ),
            guard="the file is in the recycle bin or erased",
        ),
    ),
)

TestContract = CONTRACT.tests()
