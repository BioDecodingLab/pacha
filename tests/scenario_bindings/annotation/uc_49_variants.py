"""The steps of UC-49's flows V2 to V4: withdrawal, unopenable files and marks."""

import dataclasses
import re

from pacha.annotation.catalogue_rules import openable
from pacha.annotation.domain import wording_from_json
from pacha.annotation.errors import (
    CharacteristicAlreadyListed,
)
from pacha.shared_kernel.dtos import (
    PhotoUpload,
)
from pacha.shared_kernel.enumerations import (
    FileState,
    Flank,
    Role,
)
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.uc_49_steps import (
    CODE,
    ERASURE_REASON,
    SIX,
    CatalogueFlows,
    given_step,
    then_step,
    when_step,
)
from tests.support.catalogue_scene import (
    sighting,
)

# --- V2: withdrawal


@given_step(r"Irene Vásquez, an expert, starts adding a bear")
def _starts(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.bear("Oso andino 1")
    flows.seen["individuals"] = len(flows.records("Individual"))


@given_step(r"adds a torn left ear to the Andean bear's list")
def _torn_ear(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.mark("torn left ear", "Irene Vásquez")


@when_step(r"sees in the catalogue that the bear is «Oso andino 1» and withdraws")
def _withdraws(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    assert flows.listed() == ["Oso andino 1"]


@then_step(r"PACHA records no new individual and uses no code")
def _nothing_new(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return flows.listed() == ["Oso andino 1"] and (
        len(flows.records("Individual")) == flows.seen["individuals"]
    )


@then_step(r"the torn left ear stays on the Andean bear's list, signed by Irene Vásquez")
def _ear_stays(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    (record,) = flows.records("Characteristic")
    return "torn left ear" in flows.wordings().values() and record.author == flows.expert


# --- V3: «Papelera», «retener» and erased


@given_step(rf"{CODE} has two versions, since Beatriz Lozano corrected its description once")
def _two_versions(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step
    code = found["code"]
    flows.marked_bear(code)
    flows.change(code, "Beatriz Lozano", description="a pale band across its chest")


@given_step(r"its right-flank reference photo also showed the face of a park ranger")
def _ranger(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del flows, step, found  # Media records the ranger's request; the next step erases the file.


@given_step(r"a coordinator sent the photo to «Papelera» with that reason, and it was emptied")
def _erased(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.seen["before"] = flows.detail("Oso andino 1")
    medium = flows.photo("Oso andino 1", Flank.RIGHT).medium
    flows.world.media.states[medium] = FileState.ERASED
    flows.world.media.reasons[medium] = ERASURE_REASON


@then_step(r"its left-flank photo and its four sightings")
def _shows_rest(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    shown = flows.shown()
    left = [each for each in shown.view.photos if each.flank is Flank.LEFT]
    return len(shown.sightings) == 4 and left[0].file_state is FileState.AVAILABLE


@then_step(r"in place of the right-flank photo, PACHA shows the record marked «borrado»")
def _marked_erased(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    (right,) = [p for p in flows.shown().view.photos if p.flank is Flank.RIGHT]
    versions = flows.world.rows(
        "SELECT number FROM catalogue_version WHERE entity = ?", str(flows.bears["Oso andino 1"])
    )
    return (
        right.file_state is FileState.ERASED
        and right.erase_reason == ERASURE_REASON
        and len(versions) == 2  # The two versions share the photo's medium.
    )


@then_step(r"says that the right flank has no reference photo left that Irene Vásquez can open")
def _no_right(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return flows.shown().flanks_without_photo == {Flank.RIGHT}


@then_step(r"the photo cannot be opened from any version")
def _unopenable(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    state = flows.photo("Oso andino 1", Flank.RIGHT).file_state
    return not openable(state, coordinator=False) and not openable(state, coordinator=True)


@then_step(r"every version's other content are unchanged")
def _rest_unchanged(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    before, now = flows.seen["before"], flows.detail("Oso andino 1")
    left = [each for each in before.view.photos if each.flank is Flank.LEFT]
    return (
        (now.view.code, now.view.description, now.view.version, now.view.characteristics)
        == (before.view.code, before.view.description, 2, before.view.characteristics)
        and now.sightings == before.sightings
        and flows.photo("Oso andino 1", Flank.LEFT) == left[0]
    )


@given_step(r"sends the left-flank photo of «Oso andino 3» to «Papelera» as a blurred copy")
def _binned(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.bear("Oso andino 3", photos=(PhotoUpload(file="left.jpg", flank=Flank.LEFT),))
    medium = flows.photo("Oso andino 3", Flank.LEFT).medium
    flows.world.media.states[medium] = FileState.IN_THE_RECYCLE_BIN
    flows.seen["binned"] = medium


@then_step(r"shows in its place that the photo is in «Papelera»")
def _shows_binned(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    shown = flows.shown()
    (left,) = shown.view.photos
    return (
        left.file_state is FileState.IN_THE_RECYCLE_BIN
        and left.erase_reason is None
        and Flank.LEFT in shown.flanks_without_photo
    )


@when_step(r"Valeria Montes restores the photo")
def _restores(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found  # Restoring is Media's act, after which its view reads the file available.
    del flows.world.media.states[flows.seen["binned"]]


@then_step(r"PACHA shows the photo again")
def _shows_again(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    shown = flows.detail("Oso andino 3")
    (left,) = shown.view.photos
    return left.file_state is FileState.AVAILABLE and Flank.LEFT not in shown.flanks_without_photo


@given_step(r"marks a medium of a sighting of «Oso andino 2» «retener»")
def _retained(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    oso = flows.bear("Oso andino 2")
    _, sequence = sighting(flows.world, oso, station="EST07")
    # A sighting's media reach the screen as Consult sequences describes them from Media's view.
    described = flows.world.consult.descriptions[sequence]
    (medium,) = described.media
    kept = dataclasses.replace(medium, state=FileState.RETAINED)
    flows.world.consult.descriptions[sequence] = dataclasses.replace(described, media=(kept,))


@then_step(r"shows in place of the medium that the coordinators keep it")
def _kept_by_coordinators(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    ((medium,),) = [each.media for each in flows.shown().sightings]
    return medium.file_state is FileState.RETAINED


@then_step(r"(?P<name>[\w ]+?) (?P<verb>cannot open|can open) the medium")
def _opens(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    name = found["name"].removeprefix("And ")
    roles = flows.world.people.get_person(flows.who(name)).roles_in_force
    ((medium,),) = [each.media for each in flows.detail("Oso andino 2").sightings]
    can = openable(medium.file_state, coordinator=Role.COORDINATOR in roles)
    return can is (found["verb"] == "can open")


# --- V4: the list of characteristics


@given_step(r"the list of characteristics kept for the Andean bear is empty")
def _empty_list(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    assert not flows.wordings()
    flows.bear("Oso andino 1")


@when_step(r"adds spectacle marks to the Andean bear's list while adding «Oso andino 4»")
def _adds_mark(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.mark("spectacle marks", "Beatriz Lozano")


@then_step(r"PACHA records the change, signed by Beatriz Lozano")
def _signed_change(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    (record,) = flows.records("Characteristic")
    return "spectacle marks" in flows.wordings().values() and record.author == flows.who(
        "Beatriz Lozano"
    )


@then_step(r"offers spectacle marks for every Andean bear from then on")
def _offered(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return flows.wordings() == {flows.marks["spectacle marks"]: "spectacle marks"}


@when_step(r"Beatriz Lozano gives spectacle marks to «Oso andino 4»")
def _gives_mark(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.bear(
        "Oso andino 4",
        by="Beatriz Lozano",
        characteristics=frozenset({flows.marks["spectacle marks"]}),
    )


@when_step(r"corrects the wording to pale spectacle marks while correcting «Oso andino 1»")
def _corrects_wording(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    mark = flows.marks["spectacle marks"]
    flows.change("Oso andino 1", "Irene Vásquez", characteristics=frozenset({mark}))
    flows.service.update_characteristic(flows.expert, mark, "pale spectacle marks")
    flows.scene.land()


@then_step(r"PACHA records the correction, signed by Irene Vásquez")
def _signed_correction(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    mark = flows.marks["spectacle marks"]
    return flows.wordings()[mark] == "pale spectacle marks" and (
        flows.records("Characteristic")[-1].author == flows.expert
    )


@then_step(r"«Oso andino 1» and «Oso andino 4» both show pale spectacle marks")
def _both_show(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    mark = flows.marks["spectacle marks"]
    return all(
        mark in flows.detail(code).view.characteristics for code in ("Oso andino 1", "Oso andino 4")
    )


@then_step(r"the list's history shows the earlier wording, signed by Beatriz Lozano")
def _earlier_wording(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    first = flows.records("Characteristic")[0]
    offered = flows.wordings()[flows.marks["spectacle marks"]]
    return (
        offered == "pale spectacle marks"
        and wording_from_json(first.body["wording"]).original == "spectacle marks"
        and first.author == flows.who("Beatriz Lozano")
    )


@when_step(r"enters the organisation's own list of six characteristics")
def _enters_six(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.seen["refused"] = []
    for wording in SIX:
        try:
            flows.mark(wording, "Irene Vásquez")
        except CharacteristicAlreadyListed:
            flows.seen["refused"].append(wording)


@then_step(r"PACHA adds the five new characteristics, each signed by Irene Vásquez")
def _five_added(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    added = flows.records("Characteristic")[2:]
    return (
        set(flows.wordings().values()) == set(SIX)
        and len(added) == 5
        and all(record.author == flows.expert for record in added)
    )


@then_step(r"PACHA says that pale spectacle marks is already on the list")
def _already(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    refused: list[str] = flows.seen["refused"]
    return refused == ["pale spectacle marks"]
