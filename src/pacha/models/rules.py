"""The pure rules of Models and datasets, which the service applies and tests check alone.

Each rule reads only its arguments, so a property-based test can check it over generated inputs
(D-1047). The service reads the store and the ports, then asks these rules.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.dtos import CategoryMapping, DeclaredTraining
from pacha.shared_kernel.enumerations import DeclaredPart, LicenceRestriction, TrainingAnswer
from pacha.shared_kernel.identifiers import DatasetVersionId, StationId

# The licences that allow both redistribution and commercial use, by their SPDX identifiers in
# lower case. A model under one of them may travel with PACHA and its exports; any other licence
# makes the model «solo para uso local» (D-849). The list grows by one line (C13 of D-1066).
OPEN_LICENCES: Final = frozenset(
    {
        "0bsd",
        "agpl-3.0",
        "apache-2.0",
        "bsd-2-clause",
        "bsd-3-clause",
        "bsl-1.0",
        "cc-by-4.0",
        "cc-by-sa-4.0",
        "cc0-1.0",
        "gpl-2.0",
        "gpl-3.0",
        "isc",
        "lgpl-2.1",
        "lgpl-3.0",
        "mit",
        "mpl-2.0",
        "unlicense",
        "zlib",
    }
)

# SPDX writes a GPL family licence with one of these endings, which change nothing here.
_SPDX_ENDINGS: Final = ("-only", "-or-later")

# The words of a licence text that forbid commercial use, such as CC-BY-NC-4.0 (D-849).
_NON_COMMERCIAL: Final = ("-nc", "noncommercial", "non-commercial")

# The words of a licence text that forbid passing the model on (D-849).
_CLOSED: Final = ("proprietary", "all rights reserved")


def licence_restrictions(licence: str) -> frozenset[LicenceRestriction]:
    """Read what a licence text forbids: redistribution, commercial use, or nothing known.

    A licence of OPEN_LICENCES forbids nothing. A text that names a non-commercial or a closed
    licence forbids what it names. Any other text is Unknown, because PACHA cannot tell what it
    allows, and an unknown licence keeps the model on the organisation's computers (D-849).

    Example: «CC-BY-NC-4.0» forbids commercial use, «MIT» forbids nothing, and «custom» is
    Unknown.

    Args:
        licence: The licence as the practitioner gave it, an SPDX identifier or a text.

    Returns:
        The restrictions; empty for an open licence.
    """
    text = " ".join(licence.casefold().split())
    identifier = text
    for ending in _SPDX_ENDINGS:
        identifier = identifier.removesuffix(ending)
    if identifier in OPEN_LICENCES:
        return frozenset()
    found: set[LicenceRestriction] = set()
    if any(word in text for word in _NON_COMMERCIAL):
        found.add(LicenceRestriction.FORBIDS_COMMERCIAL_USE)
    if any(word in text for word in _CLOSED):
        found.add(LicenceRestriction.FORBIDS_REDISTRIBUTION)
    return frozenset(found or {LicenceRestriction.UNKNOWN})


def is_local_use_only(licence: str) -> bool:
    """Tell whether a model stays on the organisation's computers, from its licence (D-849).

    Args:
        licence: The licence as the practitioner gave it.

    Returns:
        True when the licence forbids redistribution or commercial use or is unknown.
    """
    return bool(licence_restrictions(licence))


def unmapped_categories(categories: Iterable[str], mapping: Iterable[CategoryMapping]) -> list[str]:
    """List the categories of a model that no line of the mapping names (UC-28 E1, E5).

    Args:
        categories: The categories that the model's file declares.
        mapping: The lines that map a category to a value of the job.

    Returns:
        The unmapped categories, sorted, so a message names them in a stable order.
    """
    mapped = {line.model_category for line in mapping}
    return sorted(set(categories) - mapped)


@dataclass(frozen=True)
class DeclaredFacts:
    """What the model keeps of the practitioner's declaration about its training (D-922).

    Attributes:
        learned_from_own_photos: True or False when somebody knows; None for «no se sabe».
        declared_part: The part of the declared version it learned from; None unless it learned
            from the organisation's photos.
        declared_version: The dataset version it learned from, when it learned from one.
        stations_may_have_seen: The stations that an evaluation shows apart (UC-28 V3.2).
    """

    learned_from_own_photos: bool | None
    declared_part: DeclaredPart | None
    declared_version: DatasetVersionId | None
    stations_may_have_seen: frozenset[StationId]


def declared_facts(training: DeclaredTraining) -> DeclaredFacts:
    """Turn the declared training into the facts that the model keeps (Q10, Q11, Q14).

    A model that learned from the organisation's photos keeps the version and the stations she
    named. Named stations mean the training part of the version; no named station means every
    station of it, since the declaration then names no part. «No se sabe» keeps no fact, and
    every evaluation then shows each station apart (UC-28 V3.2).

    Example: «learned from the training part of valle-2025-v2, station ALT02» gives True, the
    training stations, valle-2025-v2 and {ALT02}.

    Args:
        training: The declaration of the import.

    Returns:
        The facts.
    """
    if training.training_answer is TrainingAnswer.LEARNED_FROM_ORGANISATION_PHOTOS:
        part = DeclaredPart.TRAINING_STATIONS if training.stations else DeclaredPart.ALL_STATIONS
        return DeclaredFacts(
            learned_from_own_photos=True,
            declared_part=part,
            declared_version=training.dataset_version,
            stations_may_have_seen=training.stations,
        )
    learned = False if training.training_answer is TrainingAnswer.DID_NOT_LEARN else None
    return DeclaredFacts(
        learned_from_own_photos=learned,
        declared_part=None,
        declared_version=None,
        stations_may_have_seen=frozenset(),
    )
