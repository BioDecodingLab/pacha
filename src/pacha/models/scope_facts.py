"""The facts that only the views of other modules hold and that the preview of a version shows.

The draw reads the stations' tracks, units and categories (D-556). The preview shows more: the
taxonomy that a merge needs, and the figures of the scope that no split changes, such as the box
sizes and the agreement. The adapter of ``DatasetSources`` reads them from the views of Annotation,
Media and the Field register and hands them over as plain values, so the module's rules never
open another module's file (D-1038, D-1057).
"""

from dataclasses import dataclass

from pacha.shared_kernel.dtos import AcceptedProposals, FieldAlpha
from pacha.shared_kernel.enumerations import TaxonRank
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId


@dataclass(frozen=True, slots=True)
class ValueFacts:
    """What the preview knows of one value that a category stands for.

    Attributes:
        field: The observation field that the value belongs to, so a category names its field.
        rank: The value's rank in the taxonomy, or None for a value that has none, such as a
            behaviour (UC-08 V2).
        coarser: The value one rank up, such as the genus of a species, which a merge turns the
            category into; None where the value has no coarser rank (UC-08 V2).
    """

    field: ObservationFieldId
    rank: TaxonRank | None = None
    coarser: FieldValueId | None = None


@dataclass(frozen=True, slots=True)
class ScopeFigures:
    """The figures of the scope that no split changes and that only the views can count.

    Attributes:
        empty_share: The share of the scope's sequences in which no animal appears.
        people_media_count: The media of the scope that show people, which the version includes
            or leaves out by the organisation's choice (UC-08 main.1, D-961).
        box_sizes: The size of each box that a detector drew, as the share of its frame.
        crops_per_track: The crops that each track gives at the organisation's settings.
        agreement: The agreement that UC-09 measured over the scope, one figure for each field
            (UC-08 main.3).
        unchanged_acceptance_share: The share of the labels that accept a model's proposal
            unchanged (D-459, D-783).
        accepted_proposals: How many labels each person gave by accepting each model's proposals.
    """

    empty_share: float = 0.0
    people_media_count: int = 0
    box_sizes: tuple[float, ...] = ()
    crops_per_track: tuple[float, ...] = ()
    agreement: tuple[FieldAlpha, ...] = ()
    unchanged_acceptance_share: float = 0.0
    accepted_proposals: tuple[AcceptedProposals, ...] = ()
