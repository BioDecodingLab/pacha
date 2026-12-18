"""What an export's check of the metadata reads about the surveys of its scope (UC-11 E4).

A package names its surveys' contributors and holds one sampling design, and both come from the
survey, which only a coordinator sets in the Field register (UC-35). The check reads them to
name what a survey still lacks, so the coordinator can set it before exporting again. One fixed
statement reads the Field register's file through DuckDB, with the scope's identifiers as lists
(D-1050, D-1057).
"""

from dataclasses import dataclass
from typing import Final
from uuid import UUID

from pacha.shared_kernel.dtos import ExportScope
from pacha.shared_kernel.enumerations import SamplingDesign
from pacha.shared_kernel.identifiers import SurveyId
from pacha.shared_kernel.views import AnalysisFiles

# A survey is reached by its own identifier or by a deployment that the scope chose and that it
# holds, as the export's reads reach it (UC-11 main.1, D-761). A contributor counts while nobody
# removed it, whether it carries a typed name or stands for a member (D-228, D-762).
_SURVEYS: Final = """
SELECT s.id, s.name, s.sampling_design,
  (SELECT count(*) FROM field_register.contributor c
   WHERE c.survey = s.id AND c.removed_at IS NULL) AS contributors
FROM field_register.survey s
WHERE s.deleted_at IS NULL AND (list_contains(?::VARCHAR[], s.id) OR s.id IN (
  SELECT sd.survey FROM field_register.survey_deployments sd
  WHERE list_contains(?::VARCHAR[], sd.deployment)))
ORDER BY s.name, s.id
"""


@dataclass(frozen=True, slots=True)
class SurveyFacts:
    """What the check of the metadata needs to know about one survey of the scope.

    Attributes:
        survey: The survey.
        name: The survey's name, which the check names when it lacks something.
        design: The survey's sampling design, or None while it has none.
        contributors: How many contributors the survey lists.
    """

    survey: SurveyId
    name: str
    design: SamplingDesign | None
    contributors: int


def read_surveys(files: AnalysisFiles, scope: ExportScope) -> list[SurveyFacts]:
    """Read the surveys that an export's scope reaches, with the facts that its check needs.

    Args:
        files: The modules' files; the Field register's holds the surveys.
        scope: The surveys and deployments that the coordinator chose.

    Returns:
        The surveys in the alphabetical order of their names; a deleted survey stays out.
    """
    with files.reading() as connection:
        rows = connection.execute(
            _SURVEYS,
            [
                [str(survey) for survey in scope.surveys],
                [str(deployment) for deployment in scope.deployments],
            ],
        ).fetchall()
    return [
        SurveyFacts(
            survey=SurveyId(UUID(str(survey))),
            name=str(name),
            design=None if design is None else SamplingDesign(str(design)),
            contributors=int(count),
        )
        for survey, name, design, count in rows
    ]
