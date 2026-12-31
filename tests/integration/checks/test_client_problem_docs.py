"""The design page explains each problem of a client that no answer of a storage shows (D-1119).

``CLIENT_REFUSALS`` turns a storage's refusal into a problem of the client. A problem without a
refusal needs its reason on the page, or a reader would take the missing row for a mistake.
"""

import re
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import ClientProblem
from pacha.synchronisation.adapters.client_check import CLIENT_REFUSALS

_PAGE: Final = Path(__file__).parents[3] / "docs/design/synchronisation-and-membership.md"
_REASON: Final = re.compile(
    r"^\| `(?P<problem>\w+)` \| No answer before a sign-in shows it\. [A-Z]", re.MULTILINE
)


def test_each_problem_has_a_refusal_of_a_storage_or_the_reason_why_none_shows_it() -> None:
    shown = {str(fix.problem) for fix in CLIENT_REFUSALS.values()}

    explained = set(_REASON.findall(_PAGE.read_text(encoding="utf-8")))

    assert explained == {str(problem) for problem in ClientProblem} - shown
