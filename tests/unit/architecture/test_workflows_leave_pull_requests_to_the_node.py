"""Tests that no GitHub workflow starts on a pull request or on a push to a branch.

The node runs every check of a pull request through scripts/check.sh (D-1119), and GitHub's
machines run Windows, macOS and the installers (D-1047, D-1104). On 27 November 2026, GitHub
started to refuse every job of the repository, citing a failed payment or the spending limit.
Each refused run of the hosted pull-request job then stopped a merge, because the program
merges no head that carries a failed check (D-1114). A workflow may still start by hand, on a
schedule or on a push of a version tag.

Two more tests hold the starts that the project lead set on 27 November 2026: installers.yml
starts on a version tag or by hand, and systems.yml runs Windows every third day, macOS every
sixth day, and either by hand. A change to when GitHub's machines run then changes these tests
in the same pull request, where a reviewer sees it (D-1119).

pyproject.toml declares no YAML reader, so these tests read the block under the key `on` as
text. The reader knows the plain forms: one event name or a list of names on the line of `on`,
a block list of event names, and a block of event keys with their filter keys under them. It
refuses every other form instead of reading it wrongly, among them the following:

- on the line of `on`, a value other than one name or a list that closes there, such as a flow
  mapping `{push: {tags: [v1]}}`, an anchor, a folded scalar or a list over two lines;
- any value on an event's line, such as the flow mapping `{branches: [main]}` or an alias;
- a quoted event key, filter key or block list item, such as `"pull_request":` or `- "push"`;
- an event's list at the events' indentation, such as `- cron: '0 3 * * *'` under `schedule:`;
- a space before the colon of `on`, as in `on : push`.
"""

import itertools
import re
from pathlib import Path

import pytest

WORKFLOWS = Path(__file__).resolve().parents[3] / ".github" / "workflows"
# Both events run a workflow on every push to a pull request, from a fork or not.
PULL_REQUEST_EVENTS = frozenset({"pull_request", "pull_request_target"})
BRANCH_FILTERS = frozenset({"branches", "branches-ignore"})
TAG_FILTERS = frozenset({"tags", "tags-ignore"})
# YAML lets a workflow quote the key, since some readers take a bare `on` for the boolean true.
ON_LINE = re.compile(r"""^(?:on|"on"|'on'):(?P<rest>.*)$""")
# Event names and filter keys are plain words, such as `pull_request` or `branches-ignore`.
NAME = r"[A-Za-z_][\w-]*"
KEY_LINE = re.compile(rf"^(?P<indent> *)(?P<key>{NAME}):(?P<rest>.*)$")
ITEM_LINE = re.compile(rf"^(?P<indent> *)- *(?P<item>{NAME}) *$")
# An inline list may quote a name, as in `on: ["pull_request"]`.
FLOW_ITEM = re.compile(rf"""["']?(?P<name>{NAME})["']?""")


class UnreadableStartError(ValueError):
    """The reader cannot tell the events of a workflow from the text it was given."""

    def __init__(self, text: str) -> None:
        """Name the text under the key `on` that the reader does not parse.

        Args:
            text: The line or value that the reader stopped at, or the whole file when it
                found no key `on`.
        """
        super().__init__(f"the reader does not parse «{text}» as the starts of a workflow")


def _without_comment(line: str) -> str:
    """Give the line without its comment and without trailing spaces.

    A comment starts with `#` at the line's start or after a space. No key or event name under
    `on` holds a space before a `#`.
    """
    if line.lstrip().startswith("#"):
        return ""
    return line.split(" #", maxsplit=1)[0].rstrip()


def _indent(line: str) -> int:
    """Give the number of spaces that open the line."""
    return len(line) - len(line.lstrip(" "))


def _flow_names(value: str) -> list[str]:
    """Give the event names of an inline value of `on`, such as `push` or `[push, schedule]`.

    Raises:
        UnreadableStartError: When the value is neither one event name nor a list of names
            that closes with `]` on the line of `on`. A flow mapping, an anchor, a folded
            scalar and a list over two lines are such values.
    """
    listed = value.startswith("[") and value.endswith("]")
    names: list[str] = []
    for item in value[1:-1].split(",") if listed else [value]:
        if not item.strip():
            continue
        found = FLOW_ITEM.fullmatch(item.strip())
        if found is None:
            raise UnreadableStartError(value)
        names.append(found["name"])
    return names


def _filters(lines: list[str]) -> frozenset[str]:
    """Give the keys at the first level of an event's block, such as `tags` under `push`.

    YAML lets the list of a key start at the key's own indentation, so a line at that level
    that starts with `-` belongs to the key above it.

    Raises:
        UnreadableStartError: When a line at that level is neither a plain key nor such a list
            item. A quoted key is such a line, and it could hide a branch filter.
    """
    if not lines:
        return frozenset()
    level = min(_indent(line) for line in lines)
    keys: set[str] = set()
    for line in lines:
        if _indent(line) != level or line.lstrip().startswith("-"):
            continue
        found = KEY_LINE.match(line)
        if found is None:
            raise UnreadableStartError(line)
        keys.add(found["key"])
    return frozenset(keys)


def _event_blocks(workflow: str) -> dict[str, list[str]]:
    """Give each event that starts the workflow, with the lines of its block.

    Args:
        workflow: The text of a workflow file, whose key `on` begins at the first column.

    Returns:
        Each event's name, mapped to the lines below it without their comments, such as the
        lines of `tags` under `push`. An event written without a block maps to no line.

    Raises:
        UnreadableStartError: When the text has no key `on`, or writes its starts in a form
            that the module's docstring lists as refused.
    """
    lines = [_without_comment(line) for line in workflow.splitlines()]
    index = next((at for at, line in enumerate(lines) if ON_LINE.match(line)), None)
    if index is None:
        raise UnreadableStartError(workflow)
    inline = lines[index][lines[index].index(":") + 1 :].strip()
    if inline:
        return {name: [] for name in _flow_names(inline)}
    # The block ends at the next key that starts at the first column. YAML lets the items of a
    # list under `on` start there too.
    block = [
        line
        for line in itertools.takewhile(
            lambda line: not line or line[0] in " -", lines[index + 1 :]
        )
        if line
    ]
    if not block:
        return {}
    level = _indent(block[0])
    starts: dict[str, list[str]] = {}
    for at, line in enumerate(block):
        if _indent(line) != level:
            continue
        if (item := ITEM_LINE.match(line)) is not None:
            starts[item["item"]] = []
            continue
        found = KEY_LINE.match(line)
        if found is None:
            raise UnreadableStartError(line)
        # A value on the event's line, such as a flow mapping or an alias, would hide its
        # filters from this reader, so only a block below the event counts.
        if found["rest"].strip():
            raise UnreadableStartError(line)
        own = itertools.takewhile(lambda deeper: _indent(deeper) > level, block[at + 1 :])
        starts[found["key"]] = list(own)
    return starts


def _starts(workflow: str) -> dict[str, frozenset[str]]:
    """Give each event that starts the workflow, with the filter keys written under it.

    Args:
        workflow: The text of a workflow file, whose key `on` begins at the first column.

    Returns:
        Each event's name, mapped to the keys of its block, such as `tags` under `push`. An
        event written without a block maps to no key.

    Raises:
        UnreadableStartError: When the text has no key `on`, or writes its starts in a form
            that the module's docstring lists as refused.
    """
    return {event: _filters(lines) for event, lines in _event_blocks(workflow).items()}


def _hosted_starts(starts: dict[str, frozenset[str]]) -> frozenset[str]:
    """Give the events among the starts that run a hosted job for a pull request or a branch.

    A push counts only when it names no tag filter or names a branch filter too. GitHub runs a
    push that names only tags for tags alone, and ignores its path filters for a tag.
    """
    hosted = PULL_REQUEST_EVENTS.intersection(starts)
    push = starts.get("push")
    if push is not None and (not push & TAG_FILTERS or push & BRANCH_FILTERS):
        hosted |= {"push"}
    return hosted


@pytest.mark.parametrize(
    ("workflow", "hosted"),
    [
        pytest.param(
            "on:\n  pull_request:\n    branches: [main]\n    paths:\n      - src/**\n",
            ["pull_request"],
            id="a pull request to main",
        ),
        pytest.param(
            "on:\n  pull_request_target:\n  workflow_dispatch:\n",
            ["pull_request_target"],
            id="a pull request from a fork",
        ),
        pytest.param("on: push\n", ["push"], id="an inline push"),
        pytest.param(
            "on: [workflow_dispatch, pull_request]\n", ["pull_request"], id="an inline list"
        ),
        pytest.param('on: ["pull_request"]\n', ["pull_request"], id="a quoted name in a list"),
        pytest.param(
            "on: [workflow_dispatch, pull_request,]\n",
            ["pull_request"],
            id="an inline list that ends in a comma",
        ),
        # yamllint's rule «truthy» flags a bare key `on`, so many workflows quiet it there.
        pytest.param(
            "on: # yamllint disable-line rule:truthy\n  pull_request:\n",
            ["pull_request"],
            id="a comment on the line of on",
        ),
        pytest.param("on:\n  - push\n  - schedule\n", ["push"], id="a block list"),
        pytest.param(
            "on:\n- pull_request\njobs:\n", ["pull_request"], id="a block list at the first column"
        ),
        pytest.param('"on":\n  pull_request:\n', ["pull_request"], id="a quoted key"),
        pytest.param("on:\n  push:\n", ["push"], id="a push without filters"),
        pytest.param(
            "on:\n  push:\n    branches: [main]\n", ["push"], id="a push to a named branch"
        ),
        pytest.param(
            "on:\n  push:\n    branches-ignore: [main]\n",
            ["push"],
            id="a push to every branch but one",
        ),
        pytest.param(
            "on:\n  push:\n    paths:\n      - src/**\n",
            ["push"],
            id="a push that names paths only",
        ),
        pytest.param(
            "on:\n  push:\n    tags: [v1]\n    branches: [main]\n",
            ["push"],
            id="a push of tags and of a branch",
        ),
        pytest.param(
            "on:\n  push:\n    tags: [v1]\n    branches-ignore: [main]\n",
            ["push"],
            id="a push of tags and of every branch but one",
        ),
        pytest.param(
            "on:\n  workflow_dispatch:\n# moved to the node\n  pull_request:\n",
            ["pull_request"],
            id="a comment at the first column inside the block",
        ),
        pytest.param("on:\n  workflow_dispatch:\n", [], id="a start by hand"),
        pytest.param(
            "on:\n  schedule:\n    - cron: '0 3 */3 * *'\n  workflow_dispatch:\n"
            "    inputs:\n      system:\n        type: choice\n",
            [],
            id="a schedule and a start by hand with inputs",
        ),
        pytest.param(
            "on:\n  push:\n    tags:\n      - 'v[0-9]+.[0-9]+.[0-9]+'\n  workflow_dispatch:\n",
            [],
            id="a push of version tags",
        ),
        pytest.param(
            "on:\n  push:\n    tags:\n    - v1\n",
            [],
            id="a push of tags listed at the key's indentation",
        ),
        pytest.param(
            "on:\n  push:\n    tags: [v1,\n      v2]\n",
            [],
            id="a push of tags listed over two lines",
        ),
        pytest.param(
            "on:\n  push:\n    tags-ignore: [draft-*]\n", [], id="a push of every tag but some"
        ),
        pytest.param(
            "on:\n  push:\n    tags: [v1]\n    paths: [src/**]\n",
            [],
            id="a push of tags with paths, which a tag ignores",
        ),
        pytest.param(
            "on:\n  # pull_request: moved to the node\n  workflow_dispatch: # by hand only\n",
            [],
            id="a comment that names a pull request",
        ),
        pytest.param(
            "on:\n  workflow_dispatch:\n\njobs:\n  pull_request:\n    runs-on: ubuntu-24.04\n",
            [],
            id="a job named like the event after the block",
        ),
    ],
)
def test_the_reader_finds_each_start_that_runs_for_a_pull_request_or_a_branch(
    workflow: str, hosted: list[str]
) -> None:
    found = _hosted_starts(_starts(workflow))

    assert found == frozenset(hosted)


@pytest.mark.parametrize(
    "workflow",
    [
        pytest.param("on: {pull_request: {branches: [main]}}\n", id="a flow mapping of on"),
        pytest.param("on:\n  push: {branches: [main]}\n", id="a flow mapping of an event"),
        pytest.param(
            "on: [workflow_dispatch,\n  pull_request]\njobs:\n", id="a list of on over two lines"
        ),
        pytest.param("on: [[pull_request]]\n", id="a nested list"),
        pytest.param("on: &starts\n  pull_request:\njobs:\n", id="an anchor on on"),
        pytest.param("on: >-\n  pull_request\njobs:\n", id="a folded scalar of on"),
        pytest.param('on:\n  "pull_request":\n', id="a quoted event key"),
        pytest.param(
            "env: &tag-pushes\n  tags: v1\non:\n  push: *tag-pushes\n",
            id="an alias as an event's value",
        ),
        pytest.param(
            'on:\n  push:\n    tags: [v1]\n    "branches": [main]\n', id="a quoted filter key"
        ),
        pytest.param("name: checks\njobs:\n  python:\n", id="no key on"),
    ],
)
def test_the_reader_refuses_a_form_that_it_cannot_read(workflow: str) -> None:
    with pytest.raises(UnreadableStartError):
        _starts(workflow)


def test_no_workflow_starts_for_a_pull_request_or_a_branch() -> None:
    workflows = sorted([*WORKFLOWS.glob("*.yml"), *WORKFLOWS.glob("*.yaml")])

    hosted = {
        path.name: events
        for path in workflows
        if (events := _hosted_starts(_starts(path.read_text(encoding="utf-8"))))
    }

    assert workflows, f"no workflow found in {WORKFLOWS}"
    assert hosted == {}


def test_the_installers_start_only_on_a_version_tag_or_by_hand() -> None:
    workflow = (WORKFLOWS / "installers.yml").read_text(encoding="utf-8")

    blocks = _event_blocks(workflow)

    assert _starts(workflow) == {"push": frozenset({"tags"}), "workflow_dispatch": frozenset()}
    assert [line.strip() for line in blocks["push"]] == [
        "tags:",
        '- "v[0-9]+.[0-9]+.[0-9]+"',
        '- "v[0-9]+.[0-9]+.[0-9]+-*"',
    ]


def test_the_systems_run_windows_every_third_day_macos_every_sixth_or_by_hand() -> None:
    workflow = (WORKFLOWS / "systems.yml").read_text(encoding="utf-8")

    blocks = _event_blocks(workflow)

    assert sorted(blocks) == ["schedule", "workflow_dispatch"]
    assert [line.strip() for line in blocks["schedule"]] == [
        '- cron: "0 3 */3 * *"',
        '- cron: "0 4 */6 * *"',
    ]


def test_the_reader_gives_the_lines_of_each_event_without_their_comments() -> None:
    workflow = (
        "on:\n  schedule: # Windows\n    - cron: '0 3 */3 * *' # every third day\n"
        "  workflow_dispatch:\njobs:\n"
    )

    blocks = _event_blocks(workflow)

    assert blocks == {"schedule": ["    - cron: '0 3 */3 * *'"], "workflow_dispatch": []}
