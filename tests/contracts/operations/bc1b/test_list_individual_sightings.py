"""The contract tests of list_individual_sightings, an operation of Annotation.

The operation lists the media of the earlier sightings of an individual, with when each was seen and
the state of its file. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_individual_sightings",
    query=True,
    definitions=(
        Definition(
            "an_individual",
            ocl="individuals[individual]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the annotator, expert, specialist "
                "role (UC-48 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Annotator or r = #Expert or r = #Specialist)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "An individual with this identifier exists in the catalogue (UC-48 main.2, UC-02 "
                "V15.1)."
            ),
            ocl="individuals[individual]->notEmpty()",
            param="individual",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: medium, seen_at, file_state.",
            ocl=(
                "an_individual.sightings->collect(t | MediaView.mediaOf(t.sequence))->collect(m | "
                "Tuple{medium = m.id, seen_at = m.timestamp, file_state = m.fileState})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
