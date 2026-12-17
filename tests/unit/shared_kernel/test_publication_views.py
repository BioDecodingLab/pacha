"""Tests of the two views that an export reads before it reads the files (UC-11 main.1, main.2).

``DeploymentView.sampling_designs_of`` groups the surveys that the export's scope reaches by their
sampling design, and ``FieldView.observation_tags`` names the fields that Camtrap DP has no column
for. Each test arranges rows in the owner's real SQLite file (D-766, D-360, D-1038).
"""

import datetime as dt
import uuid

from pacha.shared_kernel.dtos import ExportRequest, ExportScope
from pacha.shared_kernel.enumerations import (
    EvidenceLevel,
    ExportPurpose,
    FieldReaders,
    FieldState,
    MediaContent,
    SamplingDesign,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import DeploymentId, ObservationFieldId, SurveyId
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import DeploymentView, FieldView
from tests.support.module_files import ModuleFiles

A, B, C, D, E = (uuid.UUID(int=number) for number in (1, 2, 3, 4, 5))
D1, D2 = uuid.UUID(int=11), uuid.UUID(int=12)
SIMPLE, TARGETED = SamplingDesign.SIMPLE_RANDOM, SamplingDesign.TARGETED
DAYS = Interval(dt.date(2025, 3, 1), dt.date(2025, 3, 31))


def _survey(
    files: ModuleFiles,
    survey: uuid.UUID,
    design: SamplingDesign | None,
    *deployments: uuid.UUID,
    deleted: bool = False,
) -> None:
    files.arrange(
        Module.FIELD_REGISTER,
        "survey",
        {
            "id": survey,
            "sampling_design": design,
            "period": DAYS,
            "deleted_at": dt.datetime(2025, 4, 1, tzinfo=dt.UTC) if deleted else None,
        },
    )
    for deployment in deployments:
        files.arrange(
            Module.FIELD_REGISTER,
            "survey_deployments",
            {"survey": survey, "deployment": deployment},
        )


def _scope(surveys: set[uuid.UUID], deployments: set[uuid.UUID]) -> ExportScope:
    return ExportScope(
        surveys=frozenset(SurveyId(survey) for survey in surveys),
        deployments=frozenset(DeploymentId(deployment) for deployment in deployments),
        period=None,
    )


def _designs(files: ModuleFiles, scope: ExportScope) -> dict[SamplingDesign, set[uuid.UUID]]:
    view = DeploymentView(files.owner_file(Module.FIELD_REGISTER))
    return {design: set(surveys) for design, surveys in view.sampling_designs_of(scope).items()}


def test_the_chosen_surveys_group_by_their_sampling_design(module_files: ModuleFiles) -> None:
    _survey(module_files, A, SIMPLE, D1)
    _survey(module_files, B, SIMPLE, D2)
    _survey(module_files, C, TARGETED, D2)

    designs = _designs(module_files, _scope({A, B, C}, set()))

    assert designs == {SIMPLE: {A, B}, TARGETED: {C}}


def test_the_designs_come_in_the_order_of_their_names(module_files: ModuleFiles) -> None:
    # The survey of the targeted design comes first in the file, so the view must sort the designs.
    _survey(module_files, A, TARGETED, D1)
    _survey(module_files, B, SIMPLE, D2)
    view = DeploymentView(module_files.owner_file(Module.FIELD_REGISTER))

    designs = view.sampling_designs_of(_scope({A, B}, set()))

    assert list(designs) == [SIMPLE, TARGETED]


def test_a_survey_that_the_scope_does_not_choose_stays_out(module_files: ModuleFiles) -> None:
    _survey(module_files, A, SIMPLE, D1)
    _survey(module_files, B, TARGETED, D2)

    assert _designs(module_files, _scope({A}, set())) == {SIMPLE: {A}}


def test_a_survey_that_holds_a_chosen_deployment_is_reached_without_being_chosen(
    module_files: ModuleFiles,
) -> None:
    _survey(module_files, A, SIMPLE, D1)
    _survey(module_files, B, TARGETED, D1, D2)
    _survey(module_files, C, SamplingDesign.SYSTEMATIC_RANDOM, D2)

    designs = _designs(module_files, _scope(set(), {D1}))

    assert designs == {SIMPLE: {A}, TARGETED: {B}}


def test_a_survey_that_the_scope_chose_and_that_holds_a_chosen_deployment_counts_once(
    module_files: ModuleFiles,
) -> None:
    _survey(module_files, A, SIMPLE, D1)

    assert _designs(module_files, _scope({A}, {D1})) == {SIMPLE: {A}}


def test_a_deleted_survey_and_a_survey_with_no_design_stay_out(module_files: ModuleFiles) -> None:
    # A survey with no design is a gap that the check of the metadata names (UC-11 E4).
    _survey(module_files, A, SIMPLE, D1)
    _survey(module_files, B, TARGETED, D1, deleted=True)
    _survey(module_files, C, None, D1)

    assert _designs(module_files, _scope({A, B, C}, set())) == {SIMPLE: {A}}


def test_a_scope_that_chooses_nothing_reaches_no_design(module_files: ModuleFiles) -> None:
    _survey(module_files, A, SIMPLE, D1)

    assert _designs(module_files, _scope(set(), set())) == {}


def _request() -> ExportRequest:
    return ExportRequest(
        scope=_scope(set(), set()),
        evidence_level=EvidenceLevel.FINAL_FIELDS,
        media_content=MediaContent.REFERENCES_ONLY,
        people_files=False,
        exact_places=False,
        password=None,
        title="Monitoreo 2025",
        data_licence="CC BY 4.0",
        media_licence="CC BY-NC 4.0",
        destination="exports",
        purpose=ExportPurpose.INTERNAL,
        earlier_package=None,
        version=None,
    )


def _field(
    files: ModuleFiles,
    field: uuid.UUID,
    *,
    standard: bool,
    readers: FieldReaders = FieldReaders.EVERY_MEMBER,
    state: FieldState | None = FieldState.FINAL,
) -> None:
    files.arrange(
        Module.ANNOTATION,
        "observation_field",
        {
            "id": field,
            "has_standard_column": standard,
            "readers": readers,
        },
    )
    if state is not None:
        files.arrange(Module.ANNOTATION, "field_of_a_sequence", {"field": field, "state": state})


def _tags(files: ModuleFiles) -> set[ObservationFieldId]:
    return set(FieldView(files.owner_file(Module.ANNOTATION)).observation_tags(_request()))


def test_a_field_with_no_standard_column_that_someone_answered_is_a_tag(
    module_files: ModuleFiles,
) -> None:
    _field(module_files, D, standard=False, state=FieldState.OPEN)
    _field(module_files, E, standard=False)

    assert _tags(module_files) == {ObservationFieldId(D), ObservationFieldId(E)}


def test_a_field_with_a_standard_column_is_no_tag(module_files: ModuleFiles) -> None:
    _field(module_files, A, standard=True)

    assert _tags(module_files) == set()


def test_a_restricted_field_stays_out_of_every_package(module_files: ModuleFiles) -> None:
    _field(module_files, A, standard=False, readers=FieldReaders.COORDINATORS_ONLY)
    _field(
        module_files,
        B,
        standard=False,
        readers=FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS,
    )

    assert _tags(module_files) == set()


def test_a_field_that_nobody_began_to_answer_is_no_tag(module_files: ModuleFiles) -> None:
    _field(module_files, A, standard=False, state=None)
    _field(module_files, B, standard=False, state=FieldState.UNANNOTATED)

    assert _tags(module_files) == set()


def test_a_field_that_many_sequences_hold_is_named_once(module_files: ModuleFiles) -> None:
    _field(module_files, A, standard=False)
    module_files.arrange(
        Module.ANNOTATION, "field_of_a_sequence", {"field": A, "state": FieldState.FINAL}
    )

    assert _tags(module_files) == {ObservationFieldId(A)}
