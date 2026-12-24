"""The contract tests of decide_late_acts, an operation of Synchronisation.

A coordinator decides on one group of the list in one signed act, after PACHA showed her which
fields would change state. The acts join the work from then on, or stay out of it. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="decide_late_acts",
    query=False,
    definitions=(
        Definition(
            "folders",
            ocl=(
                "records->collect(r | RecordFile.allInstances()->any(f | "
                "f.records->includes(r)).folder)->asSet()"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (CE-7, D-190).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Each record stands in the list of late acts, so none was refused for a revoked "
                "key, a false signature or a missing permission (CE-7, UC-10 E18, UC-10 E23)."
            ),
            ocl=(
                "records->notEmpty() and records->forAll(r | "
                "list_late_acts(coordinator).acts->flatten()->exists(a | a.record = r))"
            ),
            param="records",
        ),
        Clause.postcondition(
            "Q1",
            (
                "One signed record names the acts and the choice, in the folder that holds the "
                "acts (D-955)."
            ),
            ocl=(
                "folders->forAll(f | new_decision.new_instance_of(LateActsDecision) and "
                "new_decision^set_records(records->select(r | r.folder = f)) and "
                "new_decision^set_choice(choice))"
            ),
            guard="for each folder that holds an act of the group",
        ),
        Clause.postcondition(
            "Q2",
            (
                "The acts count from the arrival of the decision, and each module handles them "
                "once more without a second effect (C52 of D-1079)."
            ),
            ocl="records->forAll(r | an_act^set_countedFrom(new_decision.arrivedAt))",
            guard="choice = #Count",
        ),
    ),
)

TestContract = CONTRACT.tests()
