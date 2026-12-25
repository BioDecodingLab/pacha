"""The problems that stop an export, each with its cause (UC-11 E3, E4, E6, E8).

An export meets two kinds of problem. The first shows before any file is built: a survey that
lists no contributors, a licence that GBIF does not accept, a password that a locked package needs.
``metadata_problems`` finds them from the request and the surveys, and changes nothing. The second
shows only when the export runs: a package that fails Camtrap DP, an exact coordinate that the
scan finds, a destination without room. ``LastRuns`` keeps what the last run of each request met on
this computer, so the coordinator reads the cause after the export stops (UC-11 E3.1, E6.1, E8.1).

A request that holds a password never stays in memory with it: the log keys a request by its
other fields, so a password lives no longer than the call that carries it (QA-0).
"""

import errno
import threading
from collections import OrderedDict
from collections.abc import Iterable, Sequence
from typing import Final

from pacha.publication.checks import Problem
from pacha.publication.descriptor import PUBLICATION_LICENCES
from pacha.publication.domain import checked_version
from pacha.publication.package import OrganisationChoices, marks_of
from pacha.publication.survey_reads import SurveyFacts
from pacha.shared_kernel.dtos import ExportProblem, ExportRequest
from pacha.shared_kernel.enumerations import ExportProblemKind, ExportPurpose
from pacha.shared_kernel.errors import InvalidInputError

_DESCRIPTOR: Final = "datapackage.json"
"""The file that holds the metadata, which a problem of the metadata names."""
_REMEMBERED: Final = 16
"""How many requests the log keeps, so a long session never grows it without end."""


def metadata_problems(
    request: ExportRequest, surveys: Sequence[SurveyFacts], choices: OrganisationChoices
) -> list[ExportProblem]:
    """Find what the request or its surveys lack, before any file is built (UC-11 E4, V1, D-385).

    Example: a request for publication with the data licence CC BY-SA 4.0 gives one problem of the
    kind LicenceNotAccepted, and a survey with no contributor gives one of the kind
    MetadataIncomplete that names the survey.

    Args:
        request: The export's request.
        surveys: The surveys that the scope reaches.
        choices: The organisation's signed choices, which decide whether people's files may go in.

    Returns:
        The problems of the request first, then those of each survey in the order given; empty
        when the metadata are complete and right.
    """
    found = [*_request_problems(request), *_choice_problems(request, choices)]
    for facts in surveys:
        found.extend(_survey_problems(facts))
    return found


def _incomplete(file: str | None, field: str, message: str) -> ExportProblem:
    return ExportProblem(
        kind=ExportProblemKind.METADATA_INCOMPLETE, file=file, field=field, message=message
    )


def _request_problems(request: ExportRequest) -> list[ExportProblem]:
    """Name the title, the licences and the version that the request lacks or gets wrong."""
    found = []
    if not request.title.strip():
        found.append(_incomplete(_DESCRIPTOR, "title", "the package has no title"))
    for field, licence in (
        ("data licence", request.data_licence),
        ("media licence", request.media_licence),
    ):
        if not licence.strip():
            found.append(_incomplete(_DESCRIPTOR, field, f"the package has no {field}"))
    publication = request.purpose is ExportPurpose.PUBLICATION
    data_licence = request.data_licence.strip()
    if publication and data_licence and data_licence not in PUBLICATION_LICENCES:
        accepted = ", ".join(sorted(PUBLICATION_LICENCES))
        found.append(
            ExportProblem(
                kind=ExportProblemKind.LICENCE_NOT_ACCEPTED,
                file=_DESCRIPTOR,
                field="data licence",
                message=f"{data_licence} is a licence that GBIF does not accept; use {accepted}",
            )
        )
    if publication and request.version is not None:
        try:
            checked_version(request.version)
        except InvalidInputError as error:
            found.append(_incomplete(_DESCRIPTOR, "version", str(error)))
    return found


def _choice_problems(request: ExportRequest, choices: OrganisationChoices) -> list[ExportProblem]:
    """Name the people's files that the organisation did not allow, and a missing password."""
    found = []
    if request.people_files and not choices.people_media:
        message = "the organisation has not allowed the files of media showing people"
        found.append(_incomplete(None, "people files", message))
    if marks_of(request) and not request.password:
        message = "a package with exact places or people's files needs a password to lock it"
        found.append(_incomplete(None, "password", message))
    return found


def _survey_problems(facts: SurveyFacts) -> list[ExportProblem]:
    """Name what one survey lacks, which only a coordinator sets in the survey (UC-35)."""
    found = []
    if facts.design is None:
        message = f"survey «{facts.name}» has no sampling design; set it in the survey"
        found.append(_incomplete(_DESCRIPTOR, "sampling design", message))
    if facts.contributors == 0:
        message = f"survey «{facts.name}» lists no contributors; add them in the survey"
        found.append(_incomplete(_DESCRIPTOR, "contributors", message))
    return found


def validation_problems(problems: Iterable[Problem]) -> list[ExportProblem]:
    """Turn the places where a package breaks Camtrap DP into problems of the export (UC-11 E3).

    Args:
        problems: What the validation found, as ``checks.validate_package`` gives them.

    Returns:
        One problem of the kind ValidationError for each, naming its file, its column and its cause.
    """
    return [_checked(problem, ExportProblemKind.VALIDATION_ERROR) for problem in problems]


def coordinate_problems(problems: Iterable[Problem]) -> list[ExportProblem]:
    """Turn the places where the scan found an exact coordinate into problems (UC-11 E8).

    Args:
        problems: What the scan found, as ``checks.scan_for_exact_coordinates`` gives them.

    Returns:
        One problem of the kind ExactCoordinateFound for each.
    """
    return [_checked(problem, ExportProblemKind.EXACT_COORDINATE_FOUND) for problem in problems]


def _checked(problem: Problem, kind: ExportProblemKind) -> ExportProblem:
    place = "" if problem.row is None else f"row {problem.row}"
    if problem.subject is not None:
        place = f"{place} ({problem.subject})" if place else problem.subject
    message = f"{place}: {problem.message}" if place else problem.message
    return ExportProblem(kind=kind, file=problem.file, field=problem.field, message=message)


def unsynchronised_problem() -> ExportProblem:
    """Say that a package for publication needs this computer synchronised (UC-11 E7.1).

    Returns:
        The problem of the kind CloudStoreUnreachable.
    """
    return ExportProblem(
        kind=ExportProblemKind.CLOUD_STORE_UNREACHABLE,
        file=None,
        field=None,
        message=(
            "a package for publication needs this computer synchronised with the cloud store"
            " at this moment"
        ),
    )


def stopped_problem(error: OSError | None) -> ExportProblem:
    """Say why an export stopped: the destination lacks room, or the work stopped (UC-11 E6).

    Args:
        error: The error that the destination raised, or None when the coordinator cancelled the
            export or PACHA closed.

    Returns:
        The problem: DestinationLacksRoom for an error of the kind «no space left», and
        ExportStopped for every other cause.
    """
    if error is None:
        message = "the export stopped before it finished; nothing was left at the destination"
        return ExportProblem(
            kind=ExportProblemKind.EXPORT_STOPPED, file=None, field=None, message=message
        )
    if error.errno == errno.ENOSPC:
        return ExportProblem(
            kind=ExportProblemKind.DESTINATION_LACKS_ROOM,
            file=None,
            field=None,
            message=f"the destination lacks room: {error.strerror or error}",
        )
    return ExportProblem(
        kind=ExportProblemKind.EXPORT_STOPPED,
        file=None,
        field=None,
        message=f"the export stopped because the destination failed: {error.strerror or error}",
    )


class LastRuns:
    """What the last run of each export request met on this computer, for the problems list.

    The export's thread notes a refusal or a failure, and the core's thread reads it, so a lock
    guards the log. A request that runs to its end clears its entry, since nothing then stops it.
    """

    def __init__(self) -> None:
        """Start with no run remembered."""
        self._lock = threading.Lock()
        self._found: OrderedDict[ExportRequest, tuple[ExportProblem, ...]] = OrderedDict()

    def note(self, request: ExportRequest, problems: Iterable[ExportProblem]) -> None:
        """Keep the problems that stopped the request's last run, in place of the earlier ones.

        Args:
            request: The export's request.
            problems: What stopped it; an empty list clears the entry.
        """
        kept = tuple(problems)
        key = _without_password(request)
        with self._lock:
            self._found.pop(key, None)
            if kept:
                self._found[key] = kept
                while len(self._found) > _REMEMBERED:
                    self._found.popitem(last=False)

    def of(self, request: ExportRequest) -> list[ExportProblem]:
        """Give the problems that stopped the request's last run on this computer.

        Args:
            request: The export's request.

        Returns:
            The problems; empty when the request never ran or its last run finished.
        """
        with self._lock:
            return list(self._found.get(_without_password(request), ()))


def _without_password(request: ExportRequest) -> ExportRequest:
    # The key drops the password, so no password stays in memory (QA-0).
    return request.model_copy(update={"password": None})  # nosec B105 # None clears the field.
