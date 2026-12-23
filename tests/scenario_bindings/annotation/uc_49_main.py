"""The steps of UC-49's main flow: create, retrieve, update and delete."""

import datetime as dt
import re
import uuid

from pacha.shared_kernel.dtos import (
    PhotoUpload,
)
from pacha.shared_kernel.enumerations import (
    Flank,
    IndividualState,
)
from pacha.shared_kernel.identifiers import (
    SequenceId,
    TrackId,
)
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.uc_49_steps import (
    CODE,
    CatalogueFlows,
    camera_file,
    given_step,
    then_step,
    when_step,
)
from tests.support.catalogue import both_flanks
from tests.support.catalogue_scene import (
    BAND,
    SEEN_AT,
    answered,
    describe,
    final_species,
)

# --- The main flow: create


@given_step(r"the Andean bear is on the organisation's list of species identified individually")
def _species_listed(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found  # The scene's catalogue species is identified individually.
    flows.who("Irene Vásquez")


@given_step(r"an expert added spectacle marks to the Andean bear's list of characteristics")
def _marks_listed(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.mark("spectacle marks", "Irene Vásquez")


@given_step(rf"no individual has had the code {CODE}")
def _code_free(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step
    assert found["code"] not in flows.listed()


@given_step(r"the threshold of MegaDetector v6 is 0\.2")
def _threshold_given(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del flows, step, found  # The detector that checks the photos is added with this threshold.


@when_step(r"gives an individual: the species Andean bear, the code «Oso andino 4»")
def _create(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    assert "spectacle marks" in flows.wordings().values()
    files = [camera_file(flows.folder, f"{side}.jpg") for side in ("left", "right")]
    flows.bear(
        "Oso andino 4",
        by="Beatriz Lozano",
        characteristics=frozenset({flows.marks["spectacle marks"]}),
        description="a pale band on its chest",
        photos=tuple(
            PhotoUpload(file=str(path), flank=flank)
            for path, flank in zip(files, (Flank.LEFT, Flank.RIGHT), strict=True)
        ),
    )


@then_step(r"PACHA shows the individual saved with its code «Oso andino 4»")
def _saved(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    species = flows.scene.scene.catalogue.species
    view = flows.service.get_individual_by_code(flows.expert, species, "Oso andino 4")
    return (
        view.individual == flows.bears["Oso andino 4"]
        and view.characteristics == {flows.marks["spectacle marks"]}
        and view.description == "a pale band on its chest"
        and {photo.flank for photo in view.photos} == {Flank.LEFT, Flank.RIGHT}
    )


@then_step(r"keeps the two photos without their metadata, their GPS position included")
def _without_metadata(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return flows.kept_without_metadata(flows.records("ReferencePhoto"))


@then_step(r"the detector checks both photos at the threshold of 0\.2 as they are saved")
def _both_checked(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return flows.detects_no_person(flows.records("ReferencePhoto")) and all(
        photo.file_public for photo in flows.view("Oso andino 4").photos
    )


# --- The main flow: retrieve


@given_step(rf"{CODE} has four sightings, one of them at station EST07")
def _four_sightings_marked(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.marked_bear(found["code"])


@given_step(r"a sequence at EST13 holds an answer that names «Oso andino 1»")
def _pending_answer(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    sequence = answered(flows.world, flows.bears["Oso andino 1"])
    describe(flows.world, sequence, station="EST13")
    flows.seen["pending"] = sequence


@when_step(rf"opens {CODE}( during the photo's 30 days in «Papelera»)?$")
def _open(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step
    flows.open(found["code"])


@then_step(r"shows its species, code, characteristics and marks, and its reference photos")
def _shows_individual(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    view = flows.shown().view
    return (
        view.species == flows.scene.scene.catalogue.species
        and view.code == "Oso andino 1"
        and view.characteristics == {flows.marks["spectacle marks"]}
        and bool(view.description)
        and {photo.flank for photo in view.photos} == {Flank.LEFT, Flank.RIGHT}
    )


@then_step(r"shows its four sightings, each with its station")
def _shows_sightings(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    shown = flows.shown().sightings
    return len(shown) == 4 and all(  # The scenario's four sightings.
        each.station and each.media and each.height_band and each.seen_at == SEEN_AT
        for each in shown
    )


@then_step(r"the place of the sighting at EST07 is the station code and the height band")
def _shows_place(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    (place,) = [each for each in flows.shown().sightings if each.station == "EST07"]
    names = {"track", "station", "height_band", "seen_at", "media"}
    return place.height_band == BAND and set(type(place).model_fields) == names


@then_step(r"says, apart, that one sequence holds an answer")
def _counts_pending(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return flows.shown().sequences_with_pending_answers == 1


@then_step(r"names neither that sequence at EST13, nor the answer, nor its author")
def _hides_pending(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    shown = flows.shown().model_dump_json()
    ((answer, author),) = flows.world.rows(
        "SELECT o.id, a.classified_by FROM observation o JOIN answer a ON a.id = o.id"
        " WHERE o.sequence = ?",
        str(flows.seen["pending"]),
    )
    hidden = (str(flows.seen["pending"]), str(answer), str(author), "EST13")
    return not any(each in shown for each in hidden)


# --- The main flow: update


@given_step(rf"{CODE} has a left-flank and a right-flank reference photo, and a sighting at EST13")
def _two_flanks_and_sighting(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step
    code = found["code"]
    flows.bear(code, photos=both_flanks())
    flows.sightings(code, "EST13")
    flows.seen["before"] = flows.view(code)


@when_step(r"replaces the left-flank reference photo with a sharper one")
def _replace(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    assert flows.listed() == ["Oso andino 1"]
    flows.wordings()
    flows.seen["replaced"] = flows.photo("Oso andino 1", Flank.LEFT).medium


@when_step(r"marks the right-flank photo as the one the catalogue's list shows")
def _mark_best(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.seen["best"] = flows.photo("Oso andino 1", Flank.RIGHT).medium


@when_step(r"Beatriz Lozano corrects the description")
def _correct(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    # The sharper photo arrives later than the others, so it is the newest.
    flows.world.clock.advance(dt.timedelta(days=1))
    sharper = camera_file(flows.folder, "sharper.jpg")
    flows.change(
        "Oso andino 1",
        "Beatriz Lozano",
        photos=(PhotoUpload(file=str(sharper), flank=Flank.LEFT),),
        replaced=frozenset({flows.seen["replaced"]}),
        best=flows.seen["best"],
        description="a pale band across its chest",
    )


@then_step(r"shows the individual changed, as its second version")
def _second_version(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    view = flows.view("Oso andino 1")
    return (
        view.version == 2  # The second version.
        and view.description == "a pale band across its chest"
        and flows.photo("Oso andino 1", Flank.LEFT).medium != flows.seen["replaced"]
    )


@then_step(r"the first version stays")
def _first_stays(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    versions = flows.world.rows(
        "SELECT number FROM catalogue_version WHERE entity = ? ORDER BY number",
        str(flows.bears["Oso andino 1"]),
    )
    return [int(str(row[0])) for row in versions] == [1, 2]


@then_step(r"the catalogue's list shows the right-flank photo")
def _list_shows_right(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    species = flows.scene.scene.catalogue.species
    (entry,) = flows.service.list_individuals(flows.expert, species, set())
    return entry.best_photo is not None and entry.best_photo.flank is Flank.RIGHT


@then_step(r"the detector checks the new photo at the threshold of 0\.2")
def _new_checked(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    newest = [r for r in flows.records("ReferencePhoto") if "sharper" in str(r.body.get("file"))]
    return len(newest) == 1 and flows.detects_no_person(newest)


# --- The main flow: delete


@given_step(r"saved «Oso andino 5» by mistake yesterday as a copy of «Oso andino 3»")
def _copy(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    flows.bear("Oso andino 3")
    flows.bear("Oso andino 5")


@given_step(rf"{CODE} has no sighting and no answer names it")
def _unused(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step
    use = flows.service.get_individual_use(flows.expert, flows.bears[found["code"]])
    assert (use.sightings, use.answers_that_count) == (0, 0)


@when_step(rf"Irene Vásquez deletes {CODE}")
def _delete(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step
    assert found["code"] in flows.listed()
    flows.service.delete_individual(flows.expert, flows.bears[found["code"]])
    flows.scene.land()


@then_step(rf"PACHA shows {CODE} removed$")
def _removed(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    removal = flows.service.get_individual_removal(flows.expert, flows.bears[found["code"]])
    return removal.code == found["code"] and not removal.species_corrected


@then_step(rf"{CODE} leaves the catalogue's list while its record stays")
def _left_list(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    return found["code"] not in flows.listed() and flows.view(found["code"]).code == found["code"]


@then_step(rf"the code {CODE} is never given again")
def _never_again(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step
    proposal = flows.proposal(found["code"])
    return proposal.held_by is IndividualState.DELETED and proposal.proposed != found["code"]


@given_step(
    r"«Oso andino 6» had one sighting, a sequence at EST16 whose species was later corrected"
)
def _corrected(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    oso = flows.bear("Oso andino 6")
    track, sequence = TrackId(uuid.uuid4()), SequenceId(uuid.uuid4())
    for _ in range(2):
        answered(flows.world, oso, track=track, sequence=sequence, counted=False)
    final_species(flows.world, track, sequence, str(uuid.uuid4()))
    flows.seen["corrected"] = sequence


@given_step(r"that sighting is gone and the two answers that named «Oso andino 6» stopped counting")
def _gone(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> None:
    del step, found
    use = flows.service.get_individual_use(flows.expert, flows.bears["Oso andino 6"])
    assert (use.sightings, use.answers_that_count) == (0, 0)
    flows.seen["answers"] = flows.answers()


@then_step(r"PACHA shows «Oso andino 6» removed, with a note that the species was corrected")
def _removed_noted(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    removal = flows.service.get_individual_removal(flows.expert, flows.bears["Oso andino 6"])
    return removal.species_corrected


@then_step(r"the corrected sequence and its two answers are unchanged")
def _corrected_unchanged(flows: CatalogueFlows, step: Step, found: re.Match[str]) -> bool:
    del step, found
    return flows.answers() == flows.seen["answers"] and len(flows.seen["answers"]) == 2
