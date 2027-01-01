"""The steps of the main journey of D-1071, which its suites share.

The integration test of five running cores performs every step through the local API. The window's
end-to-end journey performs the steps that have a screen through the window, and takes the others
from here, so both suites walk one journey (UC-10, UC-14, UC-01, UC-02, UC-16, UC-11, D-1047). The
window's core journey takes the steps that it shares with them from here too.
"""

import csv
import datetime as dt
import hashlib
import json
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import frictionless

from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.media.domain import CardMedium
from pacha.publication import standard
from pacha.shared_kernel import dtos, enumerations
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    MediaId,
    ObservationFieldId,
    PartitionLockId,
    SequenceId,
    SurveyId,
    TrackId,
)
from pacha.shared_kernel.records import new_record_id
from pacha.shared_kernel.values import Fingerprint
from tests.support.field_register import camera_details, new_deployment, new_visit
from tests.support.media_world import jpeg, plain_confirmation
from tests.support.organisation_members import ORGANISATION_NAME, Caller, Member

ANNOTATORS: Final = ("nadia", "iker", "teo")
EXPERT: Final = "olga"

CARD: Final = "ST22_R1"
_SET_UP_DAY: Final = dt.datetime(2026, 5, 20, 15, tzinfo=dt.UTC)
"""The day from which the journey dates its survey, deployment, visit and card.

A fixed day in the past gives each of them the same date on every run, so a screen that shows one
of these dates keeps its layout from one run to the next (D-1119).
"""
_BURSTS: Final = (0, 10, 30)
"""The minutes of the card's three bursts, far enough apart to give three sequences."""

_PHOTOS: Final = 6
"""The photos of the card, two in each burst."""

_PATIENCE: Final = 60.0
"""The seconds that the test waits at most for the photos of a batch (D-1119)."""

ANIMAL: Final = "animal"
HUMAN: Final = "human"
_DOUBT: Final = "Una persona o un animal"
"""The doubt that flags a field for the expert's review (UC-01 V3)."""


@dataclass(frozen=True, slots=True)
class ObservationType:
    """An observation field that a journey answers, with its values by the name that chooses each.

    The observation type names its values by their Camtrap DP terms, and the species field by the
    species' common names.
    """

    field: ObservationFieldId
    values: Mapping[str, str]

    def chosen(self, term: str) -> dtos.FieldAnswer:
        """Give the answer of a value that the annotator chose.

        Args:
            term: The value's name in ``values``, such as «animal».

        Returns:
            The answer.
        """
        return self._answer(enumerations.AnswerKind.VALUE, self.values[term], doubt=None)

    def unsure(self) -> dtos.FieldAnswer:
        """Give the answer «Unknown» with its doubt, which flags the field (UC-01 V3).

        Returns:
            The answer.
        """
        return self._answer(enumerations.AnswerKind.UNKNOWN, None, doubt=_DOUBT)

    def _answer(
        self, kind: enumerations.AnswerKind, value: str | None, *, doubt: str | None
    ) -> dtos.FieldAnswer:
        return dtos.FieldAnswer(
            field=self.field,
            kind=kind,
            value=value,
            doubt=doubt,
            origin=enumerations.AnswerOrigin.CHOSEN_BY_ANNOTATOR,
            model=None,
        )


def annotate(annotators: Sequence[Member], field: ObservationType) -> None:
    """Let the three annotators take the batch and answer its three sequences (UC-01, UC-02).

    The first sequence gets three equal answers, the second a flagged «Unknown» and the third a
    split of two against one, so the rule makes the fields Final, doubtful and Open (TC-12).

    Args:
        annotators: The three annotators, in the order in which they answer.
        field: The observation type, which the batch asks.
    """
    animal = field.chosen(ANIMAL)
    given = (
        (animal, animal, animal),
        (animal, field.unsure(), animal),
        (animal, animal, field.chosen(HUMAN)),
    )
    for annotator, answers in zip(annotators, given, strict=True):
        answer_the_batch(annotator, answers)


def check_package(package: Path, *, title: str) -> None:
    """Validate the Camtrap DP package, and read its title and observations (UC-11, QA-7).

    Args:
        package: The folder of the package's datapackage.json.
        title: The title that the export was given.
    """
    observations = [row["observationType"] for row in validate_package(package, title=title)]
    # The third sequence's field stayed Open, so an export of Final fields leaves it out.
    assert observations == [ANIMAL, ANIMAL]


def validate_package(package: Path, *, title: str) -> list[dict[str, str]]:
    """Validate a Camtrap DP package against the standard, and give its observations (QA-7).

    Args:
        package: The folder of the package's datapackage.json.
        title: The title that the export was given.

    Returns:
        Each row of the observations, by the column's name.
    """
    descriptor = json.loads((package / standard.DESCRIPTOR_FILE).read_text(encoding="utf-8"))
    assert descriptor["title"] == title
    assert descriptor["profile"] == standard.PROFILE_ADDRESS
    errors = frictionless.Metadata.metadata_validate(descriptor, profile=_profile_with_references())
    assert [error.message for error in errors] == []
    # The descriptor names the profile and the table schemas of the standard by web address, and
    # no check of a pull request reaches the network (D-1119). The profile is checked above, so
    # frictionless gets the tables without it, each with the copy of its schema.
    resources = []
    for resource in descriptor["resources"]:
        table = standard.Table(resource["name"])
        assert resource["schema"] == table.schema_address
        resources.append(resource | {"schema": standard.table_schema(table)})
    tables = {key: value for key, value in descriptor.items() if key != "profile"}
    report = frictionless.Package.from_descriptor(
        tables | {"resources": resources}, basepath=str(package)
    ).validate()
    assert report.valid, report.flatten(["message"])
    with (package / "observations.csv").open(encoding="utf-8", newline="") as rows:
        return list(csv.DictReader(rows))


def _profile_with_references() -> standard.Schema:
    """Give the Camtrap DP profile with the two profiles that it names by web address."""
    # A validator finds a schema that sits under «definitions» by its «id», so it fetches neither.
    references = {
        "data-package": standard.data_package_profile() | {"id": standard.DATA_PACKAGE_ADDRESS},
        "geojson": standard.geojson_profile() | {"id": standard.GEOJSON_ADDRESS},
    }
    return standard.profile() | {"definitions": references}


def register_a_visit(founder: Caller) -> SurveyId:
    """Register a survey, a camera, its deployment and the visit that brought its card (UC-13).

    Args:
        founder: The coordinator, on the founder's computer.

    Returns:
        The survey's identifier.
    """
    boss = founder.person
    founder.call(
        "create_survey",
        coordinator=boss,
        survey=dtos.SurveyData(
            name="Invented river survey",
            period=dtos.Period(
                start=(_SET_UP_DAY - dt.timedelta(days=365)).date(), end=_SET_UP_DAY.date()
            ),
            design=enumerations.SamplingDesign.SYSTEMATIC_RANDOM,
            contributors=(
                dtos.ContributorEntry(
                    member=None,
                    typed_name=ORGANISATION_NAME,
                    typed_kind=enumerations.ContributorKind.INSTITUTION,
                    role="rightsHolder",
                ),
            ),
        ),
    )
    surveys = founder.call("list_surveys", member=boss)
    assert isinstance(surveys, list)
    survey: SurveyId = surveys[0].survey
    founder.call("create_camera", coordinator=boss, details=camera_details("CAM 207"))
    cameras = founder.call("list_cameras", member=boss, state=None, owner=None)
    assert isinstance(cameras, list)
    deployment = new_deployment(
        cameras[0].camera, frozenset({survey}), start=_SET_UP_DAY - dt.timedelta(days=30)
    )
    # Until the visit below ends it, the deployment runs to today, past the survey's last day, so
    # the coordinator confirms that warning (UC-13 E5).
    warning = enumerations.DeploymentWarning.DATES_OUTSIDE_SURVEY_PERIODS
    founder.call(
        "create_deployment",
        coordinator=boss,
        new_deployment=deployment.model_copy(
            update={"acknowledged_warnings": frozenset({warning})}
        ),
    )
    deployments = founder.call(
        "list_deployments",
        member=boss,
        filter=dtos.DeploymentFilter(
            survey=None, camera=None, state=None, period=None, purposes=frozenset()
        ),
    )
    assert isinstance(deployments, list)
    founder.call(
        "add_visit_by_hand",
        coordinator=boss,
        deployment=deployments[0].deployment,
        visit=new_visit(
            enumerations.VisitAction.RETRIEVAL,
            _SET_UP_DAY - dt.timedelta(days=2),
            card_out=None,
        ),
    )
    return survey


def write_card(card: Path) -> dict[MediaId, bytes]:
    """Write an invented card of three bursts, and give each photo's bytes by its identifier.

    Args:
        card: The card's folder, which must not exist yet.

    Returns:
        Each photo's bytes, by the identifier that the import gives it.
    """
    (card / "DCIM").mkdir(parents=True)
    first = _SET_UP_DAY.replace(hour=10) - dt.timedelta(days=10)
    photos: dict[MediaId, bytes] = {}
    for minutes in _BURSTS:
        for second in (0, 10):
            photo = jpeg(first + dt.timedelta(minutes=minutes, seconds=second))
            photos[CardMedium.id_of(Fingerprint(hashlib.sha256(photo).hexdigest()))] = photo
            (card / "DCIM" / f"IMG_{len(photos):04}.JPG").write_bytes(photo)
    return photos


def card_import_request(founder: Caller, card: Path) -> dtos.CardImportRequest:
    """Give the request that previews the card's import into the one deployment (UC-14).

    Args:
        founder: The coordinator, on the founder's computer.
        card: The card's folder.

    Returns:
        The request, with the deployment that the founder registered.
    """
    deployments = founder.call(
        "list_deployments",
        member=founder.person,
        filter=dtos.DeploymentFilter(
            survey=None, camera=None, state=None, period=None, purposes=frozenset()
        ),
    )
    assert isinstance(deployments, list)
    return dtos.CardImportRequest(
        card_folder=str(card),
        grouping_interval=None,
        time_lapse=False,
        folder_station=None,
        deployment=deployments[0].deployment,
        excluded_files=frozenset(),
        file_placements=(),
        control_photo_times=(),
        arrival_photo_answers=(),
    )


def import_the_card(founder: Caller, card: Path) -> dict[MediaId, bytes]:
    """Write an invented card, import it, and give each photo's bytes (UC-14).

    Args:
        founder: The coordinator, on the founder's computer.
        card: The card's folder, which must not exist yet.

    Returns:
        Each photo's bytes, by its identifier.
    """
    photos = write_card(card)
    preview = founder.call(
        "get_card_import_preview",
        coordinator=founder.person,
        request=card_import_request(founder, card),
    )
    assert isinstance(preview, dtos.CardImportPreview)
    assert preview.visit is not None
    founder.call(
        "import_card",
        coordinator=founder.person,
        confirmation=plain_confirmation(str(card), visit=preview.visit.visit),
    )
    imported = founder.call(
        "get_card_import_result",
        coordinator=founder.person,
        card_label=CARD,
        visit=preview.visit.visit,
    )
    assert isinstance(imported, dtos.CardImportResult)
    assert (imported.media_recorded, imported.media_copied, imported.sequence_count) == (6, 6, 3)
    assert imported.unverified_files == ()
    return photos


def open_the_uploaded_photos(
    founder: Member, readers: Sequence[Member], photos: Mapping[MediaId, bytes]
) -> None:
    """Open every photo of the card on computers that never held it (UC-02 E1.1, UC-16 E1.1).

    No reader took the batch yet, so no local store holds a copy, and each photo comes from the
    place in the shared folder where the founder's upload put it (D-227).

    Args:
        founder: The coordinator, on the founder's computer.
        readers: The members who open the photos.
        photos: Each photo's bytes, by its identifier.
    """
    tasks = founder.computer.finished_work(founder.person, awaited=enumerations.TaskKind.UPLOAD)
    uploads = [task.state for task in tasks if task.kind is enumerations.TaskKind.UPLOAD]
    assert uploads == [enumerations.TaskState.FINISHED]
    imported = [
        dtos.MediaFile(
            medium=medium, kind=enumerations.MediaKind.STILL, content=content, opens=True
        )
        for medium, content in photos.items()
    ]
    for reader in readers:
        reader.synchronise()
        assert [
            reader.call("get_medium", member=reader.person, medium=medium) for medium in photos
        ] == imported


def observation_type(founder: Member) -> ObservationType:
    """Read the default field «Tipo de observación» and its values, as the founder's screen does.

    Args:
        founder: The coordinator, on the founder's computer.

    Returns:
        The field, with its values.
    """
    page = founder.call(
        "get_observation_field_by_name", member=founder.person, name="Tipo de observación"
    )
    assert isinstance(page, dtos.ObservationFieldView)
    return ObservationType(
        page.field,
        {each.camtrap_term: str(each.value) for each in page.values if each.camtrap_term},
    )


def cut_one_batch(
    founder: Member, survey: SurveyId, field: ObservationType, kind: enumerations.BatchKind
) -> None:
    """Cut the survey's sequences into one batch to annotate or to review (UC-06).

    Args:
        founder: The coordinator, on the founder's computer.
        survey: The survey whose sequences enter.
        field: The field that the batch asks.
        kind: Annotation, or review of the flagged fields.
    """
    review = kind is enumerations.BatchKind.REVIEW
    scope = dtos.PartitionScope(
        kind=kind,
        level=enumerations.ScopeLevel.SURVEY,
        survey=survey,
        stations=frozenset(),
        deployments=frozenset(),
        prioritised_set=None,
        batches=frozenset(),
    )
    lock = PartitionLockId(new_record_id(dt.datetime.now(dt.UTC)))
    founder.call("lock_partition", coordinator=founder.person, lock=lock, scope=scope)
    proposal = founder.call(
        "get_partition_proposal",
        coordinator=founder.person,
        lock=lock,
        request=dtos.PartitionRequest(
            scope=scope,
            period=None,
            filters=None,
            criterion=enumerations.PartitionCriterion.BY_SURVEY
            if review
            else enumerations.PartitionCriterion.BY_CARD,
            fields=frozenset({field.field}),
            doubt_reasons=frozenset({enumerations.ReviewReason.FLAG}) if review else frozenset(),
            batch_size=200,
            blind=False,
        ),
    )
    assert isinstance(proposal, dtos.PartitionProposal)
    # The review takes only the flagged field, and the annotation takes all three sequences.
    assert proposal.sequences_entering == (1 if review else 3)
    founder.call(
        "accept_partition",
        coordinator=founder.person,
        lock=lock,
        batches=list(proposal.batches),
        batch_size=200,
    )


def offer_the_card(founder: Member, card: Path) -> tuple[SurveyId, ObservationType]:
    """Import a new card and offer its sequences as one annotation batch (UC-13, UC-14, UC-06).

    Args:
        founder: The coordinator, on the founder's computer.
        card: The card's folder, which must not exist yet.

    Returns:
        The card's survey, and the observation type, the one field that the batch asks.
    """
    survey = register_a_visit(founder)
    import_the_card(founder, card)
    field = observation_type(founder)
    cut_one_batch(founder, survey, field, enumerations.BatchKind.ANNOTATION)
    founder.synchronise()
    return survey, field


def take_the_batch(annotator: Member) -> AssignmentId:
    """Receive the offers, take the first one and wait for its photos (UC-01).

    Args:
        annotator: The annotator, on their own computer.

    Returns:
        The assignment that the take opened.
    """
    annotator.synchronise()
    offers = annotator.call(
        "list_offered_batches", annotator=annotator.person, filter=enumerations.BatchFilter.ALL
    )
    assert isinstance(offers, list)
    batch: BatchId = offers[0].batch
    annotator.call("take_batch", holder=annotator.person, batch=batch)
    # She synchronises nothing here: the exchange that PACHA runs right after the take is the
    # first after which it counts, and the photos follow it (UC-01 main.4, D-565).
    _wait_for_the_photos(annotator)
    return assignment_of(annotator, enumerations.AssignmentKind.ANNOTATION)


def answer_sequence(
    annotator: Member,
    assignment: AssignmentId,
    sequence: SequenceId,
    track: TrackId,
    *answers: dtos.FieldAnswer,
) -> None:
    """Record the answers on the one animal of a sequence (UC-02).

    Args:
        annotator: The annotator, on their own computer.
        assignment: The open assignment.
        sequence: The sequence.
        track: The sequence's animal.
        *answers: The answer on each field of the animal that the batch asks.
    """
    annotator.call(
        "record_sequence_answers",
        annotator=annotator.person,
        assignment=assignment,
        sequence=sequence,
        answer=dtos.SequenceAnswer(
            sequence=sequence,
            track_answers=(
                dtos.TrackAnswer(track=track, field_answers=answers, behaviour_spans=()),
            ),
            blank=False,
            marked_camera_setup=False,
            raised_counts=(),
            comment=None,
            time_on_screen=dt.timedelta(seconds=4),
            second_look_confirmed=False,
        ),
    )


def answer_the_batch(annotator: Member, answers: Sequence[dtos.FieldAnswer]) -> None:
    """Take the offered batch, answer its sequences in the order shown, and send the answers.

    Args:
        annotator: The annotator, on their own computer.
        answers: One answer for each sequence, in the order shown.
    """
    answer_each_sequence(annotator, take_the_batch(annotator), answers)
    annotator.synchronise()


def answer_each_sequence(
    annotator: Member, assignment: AssignmentId, answers: Sequence[dtos.FieldAnswer]
) -> None:
    """Answer each sequence of a taken batch in the order shown (UC-01, UC-02).

    The answers wait on the annotator's computer until its next exchange.

    Args:
        annotator: The annotator, on their own computer.
        assignment: The open assignment.
        answers: One answer for each sequence, in the order shown.
    """
    for place, answer in enumerate(answers):
        assert answer_next_sequence(annotator, assignment, answer) == len(answers) - place - 1


def answer_next_sequence(
    annotator: Member, assignment: AssignmentId, answer: dtos.FieldAnswer
) -> int:
    """Answer the sequence that a taken batch shows next (UC-01, UC-02).

    Args:
        annotator: The annotator, on their own computer.
        assignment: The open assignment, with a sequence left to answer.
        answer: The answer on the animal's field.

    Returns:
        The sequences that are left to answer.
    """
    shown = annotator.call("get_next_sequence", annotator=annotator.person, assignment=assignment)
    assert isinstance(shown, dtos.SequenceToAnswer)
    sequence = shown.sequence
    assert sequence is not None
    answer_sequence(annotator, assignment, sequence, track_of(annotator, sequence, shown), answer)
    left = annotator.call("count_sequences_left", holder=annotator.person, assignment=assignment)
    assert isinstance(left, int)
    return left


def _wait_for_the_photos(annotator: Member) -> None:
    """Wait until the annotator's local store holds every photo of the card.

    Args:
        annotator: The annotator who took the batch.
    """
    store = annotator.computer.folder / MEDIA_STORE_FOLDER
    deadline = time.monotonic() + _PATIENCE
    while sum(1 for path in store.rglob("*") if path.is_file()) < _PHOTOS:
        assert time.monotonic() < deadline, "the photos of the batch did not arrive"
        time.sleep(0.05)


def track_of(annotator: Member, sequence: SequenceId, shown: dtos.SequenceToAnswer) -> TrackId:
    """Give the sequence's animal, placing its box when no one has yet (UC-01 main.3).

    Args:
        annotator: The annotator, on their own computer.
        sequence: The sequence.
        shown: The sequence as the core showed it, whose first medium takes the box.

    Returns:
        The animal's track.
    """
    tracks = annotator.call("list_tracks", annotator=annotator.person, sequence=sequence)
    assert isinstance(tracks, list)
    if not tracks:
        annotator.call(
            "place_box",
            annotator=annotator.person,
            sequence=sequence,
            placement=dtos.BoxPlacement(
                track=None,
                frame=dtos.FrameRef(medium=shown.media[0].medium, instant=None),
                box=dtos.Box(bbox_x=0.2, bbox_y=0.2, bbox_width=0.3, bbox_height=0.3),
            ),
        )
        tracks = annotator.call("list_tracks", annotator=annotator.person, sequence=sequence)
        assert isinstance(tracks, list)
    track: TrackId = tracks[0].track
    return track


def assignment_of(member: Member, kind: enumerations.AssignmentKind) -> AssignmentId:
    """Give the assignment that the member holds open.

    Args:
        member: The annotator or the expert, on their own computer.
        kind: Annotation, or review.

    Returns:
        The assignment.
    """
    view = member.call("get_open_assignment", holder=member.person, kind=kind)
    assert isinstance(view, dtos.AssignmentSummary)
    return view.assignment


def answer_of_the_expert(value: str) -> dtos.Answer:
    """Give the answer of an expert who chooses a value of a list field and adds nothing (UC-16).

    Args:
        value: The value.

    Returns:
        The answer.
    """
    return dtos.Answer(
        kind=enumerations.AnswerKind.VALUE,
        value=value,
        rank=None,
        count=None,
        comment=None,
        tracks=(),
    )


def review_the_doubtful_field(expert: Member, value: str) -> FieldOfASequenceId:
    """Take the review batch and answer its doubtful field (UC-16).

    Args:
        expert: The expert, on their own computer.
        value: The value that the expert answers.

    Returns:
        The field that the expert answered.
    """
    expert.synchronise()
    offers = expert.call(
        "list_offered_review_batches", expert=expert.person, local_media_only=False
    )
    assert isinstance(offers, list)
    expert.call("take_batch", holder=expert.person, batch=offers[0].batch)
    assignment = assignment_of(expert, enumerations.AssignmentKind.REVIEW)
    doubtful = expert.call(
        "get_next_doubtful_field",
        member=expert.person,
        assignment=assignment,
        local_media_only=False,
    )
    assert isinstance(doubtful, dtos.SequenceUnderReview)
    (flagged,) = doubtful.fields
    assert flagged.state is enumerations.FieldState.OPEN
    assert flagged.reasons == {enumerations.ReviewReason.FLAG}
    expert.call(
        "record_answer",
        member=expert.person,
        field_of_a_sequence=flagged.field,
        answer=answer_of_the_expert(value),
    )
    expert.synchronise()
    return flagged.field


def converge(founder: Member, members: Sequence[Member]) -> None:
    """Exchange until each computer holds every record that it may read (UC-10).

    The first round brings each member's records to the founder's computer, and the second
    brings every computer the records and stamps that the first round sent.

    Args:
        founder: The coordinator, on the founder's computer.
        members: Every other member.
    """
    for _ in range(2):
        founder.synchronise()
        for member in members:
            member.synchronise()


def read_the_survey_to_export(founder: Member, survey: SurveyId) -> None:
    """Read the contributors and the design that the export form shows (UC-11 main.1).

    Args:
        founder: The coordinator, on the founder's computer.
        survey: The survey to export.
    """
    detail = founder.call("get_survey", member=founder.person, survey=survey)
    assert isinstance(detail, dtos.SurveyDetail)
    assert [contributor.name for contributor in detail.contributors] == [ORGANISATION_NAME]
    assert detail.design is enumerations.SamplingDesign.SYSTEMATIC_RANDOM
    # The annotators answered the observation type alone, so no Final field names a species.
    assert detail.species == ()


def export_the_survey(founder: Member, survey: SurveyId, destination: Path) -> Path:
    """Export the survey's Final fields as a Camtrap DP package for publication (UC-11).

    Args:
        founder: The coordinator, on the founder's computer.
        survey: The survey to export.
        destination: The folder that receives the package.

    Returns:
        The folder of the package's datapackage.json.
    """
    founder.call(
        "export_package",
        coordinator=founder.person,
        request=dtos.ExportRequest(
            scope=dtos.ExportScope(
                surveys=frozenset({survey}), deployments=frozenset(), period=None
            ),
            evidence_level=enumerations.EvidenceLevel.FINAL_FIELDS,
            media_content=enumerations.MediaContent.REFERENCES_ONLY,
            people_files=False,
            exact_places=False,
            password=None,
            title="Invented river survey",
            data_licence="CC-BY-4.0",
            media_licence="CC-BY-4.0",
            destination=str(destination),
            purpose=enumerations.ExportPurpose.PUBLICATION,
            earlier_package=None,
            version=None,
        ),
    )
    tasks = founder.computer.finished_work(founder.person)
    failures = [task.failure for task in tasks if task.failure]
    assert failures == []
    (descriptor,) = destination.rglob("datapackage.json")
    return descriptor.parent
