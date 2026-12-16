"""Check the writing rules of docs/ and of a pull request's body that a script decides.

From 2 to 4 December 2026, reviewers raised 129 of 471 blocking points on pages of docs/, and
many needed no judgement: a decision named without its link, a table cell of three sentences.
This check finds those faults before a reviewer reads the pull request, so that a review round
goes to what only a person can judge (D-1105, C31 of D-1070). It applies seven rules, each from
the writing directive or from a decision:

- decision-link: every mention of a decision, such as «D-1063», is a link to the heading of
  docs/decisions.md that holds it (D-1117).
- cell-sentences: a table cell holds at most two sentences (channel 2, rule 20).
- paragraph-sentences: a paragraph holds at most seven sentences (channel 2, rule 5).
- heading-depth: no heading goes below level 3 (Part G, rule 10).
- colon-introduction: a list or a table follows a sentence that ends in a colon (channel 2,
  rule 2).
- emoji and attribution-footer: a pull request's body carries neither (D-1112).

The check reads each page as text, so a decision inside a code span, a fenced block or an HTML
comment is code and stays out. A block quote, a line that opens an HTML block, a reference
definition and a thematic break are no paragraph, so the rule on paragraphs leaves them out.
Their decisions still need a link. A pull request's body meets the rules on decisions, emoji
and footers only, because its template fills a form and the body is no page. With `--since`,
a fault counts only when the branch wrote one of its lines (see tools/docs_changes.py).

    python -m tools.docs_rules [--since BASE] [--decisions FILE] [--body FILE] [PATH ...]
"""

import argparse
import re
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath
from posixpath import normpath
from types import MappingProxyType
from typing import Final

from tools.docs_changes import Changes, read_changes

# D-1117 links every decision to this page, so its path is the one that links must reach.
DECISIONS_PAGE: Final = PurePosixPath("docs/decisions.md")
# Two sentences fit a cell that a reader skims, and a third asks for a paragraph (channel 2,
# rule 20 of the directive that D-1063 makes mandatory).
MAX_CELL_SENTENCES: Final = 2
# A paragraph runs three to five sentences, and about seven is its ceiling (channel 2, rule 5;
# D-1063).
MAX_PARAGRAPH_SENTENCES: Final = 7
# A page keeps its hierarchy shallow: three heading levels at most (Part G, rule 10; D-1063).
MAX_HEADING_LEVEL: Final = 3


class Rule(Enum):
    """One rule of the check; its value is the name that a fault prints."""

    DECISION_LINK = "decision-link"
    CELL_SENTENCES = "cell-sentences"
    PARAGRAPH_SENTENCES = "paragraph-sentences"
    HEADING_DEPTH = "heading-depth"
    COLON_INTRODUCTION = "colon-introduction"
    EMOJI = "emoji"
    ATTRIBUTION_FOOTER = "attribution-footer"


@dataclass(frozen=True, slots=True)
class Fault:
    """One line of a page that breaks a rule.

    Attributes:
        path: The page, as the caller named it.
        line: The line, counted from 1, where the fault is reported.
        rule: The rule that the line breaks.
        message: What is wrong and how to fix it.
        owners: Further lines whose change makes the fault the branch's own, such as the other
            lines of a long paragraph.
    """

    path: PurePosixPath
    line: int
    rule: Rule
    message: str
    owners: frozenset[int] = frozenset()

    def describe(self) -> str:
        """Say where the fault sits, in the form that editors open.

        Returns:
            One line: the page, the line, the rule and the message.
        """
        return f"{self.path}:{self.line}: {self.rule.value}: {self.message}"


@dataclass(frozen=True, slots=True)
class DecisionIndex:
    """The headings of docs/decisions.md and the sections that hold each decision.

    Attributes:
        anchors: The anchor of every heading, as GitHub makes it.
        holders: For each decision that a table headed «Decision» names in its first column,
            the anchors of the sections whose tables name it.
    """

    anchors: frozenset[str]
    holders: Mapping[str, frozenset[str]]


class _Kind(Enum):
    HEADING = "heading"
    TABLE = "table"
    LIST = "list"
    PARAGRAPH = "paragraph"
    OTHER = "other"


class _Shape(Enum):
    BLANK = "blank"
    HEADING = "heading"
    ROW = "row"
    ITEM = "item"
    TEXT = "text"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class _Block:
    kind: _Kind
    first_line: int
    lines: tuple[str, ...]
    level: int = 0

    @property
    def last_line(self) -> int:
        """Give the number of the block's last line."""
        return self.first_line + len(self.lines) - 1

    @property
    def text(self) -> str:
        """Give the block's lines joined into one text, as a reader takes a paragraph."""
        return " ".join(line.strip() for line in self.lines)


_FENCE: Final = re.compile(r"^\s*(?:`{3,}|~{3,})")
_HEADING: Final = re.compile(r"^(?P<hashes>#{1,6})\s+(?P<title>.+?)\s*#*\s*$")
_ROW: Final = re.compile(r"^\s*\|")
_ITEM: Final = re.compile(r"^\s*(?:[-*+]|\d{1,9}[.)])\s+\S")
# CommonMark (0.31, start conditions 1 to 6) opens an HTML block at a line that starts with
# one of the following tags, with a script, pre, style or textarea tag, or with «<!» or «<?».
# Any other tag, such as `<kbd>`, can start a line inside a paragraph, which keeps the line.
_HTML_BLOCK_TAGS: Final = (
    "address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details"
    "|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head"
    "|header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p"
    "|param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul"
)
# A line that starts with the marker of a block quote, a tag that opens an HTML block, a
# reference definition or a thematic break is no paragraph, so the rule on paragraphs leaves it
# out. It still stands between the blocks around it, so a list after a thematic break has no
# sentence right before it.
_OTHER: Final = re.compile(
    rf"^(?:>|<(?:/?(?:{_HTML_BLOCK_TAGS})(?=[\s/>]|$)|(?:script|pre|style|textarea)(?=[\s>]|$)"
    r"|[!?])|\[[^\]]+\]:\s|(?:-{3,}|\*{3,}|_{3,})\s*$)",
    re.IGNORECASE,
)
_CODE_SPAN: Final = re.compile(r"`[^`]*`")
_LINK: Final = re.compile(r"\[(?P<text>[^\[\]]*)\]\((?P<target>[^()\s]*)(?:\s+\"[^\"]*\")?\)")
_DECISION: Final = re.compile(r"\bD-\d{3,4}\b")


def _prose_lines(text: str) -> Iterator[tuple[int, str]]:
    # Fenced code and HTML comments are no prose, so each of their lines becomes a blank one:
    # it ends the block before it and keeps the numbers of the lines after it true.
    fenced = False
    commented = False
    for number, line in enumerate(text.splitlines(), start=1):
        if _FENCE.match(line):
            fenced = not fenced
            yield number, ""
        elif fenced:
            yield number, ""
        elif commented or line.lstrip().startswith("<!--"):
            commented = "-->" not in line
            yield number, ""
        else:
            yield number, line


def _shape(line: str) -> _Shape:
    if not line.strip():
        return _Shape.BLANK
    if _HEADING.match(line):
        return _Shape.HEADING
    if _ROW.match(line):
        return _Shape.ROW
    if _ITEM.match(line):
        return _Shape.ITEM
    return _Shape.OTHER if _OTHER.match(line) else _Shape.TEXT


def _continues(kind: _Kind, shape: _Shape) -> bool:
    # An indented or unmarked line after a list item belongs to the item, as CommonMark reads
    # it; after a paragraph, only plain text does.
    return (
        (kind is _Kind.TABLE and shape is _Shape.ROW)
        or (kind is _Kind.LIST and shape in {_Shape.ITEM, _Shape.TEXT})
        or (kind is _Kind.PARAGRAPH and shape is _Shape.TEXT)
    )


def _opens(shape: _Shape, line: str) -> _Kind | None:
    # Text indented by four spaces or a tab, outside a list, is a block of code, which no rule
    # reads.
    if shape is _Shape.ROW:
        return _Kind.TABLE
    if shape is _Shape.ITEM:
        return _Kind.LIST
    if shape is _Shape.OTHER:
        return _Kind.OTHER
    if shape is _Shape.TEXT and not line.startswith(("    ", "\t")):
        return _Kind.PARAGRAPH
    return None


def _blocks(text: str) -> Iterator[_Block]:
    kind: _Kind | None = None
    first = 0
    held: list[str] = []
    for number, line in _prose_lines(text):
        shape = _shape(line)
        if kind is not None and _continues(kind, shape):
            held.append(line)
            continue
        if kind is not None:
            yield _Block(kind, first, tuple(held))
        kind = None
        heading = _HEADING.match(line) if shape is _Shape.HEADING else None
        if heading is not None:
            yield _Block(_Kind.HEADING, number, (heading["title"],), level=len(heading["hashes"]))
        else:
            kind = _opens(shape, line)
            first, held = number, [line]
    if kind is not None:
        yield _Block(kind, first, tuple(held))


def _slug(title: str) -> str:
    # GitHub lower-cases a heading, drops what is no letter, digit, hyphen, underscore or
    # space, and turns each space into a hyphen.
    plain = _LINK.sub(r"\g<text>", _CODE_SPAN.sub(lambda match: match.group()[1:-1], title))
    return re.sub(r"[^\w\- ]", "", plain.lower()).replace(" ", "-")


def _split_cells(row: str) -> list[str]:
    # GitHub splits a row at every bar that no backslash escapes, a bar inside a code span
    # included, so only the backslash keeps a bar in its cell.
    cells = row.strip().replace("\\|", "\0").removeprefix("|").split("|")
    return [cell.replace("\0", "|").strip() for cell in cells]


def _is_decision_table(block: _Block) -> bool:
    return block.kind is _Kind.TABLE and _split_cells(block.lines[0])[0] == "Decision"


def read_decisions(text: str) -> DecisionIndex:
    """Read the headings of the decision history and the section of each decision.

    Args:
        text: The contents of docs/decisions.md.

    Returns:
        The anchor of each heading, and for each decision that a table headed «Decision» names
        in its first column, the anchors of the sections whose tables name it.
    """
    anchors: list[str] = []
    holders: dict[str, set[str]] = {}
    for block in _blocks(text):
        if block.kind is _Kind.HEADING:
            slug = _slug(block.lines[0])
            anchor, copies = slug, 0
            while anchor in anchors:  # GitHub numbers a repeated heading from 1.
                copies += 1
                anchor = f"{slug}-{copies}"
            anchors.append(anchor)
        elif _is_decision_table(block):
            for row in block.lines:
                for decision in _DECISION.findall(_split_cells(row)[0]):
                    holders.setdefault(decision, set()).add(anchors[-1])
    return DecisionIndex(
        frozenset(anchors),
        MappingProxyType({name: frozenset(found) for name, found in holders.items()}),
    )


# A full stop that follows one of these ends no sentence, even when a capital letter follows:
# «e.g. The first» runs on. A full stop before a digit, as in «Ch. 3», needs no entry, since
# only a letter ends a sentence.
_ABBREVIATIONS: Final = frozenset({"e.g", "i.e", "vs", "cf", "al"})
# «etc.» ends a sentence before a capital letter and runs on before a lower-case word.
_ENDS_ONLY_BEFORE_CAPITAL: Final = "etc"
# A stop, the marks that close a quotation or a bracket after it, a space, an escaped bar of a
# table cell with its space, the marks that open the next sentence (the Spanish question and
# exclamation marks included, for the screen texts), and its first letter, which the lookahead
# leaves in place.
_SENTENCE_END: Final = re.compile(
    r"([.!?]+)(?P<closing>[\"»”)\]]*)(?=\s+(?:\|\s+)?[\"«“(\[¿¡]*(?P<next>[^\W\d_]))"
)
_LETTER: Final = re.compile(r"[^\W\d_]")


def count_sentences(text: str) -> int:
    """Count the sentences of a table cell or a paragraph.

    A sentence ends at a full stop, a question mark or an exclamation mark that a space and a
    letter follow, whatever the letter's case, so a sentence may open with a tool's name or a
    code span. Three stops end nothing: one after an abbreviation such as «e.g.» or «vs.», one
    that closes a quotation or a bracket before a lower-case word, as in «Stop.» then, and
    «etc.» before a lower-case word. Code gives one word and a link gives its text, so a full
    stop inside a path or an address ends nothing.

    Args:
        text: The Markdown of one cell or one paragraph.

    Returns:
        The number of sentences; zero for a text without a letter.
    """
    without_code = _CODE_SPAN.sub("code", text)
    without_links = _LINK.sub(r"\g<text>", without_code)
    plain = re.sub(r"<[^>]+>|[*_]", " ", without_links)
    if not _LETTER.search(plain):
        return 0
    ends = sum(1 for match in _SENTENCE_END.finditer(plain) if not _runs_on(match, plain))
    return ends + 1


def _runs_on(match: re.Match[str], plain: str) -> bool:
    # The three cases of count_sentences' docstring: a stop that ends no sentence although a
    # letter follows it (D-1105).
    word = re.search(r"([\w.]+)$", plain[: match.start()])
    last_word = word[1].lower() if word is not None else ""
    if last_word in _ABBREVIATIONS:
        return True
    return match["next"].islower() and bool(
        match["closing"] or last_word == _ENDS_ONLY_BEFORE_CAPITAL
    )


def _link_problem(
    path: PurePosixPath, decision: str, target: str, index: DecisionIndex, *, from_body: bool
) -> str | None:
    place, _, anchor = target.partition("#")
    if from_body:
        # A body sits at no place of the repository, so its links name the page by its path.
        reaches = place.endswith(str(DECISIONS_PAGE))
    else:
        reaches = (normpath(str(path.parent / place)) if place else str(path)) == str(
            DECISIONS_PAGE
        )
    if not reaches:
        return f"the link of {decision} must point to decisions.md, not to «{target}» (D-1117)"
    if not anchor:
        return f"the link of {decision} must end in the anchor of its heading (D-1117)"
    if anchor not in index.anchors:
        return f"the anchor «#{anchor}» of {decision} is no heading of decisions.md (D-1117)"
    holding = index.holders.get(decision)
    if holding and anchor not in holding:
        return (
            f"{decision} sits under «#{min(holding)}» in decisions.md, not under"
            f" «#{anchor}» (D-1117)"
        )
    return None


def _mention_faults(
    path: PurePosixPath, number: int, line: str, index: DecisionIndex, *, from_body: bool
) -> Iterator[Fault]:
    masked = _CODE_SPAN.sub(lambda match: " " * len(match.group()), line)
    links = list(_LINK.finditer(masked))
    for link in links:
        for decision in _DECISION.findall(link["text"]):
            problem = _link_problem(path, decision, link["target"], index, from_body=from_body)
            if problem:
                yield Fault(path, number, Rule.DECISION_LINK, problem)
    for mention in _DECISION.finditer(masked):
        if not any(link.start("text") <= mention.start() < link.end() for link in links):
            yield Fault(
                path,
                number,
                Rule.DECISION_LINK,
                f"{mention[0]} names a decision without a link to its heading in"
                " decisions.md (D-1117)",
            )


def _decision_faults(path: PurePosixPath, block: _Block, index: DecisionIndex) -> Iterator[Fault]:
    own_entries = path == DECISIONS_PAGE and _is_decision_table(block)
    for offset, line in enumerate(block.lines):
        # The first cell of a «Decision» table is the entry of that decision, which names it
        # where the decision sits, so it links to nothing.
        read = "|".join(_split_cells(line)[1:]) if own_entries else line
        yield from _mention_faults(path, block.first_line + offset, read, index, from_body=False)


def _cell_faults(path: PurePosixPath, block: _Block) -> Iterator[Fault]:
    for offset, row in enumerate(block.lines):
        for cell in _split_cells(row):
            count = count_sentences(cell)
            if count > MAX_CELL_SENTENCES:
                yield Fault(
                    path,
                    block.first_line + offset,
                    Rule.CELL_SENTENCES,
                    f"a table cell holds {count} sentences; keep it to {MAX_CELL_SENTENCES}"
                    " (channel 2, rule 20)",
                )


def _paragraph_faults(path: PurePosixPath, block: _Block) -> Iterator[Fault]:
    count = count_sentences(block.text)
    if count > MAX_PARAGRAPH_SENTENCES:
        yield Fault(
            path,
            block.first_line,
            Rule.PARAGRAPH_SENTENCES,
            f"a paragraph holds {count} sentences; keep it to {MAX_PARAGRAPH_SENTENCES}"
            " (channel 2, rule 5)",
            owners=frozenset(range(block.first_line, block.last_line + 1)),
        )


def _heading_faults(path: PurePosixPath, block: _Block) -> Iterator[Fault]:
    if block.level > MAX_HEADING_LEVEL:
        yield Fault(
            path,
            block.first_line,
            Rule.HEADING_DEPTH,
            f"a heading of level {block.level} goes below level {MAX_HEADING_LEVEL}"
            " (Part G, rule 10)",
        )


def _introduction_faults(
    path: PurePosixPath, block: _Block, previous: _Block | None
) -> Iterator[Fault]:
    # A list that continues the one before it after a blank line, as a loose list does, needs
    # no sentence of its own; a second table does, since each table stands apart.
    if previous is not None and previous.kind is block.kind is _Kind.LIST:
        return
    if previous is not None and previous.kind is _Kind.PARAGRAPH and previous.text.endswith(":"):
        return
    owners = frozenset() if previous is None else frozenset({previous.last_line})
    yield Fault(
        path,
        block.first_line,
        Rule.COLON_INTRODUCTION,
        f"a {block.kind.value} needs a sentence that ends in a colon right before it"
        " (channel 2, rule 2)",
        owners=owners,
    )


def check_page(path: PurePosixPath, text: str, index: DecisionIndex) -> list[Fault]:
    """Check a page of docs/ against every rule that applies to a page.

    Args:
        path: The page, relative to the repository, from which its links to decisions.md
            resolve.
        text: The page's Markdown.
        index: The decision history, from read_decisions.

    Returns:
        One fault per breach, in the order of the page.
    """
    faults: list[Fault] = []
    previous: _Block | None = None
    for block in _blocks(text):
        if block.kind is _Kind.HEADING:
            faults.extend(_heading_faults(path, block))
        elif block.kind is _Kind.PARAGRAPH:
            faults.extend(_paragraph_faults(path, block))
        elif block.kind in {_Kind.LIST, _Kind.TABLE}:
            faults.extend(_introduction_faults(path, block, previous))
            if block.kind is _Kind.TABLE:
                faults.extend(_cell_faults(path, block))
        faults.extend(_decision_faults(path, block, index))
        previous = block
    return sorted(faults, key=lambda fault: (fault.line, fault.rule.value))


# The pictographs of Unicode's blocks for emoji and for symbols and dingbats, the characters
# outside them that phones draw as emoji by default (watches and hourglasses, the fast-forward
# arrows, small squares, arrows, big squares, the star and the circle), and U+FE0F, the
# selector that turns any other character into an emoji.
_EMOJI: Final = (
    (0x1F000, 0x1FAFF),
    (0x2600, 0x27BF),
    (0x231A, 0x231B),
    (0x23E9, 0x23F3),
    (0x25FD, 0x25FE),
    (0x2B05, 0x2B07),
    (0x2B1B, 0x2B1C),
    (0x2B50, 0x2B50),
    (0x2B55, 0x2B55),
    (0xFE0F, 0xFE0F),
)
# The line that Claude Code appends to a pull request; the commit's co-author line is the
# attribution instead (D-1112).
_FOOTER: Final = re.compile(
    r"^\s*(?:co-authored-by|claude-session):|generated with\W+claude", re.IGNORECASE
)


def _has_emoji(line: str) -> bool:
    return any(low <= ord(char) <= high for char in line for low, high in _EMOJI)


def check_body(path: PurePosixPath, text: str, index: DecisionIndex) -> list[Fault]:
    """Check a pull request's body against the rules on decisions, emoji and footers.

    Args:
        path: The name to print for the body.
        text: The body's Markdown.
        index: The decision history, from read_decisions.

    Returns:
        One fault per breach, in the order of the body.
    """
    faults: list[Fault] = []
    fenced = False
    for number, line in enumerate(text.splitlines(), start=1):
        fenced = fenced != bool(_FENCE.match(line))
        if _has_emoji(line):
            faults.append(
                Fault(path, number, Rule.EMOJI, "a pull request carries no emoji (D-1112)")
            )
        if _FOOTER.search(line):
            faults.append(
                Fault(
                    path,
                    number,
                    Rule.ATTRIBUTION_FOOTER,
                    "a pull request carries no attribution footer; the commit's co-author"
                    " line is the attribution (D-1112)",
                )
            )
        if not fenced:
            faults.extend(_mention_faults(path, number, line, index, from_body=True))
    return faults


def _pages(paths: Sequence[Path]) -> Iterator[Path]:
    for path in paths:
        yield from sorted(path.rglob("*.md")) if path.is_dir() else [path]


def _own(faults: list[Fault], changes: Changes | None) -> list[Fault]:
    if changes is None:
        return faults
    return [fault for fault in faults if changes.touches(fault.path, fault.owners | {fault.line})]


def _print(line: str) -> None:
    print(line)  # noqa: T201 -- the check's output is the list of faults that the writer reads.


def main(argv: Sequence[str] | None = None) -> int:
    """Report every fault of the pages and of the body.

    Args:
        argv: The command-line arguments without the program's name.

    Returns:
        0 when no rule is broken, 1 when a fault was found and 2 when the check cannot run:
        no decision history, or a base that git cannot compare with.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.docs_rules", description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path, help="Markdown files or folders to check")
    parser.add_argument("--body", type=Path, help="the pull request's body, a Markdown file")
    parser.add_argument(
        "--decisions", type=Path, default=Path(DECISIONS_PAGE), help="the decision history"
    )
    parser.add_argument(
        "--since", metavar="BASE", help="report only lines written since this commit"
    )
    arguments = parser.parse_args(argv)
    if not arguments.decisions.is_file():
        # Windows writes «\» between folders, so the message names the file with «/», as a
        # fault names its page, and reads the same on each system that runs the tool (D-1047).
        _complain(f"{arguments.decisions.as_posix()}: no decision history to link to")
        return 2
    index = read_decisions(arguments.decisions.read_text(encoding="utf-8"))
    try:
        changes = read_changes(arguments.since, arguments.paths) if arguments.since else None
    except RuntimeError as error:
        _complain(str(error))
        return 2
    faults = [
        fault
        for page in _pages(arguments.paths)
        for fault in _own(
            check_page(PurePosixPath(page.as_posix()), page.read_text(encoding="utf-8"), index),
            changes,
        )
    ]
    if arguments.body is not None:
        body = arguments.body.read_text(encoding="utf-8")
        faults.extend(check_body(PurePosixPath(arguments.body.as_posix()), body, index))
    for fault in faults:
        _print(fault.describe())
    return 1 if faults else 0


def _complain(message: str) -> None:
    print(message, file=sys.stderr)  # noqa: T201 -- the writer must see why the check cannot run.


if __name__ == "__main__":
    sys.exit(main())
