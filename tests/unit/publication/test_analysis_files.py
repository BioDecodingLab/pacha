"""Tests of the files that a request for analysis inputs makes, each with its short R script."""

import pytest

from pacha.publication.analysis_files import files_for
from pacha.shared_kernel.dtos import AnalysisInputsRequest, ExportScope
from pacha.shared_kernel.enumerations import (
    AnalysisInputKind,
    AnalysisInputsChoice,
    Covariate,
    EvidenceLevel,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import SpeciesId, SurveyId
from tests.support.package_sources import SURVEY

_SPECIES = SpeciesId(SURVEY)


def _asked(kind: AnalysisInputsChoice, **changes: object) -> AnalysisInputsRequest:
    fields: dict[str, object] = {
        "scope": ExportScope(
            surveys=frozenset({SurveyId(SURVEY)}), deployments=frozenset(), period=None
        ),
        "evidence_level": EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS,
        "kind": kind,
        "species": _SPECIES,
        "occasion_length": 7,
        "covariates": frozenset(),
        "exact_places": False,
        "password": None,
        "destination": "exports",
    }
    return AnalysisInputsRequest.model_validate(fields | changes)


def test_detection_histories_make_one_file_that_unmarked_reads() -> None:
    (history,) = files_for(_asked(AnalysisInputsChoice.DETECTION_HISTORIES), "Tapirus pinchaque")

    assert history.name == "detection-history-tapirus-pinchaque.csv"
    assert history.kind is AnalysisInputKind.DETECTION_HISTORY
    assert history.evidence_level is EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS
    assert "library(unmarked)" in history.script
    assert "Final fields and expert answers" in history.script
    assert "station-covariates" not in history.script


def test_covariates_add_the_table_of_the_stations_and_the_script_reads_it() -> None:
    asked = _asked(
        AnalysisInputsChoice.DETECTION_HISTORIES, covariates=frozenset({Covariate.ALTITUDE})
    )

    history, stations = files_for(asked, "Tapirus pinchaque")

    assert stations.name == "station-covariates.csv"
    assert 'siteCovs = read.csv("station-covariates.csv"' in history.script


def test_capture_histories_come_with_the_camera_file_that_secr_reads() -> None:
    asked = _asked(AnalysisInputsChoice.CAPTURE_HISTORIES_WITH_CAMERA_FILE)

    history, cameras = files_for(asked, "Andean bear")

    assert (history.kind, history.name) == (
        AnalysisInputKind.CAPTURE_HISTORY,
        "capture-history-andean-bear.csv",
    )
    assert cameras.kind is AnalysisInputKind.CAMERA_FILE
    assert 'read.capthist("capture-history-andean-bear.csv", "camera-file.csv"' in history.script


def test_the_camtrapr_tables_say_to_run_the_camera_operation_with_problems() -> None:
    asked = _asked(AnalysisInputsChoice.CAMTRAP_R_TABLES, species=None)

    records, cameras, operation = files_for(asked, None)

    assert records.kind is AnalysisInputKind.CAMTRAP_R_RECORD_TABLE
    assert cameras.kind is AnalysisInputKind.CAMERA_TABLE
    assert operation.kind is AnalysisInputKind.CAMERA_OPERATION_MATRIX
    assert 'hasProblems = TRUE, dateFormat = "%Y-%m-%d")' in cameras.script


@pytest.mark.parametrize(
    ("species", "slug"),
    [
        ("Ñandú; rm -rf / 2", "nandu-rm-rf-2"),
        ("Panthera onca (ssp.)", "panthera-onca-ssp"),
        ("(Panthera onca) ssp.", "panthera-onca-ssp"),
    ],
    ids=["a command", "a closing mark at the end", "an opening mark at the start"],
)
def test_the_name_of_a_file_keeps_only_letters_and_digits_of_the_species(
    species: str, slug: str
) -> None:
    (history,) = files_for(_asked(AnalysisInputsChoice.DETECTION_HISTORIES), species)

    assert history.name == f"detection-history-{slug}.csv"


def test_a_species_name_without_an_ascii_letter_gives_the_name_species() -> None:
    (history,) = files_for(_asked(AnalysisInputsChoice.DETECTION_HISTORIES), "雪豹")

    assert history.name == "detection-history-species.csv"


@pytest.mark.parametrize(
    "kind",
    [
        AnalysisInputsChoice.DETECTION_HISTORIES,
        AnalysisInputsChoice.CAPTURE_HISTORIES_WITH_CAMERA_FILE,
    ],
)
def test_a_history_without_a_species_is_refused(kind: AnalysisInputsChoice) -> None:
    with pytest.raises(InvalidInputError, match="species"):
        files_for(_asked(kind, species=None), None)
