"""Give each generated class a text that says what the class is.

The conceptual model defines most classes of the class diagrams, and the glossary of docs/
defines the terms of others. A class that neither the model nor the glossary defines keeps
only the class diagram's note for its designers, such as «s13.3.4 (a service with one
instance); named in contract of create_person Q4», which tells a reader of the code nothing
about the class. A docstring
states what the code is and why (D-1063), so classes.json gives such a class a text written
by hand. A text reads as a designer's note in the following cases:

1. The text keeps no word of four letters or more once its brackets and the class's own name
   leave it.
2. The text opens with a code, a section number or a word in lower case.
3. The text cites a code of the design documents outside brackets.
4. The text names a design file, such as contexts.json.

The command names each class whose text reads as a note and that classes.json lacks, and
it writes nothing.
"""

import re
from pathlib import Path
from typing import Final

from tools.skeletons.prose import spaced
from tools.skeletons.tables import TextTable

CLASSES: Final = Path(__file__).resolve().parent / "classes.json"

_BRACKETS: Final = re.compile(r"\([^()]*\)")
_WORD: Final = re.compile(r"[A-Za-z]{4,}")
_OPENING_CODE: Final = re.compile(r"^(?:[A-Z]+-?\d|s\d|§|[a-z])")
# The codes of the design documents: decisions, use cases, constraints, quality attributes,
# bounded contexts, strikes, concepts, associations, conditions and sections of the book.
_BARE_CODE: Final = re.compile(
    r"\b(?:(?:D|UC|TC|QA|IFR|BC)-?\d+|[ACGPQRSX]\d+|s\d+(?:\.\d+)+)\b",
)
_DESIGN_FILE: Final = re.compile(r"\b\w+\.json\b")


def reads_as_note(text: str, name: str) -> bool:
    """Tell whether a class's text is a designer's note instead of a description.

    Args:
        text: The text that would open the class's docstring.
        name: The class's name, such as ReviewNotice.

    Returns:
        True when the text restates the name or holds codes alone, opens with a code, a
        section number or a word in lower case, cites a code outside brackets, or names a
        design file.
    """
    plain = text
    while _BRACKETS.search(plain):
        plain = _BRACKETS.sub("", plain)
    own = re.compile(rf"^(?:(?:the|an?) )?{re.escape(spaced(name))}\b", re.IGNORECASE)
    return (
        not _WORD.search(own.sub("", plain.strip()))
        or bool(_OPENING_CODE.match(text))
        or bool(_BARE_CODE.search(plain))
        or bool(_DESIGN_FILE.search(text))
    )


class ClassTable(TextTable):
    """The texts written by hand for the classes that the design describes only by notes.

    Each text sits under the name of its class, and a class whose design text reads as a
    note and that the table lacks is missing.
    """

    def text_of(self, name: str, found: str) -> str:
        """Give the text of a class: its text from the table, or the text that the design gives.

        Args:
            name: The class's name.
            found: The text that the design gives the class.

        Returns:
            The table's text when the table holds one, or the design's text otherwise; a
            design text that reads as a note marks the class missing.
        """
        written = self.texts.get(name)
        if written is not None:
            self.used.add(name)
            return written
        if reads_as_note(found, name):
            self.missing.add(name)
        return found


TABLE: Final = ClassTable.load(CLASSES)
"""The table that every class docstring of a run reads; the command reports what it misses."""
