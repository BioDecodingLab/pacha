"""The rule of the media that one act names: one set of media, one card or one deployment.

A coordinator sends a file, a card or a deployment's media to the recycle bin in one act (UC-10
V7.1). A selection that named two of them would leave the operation to guess, so its constructor
refuses it (D-1114).
"""

import uuid
from typing import Final

import pytest
from pydantic import ValidationError

from pacha.shared_kernel.dtos import MediaSelection
from pacha.shared_kernel.identifiers import CardId, DeploymentId, MediaId

MEDIA: Final = frozenset({MediaId(uuid.UUID(int=1))})
CARD: Final = CardId(uuid.UUID(int=2))
DEPLOYMENT: Final = DeploymentId(uuid.UUID(int=3))


@pytest.mark.parametrize(
    ("media", "card", "deployment"),
    [
        (MEDIA, None, None),
        # A set without media is still the one part that she named; the operation refuses it.
        (frozenset(), None, None),
        (None, CARD, None),
        (None, None, DEPLOYMENT),
    ],
    ids=["media", "an empty set", "card", "deployment"],
)
def test_a_selection_names_exactly_one_part(
    media: frozenset[MediaId] | None, card: CardId | None, deployment: DeploymentId | None
) -> None:
    selection = MediaSelection(media=media, card=card, deployment=deployment)

    assert (selection.media, selection.card, selection.deployment) == (media, card, deployment)


@pytest.mark.parametrize(
    ("media", "card", "deployment"),
    [
        (None, None, None),
        (MEDIA, CARD, None),
        (MEDIA, None, DEPLOYMENT),
        (None, CARD, DEPLOYMENT),
        (MEDIA, CARD, DEPLOYMENT),
    ],
    ids=["none", "media and card", "media and deployment", "card and deployment", "all three"],
)
def test_a_selection_of_no_part_or_of_several_is_refused(
    media: frozenset[MediaId] | None, card: CardId | None, deployment: DeploymentId | None
) -> None:
    with pytest.raises(ValidationError, match="and only one"):
        MediaSelection(media=media, card=card, deployment=deployment)
