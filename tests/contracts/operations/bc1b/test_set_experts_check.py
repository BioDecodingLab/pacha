"""The contract tests of set_experts_check, an operation of Annotation.

A coordinator sets how many sequences the experts answer together and blind, and when. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="set_experts_check",
    query=False,
    definitions=(
        Definition(
            "the_organisation",
            ocl="PeopleView[coordinator].organisation",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-47 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every expert or specialist of the setting exists (UC-47 V6.1).",
            ocl=(
                "setting.experts->forAll(e | PeopleView[e]->notEmpty() and "
                "PeopleView[e].rolesInForce->exists(r | r = #Expert or r = #Specialist))"
            ),
            param="setting",
        ),
        Clause.precondition(
            "P3",
            (
                "The setting names at least three experts when the organisation has three or more "
                "(UC-47 V6.1)."
            ),
            ocl=(
                "setting.experts->size() >= if activeExperts()->size() >= 3 then 3 else "
                "activeExperts()->size() endif"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The organisation keeps how many sequences the experts answer together.",
            ocl="the_organisation^set_expertsCheckSize(setting.sequences)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
