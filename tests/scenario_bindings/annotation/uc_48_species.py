"""The steps of UC-48 in which a new individual or a corrected species moves the vote.

Flows V1, V2 and V3 answer with no individual of the catalogue. Flows E2 and E9 correct the species
of an animal whose individual people already named. ``uc_48_identifying`` holds the scene and the
steps that these flows share, and its table of steps takes those of this file too.
"""

import re
from uuid import UUID

import pytest

from pacha.shared_kernel.dtos import Answer, IndividualAnswer, IndividualSummary, ViewFlank
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    FieldKind,
    FieldState,
    Flank,
    IndividualAnswerKind,
    NoticeKind,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import FieldOfASequenceId, IndividualId, PersonId
from tests.acceptance.steps.scenario import Keyword, Step
from tests.scenario_bindings.annotation.uc_48_identifying import (
    CODED,
    FIRST_BEAR,
    NAMED,
    IdentifyingFlows,
    bind,
    shows_the_proposal,
    their_answers_stay,
)
from tests.support.catalogue_scene import describe
from tests.support.consensus import queue_as_disagreeing
from tests.support.identification import marked_in_turn
from tests.support.species_votes import SpeciesVotes


def _votes(flows: IdentifyingFlows) -> SpeciesVotes:
    """Give the experts beside the holder, whose answers land as records."""
    return SpeciesVotes(flows.scene.scene)


def _another_expert(flows: IdentifyingFlows, name: str) -> PersonId:
    """Let another expert take the batch, whose take has then landed."""
    if name not in flows.people:
        flows.people[name] = _votes(flows).expert(name)
        flows.scene.landed = len(flows.world.outbox.appended)
    return flows.people[name]


def _answer_with(
    flows: IdentifyingFlows, kind: IndividualAnswerKind, flanks: frozenset[ViewFlank]
) -> None:
    """Let the holder answer with no individual of the catalogue; her answer lands."""
    proposes = kind is IndividualAnswerKind.NEW_INDIVIDUAL
    views = frozenset(mark.medium for mark in flanks) if proposes else frozenset()
    answer = IndividualAnswer(kind=kind, individual=None, views=views, flanks=flanks)
    flows.world.service.record_individual_answer(flows.expert, flows.current_track(), answer)
    flows.scene.land()


def _field_row(flows: IdentifyingFlows, kind: FieldKind) -> tuple[object, ...]:
    """Read the state and the final value of one field of the animal."""
    return flows.world.rows(
        "SELECT f.state, v.field_value FROM field_of_a_sequence f"
        " JOIN observation_field o ON o.id = f.field"
        " LEFT JOIN field_of_a_sequence_final_values v ON v.field_of_a_sequence = f.id"
        " WHERE f.track = ? AND o.kind = ?",
        str(flows.scene.scene.track),
        kind.value,
    )[0]


def _named_by_the_track(flows: IdentifyingFlows) -> IndividualId:
    """Read the individual that the animal's track names, once its individual field is Final."""
    ((named,),) = flows.world.rows(
        "SELECT individual FROM track WHERE id = ?", str(flows.scene.scene.track)
    )
    return IndividualId(UUID(str(named)))


def _listed_bears(flows: IdentifyingFlows) -> list[IndividualSummary]:
    """List the bears of the catalogue as an expert sees them."""
    bear = flows.scene.scene.catalogue.species
    return flows.world.service.list_individuals(flows.expert, bear, set())


def _told(flows: IdentifyingFlows, name: str, kind: NoticeKind) -> bool:
    """Tell whether PACHA told a person once, with this kind, of the individual field."""
    assert flows.shell is not None
    told = flows.shell.notices_of(flows.people[name])
    fields = [each.field for each in told if each.kind is kind]
    return fields == [flows.scene.scene.review.field]


# --- Flows V1, V2 and V3


@bind(Keyword.GIVEN, r"«Oso andino 4» is the last code the catalogue gave")
def _last_code(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.code_of("Oso andino 4")
    flows.scene.land()
    # She takes the batch now, because a later take finds the field answered and leaves her none.
    _another_expert(flows, "Beatriz Lozano")


@bind(
    Keyword.GIVEN,
    r"an Andean bear filmed at EST09 walks through fog"
    r"|only the right flank of an Andean bear filmed at EST16 shows",
)
def _a_bear_hard_to_tell(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.make_bears()


@bind(
    Keyword.GIVEN,
    rf"{NAMED} answered {CODED} and (?P<other>[\w ]+?)(?:, an annotator,)? answered"
    r" (?:«(?P<second>[^»]+)»|not identifiable)(?:, each with a comment on a blurred mark)?",
)
def _annotators_doubt(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.cast(found["name"], found["code"], comment="a blurred mark")
    flows.cast(found["other"], found["second"], comment="a blurred mark")
    flows.seeded = flows.answer_rows()


@bind(Keyword.GIVEN, r"no bear known by its right flank matches")
def _no_match(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del flows, step, found  # The expert judges it; the next step holds her answer.


@bind(
    Keyword.WHEN,
    rf"{NAMED}, an expert, finds that no bear of the catalogue matches its chest marks",
)
def _finds_no_match(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])


@bind(
    Keyword.WHEN,
    r"[\w ]+ proposes a new individual and picks the two views that show its chest best"
    r"|[\w ]+, an expert, proposes a new individual known by the right flank only",
)
def _proposes_with_views(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del found
    views = flows.scene.scene.views
    right = frozenset(ViewFlank(medium=view, flank=Flank.RIGHT) for view in views)
    _answer_with(
        flows,
        IndividualAnswerKind.NEW_INDIVIDUAL,
        right if step.flow == "V3" else marked_in_turn(views),
    )


@bind(Keyword.WHEN, rf"{NAMED}, an expert, answers not identifiable")
def _answers_not_identifiable(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])
    _answer_with(flows, IndividualAnswerKind.NOT_IDENTIFIABLE, frozenset())


@bind(Keyword.THEN, r"PACHA shows the proposal saved with the two views")
def _shows_the_two_views(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    return bool(shows_the_proposal(flows, step, found))


@bind(Keyword.THEN, r"PACHA then shows the earlier answers with their comments")
def _shows_the_comments(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return [each.comment for each in flows.outcome().earlier_answers] == ["a blurred mark"] * 2


@bind(
    Keyword.THEN,
    r"the 3.48 points (?:of [\w ]+|for not identifiable) lead each annotator's 1.39 by 2.09, below"
    r" the 4.18 that the Andean bear needs, so the individual field stays Open",
)
def _lead_is_short(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    standing = flows.outcome().standing
    return (
        [round(each.points, 2) for each in standing.options] == [3.48, 1.39, 1.39]
        and round(standing.lead, 2) == 2.09
        and round(standing.lead_needed, 2) == 4.18
        and standing.state is FieldState.OPEN
    )


@bind(Keyword.THEN, r"the annotators' answers do not change")
def _annotators_answers_stay(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    return bool(their_answers_stay(flows, step, found))


@bind(
    Keyword.THEN,
    r"the bear does not enter the catalogue while the individual field is not Final on it",
)
def _stays_out(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    bear = flows.scene.scene.catalogue.species
    listed = flows.world.service.list_individuals(flows.expert, bear, set())
    proposed = flows.world.rows("SELECT id, code FROM individual WHERE state = 'Proposed'")
    return [code for _, code in proposed] == [None] and proposed[0][0] not in {
        str(each.individual) for each in listed
    }


@bind(
    Keyword.WHEN,
    r"the consensus rule makes the individual field Final on the new individual",
)
def _made_final(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    # A second expert finds no match either, and her proposal agrees with the first (UC-48 V1). It
    # arrives with an exchange of her own computer.
    second = flows.people["Beatriz Lozano"]
    assert flows.exchange is not None
    flows.exchange.computer("beatriz").synchronise()
    proposed, creation = _votes(flows).proposal(second)
    views = flows.scene.scene.views[:1]
    _votes(flows).land(creation, _votes(flows).individual_answer(second, proposed, views))


@bind(Keyword.THEN, rf"PACHA gives the bear the next code never used, {CODED}")
def _gives_the_code(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    bear = flows.world.service.get_individual_by_code(
        flows.expert, flows.scene.scene.catalogue.species, found["code"]
    )
    return bear.individual == _named_by_the_track(flows)


@bind(Keyword.THEN, r"the two views of [\w ]+ become its first reference photos")
def _views_become_photos(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    # The detail of an individual lists its sightings, so it reads what Media and the Field register
    # say of the sequence. The description that the helper arranges would reorder the views.
    orders, scene = flows.world.media.orders, flows.scene.scene
    order = orders[scene.sequence]
    describe(flows.world, scene.sequence, station="EST09")
    orders[scene.sequence] = order
    detail = flows.world.service.get_individual_detail(flows.expert, _named_by_the_track(flows))
    return {photo.medium for photo in detail.view.photos} == set(scene.views)


# --- Flows E2 and E9


@bind(
    Keyword.GIVEN,
    rf"{NAMED}, an expert, matched the Andean bear of a sequence at EST07 to {CODED} while its"
    r" species field was Final",
)
def _matched(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.holder_of(found["name"])
    flows.answer(flows.scene.scene.track, found["code"])


@bind(
    Keyword.GIVEN, r"a coordinator has put the puma on the list of species identified individually"
)
def _puma_listed(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.species["puma"] = _votes(flows).another_species()


@bind(Keyword.GIVEN, rf"the individual field of the bear filmed at EST13 is Final at {CODED}")
def _bear_is_final(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    bear = flows.scene.scene.catalogue.species
    flows.species["Andean bear"] = _votes(flows).list_species(bear, "Oso andino")
    flows.species["tapir"] = _votes(flows).another_species()
    flows.code_of(found["code"])
    for name in ("Ana", "Cleo"):
        _votes(flows).land(_votes(flows).species_answer(_another_expert(flows, name), bear))


@bind(
    Keyword.GIVEN,
    rf"{NAMED}, an expert, and (?P<other>[\w ]+), an annotator, gave it 4.86 points with nobody"
    r" against, above the 4.18 that the Andean bear needs",
)
def _gave_it(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    del step
    # Both take the batch while a field still waits, and correct the species later.
    _another_expert(flows, "Irene Vásquez")
    _another_expert(flows, "Valeria Paz")
    flows.holder_of(found["name"])
    flows.cast(found["other"], FIRST_BEAR)
    flows.answer(flows.scene.scene.track, FIRST_BEAR)
    assert _field_row(flows, FieldKind.INDIVIDUAL) == ("Final", str(flows.codes[FIRST_BEAR]))
    flows.catalogue = _listed_bears(flows)


@bind(
    Keyword.WHEN,
    rf"{NAMED}, an expert, corrects the species to (?P<species>\w+)(?: two days later)?"
    r" \(UC-18 V4\)",
)
@bind(
    Keyword.WHEN,
    rf"{NAMED}, a coordinator who also holds the expert role, answers (?P<species>[\w ]+)",
)
def _answers_the_species(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> None:
    author = _another_expert(flows, found["name"])
    answer = Answer(
        kind=AnswerKind.VALUE,
        value=str(flows.species[found["species"]]),
        rank=None,
        count=None,
        comment=None,
        tracks=(),
    )
    ((species_field,),) = flows.world.rows(
        "SELECT f.id FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
        " WHERE f.track = ? AND o.kind = ?",
        str(flows.scene.scene.track),
        FieldKind.SPECIES.value,
    )
    row = FieldOfASequenceId(UUID(str(species_field)))
    flows.world.service.record_answer(author, row, answer)
    flows.scene.land()
    if step.flow == "E2" and _field_row(flows, FieldKind.SPECIES)[0] == FieldState.OPEN.value:
        # The scene made the species Final with no vote, so the file knows no answer that the
        # correction disagrees with. Its wait for another expert is written here (UC-18 V4, D-996).
        queue_as_disagreeing(flows.world, [row])


@bind(Keyword.THEN, r"the species field returns to Open")
def _species_open(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return _field_row(flows, FieldKind.SPECIES) == ("Open", None)


@bind(Keyword.THEN, r"the species field becomes Final (?:again )?as (?P<species>puma|Andean bear)")
def _species_is(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    species = str(flows.species[found["species"]])
    return _field_row(flows, FieldKind.SPECIES) == ("Final", species)


@bind(
    Keyword.THEN,
    rf"PACHA tells {NAMED} that the answer on the individual no longer counts, since it names an"
    r" individual of another species, and that the answer stays in the history",
)
def _told_of_another_species(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    return _told(flows, found["name"], NoticeKind.INDIVIDUAL_OF_ANOTHER_SPECIES)


@bind(
    Keyword.THEN,
    rf"PACHA tells {NAMED} and (?P<other>[\w ]+) that their answers on the individual stop counting"
    r" while the species is Open and stay in the history",
)
def _told_of_the_open_species(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    names = (found["name"], found["other"])
    return all(_told(flows, name, NoticeKind.SPECIES_FIELD_OPEN) for name in names)


@bind(Keyword.THEN, r"PACHA asks for the animal's individual again for the puma")
def _asks_again(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    # Her stopped answer answers nothing now, so PACHA shows no outcome of it on the animal.
    with pytest.raises(UnknownIdentifierError):
        flows.outcome(flows.scene.scene.track)
    asked = flows.world.service.get_next_animal_to_identify(flows.expert)
    return asked is not None and asked.animal == flows.scene.scene.track


@bind(Keyword.THEN, r"PACHA does not ask again for the other fields that depend on the species")
def _asks_no_other_field(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    stopped = flows.world.rows("SELECT id FROM answer WHERE counted = 0")
    return len(stopped) == 1


@bind(Keyword.THEN, rf"the answer {CODED} stays in the history, unchanged")
def _stays_in_the_history(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    kept = flows.world.rows(
        "SELECT a.state FROM answer a JOIN observation o ON o.id = a.id WHERE a.classified_by = ?"
        " AND o.named_individual = ?",
        str(flows.expert),
        str(flows.codes[found["code"]]),
    )
    return kept == [("Current",)]


@bind(Keyword.THEN, r"the individual field is no longer Final")
def _individual_open(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return _field_row(flows, FieldKind.INDIVIDUAL)[0] != "Final"


@bind(Keyword.THEN, r"the answers of [\w ]+ and [\w ]+ count again, unchanged")
def _count_again(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    named = flows.world.rows(
        "SELECT a.counted, a.state FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE o.named_individual = ?",
        str(flows.codes[FIRST_BEAR]),
    )
    return named == [(1, "Current"), (1, "Current")]


@bind(Keyword.THEN, rf"the individual field is Final again at {CODED}")
def _final_again(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    outcome = flows.outcome(flows.scene.scene.track)
    return (
        outcome.standing.state is FieldState.FINAL
        and _named_by_the_track(flows) == flows.codes[found["code"]]
    )


@bind(Keyword.THEN, r"the catalogue does not change")
def _catalogue_stays(flows: IdentifyingFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return _listed_bears(flows) == flows.catalogue
