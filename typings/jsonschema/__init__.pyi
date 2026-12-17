# The part of jsonschema that PACHA uses, since jsonschema ships no type information (D-1063).
# The export checks a package's descriptor against the profile of Camtrap DP with it (QA-7).
# A name that the code starts to use joins this stub first.

from collections import deque
from collections.abc import Iterator, Mapping
from typing import Any

from referencing import Registry

# One way in which a document breaks a schema.
class ValidationError(Exception):
    # What the document breaks, in the library's words.
    message: str
    # The keys and indexes that lead from the document's root to the part that breaks the schema.
    path: deque[str | int]

# Tells whether a text is a date, an e-mail address or another format that a schema names.
class FormatChecker:
    def __init__(self) -> None: ...

# The validator of JSON Schema draft 4, the draft that the Camtrap DP profile declares.
class Draft4Validator:
    def __init__(
        self,
        schema: Mapping[str, Any],
        *,
        registry: Registry[Any] = ...,
        format_checker: FormatChecker | None = ...,
    ) -> None: ...
    # Every error that the document holds, in no fixed order.
    def iter_errors(self, instance: object) -> Iterator[ValidationError]: ...
