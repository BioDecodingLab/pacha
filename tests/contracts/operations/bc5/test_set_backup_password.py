"""The contract tests of set_backup_password, an operation of MediaService.

The coordinator sets the password that locks the coordinators' part of the backups, at the
organisation's first backup or the first since a coordinator's role was removed. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="set_backup_password",
    query=False,
    definitions=(
        Definition(
            "an_organisation",
            ocl="OrganisationView.current()",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-15 pre, "
                "QA-5, D-392, UC-15 V8.2)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The two entries are equal (UC-15 V8.3).",
            ocl="backup_password = repeated_password",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "The organisation needs a new password: this is its first backup, or the first "
                "since a coordinator's role was removed (UC-15 V8.1, UC-15 main.4)."
            ),
            ocl="BackupDestination.passwordReason()->notEmpty()",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "The organisation keeps the password in protected form in the coordinators' "
                "folder, so later backups do not ask again (UC-15 V8.4)."
            ),
            ocl="an_organisation^set_password(backup_password)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            (
                "The password records the day it was given, so each backup says which password "
                "locks it (UC-15 V8.4; D-371)."
            ),
            ocl="an_organisation^set_givenOn(TrustedClock.now())",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
