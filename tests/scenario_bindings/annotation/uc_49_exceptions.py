"""The steps of UC-49's flows E1, E2, E3 and E6."""

import re

from pacha.annotation.errors import (
    IndividualChangedMeanwhile,
    IndividualCodeTaken,
    IndividualStillCounted,
)
from pacha.shared_kernel.dtos import (
    IndividualMerge,
)
from pacha.shared_kernel.enumerations import (
    IndividualState,
    MediaFileStatus,
)
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.uc_49_steps import (
    CODE,
    CatalogueFlows,
    given_step,
    then_step,
    when_step,
)
from tests.support.catalogue_scene import (
    answered,
    describe,
)
from tests.support.exchange_world import world_in

# --- E1: the code exists


@given_step(r"the catalogue has used only the codes «Oso andino 1» to «Oso andino 3»")
def _three_codes(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    for number in (1, 2, 3):
        flows.bear(f"Oso andino {number}")


@when_step(r"gives the code «Oso andino 2» to a new bear")
def _taken(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    try:
        flows.bear("Oso andino 2", by="Beatriz Lozano")
    except IndividualCodeTaken as refused:
        flows.refused = refused


@then_step(r"says that the code is taken by an individual of the catalogue")
def _says_taken(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    held = flows.proposal("Oso andino 2").held_by
    return isinstance(flows.refused, IndividualCodeTaken) and held is IndividualState.CONFIRMED


@then_step(r"proposes «Oso andino 4», the next code never used")
def _proposes(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return flows.proposal("Oso andino 2").proposed == "Oso andino 4"


@when_step(r"Beatriz Lozano accepts «Oso andino 4»")
def _accepts(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.bear(flows.proposal("Oso andino 2").proposed, by="Beatriz Lozano")


@then_step(r"the new bear takes the code «Oso andino 4»")
def _takes(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    species = flows.scene.scene.catalogue.species
    view = flows.service.get_individual_by_code(flows.expert, species, "Oso andino 4")
    return view.individual == flows.bears["Oso andino 4"]


# --- E2: the individual still counts


@given_step(rf"{CODE} has four sightings$")
def _four_sightings(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step
    code = found["code"]
    flows.bear(code)
    flows.bear("Oso andino 2")
    flows.sightings(code, "EST02", "EST04", "EST09", "EST16")


@given_step(r"one answer that still counts names «Oso andino 1», in a sequence at EST13")
def _one_answer(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    sequence = answered(flows.world, flows.bears["Oso andino 1"])
    describe(flows.world, sequence, station="EST13")


@when_step(r"an expert, tries to delete «Oso andino 1»")
def _tries_delete(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    try:
        flows.service.delete_individual(flows.expert, flows.bears["Oso andino 1"])
    except IndividualStillCounted as refused:
        flows.refused = refused


@then_step(r"cannot be deleted, since four sightings and one answer name it")
def _cannot_delete(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    use = flows.service.get_individual_use(flows.expert, flows.bears["Oso andino 1"])
    counts = (use.sightings, use.answers_that_count)
    return isinstance(flows.refused, IndividualStillCounted) and counts == (4, 1)


@then_step(r"offers to merge it with another individual instead")
def _offers_merge(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    use = flows.service.get_individual_use(flows.expert, flows.bears["Oso andino 1"])
    merge = IndividualMerge(
        kept=flows.bears["Oso andino 2"],
        absorbed=flows.bears["Oso andino 1"],
        characteristics=frozenset(),
        description="one bear",
    )
    return use.sightings > 0 and flows.service.get_merge_refusal(flows.expert, merge) is None


@then_step(r"«Oso andino 1» stays in the catalogue")
def _stays_listed(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return "Oso andino 1" in flows.listed()


# --- E3: someone else changed it


@given_step(r"Irene Vásquez, an expert, corrects the description of «Oso andino 1»")
def _correcting(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    mark = flows.mark("torn left ear", "Irene Vásquez")
    flows.bear("Oso andino 1")
    flows.seen["mark"] = mark
    flows.seen["change"] = flows.scene.scene.catalogue.change(
        flows.bears["Oso andino 1"], description="a pale band across its chest"
    )


@when_step(r"changes its characteristics at 11:02 and that change arrives first")
def _arrives_first(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.change("Oso andino 1", "Beatriz Lozano", characteristics=frozenset({flows.seen["mark"]}))
    # Her computer receives that change in an exchange of the cloud store (UC-10 main.1).
    with world_in(flows.folder / "exchange") as exchange:
        exchange.computer("irene").synchronise()
    try:
        flows.service.update_individual(flows.expert, flows.seen["change"])
    except IndividualChangedMeanwhile as refused:
        flows.refused = refused


@then_step(r"PACHA shows «Oso andino 1» as it is now, with the change of Beatriz Lozano")
def _as_now(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    view = flows.view("Oso andino 1")
    return isinstance(flows.refused, IndividualChangedMeanwhile) and (
        view.characteristics == {flows.seen["mark"]}
    )


@then_step(r"Irene Vásquez makes the correction again")
def _again(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found  # A Then step writes nothing: it checks what the second try rests on.
    view = flows.view("Oso andino 1")
    return view.version == 2 and view.description != "a pale band across its chest"


# --- E6: media not on this computer


@given_step(r"two of them are sequences of the review batch that Irene Vásquez")
def _here(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found  # The fake media view reports a file as here until a status says otherwise.
    flows.seen["shown"] = flows.detail("Oso andino 1").sightings
    flows.seen["opened"] = "Oso andino 1"


@given_step(r"the other two come from batches Irene Vásquez never worked")
def _elsewhere(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    absent = [each for each in flows.seen["shown"] if each.station in ("EST09", "EST16")]
    for each in absent:
        for medium in each.media:
            flows.world.media.statuses[medium.medium] = MediaFileStatus.NOT_ON_THIS_COMPUTER


@given_step(r"the connection is down")
def _down(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del flows, step, found  # No operation of the catalogue reaches the network.


@then_step(r"shows the four sightings and the media of the two in the batch of Irene Vásquez")
def _shows_here(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    shown = flows.shown().sightings
    here = {s.station for s in shown if s.media and all(m.on_this_computer for m in s.media)}
    return len(shown) == 4 and here == {"EST02", "EST04"}


@then_step(r"names the two sightings whose media it cannot show")
def _names_absent(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    shown = flows.shown().sightings
    absent = {s.station for s in shown if not all(m.on_this_computer for m in s.media)}
    return absent == {"EST09", "EST16"}


@when_step(r"the connection returns")
def _returns(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found  # Media fetches the files; its view then reports them here.
    flows.world.media.statuses.clear()


@then_step(r"the media of those two sightings come from the cloud store")
def _fetched(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    shown = flows.detail("Oso andino 1").sightings
    return all(medium.on_this_computer for s in shown for medium in s.media)
