"""The files that a coordinator may ask for to analyse the data in R, each with its short script.

A request names one of three kinds of input: detection histories, capture histories with their
camera file, or the camtrapR tables. This module decides which files each kind makes, what each
file is called and which R script reads it (UC-11 V3.1, V3.2). It writes no file: the names, the
kinds and the scripts are the rows that the export's screen lists before the coordinator asks.

Every script names the evidence level of its file in its first comment, and the scripts of the
camtrapR tables say to run ``cameraOperation`` with ``hasProblems = TRUE``, so an R script counts
the same camera-nights as PACHA (UC-11 V3, D-982).
"""

import re
import unicodedata
from typing import Final

from pacha.shared_kernel.dtos import AnalysisInputFile, AnalysisInputsRequest
from pacha.shared_kernel.enumerations import AnalysisInputKind, AnalysisInputsChoice
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import SpeciesId
from pacha.shared_kernel.views import AnalysisFiles

_SPECIES_NAME: Final = "SELECT scientific_name FROM annotation.species WHERE id = ?"
_NOT_A_NAME: Final = re.compile(r"[^a-z0-9]+")
_REQUEST_INPUT: Final = "request"

_DETECTION_SCRIPT: Final = """\
# Evidence level: {level}. Detection history of {name}, one row per station.
library(unmarked)
history <- read.csv("{file}", row.names = 1)
frame <- unmarkedFrameOccu(y = as.matrix(history){covariates})
summary(frame)
"""
_COVARIATES_ARGUMENT: Final = ', siteCovs = read.csv("station-covariates.csv", row.names = 1)'
_STATION_SCRIPT: Final = """\
# Evidence level: {level}. One row per station, with the covariates that were asked for.
stations <- read.csv("{file}", row.names = 1)
str(stations)
"""
_CAPTURE_SCRIPT: Final = """\
# Evidence level: {level}. Capture history of {name} for secr, with the camera file.
library(secr)
captures <- read.capthist("{file}", "camera-file.csv", detector = "proximity")
summary(captures)
"""
_CAMERA_FILE_SCRIPT: Final = """\
# Evidence level: {level}. The cameras as secr reads them, one row per station.
cameras <- read.csv("{file}", row.names = 1)
str(cameras)
"""
_RECORD_SCRIPT: Final = """\
# Evidence level: {level}. The record table of camtrapR, one row per independent record.
records <- read.csv("{file}")
str(records)
"""
_CAMERA_TABLE_SCRIPT: Final = """\
# Evidence level: {level}. The camera table of camtrapR, with its problem periods.
# Run cameraOperation with hasProblems = TRUE, so R counts the camera-nights that PACHA counts.
cameras <- read.csv("{file}")
operation <- camtrapR::cameraOperation(cameras, stationCol = "Station", setupCol = "Setup",
  retrievalCol = "Retrieval", hasProblems = TRUE, dateFormat = "%Y-%m-%d")
"""
_OPERATION_SCRIPT: Final = """\
# Evidence level: {level}. The camera operation matrix, one row per station and one column per day.
operation <- read.csv("{file}", row.names = 1)
dim(operation)
"""


def files_for(request: AnalysisInputsRequest, name: str | None) -> list[AnalysisInputFile]:
    """List the files that a request for analysis inputs makes, each with its R script.

    Example: detection histories of «Tapirus pinchaque» with the covariate altitude make the
    detection history, which unmarked reads, and the table of the stations' covariates.

    Args:
        request: The request, whose kind picks the files and whose covariates add the table of
            stations.
        name: The scientific name of the request's species, or None for the camtrapR tables.

    Returns:
        The files in the order that the script reads them.

    Raises:
        InvalidInputError: When detection or capture histories are asked for without a species.
    """
    kind = request.kind
    if kind is AnalysisInputsChoice.CAMTRAP_R_TABLES:
        return [
            _file(
                request,
                "camtrapr-record-table.csv",
                AnalysisInputKind.CAMTRAP_R_RECORD_TABLE,
                _RECORD_SCRIPT,
            ),
            _file(
                request,
                "camtrapr-camera-table.csv",
                AnalysisInputKind.CAMERA_TABLE,
                _CAMERA_TABLE_SCRIPT,
            ),
            _file(
                request,
                "camtrapr-camera-operation-matrix.csv",
                AnalysisInputKind.CAMERA_OPERATION_MATRIX,
                _OPERATION_SCRIPT,
            ),
        ]
    if name is None:
        problem = "give the species of a detection history or a capture history"
        raise InvalidInputError(_REQUEST_INPUT, problem)
    # The name keeps letters and digits of the ASCII range, so the script's quoted file name can
    # hold nothing that R would read as code, and a name with no such character reads «species».
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    slug = _NOT_A_NAME.sub("-", plain.lower()).strip("-") or "species"
    if kind is AnalysisInputsChoice.DETECTION_HISTORIES:
        files = [
            _file(
                request,
                f"detection-history-{slug}.csv",
                AnalysisInputKind.DETECTION_HISTORY,
                _DETECTION_SCRIPT,
                name,
            ),
        ]
        if request.covariates:
            files.append(
                _file(
                    request,
                    "station-covariates.csv",
                    AnalysisInputKind.CAMERA_FILE,
                    _STATION_SCRIPT,
                )
            )
        return files
    return [
        _file(
            request,
            f"capture-history-{slug}.csv",
            AnalysisInputKind.CAPTURE_HISTORY,
            _CAPTURE_SCRIPT,
            name,
        ),
        _file(request, "camera-file.csv", AnalysisInputKind.CAMERA_FILE, _CAMERA_FILE_SCRIPT),
    ]


def species_name(files: AnalysisFiles, species: SpeciesId) -> str:
    """Read the scientific name of a species from Annotation's file.

    Args:
        files: The modules' files; Annotation's holds the species.
        species: The species.

    Returns:
        Its scientific name.

    Raises:
        UnknownIdentifierError: When Annotation's file holds no species of that identifier.
    """
    with files.reading() as connection:
        rows = connection.execute(_SPECIES_NAME, [str(species)]).fetchall()
    if not rows:
        message = f"no species has the identifier {species}"
        raise UnknownIdentifierError(message)
    return str(rows[0][0])


def _file(
    request: AnalysisInputsRequest,
    file_name: str,
    kind: AnalysisInputKind,
    script: str,
    name: str = "",
) -> AnalysisInputFile:
    """Make one file's row, with the script of its kind filled in for this request."""
    covariates = _COVARIATES_ARGUMENT if request.covariates else ""
    return AnalysisInputFile(
        name=file_name,
        kind=kind,
        evidence_level=request.evidence_level,
        script=script.format(
            level=request.evidence_level.value, name=name, file=file_name, covariates=covariates
        ),
    )
