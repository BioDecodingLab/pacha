"""Turn the texts of the design files into docstrings.

The design files hold the texts that the docstrings need: a contract's preconditions, an
exception's meaning, a concept's definition. Before a text enters the repository, it loses
every sentence that names a person, the organisation or the university of the documents, or
only the example that names one (D-1082). Every real station code and camera label becomes an
invented one (C32 of D-1070). A clause that only says how the design files record a fact
leaves, and the other terms of the design files take the names that docs/ defines (D-1063).
A summary line holds one whole sentence, and a sentence too long for it takes the summary
and the rest that summaries.json gives it.
"""

import hashlib
import json
import re
import textwrap
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

LINE: Final = 100
"""The longest line that Ruff accepts, as pyproject.toml sets it."""

# The first 24 hexadecimal characters of the SHA-256 of each lowercase word that names a
# person of the use-case scenes, the organisation, its initials or the university of the
# design documents. The repository never holds the words themselves (D-1082), so the guard
# compares hashes of the words it reads. A new name of the scenes enters as its hash:
# python -c "import hashlib; print(hashlib.sha256(b'word').hexdigest()[:24])".
_FORBIDDEN: Final = frozenset(
    {
        "00e48a815525529ba9d33f87",
        "0357513deb903a056e74a7e4",
        "0a92efb1b91ac02c858ab205",
        "0ce93c9606f0685bf60e0512",
        "1534cf2af76ecd84b803010b",
        "15d0a4e81dfc51fef4c9bb7d",
        "1dde140c2f424d2ec6662c95",
        "23b14b9324f7b18cda07c492",
        "24d4b96f58da6d4a8512313b",
        "26079e41910bcde04be636fb",
        "2dc899c8e59c150e3ecbb44c",
        "34ddf679b4b0ed44ce874ec3",
        "4fe870e3f57a15e0afbb9147",
        "50ad184071b2f306ed1219df",
        "6326e0e8cfdaab9af83026a0",
        "65304dac3823069673aa9d3b",
        "67c888af8ad80f0232832431",
        "6a61eb7383e868f226d30d31",
        "6ba072da1dd0c296b4e42795",
        "6fa161ec52605e14635c8b90",
        "7617e8c1a7ddcdb43246ae2f",
        "7814459b3f23f455e4e9bea9",
        "7c8ccc86c11654af029457d9",
        "7eedf57ebef3cf8f671adecd",
        "7fac0d0407d163311247ad4e",
        "86846e84f9bfb2053a482319",
        "8734faac10a4b0293ba965be",
        "8d4acf80820d0b44b41c557d",
        "94aec9fbed989ece189a7e17",
        "9b74c70ca8a8c7c9c8de8594",
        "9f714d1e5a2306c4550a3f2a",
        "a3ed4a2ab3abf4f3002285a9",
        "a5ed602ee512bda8b2b18d6d",
        "aedd936cbb50c8c1db2cbfa0",
        "bce4f9af16963df7295d7795",
        "c2c8fc9a2151b807981b355a",
        "c5ff177a86e82441f93e3772",
        "c7f6d322bc205f26de153999",
        "c9affe7f758723c3eb9fe8b1",
        "cf48814355e1e865fb71413f",
        "cf829ddb6fdfda9da5aac18a",
        "d1ee45a80532c900a3625757",
        "d277670919a94ba361be1887",
        "d4f41042c9c1fcadfe3f3591",
        "d68cc2c226778f145f7204b8",
        "df835dcf8d6c492c3d340604",
        "e420eb81d1179e1d06fa9d50",
        "eda7a59466adce3a5349eaac",
        "ee5cd7d5d96c8874117891b2",
        "ee9b4b880a23350b2364a97b",
        "f3c2ce176290b0c384cb4881",
        "f8b003e0b309fd38ca34d661",
        "faf4cec4bc508b56f1caec91",
        "ff06535ac1029cca2fc2b86a",
    },
)
# The hashes of the letters that open the station codes of the organisation's data, such as
# the three capitals of a code with two digits. Only these codes become invented ones, so a
# datum such as WGS84 keeps its name.
_STATION_PREFIXES: Final = frozenset(
    {
        "67a333356cdc566e6e346b57",
        "8b840a6bbab3956f67b10759",
    },
)
_HASH_PREFIX: Final = 24

# A station code: three capitals and two digits, with an optional revision such as _R1. A real
# code becomes ST with the same digits.
_STATION_CODE: Final = re.compile(r"\b([A-Z]{3})(\d{2})(_R\d+)?\b")
# A camera label: its owner's initials, an optional CT and a number, with or without spaces.
# A label whose initials are a forbidden word becomes CAM with the same number.
_CAMERA_LABEL: Final = re.compile(r"\b([A-Z]{2,7})( ?)((?:CT ?)?)(\d{1,4})\b")
_SENTENCE_END: Final = re.compile(r"(?<=[.!?])\s+(?=[A-Z«(])")
_EXAMPLE: Final = ", such as "
# Characters that Ruff reads as look-alikes of plain ones (RUF001, RUF002, RUF003).
LOOK_ALIKES: Final[Mapping[str, str]] = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2212": "-",
}
_PLAIN: Final = str.maketrans(dict(LOOK_ALIKES))
# The class diagrams and the contracts cite D-1063 for two points that D-1066 makes. Where a
# design file and a decision disagree, the decision wins (CODING_RULES), so the docstrings
# cite the point that decides.
_CITATIONS: Final = (
    (
        "D-1063 (a protocol for every outside service)",
        "C12 of D-1066 (a protocol for every outside service)",
    ),
    ("D-1063, enumerations for fixed lists", "C8 of D-1066, enumerations for fixed lists"),
)
# Some contract texts say how the design files record a fact: «It is a design item of strike
# S15, so its model_ref is the place». A design item is a class that the conceptual model
# leaves out, and its model_ref is the concept that the class hangs on. Neither term, nor
# the names of the design files, means anything to a reader of the code, because the design
# files stay outside the repository (D-1063). A field that cites its strike therefore reads
# «strike S13», which docs/domain-model/README.md defines, and the conceptual model speaks in
# its own name.
_DESIGN_TERMS: Final = (
    (re.compile(r"\bdesign items of (S\d+)\b"), r"items of strike \1"),
    (re.compile(r"\(the (\w+) design item of (S\d+)\)"), r"(the \1 of strike \2)"),
    (re.compile(r"\(design item of (S\d+)\b"), r"(strike \1"),
    (re.compile(r"\bno element of model\.json keeps the\b"), "the conceptual model keeps no"),
    (
        re.compile(
            r"\bThe model holds no (\w+), so the contract names the concept \w+ and the "
            r"([^,;.()]+?) keeps the \1\b",
        ),
        r"The \2 keeps the \1, which the conceptual model leaves out",
    ),
    (re.compile(r"(?:^|(?<=[.!?] ))model\.json\b"), "The conceptual model"),
    (re.compile(r"\bmodel\.json\b"), "the conceptual model"),
    # «The model» also names a model that proposes values, as in model_unproven, so a text
    # that means the conceptual model names it in full.
    (re.compile(r"\b(outside|no element of) the model(?![\w'])"), r"\1 the conceptual model"),
    # The result rows of Annotation's contracts close with how the design files classify a
    # field, as in «computed (catalog gap, verdict computed)». The text before the bracket
    # already says where the value comes from, so the clause leaves, and a bracket that holds
    # nothing else leaves with it.
    (re.compile(r" ?\(catalog gap, verdict [a-z ]+\)"), ""),
    (re.compile(r"; catalog gap, verdict [a-z ]+(?=\))"), ""),
    # No page of the repository lists the open points that a contract sends the reader to.
    (re.compile(r"; see the open points(?: of the plan)?\b"), ""),
)
# A clause that only says how the design files record a fact leaves the text, and the
# citation at its end joins the clause before it.
_DESIGN_CLAUSE: Final = re.compile(
    r"\bdesign item\b|\bmodel_ref\b|\bhas no concept for\b|\bthe contract (?:lists|names)\b"
    r"|\bthe notes list\b",
)
# The other design files take the names that docs/ defines for them.
_DESIGN_FILES: Final = (
    (re.compile(r"\bops_catalog\.json gaps\b|(?<=\()gaps\b(?=,)"), "operations catalog"),
    (re.compile(r"\bops_catalog\.json (?=\w)"), "the catalog's "),
    (re.compile(r"\bcontexts\.json\b"), "the context map"),
)
# A term of the design files that no generated line may hold; the command stops at one.
_DESIGN_JARGON: Final = re.compile(
    r"\bdesign items?\b|\bmodel_ref\b|\b\w+\.json\b|\bcatalog gaps?\b"
)
# The design files cite a section of Object-Oriented Analysis and Design for Information
# Systems as «s12.6.3», a form that no page of docs/ defines, so a docstring names the book
# and marks the section with «§», as docs/domain-model does.
_BOOK_SECTION: Final = re.compile(r"\bs(\d+(?:\.\d+)+)\b")
_BOOK: Final = "Object-Oriented Analysis and Design for Information Systems"
_LAST_CITATION: Final = re.compile(r"\s*\((?P<codes>[^()]*\d[^()]*)\)$")
# A sentence too long for a summary line splits by itself in three safe places: before a
# clause after a semicolon, before a citation at its end, and before an example at its end.
# A clause that opens with a pronoun, or holds one whose noun may stay in the summary line,
# would need that noun repeated, so it splits only by a pair of summaries.json.
_PRONOUNS: Final = (
    "he|her|hers|herself|him|himself|his|it|its|itself|she|their|them|there|these|they|this|those"
)
_CLAUSE: Final = re.compile(
    rf"^(?P<head>.+?); (?P<tail>(?!(?:{_PRONOUNS})\b)[a-z][a-z']*\b(?! =).*)$",
)
_BACK_PRONOUN: Final = re.compile(
    r"\b(?:he|her|hers|herself|him|himself|his|it|its|itself|she|their|them|they)\b",
    re.IGNORECASE,
)
_CITATION: Final = re.compile(r"^(?P<head>[^()]+?) \((?P<codes>[^()]*\d[^()]*)\)\.$")
_LAST_EXAMPLE: Final = re.compile(r"^(?P<head>.+?), such as (?P<example>[^,;:()]+)\.$")
SUMMARIES: Final = Path(__file__).resolve().parent / "summaries.json"


def _digest(word: str) -> str:
    folded = unicodedata.normalize("NFKD", word.lower()).encode("ascii", "ignore").decode()
    return hashlib.sha256(folded.encode()).hexdigest()[:_HASH_PREFIX]


def _words(text: str) -> list[str]:
    folded = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z]+", folded)


def names_someone(text: str) -> bool:
    """Tell whether a text names a person, the organisation or the university (D-1082).

    Args:
        text: Any text from the design files.

    Returns:
        True when one of the text's words is forbidden.
    """
    return any(_digest(word) in _FORBIDDEN for word in _words(text))


def _invented_station(found: re.Match[str]) -> str:
    if _digest(found.group(1)) not in _STATION_PREFIXES:
        return found.group(0)
    return f"ST{found.group(2)}{found.group(3) or ''}"


def _invented_label(found: re.Match[str]) -> str:
    letters = found.group(1)
    for end in range(len(letters), 1, -1):
        if _digest(letters[:end]) in _FORBIDDEN:
            return f"CAM{letters[end:]}{found.group(2)}{found.group(3)}{found.group(4)}"
    return found.group(0)


def _without_names(text: str) -> str:
    """Keep a sentence that names nobody; drop only its example when the example names someone."""
    if not names_someone(text):
        return text
    head, _, example = text.partition(_EXAMPLE)
    if example and not names_someone(head):
        return f"{head.rstrip('.')}."
    return ""


def _clauses(text: str) -> list[str]:
    """Split a sentence at its semicolons, leaving the semicolons of a citation inside it."""
    clauses: list[str] = []
    for piece in text.split("; "):
        if clauses and clauses[-1].count("(") > clauses[-1].count(")"):
            clauses[-1] = f"{clauses[-1]}; {piece}"
        else:
            clauses.append(piece)
    return clauses


def _cite_more(clause: str, codes: str) -> str:
    """Add codes to the citation that ends a clause, or give the clause a citation."""
    return f"{clause[:-1]}; {codes})" if clause.endswith(")") else f"{clause} ({codes})"


def _without_design_terms(text: str) -> str:
    """Write a design text without the terms of the design files.

    A strike keeps its code as «strike S13», the conceptual model and the other design files
    take the names that docs/ gives them, and each clause that only says how the design
    files record a fact leaves; the citation at its end joins the clause before it.

    Args:
        text: A design text in one line.

    Returns:
        The text in the words of the repository.
    """
    for pattern, replacement in _DESIGN_TERMS:
        text = pattern.sub(replacement, text)
    if _DESIGN_CLAUSE.search(text):
        sentences: list[tuple[list[str], str]] = []
        for part in _SENTENCE_END.split(text):
            kept: list[str] = []
            sentences.append((kept, "." if part.endswith(".") else ""))
            for clause in _clauses(part.removesuffix(".")):
                if not _DESIGN_CLAUSE.search(clause):
                    kept.append(clause)
                    continue
                found = _LAST_CITATION.search(clause)
                before = next((clauses for clauses, _ in reversed(sentences) if clauses), None)
                if found is not None and before is not None:
                    before[-1] = _cite_more(before[-1], found["codes"])
        text = " ".join(f"{'; '.join(clauses)}{end}" for clauses, end in sentences if clauses)
    for pattern, replacement in _DESIGN_FILES:
        text = pattern.sub(replacement, text)
    return text


def design_terms_in(files: Iterable[tuple[str, str]]) -> list[str]:
    """Name each line of the generated files that still holds a term of the design files.

    Args:
        files: Each file's path and text.

    Returns:
        Each such line as its path, its number and its text, such as «a.py:3: (model_ref)».
    """
    return [
        f"{path}:{number}: {line.strip()}"
        for path, text in files
        for number, line in enumerate(text.splitlines(), start=1)
        if _DESIGN_JARGON.search(line)
    ]


def clean(text: str) -> str:
    """Make a design text fit for the repository and for a docstring.

    Args:
        text: A text from the design files.

    Returns:
        The text in one line, without what names someone, without the terms of the design
        files, with invented station codes and camera labels, with the citations that the
        decisions give, the book named in each citation of its sections, and with plain
        quotes and dashes.
    """
    text = " ".join(text.split()).translate(_PLAIN).replace("\\", "/").replace('"""', "'''")
    for wrong, right in _CITATIONS:
        text = text.replace(wrong, right)
    text = _BOOK_SECTION.sub(rf"{_BOOK}, §\1", text)
    text = _without_design_terms(text)
    text = _STATION_CODE.sub(_invented_station, text)
    text = _CAMERA_LABEL.sub(_invented_label, text)
    kept = [_without_names(part) for part in _SENTENCE_END.split(text)]
    return " ".join(part for part in kept if part).strip()


def sentence(text: str) -> str:
    """End a text with a full stop unless it already ends a sentence.

    Args:
        text: A text.

    Returns:
        The text with its final punctuation.
    """
    text = text.strip()
    return text if not text or text[-1] in ".!?" else f"{text}."


def first_sentence(text: str) -> tuple[str, str]:
    """Split a text after its first sentence.

    Args:
        text: The text.

    Returns:
        The first sentence with its final punctuation, and the sentences after it.
    """
    parts = _SENTENCE_END.split(text.strip(), maxsplit=1)
    return sentence(parts[0]), parts[1] if len(parts) > 1 else ""


def spaced(name: str) -> str:
    """Write a class name as words, such as «background task» for BackgroundTask.

    Args:
        name: A name in CamelCase.

    Returns:
        The name in lower-case words; capitals of acronyms such as GPS stay.
    """
    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z0-9]+", name)
    return " ".join(word if word.isupper() and len(word) > 1 else word.lower() for word in words)


def listed(items: Sequence[str]) -> str:
    """Join items as a sentence does: «a», «a and b», «a, b and c».

    Args:
        items: The items.

    Returns:
        The items joined.
    """
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"


def cited(text: str, sources: Iterable[str]) -> str:
    """Add the sources of a design text in brackets, unless the text already ends with them.

    The bracket holds each code once, so a source that repeats the code of another source
    loses that code: «UC-02 V18.1» and «operations catalog, UC-02 V18.1» give «(UC-02 V18.1,
    operations catalog)».

    Args:
        text: The text.
        sources: The codes of its use-case steps and decisions.

    Returns:
        The text as one sentence with its sources.
    """
    text = clean(text).rstrip(".")
    codes = _distinct([clean(source) for source in sources if source])
    if codes and not text.endswith(")"):
        text = f"{text} ({', '.join(codes)})"
    return sentence(text)


def _distinct(sources: Sequence[str]) -> list[str]:
    """Keep each source once, and drop from a source each part that another source gives.

    A source may join several codes, as «operations catalog, UC-02 V18.1» does, while a
    comma also sits inside one code, as in «UC-12 Update, step 2». A part therefore leaves
    only when another source is that part alone, so «step 2» stays.
    """
    kept: list[str] = []
    for source in sources:
        parts = [part for part in source.split(", ") if part == source or part not in sources]
        joined = ", ".join(parts)
        if joined and joined not in kept:
            kept.append(joined)
    return kept


@dataclass
class SummaryTable:
    """The summaries written by hand for the sentences too long for a summary line.

    A long sentence that no safe rule splits needs a summary that is true on its own and a
    rest that adds what the summary leaves out, so the docstring states each fact once.
    summaries.json holds one pair for each such sentence of the design files.

    Attributes:
        pairs: The summary and the rest of each long sentence, by the sentence.
        missing: The long sentences that met no pair in this run, each with its room.
        used: The sentences whose pair this run used.
    """

    pairs: Mapping[str, tuple[str, str]]
    missing: dict[str, int] = field(default_factory=dict)
    used: set[str] = field(default_factory=set)

    @classmethod
    def load(cls, path: Path) -> "SummaryTable":
        """Read the pairs of a summaries file.

        Args:
            path: The JSON file, an object whose keys are sentences and whose values are
                pairs of a summary and a rest.

        Returns:
            The table, empty when the file does not exist.
        """
        if not path.exists():
            return cls(pairs={})
        found = json.loads(path.read_text(encoding="utf-8"))
        return cls(pairs={text: (pair[0], pair[1]) for text, pair in found.items()})

    def rest_of(self, text: str) -> str:
        """Give the rest that the table adds to a long sentence, without marking its pair used.

        Args:
            text: The sentence.

        Returns:
            The rest of its pair, or an empty text when the table has none.
        """
        pair = self.pairs.get(text)
        return pair[1] if pair else ""

    def split(self, text: str, width: int) -> tuple[str, str]:
        """Split a text into a summary that fits the line and the rest, stating each part once.

        The first sentence is the summary when it fits. A longer one splits by a safe rule
        or takes its pair from the table; the rest then holds only what the summary leaves out.

        Args:
            text: The text.
            width: The room on the summary's line.

        Returns:
            The summary and the text that follows it.
        """
        first, after = first_sentence(text)
        if len(first) <= width:
            return first, after
        pair = self.pairs.get(first)
        if pair is not None:
            self.used.add(first)
            return pair[0], f"{pair[1]} {after}".strip()
        found = _safe_split(first, width)
        if found is not None:
            return found[0], f"{found[1]} {after}".strip()
        self.missing[first] = width
        return first, after


def _safe_split(text: str, width: int) -> tuple[str, str] | None:
    """Split a long sentence where both parts stay whole sentences, or give None."""
    clause = _CLAUSE.match(text)
    if clause and len(clause["head"]) < width and not _BACK_PRONOUN.search(clause["tail"]):
        tail = clause["tail"]
        return f"{clause['head']}.", f"{tail[0].upper()}{tail[1:]}"
    head, rest = text, ""
    citation = _CITATION.match(head)
    if citation:
        head, rest = f"{citation['head']}.", f"Sources: {citation['codes']}."
    example = _LAST_EXAMPLE.match(head)
    if len(head) > width and example:
        head = f"{example['head']}."
        rest = f"Example: {example['example']}. {rest}".strip()
    return (head, rest) if len(head) <= width and rest else None


TABLE: Final = SummaryTable.load(SUMMARIES)
"""The table that every docstring of a run reads; the command reports what it misses."""


@dataclass
class Doc:
    """A Google docstring, built part by part and written at the indentation it needs.

    Attributes:
        summary: The text whose first sentence becomes the summary line.
        parts: The paragraphs and sections after the summary, as tuples of a title and its
            entries; a paragraph has an empty title and one entry.
    """

    summary: str
    parts: list[tuple[str, list[tuple[str, str]]]] = field(default_factory=list)

    def paragraph(self, text: str) -> None:
        """Add a paragraph after the summary.

        Args:
            text: The paragraph; an empty text adds nothing.
        """
        if text.strip():
            self.parts.append(("", [("", text)]))

    def section(self, title: str, entries: Sequence[tuple[str, str]]) -> None:
        """Add a section of named entries, such as Args, or of lines when the names are empty.

        Args:
            title: The section's title, such as «Args».
            entries: Each entry's name and text; an empty list adds nothing.
        """
        if entries:
            self.parts.append((title, list(entries)))

    def render(self, indent: int) -> str:
        """Write the docstring with its quotes at an indentation.

        A summary shares its line with both quotes when nothing follows it, and with the
        opening quotes only when other lines follow.

        Args:
            indent: The number of spaces before the opening quotes.

        Returns:
            The docstring's lines, joined.
        """
        pad = " " * indent
        _, after = first_sentence(self.summary)
        alone = not self.parts and not after
        summary, rest = TABLE.split(self.summary, LINE - indent - (6 if alone else 3))
        parts = list(self.parts)
        if rest:
            parts.insert(0, ("", [("", rest)]))
        if not parts:
            return f'{pad}"""{summary}"""'
        lines = [f'{pad}"""{summary}', ""]
        for title, entries in parts:
            if not title:
                lines += _fill(entries[0][1], pad, pad)
            else:
                lines.append(f"{pad}{title}:")
                for name, text in entries:
                    head = f"{pad}    {name}: " if name else f"{pad}    "
                    lines += _fill(text, head, f"{pad}        " if name else f"{pad}    ")
            lines.append("")
        lines[-1] = f'{pad}"""'
        return "\n".join(lines)


def _fill(text: str, first: str, others: str) -> list[str]:
    return textwrap.wrap(
        text,
        width=LINE,
        initial_indent=first,
        subsequent_indent=others,
        break_long_words=False,
        break_on_hyphens=False,
    ) or [first.rstrip()]


def module_doc(summary: str, *paragraphs: str) -> str:
    """Write the docstring of a generated module.

    Args:
        summary: The one-line summary.
        paragraphs: The paragraphs after it.

    Returns:
        The docstring with its quotes.
    """
    doc = Doc(summary)
    for paragraph in paragraphs:
        doc.paragraph(paragraph)
    return doc.render(0)
