"""The steps of UC-43 that restrict a field and that delete a field or a value.

The flows are V5, V7, main-delete and E3.
"""

import datetime as dt

from pacha.annotation.errors import (
    FieldOrValueInUse,
)
from pacha.shared_kernel.dtos import (
    AnswersToMove,
    RemovalSummary,
)
from pacha.shared_kernel.enumerations import (
    FieldReaders,
    Role,
    ValueStatus,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.field_reading import may_answer
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ObservationFieldId,
)
from tests.scenario_bindings.annotation.uc_43_world import (
    BEHAVIOUR,
    BURROW,
    HEIGHT,
    SPECIES,
    TAIL,
    World,
    asked_fields,
    batch_with_tail,
    finish_species,
    memberships,
    open_batch,
    step,
    unbuilt,
)
from tests.support.field_delete_contract import AnnotatedBatch, annotate
from tests.support.fields import (
    COORDINATOR,
    EXPERT,
    value_row,
)

# Who reads a field (V5, V7)


@step(
    'Celia, a coordinator, created "Altura de la vegetación" with the values "Baja", "Media" and'
    ' "Alta"'
)
def _created_height(world: World) -> None:
    world.create(HEIGHT, "Baja", "Media", "Alta")


@step(
    'an open annotation batch of 100 sequences asks the species and "Altura de la vegetación",'
    " which nobody has answered yet"
)
def _batch_of_100(world: World) -> None:
    open_batch(world, 100, SPECIES, HEIGHT)


@step("the species of 30 of those sequences is already Final")
def _species_of_30(world: World) -> None:
    finish_species(world, 30)


@step(
    'Celia marks "Altura de la vegetación" as restricted, keeps it to the coordinators and leaves'
    " the default of one agreeing answer to make it Final"
)
def _restricts_height(world: World) -> None:
    before = len(world.scene.acts_from())
    assert not world.restrict(HEIGHT, agreeing=1)
    marks = world.scene.acts_from()[before:]
    world.scene.world.arrive(*marks)
    world.facts["marks"] = marks


@step(
    "PACHA shows the field hidden to everyone else, so Alba, an annotator, and Irene, an expert,"
    " no longer see it"
)
def _hidden_to_others(world: World) -> bool:
    page = world.view(HEIGHT, EXPERT)
    return page.hidden and not may_answer(world.readers_of(HEIGHT), frozenset({Role.ANNOTATOR}))


@step(
    "every answer the field receives from now on goes to the coordinators' folder, not to the"
    " folder shared with experts and specialists"
)
def _to_coordinators(world: World) -> bool:
    # Synchronisation and membership chooses a record's folder by the field's readers (D-955).
    return world.readers_of(HEIGHT) is FieldReaders.COORDINATORS_ONLY


@step("the field's name and its three values stay in the configuration in the shared folder")
def _names_stay(world: World) -> bool:
    return list(world.values_of(HEIGHT)) == ["Baja", "Media", "Alta"]


@step("PACHA records the mark with Celia's signature")
def _records_mark(world: World) -> bool:
    marks = world.facts["marks"]
    assert isinstance(marks, list)
    return bool(marks) and {record.author for record in marks} == {COORDINATOR}


@step("the open batch now asks the species only, and PACHA judges each of its sequences again")
def _asks_species_only(world: World) -> bool:
    return asked_fields(world) == [str(world.field_id(SPECIES))]


@step(
    "the 30 sequences whose species is already Final are complete and leave the batch, and the"
    " other 70 stay"
)
def _thirty_leave(world: World) -> bool:
    return memberships(world) == (30, 70)


@step('PACHA offers no restricted mark for "Cuántos" or "Tipo de observación"')
def _no_mark_for_fixed(world: World) -> bool:
    refused = 0
    for name in ("Cuántos", "Tipo de observación"):
        try:
            world.restrict(name)
        except InvalidInputError:
            refused += 1
    return refused == 2


@step('Celia, a coordinator, restricted "Madriguera" with experts and specialists admitted')
def _restricted_burrow(world: World) -> None:
    world.create(BURROW, "Cerca del río", "Lejos del río")
    assert not world.restrict(BURROW, readers=FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS)


@step(
    'the 120 answers to "Madriguera" sit in the folder shared with coordinators, experts and'
    " specialists"
)
def _answered_120(world: World) -> None:
    world.answers(BURROW, "Cerca del río", 120)


@step('Celia keeps "Madriguera" to the coordinators')
def _keeps_burrow(world: World) -> None:
    world.facts["move"] = world.scene.world.service.get_answers_to_move(
        COORDINATOR, world.field_id(BURROW), FieldReaders.COORDINATORS_ONLY
    )


@step("PACHA shows that the 120 answers would move to the coordinators' folder")
def _would_move(world: World) -> bool:
    return bool(
        world.facts["move"] == AnswersToMove(answers=120, to=FieldReaders.COORDINATORS_ONLY)
    )


@step("PACHA moves the 120 answers and records the change with Celia's signature")
def _moves(world: World) -> bool:
    # Synchronisation copies each answer into the folder of the new readers (D-955). This world
    # runs Annotation alone, so the step reads the signed change that starts the copies, and
    # tests/integration/synchronisation/test_answer_moves.py checks the copies.
    return world.readers_of(BURROW) is FieldReaders.COORDINATORS_ONLY and world.signed_by_celia()


@step('Irene, an expert, and Sara, a specialist, no longer see "Madriguera"')
def _irene_and_sara(world: World) -> bool:
    readers = world.readers_of(BURROW)
    return world.view(BURROW, EXPERT).hidden and not may_answer(
        readers, frozenset({Role.SPECIALIST})
    )


@step('the computers of Irene and Sara delete their copy of "Madriguera" at their next update')
def _copies_deleted(world: World) -> None:
    del world
    unbuilt("waits for the removal of a restricted field's copies on the computers that lose it")


# The flows that delete: main-delete and E3


@step(
    'Celia, a coordinator and an expert, added the value "Excava" to "Qué hace" by mistake an'
    " hour ago"
)
def _added_digs(world: World) -> None:
    world.add(BEHAVIOUR, value_row("Excava"))


@step('no answer uses "Excava"')
def _unused(world: World) -> None:
    page = world.view(BEHAVIOUR)
    assert next(each.answers for each in page.values if each.name == "Excava") == 0


@step('an open batch of 40 sequences asks "Largo de la cola", which nobody has answered yet')
def _batch_of_40(world: World) -> None:
    batch_with_tail(world, 40)


@step("that batch also asks the species, which is already Final on its sequence RIO07_R1-0240")
def _one_species_final(world: World) -> None:
    finish_species(world, 1)


@step('Celia deletes the value "Excava"')
def _deletes_digs(world: World) -> None:
    digs = world.values_of(BEHAVIOUR)["Excava"]
    world.facts["removed"] = digs
    world.scene.world.service.delete_field_value(COORDINATOR, world.field_id(BEHAVIOUR), digs)


@step('PACHA shows "Excava" removed')
def _digs_removed(world: World) -> bool:
    removed = world.scene.world.service.get_removal_summary(
        COORDINATOR,
        world.field_id(BEHAVIOUR),
        FieldValueId(world.facts["removed"]),
    )
    return removed.removed_value == "Excava" and "Excava" not in world.values_of(BEHAVIOUR)


@step('Celia deletes the field "Largo de la cola"')
def _deletes_tail(world: World) -> None:
    tail = world.field_id(TAIL)
    world.facts["removed"] = tail
    before = len(world.scene.acts_from())
    world.scene.world.service.delete_observation_field(COORDINATOR, tail)
    # The batches drop the field when the deletion arrives, as every computer applies it.
    world.scene.world.arrive(*world.scene.acts_from()[before:])


def _tail_removal(world: World) -> RemovalSummary:
    return world.scene.world.service.get_removal_summary(
        COORDINATOR,
        ObservationFieldId(world.facts["removed"]),
        None,
    )


@step('PACHA removes "Largo de la cola" from the open batch')
def _leaves_batch(world: World) -> bool:
    removed = _tail_removal(world)
    return (
        removed.removed_field == TAIL
        and len(removed.open_batches_left) == 1
        and str(world.facts["removed"]) not in asked_fields(world)
    )


@step("PACHA judges the 40 sequences of that batch again by the fields it still asks")
def _judges_40(world: World) -> bool:
    return _tail_removal(world).sequences_judged_again == 40


@step("RIO07_R1-0240, whose species is Final, is complete and leaves the batch")
def _one_leaves(world: World) -> bool:
    return memberships(world) == (1, 39)


@step('3 answers use the value "Descansa" of "Qué hace"')
def _three_rest(world: World) -> None:
    world.answers(BEHAVIOUR, "Descansa", 3)


@step('Celia, a coordinator and an expert, tries to delete "Descansa"')
def _tries_to_delete(world: World) -> None:
    rest = world.values_of(BEHAVIOUR)["Descansa"]
    try:
        world.scene.world.service.delete_field_value(COORDINATOR, world.field_id(BEHAVIOUR), rest)
    except FieldOrValueInUse as error:
        world.errors = [error]


@step("PACHA says that what is in use is retired instead, and deletes nothing")
def _says_retire(world: World) -> bool:
    return bool(world.errors) and "Descansa" in world.values_of(BEHAVIOUR)


@step('Celia retires "Descansa" with Update')
def _retires_rest(world: World) -> None:
    world.retire(BEHAVIOUR, "Descansa")


@step("its 3 answers stay readable")
def _three_stay(world: World) -> bool:
    page = world.view(BEHAVIOUR)
    rest = next(each for each in page.values if each.name == "Descansa")
    return (rest.status, rest.answers) == (ValueStatus.RETIRED, 3)


@step('on another day Celia deletes "Excava", which her computer shows unused')
def _deletes_later(world: World) -> None:
    module = world.scene.world
    found = world.field_id(BEHAVIOUR)
    world.facts["batch_of_digs"] = annotate(world.scene, found)
    world.add(BEHAVIOUR, value_row("Excava"))
    digs = world.values_of(BEHAVIOUR)["Excava"]
    world.facts["digs"] = digs
    world.facts["answered_at"] = module.clock.now()
    module.clock.advance(dt.timedelta(minutes=1))
    before = len(world.scene.acts_from())
    module.service.delete_field_value(COORDINATOR, found, digs)
    world.facts["deletion"] = world.scene.acts_from()[before:]


@step(
    'an answer of Alba, an annotator, naming "Excava" reached the cloud a minute before Celia\'s'
    " deletion"
)
def _answer_first(world: World) -> None:
    batch = world.facts["batch_of_digs"]
    assert isinstance(batch, AnnotatedBatch)
    at = world.facts["answered_at"]
    assert isinstance(at, dt.datetime)
    deletion = world.facts["deletion"]
    assert isinstance(deletion, list)
    world.synchronise()
    world.scene.world.arrive(batch.answer(world.scene, FieldValueId(world.facts["digs"]), at=at))
    world.scene.world.arrive(*deletion)


@step("the deletion does not count and stays in the history, marked not counted")
def _deletion_not_counted(world: World) -> bool:
    return "Excava" in world.values_of(BEHAVIOUR)


@step('Celia retires "Excava" instead')
def _retires_digs(world: World) -> None:
    world.retire(BEHAVIOUR, "Excava")
