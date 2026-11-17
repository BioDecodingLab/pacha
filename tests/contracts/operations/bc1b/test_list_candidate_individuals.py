"""The contract tests of list_candidate_individuals, an operation of Annotation.

The operation lists the catalogue's individuals of the animal's species, those seen at its station
first and the most recent first, narrowed by characteristics. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_candidate_individuals",
    query=True,
    definitions=(
        Definition(
            "a_track",
            ocl="tracks[track]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or specialist role "
                "(UC-48 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #Specialist)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A track with this identifier exists (UC-48 main.2).",
            ocl="tracks[track]->notEmpty()",
            param="track",
        ),
        Clause.precondition(
            "P3",
            (
                "Every characteristic she narrows by comes from the list of the species (UC-48 "
                "main.2)."
            ),
            ocl="characteristics->forAll(c | characteristics[c]->notEmpty())",
            param="characteristics",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: individual, code, "
                "reference_photos, characteristics, seen_at_this_station, last_seen."
            ),
            ocl=(
                "individuals->select(i | i.species = speciesOf(a_track) and i.state = #Confirmed "
                "and characteristics->forAll(c | i.characteristics->exists(x | x.id = "
                "c)))->sortedBy(i | seenHereFirst(i, a_track))->collect(i | Tuple{individual = "
                "i.id, code = i.code, reference_photos = i.referencePhotos->collect(p | "
                "photoRef(p)), characteristics = i.characteristics->collect(x | x.id), "
                "seen_at_this_station = i.seenAtStationOf(a_track), last_seen = i.lastSeen})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
