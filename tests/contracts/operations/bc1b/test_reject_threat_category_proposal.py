"""The contract tests of reject_threat_category_proposal, an operation of Annotation.

A coordinator rejects, with her reason, a threat category that an expert proposed in the species
table. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="reject_threat_category_proposal",
    query=False,
    definitions=(
        Definition(
            "a_proposal",
            ocl="threatCategoryProposals[threat_category_proposal]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-37 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A threat category proposal with this identifier exists (UC-37 V3.1).",
            ocl="threatCategoryProposals[threat_category_proposal]->notEmpty()",
            param="threat_category_proposal",
        ),
        Clause.exception(
            "X1",
            errors.ProposalNoLongerPending,
            (
                "A rule version took the proposal in, or another coordinator rejected it, after "
                "the list showed it (UC-37 E2, I-75)."
            ),
            ocl="a_proposal.state <> #Pending IMPLIES raise ProposalNoLongerPending",
        ),
        Clause.postcondition(
            "Q1",
            "The proposal keeps her reason; it is Rejected from now on.",
            ocl="a_proposal^set_rejectionReason(reason)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
