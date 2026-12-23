"""The steps of UC-49's merges: flows V1, V5 and E4."""

import re
import uuid

from pacha.annotation.errors import (
    IndividualsCannotMerge,
)
from pacha.desktop_shell.audience import ReopenedField
from pacha.shared_kernel.dtos import (
    IndividualView,
    MergeRefusal,
    PhotoUpload,
)
from pacha.shared_kernel.enumerations import (
    FieldKind,
    FieldState,
    Flank,
    MergeRefusalReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    TrackId,
)
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.uc_49_steps import (
    CatalogueFlows,
    given_step,
    then_step,
    when_step,
)
from tests.support.catalogue_scene import (
    answered,
    describe,
    on_track,
    sighting,
)
from tests.support.scenario_worlds import ShellBeside

# --- V1: two individuals are one animal


@given_step(r"«Oso andino 2» is known by its left flank and has two sightings")
def _known_left(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.bear("Oso andino 2", photos=(PhotoUpload(file="left.jpg", flank=Flank.LEFT),))
    flows.sightings("Oso andino 2", "EST02", "EST04")


@given_step(r"«Oso andino 3» is known by its right flank and has one sighting")
def _known_right(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.bear(
        "Oso andino 3",
        description="a notch in the right ear",
        photos=(PhotoUpload(file="right.jpg", flank=Flank.RIGHT),),
    )
    flows.sightings("Oso andino 3", "EST16")


@given_step(r"Lorena Castillo and Samuel, annotators, answer «Oso andino 2» with 1\.39 points each")
def _annotators_vote(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    describe(flows.world, flows.scene.scene.sequence, station="EST13")
    for name in ("Lorena Castillo", "Samuel"):
        flows.scene.vote(flows.who(name), flows.bears["Oso andino 2"], role=Role.ANNOTATOR)


@given_step(r"Irene Vásquez, an expert, answers «Oso andino 3» on that sequence with 3\.48 points")
def _expert_vote(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.scene.vote(flows.expert, flows.bears["Oso andino 3"], role=Role.EXPERT)


@given_step(r"no code leads by 2\.94 points")
def _no_lead(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    state, lead = flows.field_state(flows.scene.scene.review.field)
    assert state is not FieldState.FINAL
    assert lead < 2.94  # The annotator target of the default rule.


@given_step(r"a clip at EST16 shows one bear turning, with both flanks in view")
def _turning(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del flows, step, found  # The expert judges the clip herself; the files state nothing of it.


@when_step(r"merges the two individuals, keeping the code «Oso andino 2»")
def _merge_two(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.seen["answers"] = flows.answers()
    flows.merge("Oso andino 2", "Oso andino 3", "Beatriz Lozano")


@then_step(r"PACHA records the merge")
def _merge_recorded(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    (entry,) = flows.service.list_merges(flows.expert, flows.bears["Oso andino 2"])
    return (entry.kept, entry.absorbed, entry.made_by) == (
        "Oso andino 2",
        "Oso andino 3",
        "Beatriz Lozano",
    )


@then_step(r"the answer of Irene Vásquez counts for «Oso andino 2»")
def _counts_for_kept(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    ((value,),) = flows.world.rows(
        "SELECT field_value FROM field_of_a_sequence_final_values WHERE field_of_a_sequence = ?",
        str(flows.scene.scene.review.field),
    )
    return value == str(flows.bears["Oso andino 2"])


@then_step(r"holds three agreeing people, an expert among them, with a lead of 6\.25 points")
def _lead(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return round(flows.field_state(flows.scene.scene.review.field)[1], 2) == 6.25


@then_step(r"the field becomes Final")
def _final(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return flows.field_state(flows.scene.scene.review.field)[0] is FieldState.FINAL


@then_step(r"PACHA shows «Oso andino 2» with both flanks and four sightings")
def _both_flanks_four(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    shown = flows.detail("Oso andino 2")
    return (
        {photo.flank for photo in shown.view.photos} == {Flank.LEFT, Flank.RIGHT}
        and len(shown.sightings) == 4
        and "EST13" in {each.station for each in shown.sightings}
    )


@then_step(r"a search for «Oso andino 3» leads to «Oso andino 2»")
def _search_leads(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    species = flows.scene.scene.catalogue.species
    view = flows.service.get_individual_by_code(flows.expert, species, "Oso andino 3")
    return view.code == "Oso andino 2"


@then_step(r"the three answers themselves are unchanged")
def _answers_unchanged(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return flows.answers() == flows.seen["answers"] and len(flows.seen["answers"]) == 3


# --- V5: an undone merge


@given_step(r"merged «Oso andino 1» and «Oso andino 2» last week, keeping «Oso andino 1»")
def _merged_last_week(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    mark = flows.mark("torn left ear", "Beatriz Lozano")
    flows.bear(
        "Oso andino 1",
        description="a pale band",
        photos=(PhotoUpload(file="left.jpg", flank=Flank.LEFT),),
    )
    flows.bear(
        "Oso andino 2",
        characteristics=frozenset({mark}),
        description="a notched ear",
        photos=(PhotoUpload(file="right.jpg", flank=Flank.RIGHT),),
    )
    flows.sightings("Oso andino 1", "EST02")
    flows.sightings("Oso andino 2", "EST04")
    describe(flows.world, flows.scene.scene.sequence, station="EST13")
    for name in ("Lorena Castillo", "Samuel"):
        flows.scene.vote(flows.who(name), flows.bears["Oso andino 2"], role=Role.ANNOTATOR)
    flows.scene.vote(flows.expert, flows.bears["Oso andino 1"], role=Role.EXPERT)
    flows.seen["before"] = {code: flows.detail(code) for code in ("Oso andino 1", "Oso andino 2")}
    flows.merge("Oso andino 1", "Oso andino 2", "Beatriz Lozano", description="one bear")
    assert flows.field_state(flows.scene.scene.review.field)[0] is FieldState.FINAL
    # A sighting that the second animal of the sequence gets after the merge.
    second = flows.world.rows(
        "SELECT f.id FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
        " WHERE f.track = ? AND o.kind = ?",
        str(flows.scene.scene.second_track),
        FieldKind.INDIVIDUAL.value,
    )
    row = FieldOfASequenceId(uuid.UUID(str(second[0][0])))
    flows.scene.scene.settle_species(flows.scene.scene.second_track)
    for name in ("Irene Vásquez", "Beatriz Lozano"):
        flows.scene.vote(flows.who(name), flows.bears["Oso andino 1"], role=Role.EXPERT, row=row)
    flows.seen["second"] = row


@given_step(r"new photos at EST13 show two different bears side by side")
def _side_by_side(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del flows, step, found  # The expert reads the photos; the files state nothing of them.


@when_step(r"an expert, undoes the merge")
def _undo(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.seen["answers"] = flows.answers()
    flows.seen["coordinator"] = flows.who("Valeria Montes")
    (entry,) = flows.service.list_merges(flows.expert, flows.bears["Oso andino 1"])
    flows.seen["merge_id"] = entry.merge
    flows.service.undo_merge(flows.expert, entry.merge)
    with ShellBeside.beside(flows.world, flows.folder / "shell") as shell:
        (undo,) = [r for r in flows.world.outbox.appended[-1] if r.type == "Merge"]
        authors = frozenset(flows.who(n) for n in ("Lorena Castillo", "Samuel", "Irene Vásquez"))
        reopened = ReopenedField(field=flows.scene.scene.review.field, authors=authors)
        shell.audience.reopened[undo.identifier] = (reopened,)
        shell.audience.coordinator_set = frozenset({flows.seen["coordinator"]})
        flows.scene.land()
        flows.seen["notices"] = {
            name: shell.notices_of(flows.who(name))
            for name in ("Lorena Castillo", "Samuel", "Irene Vásquez", "Valeria Montes")
        }


@then_step(r"both codes return with the sightings, photos, characteristics and descriptions")
def _both_return(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    before = flows.seen["before"]
    species = flows.scene.scene.catalogue.species
    # The second animal's sighting became Final on the code kept since the merge (D-1015).
    since = {"Oso andino 1": {flows.scene.scene.second_track}, "Oso andino 2": set()}
    same = []
    for code in ("Oso andino 1", "Oso andino 2"):
        now = flows.service.get_individual_by_code(flows.expert, species, code)
        old, shown = before[code], flows.detail(code)
        tracks = {each.track for each in shown.sightings}
        same.append(
            (now.code, now.characteristics, now.description, now.photos)
            == (code, old.view.characteristics, old.view.description, old.view.photos)
            and tracks == {each.track for each in old.sightings} | since[code]
        )
    listed = flows.service.list_merged_individuals(flows.expert, flows.seen["merge_id"])
    return all(same) and [each.view.code for each in listed] == ["Oso andino 1", "Oso andino 2"]


@then_step(r"PACHA records the undo, and the merge stays in the history")
def _undo_recorded(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    versions = flows.records("Merge")
    in_force = flows.service.list_merges(flows.expert, flows.bears["Oso andino 1"])
    return len(versions) == 2 and versions[1].body["undone_at"] is not None and not in_force


@then_step(r"every answer counts again for the code it names")
def _count_again(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    state, lead = flows.field_state(flows.scene.scene.review.field)
    return (
        flows.answers() == flows.seen["answers"] and state is not FieldState.FINAL and lead < 2.94
    )


@then_step(r"since the merge stays with «Oso andino 1»")
def _stays(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return flows.field_state(flows.seen["second"])[0] is FieldState.FINAL and (
        flows.scene.scene.second_track
        in {each.track for each in flows.detail("Oso andino 1").sightings}
    )


@then_step(r"PACHA judges again the individual fields that the merge judged again")
def _judged_again(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    ((named,),) = flows.world.rows(
        "SELECT individual FROM track WHERE id = ?", str(flows.scene.scene.track)
    )
    return named is None and flows.field_state(flows.scene.scene.review.field)[0] is (
        FieldState.OPEN
    )


@then_step(r"the authors and the coordinators of each field that leaves Final are told")
def _told(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return all(flows.seen["notices"].values())


# --- E4: two animals seen at once


@given_step(r"a clip at EST07 shows «Oso andino 1» and «Oso andino 2» together")
def _together(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.bear("Oso andino 1")
    flows.bear("Oso andino 2")
    _, sequence = sighting(flows.world, flows.bears["Oso andino 1"], station="EST07")
    second = TrackId(uuid.uuid4())
    on_track(flows.world, flows.bears["Oso andino 2"], second, sequence)
    flows.seen["clip"] = sequence


@when_step(r"asks to merge «Oso andino 1» and «Oso andino 2»")
def _asks(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.refused = None
    flows.seen["views"] = [flows.view(code) for code in ("Oso andino 1", "Oso andino 2")]
    flows.try_merge()


@then_step(r"PACHA refuses the merge$")
def _refuses(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return isinstance(flows.refused, IndividualsCannotMerge) and flows.refusal() is not None


@then_step(r"names that sequence and says that two animals seen at once cannot be one")
def _names_sequence(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    refusal = flows.refusal()
    return refusal == MergeRefusal(
        reason=MergeRefusalReason.TOGETHER_IN_ONE_SEQUENCE, sequence=flows.seen["clip"]
    )


@given_step(r"the clip's fields are not yet Final, and only answers that still count name")
def _only_answers(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    with flows.world.own.transaction() as connection:
        connection.execute("DELETE FROM track WHERE sequence = ?", (str(flows.seen["clip"]),))
    for code in ("Oso andino 1", "Oso andino 2"):
        answered(flows.world, flows.bears[code], sequence=flows.seen["clip"])


@then_step(r"PACHA refuses the merge in the same way")
def _refuses_same(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    return _refuses(flows, step, found) is True and _names_sequence(flows, step, found) is True


@then_step(r"neither individual changes")
def _neither(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    before: list[IndividualView] = flows.seen["views"]
    return before == [flows.view(c) for c in ("Oso andino 1", "Oso andino 2")]
