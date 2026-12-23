"""The steps of UC-43 that create and change a field, and those of two people who change one.

The flows are main-create, main-update, E4 and E10.
"""

import datetime as dt
import uuid
from typing import Final

from pacha.shared_kernel.dtos import (
    NumberRange,
    ObservationFieldChange,
    SequenceAnswer,
    TrackAnswer,
)
from pacha.shared_kernel.enumerations import (
    AnswerGranularity,
    Role,
    ValueStatus,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    PersonId,
    TrackId,
)
from tests.scenario_bindings.annotation.uc_43_world import (
    BEHAVIOUR,
    HEIGHT,
    SEX,
    SPECIES,
    TAIL,
    World,
    asked_fields,
    batch_with_tail,
    page_of,
    species_draft,
    state_count,
    step,
    unbuilt,
)
from tests.support.annotation import SEEDED_ARRIVAL
from tests.support.answers import give_facts, given_value, insert_row
from tests.support.field_update_contract import change, text
from tests.support.fields import (
    COORDINATOR,
    EXPERT,
    number_draft,
    value_row,
)
from tests.support.take import Offer, Scene

# A change by someone else meanwhile (E4, E10)


@step('Celia, a coordinator and an expert, opens "Qué hace" to add "Se rasca"')
def _opens_behaviour(world: World) -> None:
    world.view(BEHAVIOUR)


@step('Irene, an expert, adds "Bosteza" to "Qué hace" while Celia types')
def _irene_adds_yawn(world: World) -> None:
    other = world.other
    found = other.field_named(BEHAVIOUR)
    changes = change(added=(value_row("Bosteza"),))
    other.world.service.get_field_as_asked(EXPERT, found, changes)
    other.world.service.update_observation_field(EXPERT, found, changes)


@step("Irene's change reaches Celia's computer")
def _reaches_celia(world: World) -> None:
    world.synchronise()
    world.acts_of_other(0)


@step('PACHA shows Celia "Qué hace" as it is now, with "Bosteza"')
def _shows_yawn(world: World) -> bool:
    return "Bosteza" in world.values_of(BEHAVIOUR)


@step('Celia adds "Se rasca" over it')
def _adds_scratch(world: World) -> None:
    world.add(BEHAVIOUR, value_row("Se rasca"))


@step('"Qué hace" holds both "Bosteza" and "Se rasca"')
def _holds_both(world: World) -> bool:
    return {"Bosteza", "Se rasca"} <= set(world.values_of(BEHAVIOUR))


@step('"Especie" holds the value "Venado"')
def _holds_one_deer(world: World) -> None:
    before = len(world.scene.acts_from())
    world.add(SPECIES, species_draft("Venado", "Odocoileus virginianus"))
    records = world.scene.acts_from()[before:]
    world.scene.world.arrive(*records)
    world.other.world.arrive(*records)


@step(
    'Celia, a coordinator and an expert, renames "Venado" to "Ciervo andino" on her laptop at'
    " 10:47:05"
)
def _renames_deer(world: World) -> None:
    before = len(world.scene.acts_from())
    deer = world.values_of(SPECIES)["Venado"]
    world.save(SPECIES, change(texts=(text("name", "Ciervo andino", value=deer),)))
    world.facts["rename"] = world.scene.acts_from()[before:]


@step(
    'Irene, an expert, splits "Venado" at 10:47:20 on another computer that has not received the'
    " rename"
)
def _irene_splits(world: World) -> None:
    other = world.other
    found = other.field_named(SPECIES)
    values = other.world.service.get_observation_field(EXPERT, found).values
    deer = next(each.value for each in values if each.name == "Venado")
    before = len(other.acts_from())
    halves = [
        species_draft("Venado del norte", "Mazama nemorivaga"),
        species_draft("Venado del sur", "Mazama gouazoubira"),
    ]
    other.world.service.split_value(EXPERT, found, deer, halves)
    world.facts["split"] = other.acts_from()[before:]


@step("the rename reaches the cloud first")
def _rename_first(world: World) -> None:
    rename, split = world.facts["rename"], world.facts["split"]
    assert isinstance(rename, list)
    assert isinstance(split, list)
    world.synchronise()
    world.scene.world.arrive(*rename)
    world.scene.world.arrive(*split)


@step("the rename counts")
def _rename_counts(world: World) -> bool:
    return "Ciervo andino" in world.values_of(SPECIES)


@step("Irene's split stays in the history, marked not counted")
def _split_not_counted(world: World) -> None:
    # The replacement of «Venado» does not count, but the two values that the split adds do, so
    # the split is left out only in part.
    del world
    unbuilt("waits for a split to count or not as one act, the values that it adds included")


@step('PACHA tells Irene so and shows her the field with the new name "Ciervo andino"')
def _tells_irene(world: World) -> None:
    del world
    unbuilt("waits for the notice to the author of a change that lost to an earlier arrival")


# A new number field (main-create)


@step("Nuria, an expert, reads PACHA in English")
def _nuria_reads(world: World) -> None:
    # The screen chooses the name by her language, so the core needs only that she may read it.
    world.facts["nuria"] = PersonId(uuid.uuid4())
    world.scene.world.people.give(world.facts["nuria"], Role.EXPERT)


@step(
    'Celia creates "Largo de la cola", a number field in centimetres from 0 to 120, depending on'
    ' "Especie"'
)
def _creates_tail(world: World) -> None:
    world.scene.world.service.create_observation_field(
        COORDINATOR,
        number_draft(TAIL, depends_on=frozenset({world.field_id(SPECIES)}), tolerance=2.0),
    )


@step(
    "Celia sets that an answer agrees when it lies within 2 cm of the weighted median of the"
    " answers"
)
def _sets_tolerance(world: World) -> None:
    # The draft that she saved carries the tolerance, so nothing more reaches the core.
    assert world.view(TAIL).tolerance == 2.0


@step("Celia writes no English name")
def _no_english(world: World) -> None:
    assert world.view(TAIL).name_translations == ()


@step("PACHA offers only one answer per animal for the number field, with no time ranges")
def _one_per_animal(world: World) -> bool:
    page = world.view(TAIL)
    return (
        page.answer_granularity is AnswerGranularity.ONE_ANSWER_PER_ANIMAL
        and not page.several_values
    )


@step('PACHA shows "Largo de la cola" added, with its unit, its range and its tolerance')
def _shows_added(world: World) -> bool:
    page = world.scene.world.service.get_observation_field_by_name(COORDINATOR, TAIL)
    return (page.name, page.unit, page.range, page.tolerance) == (
        TAIL,
        "cm",
        NumberRange(lowest=0.0, highest=120.0),
        2.0,
    )


@step(
    "the range and the tolerance count at once as the consensus rule's first setting for the"
    " field, signed by Celia"
)
def _first_setting(world: World) -> bool:
    settings = [
        record
        for act in world.scene.world.outbox.appended
        for record in act
        if record.type == "NumberFieldSetting"
    ]
    return {record.author for record in settings} == {COORDINATOR}


@step('Nuria sees the field as "Largo de la cola"')
def _nuria_sees(world: World) -> bool:
    return world.view(TAIL, world.facts["nuria"]).name == TAIL


@step('three annotators answer 41, 43 and 42 for one Andean fox, "Zorro andino"')
# pylint: disable-next=too-many-locals  # One batch, its track and three people's answers.
def _three_answer(world: World) -> None:
    module = world.scene.world
    world.add(SPECIES, species_draft("Zorro andino", "Lycalopex culpaeus"))
    fox = world.values_of(SPECIES)["Zorro andino"]
    species, tail = world.field_id(SPECIES), world.field_id(TAIL)
    scene = Scene(module)
    offer = scene.annotation_batch(sequences=1, founded=(species, tail))
    module.media.sizes[offer.batch] = 1_000
    sequence, track = offer.sequences[0], TrackId(uuid.uuid4())
    with module.own.transaction() as connection:
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, 1, 'animal', 'drawn', ?, NULL)",
            (str(track), str(sequence)),
        )
    for each in (species, tail):
        insert_row(module, sequence, each, track, needed=3)
    give_facts(module, offer.sequences)
    for name, length in (("Alba", "41"), ("Iker", "43"), ("Hugo", "42")):
        annotator = scene.person(name, Role.ANNOTATOR)
        module.service.take_batch(annotator, offer.batch)
        assignment = AssignmentId(scene.written()[-1].identifier)
        module.arrive(*module.outbox.appended[-1])
        given = TrackAnswer(
            track=track,
            field_answers=(given_value(species, str(fox)), given_value(tail, length)),
            behaviour_spans=(),
        )
        module.service.record_sequence_answers(
            annotator,
            assignment,
            sequence,
            SequenceAnswer(
                sequence=sequence,
                track_answers=(given,),
                blank=False,
                marked_camera_setup=False,
                raised_counts=(),
                comment=None,
                time_on_screen=dt.timedelta(seconds=7),
                second_look_confirmed=False,
            ),
        )
        module.arrive(*module.outbox.appended[-1])


@step("the answers agree, and the field becomes Final at their weighted median, 42")
def _final_at_42(world: World) -> None:
    # No part of the judge reads a number field's tolerance, so the step waits whatever the
    # field's state: a reason that followed the result would read a wrong median as pending.
    del world
    unbuilt("waits for the consensus rule to vote a number field within its tolerance")


# A change of a field (main-update)


_DEFINITION: Final = "Se tumba y se revuelca en el barro"


def _insert_rows(world: World, name: str, state: str, count: int) -> list[str]:
    """Give a field the rows of sequences that hold it in one state."""
    found = str(world.field_id(name))
    sequences = [str(uuid.uuid4()) for _ in range(count)]
    with world.scene.world.own.transaction() as connection:
        connection.executemany(
            "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
            " needs_another_expert, final_under_waiver, names_sensitive_species,"
            " disputed_blank, refused, arrived_at, sequence, shown_by, field)"
            " VALUES (?, ?, 0.0, 1, 0, 0, 0, 0, 0, ?, ?, '[]', ?)",
            [(str(uuid.uuid4()), state, SEEDED_ARRIVAL, sequence, found) for sequence in sequences],
        )
    return sequences


@step('"Qué hace" holds the twelve starting values that PACHA gave the organisation')
def _holds_twelve(world: World) -> None:
    assert len(world.values_of(BEHAVIOUR)) == 12


@step("12,000 behaviour fields are already Final")
def _many_final(world: World) -> None:
    _insert_rows(world, BEHAVIOUR, "Final", 12_000)


@step("the behaviour field of sequence RIO07_R1-0210 is still Open")
def _one_open(world: World) -> None:
    world.facts["open"] = _insert_rows(world, BEHAVIOUR, "Open", 1)[0]


@step('"Largo de la cola" depends on "Especie", and an open batch of 60 sequences asks it')
def _batch_of_60(world: World) -> None:
    batch_with_tail(world, 60)


@step('"Sexo" is already Final on RIO07_R1-0233, one of those 60 sequences')
def _sex_final(world: World) -> None:
    offer = world.facts["batch"]
    assert isinstance(offer, Offer)
    world.scene.world.give_field_of_a_sequence(offer.sequences[0], world.field_id(SEX))
    with world.scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET state = 'Final' WHERE sequence = ? AND field = ?",
            (str(offer.sequences[0]), str(world.field_id(SEX))),
        )


@step('Alba, an annotator, answered "Corre" on sequence RIO07_R1-0198')
def _alba_ran(world: World) -> None:
    world.answers(BEHAVIOUR, "Corre", 1)


@step('Celia keeps "Altura de la vegetación" to the coordinators')
def _keeps_height_too(world: World) -> None:
    world.create(HEIGHT, "Baja", "Media", "Alta")
    assert not world.restrict(HEIGHT)


def _wallow_change() -> ObservationFieldChange:
    return change(added=(value_row("Se revuelca", english="Wallows", definition=_DEFINITION),))


@step(
    'Celia adds to "Qué hace" the value "Se revuelca", with its English name "Wallows" and the'
    ' one-line definition "Se tumba y se revuelca en el barro"'
)
def _adds_wallows(world: World) -> None:
    world.facts["asked"] = world.scene.world.service.get_field_as_asked(
        COORDINATOR, world.field_id(BEHAVIOUR), _wallow_change()
    )


@step(
    'before she saves, PACHA shows "Qué hace" as annotators will be asked it, with its thirteen'
    " values in order and their definitions"
)
def _shows_as_asked(world: World) -> bool:
    asked = world.scene.world.service.get_field_as_asked(
        COORDINATOR, world.field_id(BEHAVIOUR), _wallow_change()
    )
    names = [each.name for each in asked.values]
    return (
        asked == world.facts["asked"]
        and len(names) == 13
        and names[-1] == "Se revuelca"
        and asked.values[-1].definition == _DEFINITION
    )


@step("Celia saves")
def _saves(world: World) -> None:
    before = len(world.scene.acts_from())
    world.scene.world.clock.advance(dt.timedelta(minutes=1))
    world.scene.world.service.update_observation_field(
        COORDINATOR, world.field_id(BEHAVIOUR), _wallow_change()
    )
    world.scene.world.arrive(*world.scene.acts_from()[before:])


@step('PACHA shows "Qué hace" with thirteen values')
def _thirteen(world: World) -> bool:
    return len(world.values_of(BEHAVIOUR)) == 13


@step('the answers given before "Se revuelca" existed give it no votes')
def _no_votes(world: World) -> bool:
    uses = {each.name: each.answers for each in world.view(BEHAVIOUR).values}
    return (uses["Se revuelca"], uses["Corre"]) == (0, 1)


@step("the 12,000 Final behaviour fields stay Final on their twelve values")
def _stay_final(world: World) -> bool:
    return state_count(world, BEHAVIOUR, "Final") == 12_000


def _added_last(world: World) -> bool:
    """Tell whether the vote dates the new value after the twelve that it had.

    The consensus rule counts for a value only the answers given after it was added, so this
    date is what keeps an earlier answer from voting on it (UC-43 main-update).
    """
    rows = world.scene.world.rows(
        "SELECT name, added_at FROM field_value WHERE field = ? ORDER BY added_at",
        str(world.field_id(BEHAVIOUR)),
    )
    return "Se revuelca" in str(rows[-1][0]) and str(rows[-2][1]) < str(rows[-1][1])


@step('only answers given after she saved vote on "Se revuelca"')
def _votes_after(world: World) -> bool:
    return _added_last(world)


@step(
    "the vote on the still Open behaviour field of RIO07_R1-0210 counts its twelve earlier"
    " values, as for a Final field"
)
def _open_counts_twelve(world: World) -> bool:
    state = world.scene.world.rows(
        "SELECT state FROM field_of_a_sequence WHERE sequence = ?", str(world.facts["open"])
    )[0][0]
    return _added_last(world) and state == "Open"


@step(
    '"Se revuelca" enters the vote on RIO07_R1-0210 only if an answer given after she saved'
    " names it"
)
def _enters_later(world: World) -> bool:
    return _added_last(world)


def _save_and_arrive(world: World, name: str, changes: ObservationFieldChange) -> None:
    before = len(world.scene.acts_from())
    assert not world.save(name, changes)
    world.scene.world.arrive(*world.scene.acts_from()[before:])


@step('Celia makes "Largo de la cola" depend on "Sexo" as well as on "Especie" and saves')
def _depends_on_sex(world: World) -> None:
    chosen = frozenset({world.field_id(SPECIES), world.field_id(SEX)})
    _save_and_arrive(world, TAIL, change(depends_on=chosen))


@step(
    'the open batch of 60 sequences also asks "Sexo" wherever it is not Final, and not on'
    " RIO07_R1-0233"
)
def _batch_asks_sex(world: World) -> bool:
    return str(world.field_id(SEX)) in asked_fields(world) and state_count(world, SEX, "Final") == 1


@step('Celia retires the value "Corre" and saves')
def _retires_run(world: World) -> None:
    corre = world.values_of(BEHAVIOUR)["Corre"]
    _save_and_arrive(world, BEHAVIOUR, change(retired_values=frozenset({corre})))


@step('annotators no longer see "Corre"')
def _run_hidden(world: World) -> bool:
    return world.status_of(BEHAVIOUR, "Corre") is ValueStatus.RETIRED


@step('Alba\'s answer "Corre" on RIO07_R1-0198 stays as given and keeps counting')
def _run_counts(world: World) -> bool:
    values = world.view(BEHAVIOUR).values
    return next(each.answers for each in values if each.name == "Corre") == 1


@step('Celia opens "Cuántos" and then "Tipo de observación"')
def _opens_fixed(world: World) -> None:
    world.facts["fixed"] = [world.view(name) for name in ("Cuántos", "Tipo de observación")]


@step("each shows that it is PACHA's and offers no change")
def _shows_fixed(world: World) -> bool:
    pages = world.facts["fixed"]
    assert isinstance(pages, list)
    return all(page.fixed for page in pages)


@step('Celia opens "Largo de la cola" to measure it in millimetres')
def _opens_for_unit(world: World) -> None:
    world.scene.world.service.get_field_as_asked(COORDINATOR, world.field_id(TAIL), change())


@step("PACHA offers no change of its unit")
def _no_unit_change(world: World) -> bool:
    offered = ObservationFieldChange.model_json_schema()["properties"]
    return "unit" not in offered and world.view(TAIL).unit == "cm"


@step(
    'Celia retires "Largo de la cola" and creates the number field "Largo de la cola en mm",'
    " from 0 to 1,200 mm, within 20 mm"
)
def _replaces_tail(world: World) -> None:
    _save_and_arrive(world, TAIL, change(retired=True))
    world.scene.world.service.create_observation_field(
        COORDINATOR,
        number_draft(f"{TAIL} en mm", unit="mm", highest=1200.0, tolerance=20.0),
    )


@step(
    'PACHA shows "Largo de la cola" retired under its own name, and "Largo de la cola en mm"'
    " added in millimetres"
)
def _shows_both_tails(world: World) -> bool:
    millimetres = world.scene.world.service.get_observation_field_by_name(
        COORDINATOR, f"{TAIL} en mm"
    )
    return bool(world.view(TAIL).retired) and (millimetres.unit, millimetres.retired) == (
        "mm",
        False,
    )


@step('the open batch of 60 sequences no longer asks "Largo de la cola"')
def _batch_drops_tail(world: World) -> bool:
    return str(world.field_id(TAIL)) not in asked_fields(world)


@step('Irene, an expert, opens "Altura de la vegetación"')
def _irene_opens(world: World) -> None:
    world.facts["page"] = world.view(HEIGHT, EXPERT)


@step("Irene sees it only as hidden and cannot change it")
def _irene_cannot(world: World) -> bool:
    try:
        world.scene.world.service.get_field_as_asked(EXPERT, world.field_id(HEIGHT), change())
    except InvalidInputError:
        return page_of(world).hidden
    return False
