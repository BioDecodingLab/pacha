"""The pure rules of Models and datasets, which the service applies and tests check alone.

Each rule reads only its arguments, so a property-based test can check it over generated inputs
(D-1047). The service reads the store and the ports, then asks these rules.
"""

import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.dtos import (
    CategoryMapping,
    DeclaredTraining,
    ModelToImport,
    RegisteredModelRow,
    ValidationFailure,
)
from pacha.shared_kernel.enumerations import (
    DeclaredPart,
    LicenceRestriction,
    ModelState,
    TrainingAnswer,
    ValidationFailureReason,
)
from pacha.shared_kernel.identifiers import DatasetVersionId, FieldValueId, StationId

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


# The detection threshold that a public detector carries from its registration, by its lower-case
# name, version and size: 0.2 for MegaDetector v6 in its compact size, the benchmark's choice
# (D-965). Another public detector has none until an expert types one (UC-26 V3). The table grows
# by one line (C13 of D-1066).
DEFAULT_DETECTION_THRESHOLDS: Final = {("megadetector", "v6", "mdv6-mit-yolov9-c"): 0.2}

# A megabyte counts a million bytes, as the Desktop shell writes a size on its screens, so a
# file of 610,000,000 bytes shows as the 610 MB of UC-28 V1.2.
BYTES_PER_MEGABYTE: Final = 1_000_000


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


def distinct_categories(categories: Iterable[str]) -> list[str]:
    """Keep each category once, in the order that the model's file or source names them.

    Args:
        categories: The categories that the source declares, which may name one twice.

    Returns:
        The categories without repeats.
    """
    return list(dict.fromkeys(categories))


def mapping_lines(mapping: Mapping[str, FieldValueId]) -> tuple[CategoryMapping, ...]:
    """Give the lines of a stored mapping, sorted by category so every read agrees (UC-28 V4.2).

    Args:
        mapping: The value that each category of a registered model stands for.

    Returns:
        One line per category, in the order of the category names.
    """
    return tuple(
        CategoryMapping(model_category=category, mapped_value=value)
        for category, value in sorted(mapping.items())
    )


def validation_failures(
    *, runnable: bool, categories: Iterable[str], mapping: Iterable[CategoryMapping]
) -> list[ValidationFailure]:
    """List the checks that a declared model fails, a file PACHA cannot run first (UC-28 E1.1).

    A file that PACHA cannot run has no categories to read, so it reports only that failure.

    Example: a compressed folder of photos fails with NotRunnableModel and no category; a
    detector with the categories «animal» and «person» and a mapping for «animal» fails with
    CategoryUnmapped for «person».

    Args:
        runnable: Whether the file opens as a model that PACHA can run.
        categories: The categories that the file or the public source declares.
        mapping: The lines that map a category to a value of the job.

    Returns:
        The failures; empty when the model passes.
    """
    if not runnable:
        return [
            ValidationFailure(
                reason=ValidationFailureReason.NOT_RUNNABLE_MODEL, model_category=None
            )
        ]
    return [
        ValidationFailure(reason=ValidationFailureReason.CATEGORY_UNMAPPED, model_category=category)
        for category in unmapped_categories(categories, mapping)
    ]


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


def declared_training(facts: DeclaredFacts) -> DeclaredTraining:
    """Give back the declaration that a model keeps: the inverse of declared_facts (UC-28 V3.1).

    Args:
        facts: What the model kept of the practitioner's declaration.

    Returns:
        The answer, and for «learned from the organisation's photos» the version and the stations
        she named.
    """
    if facts.learned_from_own_photos:
        return DeclaredTraining(
            training_answer=TrainingAnswer.LEARNED_FROM_ORGANISATION_PHOTOS,
            dataset_version=facts.declared_version,
            stations=facts.stations_may_have_seen,
        )
    answer = (
        TrainingAnswer.NOBODY_KNOWS
        if facts.learned_from_own_photos is None
        else TrainingAnswer.DID_NOT_LEARN
    )
    return DeclaredTraining(training_answer=answer, dataset_version=None, stations=frozenset())


def default_detection_threshold(name: str, version: str, model_size: str) -> float | None:
    """Give the detection threshold that a public detector carries from its registration.

    Example: MegaDetector v6 in its compact size, MDV6-mit-yolov9-c, gives 0.2, and its large
    size gives none, so the screen shows no threshold until an expert sets one (UC-28 main.2).

    Args:
        name: The model's name.
        version: Its version.
        model_size: Its size; each size is a model of its own (D-818).

    Returns:
        The default, or None when the detector has none.
    """
    key = (name.casefold(), version.casefold(), model_size.casefold())
    return DEFAULT_DETECTION_THRESHOLDS.get(key)


def megabytes(size: int) -> float:
    """Convert a size in bytes to the megabytes that a screen of Models shows.

    Example: the 610,000,000 bytes that a record of FileDeletedForGood keeps give 610.0.

    Args:
        size: The size in bytes, as CloudFileView and the record's space_freed give it.

    Returns:
        The size in megabytes, of BYTES_PER_MEGABYTE bytes each.
    """
    return size / BYTES_PER_MEGABYTE


# The screen lists the models by state in this order: the model in use first and the ones set aside
# last (UC-27 main.1, UC-28 V1.1). A state missing here makes the list raise ValueError, so a test
# names each state of ModelState once.
STATE_ORDER: Final = (
    ModelState.CURRENT,
    ModelState.ACCEPTED,
    ModelState.REGISTERED,
    ModelState.SUPERSEDED,
    ModelState.REJECTED,
)


def folded(text: str) -> str:
    """Fold a text for a comparison that ignores case and accents.

    Example: «Águila» and «aguila» fold to the same text, so a list puts them side by side.

    Args:
        text: A name, a version or a size.

    Returns:
        The text without its accents, in lower case.
    """
    bare = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return bare.casefold()


def public_order(row: ModelToImport) -> tuple[str, str, str, str, str, str, str, str]:
    """Give the key that sorts a row of the public models.

    A row comes by public source, then by name, version and size, each compared without case and
    accents, as the list of registered models compares them (D-818). The raw texts break a tie of
    folded texts, so every computer lists two such rows alike.

    Args:
        row: The row to place. A row without a public source comes before every named one.

    Returns:
        The key: the four folded texts, then the four raw ones.
    """
    source = row.public_source or ""
    return (
        folded(source),
        folded(row.model_name),
        folded(row.model_version),
        folded(row.model_size),
        source,
        row.model_name,
        row.model_version,
        row.model_size,
    )


def listing_order(row: RegisteredModelRow) -> tuple[int, str, str, str, str, str, str, str]:
    """Give the key that sorts a row of the model list.

    A row comes by state, then by name, version and size compared without case and accents (D-818);
    a model without a size comes before the sizes of its name and version. The raw texts and the
    identifier break a tie of folded texts, so every computer lists two such models alike.

    Args:
        row: The row to place.

    Returns:
        The key, which sorts Current first, then Accepted, Registered, Superseded and Rejected.
    """
    size = row.model_size or ""
    return (
        STATE_ORDER.index(row.state),
        folded(row.model_name),
        folded(row.model_version),
        folded(size),
        row.model_name,
        row.model_version,
        size,
        str(row.model),
    )
