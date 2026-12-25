"""The contract tests of change_file_state, an operation of MediaService.

A coordinator takes a photo or a clip out of use with her reason, one by one or for a whole card or
deployment. She may bring it back while it waits in the recycle bin, delete it for good, or keep it
for coordinators only. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="change_file_state",
    query=False,
    definitions=(
        Definition(
            "selected",
            ocl=(
                "if media.media->notEmpty() then media.media->collect(i | allMedia[i]) else "
                "allMedia->select(m | m.card.id = media.card or m.deployment.id = "
                "media.deployment) endif"
            ),
            reads="own store",
        ),
        Definition(
            "outside_bin",
            ocl=(
                "selected->select(m | m.fileState = #available or m.fileState = #unverified or "
                "m.fileState = #unreadable)"
            ),
            reads="own store",
        ),
        Definition(
            "state_before_bin",
            ocl=(
                "the fileState that m held in the version of its record before the one that sent "
                "it to the recycle bin"
            ),
            reads="own store",
        ),
        Definition(
            "in_bin",
            ocl="selected->select(m | m.fileState = #inTheRecycleBin)",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-10 V7.1, "
                "UC-10 V7.2, D-190)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "The selection names at least one medium, and each medium that it names exists "
                "(UC-10 V7.1)."
            ),
            ocl=(
                "selected->notEmpty() and (media.media->notEmpty() implies media.media->forAll(i | "
                "allMedia[i]->notEmpty()))"
            ),
            param="media",
        ),
        Clause.precondition(
            "P3",
            (
                "The present state of each file allows the change: from available, unverified or "
                "unreadable to in the recycle bin, erased or retained, and from in the recycle bin "
                "to available or erased. A retained file changes no more, since no flow undoes the "
                "mark «retener» (UC-10 V7.1, UC-10 V7.2, D-956, D-1114)."
            ),
            ocl=(
                "selected->forAll(m | outside_bin->includes(m) or in_bin->includes(m)) and ((state "
                "= #inTheRecycleBin or state = #retained) implies in_bin->isEmpty()) and (state = "
                "#available implies outside_bin->isEmpty()) and (state = #inTheRecycleBin or state "
                "= #available or state = #erased or state = #retained)"
            ),
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "A reason is given when files go to the recycle bin or become retained and when a "
                "file outside the bin is erased, and a restore takes none (UC-10 V7.1, UC-10 V7.2, "
                "D-956, D-1114)."
            ),
            ocl=(
                "((state = #inTheRecycleBin or state = #retained or (state = #erased and "
                "outside_bin->notEmpty())) implies reason->notEmpty()) and (state = #available "
                "implies reason->isEmpty())"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "The file takes the new state; a restored file takes back the state it had before "
                "the recycle bin. The rest of its record stays (UC-10 V7.2)."
            ),
            ocl="m^set_fileState(if state = #available then state_before_bin else state endif)",
            guard="for each m of selected",
        ),
        Clause.postcondition(
            "Q2",
            (
                "The file keeps the reason she gave, or none. On an erased file, a reason marks an "
                "erasure with «Borrar el archivo» (D-956)."
            ),
            ocl="m^set_fileStateReason(reason)",
            guard="for each m of selected",
        ),
        Clause.postcondition(
            "Q3",
            "The file records when its state changed (D-371).",
            ocl="m^set_fileStateSince(TrustedClock.now())",
            guard="for each m of selected",
        ),
    ),
)

TestContract = CONTRACT.tests()
