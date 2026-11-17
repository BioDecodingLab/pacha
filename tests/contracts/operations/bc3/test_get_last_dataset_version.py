"""The contract tests of get_last_dataset_version, an operation of Models.

The operation returns the newest dataset version of a line. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="get_last_dataset_version",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-08 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A line with this name exists (UC-08 main.5, UC-08 E8.2).",
            ocl="lines->exists(l | l.name = line_name)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: version, line, number, "
                "hash, parent_version, author, target_fields, categories, split, agreement, "
                "media_excluded, frames_per_second, crops_per_track, detectors, evidence_level, "
                "no_test_at_new_place."
            ),
            ocl=(
                "lines->any(l | l.name = line_name).version->sortedBy(number)->last()->collect(v | "
                "Tuple{version = v.id, line = v.line.name, number = v.number, hash = v.hash, "
                "parent_version = v.parent.id, author = v.generatedBy.id, target_fields = "
                "v.fields->select(carriedField.isTarget).id, categories = v.categoryCounts(), "
                "split = v.splitPreview(), agreement = v.fields.agreement, media_excluded = "
                "v.excludedMedia, frames_per_second = v.framesPerSecond, crops_per_track = "
                "v.cropsPerTrack, detectors = v.detectorUses, evidence_level = v.evidenceLevel, "
                "no_test_at_new_place = not v.hasTestStations})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
