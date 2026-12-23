"""The main journey of D-1071 on five computers, each a running core of its own.

The founder's computer, ``office``, founds an invented organisation, registers a camera's visit,
imports an invented card, cuts it into a batch and exports the package. Three annotators and one
expert each sign up on a computer of their own. Every act goes through the local API, and every
record travels through the shared folder with two notary stamps, so the test writes no record
itself (UC-10, UC-14, UC-01, UC-02, UC-16, UC-11, D-1047). At the end, the test compares what the
record files derive on every computer (QA-4).
"""

import csv
import datetime as dt
import hashlib
import time
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import frictionless

from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.media.domain import CardMedium
from pacha.shared_kernel import dtos, enumerations
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    MediaId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    SequenceId,
    SurveyId,
    TrackId,
)
from pacha.shared_kernel.records import new_record_id
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.views import OwnerFile
from pacha.synchronisation.domain import folder_name_of
from tests.support.field_register import camera_details, new_deployment, new_visit
from tests.support.journey_core import PLACE_NAME
from tests.support.media_world import jpeg, plain_confirmation
from tests.support.network_drive import PASSWORD
from tests.support.running_cores import Computer, Computers, playing

_ORGANISATION: Final = "Ridge Trust"
_ANNOTATORS: Final = {"nadia": "Nadia Invented", "iker": "Iker Invented", "teo": "Teo Invented"}
_EXPERT: Final = {"olga": "Olga Invented"}

_NOTARY_LISTINGS: Final = 20
"""A core rests a listed notary for 15 s after it asks it, and this journey sends files faster."""

_CARD: Final = "ST22_R1"
_BURSTS: Final = (0, 10, 30)
"""The minutes of the card's three bursts, far enough apart to give three sequences."""

_PHOTOS: Final = 6
"""The photos of the card, two in each burst."""

_PATIENCE: Final = 60.0
"""The seconds that the test waits at most for the photos of a batch (D-1119)."""

_ANIMAL: Final = "animal"
_HUMAN: Final = "human"
_DOUBT: Final = "Una persona o un animal"
"""The doubt that flags a field for the expert's review (UC-01 V3)."""


@dataclass(frozen=True, slots=True)
class _Member:
    """A person of the organisation, at their own computer."""

    computer: Computer
    person: PersonId

    def call(self, operation: str, **arguments: object) -> object:
        """Call an operation on this person's computer."""
        return self.computer.call(operation, **arguments)

    def synchronise(self) -> None:
        """Send this computer's waiting records and receive the others' (UC-10)."""
        self.call(
            "synchronise",
            member=self.person,
            trigger=enumerations.SynchronisationTrigger.CONNECTION_RETURNED,
            scope=enumerations.SynchronisationScope.RECORDS_AND_MEDIA,
        )


@dataclass(frozen=True, slots=True)
class _Field:
    """The observation field that the journey answers, with its values by Camtrap DP term."""

    field: ObservationFieldId
    values: Mapping[str, str]

    def chosen(self, term: str) -> dtos.FieldAnswer:
        """Give the answer of a value that the annotator chose."""
        return self._answer(enumerations.AnswerKind.VALUE, self.values[term], doubt=None)

    def unsure(self) -> dtos.FieldAnswer:
        """Give the answer «Unknown» with its doubt, which flags the field (UC-01 V3)."""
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


def test_five_computers_run_the_main_journey_and_derive_the_same_state(
    tmp_path: Path, duckdb_extensions: Path
) -> None:
    # The export reads through DuckDB's sqlite extension, which the office's data folder holds.
    office_data = tmp_path / "office"
    office_data.mkdir()
    (office_data / "duckdb-extensions").symlink_to(duckdb_extensions)

    with playing(tmp_path, listings=_NOTARY_LISTINGS) as computers:
        founder = _found_the_organisation(computers)
        members = _sign_up_the_members(computers, founder, tmp_path)
        survey = _register_a_visit(founder)
        photos = _import_the_card(founder, tmp_path / "cards" / _CARD)
        field = _observation_type(founder)
        _cut_one_batch(founder, survey, field, enumerations.BatchKind.ANNOTATION)
        founder.synchronise()
        _open_the_uploaded_photos(founder, [members["nadia"], members["olga"]], photos)
        _annotate([members[name] for name in _ANNOTATORS], field)
        founder.synchronise()
        _cut_one_batch(founder, survey, field, enumerations.BatchKind.REVIEW)
        founder.synchronise()
        doubtful = _review_the_doubtful_field(members["olga"], field.values[_ANIMAL])
        _converge(founder, list(members.values()))

        assert _state_of(members["olga"], doubtful) is enumerations.FieldState.FINAL
        _read_the_survey_to_export(founder, survey)
        package = _export_the_survey(founder, survey, tmp_path / "export")
        _check_package(package)
        _converge(founder, list(members.values()))
        assert _differing_from(founder, members.values()) == []


def _annotate(annotators: Sequence[_Member], field: _Field) -> None:
    """Let the three annotators take the batch and answer its three sequences (UC-01, UC-02).

    The first sequence gets three equal answers, the second a flagged «Unknown» and the third a
    split of two against one, so the rule makes the fields Final, doubtful and Open (TC-12).
    """
    animal = field.chosen(_ANIMAL)
    given = (
        (animal, animal, animal),
        (animal, field.unsure(), animal),
        (animal, animal, field.chosen(_HUMAN)),
    )
    for annotator, answers in zip(annotators, given, strict=True):
        _answer_the_batch(annotator, answers)


def _check_package(package: Path) -> None:
    """Validate the Camtrap DP package and read the observations that it holds (UC-11, QA-7)."""
    report = frictionless.validate(package / "datapackage.json")
    assert report.valid, report.flatten(["message"])
    with (package / "observations.csv").open(encoding="utf-8", newline="") as rows:
        observations = [row["observationType"] for row in csv.DictReader(rows)]
    # The third sequence's field stayed Open, so an export of Final fields leaves it out.
    assert observations == [_ANIMAL, _ANIMAL]


def _differing_from(founder: _Member, members: Iterable[_Member]) -> list[str]:
    """Name each module's file that differs from the founder's in what records give (QA-4)."""
    return [
        f"{member.computer.name}: {module.value}"
        for member in members
        for module in Module
        if member.computer.derived_digest_of(module) != founder.computer.derived_digest_of(module)
    ]


def _found_the_organisation(computers: Computers) -> _Member:
    """Found the organisation on the network drive and send its founding record (UC-44 V1)."""
    office = computers.start("office")
    access = dtos.StorageAccess(
        storage=enumerations.StorageKind.NETWORK_DRIVE,
        client=None,
        account=None,
        login=dtos.NetworkDriveLogin(user_name="oficina", password=PASSWORD),
    )
    places = office.call("list_storage_places", access=access)
    assert isinstance(places, list)
    place = next(found.place for found in places if Path(found.name).name == PLACE_NAME)
    office.call(
        "found_organisation",
        founder=access,
        place=place,
        details=dtos.FoundingDetails(
            organisation_name=_ORGANISATION,
            full_name="Greta Invented",
            display_name="Greta I.",
            contact="greta@example.org",
        ),
    )
    signed_in = office.call("get_signed_in_person")
    assert isinstance(signed_in, dtos.SignedInPerson)
    founder = _Member(office, signed_in.person)
    founder.synchronise()
    return founder


def _sign_up_the_members(
    computers: Computers, founder: _Member, folder: Path
) -> dict[str, _Member]:
    """Sign up each member on a computer of their own and give each a role (UC-44, UC-36)."""
    drive_folder = folder / "drive" / PLACE_NAME / folder_name_of(_ORGANISATION)
    members = {
        name: _sign_up(computers.start(name), full_name, drive_folder)
        for name, full_name in {**_ANNOTATORS, **_EXPERT}.items()
    }
    founder.synchronise()
    office = founder.call("get_signed_in_person")
    assert isinstance(office, dtos.SignedInPerson)
    for member in members.values():
        signed_in = member.call("get_signed_in_person")
        assert isinstance(signed_in, dtos.SignedInPerson)
        founder.call(
            "countersign_key_registration",
            coordinator_computer=office.this_computer,
            computer_key=signed_in.this_computer,
        )
    founder.synchronise()
    for name, member in members.items():
        role = enumerations.Role.EXPERT if name in _EXPERT else enumerations.Role.ANNOTATOR
        founder.call(
            "update_person",
            coordinator=founder.person,
            person=member.person,
            changes=dtos.PersonChanges(
                roles_to_grant=(
                    dtos.RoleGrantData(
                        role=role,
                        ends_on=None,
                        specialty=frozenset(),
                        escalation_days=None,
                        review_batch_days=None,
                    ),
                ),
                roles_to_remove=frozenset(),
                specialty=None,
                status=None,
            ),
        )
    founder.synchronise()
    for name, member in members.items():
        member.synchronise()
        signed_in = member.call("get_signed_in_person")
        assert isinstance(signed_in, dtos.SignedInPerson)
        assert signed_in.roles == {
            enumerations.Role.EXPERT if name in _EXPERT else enumerations.Role.ANNOTATOR
        }
    return members


def _sign_up(computer: Computer, full_name: str, drive_folder: Path) -> _Member:
    """Sign a person up with the folder of the organisation on the drive (UC-44 V4)."""
    found = computer.call("get_organisation_in_folder", drive_folder=drive_folder.as_posix())
    assert isinstance(found, dtos.OrganisationFound)
    computer.call(
        "sign_up",
        storage_account=None,
        request=dtos.SignUpRequest(
            organisation=found.organisation,
            full_name=full_name,
            display_name=f"{full_name.split(maxsplit=1)[0]} I.",
            language=enumerations.InterfaceLanguage.SPANISH,
            commitment_accepted=True,
            credentials=None,
        ),
    )
    signed_in = computer.call("get_signed_in_person")
    assert isinstance(signed_in, dtos.SignedInPerson)
    return _Member(computer, signed_in.person)


def _register_a_visit(founder: _Member) -> SurveyId:
    """Register a survey, a camera, its deployment and the visit that brought its card (UC-13)."""
    today = dt.datetime.now(dt.UTC).replace(hour=15, minute=0, second=0, microsecond=0)
    boss = founder.person
    founder.call(
        "create_survey",
        coordinator=boss,
        survey=dtos.SurveyData(
            name="Invented river survey",
            period=dtos.Period(start=(today - dt.timedelta(days=365)).date(), end=today.date()),
            design=enumerations.SamplingDesign.SYSTEMATIC_RANDOM,
            contributors=(
                dtos.ContributorEntry(
                    member=None,
                    typed_name=_ORGANISATION,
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
    founder.call(
        "create_deployment",
        coordinator=boss,
        new_deployment=new_deployment(
            cameras[0].camera, frozenset({survey}), start=today - dt.timedelta(days=30)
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
            enumerations.VisitAction.RETRIEVAL, today - dt.timedelta(days=2), card_out=None
        ),
    )
    return survey


def _import_the_card(founder: _Member, card: Path) -> dict[MediaId, bytes]:
    """Write an invented card of three bursts, import it, and give each photo's bytes (UC-14)."""
    (card / "DCIM").mkdir(parents=True)
    first = dt.datetime.now(dt.UTC).replace(hour=10, minute=0, second=0, microsecond=0)
    first -= dt.timedelta(days=10)
    photos: dict[MediaId, bytes] = {}
    for minutes in _BURSTS:
        for second in (0, 10):
            photo = jpeg(first + dt.timedelta(minutes=minutes, seconds=second))
            photos[CardMedium.id_of(Fingerprint(hashlib.sha256(photo).hexdigest()))] = photo
            (card / "DCIM" / f"IMG_{len(photos):04}.JPG").write_bytes(photo)
    deployments = founder.call(
        "list_deployments",
        member=founder.person,
        filter=dtos.DeploymentFilter(
            survey=None, camera=None, state=None, period=None, purposes=frozenset()
        ),
    )
    assert isinstance(deployments, list)
    preview = founder.call(
        "get_card_import_preview",
        coordinator=founder.person,
        request=dtos.CardImportRequest(
            card_folder=str(card),
            grouping_interval=None,
            time_lapse=False,
            folder_station=None,
            deployment=deployments[0].deployment,
            excluded_files=frozenset(),
            file_placements=(),
            control_photo_times=(),
            arrival_photo_answers=(),
        ),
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
        card_label=_CARD,
        visit=preview.visit.visit,
    )
    assert isinstance(imported, dtos.CardImportResult)
    assert (imported.media_recorded, imported.media_copied, imported.sequence_count) == (6, 6, 3)
    assert imported.unverified_files == ()
    return photos


def _open_the_uploaded_photos(
    founder: _Member, readers: Sequence[_Member], photos: Mapping[MediaId, bytes]
) -> None:
    """Open every photo of the card on computers that never held it (UC-02 E1.1, UC-16 E1.1).

    No reader took the batch yet, so no local store holds a copy, and each photo comes from the
    place in the shared folder where the founder's upload put it (D-227).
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


def _observation_type(founder: _Member) -> _Field:
    """Read the default field «Tipo de observación» and its values from the founder's file.

    ``list_observation_fields`` and ``get_observation_field_by_name`` answer 501 until their
    task builds them, and no built operation names a field to a coordinator. The journey reads
    the two identifiers through the module's read-only view and writes nothing.
    """
    annotation = OwnerFile.of(founder.computer.folder, Module.ANNOTATION)
    ((field,),) = annotation.rows(
        "SELECT id FROM observation_field WHERE camtrap_column = 'observationType'"
    )
    values = annotation.rows("SELECT camtrap_term, id FROM field_value WHERE field = ?", (field,))
    return _Field(
        ObservationFieldId(uuid.UUID(str(field))),
        {str(term): str(value) for term, value in values},
    )


def _cut_one_batch(
    founder: _Member, survey: SurveyId, field: _Field, kind: enumerations.BatchKind
) -> None:
    """Cut the survey's sequences into one batch to annotate or to review (UC-06)."""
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


def _answer_the_batch(annotator: _Member, answers: Sequence[dtos.FieldAnswer]) -> None:
    """Take the offered batch and answer each of its sequences in the order shown (UC-01, UC-02)."""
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
    assignment = _assignment_of(annotator, enumerations.AssignmentKind.ANNOTATION)
    for place, answer in enumerate(answers):
        shown = annotator.call(
            "get_next_sequence", annotator=annotator.person, assignment=assignment
        )
        assert isinstance(shown, dtos.SequenceToAnswer)
        sequence = shown.sequence
        assert sequence is not None
        track = _track_of(annotator, sequence, shown)
        annotator.call(
            "record_sequence_answers",
            annotator=annotator.person,
            assignment=assignment,
            sequence=sequence,
            answer=dtos.SequenceAnswer(
                sequence=sequence,
                track_answers=(
                    dtos.TrackAnswer(track=track, field_answers=(answer,), behaviour_spans=()),
                ),
                blank=False,
                marked_camera_setup=False,
                raised_counts=(),
                comment=None,
                time_on_screen=dt.timedelta(seconds=4),
                second_look_confirmed=False,
            ),
        )
        left = annotator.call(
            "count_sequences_left", holder=annotator.person, assignment=assignment
        )
        assert left == len(answers) - place - 1
    annotator.synchronise()


def _wait_for_the_photos(annotator: _Member) -> None:
    """Wait until the annotator's local store holds every photo of the card."""
    store = annotator.computer.folder / MEDIA_STORE_FOLDER
    deadline = time.monotonic() + _PATIENCE
    while sum(1 for path in store.rglob("*") if path.is_file()) < _PHOTOS:
        assert time.monotonic() < deadline, "the photos of the batch did not arrive"
        time.sleep(0.05)


def _track_of(annotator: _Member, sequence: SequenceId, shown: dtos.SequenceToAnswer) -> TrackId:
    """Give the sequence's animal, placing its box when no one has yet (UC-01 main.3)."""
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


def _assignment_of(member: _Member, kind: enumerations.AssignmentKind) -> AssignmentId:
    """Give the assignment that the member holds open."""
    view = member.call("get_open_assignment", holder=member.person, kind=kind)
    assert isinstance(view, dtos.AssignmentSummary)
    return view.assignment


def _review_the_doubtful_field(expert: _Member, value: str) -> FieldOfASequenceId:
    """Take the review batch and answer its doubtful field (UC-16)."""
    expert.synchronise()
    offers = expert.call(
        "list_offered_review_batches", expert=expert.person, local_media_only=False
    )
    assert isinstance(offers, list)
    expert.call("take_batch", holder=expert.person, batch=offers[0].batch)
    assignment = _assignment_of(expert, enumerations.AssignmentKind.REVIEW)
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
        answer=dtos.Answer(
            kind=enumerations.AnswerKind.VALUE,
            value=value,
            rank=None,
            count=None,
            comment=None,
            tracks=(),
        ),
    )
    expert.synchronise()
    return flagged.field


def _converge(founder: _Member, members: Sequence[_Member]) -> None:
    """Exchange until each computer holds every record that it may read (UC-10).

    The first round brings each member's records to the founder's computer, and the second
    brings every computer the records and stamps that the first round sent.
    """
    for _ in range(2):
        founder.synchronise()
        for member in members:
            member.synchronise()


def _state_of(member: _Member, field: FieldOfASequenceId) -> enumerations.FieldState:
    """Read the state of a field that the expert answered, on the expert's computer (UC-16)."""
    view = member.call("get_answered_field", member=member.person, field_of_a_sequence=field)
    assert isinstance(view, dtos.AnsweredFieldView)
    return view.outcome.state


def _read_the_survey_to_export(founder: _Member, survey: SurveyId) -> None:
    """Read the contributors and the design that the export form shows (UC-11 main.1)."""
    detail = founder.call("get_survey", member=founder.person, survey=survey)
    assert isinstance(detail, dtos.SurveyDetail)
    assert [contributor.name for contributor in detail.contributors] == [_ORGANISATION]
    assert detail.design is enumerations.SamplingDesign.SYSTEMATIC_RANDOM
    # The annotators answered the observation type alone, so no Final field names a species.
    assert detail.species == ()


def _export_the_survey(founder: _Member, survey: SurveyId, destination: Path) -> Path:
    """Export the survey's Final fields as a Camtrap DP package for publication (UC-11)."""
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
