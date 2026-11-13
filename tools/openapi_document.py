"""Write the local API's OpenAPI document for the window, or check that it is current.

The window compiles against TypeScript types that openapi-typescript generates from this
document, and FastAPI builds the document from the Pydantic models, so the window and the core
share one contract (ADR-0014, D-1050). The application serves no schema address (S1 of D-1061),
so this tool reads the schema from ``FastAPI.openapi()``. The check fails when the committed
document differs from a fresh one, as happens when an address changes without a new document.

Run it from the repository's root::

    python -m tools.openapi_document window/src/shared/api/openapi.json
    python -m tools.openapi_document --check window/src/shared/api/openapi.json
"""

import json
import secrets
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from pacha.local_api.app import create_app
from pacha.local_api.launch_key import MINIMUM_LENGTH, LaunchKey

_CHECK_FLAG: Final = "--check"
_USAGE: Final = "usage: python -m tools.openapi_document [--check] <path of openapi.json>"
_USAGE_ERROR: Final = 2


def openapi_document() -> str:
    """Build the local API's OpenAPI document.

    The schema does not depend on the launch key, so a fresh random key serves only to build
    the application.

    Returns:
        The document as JSON, with sorted keys and a final line end, so that two runs on the
        same code give the same bytes.
    """
    application = create_app(LaunchKey(secrets.token_urlsafe(MINIMUM_LENGTH)))
    return json.dumps(application.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(arguments: Sequence[str]) -> int:
    """Write the document, or compare it with the committed one.

    Args:
        arguments: The command's arguments without the program's name: an optional
            ``--check`` and the path of the document.

    Returns:
        0 when the document was written or is current, 1 when the committed document is
        missing or stale, and 2 when the arguments are wrong.
    """
    check = _CHECK_FLAG in arguments
    paths = [argument for argument in arguments if argument != _CHECK_FLAG]
    if len(paths) != 1:
        sys.stderr.write(f"{_USAGE}\n")
        return _USAGE_ERROR
    path = Path(paths[0])
    fresh = openapi_document()
    if not check:
        path.write_text(fresh, encoding="utf-8")
        return 0
    if not path.is_file() or path.read_text(encoding="utf-8") != fresh:
        sys.stderr.write(
            f"{path} differs from the local API; run python -m tools.openapi_document {path}\n",
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
