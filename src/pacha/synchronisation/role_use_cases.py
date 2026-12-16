"""The use cases that each role may start, as list_role_permissions shows them (D-190, D-606).

The role matrix of pacha.synchronisation.role_matrix judges each operation, while a coordinator
reads the same rule by use case (UC-36 V5). Each line below comes from the actors of an approved
use case. A role that the actors limit to part of a use case carries the key of that part, which
the window words in the person's language. UC-44 and UC-46 stay out, since a person starts them
before she holds a role.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.dtos import RolePermissions, UseCaseAllowance
from pacha.shared_kernel.enumerations import Role
from pacha.synchronisation.domain import ROLE_FOLDERS

REVIEW_BATCH: Final = "review_batch"
"""UC-01 and UC-05: the expert takes or hands back review batches only."""

NAMED_REVIEW_BATCH: Final = "named_review_batch"
"""UC-05: the specialist hands back a review batch that names her."""

SURVEY_DESIGN: Final = "survey_design"
"""UC-35: the expert changes only a survey's design (D-606)."""

SURVEYS_WITH_DEPLOYMENTS: Final = "surveys_with_deployments"
"""UC-35: the specialist consults surveys with their deployments (D-672)."""

SURVEYS_WITHOUT_DEPLOYMENTS: Final = "surveys_without_deployments"
"""UC-35: the annotator and the ML practitioner consult surveys without deployments (D-791)."""

OWN_RECORD: Final = "own_record"
"""UC-36 V6 and V8: any person disconnects her own computers and chooses her language."""

OWN_FLAG_DOUBT: Final = "own_flag_doubt"
"""UC-45: the annotator writes the doubt of her own flag and reads the answers once Final."""


def _whole(*use_cases: str) -> tuple[UseCaseAllowance, ...]:
    """Allow each use case whole, with no part."""
    return tuple(UseCaseAllowance(use_case=use_case, part=None) for use_case in use_cases)


def _part(use_case: str, part: str) -> UseCaseAllowance:
    """Allow one part of a use case."""
    return UseCaseAllowance(use_case=use_case, part=part)


ROLE_USE_CASES: Final[Mapping[Role, tuple[UseCaseAllowance, ...]]] = MappingProxyType(
    {
        Role.ANNOTATOR: (
            *_whole("UC-01", "UC-02", "UC-05", "UC-10"),
            _part("UC-35", SURVEYS_WITHOUT_DEPLOYMENTS),
            _part("UC-36", OWN_RECORD),
            _part("UC-45", OWN_FLAG_DOUBT),
            *_whole("UC-50", "UC-51"),
        ),
        Role.EXPERT: (
            _part("UC-01", REVIEW_BATCH),
            _part("UC-05", REVIEW_BATCH),
            *_whole("UC-10", "UC-16", "UC-18", "UC-19", "UC-20", "UC-21", "UC-22", "UC-23"),
            *_whole("UC-24", "UC-25", "UC-26", "UC-27"),
            _part("UC-35", SURVEY_DESIGN),
            _part("UC-36", OWN_RECORD),
            *_whole("UC-39", "UC-43", "UC-45", "UC-48", "UC-49", "UC-50", "UC-51"),
        ),
        Role.SPECIALIST: (
            _part("UC-05", NAMED_REVIEW_BATCH),
            *_whole("UC-10", "UC-16"),
            _part("UC-35", SURVEYS_WITH_DEPLOYMENTS),
            _part("UC-36", OWN_RECORD),
            *_whole("UC-45", "UC-48", "UC-50", "UC-51"),
        ),
        Role.COORDINATOR: _whole(
            "UC-06",
            "UC-07",
            "UC-08",
            "UC-09",
            "UC-10",
            "UC-11",
            "UC-12",
            "UC-13",
            "UC-14",
            "UC-15",
            "UC-33",
            "UC-35",
            "UC-36",
            "UC-37",
            "UC-38",
            "UC-40",
            "UC-41",
            "UC-42",
            "UC-43",
            "UC-45",
            "UC-47",
            "UC-50",
            "UC-51",
            "UC-52",
        ),
        Role.ML_PRACTITIONER: (
            *_whole("UC-08", "UC-10", "UC-27", "UC-28", "UC-29", "UC-30", "UC-31", "UC-32"),
            *_whole("UC-33", "UC-34"),
            _part("UC-35", SURVEYS_WITHOUT_DEPLOYMENTS),
            _part("UC-36", OWN_RECORD),
            *_whole("UC-38", "UC-39", "UC-40", "UC-50", "UC-51"),
        ),
    }
)
"""The use cases that each role may start, from the actors of each approved use case."""


def role_permissions() -> list[RolePermissions]:
    """List what each role may start and which folders it holds, in the order of the enumeration.

    Returns:
        One entry for each value of Role.
    """
    return [
        RolePermissions(role=role, use_cases=ROLE_USE_CASES[role], folders=ROLE_FOLDERS[role])
        for role in Role
    ]
