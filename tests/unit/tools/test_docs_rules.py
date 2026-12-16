"""Tests of the rules that the writing check decides over docs/ and a pull request's body.

Each rule has pages that pass and pages that fail, since a rule that fails nothing, or fails
everything, would leave the writing directive unchecked (D-1105, D-1117, D-1112).
"""

from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.support.docs_rules import DECISIONS, INDEX, PHASE_ONE, RULES, paragraph
from tools import docs_rules
from tools.docs_changes import Changes
from tools.docs_rules import (
    DecisionIndex,
    Rule,
    check_page,
    count_sentences,
    main,
    read_decisions,
)

if TYPE_CHECKING:
    from collections.abc import MutableMapping

PAGE = PurePosixPath("docs/page.md")
DECISIONS_PAGE = PurePosixPath("docs/decisions.md")


def _faults(text: str, path: PurePosixPath = PAGE, index: DecisionIndex = INDEX) -> list[str]:
    return [f"{fault.line}:{fault.rule.value}" for fault in check_page(path, text, index)]


def _only(rule: Rule, text: str, path: PurePosixPath = PAGE) -> list[int]:
    return [fault.line for fault in check_page(path, text, INDEX) if fault.rule is rule]


def _table(cell: str) -> str:
    return (
        f"The following table gives one row:\n\n| Term | Meaning |\n| --- | --- |\n| {cell} | x |\n"
    )


def test_the_decision_index_holds_each_heading_and_the_sections_that_name_a_decision() -> None:
    assert INDEX.anchors == {"decision-history", PHASE_ONE, RULES}
    assert INDEX.holders == {
        "D-032": {PHASE_ONE},
        "D-033": {PHASE_ONE},
        "D-1063": {RULES},
        "D-1066": {RULES},
    }


def test_the_decisions_of_an_index_cannot_be_changed_by_the_one_who_reads_them() -> None:
    holders = cast("MutableMapping[str, frozenset[str]]", INDEX.holders)

    with pytest.raises(TypeError):
        holders["D-1000"] = frozenset({RULES})


def test_a_decision_named_outside_a_table_headed_decision_has_no_holder() -> None:
    text = (
        "## One\n\nA paragraph that names D-1000.\n\n| Name | A |\n| --- | --- |\n| D-1001 | x |\n"
    )

    assert read_decisions(text).holders == {}


@pytest.mark.parametrize("rule", list(Rule), ids=lambda rule: rule.value)
def test_each_rule_is_named_on_the_page_of_the_checks_as_a_fault_prints_it(rule: Rule) -> None:
    page = (Path(__file__).resolve().parents[3] / "docs" / "checks.md").read_text(encoding="utf-8")

    assert f"`{rule.value}`" in page


def test_a_repeated_heading_takes_the_number_that_github_gives_its_anchor() -> None:
    text = "# Page\n\n## Notes\n\n## Notes\n\n## Notes\n\n## Notes 1\n"

    assert read_decisions(text).anchors == {"page", "notes", "notes-1", "notes-2", "notes-1-1"}


def test_an_anchor_drops_the_marks_of_its_heading_as_github_does() -> None:
    text = "## The `check` of **bold** and [a link](x.md), 1.1: «ok»\n\n## A pre-commit hook ##\n"

    assert read_decisions(text).anchors == {
        "the-check-of-bold-and-a-link-11-ok",
        "a-pre-commit-hook",
    }


def test_a_decision_named_in_two_sections_has_both_as_holders() -> None:
    table = "| Decision | A |\n| --- | --- |\n| {} | x |\n"
    text = f"## One\n\n{table.format('D-1000')}\n## Two\n\n{table.format('D-1000, D-1001')}"

    assert read_decisions(text).holders["D-1000"] == {"one", "two"}


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("docs/page.md", f"The rule is [D-1063](decisions.md#{RULES}).\n"),
        ("docs/design/page.md", f"The rule is [D-1063](../decisions.md#{RULES}).\n"),
        (
            "docs/page.md",
            f"From [D-032](decisions.md#{PHASE_ONE}) to [D-033](decisions.md#{PHASE_ONE}).\n",
        ),
        ("docs/page.md", f"A decision that no table names, [D-1000](decisions.md#{RULES}).\n"),
        ("docs/page.md", f"## The tools of [D-1063](decisions.md#{RULES})\n"),
        ("docs/page.md", "The code names `D-1063` as a word of code.\n"),
        ("docs/page.md", "```text\nD-1063\n```\n"),
        ("docs/page.md", "- Item\n  ```sh\n  D-1063\n  ```\n"),
        ("docs/page.md", "~~~text\nD-1063\n~~~\n"),
        ("docs/page.md", "<!-- D-1063 -->\n"),
        ("docs/page.md", "<!--\nD-1063\n-->\n"),
        ("docs/page.md", f'The rule is [D-1063](decisions.md#{RULES} "its heading").\n'),
        ("docs/page.md", "The names PD-1063, D-12345 and D-12 are no decision.\n"),
        ("docs/page.md", "The codes UC-14 and QA-4 name no decision.\n"),
        ("docs/decisions.md", f"The rule is [D-1063](#{RULES}).\n"),
    ],
    ids=[
        "link from the docs folder",
        "link from a subfolder",
        "a range of two links",
        "a decision no table names",
        "a heading with the link",
        "code span",
        "fenced block",
        "fenced block inside a list item",
        "fenced block of tildes",
        "comment",
        "comment over three lines",
        "a link with a title",
        "names that only look like a decision",
        "other codes",
        "link in the page itself",
    ],
)
def test_a_decision_that_links_to_its_heading_passes(path: str, text: str) -> None:
    assert _only(Rule.DECISION_LINK, text, PurePosixPath(path)) == []


@pytest.mark.parametrize(
    ("path", "text", "reason"),
    [
        ("docs/page.md", "The rule is D-1063.\n", "without a link"),
        ("docs/page.md", "The rule is **D-1063**.\n", "without a link"),
        ("docs/page.md", f"[D-1063](other.md#{RULES})\n", "must point to decisions.md"),
        ("docs/design/page.md", f"[D-1063](decisions.md#{RULES})\n", "must point to decisions.md"),
        ("docs/page.md", f"[D-1063](#{RULES})\n", "must point to decisions.md"),
        ("docs/page.md", "[D-1063](decisions.md)\n", "must end in the anchor"),
        ("docs/page.md", "[D-1063](decisions.md#no-such-heading)\n", "is no heading"),
        ("docs/page.md", f"[D-1063](decisions.md#{PHASE_ONE})\n", f"sits under «#{RULES}»"),
        (
            "docs/page.md",
            f"[D-1063 and D-032](decisions.md#{RULES})\n",
            f"sits under «#{PHASE_ONE}»",
        ),
        ("docs/decisions.md", "The rule is D-1063.\n", "without a link"),
        ("docs/page.md", "## The tools of D-1063\n", "without a link"),
        ("docs/page.md", "> The rule is D-1063.\n", "without a link"),
        ("docs/page.md", "<p>The rule is D-1063.</p>\n", "without a link"),
        ("docs/page.md", f"[a link](decisions.md#{RULES})D-1063\n", "without a link"),
        ("docs/page.md", "The code `a` names D-1063, and `b` does not.\n", "without a link"),
        ("docs/page.md", "[D-1063]()\n", "must point to decisions.md"),
        ("docs/page.md", "The rule is D-1063.\n# Next\n", "without a link"),
        ("docs/page.md", "The rule is D-1063.\n# Next\nMore.\n", "without a link"),
    ],
    ids=[
        "no link",
        "bold, no link",
        "another page",
        "a folder with no decisions.md",
        "an anchor of the page itself",
        "no anchor",
        "an anchor that is no heading",
        "the section of another decision",
        "one link for two decisions",
        "no link in the page itself",
        "no link in a heading",
        "no link in a block quote",
        "no link in a line of HTML",
        "a mention right after a link",
        "a decision between two code spans",
        "a link with no target",
        "a heading ends the page",
        "a heading and text right after it",
    ],
)
def test_a_decision_without_the_link_to_its_heading_fails_on_its_line(
    path: str, text: str, reason: str
) -> None:
    faults = [
        fault
        for fault in check_page(PurePosixPath(path), text, INDEX)
        if fault.rule is Rule.DECISION_LINK
    ]

    assert [(fault.line, reason in fault.message) for fault in faults] == [(1, True)]


@pytest.mark.parametrize(
    "comment", ["<!-- a note -->\n", "<!--\nnote\n-->\n"], ids=["one line", "three lines"]
)
def test_a_page_is_read_again_after_a_comment_closes(comment: str) -> None:
    text = f"{comment}\nThe rule is D-1063.\n"

    assert _only(Rule.DECISION_LINK, text) == [comment.count("\n") + 2]


def test_a_second_mention_on_a_line_fails_when_only_the_first_links() -> None:
    text = f"[D-1063](decisions.md#{RULES}) and D-1066.\n"

    assert _only(Rule.DECISION_LINK, text) == [1]


def test_the_first_cell_of_a_decision_table_in_the_history_is_the_entry_and_links_to_nothing() -> (
    None
):
    text = (
        "The following decisions govern the code:\n\n"
        "| Decision | What it decided | Why |\n| --- | --- | --- |\n"
        f"| D-1063, D-1066 | See [D-1047](#{RULES}) and D-1066 | D-1051 says so. |\n"
    )

    assert _faults(text, DECISIONS_PAGE) == ["5:decision-link", "5:decision-link"]


def test_a_decision_table_of_another_page_gets_no_such_exemption() -> None:
    text = "The following list holds:\n\n| Decision | A |\n| --- | --- |\n| D-1063 | x |\n"

    assert _only(Rule.DECISION_LINK, text) == [5]


def test_a_table_of_the_history_under_another_header_gets_no_such_exemption() -> None:
    text = "The following terms follow:\n\n| Term | A |\n| --- | --- |\n| D-1063 | x |\n"

    assert _only(Rule.DECISION_LINK, text, DECISIONS_PAGE) == [5]


@pytest.mark.parametrize(
    ("text", "count"),
    [
        ("", 0),
        ("   ", 0),
        ("12 / 34", 0),
        ("One sentence.", 1),
        ("No full stop at the end", 1),
        ("One. Two. Three.", 3),
        ("Is it so? Yes! Done.", 3),
        ("Use «quotes». Then stop.", 2),
        ('He wrote "Stop." Then left.', 2),
        ("He wrote «Stop.» Then left.", 2),
        ("He wrote “Stop.” Then left.", 2),
        ("He wrote (Stop.) Then left.", 2),
        ("He wrote [Stop.] Then left.", 2),
        ("He wrote «Stop.» then left.", 1),
        ('Stop. "Then" left.', 2),
        ("Stop. «Then» left.", 2),
        ("Stop. “Then” left.", 2),
        ("Stop. (Then) left.", 2),
        ("Stop. [Then] left.", 2),
        ("Stop. ¿Qué pasó?", 2),
        ("Stop. ¡Ya está!", 2),
        ("Stop. Él left.", 2),
        ("One. Two. | Three.", 3),
        ("<kbd>A.</kbd> B.", 2),
        ("Read `docs/a.md`. Then stop.", 2),
        ("Read the page. `docs/a.md` is the page.", 2),
        ("Read the page. `docs/a.md`. Then stop.", 3),
        ("Read the page. gitleaks scans it. commitlint checks the message.", 3),
        ("mypy checks. Ruff lints. pytest runs.", 3),
        ("The path `a.b. C` is code.", 1),
        ("See [the page. It helps](page.md) for more.", 2),
        ("The link [text](https://example.org/a.html) ends here.", 1),
        ("See e.g. Ch. 3 and Fig. 2 for it.", 1),
        ("Use a tool, e.g. The first one.", 1),
        ("Name a case, i.e. The first one.", 1),
        ("Compare a rule vs. The other one.", 1),
        ("Compare the page cf. The other one.", 1),
        ("Smith et al. Wrote it.", 1),
        ("Cf. The other rule.", 1),
        ("See e.g. the first rule.", 1),
        ("Cats, dogs, etc. and birds.", 1),
        ("Cats, dogs, etc. Then stop.", 2),
        ("Cats, dogs, etc. `x` and birds.", 1),
        ("ñ", 1),
        ("The ratio is 4.5 to 1. The next row follows.", 2),
        ("Use the rule (see D-1063). Then stop.", 2),
        ("First.<br>Second.<br>Third.", 3),
        ("A **bold** claim. An _italic_ one.", 2),
    ],
)
def test_sentences_end_at_a_full_stop_before_a_letter(text: str, count: int) -> None:
    assert count_sentences(text) == count


@given(
    sentences=st.integers(min_value=1, max_value=20),
    wrap=st.sampled_from(["{}", "**{}**", "[{}](page.md)", "_{}_"]),
)
def test_the_count_of_n_sentences_is_n_whatever_the_markup_around_them(
    sentences: int, wrap: str
) -> None:
    text = " ".join(wrap.format("The check reads the page.") for _ in range(sentences))

    assert count_sentences(text) == sentences


@pytest.mark.parametrize(
    ("cell", "faults"),
    [
        ("One. Two.", []),
        ("One sentence only.", []),
        ("One. Two. Three.", [5]),
        ("One.<br>Two.<br>Three.", [5]),
        ("`code. With. Stops.`", []),
        ("A path `docs/a.md`. Another. Third.", [5]),
        ("See e.g. Ch. 3. Then Fig. 4.", []),
    ],
)
def test_a_table_cell_holds_at_most_two_sentences(cell: str, faults: list[int]) -> None:
    assert _only(Rule.CELL_SENTENCES, _table(cell)) == faults


def test_an_item_of_a_list_is_no_table_cell() -> None:
    text = "The following list names things:\n\n- One. Two. Three.\n"

    assert _only(Rule.CELL_SENTENCES, text) == []


def test_a_table_indented_by_two_spaces_is_still_a_table() -> None:
    text = "The following table gives rows:\n\n  | A |\n  | --- |\n  | One. Two. Three. |\n"

    assert _faults(text) == ["5:cell-sentences"]


def test_a_line_with_a_bar_inside_it_is_no_table_row() -> None:
    assert _faults(f"{paragraph(8)} A bar | inside.\n") == ["1:paragraph-sentences"]


def test_a_column_title_counts_as_a_cell_and_the_delimiter_row_does_not() -> None:
    head = "| One. Two. Three. | B |\n| --- | :---: |\n| a | b |\n"
    text = f"The following table gives one row:\n\n{head}"

    assert _only(Rule.CELL_SENTENCES, text) == [3]


@pytest.mark.parametrize(
    "cell", [r"One. Two. \| Three.", r"One. A bar \| and two. Three."], ids=["after two", "inside"]
)
def test_a_bar_that_a_backslash_escapes_stays_inside_its_cell(cell: str) -> None:
    assert _only(Rule.CELL_SENTENCES, _table(cell)) == [5]


def test_a_bar_inside_a_code_span_splits_the_cell_as_github_splits_it() -> None:
    assert _only(Rule.CELL_SENTENCES, _table("One. `a|b` Two. Three.")) == []


def test_the_faults_of_a_page_come_in_the_order_of_its_lines() -> None:
    rows = "| A | B |\n| --- | --- |\n| D-1063 | x |\n| One. Two. Three. | x |\n"
    text = f"The following table gives rows:\n\n{rows}"

    assert _faults(text) == ["5:decision-link", "6:cell-sentences"]


def test_a_cell_fault_names_the_count_and_the_rule_of_the_directive() -> None:
    [fault] = check_page(PAGE, _table("One. Two. Three. Four."), INDEX)

    assert fault.describe() == (
        "docs/page.md:5: cell-sentences: a table cell holds 4 sentences; keep it to 2"
        " (channel 2, rule 20)"
    )


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            "[D-1063](other.md#x)\n",
            "the link of D-1063 must point to decisions.md, not to «other.md#x» (D-1117)",
        ),
        (
            "[D-1063](decisions.md)\n",
            "the link of D-1063 must end in the anchor of its heading (D-1117)",
        ),
        (
            "[D-1063](decisions.md#nope)\n",
            "the anchor «#nope» of D-1063 is no heading of decisions.md (D-1117)",
        ),
        (
            f"[D-1063](decisions.md#{PHASE_ONE})\n",
            f"D-1063 sits under «#{RULES}» in decisions.md, not under «#{PHASE_ONE}» (D-1117)",
        ),
        (
            "D-1063\n",
            "D-1063 names a decision without a link to its heading in decisions.md (D-1117)",
        ),
    ],
    ids=["another page", "no anchor", "no such heading", "another section", "no link"],
)
def test_a_decision_fault_says_what_to_change(text: str, message: str) -> None:
    [fault] = check_page(PAGE, text, INDEX)

    assert fault.describe() == f"docs/page.md:1: decision-link: {message}"


@pytest.mark.parametrize(("sentences", "faults"), [(1, []), (7, []), (8, [3])])
def test_a_paragraph_holds_at_most_seven_sentences(sentences: int, faults: list[int]) -> None:
    text = f"# Title\n\n{paragraph(sentences)}\n"

    assert _only(Rule.PARAGRAPH_SENTENCES, text) == faults


def test_a_paragraph_of_several_lines_counts_all_its_lines_and_names_the_first() -> None:
    first, second = paragraph(5), paragraph(5)
    text = f"# Title\n\n{first}\n{second}\n"

    [fault] = check_page(PAGE, text, INDEX)

    assert (fault.line, set(fault.owners)) == (3, {3, 4})


def test_a_fault_of_structure_names_its_rule_of_the_directive() -> None:
    text = f"# A\n\n#### Deep\n\n{paragraph(8)}\n\n- One.\n"

    assert [fault.describe() for fault in check_page(PAGE, text, INDEX)] == [
        "docs/page.md:3: heading-depth: a heading of level 4 goes below level 3 (Part G, rule 10)",
        (
            "docs/page.md:5: paragraph-sentences: a paragraph holds 8 sentences; keep it to 7"
            " (channel 2, rule 5)"
        ),
        (
            "docs/page.md:7: colon-introduction: a list needs a sentence that ends in a colon"
            " right before it (channel 2, rule 2)"
        ),
    ]


def test_a_list_and_a_fenced_block_are_no_paragraph_of_many_sentences() -> None:
    text = (
        f"The following steps run in order:\n\n- {paragraph(9)}\n\n```text\n{paragraph(9)}\n```\n"
    )

    assert _only(Rule.PARAGRAPH_SENTENCES, text) == []


def test_an_html_comment_ends_the_paragraph_before_it() -> None:
    text = f"{paragraph(4)}\n<!-- a note -->\n{paragraph(4)}\n"

    assert _only(Rule.PARAGRAPH_SENTENCES, text) == []


@pytest.mark.parametrize("fence", ["```", "~~~"], ids=["backticks", "tildes"])
def test_a_fenced_block_that_holds_nothing_still_ends_the_paragraph_before_it(fence: str) -> None:
    text = f"{paragraph(4)}\n{fence}\n{fence}\n{paragraph(4)}\n"

    assert _only(Rule.PARAGRAPH_SENTENCES, text) == []


def test_text_indented_by_four_spaces_or_a_tab_is_code_and_by_two_spaces_a_paragraph() -> None:
    def faults(indent: str) -> list[int]:
        return _only(Rule.PARAGRAPH_SENTENCES, f"A sentence.\n\n{indent}{paragraph(9)}\n")

    assert (faults("    "), faults("\t"), faults("  ")) == ([], [], [3])


@pytest.mark.parametrize(
    "text",
    [
        f"> {paragraph(8)}\n",
        f"<p>{paragraph(8)}</p>\n",
        f"{paragraph(7)}\n[a]: https://example.org/a\n",
    ],
    ids=["a block quote", "a line of HTML", "a reference definition"],
)
def test_a_block_quote_a_line_of_html_and_a_reference_definition_are_no_paragraph(
    text: str,
) -> None:
    assert _only(Rule.PARAGRAPH_SENTENCES, text) == []


def _split_by(line: str) -> list[int]:
    # Five sentences on each side leave nine when the line joins them, even when the line's
    # «<» hides the full stop before it from the count.
    return _only(Rule.PARAGRAPH_SENTENCES, f"{paragraph(5)}\n{line}\n{paragraph(5)}\n")


# The tags at which CommonMark 0.31 opens an HTML block (start condition 6), copied from its
# specification so that a slip in the pattern shows.
COMMONMARK_BLOCK_TAGS = (
    "address article aside base basefont blockquote body caption center col colgroup dd details"
    " dialog dir div dl dt fieldset figcaption figure footer form frame frameset h1 h2 h3 h4 h5"
    " h6 head header hr html iframe legend li link main menu menuitem nav noframes ol optgroup"
    " option p param search section summary table tbody td tfoot th thead title tr track ul"
)


def test_a_line_that_starts_with_a_tag_of_an_html_block_ends_the_paragraph_before_it() -> None:
    tags = COMMONMARK_BLOCK_TAGS.split()

    assert [tag for tag in tags if _split_by(f"<{tag}>") != []] == []


@pytest.mark.parametrize(
    "line",
    [
        "</p>",
        "<DIV>",
        '<div class="a">',
        "<div",
        "<hr/>",
        "<pre>",
        "<pre",
        '<pre class="a">',
        "<script>",
        "<style>",
        "<textarea>",
        "<!DOCTYPE html>",
        "<?php",
    ],
)
def test_a_line_that_opens_an_html_block_ends_the_paragraph_before_it(line: str) -> None:
    assert _split_by(line) == []


@pytest.mark.parametrize(
    "line",
    ["<kbd>Key</kbd>", "<https://example.org>", "</span>", "<divx>", "<h7>", "<pre-x>"],
    ids=["an inline tag", "an autolink", "a closing inline tag", "divx", "h7", "pre-x"],
)
def test_a_line_that_starts_with_any_other_tag_stays_in_its_paragraph(line: str) -> None:
    assert _split_by(line) == [1]


@pytest.mark.parametrize(
    ("mark", "faults"),
    [("---", [3]), ("***", [3]), ("___", [3]), ("-----", [3]), ("--", [])],
    ids=["hyphens", "stars", "underscores", "five hyphens", "two hyphens"],
)
def test_a_thematic_break_of_three_marks_ends_the_list_before_it(
    mark: str, faults: list[int]
) -> None:
    text = f"- One.\n{mark}\n{paragraph(8)}\n"

    assert _only(Rule.PARAGRAPH_SENTENCES, text) == faults


def test_a_line_that_starts_with_three_hyphens_and_goes_on_is_no_thematic_break() -> None:
    assert _only(Rule.PARAGRAPH_SENTENCES, f"--- {paragraph(8)}\n") == [1]


def test_the_lines_that_wrap_a_list_item_are_no_paragraph() -> None:
    text = f"The following steps run in order:\n\n1. A step that wraps\n{paragraph(9)}\n"

    assert _only(Rule.PARAGRAPH_SENTENCES, text) == []


@pytest.mark.parametrize(
    ("text", "faults"),
    [
        ("# One\n\n## Two\n\n### Three\n", []),
        ("#### Four\n", [1]),
        ("### Three\n\n##### Five\n", [3]),
        ("```text\n#### Four\n```\n", []),
        ("#hashtag and #### inside a line\n", []),
        ("###### Six\n", [1]),
        ("####### Seven hashes are no heading\n", []),
        ("####tag\n", []),
    ],
)
def test_a_heading_goes_no_deeper_than_level_three(text: str, faults: list[int]) -> None:
    assert _only(Rule.HEADING_DEPTH, text) == faults


@pytest.mark.parametrize(
    "text",
    [
        "The following table gives rows:\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n",
        "The following steps run in order:\n\n1. First.\n2. Second.\n",
        "The check reads two things. The following list names them:\n\n- One.\n- Two.\n",
        "The following list names\nthree things:\n\n- One.\n",
        "The following list names things:\n\n<!-- a note for editors -->\n\n- One.\n",
        "A key is pressed:\n<kbd>Key</kbd> names it:\n\n- One.\n",
        "The following list names things:\n\n- One.\n\n- Two, after a blank line.\n",
        "The following list names things:\n\n- One.\n  - A nested item.\n  - Another.\n- Two.\n",
        "The following list names things:\n\n- One.\n  ```sh\n  command\n  ```\n- Two.\n",
    ],
    ids=[
        "table",
        "numbered list",
        "second sentence",
        "two lines",
        "comment",
        "line that starts with an inline tag",
        "loose list",
        "nested",
        "code in item",
    ],
)
def test_a_list_or_a_table_after_a_sentence_that_ends_in_a_colon_passes(text: str) -> None:
    assert _only(Rule.COLON_INTRODUCTION, text) == []


@pytest.mark.parametrize(
    ("text", "faults"),
    [
        ("The following table gives rows.\n\n| A |\n| --- |\n| 1 |\n", [3]),
        ("The following list names things.\n\n- One.\n", [3]),
        ("## Heading\n\n| A |\n| --- |\n| 1 |\n", [3]),
        ("## Heading\n\n- One.\n", [3]),
        ("- One.\n", [1]),
        ("| A |\n| --- |\n", [1]),
        ("The following list names things:\n\n- One.\n\n| A |\n| --- |\n", [5]),
        ("The following table gives rows:\n\n| A |\n| --- |\n\nThe list follows:\n\n- One.\n", []),
        ("A sentence.\n\n```text\ncode\n```\n\n- One.\n", [7]),
        ("Note: the list follows.\n\n- One.\n", [3]),
        ("## What follows:\n\n- One.\n", [3]),
        ("> A quote that ends in a colon:\n\n- One.\n", [3]),
        ("The steps run:\n\n- An item that ends in a colon:\n\n| A |\n| --- |\n", [5]),
        ("The following table gives rows:\n\n| A |\n| --- |\n\n| B |\n| --- |\n", [6]),
        ("The following list names things:\n\n---\n\n- One.\n", [5]),
        ("The following list names things:\n\n> A quote.\n\n- One.\n", [5]),
        ("The following list names things:\n\n<div>\n\n- One.\n", [5]),
        ("A sentence.\n\n* One.\n", [3]),
        ("A sentence.\n\n+ One.\n", [3]),
        ("A sentence.\n\n1) One.\n", [3]),
        ("A sentence.\n\n100. One.\n", [3]),
        ("A sentence.\n  - One.\n", [2]),
    ],
    ids=[
        "table after a full stop",
        "list after a full stop",
        "table after a heading",
        "list after a heading",
        "list first in the file",
        "table first in the file",
        "table right after a list",
        "each block has its own sentence",
        "code between",
        "a colon inside the sentence",
        "list after a heading that ends in a colon",
        "list after a quote that ends in a colon",
        "table after an item that ends in a colon",
        "a second table after a blank line",
        "list after a thematic break",
        "list after a block quote",
        "list after a line of HTML",
        "list of stars",
        "list of plus signs",
        "list of numbers and a bracket",
        "list numbered with three digits",
        "list indented by two spaces",
    ],
)
def test_a_list_or_a_table_after_anything_else_fails_on_its_first_line(
    text: str, faults: list[int]
) -> None:
    assert _only(Rule.COLON_INTRODUCTION, text) == faults


def test_a_missing_colon_belongs_to_the_block_and_to_the_sentence_above_it() -> None:
    [fault] = check_page(PAGE, "The check runs.\nIt reads files.\n\n- One.\n", INDEX)

    assert (fault.line, set(fault.owners)) == (4, {2})


def _arrange(folder: Path, pages: dict[str, str], *, history: str = DECISIONS) -> None:
    (folder / "docs").mkdir(parents=True, exist_ok=True)
    (folder / "docs" / "decisions.md").write_text(history, encoding="utf-8")
    for name, text in pages.items():
        page = folder / "docs" / name
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(text, encoding="utf-8")


def test_a_clean_page_passes_with_no_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _arrange(tmp_path, {"clean.md": "# Clean\n\nOne sentence.\n"})
    monkeypatch.chdir(tmp_path)

    status = main(["docs"])

    assert (status, capsys.readouterr().out) == (0, "")


def test_each_fault_prints_its_page_line_and_rule_and_fails_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _arrange(tmp_path, {"a/page.md": "# Page\n\nThe rule is D-1063.\n\n#### Deep\n"})
    monkeypatch.chdir(tmp_path)

    status = main(["docs"])

    printed = capsys.readouterr().out.splitlines()
    assert status == 1
    assert [line.split(": ")[0:2] for line in printed] == [
        ["docs/a/page.md:3", "decision-link"],
        ["docs/a/page.md:5", "heading-depth"],
    ]


def test_a_folder_gives_every_page_under_it_in_the_order_of_their_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    bare = "# Page\n\nThe rule is D-1063.\n"
    _arrange(tmp_path, {"b.md": bare, "a/z.md": bare, "a/y.md": bare, "notes.txt": bare})
    monkeypatch.chdir(tmp_path)

    main(["docs"])

    printed = [line.split(":")[0] for line in capsys.readouterr().out.splitlines()]
    assert printed == ["docs/a/y.md", "docs/a/z.md", "docs/b.md"]


def test_a_file_named_on_the_command_line_is_read_as_a_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    bare = "# Page\n\nThe rule is D-1063.\n"
    _arrange(tmp_path, {"a.md": bare, "b.md": bare})
    monkeypatch.chdir(tmp_path)

    status = main(["docs/b.md"])

    printed = [line.split(":")[0] for line in capsys.readouterr().out.splitlines()]
    assert (status, printed) == (1, ["docs/b.md"])


def test_a_body_is_checked_beside_the_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _arrange(tmp_path, {"clean.md": "# Clean\n\nOne sentence.\n"})
    (tmp_path / "body.md").write_text("Closes #1\n\n✅ done\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    status = main(["--body", "body.md", "docs"])

    assert status == 1
    assert capsys.readouterr().out.startswith("body.md:3: emoji:")


def test_a_run_without_the_decision_history_cannot_judge_links_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "docs").mkdir()
    monkeypatch.chdir(tmp_path)

    status = main(["docs"])

    assert (status, capsys.readouterr().err) == (
        2,
        "docs/decisions.md: no decision history to link to\n",
    )


def test_a_history_named_by_option_replaces_the_default_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    other = "## Elsewhere\n\n| Decision | A |\n| --- | --- |\n| D-1063 | x |\n"
    (tmp_path / "history.md").write_text(other, encoding="utf-8")
    _arrange(tmp_path, {"p.md": "# P\n\n[D-1063](decisions.md#elsewhere)\n"}, history="# Empty\n")
    monkeypatch.chdir(tmp_path)

    status = main(["--decisions", "history.md", "docs/p.md"])

    assert (status, capsys.readouterr().out) == (0, "")


def test_with_a_base_only_the_faults_on_lines_the_branch_wrote_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    older = "# Old\n\nThe rule is D-1063.\n\nThe rule is D-1066.\n"
    _arrange(tmp_path, {"old.md": older, "new.md": "# New\n\nThe rule is D-1063.\n"})
    monkeypatch.chdir(tmp_path)
    changes = Changes(
        {PurePosixPath("docs/old.md"): frozenset({5})}, frozenset({PurePosixPath("docs/new.md")})
    )
    asked: list[tuple[str, list[Path]]] = []

    def read_changes(base: str, paths: list[Path]) -> Changes:
        asked.append((base, paths))
        return changes

    monkeypatch.setattr(docs_rules, "read_changes", read_changes)

    status = main(["--since", "abc123", "docs"])

    printed = [line.split(": ")[0] for line in capsys.readouterr().out.splitlines()]
    assert (status, printed) == (1, ["docs/new.md:3", "docs/old.md:5"])
    assert asked == [("abc123", [Path("docs")])]


def test_a_paragraph_is_the_branchs_own_when_it_wrote_any_of_its_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    long = "\n".join(f"Sentence {number}." for number in range(1, 10))
    _arrange(tmp_path, {"p.md": f"# P\n\n{long}\n"})
    monkeypatch.chdir(tmp_path)
    own = Changes({PurePosixPath("docs/p.md"): frozenset({9})}, frozenset())
    monkeypatch.setattr(docs_rules, "read_changes", lambda *_: own)

    status = main(["--since", "abc123", "docs"])

    assert status == 1
    assert capsys.readouterr().out.startswith("docs/p.md:3: paragraph-sentences")


def test_a_comparison_that_git_cannot_make_fails_the_check_and_says_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _arrange(tmp_path, {"clean.md": "# Clean\n\nOne sentence.\n"})
    monkeypatch.chdir(tmp_path)

    def refuse(base: str, _paths: list[Path]) -> Changes:
        message = f"git diff failed: bad revision {base}"
        raise RuntimeError(message)

    monkeypatch.setattr(docs_rules, "read_changes", refuse)

    status = main(["--since", "nowhere", "docs"])

    assert (status, capsys.readouterr().err) == (2, "git diff failed: bad revision nowhere\n")
