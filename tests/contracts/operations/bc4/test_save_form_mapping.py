"""The contract tests of save_form_mapping, an operation of FieldRegister.

The coordinator saves which Epicollect question fills which deployment field; later imports from the
same form use it at once. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="save_form_mapping",
    query=False,
    definitions=(
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="view of BC2",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-13 pre, "
                "QA-5)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "The mapping matches the answers that the deployments need: the action, its date "
                "and time, and the camera (UC-13 E8, UC-13 V8.3, D-650)."
            ),
            ocl="matches->collect(m | m.meaning)->includesAll(Set{#Action, #DateAndTime, #Camera})",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "One mapped question exists for each match: the form's question and the meaning it "
                "fills."
            ),
            ocl=(
                "matches->forAll(m | new_line.new_instance_of(MappedQuestion) and "
                "new_line^set_question(m.question) and new_line^set_meaning(m.meaning) and "
                "new_line^add_organisation(org))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The earlier mapped questions of the organisation are replaced.",
            ocl="earlierMappedQuestions(org)->forAll(l | l^destroy())",
            guard="a mapping exists",
        ),
    ),
)

TestContract = CONTRACT.tests()
