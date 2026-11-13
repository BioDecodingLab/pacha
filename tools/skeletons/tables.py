"""Read the tables of texts that a person writes where no rule of the generator suffices.

goals.json and classes.json each give a text written by hand for a design text or a class
name. A run records which texts it used and which keys it needed but did not find, so the
command names each missing text and each text that no run uses any more.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self


@dataclass
class TextTable:
    """Texts written by hand, each under the design text or the name that it replaces.

    Attributes:
        texts: Each written text, by its key.
        missing: The keys that this run needed and did not find.
        used: The keys whose text this run used.
    """

    texts: Mapping[str, str]
    missing: set[str] = field(default_factory=set)
    used: set[str] = field(default_factory=set)

    @classmethod
    def load(cls, path: Path) -> Self:
        """Read a table from its JSON file.

        Args:
            path: The JSON file, an object whose keys are design texts or class names and
                whose values are texts.

        Returns:
            The table, empty when the file does not exist.
        """
        if not path.exists():
            return cls(texts={})
        return cls(texts=json.loads(path.read_text(encoding="utf-8")))
