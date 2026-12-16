"""The contract tests of write_confidentiality_commitment, an operation of Synchronisation.

The coordinator accepts the text by saving it, so the act writes no separate acceptance. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="write_confidentiality_commitment",
    query=False,
    definitions=(
        Definition(
            "a_coordinator",
            ocl="people[coordinator]",
            reads="own store",
        ),
        Definition(
            "the_org",
            ocl="organisation",
            reads="own store; one organisation for each local store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "The person holds the coordinator role in force (UC-46 main.4, D-992, D-190).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "The text holds at least one character that is not white space, such as a letter "
                "(UC-46 main.4, D-959)."
            ),
            ocl="text.trim() <> ''",
            param="text",
        ),
        Clause.postcondition(
            "Q1",
            (
                "A record ConfidentialityCommitment in the shared folder carries the text, because "
                "a person who signs up reads that folder before she has a role (UC-44 main.3; "
                "D-959, D-992)."
            ),
            ocl=(
                "new_commitment.new_instance_of(ConfidentialityCommitment) and "
                "new_commitment^set_organisation(the_org) and new_commitment^set_text(text)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            (
                "get_sign_up_prefill returns the text of the latest such record in the record "
                "series, so the new text counts once its record arrives; a person who accepted an "
                "earlier text is not asked again (UC-44 main.3; D-694, D-959)."
            ),
            ocl=(
                "the_org.commitmentText() = ConfidentialityCommitment.allInstances()->select(c | "
                "c.arrived() and c.counts())->sortedBy(c | c.arrivalKey())->last().text"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            (
                "The checklist step WriteConfidentialityCommitment shows marked, since a "
                "commitment exists (UC-46 main.4; D-813)."
            ),
            ocl="the_org.checklist()->any(i | i.step = #WriteConfidentialityCommitment).marked",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
