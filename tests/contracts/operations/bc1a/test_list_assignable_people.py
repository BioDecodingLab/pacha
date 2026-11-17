"""The contract tests of list_assignable_people, an operation of Annotation.

The operation lists the people who can take the batches, with their open load. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_assignable_people",
    query=True,
    definitions=(
        Definition(
            "neededRoles",
            ocl="batches->collect(b | self.batches[b].neededRole())",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-07 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every batch named exists in Annotation's store (UC-07 main.1, UC-07 V3.1).",
            ocl="batches->forAll(b | self.batches[b]->notEmpty())",
            param="batches",
        ),
        Clause.exception(
            "X1",
            errors.NobodyCanTakeBatches,
            "No active person holds the role that the selected batches need (UC-07 E1).",
            ocl=(
                "neededRoles->forAll(r | PeopleView.active()->select(p | "
                "PeopleView.rolesInForce(p)->includes(r))->isEmpty()) IMPLIES raise "
                "NobodyCanTakeBatches"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: person, roles, open_load, "
                "specialties, access_end, time_limit."
            ),
            ocl=(
                "PeopleView.active()->select(p | "
                "PeopleView.rolesInForce(p)->includesAll(neededRoles))->collect(p | Tuple{person = "
                "p.id, roles = PeopleView.rolesInForce(p), open_load = p.assignments->reject(a | "
                "a.state = #Complete)->size(), specialties = p.specialties, access_end = "
                "p.accessEnd, time_limit = p.timeLimit})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
