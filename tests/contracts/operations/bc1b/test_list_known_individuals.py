"""The contract tests of list_known_individuals, an operation of Annotation.

The operation lists the known individuals of the track's species, those seen at this station first
and the most recent first. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_known_individuals",
    query=True,
    definitions=(
        Definition(
            "a_sequence",
            ocl="sequences[sequence]",
            reads=(
                "own store; tracks and fields of the sequence belong to Annotation "
                "(Sequence.tracks, Sequence.fields)"
            ),
        ),
        Definition(
            "her_species",
            ocl=(
                "a_sequence.fields->select(g | g.track.id = track and g.field.kind = "
                "#species)->collect(observations)->flatten()->select(o | o.classifiedBy.id = "
                "annotator and o.state = #Current)->collect(values)->flatten()->any(true)"
            ),
            reads="own store, FieldOfASequence.observations, Observation.values",
        ),
        Definition(
            "the_station",
            ocl="MediaView.stationOf(sequence)",
            reads="BC5 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the annotator role (UC-02 V15.1).",
            ocl=(
                "PeopleView[annotator]->notEmpty() and "
                "PeopleView[annotator].rolesInForce->exists(r | r = #Annotator)"
            ),
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists (UC-02 V15.1).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            "The track is a track of the sequence (UC-02 V15.1).",
            ocl="a_sequence.tracks->exists(t | t.id = track)",
            param="track",
        ),
        Clause.precondition(
            "P4",
            (
                "Her current answer on the species field of the track names a species identified "
                "individually (UC-02 V15, UC-02 V15.1, Species.identifiedIndividually)."
            ),
            ocl="her_species->notEmpty() and her_species.identifiedIndividually",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: individual, code, "
                "characteristics, reference_photos, last_seen, seen_at_station."
            ),
            ocl=(
                "individuals->select(i | i.species = her_species and i.state = "
                "#Confirmed)->collect(i | Tuple{individual = i.id, code = i.code, characteristics "
                "= i.characteristics->collect(x | Tuple{characteristic = x.id, wording = "
                "x.wording}), reference_photos = i.referencePhotos->collect(p | Tuple{medium = "
                "p.medium.id, flank = p.flank, file_state = MediaView.fileState(p.medium)}), "
                "last_seen = i.lastSeen, seen_at_station = i.seenAt(the_station)})->sortedBy(c | "
                "c.seen_at_station, c.last_seen)"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
