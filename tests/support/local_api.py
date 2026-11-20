"""Invented inputs that the tests of the local API share.

Every name and address is invented, as the fixtures of the repository must be (D-1082, C32 of
D-1070).
"""

from typing import Final

NEW_PERSON: Final = {
    "full_name": "Invented Volunteer",
    "contact": "volunteer@example.org",
    "roles": ["annotator"],
    "specialty": [],
}
"""The body's ``person`` of create_person: a new annotator of an invented organisation."""
