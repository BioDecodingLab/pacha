"""The contract tests of set_acceptance_targets, an operation of Models.

The coordinator changes one or more acceptance targets; PACHA creates a new, signed version of each,
which replaces the one in force. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="set_acceptance_targets",
    query=False,
    definitions=(
        Definition(
            "in_force",
            ocl="acceptanceTargets->select(t | t.replacedBy->isEmpty())",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-25 V5.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "No target is the ghosts target or the minimum of test tracks for F1, which a "
                "coordinator does not set here (UC-25 V5.1, UC-25 V6.1, D-474, the catalog's "
                "set_acceptance_targets)."
            ),
            ocl="targets->forAll(t | t.target <> #Ghosts and t.target <> #MinimumTestTracksForF1)",
            param=None,
        ),
        Clause.exception(
            "X2",
            errors.SignerRoleNotAllowed,
            "The person who signs holds no coordinator role in force (UC-25 V5.2, D-190).",
            ocl=(
                "not PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator) IMPLIES "
                "raise SignerRoleNotAllowed"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "One new acceptance target version exists for each target she changed.",
            ocl="targets->forAll(s | s.new_target.new_instance_of(AcceptanceTarget))",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The version names its kind.",
            ocl="new_target^set_kind(s.target)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The version keeps the new line.",
            ocl="new_target^set_line(s.value)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The version records when she signed it.",
            ocl="new_target^set_signedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The version belongs to the organisation.",
            ocl="new_target^add_organisation(OrganisationView.current)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The version names the coordinator who signed it.",
            ocl="new_target^add_signedBy(coordinator)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The version replaces the version of the same kind in force.",
            ocl="new_target^add_replaces(in_force->any(t | t.kind = s.target))",
            guard="a version of the kind was in force",
        ),
    ),
)

TestContract = CONTRACT.tests()
