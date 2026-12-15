"""The contract tests of remove_misplaced_copy, an operation of Synchronisation.

The first coordinator's computer that finds a copy of a record file where it must not stay removes
it at once and tells every coordinator what it removed and from where. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="remove_misplaced_copy",
    query=False,
    definitions=(
        Definition(
            "a_coordinator",
            ocl="people[coordinator]",
            reads="own store",
        ),
        Definition(
            "a_copy",
            ocl=(
                "RecordFile.allInstances()->any(f | f.computer_key = misplaced_copy.computer_key "
                "and f.number = misplaced_copy.number and f.folder = misplaced_copy.folder and "
                "f.liesIn(found_in) and (found_in.widerReadersThan(f.folder) or "
                "f.holdsBlankedText()))"
            ),
            reads="the listing of the cloud store and the copy's lines",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-10 pre).",
            ocl="people[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A copy of the record file with this reference lies in found_in (UC-10 E22.1, "
                "UC-10 E17.3)."
            ),
            ocl="a_copy->notEmpty()",
            param="misplaced_copy",
        ),
        Clause.precondition(
            "P3",
            (
                "This folder has wider readers than the folder that the copy's signed first line "
                "names, or the copy holds the text of a record that a coordinator blanked (UC-10 "
                "E22.1, UC-10 E17.3, D-354, D-955, D-987)."
            ),
            ocl="found_in.widerReadersThan(a_copy.folder) or a_copy.holdsBlankedText()",
            param="found_in",
        ),
        Clause.precondition(
            "P4",
            "The actor holds the coordinator role in force (UC-10 E22.1, UC-10 E17.3, D-970).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The copy is gone from found_in (UC-10 E22.1, E17.3; D-970).",
            ocl="a_copy^destroy()",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            (
                "A record MisplacedCopyRemoval in the coordinators' folder names the copy and "
                "found_in, so every coordinator learns what was removed and from where (D-970)."
            ),
            ocl=(
                "new_removal.new_instance_of(MisplacedCopyRemoval) and "
                "new_removal^set_copy(misplaced_copy) and new_removal^set_foundIn(found_in)"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
