"""The guide of a first sequence: its five parts, each with the line and the key that point at it.

The guide is interface data that the model leaves out (UC-02 V18.1), so the lines and the keys
live here and no file holds them. The lines are screen texts, written in Spanish in sentence case,
and the keys are those of the annotation screen (D-1106).
"""

from typing import Final

from pacha.shared_kernel.dtos import GuidePart
from pacha.shared_kernel.enumerations import GuidePartName

GUIDE: Final = (
    GuidePart(
        part=GuidePartName.MEDIA,
        line="Aquí ves las fotos y el clip de la secuencia, uno por uno.",
        key="← →",
    ),
    GuidePart(
        part=GuidePartName.TRACKS,
        line="Cada animal tiene su caja y su número. Elige uno para responder por él.",
        key="Tab",
    ),
    GuidePart(
        part=GuidePartName.MODEL_PROPOSALS,
        line="Los modelos proponen una respuesta. Tú decides si la aceptas.",
        key="P",
    ),
    GuidePart(
        part=GuidePartName.TIMELINE,
        line="La línea de tiempo marca en qué momento hace cada cosa el animal.",
        key="L",
    ),
    GuidePart(
        part=GuidePartName.ANSWER,
        line="Aquí eliges la especie y respondes. Después sigues con la siguiente secuencia.",
        key="1 … 9",
    ),
)
"""The five parts in the order of the screen (UC-02 V18.1)."""


def guide_parts(*, blind: bool) -> list[GuidePart]:
    """Give the parts of the guide that apply to a batch.

    A blind batch hides the models' proposals from its annotators, so their guide skips that part
    (UC-02 V17.1).

    Args:
        blind: Whether the batch hides the proposals.

    Returns:
        The parts, in the order of the screen.
    """
    return [each for each in GUIDE if not (blind and each.part is GuidePartName.MODEL_PROPOSALS)]
