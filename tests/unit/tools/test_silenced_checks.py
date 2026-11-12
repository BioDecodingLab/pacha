"""Tests of the rule that a silenced check states its reason on the same line."""

from pathlib import Path, PurePosixPath

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tools.silenced_checks import find_silencings, has_reason, main


def _bare(path: str, text: str) -> list[str]:
    return [silencing.directive for silencing in find_silencings(PurePosixPath(path), text)]


@pytest.mark.parametrize(
    ("path", "line"),
    [
        ("tools/a.py", "x = 1  # noqa\n"),
        ("tools/a.py", "x = 1  # noqa: E501\n"),
        ("tools/a.py", "x = f()  # type: ignore[attr-defined]\n"),
        ("tools/a.py", "# pylint: disable=too-many-locals\n"),
        ("tools/a.py", "import pickle  # nosec B403\n"),
        ("tools/a.py", "if x:  # pragma: no cover\n    pass\n"),
        ("scripts/a.sh", "# shellcheck disable=SC2086\n"),
        ("window/src/a.ts", "// eslint-disable-next-line no-console\n"),
        ("window/src/a.ts", "/* eslint-disable */\n"),
        ("window/src/a.tsx", "// @ts-expect-error\n"),
        ("crate/src/lib.rs", "#[allow(clippy::needless_range_loop)]\n"),
        ("docs/page.md", "<!-- markdownlint-disable MD013 -->\n"),
        ("docs/page.md", "<!-- vale PACHA.Hype = NO -->\n"),
        ("config.toml", "token = 'abc'  # gitleaks:allow\n"),
    ],
)
def test_a_bare_directive_fails(path: str, line: str) -> None:
    assert len(_bare(path, line)) == 1


@pytest.mark.parametrize(
    ("path", "line"),
    [
        ("tools/a.py", "print(x)  # noqa: T201 -- the summary of check.sh reads this output.\n"),
        ("tools/a.py", "x = f()  # type: ignore[attr-defined]  # the stub lacks the attribute\n"),
        (
            "tools/a.py",
            "import subprocess  # nosec B404 # the helper runs the repository's tools.\n",
        ),
        (
            "scripts/a.sh",
            "# shellcheck disable=SC2086 # the list must split into one argument each.\n",
        ),
        (
            "window/src/a.ts",
            "// eslint-disable-next-line no-console -- the window logs its start here\n",
        ),
        (
            "crate/src/lib.rs",
            '#[allow(clippy::cast_possible_truncation, reason = "points stay under 2^31")]\n',
        ),
        ("crate/src/lib.rs", "#[allow(dead_code)] // the binding calls it from Python\n"),
        ("docs/page.md", "<!-- markdownlint-disable MD013 -- table rows cannot wrap -->\n"),
        (
            "docs/page.md",
            "<!-- vale PACHA.Hype = NO --> <!-- the page quotes the banned words -->\n",
        ),
    ],
)
def test_a_directive_with_its_reason_passes(path: str, line: str) -> None:
    assert _bare(path, line) == []


def test_a_directive_inside_a_python_string_is_no_comment() -> None:
    text = 'SAMPLE = "x = 1  # noqa"\n'

    assert _bare("tests/unit/test_a.py", text) == []


def test_python_that_does_not_parse_is_read_line_by_line() -> None:
    assert _bare("tools/broken.py", "def f(:\n    x = 1  # noqa\n") == ["# noqa"]


def test_markdown_inline_code_mentions_a_directive_without_using_it() -> None:
    assert (
        _bare("docs/page.md", "Write `<!-- markdownlint-disable MD013 -->` with a reason.\n") == []
    )


def test_a_directive_of_another_language_is_ignored() -> None:
    assert _bare("docs/page.md", "x = 1  # noqa\n") == []


def test_the_finding_gives_the_line() -> None:
    silencing = find_silencings(PurePosixPath("tools/a.py"), "a = 1\nb = 2  # noqa\n")[0]

    assert silencing.line == 2
    assert silencing.describe().startswith("tools/a.py:2: «# noqa» needs its reason")


_WORDS = st.lists(
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=2, max_size=9), min_size=3, max_size=8
)


@given(words=_WORDS, separator=st.sampled_from([" -- ", " # ", " ", " - "]))
def test_three_words_make_a_reason(words: list[str], separator: str) -> None:
    assert has_reason(separator + " ".join(words))


@given(codes=st.lists(st.from_regex(r"[A-Z]{1,3}[0-9]{1,4}", fullmatch=True), max_size=4))
def test_rule_codes_alone_make_no_reason(codes: list[str]) -> None:
    assert not has_reason(" -- " + ", ".join(codes) + " -->")


def test_main_lists_each_bare_directive(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    clean = tmp_path / "clean.py"
    clean.write_text("x = 1\n")
    bare = tmp_path / "bare.sh"
    bare.write_text("# shellcheck disable=SC2034\n")

    assert main([str(clean)]) == 0
    assert main([str(clean), str(bare)]) == 1
    assert f"{bare.as_posix()}:1:" in capsys.readouterr().out
