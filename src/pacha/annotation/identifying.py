"""The rules that shape what an expert sees of an animal's individual (UC-48).

The queries of the screen read rows from Annotation's file and from the views of other modules.
The functions here turn those rows into the data that the screen shows: an answer, the points of
each option under the consensus rule, and the catalogue's individuals in the order that an expert
compares them (D-450, D-235).
"""

import datetime as dt
import uuid
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.annotation.consensus.field_states import FieldReading
from pacha.annotation.consensus.rule import MILLIONTHS, Points
from pacha.annotation.individual_reads import KnownIndividual
from pacha.shared_kernel.dtos import (
    FieldNeed,
    FieldStanding,
    IndividualAnswer,
    OptionPoints,
    ViewFlank,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    FieldState,
    IndividualAnswerKind,
    IndividualState,
)
from pacha.shared_kernel.identifiers import (
    CharacteristicId,
    IndividualId,
    MediaId,
    ObservationFieldId,
)

_NEVER_SEEN: Final = dt.datetime.min.replace(tzinfo=dt.UTC)
"""The instant that an individual with no sighting takes, so every individual that someone saw
comes before it."""


@dataclass(frozen=True, slots=True)
class Sighted:
    """A confirmed individual with what its sightings say of the animal in front of the expert.

    Attributes:
        known: The individual as the catalogue keeps it.
        last_seen: When its latest sighting was filmed, or None when it has none.
        seen_at_station: Whether any sighting lies at the station of the animal.
    """

    known: KnownIndividual
    last_seen: dt.datetime | None
    seen_at_station: bool


def in_order_of_sighting(found: Iterable[Sighted]) -> list[Sighted]:
    """Put the individuals seen at the animal's station first, and the most recent first.

    Individuals last seen at one instant, or never seen, keep the order that the caller gave,
    which is the order of their codes (D-450).

    Example: individuals A seen at the station 20 days ago, B seen elsewhere 2 days ago and C seen
    at the station 5 days ago come as C, A, B.

    Args:
        found: The individuals, in the order of their codes.

    Returns:
        The same individuals in the order that the expert compares them.
    """
    # Two stable sorts: the latest first, then those of the station before the others.
    latest_first = sorted(found, key=lambda one: one.last_seen or _NEVER_SEEN, reverse=True)
    return sorted(latest_first, key=lambda one: not one.seen_at_station)


def carries_every(known: KnownIndividual, wanted: Collection[CharacteristicId]) -> bool:
    """Tell whether an individual carries every characteristic that the expert narrows by.

    Args:
        known: The individual.
        wanted: The identifiers of the characteristics she picked; none keeps every individual.

    Returns:
        True when each picked characteristic is one of the individual's.
    """
    held = {identifier for identifier, _ in known.characteristics}
    return all(each in held for each in wanted)


def to_points(points: Points) -> float:
    """Turn the whole millionths of the vote into the points that the screen shows.

    Args:
        points: Points of the vote in millionths, such as 1_386_294.

    Returns:
        The points, such as 1.386294.
    """
    return points / MILLIONTHS


def answer_of(
    individual: IndividualId | None,
    state: IndividualState | None,
    views: Iterable[MediaId],
    flanks: Iterable[ViewFlank],
) -> IndividualAnswer:
    """Give an answer as the screen shows it, from the individual it names and that one's state.

    The file keeps no kind of answer, so the kind comes from the parts: no individual means «not
    identifiable», an individual that is still Proposed means a proposal, which keeps the views
    that she picked, and any other individual is an individual of the catalogue (UC-48 main.3,
    V1.1, V2.1). An answer of any kind keeps the flanks, because she may mark a view that she does
    not pick (UC-48 main.2, D-1114).

    Args:
        individual: The individual that the answer names, or None.
        state: The state of that individual; None when the file holds no such individual.
        views: The views that she picked for a proposal.
        flanks: The flank that she marked on each view.

    Returns:
        The answer.
    """
    marked = frozenset(flanks)
    if individual is None:
        return IndividualAnswer(
            kind=IndividualAnswerKind.NOT_IDENTIFIABLE,
            individual=None,
            views=frozenset(),
            flanks=marked,
        )
    if state is IndividualState.PROPOSED:
        return IndividualAnswer(
            kind=IndividualAnswerKind.NEW_INDIVIDUAL,
            individual=individual,
            views=frozenset(views),
            flanks=marked,
        )
    return IndividualAnswer(
        kind=IndividualAnswerKind.CATALOGUE_INDIVIDUAL,
        individual=individual,
        views=frozenset(),
        flanks=marked,
    )


def option_answer(
    option: str,
    state_of: Callable[[IndividualId], IndividualState | None],
    views_for: Mapping[IndividualId, frozenset[MediaId]],
) -> IndividualAnswer:
    """Turn the text that the vote gives an option into the answer that it stands for.

    The consensus rule names the option of an individual's vote by the individual's identifier,
    and an expert's «not identifiable» by the kind of answer, unknown (D-748). An option joins the
    answers of several people, who may mark one view differently, so it carries no flank.

    Args:
        option: The option's text.
        state_of: Reads the state of an individual.
        views_for: The views that the answers for each proposed individual picked.

    Returns:
        The answer that the option stands for.

    Raises:
        ValueError: When the text names neither an individual nor an unknown answer, which an
            individual field never gives.
    """
    if option == AnswerKind.UNKNOWN.value:
        return answer_of(None, None, (), ())
    try:
        individual = IndividualId(uuid.UUID(option))
    except ValueError:
        message = f"the option {option!r} of an individual field names no individual"
        raise ValueError(message) from None
    return answer_of(individual, state_of(individual), views_for.get(individual, frozenset()), ())


def standing_of(
    reading: FieldReading,
    *,
    observation_field: ObservationFieldId,
    answer_for: Callable[[str], IndividualAnswer],
) -> FieldStanding:
    """Put the vote of an individual field into the standing that the screen shows (D-235).

    The standing gives the points of each option, the lead of the leading option over the next
    one, the lead that the rule asks, and what the field still needs while it is not Final.

    Args:
        reading: The judgement of the field, with the lead that the rule asks.
        observation_field: The observation field behind the row.
        answer_for: Turns an option's text into its answer.

    Returns:
        The state, the options with their points, the lead, the lead asked and the need.
    """
    judgement = reading.judgement
    need = None
    if judgement.state is not FieldState.FINAL:
        need = FieldNeed(
            field=observation_field,
            state=judgement.state,
            answers_still_needed=judgement.answers_still_needed,
        )
    return FieldStanding(
        state=judgement.state,
        options=tuple(
            OptionPoints(option=answer_for(vote.option), points=to_points(vote.points))
            for vote in judgement.options
        ),
        lead=to_points(judgement.lead),
        lead_needed=to_points(reading.target),
        still_needs=need,
    )
